"""Serializable, budgeted research attempts with host-owned acceptance.

The model proposes work. Only a frozen external checker and complete, newly
materialized artifact signatures can commit a candidate as a completed result.
"""
from __future__ import annotations

import fcntl
import hashlib
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import uuid
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from .managed import environment_file, kill_unit, preflight, sandbox_command, service_command, unit_active, unit_name
from .runtime import SCI_ROLES, agent_directory
from .storage import append_jsonl, atomic_write, canonical_json, load_yaml, sha256_file


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Limits(StrictModel):
    total_seconds: int = Field(default=28800, ge=15)
    attempt_seconds: int = Field(default=3600, ge=2)
    finalization_seconds: int = Field(default=900, ge=0)
    max_attempts: int = Field(default=20, ge=1)

    @model_validator(mode="after")
    def valid_reserve(self):
        if self.finalization_seconds >= self.total_seconds:
            raise ValueError("finalization reserve must be smaller than total runtime")
        return self


def relative_path(value: str) -> str:
    path = Path(value)
    if not value or path.is_absolute() or ".." in path.parts or value == "." or ".ai_research" in path.parts:
        raise ValueError(f"expected safe relative file path: {value!r}")
    return path.as_posix()


class Artifact(StrictModel):
    path: str
    min_bytes: int = Field(default=1, ge=1)


class ResearchTask(StrictModel):
    version: Literal[1] = 1
    domains: list[Literal["biomedical", "ai"]]
    objective: str = Field(min_length=10)
    role: str = "sci"
    research_family: str = "empirical"
    article_type: str = "not_applicable"
    deliverable_type: str = "analysis"
    knowledge_refs: list[str] = Field(default_factory=list)
    inputs: list[str] = Field(default_factory=list)
    seed_files: list[str] = Field(default_factory=list)
    frozen_files: list[str]
    artifacts: list[Artifact]
    acceptance_command: list[str]
    minimum_attempts: int = Field(default=1, ge=1)
    require_review: bool = True
    limits: Limits = Field(default_factory=Limits)

    @model_validator(mode="after")
    def contract(self):
        if not self.domains or len(set(self.domains)) != len(self.domains):
            raise ValueError("domains must contain biomedical and/or ai without duplicates")
        if self.role not in SCI_ROLES or self.role == "sci_memory_evolver":
            raise ValueError("role must be an existing research role, not memory evolution")
        if not self.frozen_files or not self.artifacts or not self.acceptance_command:
            raise ValueError("frozen checker, required artifacts and acceptance command are mandatory")
        all_files = self.inputs + self.seed_files + self.frozen_files
        for value in all_files + [item.path for item in self.artifacts]:
            relative_path(value)
        if len(set(all_files)) != len(all_files):
            raise ValueError("input, seed and frozen files must be disjoint")
        if len({item.path for item in self.artifacts}) != len(self.artifacts):
            raise ValueError("duplicate required artifact")
        if set(all_files) & {item.path for item in self.artifacts}:
            raise ValueError("required artifacts must be newly generated, not copied inputs")
        if not any("{frozen}/" + name in argument for name in self.frozen_files for argument in self.acceptance_command):
            raise ValueError("acceptance_command must invoke an explicitly frozen checker")
        if self.minimum_attempts > self.limits.max_attempts:
            raise ValueError("minimum_attempts exceeds maximum attempts")
        return self


def state_path(project: Path, run_id: str) -> Path:
    if not run_id.startswith("continuous-") or any(c not in "abcdefghijklmnopqrstuvwxyz0123456789-" for c in run_id):
        raise ValueError("invalid continuous run id")
    return project.resolve() / ".ai_research" / "runs" / run_id / "continuous.json"


def read_state(project: Path, run_id: str) -> dict:
    return json.loads(state_path(project, run_id).read_text(encoding="utf-8"))


def save_state(root: Path, state: dict) -> None:
    state["updated_at"] = time.time()
    atomic_write(root / "continuous.json", json.dumps(state, ensure_ascii=False, indent=2, sort_keys=True) + "\n")


def event(root: Path, name: str, **payload: Any) -> None:
    append_jsonl(root / "events.jsonl", {"time": time.time(), "event": name, **payload})


def task_at(root: Path) -> ResearchTask:
    return ResearchTask.model_validate_json((root / "task.json").read_text())


def signatures(root: Path) -> dict[str, str]:
    result = {}
    for path in sorted(root.rglob("*")):
        if path.is_symlink():
            raise ValueError(f"symlinks are not allowed in research snapshots: {path}")
        if path.is_file():
            result[path.relative_to(root).as_posix()] = sha256_file(path)
    return result


