import sys
import unittest
from pathlib import Path
from unittest.mock import patch
from subprocess import CompletedProcess

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from software_install import ABSENT, deploy


class SoftwareTests(unittest.TestCase):
    def simulate(self, codes, apply=True, **opts):
        with patch("software_install.subprocess.run", side_effect=[CompletedProcess([], c) for c in codes]) as run:
            result = deploy("winget.exe", "Vendor.Example", apply=apply, **opts)
        self.calls = [c.args[0] for c in run.call_args_list]
        return result

    def test_preview_only(self):
        self.assertEqual(self.simulate([ABSENT, 0], False), "PREVIEW")
        self.assertEqual([c[1] for c in self.calls], ["list", "show"])

    def test_present_no_upgrade(self):
        self.assertEqual(self.simulate([0]), "PRESENT")
        self.assertEqual(len(self.calls), 1)
        self.assertEqual(self.simulate([0], version="2"), "PRESENT_CHECK_VERSION")

    def test_install_and_recheck(self):
        self.assertEqual(self.simulate([ABSENT - 2**32, 0, 0, 0]), "INSTALLED")
        self.assertEqual([c[1] for c in self.calls], ["list", "show", "install", "list"])
        self.assertIn("--no-upgrade", self.calls[2])
        self.assertTrue(all("--exact" in c for c in self.calls))

    def test_stop_on_failure(self):
        for codes, expected in [([1], "INVENTORY_UNKNOWN"), ([ABSENT, 2], "SOURCE_UNAVAILABLE"),
                                ([ABSENT, 0, 3], "RECHECK_REQUIRED"), ([ABSENT, 0, 0, ABSENT], "NOT_VERIFIED")]:
            self.assertTrue(self.simulate(codes).startswith(expected))
            self.assertEqual(len(self.calls), len(codes))

    def test_reject_invalid_id(self):
        for name in ["--help", "X Y", "a;echo", "../file", "https://example.org"]:
            with self.assertRaises(ValueError):
                deploy("winget", name)

    def test_routing(self):
        self.assertIn("modules/software-install.md", (ROOT/"SKILL.md").read_text("utf8"))
        self.assertTrue((ROOT/"modules/software-install.md").is_file())
