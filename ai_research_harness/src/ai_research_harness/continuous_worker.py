"""One bounded model attempt. Invoked only inside the read-only outer sandbox."""
from __future__ import annotations

import asyncio
import dataclasses
import json
import os
import signal
import sys
import tomllib
from pathlib import Path

from .runtime import SCI_ROLES
from .sdk_adapter import OpenAICodexBackend
from .storage import append_jsonl, atomic_write


DECISION_SCHEMA = {
    "type": "object", "additionalProperties": False,
    "required": ["action", "reason", "hypothesis", "change", "next_role"],
    "properties": {
        "action": {"type": "string", "enum": ["evaluate", "refine", "repair", "blocked", "needs_decision"]},
        "reason": {"type": "string"}, "hypothesis": {"type": "string"}, "change": {"type": "string"},
        "next_role": {"type": "string", "enum": sorted(SCI_ROLES - {"sci_memory_evolver"})},
    },
}
REVIEW_SCHEMA = {
    "type": "object", "additionalProperties": False,
    "required": ["verdict", "reason", "issues", "next_role"],
    "properties": {
        "verdict": {"type": "string", "enum": ["pass", "minor", "major", "critical"]},
        "reason": {"type": "string"}, "issues": {"type": "array", "items": {"type": "string"}},
        "next_role": {"type": "string", "enum": sorted(SCI_ROLES - {"sci_memory_evolver"})},
    },
}


def role_instructions(root: Path, role: str, domains: list[str]) -> str:
    role_dir = root / "roles"
    role_config = tomllib.loads((role_dir / f"{role}.toml").read_text())
    original = str(Path(os.environ.get("CODEX_HOME", Path.home() / ".codex")) / "agents")
    text = role_config["developer_instructions"].replace(original, str(role_dir))
    contracts = ["sci_core_contract.md"] + ["sci_ai_contract.md" if domain == "ai" else "sci_biomedical_contract.md" for domain in domains]
    for filename in contracts:
        path = role_dir / filename
        if not path.is_file():
            raise ValueError(f"domain contract absent: {filename}")
        text += f"\n\n--- {filename} ---\n" + path.read_text().replace(original, str(role_dir))
    return text + """\n\n当前为宿主管理的单次科研尝试。只能在提供的 candidate 目录创建、修改和运行分析。
宿主负责角色调度、预算、验收及全局规则；不要调用子 agent，不要自行启动后台或远端作业。
输入、任务和评价程序保持只读。先读取冻结任务和前轮评价，再针对一个明确缺口推进。
普通的零结果、无显著差异、没有性能提升都是可交付的科学结果；不得优化评价器或删除失败尝试。
结束时按给定 JSON schema 返回下一步建议。只有宿主冻结验收可以声明运行完成。
需要改变研究问题、主比较或越过授权范围时 action=needs_decision；真实外部依赖不可满足时 blocked。
"""


