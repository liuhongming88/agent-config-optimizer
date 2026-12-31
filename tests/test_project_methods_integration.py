from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]
SKILL = (ROOT / "SKILL.md").read_text(encoding="utf-8")
AUTHORITY = (ROOT / "references" / "authority-map.md").read_text(encoding="utf-8")
ORCHESTRATION = (ROOT / "references" / "full-chain-orchestration.md").read_text(encoding="utf-8")
MODULE = (ROOT / "modules" / "project-goals-design-research.md").read_text(encoding="utf-8")


class ProjectMethodsIntegrationTests(unittest.TestCase):
    def test_all_three_aliases_route_to_one_on_demand_module(self) -> None:
        for alias in ("/project-goals", "/design-principles", "/empirical-research"):
            self.assertIn(alias, SKILL)
            self.assertIn(alias, MODULE)
        self.assertIn("modules/project-goals-design-research.md", SKILL)
        self.assertIn("按需选择", AUTHORITY)
        self.assertIn("modules/project-goals-design-research.md", ORCHESTRATION)

    def test_research_is_conditional_and_does_not_claim_significance_without_evidence(self) -> None:
        self.assertIn("不要求每个项目都做正式实验", MODULE)
        self.assertIn("不伪称统计显著", MODULE)
        self.assertIn("UNKNOWN", MODULE)

    def test_success_criteria_reuse_existing_task_record(self) -> None:
        self.assertIn("写入现有 `TaskRecord`", MODULE)
        self.assertIn("成功判据写回 `TaskRecord`", SKILL)
        self.assertIn("不重复建立验收系统", SKILL)


if __name__ == "__main__":
    unittest.main()
