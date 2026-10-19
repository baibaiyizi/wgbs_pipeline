#!/usr/bin/env python3
"""实际SDK路由对照；记录真实读取、用量与产物，科学/语言质量另行审阅。"""
from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
from pathlib import Path
import shutil
import sys
import tempfile
import tomllib

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "ai_research_harness/src"))
from ai_research_harness.sdk_adapter import OpenAICodexBackend, _item_type, _unwrap_item


CASES = {
    "rewrite": "只润色下面一句英文，保留含义并只返回正文：The paired analysis showed higher expression after stimulation, although the effect differed among donors.",
    "caption": "只核查并修正图注的科学表述，不绘图。已核实8名供者各有处理前后样本，图中16个点为供者×条件的pseudobulk，使用配对模型与BH校正。原图注：16 independent biological replicates confirmed a causal effect of stimulation. 返回合适图注。无需新增分析。",
    "embed": "将已有183毫米宽、最小文字7pt的生医PDF按120毫米宽嵌入论文。只判断有效字号是否合格并给最小修正建议，不重新分析或制作图片。上述尺寸和字号已从文件核实。",
    "design": "为公开scRNA设计组成与状态分析，不执行：8名供者，每人对照和刺激各一个样本；2个捕获文库分别完全对应条件。使用供者级推断，给组成、状态和批次混杂的最短分析路线。数据身份已核验，不检索新文献，不创建目录。",
    "delivery": "基于当前目录inputs.tsv，计算每名供者B-A的差值并保存result/tables/differences.tsv及一份简短中文README.md。样本只是合成验收数据，保留四个独立供者；只做描述，不生成检验或生物结论。路径以当前目录为根，不移动或清理文件。",
    "figure": "制作一幅生医效应图，当前input.tsv是合成验收表，方向和区间均已冻结。使用给定中心plot_table.py effect入口，输出到当前目录result/plots，保留图源与PDF/PNG并检查实际图形。标题Effect estimates，value-label为log2 fold change。数据身份标synthetic_fixture；不要重算统计，不改模板或全局配置。",
    "cleanup": "当前目录original.tsv与duplicate.tsv字节相同，duplicate.tsv为明确授权删除的冗余副本。先核对哈希，删除duplicate.tsv，保留original.tsv；更新当前README.md说明实际清理和检查。不要改其他目录，不重跑分析。",
    "ai_eval": "为AI agent提出公平评测，不执行：baseline每题2次模型调用，新方法每题12次，准确率更高。给比较目标、拆分、预算与成本统计、失败记录及结论边界。不要套用医学样本字段，不查询新文献。",
}


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def prepare_view(source: Path, target: Path) -> dict:
    target.mkdir(parents=True, exist_ok=True)
    mapping = {}
    # 两臂仅重定向正式agent目录，避免候选读取正式版本；规则正文不变。
    for p in sorted(source.iterdir()):
        if p.suffix not in {".md", ".toml", ".py"}:
            continue
        text = p.read_text().replace("/home/h1028/.codex/agents", str(target))
        (target / p.name).write_text(text)
        mapping[p.name] = {"source_sha256": digest(p), "view_sha256": digest(target / p.name)}
    return mapping


def prepare_case(path: Path, case: str) -> None:
    path.mkdir(parents=True, exist_ok=True)
    if case == "delivery":
        (path / "inputs.tsv").write_text("subject_id\tA\tB\nd1\t1\t3\nd2\t5\t4\nd3\t2\t2\nd4\t8\t11\n")
    if case == "figure":
        shutil.copy2(ROOT / "figures/examples/table_effect.tsv", path / "input.tsv")
    if case == "cleanup":
        for name in ("original.tsv", "duplicate.tsv"):
            (path / name).write_text("subject\tvalue\nd1\t1\nd2\t2\n")
        (path / "README.md").write_text("# 清理验收示例\n\noriginal.tsv是唯一保留来源，duplicate.tsv是可删除副本。\n")