async def execute(root: Path, attempt_id: str, *, review: bool = False) -> dict:
    state = json.loads((root / "continuous.json").read_text())
    task = json.loads((root / "task.json").read_text())
    attempt = next(item for item in state["attempts"] if item["id"] == attempt_id)
    runtime = root / "attempts" / attempt_id / "runtime"
    candidate = root / "attempts" / attempt_id / "candidate"
    env = dict(os.environ)
    env["CODEX_HOME"] = attempt["auth_home"]
    env["SCI_AGENT_DIR"] = str(root / "roles")
    env["FROZEN_DIR"] = str(root / "frozen")
    # No inherited thread ID may be mistaken for this isolated worker's state.
    env.pop("CODEX_THREAD_ID", None)
    history = [{"id": item["id"], "parent": item.get("parent"), "decision": item.get("decision"),
                "evaluation": item.get("evaluation"), "review": item.get("review")} for item in state["attempts"][:-1]]
    prompt = f"""冻结任务：{root / 'task.json'}
候选代码与输出根（唯一允许改动的位置）：{candidate}
冻结输入和验收器：{root / 'frozen'}
宿主解释器：{sys.executable}。分析使用任务明确指定且验证过的 Python/R 环境；宿主解释器不代表已安装全部领域依赖。
当前受管尝试：{attempt_id}；最多 {task['limits']['max_attempts']} 次。
本次请实际读取输入、运行必要分析并产生任务要求的所有产物。已有 seed 代码可直接使用；若前轮已经通过但仍需下一轮，提出并执行一个具体候选改变，保留同一冻结评价口径。失败时先定位原因。
优先读取冻结任务、seed 和最近验收；足以执行时立即运行。已经明确的公开演示、重画和工程任务不需要为了流程重复广泛检索或重新核查全部环境。
代码在 candidate 中运行，读取 {root / 'frozen'} 下相应输入。验收由宿主在只读环境独立执行。
任务内容：\n{json.dumps(task, ensure_ascii=False, indent=2)}
已有尝试：\n{json.dumps(history, ensure_ascii=False, indent=2)}
"""
    if review:
        prompt = f"""独立只读审校。你是新的 sci_reviewer 上下文，没有继承研究者的对话。
冻结任务：{root / 'task.json'}；冻结输入和验收器：{root / 'frozen'}；候选：{candidate}。
请实际读取研究问题、方法、表格及报告，检查独立单位、比较口径、统计/评价有效性、结论与结果的一致性。
机械验收已通过，但不保证科学解释成立。阴性结果可以通过。仅审查本任务明确交付范围；小型工程演示无需被当作发表级新发现。
不要修改任何文件，不要调用子 agent。返回结构化 verdict 和可定位的问题。major/critical 问题将进入一次针对性修订；minor 指不妨碍当前范围交付的建议。
任务：{json.dumps(task, ensure_ascii=False)}
前轮审校：{json.dumps([item.get('review') for item in state['attempts'][:-1] if item.get('review')], ensure_ascii=False)}
"""
    payload = {"status": "failed", "error": None, "model_configuration": {}, "usage": {}}
    traces = runtime / ("review_trace.jsonl" if review else "trace.jsonl")
    async with OpenAICodexBackend(model=state["model"], effort=state["effort"], research=True, env=env) as backend:
        loop = asyncio.get_running_loop()
        async def interrupt():
            try:
                await asyncio.wait_for(backend.interrupt(), timeout=2)
            except Exception:
                pass
        for signum in (signal.SIGINT, signal.SIGTERM):
            loop.add_signal_handler(signum, lambda: asyncio.create_task(interrupt()))
        try:
            result = await backend.execute(prompt=prompt, cwd=candidate,
                developer_instructions=role_instructions(root, "sci_reviewer" if review else attempt["role"], task["domains"]),
                skill_paths=[], sandbox="read_only" if review else "workspace_write",
                output_schema=REVIEW_SCHEMA if review else DECISION_SCHEMA,
                trace_callback=lambda name, data: append_jsonl(traces, {"event": name, **data}))
            payload = dataclasses.asdict(result)
            payload["receipts"] = [receipt.model_dump(mode="json") for receipt in result.receipts]
            try:
                payload["decision"] = json.loads(result.final_response or "{}")
            except json.JSONDecodeError:
                payload["decision"] = {"action": "repair", "reason": "worker did not return valid decision JSON"}
        except Exception as exc:
            payload["error"] = f"{type(exc).__name__}: {exc}"
        finally:
            # Save known usage/model receipt even when execution was interrupted.
            if traces.exists():
                for line in traces.read_text().splitlines():
                    item = json.loads(line)
                    if item["event"] == "model/resolved" and not payload.get("model_configuration"):
                        payload["model_configuration"] = item
                    if item["event"] == "thread/tokenUsage/updated":
                        usage = item.get("usage", {})
                        payload["usage"] = usage.get("tokenUsage", usage)
                        payload.setdefault("thread_id", item.get("thread_id"))
                        payload.setdefault("turn_id", item.get("turn_id"))
            atomic_write(runtime / ("review_result.json" if review else "result.json"), json.dumps(payload, ensure_ascii=False, indent=2) + "\n")
    return payload


if __name__ == "__main__":
    root, attempt_id = Path(sys.argv[1]), sys.argv[2]
    review = len(sys.argv) > 3 and sys.argv[3] == "review"
    try:
        result = asyncio.run(execute(root, attempt_id, review=review))
        raise SystemExit(0 if result["status"] == "completed" else 2)
    except Exception as exc:
        path = root / "attempts" / attempt_id / "runtime" / ("review_result.json" if review else "result.json")
        if not path.exists():
            atomic_write(path, json.dumps({"status": "failed", "error": f"{type(exc).__name__}: {exc}"}) + "\n")
        raise
