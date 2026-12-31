from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]
MODULE = (ROOT / "modules" / "codex-remote-reconnect-fixer.md").read_text(encoding="utf-8")


class CodexModelId404Tests(unittest.TestCase):
    def test_model_group_404_is_separate_from_endpoint_failure(self) -> None:
        self.assertIn("G 模型 ID 或账号组不匹配", MODULE)
        self.assertIn("model_not_found", MODULE)
        self.assertIn("活动会话当前模型", MODULE)
        self.assertIn("`config.toml` 的 `model`", MODULE)
        self.assertIn("不得因模型级 404 改动 `base_url`", MODULE)

    def test_model_probe_does_not_expose_credentials(self) -> None:
        self.assertIn("只输出 ID", MODULE)
        self.assertIn("不输出认证头、token", MODULE)
        self.assertIn("验证记录不含 token", MODULE)


if __name__ == "__main__":
    unittest.main()
