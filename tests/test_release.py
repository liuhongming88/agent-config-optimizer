import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "bundled/multi-agent-loop/scripts"


class ReleaseTests(unittest.TestCase):
    def test_clean_install(self):
        with tempfile.TemporaryDirectory(prefix="clean profile ") as home:
            output = Path(home) / "replay"
            env = dict(os.environ, USERPROFILE=home, HOME=home, CODEX_HOME=home)
            p = subprocess.run([sys.executable, str(ROOT / "scripts/e2e_replay.py"), "--output", str(output)],
                               cwd=home, env=env, capture_output=True, timeout=90)
            self.assertEqual(p.returncode, 0, p.stderr)

    def test_portable_paths_and_table(self):
        for path in [ROOT / "SKILL.md", *SCRIPTS.rglob("*.ps1")]:
            self.assertNotRegex(path.read_text("utf8"), r"(?i)[a-z]:[\\/]users[\\/]")
        rows = (ROOT / "references/authority-map.md").read_text("utf8").splitlines()
        for row in rows:
            if row.startswith("|"):
                self.assertEqual(row.count("|"), 4, row)

    @unittest.skipUnless(os.name == "nt", "Windows")
    def test_supervisor_with_local_stub(self):
        shell = shutil.which("pwsh.exe") or shutil.which("powershell.exe")
        with tempfile.TemporaryDirectory(prefix="codex smoke ") as folder:
            root = Path(folder)
            state = root / "smoke.state.json"
            (root / "codex.ps1").write_text(
                """if ($args[1] -eq 'resume' -and $args[3] -eq 'local-stub') {exit 0}
if ($args[0] -ne 'exec' -or $args[1] -ne '--json' -or $args[-1] -ne 'local smoke') {exit 7}
Write-Output '{"type":"thread.started","thread_id":"local-stub"}'
exit 7
""", encoding="ascii")
            env = dict(os.environ, PATH=os.pathsep.join([folder, os.path.dirname(shell), os.path.dirname(shutil.which("powershell.exe")), os.path.join(os.environ["SystemRoot"], "System32")]))
            p = subprocess.run([shell, "-NoProfile", "-File", str(SCRIPTS / "start_codex_longrun.ps1"),
                                "-Workspace", folder, "-PythonPath", sys.executable, "-StatePath", str(state),
                                "-MaxRestarts", "1", "-Prompt", "local smoke"],
                               env=env, cwd=folder, capture_output=True, timeout=40)
            self.assertEqual(p.returncode, 0, (p.stderr, p.stdout))
            record = json.loads(state.read_text("utf8"))
            self.assertEqual(record["session_id"], "local-stub")
            self.assertEqual(record["status"], "awaiting_review")
            self.assertEqual(record["restart_count"], 1)
            self.assertFalse(record["install_logon_task"])

    def test_fresh_install_and_integrity(self):
        import hashlib
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            source = root / "source"
            parent = root / "skills"
            files = ["SKILL.md", "scripts/install.py", "scripts/config_recovery.py"]
            (source / "scripts").mkdir(parents=True)
            for name in files:
                shutil.copyfile(ROOT / name, source / name)
            sums = "".join(hashlib.sha256((source/name).read_bytes()).hexdigest() + "  " + name + "\n" for name in files)
            manifest = source / "SHA256SUMS"
            command = [sys.executable, "-I", str(source / "scripts/install.py"), "--skills-dir", str(parent)]
            for content in [sums.replace("SKILL.md", "../SKILL.md"), "x"+sums]:
                manifest.write_text(content, "utf8")
                self.assertNotEqual(subprocess.run(command, capture_output=True).returncode, 0)
                self.assertFalse(parent.exists())
            manifest.write_text(sums, "utf8")
            self.assertEqual(subprocess.run(command, capture_output=True).returncode, 0)
            installed = parent / "agent-config-optimizer/SKILL.md"
            installed.write_text("local", "utf8")
            self.assertNotEqual(subprocess.run(command, capture_output=True).returncode, 0)
            self.assertEqual(installed.read_text("utf8"), "local")
