import hashlib
import asyncio
from pathlib import Path
from types import SimpleNamespace

import pytest

from ai_research_harness.sdk_adapter import OpenAICodexBackend, _final_response, _receipts, sdk_codex_config


def test_final_response_prefers_final_phase() -> None:
    items = [
        {"type": "agentMessage", "text": "progress", "phase": "commentary"},
        {"type": "agentMessage", "text": "final", "phase": "final_answer"},
    ]
    assert _final_response(items) == "final"
    assert _final_response(items[:1]) is None


def test_completed_items_become_authoritative_receipts() -> None:
    receipts = _receipts(
        [
            {"type": "commandExecution", "id": "cmd", "status": "completed", "exitCode": 0},
            {"type": "fileChange", "id": "patch", "status": "declined"},
        ],
        "turn-1",
        "completed",
    )
    assert receipts[0].authoritative
    assert receipts[0].status == "completed"
    assert receipts[1].status == "declined"
    assert receipts[-1].kind == "turn"


def test_receipts_reject_in_progress_and_nonzero_command() -> None:
    receipts = _receipts(
        [
            {"type": "commandExecution", "id": "running", "status": "inProgress", "exitCode": None},
            {"type": "commandExecution", "id": "bad", "status": "completed", "exitCode": 7},
        ],
        "turn-1",
        "interrupted",
    )
    assert [receipt.status for receipt in receipts] == ["interrupted", "failed", "interrupted"]


def test_completed_file_change_gets_real_hash_and_ignores_missing_file(tmp_path: Path) -> None:
    artifact = tmp_path / "artifact.txt"
    artifact.write_text("real bytes", encoding="utf-8")
    receipts = _receipts(
        [
            {
                "type": "fileChange",
                "id": "patch",
                "status": "completed",
                "changes": [{"path": "artifact.txt"}, {"path": "partial.tmp"}],
            }
        ],
        "turn-1",
        "completed",
        tmp_path,
    )
    artifacts = [receipt for receipt in receipts if receipt.kind == "artifact"]
    assert len(artifacts) == 1
    assert artifacts[0].artifact_path == str(artifact)
    assert artifacts[0].sha256 == hashlib.sha256(b"real bytes").hexdigest()


def test_sdk_config_disables_inherited_tools_and_experimental_api() -> None:
    config = sdk_codex_config()
    assert config.codex_bin and Path(config.codex_bin).is_file()
    assert config.experimental_api is False
    assert "notify=[]" in config.config_overrides
    assert "mcp_servers={}" in config.config_overrides
    assert "plugins={}" in config.config_overrides
    assert 'web_search="disabled"' in config.config_overrides


def test_unknown_sandbox_cannot_escalate_to_workspace_write(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="unsupported sandbox"):
        asyncio.run(
            OpenAICodexBackend(model="session-model", effort="ultra").execute(
                prompt="x",
                cwd=tmp_path,
                developer_instructions="x",
                skill_paths=[],
                sandbox="danger_full",
            )
        )


@pytest.mark.parametrize("sandbox", ["read_only", "workspace_write"])
@pytest.mark.parametrize("resume", [False, True])
@pytest.mark.parametrize("parent", [("parent-a", "medium"), ("parent-b", "ultra")])
def test_host_passes_current_settings_and_records_resolved_and_rerouted(tmp_path: Path, sandbox: str, resume: bool, parent) -> None:
    calls, traces = [], []
    events = iter([
        SimpleNamespace(method="model/rerouted", payload={"fromModel": parent[0], "toModel": "routed-model", "reason": "fixture", "threadId": "thread-test", "turnId": "turn-test"}),
        SimpleNamespace(method="item/completed", payload={"item": {"type": "agentMessage", "text": "done", "phase": "final_answer"}}),
        SimpleNamespace(method="turn/completed", payload={"turn": {"status": "completed"}}),
    ])

    class Client:
        async def request(self, method, params, response_model):
            calls.append(("start" if method == "thread/start" else "resume", params))
            if method == "thread/resume":
                assert params["threadId"] == "thread-test"
            return response_model.model_validate({
                "thread": {"id": "thread-test", "turns": [{"items": [{"type": "subAgentActivity", "kind": "completed"}]}]},
                "model": parent[0], "reasoningEffort": parent[1],
            })

        async def turn_start(self, thread_id, inputs, params):
            assert thread_id == "thread-test" and inputs[0]["text"] == "test"
            calls.append(("turn", params))
            return SimpleNamespace(turn=SimpleNamespace(id="turn-test"))

        async def next_turn_notification(self, turn_id):
            assert turn_id == "turn-test"
            return next(events)

        def unregister_turn_notifications(self, turn_id):
            calls.append(("unregister", turn_id))

    backend = OpenAICodexBackend(model=parent[0], effort=parent[1])
    backend._codex = Client()
    result = asyncio.run(backend.execute(
        prompt="test", cwd=tmp_path, developer_instructions="test", skill_paths=[],
        thread_id="thread-test" if resume else None, sandbox=sandbox,
        trace_callback=lambda event, payload: traces.append((event, payload)),
    ))
    assert [kind for kind, _ in calls] == ["resume" if resume else "start", "turn", "unregister"]
    assert calls[0][1]["sandbox"] == ("read-only" if sandbox == "read_only" else "workspace-write")
    assert calls[1][1]["sandboxPolicy"]["type"] == ("readOnly" if sandbox == "read_only" else "workspaceWrite")
    for _, params in calls[:2]:
        assert params["approvalPolicy"] == "never" and params["model"] == parent[0]
    assert calls[0][1]["config"]["model_reasoning_effort"] == parent[1]
    assert calls[1][1]["effort"] == parent[1]
    assert result.model_configuration["requested"] == result.model_configuration["resolved"] == {"model": parent[0], "reasoning_effort": parent[1]}
    assert result.model_configuration["reroutes"][0]["toModel"] == "routed-model"
    assert traces[0][0] == "model/resolved"
    assert traces[1][1]["reroute"]["toModel"] == "routed-model"
    assert result.final_response == "done"


