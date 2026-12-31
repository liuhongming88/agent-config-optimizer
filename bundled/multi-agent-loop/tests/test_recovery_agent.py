import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "runtime" / "recover_all_codex_runs.py"


class RecoveryAgentTests(unittest.TestCase):
    def test_empty_state_directory_is_success(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            result = subprocess.run([sys.executable, str(SCRIPT), "--state-dir", folder], capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)

    def test_running_state_without_session_is_not_started(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            state = Path(folder) / "run.state.json"
            state.write_text(json.dumps({"status": "running", "workspace": folder}), encoding="utf-8")
            result = subprocess.run([sys.executable, str(SCRIPT), "--state-dir", folder], capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn('"recovered": []', result.stdout)


if __name__ == "__main__":
    unittest.main()
