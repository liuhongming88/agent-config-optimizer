from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]
MODULE = (ROOT / "modules" / "long-task-manager.md").read_text(encoding="utf-8")
SKILL = (ROOT / "SKILL.md").read_text(encoding="utf-8")
RUNTIME = (ROOT / "bundled" / "multi-agent-loop" / "scripts" / "runtime" / "codex_auto_resume.py").read_text(encoding="utf-8")


class LongTaskManagerIntegrationTests(unittest.TestCase):
    def test_external_state_and_six_checkpoints_are_routed_without_parallel_state(self) -> None:
        for checkpoint in ("CP1", "CP2", "CP3", "CP4", "CP5", "CP6"):
            self.assertIn(checkpoint, MODULE)
        self.assertIn("TaskRecord", MODULE)
        self.assertIn("optimization_ledger", MODULE)
        self.assertIn("`GOAL.md`", MODULE)
        self.assertIn("平行验收合同", MODULE)
        self.assertIn("modules/long-task-manager.md", SKILL)

    def test_human_gates_are_preserved(self) -> None:
        for phrase in ("删除数据", "生产部署", "产生费用", "不可逆操作"):
            self.assertIn(phrase, MODULE)

    def test_runtime_has_one_definition_for_each_logon_helper(self) -> None:
        for name in ("_task_name", "_run_logon_task_helper", "_install_logon_task", "_remove_logon_task"):
            self.assertEqual(RUNTIME.count(f"def {name}("), 1)


if __name__ == "__main__":
    unittest.main()
