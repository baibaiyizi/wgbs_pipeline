"""Configuration declarations and integration links, not model-behavior proofs."""
from __future__ import annotations

import csv
import os
from pathlib import Path
import re
import tomllib
import unittest

AGENT_DIR = Path(os.environ.get("SCI_AGENT_DIR", Path.home() / ".codex/agents"))
SKILL_DIR = Path(os.environ.get("SCI_SKILL_DIR", Path.home() / ".codex/skills"))
WORKSPACE = Path(__file__).resolve().parents[2]
LEARNING = WORKSPACE / "sci_learning"
ROLES = {
    "sci", "sci_evidence", "sci_analyst", "sci_evaluation", "sci_ml",
    "sci_engineer", "sci_transcriptomics", "sci_singlecell", "sci_spatialomics",
    "sci_epigenomics", "sci_metabolomics", "sci_multiomics",
    "sci_network_pharmacology", "sci_molecular_modeling", "sci_systems",
    "sci_theory", "sci_security", "sci_hci", "sci_writer", "sci_reviewer",
    "sci_memory_evolver",
}
CONTRACTS = {
    "sci_core_contract.md", "sci_analysis_contract.md", "sci_biomedical_contract.md",
    "sci_ai_contract.md", "sci_harness_contract.md", "sci_figure_contract.md",
    "sci_biomedical_figure_contract.md", "sci_article_contract.md",
    "sci_nsfc_contract.md", "sci_review_writing_contract.md",
    "sci_review_figure_contract.md", "sci_manuscript_typography_contract.md",
}


class SciAgentConfigurationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.configs = {}
        for path in sorted(AGENT_DIR.glob("sci*.toml")):
            data = tomllib.loads(path.read_text())
            if data["name"] in cls.configs:
                raise ValueError(f"Duplicate role {data['name']}")
            cls.configs[data["name"]] = data
        cls.contracts = {name: (AGENT_DIR / name).read_text() for name in CONTRACTS}
        cls.instructions = {name: data["developer_instructions"]
                            for name, data in cls.configs.items()}

    def test_exact_current_roles_without_legacy_entrypoints(self):
        self.assertEqual(set(self.configs), ROLES)
        self.assertFalse(list(AGENT_DIR.glob("ai_research*.toml")))
        self.assertFalse((AGENT_DIR / "ai_research_contract.md").exists())
        for name in ROLES:
            self.assertEqual(tomllib.loads((AGENT_DIR / f"{name}.toml").read_text())["name"], name)

    def test_runtime_model_and_supported_fields(self):
        allowed = {"name", "description", "developer_instructions"}
        for name, data in self.configs.items():
            with self.subTest(role=name):
                self.assertEqual(set(data), allowed)
                self.assertTrue(data["description"].strip())
                self.assertTrue(data["developer_instructions"].strip())

    def test_contract_and_role_graph_has_no_dangling_references(self):
        texts = dict(self.instructions) | self.contracts
        for owner, text in texts.items():
            for ref in re.findall(r"\b(sci[a-z_]*_contract\.md)\b", text):
                self.assertTrue((AGENT_DIR / ref).is_file(), (owner, ref))
            self.assertNotRegex(text, r"\bai_research(?:_\w+)?\.toml\b", owner)
        reachable = {"sci"}
        pending = ["sci"]
        while pending:
            text = texts[pending.pop()]
            refs = set(re.findall(r"\b(sci[a-z_]*_contract\.md)\b", text))
            refs |= set(re.findall(r"\b(sci(?:_[a-z]+)+)\b", text)) & ROLES
            for ref in refs & texts.keys() - reachable:
                reachable.add(ref)
                pending.append(ref)
        self.assertTrue(ROLES <= reachable, f"Unreachable roles: {ROLES - reachable}")

    def test_every_role_routes_to_shared_core(self):
        for name, text in self.instructions.items():
            self.assertIn("sci_core_contract.md", text, name)

    def test_writing_has_one_live_entry_without_retired_dependencies(self):
        entry = SKILL_DIR / "scientific-writing/SKILL.md"
        self.assertTrue(entry.is_file(), entry)
        self.assertIn("scientific-writing/SKILL.md", self.instructions["sci_writer"])
        for name in ("humanizer", "research-grants"):
            self.assertFalse((SKILL_DIR / name).exists(), name)
            self.assertFalse((SKILL_DIR / name).is_symlink(), name)
        for owner, text in (self.instructions | self.contracts).items():
            self.assertNotRegex(text, r"skills/(?:humanizer|research-grants)/", owner)

    def test_writing_conditional_references_are_resolvable(self):
        root = SKILL_DIR / "scientific-writing"
        for path in root.rglob("*.md"):
            for ref in re.findall(r"\]\(([^)]+)\)", path.read_text()):
                if ref.startswith(("http:", "https:", "/", "#", "mailto:")):
                    continue
                target = ref.split("#", 1)[0]
                self.assertTrue((path.parent / target).exists(), (path, ref))

    def test_shared_task_and_evidence_interface(self):
        core = self.contracts["sci_core_contract.md"]
        for field in ("domains", "research_family", "article_type", "knowledge_refs",
                      "claim_id", "claim", "status", "source_id", "locator", "evidence_type", "notes"):
            self.assertIn(field, core, field)
        for state in ("verified", "partial", "conflicted", "hypothesis", "unresolved"):
            self.assertIn(state, core, state)
        shared = self.contracts["sci_analysis_contract.md"]
        self.assertIn("knowledge_feedback", shared)
        self.assertNotIn("ai_research_workspace/", shared)

    def test_domains_are_loaded_by_router(self):
        text = self.instructions["sci"] + self.contracts["sci_core_contract.md"]
        for name in ("sci_biomedical_contract.md", "sci_ai_contract.md", "sci_nsfc_contract.md"):
            self.assertIn(name, text)
        self.assertIn("biomedical", text)
        self.assertIn("ai", text)

    def test_specialists_keep_domain_evidence_limits(self):
        bio = self.contracts["sci_biomedical_contract.md"]
        all_roles = "\n".join(self.instructions.values())
        for token in ("estimand", "NO-GO", "pseudobulk"):
            self.assertIn(token, bio + all_roles)
        for token in ("docking score", "单条短轨迹", "网络中心性", "最高等级确定鉴定"):
            self.assertIn(token, bio + all_roles)
        ai = self.contracts["sci_ai_contract.md"]
        for token in ("split", "预算", "泄漏", "理论", "HCI"):
            self.assertIn(token, ai)

    def test_learning_loop_has_one_registrar(self):
        text = self.instructions["sci"] + self.instructions["sci_evidence"]
        text += self.contracts["sci_core_contract.md"] + self.contracts["sci_analysis_contract.md"]
        self.assertIn("sci_learning/", text)
        self.assertIn("串行", text)
        self.assertIn("knowledge_feedback", text)
        for token in ("adopt", "adapt", "background_only", "reject", "not_run"):
            self.assertIn(token, (LEARNING / "README.md").read_text())

    def test_symmetric_library_and_shared_templates(self):
        for domain in ("biomedical", "ai"):
            for folder in ("cards", "repositories", "syntheses", "playbooks"):
                self.assertTrue((LEARNING / domain / folder).is_dir())
            self.assertTrue((LEARNING / domain / "README.md").is_file())
        for kind in ("source", "repository", "synthesis"):
            self.assertTrue((LEARNING / "_templates" / f"{kind}.md").is_file())
        for old in ("cards", "repositories", "syntheses", "playbooks", "ai/index.md", "ai/methods_index.md"):
            self.assertFalse((LEARNING / old).exists(), old)

    def test_catalogue_points_to_unique_formal_records(self):
        with (LEARNING / "catalogue.tsv").open() as handle:
            rows = list(csv.DictReader(handle, delimiter="\t"))
        self.assertTrue(rows)
        ids = [row["learning_id"] for row in rows]
        self.assertEqual(len(ids), len(set(ids)))
        for row in rows:
            self.assertTrue((LEARNING / row["card"]).is_file(), row["card"])
            self.assertIn(row["owner_domain"], {"biomedical", "ai"})

    def test_figure_rules_route_to_domain_specific_production(self):
        common = self.contracts["sci_figure_contract.md"]
        self.assertIn("sci_biomedical_figure_contract.md", common)
        self.assertIn("ai/playbooks/figures.md", common)
        bio = self.contracts["sci_biomedical_figure_contract.md"]
        for token in ("MediaBox", "deuteranopia", "validate_sci_figures.py"):
            self.assertIn(token, bio)
        self.assertTrue((AGENT_DIR / "validate_sci_figures.py").is_file())

    def test_bounded_research_and_selective_reading_are_explicit(self):
        core = self.contracts["sci_core_contract.md"]
        analysis = self.contracts["sci_analysis_contract.md"]
        harness = self.contracts["sci_harness_contract.md"]
        self.assertIn("3A", core)
        self.assertIn("3A", analysis)
        for token in ("8小时", "20次", "60分钟", "15分钟", "不设token", "systemd/cgroup", "sci_reviewer"):
            self.assertIn(token, harness)
        for role in ("sci_analyst", "sci_singlecell", "sci_transcriptomics", "sci_multiomics"):
            text = self.instructions[role]
            self.assertIn("sci_analysis_contract.md", text)
            self.assertIn("3A", text)

    def test_optional_harness_has_separate_contract(self):
        harness = self.contracts["sci_harness_contract.md"]
        for token in ("AI", "candidate", "gate", "champion"):
            self.assertIn(token, harness)
        self.assertIn("sci_harness_contract.md", self.instructions["sci_memory_evolver"])
        evolver = self.instructions["sci_memory_evolver"]
        self.assertIn("EVOLUTION_SCHEMA", evolver)
        for field in ("classification", "component", "reason", "source_failure_ids", "patch"):
            self.assertIn(field, evolver)
        self.assertNotIn("和共享契约字段", evolver)

    def test_current_user_documentation_names_only_unified_roles(self):
        docs = (WORKSPACE / "skills/skill.md").read_text()
        active = docs.split("## SCI 统一研究入口", 1)[1].split("## 全部 Skill 分类说明", 1)[0]
        for role in ROLES:
            self.assertIn(f"`{role}`", active)
        self.assertNotIn("使用 ai_research", active)
        self.assertNotIn("ai_research_evidence", active)


if __name__ == "__main__":
    unittest.main()
