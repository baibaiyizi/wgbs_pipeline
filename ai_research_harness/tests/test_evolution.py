from __future__ import annotations

import asyncio
import json
from pathlib import Path

import pytest

from ai_research_harness.evolution import _apply_declarative_patch, build_candidate, propose_candidate
from ai_research_harness.memory import load_bundle_cards
from ai_research_harness.runtime import ASSETS, HarnessRuntime
from ai_research_harness.storage import MemoryStore, RunStore, load_yaml
from tests.fakes import FakeBackend, write_agent_configs


def e_patch() -> dict:
    return {
        "classification": "patchable",
        "component": "E",
        "reason": "missing evidence skill",
        "source_failure_ids": ["evidence-03-independent-reproduction"],
        "patch": {
            "skill_id": "new-evidence-boundary",
            "domains": ["evidence"],
            "triggers": ["reproduction"],
            "anti_triggers": [],
            "sources": ["run-1"],
            "evidence_requirements": ["receipt"],
            "body": "Require a real receipt and independent protocol before claiming reproduction.",
        },
    }


def test_build_candidate_is_isolated_and_declarative(tmp_path: Path) -> None:
    store = MemoryStore(tmp_path / "memory", "global")
    store.bootstrap(ASSETS / "memory" / "base-v1")
    candidate_id = build_candidate(store=store, incumbent_id="base-v1", proposal=e_patch(), scope="global")
    assert store.champion_id() == "base-v1"
    manifest, cards = load_bundle_cards(store.candidate_dir(candidate_id))
    assert manifest.parent_version == "base-v1"
    assert [card.skill_id for card in cards] == ["new-evidence-boundary"]
    assert not list(store.candidate_dir(candidate_id).rglob("*.py"))


def test_evolution_cannot_weaken_rho_or_add_checker(tmp_path: Path) -> None:
    bundle = tmp_path / "bundle"
    from shutil import copytree

    copytree(ASSETS / "memory" / "base-v1", bundle)
    with pytest.raises(ValueError, match="cannot weaken"):
        _apply_declarative_patch(bundle, "rho", {"updates": {"conflict_policy": "prefer-new"}}, "global")
    with pytest.raises(ValueError, match="registered"):
        _apply_declarative_patch(bundle, "C", {"updates": {"goal_checks": ["run-shell"]}}, "global")


def test_evolver_loads_sci_role_read_only_and_leaves_champion(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import ai_research_harness.evolution as evolution

    directory = write_agent_configs(tmp_path / "agents")
    monkeypatch.setenv("SCI_AGENT_DIR", str(directory))
    project = tmp_path / "project"
    project.mkdir()
    run_store = RunStore(project)
    run_store.initialize()
    state = HarnessRuntime._new_state(project, "failure diagnosis")
    state.goals[0].block("test failure")
    run_store.create_run(state, "failure diagnosis")
    (run_store.run_dir(state.run_id) / "trace.jsonl").write_text("{}\n")
    memory = MemoryStore(tmp_path / "memory", "global")
    memory.bootstrap(ASSETS / "memory" / "base-v1")
    created = []

    class EvolverBackend(FakeBackend):
        def __init__(self, *, model: str, effort: str) -> None:
            super().__init__(response=json.dumps(e_patch()))
            self.model, self.effort = model, effort
            created.append(self)

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_):
            return None

    candidate, _ = asyncio.run(propose_candidate(project_root=project, run_id=state.run_id, scope="global", store=memory, backend=EvolverBackend(model="evolver-model", effort="high")))
    assert (created[0].model, created[0].effort) == ("evolver-model", "high")
    assert created[0].calls[0]["sandbox"] == "read_only"
    assert "fixture instruction for sci_memory_evolver" in created[0].calls[0]["developer_instructions"]
    assert candidate is not None and memory.candidate_dir(candidate).is_dir()
    assert memory.champion_id() == "base-v1"