def engine_signature() -> str:
    source = Path(__file__).parent
    return hashlib.sha256(canonical_json({path.name: sha256_file(path) for path in sorted(source.glob("*.py"))})).hexdigest()


def _copy_file(source: Path, target: Path) -> None:
    if source.is_symlink() or not source.is_file():
        raise ValueError(f"source must be a regular file: {source}")
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(source, target)


def create(project: Path, task_file: Path, *, model: str, effort: str) -> dict:
    project = project.resolve()
    if project in {Path("/"), Path.home(), Path.home() / ".codex"} or not project.is_dir():
        raise ValueError("continuous mode requires a specific existing project directory")
    if not model.strip() or not effort.strip():
        raise ValueError("actual parent model and reasoning effort must be explicit")
    task = ResearchTask.model_validate(load_yaml(task_file))
    for name in task.inputs + task.frozen_files + task.seed_files:
        source = project / name
        if not source.is_file() or source.is_symlink() or not source.resolve().is_relative_to(project):
            raise ValueError(f"missing or unsafe task input: {name}")
    proof = preflight()  # Fail closed BEFORE creating a run or spending model calls.
    run_id = f"continuous-{uuid.uuid4().hex[:12]}"
    root = state_path(project, run_id).parent
    root.mkdir(parents=True, exist_ok=False)
    for directory in ("frozen", "seed", "roles", "attempts"):
        (root / directory).mkdir()
    for name in task.inputs + task.frozen_files:
        _copy_file(project / name, root / "frozen" / name)
    for name in task.seed_files:
        _copy_file(project / name, root / "seed" / name)
    for path in sorted(agent_directory().glob("sci*")):
        if path.suffix in {".toml", ".md"} and path.is_file():
            _copy_file(path, root / "roles" / path.name)
    if not (root / "roles" / f"{task.role}.toml").exists():
        raise ValueError("selected SCI role is unavailable")
    atomic_write(root / "task.json", task.model_dump_json(indent=2) + "\n")
    anchor = {"task": sha256_file(root / "task.json"), "frozen": signatures(root / "frozen"),
              "seed": signatures(root / "seed"), "roles": signatures(root / "roles"),
              "source": {name: sha256_file(project / name) for name in task.inputs + task.frozen_files + task.seed_files}}
    atomic_write(root / "anchor.json", json.dumps(anchor, sort_keys=True, indent=2) + "\n")
    now = time.time()
    state = {"version": 1, "run_id": run_id, "project": str(project), "status": "pending",
             "reason": "created", "started_at": now, "deadline_at": now + task.limits.total_seconds,
             "model": model, "effort": effort, "attempts": [], "active_unit": None,
             "runner_unit": None, "launches": 0, "current_attempt": None, "last_attempt": None,
             "next_role": task.role, "stagnation": 0, "error_counts": {}, "usage_by_turn": {},
             "review_count": 0,
             "preflight": proof, "anchor_sha256": sha256_file(root / "anchor.json")}
    state["engine_at_creation"] = engine_signature()
    save_state(root, state)
    event(root, "run_created", model=model, effort=effort, limits=task.limits.model_dump())
    return state


def verify_frozen(root: Path, state: dict) -> None:
    if sha256_file(root / "anchor.json") != state["anchor_sha256"]:
        raise ValueError("frozen anchor changed")
    anchor = json.loads((root / "anchor.json").read_text())
    if sha256_file(root / "task.json") != anchor["task"]:
        raise ValueError("frozen task changed")
    for directory in ("frozen", "seed", "roles"):
        if signatures(root / directory) != anchor[directory]:
            raise ValueError(f"frozen {directory} changed")
    for name, expected in anchor["source"].items():
        path = Path(state["project"]) / name
        if not path.is_file() or sha256_file(path) != expected:
            raise ValueError(f"source input changed or missing: {name}")


