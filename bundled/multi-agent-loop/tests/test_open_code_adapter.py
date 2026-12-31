from __future__ import annotations

import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class OpenCodeAdapterTests(unittest.TestCase):
    def test_persistent_runner_documents_opencode_adapter_and_limits(self) -> None:
        text = (ROOT / "references" / "persistent-runner.md").read_text(encoding="utf-8")
        self.assertIn("## OpenCode 适配器", text)
        section = text.split("## OpenCode 适配器", 1)[1].split("\n## ", 1)[0]
        for phrase in (
            "~/.agents/skills/",
            "subagent",
            "validate_plan.py",
            "NOT_CHECKED",
            ".autonomous-task-runner/state.json",
            "不自动创建定时任务",
        ):
            self.assertIn(phrase, section)
        self.assertIn("OpenCode 适配器", (ROOT / "SKILL.md").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
