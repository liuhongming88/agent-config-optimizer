from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]
SKILL = (ROOT / "SKILL.md").read_text(encoding="utf-8")
GUIDE = (ROOT / "references" / "execution-guide.md").read_text(encoding="utf-8")
LEDGER = (ROOT / "scripts" / "optimization_ledger.py").read_text(encoding="utf-8")
RUNTIME_CLI = (ROOT / "bundled" / "multi-agent-loop" / "scripts" / "runtime" / "cli.py").read_text(encoding="utf-8")


class SkillCompactionTests(unittest.TestCase):
    def test_lightweight_loop_has_one_canonical_section(self) -> None:
        self.assertEqual(GUIDE.count("### 通用轻量执行循环"), 1)
        self.assertEqual(GUIDE.count("长任务状态使用本技能既有 `TaskRecord`"), 1)

    def test_ledger_has_one_file_evidence_builder(self) -> None:
        self.assertEqual(LEDGER.count("def file_evidence("), 1)
        self.assertEqual(LEDGER.count("file_evidence(args.evidence_file)"), 2)

    def test_runtime_cli_has_one_v2_state_loader(self) -> None:
        self.assertEqual(RUNTIME_CLI.count("def _load_v2_state("), 1)
        self.assertEqual(RUNTIME_CLI.count("_load_v2_state(state_path"), 4)


if __name__ == "__main__":
    unittest.main()
