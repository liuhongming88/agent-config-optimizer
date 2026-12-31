from __future__ import annotations

import importlib.util
import json
from datetime import datetime, timezone
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "inspect_run_health.py"
sys.path.insert(0, str(SCRIPT.parent))
SPEC = importlib.util.spec_from_file_location("inspect_run_health", SCRIPT)
MODULE = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
SPEC.loader.exec_module(MODULE)


def state() -> dict:
    return {
        "schema_version": 1,
        "run_id": "run-001",
        "plan_sha256": "a" * 64,
        "status": "running",
        "created_at": "2026-12-29T10:00:00+00:00",
        "updated_at": "2026-12-29T10:09:00+00:00",
        "heartbeat_at": "2026-12-29T10:09:30+00:00",
        "last_progress_at": "2026-12-29T10:05:00+00:00",
        "deadline": "2026-12-29T11:00:00+00:00",
        "revision": 4,
        "resume_count": 1,
        "host": {"id": "codex", "version": "0.180.0"},
        "workers": [{"id": "worker-a", "status": "running", "attempts": 1, "evidence": ["checkpoint-4"]}],
        "stop_reason": None,
    }


NOW = datetime(2026, 12, 29, 10, 10, tzinfo=timezone.utc)


class InspectRunHealthTests(unittest.TestCase):
    def test_fresh_state_only_reports_snapshot_freshness(self) -> None:
        report = MODULE.inspect(state(), NOW)
        self.assertEqual(report["verdict"], "STATE_FRESH")
        self.assertEqual(report["process_alive"], "NOT_CHECKED")
        self.assertEqual(report["evidence_quality"], "state_claim_only")

    def test_stale_heartbeat_is_reported(self) -> None:
        item = state()
        item["heartbeat_at"] = "2026-12-29T10:00:00+00:00"
        report = MODULE.inspect(item, NOW)
        self.assertEqual(report["verdict"], "STALE_HEARTBEAT")
        self.assertIn("heartbeat_stale", report["findings"])

    def test_no_progress_with_fresh_heartbeat_is_separate_signal(self) -> None:
        item = state()
        item["last_progress_at"] = "2026-12-29T09:00:00+00:00"
        report = MODULE.inspect(item, NOW)
        self.assertEqual(report["verdict"], "NO_PROGRESS")
        self.assertNotIn("heartbeat_stale", report["findings"])

    def test_deadline_equality_is_expired(self) -> None:
        item = state()
        item["deadline"] = NOW.isoformat()
        report = MODULE.inspect(item, NOW)
        self.assertEqual(report["verdict"], "DEADLINE_EXCEEDED")
        self.assertEqual(report["deadline_remaining_seconds"], 0)

    def test_paused_state_is_not_active_even_when_heartbeat_is_old(self) -> None:
        item = state()
        item["status"] = "paused"
        item["heartbeat_at"] = "2026-12-29T08:00:00+00:00"
        self.assertEqual(MODULE.inspect(item, NOW)["verdict"], "NOT_ACTIVE")

    def test_completed_state_is_not_active(self) -> None:
        item = state()
        item["status"] = "completed"
        self.assertEqual(MODULE.inspect(item, NOW)["verdict"], "NOT_ACTIVE")

    def test_future_heartbeat_is_clock_skew(self) -> None:
        item = state()
        item["heartbeat_at"] = "2026-12-29T10:12:00+00:00"
        self.assertEqual(MODULE.inspect(item, NOW)["verdict"], "CLOCK_SKEW")

    def test_custom_threshold_boundary_is_inclusive(self) -> None:
        report = MODULE.inspect(state(), NOW, heartbeat_stale_seconds=30, progress_stale_seconds=300)
        self.assertEqual(report["verdict"], "STATE_FRESH")

    def test_inspection_does_not_mutate_state_object(self) -> None:
        item = state()
        before = json.dumps(item, sort_keys=True)
        MODULE.inspect(item, NOW)
        self.assertEqual(json.dumps(item, sort_keys=True), before)

    def test_cli_fresh_report_exits_zero_and_emits_json(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "state.json"
            path.write_text(json.dumps(state()), encoding="utf-8")
            before = path.read_bytes()
            result = subprocess.run(
                [sys.executable, str(SCRIPT), str(path), "--now", NOW.isoformat()],
                text=True, capture_output=True, check=False,
            )
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            report = json.loads(result.stdout)
            self.assertEqual(report["verdict"], "STATE_FRESH")
            self.assertEqual(path.read_bytes(), before)

    def test_cli_malformed_json_returns_two(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "state.json"
            path.write_text("{bad", encoding="utf-8")
            result = subprocess.run([sys.executable, str(SCRIPT), str(path)], text=True, capture_output=True, check=False)
            self.assertEqual(result.returncode, 2)

    def test_cli_invalid_state_returns_one(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "state.json"
            path.write_text(json.dumps({"schema_version": 1}), encoding="utf-8")
            result = subprocess.run([sys.executable, str(SCRIPT), str(path)], text=True, capture_output=True, check=False)
            self.assertEqual(result.returncode, 1)

    def test_cli_naive_now_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "state.json"
            path.write_text(json.dumps(state()), encoding="utf-8")
            result = subprocess.run(
                [sys.executable, str(SCRIPT), str(path), "--now", "2026-12-29T10:10:00"],
                text=True, capture_output=True, check=False,
            )
            self.assertEqual(result.returncode, 2)


if __name__ == "__main__":
    unittest.main()
