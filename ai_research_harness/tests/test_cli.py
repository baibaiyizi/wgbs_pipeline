import asyncio
import pytest
from pathlib import Path

from ai_research_harness.cli import build_parser, async_main


def test_cli_surface() -> None:
    parser = build_parser()
    assert parser.parse_args(["doctor"]).command == "doctor"
    assert parser.parse_args(["doctor", "--offline"]).offline is True
    args = parser.parse_args(["run", "--project", "/tmp/project", "--prompt", "audit", "--model", "session-model", "--effort", "ultra"])
    assert args.prompt == "audit"
    args = parser.parse_args(["evolve", "--project", "/tmp/project", "--run-id", "r", "--model", "session-model", "--effort", "ultra"])
    assert args.scope == "project" and args.concurrency == 3
    args = parser.parse_args(["gate", "--candidate", "recuris-v1", "--model", "session-model", "--effort", "ultra"])
    assert args.scope == "global"


@pytest.mark.parametrize("command", [
    ["run", "--project", "/tmp/project", "--prompt", "x"],
    ["resume", "--project", "/tmp/project", "--run-id", "r"],
    ["evolve", "--project", "/tmp/project", "--run-id", "r"],
    ["gate", "--candidate", "c"],
])
def test_live_commands_require_explicit_model_and_effort(command):
    for suffix in ([], ["--model", "session-model"], ["--effort", "ultra"]):
        with pytest.raises(SystemExit):
            build_parser().parse_args(command + suffix)


def test_online_doctor_requires_explicit_model_and_effort():
    with pytest.raises(SystemExit):
        asyncio.run(async_main(["doctor"]))