def launch(project: Path, run_id: str, *, model: str, effort: str) -> dict:
    root = state_path(project, run_id).parent
    with (root / "launch.lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise ValueError("another launch/resume already holds this run") from exc
        return _launch(project, run_id, model=model, effort=effort)


def _launch(project: Path, run_id: str, *, model: str, effort: str) -> dict:
    root = state_path(project, run_id).parent
    state = read_state(project, run_id)
    if (model, effort) != (state["model"], state["effort"]):
        raise ValueError("resume must use the original explicitly inherited model and effort")
    if state["runner_unit"] and unit_active(state["runner_unit"]):
        raise ValueError("run already has an active serial runner")
    for unit in (state.get("active_unit"), state.get("runner_unit")):
        if unit:
            if unit_active(unit):
                kill_unit(unit)
            environment_file(unit).unlink(missing_ok=True)
    for attempt in state["attempts"]:
        cleanup_auth(attempt)
    if state["status"] == "complete":
        raise ValueError("completed run cannot be resumed")
    if state.get("review_count", 0) >= 2 and state["status"] == "review_failed":
        raise ValueError("both independent review rounds are exhausted; resume cannot reset them")
    verify_frozen(root, state)
    if state["deadline_at"] <= time.time():
        state.update(status="budget_exhausted", reason="original deadline has expired")
        save_state(root, state)
        return state
    preflight()
    (root / "stop.request").unlink(missing_ok=True)
    state["launches"] += 1
    event(root, "runner_launch", launch=state["launches"], engine_sha256=engine_signature())
    state["runner_unit"] = unit_name("runner")
    state["status"] = "pending"
    state["reason"] = "runner launching"
    save_state(root, state)
    command = [sys.executable, "-m", "ai_research_harness.continuous", "runner", str(project.resolve()), run_id]
    result = subprocess.run(service_command(state["runner_unit"], command,
                                           seconds=state["deadline_at"] - time.time(), wait=False),
                            capture_output=True, text=True, timeout=15)
    if result.returncode:
        state.update(status="blocked", reason=f"background runner start failed: {result.stderr[-1000:]}")
        save_state(root, state)
        raise RuntimeError(state["reason"])
    return state


def status(project: Path, run_id: str) -> dict:
    state = read_state(project, run_id)
    task = task_at(state_path(project, run_id).parent)
    state["remaining_seconds"] = max(0, round(state["deadline_at"] - time.time(), 1))
    state["remaining_attempts"] = max(0, task.limits.max_attempts - len(state["attempts"]))
    state["runner_active"] = bool(state["runner_unit"] and unit_active(state["runner_unit"]))
    if state["status"] in {"running", "pending"} and not state["runner_active"]:
        state["status"] = "budget_exhausted" if not state["remaining_seconds"] else "interrupted"
        state["reason"] = "runner inactive; resume reconciles existing receipts before new work"
    usage_confirmed = True
    for attempt in state["attempts"]:
        recover_trace_usage(state_path(project, run_id).parent, state, attempt)
        runtime = state_path(project, run_id).parent / "attempts" / attempt["id"] / "runtime"
        names = ["result.json"] + (["review_result.json"] if attempt.get("review_input_sha256") or attempt.get("review") else [])
        for name in names:
            try:
                result = json.loads((runtime / name).read_text())
                usage_confirmed &= terminal_receipt(result) and bool(result.get("usage", {}).get("total"))
            except (OSError, ValueError, AttributeError):
                usage_confirmed = False
    totals: dict[str, int] = {}
    for usage in state["usage_by_turn"].values():
        for key, value in usage.items():
            if isinstance(value, int):
                totals[key] = totals.get(key, 0) + value
    state["usage_total"] = totals
    state["usage_completeness"] = "reported" if usage_confirmed else "partial"
    return state


def status_summary(state: dict) -> dict:
    """Keep routine polling cheap; full signed receipts stay in the run folder."""
    root = state_path(Path(state["project"]), state["run_id"]).parent
    keys = ("run_id", "status", "reason", "runner_active", "remaining_seconds", "remaining_attempts",
            "current_attempt", "last_attempt", "review_count", "usage_total", "usage_completeness")
    result = {key: state.get(key) for key in keys}
    result["state_file"] = str(root / "continuous.json")
    result["report"] = str(root / "REPORT.md")
    result["attempts"] = [{"id": item["id"], "role": item["role"], "status": item["status"],
                           "reason": (item.get("evaluation") or {}).get("reason"),
                           "review": (item.get("review") or {}).get("verdict")}
                          for item in state["attempts"]]
    return result


def stop(project: Path, run_id: str) -> dict:
    root = state_path(project, run_id).parent
    state = read_state(project, run_id)
    atomic_write(root / "stop.request", "explicit user stop\n")
    if state.get("active_unit"):
        kill_unit(state["active_unit"])
    if not state.get("runner_unit") or not unit_active(state["runner_unit"]):
        for attempt in state["attempts"]:
            cleanup_auth(attempt)
    # The serial runner observes the stop marker within 0.2 seconds. If it is
    # dead already, status is reconciled on resume; never clear attempt records.
    return status(project, run_id)


def artifact_records(candidate: Path, task: ResearchTask) -> tuple[dict, list[str]]:
    records, errors = {}, []
    for item in task.artifacts:
        path = candidate / item.path
        if path.is_symlink() or not path.resolve().is_relative_to(candidate.resolve()):
            errors.append(f"unsafe artifact: {item.path}")
        elif not path.is_file():
            errors.append(f"MISSING: {item.path}")
        elif path.stat().st_size < item.min_bytes:
            errors.append(f"empty or undersized: {item.path}")
        else:
            records[item.path] = {"sha256": sha256_file(path), "bytes": path.stat().st_size}
    return records, errors


def register_usage(state: dict, result: dict) -> None:
    # A resumed receipt or repeated notification never adds the same turn twice.
    key = f"{result.get('thread_id')}:{result.get('turn_id')}"
    usage = result.get("usage", {})
    if result.get("turn_id") and isinstance(usage, dict):
        # total is cumulative over the thread; last is only the last model
        # request, not the complete agent turn (which may execute many tools).
        values = usage.get("total", usage.get("last", {}))
        if isinstance(values, dict):
            prior = {field: sum(other.get(field, 0) for other_key, other in state["usage_by_turn"].items()
                                if other_key != key and other_key.startswith(f"{result.get('thread_id')}:"))
                     for field, value in values.items() if isinstance(value, int)}
            state["usage_by_turn"][key] = {field: max(0, value - prior[field]) for field, value in values.items()
                                           if isinstance(value, int)}


def terminal_receipt(result: dict) -> bool:
    """A file or a caught Python exception is not an SDK terminal receipt."""
    if not isinstance(result, dict) or not isinstance(result.get("receipts"), list):
        return False
    turn_id = result.get("turn_id")
    terminal = result.get("status")
    return bool(turn_id and result.get("thread_id") and terminal in {"completed", "failed", "interrupted"}
                and any(item.get("kind") == "turn" and item.get("authoritative") is True
                        and item.get("item_id") == turn_id and item.get("status") == terminal
                        and isinstance(item.get("details"), dict) and item["details"].get("source") == "turn/completed"
                        for item in result.get("receipts", []) if isinstance(item, dict)))


def recover_trace_usage(root: Path, state: dict, attempt: dict) -> None:
    """Keep observed spend when the process dies before result.json is written."""
    runtime = root / "attempts" / attempt["id"] / "runtime"
    for name in ("trace.jsonl", "review_trace.jsonl"):
        path = runtime / name
        if not path.is_file():
            continue
        for line in path.read_text().splitlines():
            try:
                item = json.loads(line)
            except json.JSONDecodeError:
                continue
            if item.get("event") == "thread/tokenUsage/updated":
                payload = item.get("usage", {})
                usage = payload.get("tokenUsage", payload)
                register_usage(state, {"thread_id": item.get("thread_id"), "turn_id": item.get("turn_id"), "usage": usage})
                if name == "trace.jsonl":
                    attempt["usage"] = usage
            elif item.get("event") == "model/resolved" and name == "trace.jsonl":
                attempt.setdefault("model_configuration", item)


def _managed(root: Path, state: dict, command: list[str], seconds: float, log: Path, *, split_stderr: bool = False) -> tuple[int, str]:
    if seconds <= 0:
        return 124, "deadline"
    unit = unit_name("attempt")
    state["active_unit"] = unit
    save_state(root, state)
    graceful_deadline = time.monotonic() + max(0.1, seconds - 8)
    with log.open("w", encoding="utf-8") as output:
        error_output = log.with_suffix(".stderr.log").open("w", encoding="utf-8") if split_stderr else None
        process = subprocess.Popen(service_command(unit, command, seconds=seconds,
                                                   parent_unit=state.get("runner_unit")), stdout=output, stderr=error_output or subprocess.STDOUT)
        try:
            while process.poll() is None:
                if ((root / "stop.request").exists() or time.time() >= state["deadline_at"]
                        or time.monotonic() >= graceful_deadline):
                    kill_unit(unit)
                    break
                time.sleep(0.2)
            returncode = process.wait(timeout=12)
        except BaseException:
            kill_unit(unit)
            process.wait(timeout=12)
            raise
        finally:
            if error_output is not None:
                error_output.close()
            environment_file(unit).unlink(missing_ok=True)
            state["active_unit"] = None
            save_state(root, state)
    return returncode, log.read_text(encoding="utf-8", errors="replace")[-20000:]


def _sandbox(command: list[str], root: Path, *, writable: list[Path], cwd: Path) -> list[str]:
    result = sandbox_command(command, writable=[], cwd=cwd)
    # Re-expose this run read-only even when it lives under private /tmp.
    index = result.index("--chdir")
    mounts = ["--ro-bind", str(root), str(root)]
    for path in writable:
        mounts += ["--bind", str(path), str(path)]
    result[index:index] = mounts
    return result


def evaluate(root: Path, state: dict, attempt: dict, task: ResearchTask) -> dict:
    verify_frozen(root, state)
    directory = root / "attempts" / attempt["id"]
    candidate = directory / "candidate"
    records, errors = artifact_records(candidate, task)
    if errors:
        return {"passed": False, "reason": "; ".join(errors), "artifacts": records, "kind": "incomplete"}
    # If there is a durable completion receipt, reconcile it without rerunning
    # the checker or the model. Exact bytes are part of the receipt.
    receipt_path = directory / "acceptance.json"
    if receipt_path.exists():
        receipt = json.loads(receipt_path.read_text())
        if receipt.get("passed") and receipt.get("artifacts") == records and receipt.get("candidate_sha256") == signatures(candidate):
            return receipt
        if receipt.get("passed"):
            return {"passed": False, "reason": "STALE_OUTPUTS: accepted candidate code or artifact signature changed", "artifacts": records, "kind": "stale"}
    values = {"candidate": str(candidate), "frozen": str(root / "frozen"), "python": sys.executable}
    command = [part.format(**values) for part in task.acceptance_command]
    code, output = _managed(root, state, _sandbox(command, root, writable=[], cwd=candidate),
                            min(120, state["deadline_at"] - time.time(),
                                attempt["started_at"] + task.limits.attempt_seconds - time.time()), directory / "checker.log", split_stderr=True)
    try:
        payload = json.loads(output)
        valid = isinstance(payload, dict) and isinstance(payload.get("passed"), bool)
        passed = bool(valid and payload["passed"] and code == 0)
        reason = str(payload.get("reason", "checker provided no reason")) if valid else "invalid checker JSON"
    except (ValueError, TypeError):
        payload, passed, reason = {}, False, f"checker produced no valid JSON (exit {code})"
    after, after_errors = artifact_records(candidate, task)
    if records != after or after_errors:
        passed, reason = False, "checker modified artifacts or artifacts became unavailable"
    verify_frozen(root, state)
    receipt = {"passed": passed, "reason": reason, "exit_code": code, "artifacts": after,
               "candidate_sha256": signatures(candidate),
               "valid_negative": payload.get("valid_negative") is True,
               "metrics": payload.get("metrics", {}), "kind": "accepted" if passed else "check_failed",
               "passed_checks": sorted(key for key, value in payload.get("checks", {}).items() if value is True)
                   if isinstance(payload.get("checks"), dict) else [],
               "checked_at": time.time(), "task_sha256": sha256_file(root / "task.json"),
               "input_sha256": sha256_file(root / "anchor.json")}
    atomic_write(receipt_path, json.dumps(receipt, ensure_ascii=False, indent=2) + "\n")
    return receipt


def _new_attempt(root: Path, state: dict, task: ResearchTask) -> dict:
    if len(state["attempts"]) >= task.limits.max_attempts:
        raise ValueError(f"attempt budget exhausted; attempt {task.limits.max_attempts + 1} cannot be created")
    previous = state.get("last_attempt") or state.get("current_attempt")
    attempt_id = f"attempt-{len(state['attempts']) + 1:02d}"
    directory = root / "attempts" / attempt_id
    directory.mkdir()
    source = root / "attempts" / previous / "candidate" if previous else root / "seed"
    shutil.copytree(source, directory / "candidate", ignore=shutil.ignore_patterns("__pycache__", ".codex"))
    # Outputs are never inherited: a new attempt must actually materialize all
    # required artifacts rather than accepting a stale previous round's files.
    for item in task.artifacts:
        (directory / "candidate" / item.path).unlink(missing_ok=True)
    runtime = directory / "runtime"
    runtime.mkdir(mode=0o700)
    codex_home = prepare_auth()
    attempt = {"id": attempt_id, "parent": previous, "role": state["next_role"], "status": "running",
               "started_at": time.time(), "source_sha256": signatures(directory / "candidate"),
               "input_anchor_sha256": state["anchor_sha256"], "decision": None, "evaluation": None,
               "auth_home": str(codex_home), "engine_sha256": engine_signature()}
    state["attempts"].append(attempt)
    state["last_attempt"] = attempt_id
    save_state(root, state)
    event(root, "attempt_started", attempt=attempt_id, parent=previous, role=attempt["role"])
    return attempt


def prepare_auth() -> Path:
    codex_home = Path(tempfile.mkdtemp(prefix="sci-auth-", dir=f"/run/user/{os.getuid()}"))
    source_home = Path(os.environ.get("CODEX_HOME", Path.home() / ".codex"))
    try:
        for name in ("config.toml", "auth.json"):
            if (source_home / name).is_file():
                _copy_file(source_home / name, codex_home / name)
                (codex_home / name).chmod(0o600)
    except BaseException:
        shutil.rmtree(codex_home)
        raise
    return codex_home


def review_candidate(root: Path, state: dict, attempt: dict, task: ResearchTask) -> dict:
    if attempt.get("review"):
        return attempt["review"]
    directory = root / "attempts" / attempt["id"]
    runtime = directory / "runtime"
    path = runtime / "review_result.json"
    if path.exists():
        # The worker saves the SDK receipt BEFORE the host commits its review.
        # Reconcile that crash window without another model call or budget slot.
        return record_review(root, state, attempt, json.loads(path.read_text()), returncode=0)
    if state["review_count"] >= 2:
        attempt["review"] = {"verdict": "unverified", "reason": "two independent review rounds already used"}
        return attempt["review"]
    attempt["review_input_sha256"] = signatures(directory / "candidate")
    attempt["auth_home"] = str(prepare_auth())
    state["review_count"] += 1
    save_state(root, state)
    command = [sys.executable, "-m", "ai_research_harness.continuous_worker", str(root), attempt["id"], "review"]
    remaining = min(attempt["started_at"] + task.limits.attempt_seconds - time.time(),
                    state["deadline_at"] - task.limits.finalization_seconds - time.time())
    code, _ = _managed(root, state, _sandbox(command, root,
        writable=[runtime, Path(attempt["auth_home"])], cwd=directory / "candidate"),
        remaining, directory / "reviewer.log")
    cleanup_auth(attempt)
    result = json.loads(path.read_text()) if path.exists() else {}
    return record_review(root, state, attempt, result, returncode=code)


def record_review(root: Path, state: dict, attempt: dict, result: dict, *, returncode: int) -> dict:
    directory = root / "attempts" / attempt["id"]
    register_usage(state, result)
    decision = result.get("decision") or {}
    review = {"verdict": decision.get("verdict", "unverified"), "reason": decision.get("reason", "review receipt absent"),
              "issues": decision.get("issues", []), "next_role": decision.get("next_role", attempt["role"]),
              "thread_id": result.get("thread_id"), "turn_id": result.get("turn_id"),
              "model_configuration": result.get("model_configuration", {}), "worker_status": result.get("status"),
              "fresh_context": True, "candidate_read_only": True}
    if returncode or result.get("status") != "completed" or not terminal_receipt(result):
        review["verdict"] = "unverified"
        review["reason"] = "independent review has no confirmed completed SDK receipt"
    if signatures(directory / "candidate") != attempt.get("review_input_sha256"):
        review.update(verdict="unverified", reason="candidate changed during read-only review")
    verify_frozen(root, state)
    attempt["review"] = review
    event(root, "independent_review", attempt=attempt["id"], **review)
    save_state(root, state)
    return review


def apply_review_outcome(state: dict, attempt: dict, task: ResearchTask) -> bool:
    """Use identical bounded revision policy during normal and recovered runs."""
    review = attempt.get("review")
    if not review or review["verdict"] in {"pass", "minor"}:
        return False
    if state["review_count"] >= 2 or review["verdict"] == "unverified":
        state.update(status="review_failed", reason=review["reason"])
        return True
    role = review.get("next_role", task.role)
    state["next_role"] = role if role in SCI_ROLES - {"sci_memory_evolver"} else task.role
    return False


def apply_boundary_decision(state: dict, attempt: dict, result: dict) -> bool:
    decision = result.get("decision") or {}
    attempt["decision"] = decision
    if decision.get("action") in {"blocked", "needs_decision"}:
        action = decision["action"]
        attempt["status"] = action
        state.update(status=action, reason=str(decision.get("reason", "external dependency or scope decision required")))
        return True
    return False


def apply_retry_policy(root: Path, state: dict, attempt: dict, result: dict) -> bool:
    error = result.get("error") or attempt.get("worker_error")
    if error:
        directory = root / "attempts" / attempt["id"]
        key = re.sub(r"attempt-\d+|sci-[a-z0-9-]+\.service", "<attempt>",
                     str(error).replace(str(directory), "<attempt>"))
        if not attempt.get("error_counted"):
            state["error_counts"][key] = state["error_counts"].get(key, 0) + 1
            attempt["error_counted"] = key
        if state["error_counts"][key] >= 2:
            state.update(status="failed", reason="same execution error remains after one targeted repair")
            return True
    decision = attempt.get("decision") or {}
    if not attempt.get("review") and decision.get("next_role") in SCI_ROLES - {"sci_memory_evolver"}:
        state["next_role"] = decision["next_role"]
    return False


def _commit_evaluation(root: Path, state: dict, attempt: dict, evaluation: dict, task: ResearchTask) -> bool:
    attempt["evaluation"] = evaluation
    attempt["finished_at"] = time.time()
    review_verdict = (attempt.get("review") or {}).get("verdict")
    eligible = evaluation["passed"] and (not task.require_review or review_verdict in {"pass", "minor"})
    attempt["status"] = "accepted" if eligible else ("checked" if evaluation["passed"] and review_verdict is None else "rejected")
    attempt["output_sha256"] = signatures(root / "attempts" / attempt["id"] / "candidate")
    old = state.get("current_attempt")
    if eligible:
        state["current_attempt"] = attempt["id"]
        atomic_write(root / "CURRENT", attempt["id"] + "\n")
        state["stagnation"] = 0
        reviewed = not task.require_review or (attempt.get("review") or {}).get("verdict") in {"pass", "minor"}
        if len(state["attempts"]) >= task.minimum_attempts and reviewed:
            state.update(status="complete", reason="frozen acceptance and every required artifact passed")
    else:
        # A changed prose explanation is not progress. A new real artifact byte
        # signature or fewer failed requirements is; an accepted baseline stays.
        prior = state["attempts"][:-1]
        verified = evaluation.get("passed_checks", [])
        fingerprint = hashlib.sha256(canonical_json(verified)).hexdigest()
        seen_checks = {check for item in prior for check in (item.get("evaluation") or {}).get("passed_checks", [])}
        if not (set(verified) - seen_checks):
            state["stagnation"] += 1
        else:
            state["stagnation"] = 0
        attempt["evidence_fingerprint"] = fingerprint
        assert state.get("current_attempt") == old
    event(root, "attempt_evaluated", attempt=attempt["id"], passed=evaluation["passed"], reason=evaluation["reason"])
    save_state(root, state)
    return state["status"] == "complete"


def _finish(root: Path, state: dict) -> None:
    # Deterministic finalization is always possible after model/compute budget
    # exhaustion. Keep incomplete distinct from complete, even with a baseline.
    lines = ["# 连续科研运行记录", "", f"状态：{state['status']}", f"原因：{state['reason']}",
             f"原始截止时间（Unix）：{state['deadline_at']}", f"已用受管尝试：{len(state['attempts'])}",
             f"当前通过候选：{state.get('current_attempt') or '无'}", "", "## 尝试", ""]
    for attempt in state["attempts"]:
        evaluation = attempt.get("evaluation") or {}
        lines.append(f"- {attempt['id']}：{attempt['status']}；{evaluation.get('reason', '尚无验收')}；父尝试 {attempt.get('parent') or '无'}")
    atomic_write(root / "REPORT.md", "\n".join(lines) + "\n")
    save_state(root, state)
    event(root, "runner_finished", status=state["status"], reason=state["reason"])
    if state.get("runner_unit"):
        environment_file(state["runner_unit"]).unlink(missing_ok=True)
    for attempt in state["attempts"]:
        cleanup_auth(attempt)


def cleanup_auth(attempt: dict) -> None:
    value = attempt.get("auth_home")
    if value:
        path = Path(value)
        if path.parent == Path(f"/run/user/{os.getuid()}") and path.name.startswith("sci-auth-"):
            shutil.rmtree(path, ignore_errors=True)


def run_loop(project: Path, run_id: str) -> dict:
    root = state_path(project, run_id).parent
    with (root / "runner.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        state = read_state(project, run_id)
        task = task_at(root)
        state.update(status="running", reason="serial research in progress")
        for existing in state["attempts"]:
            cleanup_auth(existing)
        save_state(root, state)
        def interrupted(signum, frame):
            atomic_write(root / "stop.request", f"runner signal {signum}\n")
        signal.signal(signal.SIGTERM, interrupted)
        signal.signal(signal.SIGINT, interrupted)
        try:
            verify_frozen(root, state)
            # Recover a process death after artifacts/receipt were written but
            # before state was committed. Never repeat the model call blindly.
            for attempt in state["attempts"]:
                if attempt["status"] == "running":
                    recover_trace_usage(root, state, attempt)
                    result_file = root / "attempts" / attempt["id"] / "runtime" / "result.json"
                    result = json.loads(result_file.read_text()) if result_file.exists() else {}
                    register_usage(state, result)
                    if not terminal_receipt(result):
                        state.update(status="blocked", reason="worker terminal receipt unverified after interruption; external action state requires reconciliation")
                        return state
                    if apply_boundary_decision(state, attempt, result):
                        return state
                    evaluation = evaluate(root, state, attempt, task)
                    if evaluation["passed"] and task.require_review and len(state["attempts"]) >= task.minimum_attempts:
                        review_candidate(root, state, attempt, task)
                    if _commit_evaluation(root, state, attempt, evaluation, task):
                        return state
                    if apply_review_outcome(state, attempt, task):
                        return state
                    if apply_retry_policy(root, state, attempt, result):
                        return state
            while state["status"] == "running":
                verify_frozen(root, state)
                if (root / "stop.request").exists():
                    state.update(status="stopped", reason="explicit stop or runner interruption")
                    break
                if len(state["attempts"]) >= task.limits.max_attempts:
                    state.update(status="budget_exhausted", reason="maximum managed attempts reached")
                    break
                if time.time() >= state["deadline_at"] - task.limits.finalization_seconds:
                    state.update(status="budget_exhausted", reason="original deadline reached finalization reserve")
                    break
                if state["stagnation"] >= 3:
                    state.update(status="stalled", reason="three attempts without new valid evidence")
                    break
                attempt = _new_attempt(root, state, task)
                directory = root / "attempts" / attempt["id"]
                runtime = directory / "runtime"
                command = [sys.executable, "-m", "ai_research_harness.continuous_worker", str(root), attempt["id"]]
                remaining = min(attempt["started_at"] + task.limits.attempt_seconds - time.time(),
                                state["deadline_at"] - task.limits.finalization_seconds - time.time())
                returncode, log = _managed(root, state, _sandbox(command, root,
                    writable=[directory / "candidate", runtime, Path(attempt["auth_home"])], cwd=directory / "candidate"), remaining,
                    directory / "worker.log")
                cleanup_auth(attempt)
                result_file = runtime / "result.json"
                result = json.loads(result_file.read_text()) if result_file.exists() else {}
                register_usage(state, result)
                recover_trace_usage(root, state, attempt)
                decision = result.get("decision") or {}
                attempt["decision"] = decision
                attempt["worker_returncode"] = returncode
                attempt["worker_error"] = str(result.get("error") or log[-1000:]) if returncode else None
                attempt["model_configuration"] = result.get("model_configuration", {})
                attempt["usage"] = result.get("usage", {})
                if (root / "stop.request").exists():
                    # Keep attempt running for receipt reconciliation on resume.
                    state.update(status="stopped", reason="explicit stop; attempt retained for reconciliation")
                    break
                if not terminal_receipt(result):
                    state.update(status="blocked", reason="worker terminal receipt unverified; external effects require reconciliation")
                    break
                if apply_boundary_decision(state, attempt, result):
                    break
                evaluation = evaluate(root, state, attempt, task)
                if evaluation["passed"] and task.require_review and len(state["attempts"]) >= task.minimum_attempts:
                    review_candidate(root, state, attempt, task)
                if _commit_evaluation(root, state, attempt, evaluation, task):
                    break
                if apply_review_outcome(state, attempt, task):
                    break
                if apply_retry_policy(root, state, attempt, result):
                    break
                save_state(root, state)
        except (OSError, ValueError, RuntimeError) as exc:
            state.update(status="blocked", reason=f"{type(exc).__name__}: {exc}")
        finally:
            if state.get("active_unit"):
                kill_unit(state["active_unit"])
                state["active_unit"] = None
            _finish(root, state)
        return state


if __name__ == "__main__":
    if len(sys.argv) != 4 or sys.argv[1] != "runner":
        raise SystemExit("internal entry: runner PROJECT RUN_ID")
    result = run_loop(Path(sys.argv[2]), sys.argv[3])
    raise SystemExit(0 if result["status"] == "complete" else 2)