def test_sdk_effort_preserves_new_session_values():
    from openai_codex.generated.v2_all import ReasoningEffort
    assert ReasoningEffort("ultra").value == "ultra"


def test_backend_requires_explicit_nonempty_model_and_effort():
    with pytest.raises(TypeError):
        OpenAICodexBackend()
    for model, effort in [("", "ultra"), ("model", " ")]:
        with pytest.raises(ValueError):
            OpenAICodexBackend(model=model, effort=effort)


def test_sdk_config_fails_when_current_cli_is_missing(monkeypatch):
    monkeypatch.setattr("ai_research_harness.sdk_adapter.shutil.which", lambda _: None)
    with pytest.raises(FileNotFoundError, match="Codex CLI is required"):
        sdk_codex_config()


@pytest.mark.parametrize("resume", [False, True])
@pytest.mark.parametrize("resolved", [
    {"model": "other-model", "reasoningEffort": "ultra"},
    {"model": "session-model", "reasoningEffort": "medium"},
    {"model": "session-model", "reasoningEffort": None},
])
def test_mismatched_or_unverified_configuration_stops_before_generation(tmp_path, resume, resolved):
    calls, traces = [], []

    class Client:
        async def request(self, method, params, response_model):
            calls.append(method)
            return response_model.model_validate({"thread": {"id": "thread-test"}, **resolved})

        async def turn_start(self, *args, **kwargs):
            pytest.fail("a mismatched or unverified configuration must not start a turn")

    backend = OpenAICodexBackend(model="session-model", effort="ultra")
    backend._codex = Client()
    with pytest.raises(ValueError, match="unverified|mismatch"):
        asyncio.run(backend.execute(
            prompt="test", cwd=tmp_path, developer_instructions="test", skill_paths=[],
            thread_id="thread-test" if resume else None,
            trace_callback=lambda event, payload: traces.append((event, payload)),
        ))
    assert calls == ["thread/resume" if resume else "thread/start"]
    assert traces[0][1]["resolved"]["reasoning_effort"] == resolved["reasoningEffort"]


def test_sdk_raw_notification_payloads_preserve_new_subagent_items(tmp_path):
    from openai_codex.models import Notification, UnknownNotification

    item = {"id": "child-event", "type": "subAgentActivity", "kind": "completed", "agentThreadId": "child"}
    events = iter([
        Notification("item/completed", UnknownNotification({"threadId": "thread-test", "turnId": "turn-test", "item": item})),
        Notification("item/completed", UnknownNotification({"item": {"type": "agentMessage", "text": "OK", "phase": "final_answer"}})),
        Notification("turn/completed", UnknownNotification({"turn": {"id": "turn-test", "status": "completed"}})),
    ])

    class Client:
        async def request(self, method, params, response_model):
            return response_model.model_validate({"thread": {"id": "thread-test"}, "model": "session-model", "reasoningEffort": "ultra"})

        async def turn_start(self, *args, **kwargs):
            return SimpleNamespace(turn=SimpleNamespace(id="turn-test"))

        async def next_turn_notification(self, turn_id):
            return next(events)

        def unregister_turn_notifications(self, turn_id):
            assert turn_id == "turn-test"

    backend = OpenAICodexBackend(model="session-model", effort="ultra")
    backend._codex = Client()
    result = asyncio.run(backend.execute(prompt="test", cwd=tmp_path, developer_instructions="test", skill_paths=[]))
    assert result.status == "completed" and result.final_response == "OK"
    assert item in result.completed_items
