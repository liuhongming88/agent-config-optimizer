from __future__ import annotations

import importlib.util
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "validate_state.py"
SPEC = importlib.util.spec_from_file_location("validate_state", SCRIPT)
MODULE = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
SPEC.loader.exec_module(MODULE)


def state() -> dict:
    return {
        "schema_version": 1,
        "run_id": "run-001",
        "plan_sha256": "a" * 64,
        "status": "running",
        "created_at": "2026-12-29T10:00:00+08:00",
        "updated_at": "2026-12-29T10:01:00+08:00",
        "heartbeat_at": "2026-12-29T10:01:00+08:00",
        "last_progress_at": "2026-12-29T10:00:30+08:00",
        "deadline": "2026-12-30T10:00:00+08:00",
        "revision": 2,
        "resume_count": 0,
        "host": {"id": "codex", "version": "0.180.0"},
        "workers": [{"id": "worker-a", "status": "running", "attempts": 1, "evidence": ["tests pending"]}],
        "stop_reason": None,
    }


class ValidateStateTests(unittest.TestCase):
    def test_accepts_valid_running_state(self) -> None:
        self.assertEqual(MODULE.validate(state()), [])

    def test_rejects_missing_timezone(self) -> None:
        item = state()
        item["heartbeat_at"] = "2026-12-29T10:01:00"
        self.assertTrue(any("heartbeat_at" in error for error in MODULE.validate(item)))

    def test_rejects_invalid_plan_digest(self) -> None:
        item = state()
        item["plan_sha256"] = "abc"
        self.assertTrue(any("plan_sha256" in error for error in MODULE.validate(item)))

    def test_rejects_duplicate_worker_ids(self) -> None:
        item = state()
        item["workers"].append(dict(item["workers"][0]))
        self.assertTrue(any("duplicate worker id" in error for error in MODULE.validate(item)))

    def test_blocked_requires_stop_reason(self) -> None:
        item = state()
        item["status"] = "blocked"
        self.assertTrue(any("require stop_reason" in error for error in MODULE.validate(item)))

    def test_rejects_negative_revision(self) -> None:
        item = state()
        item["revision"] = -1
        self.assertTrue(any("revision" in error for error in MODULE.validate(item)))

    def test_rejects_boolean_attempt_count(self) -> None:
        item = state()
        item["workers"][0]["attempts"] = True
        self.assertTrue(any("attempts" in error for error in MODULE.validate(item)))


if __name__ == "__main__":
    unittest.main()
