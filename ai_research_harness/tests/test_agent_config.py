from __future__ import annotations

from collections import Counter
import os
from pathlib import Path

import pytest

from ai_research_harness.cli import configuration_checks
from ai_research_harness.gate import load_qualification_tasks
from ai_research_harness.runtime import ASSETS, HARNESS_CONTRACTS, SCI_ROLES, agent_directory, load_agent_config
from tests.fakes import write_agent_configs


def test_installed_or_selected_sci_roles_load_without_retired_entrypoints() -> None:
    directory = agent_directory()
    paths = sorted(directory.glob("sci*.toml"))
    configs = [load_agent_config(path.stem, directory) for path in paths]
    assert {config["name"] for config in configs} == SCI_ROLES
    assert len(configs) == 21
    assert not list(directory.glob("ai_research*.toml"))
    assert all("model" not in config and "model_reasoning_effort" not in config for config in configs)


@pytest.mark.parametrize("missing", HARNESS_CONTRACTS)
def test_missing_harness_contract_stops_loading(tmp_path: Path, missing: str) -> None:
    directory = write_agent_configs(tmp_path / "agents")
    (directory / missing).unlink()
    with pytest.raises(FileNotFoundError, match=missing):
        load_agent_config("sci", directory)


def test_selected_agent_dir_and_name_are_verified(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    directory = write_agent_configs(tmp_path / "agents")
    monkeypatch.setenv("SCI_AGENT_DIR", str(directory))
    assert agent_directory() == directory.resolve()
    assert "fixture instruction for sci_memory_evolver" in load_agent_config("sci_memory_evolver")["developer_instructions"]
    default = Path(os.environ.get("CODEX_HOME", Path.home() / ".codex")).expanduser() / "agents"
    (directory / "sci_core_contract.md").write_text(f"Load {default}/sci_analysis_contract.md")
    instructions = load_agent_config("sci")["developer_instructions"]
    assert f"{directory}/sci_analysis_contract.md" in instructions
    assert str(default) not in instructions
    path = directory / "sci.toml"
    path.write_text(path.read_text().replace('name = "sci"', 'name = "incorrect"'))
    with pytest.raises(ValueError, match="name does not match"):
        load_agent_config("sci")


def test_doctor_requires_unified_index_and_ai_routes(tmp_path: Path) -> None:
    directory = write_agent_configs(tmp_path / "agents")
    learning = tmp_path / "learning"
    for relative in ("README.md", "index.md", "methods_index.md", "ai/playbooks/README.md"):
        path = learning / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("fixture learning entry")
    assert all(check["passed"] for check in configuration_checks(directory, learning))
    (learning / "index.md").unlink()
    (learning / "ai/index.md").write_text("retired separate index")
    checks = {check["check"]: check for check in configuration_checks(directory, learning)}
    assert not checks["learning:index.md"]["passed"]
    (directory / "ai_research.toml").write_text('name = "ai_research"')
    checks = {check["check"]: check for check in configuration_checks(directory, learning)}
    assert not checks["retired-agent-configs"]["passed"]


def test_frozen_qualification_distribution() -> None:
    tasks = load_qualification_tasks(ASSETS / "evals" / "frozen_qualification.yaml")
    assert len(tasks) == 32
    assert Counter(task.domain for task in tasks) == {
        "evidence": 8,
        "empirical_ml": 8,
        "reproducibility": 4,
        "systems": 3,
        "theory": 3,
        "security": 3,
        "hci": 3,
    }
    assert len({task.task_id for task in tasks}) == 32
    assert all(task.gold_fragments for task in tasks)
