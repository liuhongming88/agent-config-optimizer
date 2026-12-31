from __future__ import annotations

import re
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
AUTHORITY_MAP = ROOT / "references" / "authority-map.md"
SKILL = ROOT / "SKILL.md"


class AuthorityMapTests(unittest.TestCase):
    def test_authority_map_is_linked_from_skill_and_referenced_files_exist(self) -> None:
        authority = AUTHORITY_MAP.read_text(encoding="utf-8")
        skill = SKILL.read_text(encoding="utf-8")
        self.assertIn("references/authority-map.md", skill)

        references = re.findall(r"`((?:references|modules|scripts)/[^`]+)`", authority)
        self.assertGreaterEqual(len(references), 16)
        missing = [path for path in references if not (ROOT / path).is_file()]
        self.assertEqual(missing, [])


if __name__ == "__main__":
    unittest.main()