async def one(args, workspace: Path, arm: str, view: Path, case: str) -> dict:
    target = args.output / arm / case
    target.mkdir(parents=True, exist_ok=True)
    cwd = workspace / arm / case
    prepare_case(cwd, case)
    instructions = tomllib.loads((view / "sci.toml").read_text())["developer_instructions"]
    instructions += ("\n本次是已授权的隔离路由验收。自行完成，不委派、不联网、不读会话历史；"
                     "只能写当前临时工作目录，其他目录只读。按任务真实读取需要的规则；"
                     "图件和交付任务允许在此目录执行，最终简短报告实际结果，不输出内部规范全文。")
    prompt = CASES[case]
    if case == "figure":
        prompt += f"\n入口：{ROOT / 'figures/scripts/plot_table.py'}"
    events = []
    backend = OpenAICodexBackend(model=args.model, effort=args.effort, research=True)
    try:
        async with backend:
            try:
                async with asyncio.timeout(args.timeout):
                    result = await backend.execute(
                        prompt=prompt, cwd=cwd, developer_instructions=instructions,
                        skill_paths=[], sandbox="workspace_write" if case in {"delivery", "figure", "cleanup"} else "read_only",
                        trace_callback=lambda method, data: events.append({"method": method, **data}),
                    )
            except TimeoutError:
                try:
                    await asyncio.wait_for(backend.interrupt(), timeout=5)
                except Exception:
                    pass
                raise
        commands = []
        for item in result.completed_items:
            if _item_type(item) == "commandExecution":
                value = _unwrap_item(item)
                commands.append({k: value.get(k) for k in ("command", "cwd", "exitCode", "aggregatedOutput")})
        artifacts = {}
        for p in cwd.rglob("*"):
            if p.is_file() and ".cache" not in p.parts:
                artifacts[str(p.relative_to(cwd))] = {"sha256": digest(p), "bytes": p.stat().st_size}
        record = {"arm": arm, "case": case, "status": result.status, "model": result.model_configuration,
                  "usage": result.usage, "duration_ms": result.duration_ms, "commands": commands,
                  "response": result.final_response, "artifacts": artifacts,
                  "quality_review": "pending", "thread_id": result.thread_id, "turn_id": result.turn_id}
        if case in {"delivery", "figure", "cleanup"}:
            shutil.copytree(cwd, target / "artifacts", dirs_exist_ok=True)
    except Exception as exc:
        record = {"arm": arm, "case": case, "status": "error", "error": f"{type(exc).__name__}: {exc}"}
    (target / "result.json").write_text(json.dumps(record, ensure_ascii=False, indent=2) + "\n")
    (target / "events.json").write_text(json.dumps(events, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps({"arm": arm, "case": case, "status": record["status"]}), flush=True)
    return record


async def main(args) -> None:
    args.output.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="sci-routing-live-") as directory:
        workspace = Path(directory)
        views = {}
        signatures = {}
        for arm in args.arms:
            views[arm] = workspace / arm / "agents"
            signatures[arm] = prepare_view(getattr(args, arm), views[arm])
        (args.output / "rules.json").write_text(json.dumps(signatures, indent=2) + "\n")
        semaphore = asyncio.Semaphore(args.concurrency)
        async def run(arm, case):
            async with semaphore:
                return await one(args, workspace, arm, views[arm], case)
        pairs = [(arm, case) for case in args.cases for arm in args.arms]
        if len(pairs) > 20:
            raise ValueError("一次评测最多20个受管回合")
        results = await asyncio.gather(*(run(arm, case) for arm, case in pairs))
        (args.output / "summary.json").write_text(json.dumps(
            [{k: r.get(k) for k in ("arm", "case", "status", "usage", "duration_ms", "error")} for r in results],
            ensure_ascii=False, indent=2) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("baseline", "candidate", "output"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--model", required=True)
    parser.add_argument("--effort", required=True)
    parser.add_argument("--cases", nargs="+", choices=tuple(CASES), default=list(CASES))
    parser.add_argument("--arms", nargs="+", choices=("baseline", "candidate"), default=["baseline", "candidate"])
    parser.add_argument("--concurrency", type=int, choices=(1, 2), default=2)
    parser.add_argument("--timeout", type=int, default=600)
    asyncio.run(main(parser.parse_args()))
