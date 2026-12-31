from __future__ import annotations

import importlib.util
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from io import StringIO
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from runtime.checkpoint import assert_workspace_unchanged, save_checkpoint, workspace_fingerprint
from runtime.dispatch import dispatchable_workers, resume_position
from runtime.lease import acquire_lease, renew_lease
from runtime.recovery import build_resume_plan
from runtime.run_state import atomic_write_state, load_state, update_with_revision
from runtime.supervisor import register_failure, should_stop
from runtime.transaction import execute_guarded_effect, record_external_effect, transition
from runtime.codex_auto_resume import _extract_session_id, _launch_and_monitor, _resolve_codex_executable, _safe_event_summary, _validate_supervisor_state

VALIDATE_SCRIPT = ROOT / "scripts" / "validate_state.py"

def base_state_v2(now: datetime) -> dict:
    return {
        "schema_version": 2,
        "run_id": "run-001",
        "plan_sha256": "a" * 64,
        "status": "running",
        "created_at": (now - timedelta(minutes=5)).isoformat(),
        "updated_at": now.isoformat(),
        "heartbeat_at": now.isoformat(),
        "last_progress_at": now.isoformat(),
        "deadline": (now + timedelta(hours=1)).isoformat(),
        "revision": 1,
        "resume_count": 0,
        "host": {"id": "codex", "version": "test"},
        "workers": [
            {"id": "done-worker", "status": "done", "attempts": 1, "evidence": ["ok"], "acceptance": ["lint"]},
            {"id": "pending-worker", "status": "pending", "attempts": 0, "evidence": [], "acceptance": ["unit-tests"]},
        ],
        "acceptance": [
            {"id": "lint", "status": "passed", "evidence": {"exit_code": 0}},
            {"id": "unit-tests", "status": "pending"},
        ],
        "stop_reason": None,
        "lease": {
            "owner_id": "owner-a",
            "epoch": 1,
            "acquired_at": (now - timedelta(minutes=2)).isoformat(),
            "renewed_at": (now - timedelta(minutes=2)).isoformat(),
            "expires_at": (now - timedelta(minutes=1)).isoformat(),
        },
        "heartbeat": {"sequence": 1, "last_seen_at": now.isoformat()},
        "progress": {"no_progress_cycles": 0, "progress_revision": 1},
        "checkpoint": {"id": "cp-old"},
        "budget": {
            "deadline": (now + timedelta(hours=1)).isoformat(),
            "max_rounds": 30,
            "current_round": 2,
            "max_no_progress_cycles": 3,
        },
        "failure": {"fingerprint": None, "same_cause_count": 0, "last_error": None},
        "transaction": {"id": "txn-1", "stage": "verify"},
        "external_effects": [
            {"idempotency_key": "already-done", "kind": "external_write", "status": "committed"}
        ],
        "strategy_id": "strategy-1",
    }

class RuntimeV2Tests(unittest.TestCase):
    def test_auto_resume_extracts_only_started_session_id(self) -> None:
        self.assertEqual(_extract_session_id('{"type":"thread.started","thread_id":"thread-123"}'), "thread-123")
        self.assertIsNone(_extract_session_id('{"type":"response.output_text.delta","delta":"private text"}'))
        summary = _safe_event_summary('{"type":"response.output_text.delta","delta":"private text"}')
        self.assertNotIn("private text", summary)

    def test_auto_resume_persists_absolute_codex_launcher_on_windows(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            script = Path(folder) / "npm" / "codex.ps1"
            script.parent.mkdir(parents=True)
            script.write_text("# fixture", encoding="utf-8")
            with patch("runtime.codex_auto_resume.os") as system, patch("runtime.codex_auto_resume.shutil.which", return_value=None):
                system.name = "nt"
                system.environ = {"APPDATA": folder}
                self.assertEqual(_resolve_codex_executable("codex"), str(script))

    def test_auto_resume_fails_closed_without_session_or_with_uncertain_effect(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            state = {
                "schema": "codex-auto-resume-v1", "status": "running", "workspace": str(root),
                "session_id": None, "max_restarts": 3, "restart_count": 0, "external_effects": [],
            }
            with self.assertRaisesRegex(ValueError, "session ID"):
                _validate_supervisor_state(state)
            state["session_id"] = "thread-123"
            state["external_effects"] = [{"status": "uncertain"}]
            with self.assertRaisesRegex(RuntimeError, "uncertain"):
                _validate_supervisor_state(state)

    def test_auto_resume_restarts_same_session_after_child_crash(self) -> None:
        class FakeProcess:
            def __init__(self, lines: list[str], code: int, pid: int):
                self.stdout = StringIO("".join(lines))
                self.code = code
                self.pid = pid

            def wait(self) -> int:
                return self.code

        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            state_path = root / "state.json"
            state = {
                "schema": "codex-auto-resume-v1", "run_id": "r1", "status": "running",
                "workspace": str(root), "session_id": None, "codex_executable": "fake-codex",
                "launch_mode": "start", "child_pid": None, "restart_count": 0,
                "max_restarts": 2, "external_effects": [],
            }
            created = []
            def fake_popen(argv, **kwargs):
                created.append(argv)
                if len(created) == 1:
                    return FakeProcess(['{"type":"thread.started","thread_id":"thread-fixture"}\n'], 17, 111)
                return FakeProcess(['{"type":"thread.started","thread_id":"thread-fixture"}\n'], 0, 222)
            with patch("runtime.codex_auto_resume.subprocess.Popen", side_effect=fake_popen), patch("runtime.codex_auto_resume.time.sleep"):
                code = _launch_and_monitor(state_path, state, ["fake-codex", "exec", "--json"],
                    log_path=root / "events.log", restart_delay=0)
            self.assertEqual(code, 0)
            self.assertEqual(len(created), 2)
            self.assertIn("resume", created[1])
            self.assertIn("thread-fixture", created[1])
            final = load_state(state_path)
            self.assertEqual(final["session_id"], "thread-fixture")
            self.assertEqual(final["restart_count"], 1)
            self.assertEqual(final["status"], "awaiting_review")

    def test_cli_checkpoint_then_resume_round_trip(self) -> None:
        now = datetime.now(timezone.utc)
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            state_path = root / "state.json"
            workspace = root / "workspace.txt"
            workspace.write_text("baseline", encoding="utf-8")
            atomic_write_state(state_path, base_state_v2(now))
            scripts_dir = ROOT / "scripts"
            checkpoint = subprocess.run(
                [
                    sys.executable, "-m", "runtime.cli", "checkpoint",
                    "--state", str(state_path),
                    "--checkpoint-dir", str(root / "checkpoints"),
                    "--id", "cp-cli",
                    "--workspace", str(workspace),
                    "--completed-acceptance", "lint",
                    "--pending-acceptance", "unit-tests",
                ],
                cwd=scripts_dir,
                text=True,
                capture_output=True,
                check=False,
            )
            self.assertEqual(checkpoint.returncode, 0, checkpoint.stdout + checkpoint.stderr)
            checkpoint_path = root / "checkpoints" / "cp-cli.json"
            resumed = subprocess.run(
                [
                    sys.executable, "-m", "runtime.cli", "resume",
                    "--state", str(state_path),
                    "--checkpoint", str(checkpoint_path),
                    "--workspace", str(workspace),
                    "--owner-id", "owner-cli",
                    "--old-owner-stopped",
                ],
                cwd=scripts_dir,
                text=True,
                capture_output=True,
                check=False,
            )
            self.assertEqual(resumed.returncode, 0, resumed.stdout + resumed.stderr)
            plan = json.loads(resumed.stdout)
            self.assertEqual(plan["resume_from"], "pending-worker")
            self.assertEqual(load_state(state_path)["lease"]["owner_id"], "owner-cli")

    def test_two_processes_cannot_both_resume_same_run(self) -> None:
        now = datetime.now(timezone.utc)
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            state_path = root / "state.json"
            workspace = root / "workspace.txt"
            workspace.write_text("baseline", encoding="utf-8")
            atomic_write_state(state_path, base_state_v2(now))
            created = subprocess.run([
                sys.executable, "-m", "runtime.cli", "checkpoint", "--state", str(state_path),
                "--checkpoint-dir", str(root / "checkpoints"), "--id", "cp-race",
                "--workspace", str(workspace),
            ], cwd=ROOT / "scripts", text=True, capture_output=True, check=False)
            self.assertEqual(created.returncode, 0, created.stdout + created.stderr)
            checkpoint_path = root / "checkpoints" / "cp-race.json"
            command = [sys.executable, "-m", "runtime.cli", "resume", "--state", str(state_path),
                "--checkpoint", str(checkpoint_path), "--workspace", str(workspace),
                "--owner-id", "racing-owner", "--old-owner-stopped"]
            processes = [subprocess.Popen(command, cwd=ROOT / "scripts", text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE) for _ in range(2)]
            results = [process.communicate(timeout=10) + (process.returncode,) for process in processes]
            self.assertEqual(sum(code == 0 for _, _, code in results), 1, results)
            self.assertEqual(sum(code != 0 for _, _, code in results), 1, results)

    def test_cli_refuses_resume_without_old_owner_confirmation(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            state_path = root / "state.json"
            now = datetime.now(timezone.utc)
            atomic_write_state(state_path, base_state_v2(now))
            result = subprocess.run(
                [
                    sys.executable, "-m", "runtime.cli", "resume",
                    "--state", str(state_path),
                    "--checkpoint", str(root / "missing.json"),
                    "--workspace", str(root),
                    "--owner-id", "owner-cli",
                ],
                cwd=ROOT / "scripts",
                text=True,
                capture_output=True,
                check=False,
            )
            self.assertEqual(result.returncode, 2)
            self.assertIn("--old-owner-stopped", result.stderr)

    def test_atomic_write_and_revision_guard(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "state.json"
            atomic_write_state(path, {"revision": 1, "value": "a"})
            updated = update_with_revision(path, 1, lambda state: {**state, "value": "b"})
            self.assertEqual(updated["revision"], 2)
            self.assertEqual(load_state(path)["value"], "b")
            with self.assertRaises(RuntimeError):
                update_with_revision(path, 1, lambda state: state)

    def test_double_supervisor_blocked_until_lease_expires(self) -> None:
        now = datetime(2026, 12, 29, 12, 0, tzinfo=timezone.utc)
        state = {}
        acquire_lease(state, "owner-a", 60, now)
        with self.assertRaises(RuntimeError):
            acquire_lease(state, "owner-b", 60, now + timedelta(seconds=10))
        acquire_lease(state, "owner-b", 60, now + timedelta(seconds=61))
        self.assertEqual(state["lease"]["owner_id"], "owner-b")
        self.assertEqual(state["lease"]["epoch"], 2)

    def test_stale_epoch_cannot_renew(self) -> None:
        now = datetime(2026, 12, 29, 12, 0, tzinfo=timezone.utc)
        state = {}
        acquire_lease(state, "owner-a", 1, now)
        acquire_lease(state, "owner-b", 60, now + timedelta(seconds=2))
        with self.assertRaises(RuntimeError):
            renew_lease(state, "owner-a", 1, 60, now + timedelta(seconds=3))

    def test_workspace_drift_blocks_resume(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "file.txt"
            path.write_text("one", encoding="utf-8")
            fingerprint = workspace_fingerprint([path])
            assert_workspace_unchanged(fingerprint, [path])
            path.write_text("two", encoding="utf-8")
            with self.assertRaises(RuntimeError):
                assert_workspace_unchanged(fingerprint, [path])

    def test_resume_uses_checkpoint_and_skips_committed_effect(self) -> None:
        now = datetime(2026, 12, 29, 12, 0, tzinfo=timezone.utc)
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            workspace = root / "file.txt"
            workspace.write_text("stable", encoding="utf-8")
            checkpoint_path = save_checkpoint(
                root / "checkpoints",
                {
                    "id": "cp-2",
                    "workspace_fingerprint": workspace_fingerprint([workspace]),
                    "completed_acceptance": ["a1"],
                    "pending_acceptance": ["a2"],
                },
            )
            state = base_state_v2(now)
            plan = build_resume_plan(
                state,
                owner_id="owner-b",
                checkpoint_path=checkpoint_path,
                workspace_paths=[workspace],
                now=now,
            )
            self.assertEqual(plan["status"], "running")
            self.assertEqual(plan["resume_from"], "pending-worker")
            self.assertEqual(plan["skip_effect_keys"], ["already-done"])
            self.assertEqual(plan["checkpoint_id"], "cp-2")
            self.assertEqual(state["resume_count"], 1)
            self.assertEqual(state["lease"]["owner_id"], "owner-b")
            self.assertEqual(state["lease"]["epoch"], 2)

    def test_checkpoint_corruption_fails_closed(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            path = save_checkpoint(Path(folder), {"id": "cp-check", "workspace_fingerprint": "a" * 64})
            data = json.loads(path.read_text(encoding="utf-8"))
            data["pending_workers"] = ["changed-after-save"]
            path.write_text(json.dumps(data), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "integrity"):
                from runtime.checkpoint import load_checkpoint
                load_checkpoint(path)

    def test_checkpoint_rejects_path_traversal_id(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            with self.assertRaisesRegex(ValueError, "safe filename"):
                save_checkpoint(Path(folder), {"id": "../outside", "workspace_fingerprint": "a" * 64})

    def test_atomic_state_write_ignores_interrupted_temp_file(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "state.json"
            atomic_write_state(path, {"revision": 1, "value": "complete"})
            path.with_name(path.name + ".tmp").write_text('{"revision":', encoding="utf-8")
            atomic_write_state(path, {"revision": 2, "value": "complete-again"})
            self.assertEqual(load_state(path)["value"], "complete-again")

    def test_old_owner_alive_requires_recovery_review(self) -> None:
        now = datetime(2026, 12, 29, 12, 0, tzinfo=timezone.utc)
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            workspace = root / "file.txt"
            workspace.write_text("stable", encoding="utf-8")
            checkpoint_path = save_checkpoint(
                root,
                {"id": "cp-2", "workspace_fingerprint": workspace_fingerprint([workspace])},
            )
            state = base_state_v2(now)
            plan = build_resume_plan(
                state,
                owner_id="owner-b",
                checkpoint_path=checkpoint_path,
                workspace_paths=[workspace],
                now=now,
                old_owner_alive=True,
            )
            self.assertEqual(plan["status"], "recovery_required")
            self.assertEqual(state["status"], "recovery_required")
            self.assertEqual(state["lease"]["owner_id"], "owner-a")
            self.assertIsNone(plan.get("resume_from"))
            self.assertEqual(plan["skip_effect_keys"], ["already-done"])

    def test_live_old_owner_takes_precedence_over_unexpired_lease(self) -> None:
        now = datetime.now(timezone.utc)
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            workspace = root / "file.txt"
            workspace.write_text("stable", encoding="utf-8")
            state = base_state_v2(now)
            state["lease"]["expires_at"] = (now + timedelta(minutes=5)).isoformat()
            checkpoint_path = save_checkpoint(root, {
                "id": "cp-live", "workspace_fingerprint": workspace_fingerprint([workspace])
            })
            plan = build_resume_plan(state, owner_id="owner-b", checkpoint_path=checkpoint_path,
                workspace_paths=[workspace], now=now, old_owner_alive=True)
            self.assertEqual(plan["status"], "recovery_required")
            self.assertEqual(state["lease"]["owner_id"], "owner-a")

    def test_dispatch_cli_returns_worker_queue_and_host_boundary(self) -> None:
        now = datetime.now(timezone.utc)
        with tempfile.TemporaryDirectory() as folder:
            state_path = Path(folder) / "state.json"
            state = base_state_v2(now)
            state["acceptance"] = [{"id": "lint", "status": "passed", "evidence": {"exit_code": 0}}]
            state["acceptance"].append({"id": "tests", "status": "pending"})
            state["workers"] = [
                {"id": "build", "goal": "build", "status": "done", "attempts": 1, "acceptance": ["lint"], "scope": {"write": ["src"]}, "evidence": ["lint.json"]},
                {"id": "tests", "goal": "test", "status": "pending", "attempts": 0, "dependencies": ["build"], "acceptance": ["tests"], "scope": {"write": ["tests"]}},
            ]
            atomic_write_state(state_path, state)
            result = subprocess.run([sys.executable, "-m", "runtime.cli", "dispatch-plan", "--state", str(state_path)],
                cwd=ROOT / "scripts", text=True, capture_output=True, check=False)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            plan = json.loads(result.stdout)
            self.assertEqual(plan["ready_workers"], ["tests"])
            self.assertEqual(plan["queue"][0]["worker_id"], "tests")
            self.assertEqual(plan["host_dispatch"], "requires_native_host_worker_api")

    def test_committed_effect_is_not_replayed(self) -> None:
        state = {}
        self.assertTrue(record_external_effect(state, "k1", "external_write", "committed"))
        self.assertFalse(record_external_effect(state, "k1", "external_write", "committed"))

    def test_persisted_effect_gate_does_not_repeat_committed_action(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            state_path = Path(folder) / "state.json"
            atomic_write_state(state_path, {"revision": 1, "external_effects": []})
            calls: list[str] = []
            ran, value = execute_guarded_effect(state_path, "remote-1", "external_write", lambda key: calls.append(key) or "ok")
            self.assertTrue(ran)
            self.assertEqual(value, "ok")
            ran_again, value_again = execute_guarded_effect(state_path, "remote-1", "external_write", lambda key: calls.append(key))
            self.assertFalse(ran_again)
            self.assertIsNone(value_again)
            self.assertEqual(calls, ["remote-1"])

    def test_two_processes_cannot_claim_same_effect(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            state_path = root / "state.json"
            counter_path = root / "calls.txt"
            atomic_write_state(state_path, {"revision": 1, "external_effects": []})
            child = (
                "import sys,time; from pathlib import Path; "
                "from runtime.transaction import execute_guarded_effect; "
                "p=Path(sys.argv[2]); "
                "execute_guarded_effect(Path(sys.argv[1]), 'shared-key', 'test', "
                "lambda key: (time.sleep(.2), p.open('a', encoding='utf-8').write(key+'\\n'))); "
                "print('executed')"
            )
            command = [sys.executable, "-c", child, str(state_path), str(counter_path)]
            processes = [subprocess.Popen(command, cwd=ROOT / "scripts", text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE) for _ in range(2)]
            results = [process.communicate(timeout=10) + (process.returncode,) for process in processes]
            self.assertEqual(sum(code == 0 for _, _, code in results), 1, results)
            self.assertEqual(counter_path.read_text(encoding="utf-8").splitlines(), ["shared-key"])

    def test_action_success_before_commit_crash_blocks_replay(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            state_path = Path(folder) / "state.json"
            atomic_write_state(state_path, {"revision": 1, "external_effects": []})
            calls: list[str] = []
            from runtime import transaction
            real_write = transaction.atomic_write_state

            def fail_commit(path: Path, state: dict) -> None:
                if any(item.get("status") == "committed" for item in state.get("external_effects", [])):
                    raise OSError("simulated crash before commit persistence")
                real_write(path, state)

            with patch.object(transaction, "atomic_write_state", side_effect=fail_commit):
                with self.assertRaisesRegex(OSError, "simulated crash"):
                    execute_guarded_effect(state_path, "crash-window", "test", lambda key: calls.append(key))
            with self.assertRaisesRegex(RuntimeError, "reconciliation"):
                execute_guarded_effect(state_path, "crash-window", "test", lambda key: calls.append(key))
            self.assertEqual(calls, ["crash-window"])
            self.assertEqual(load_state(state_path)["external_effects"][0]["status"], "started")

    def test_uncertain_effect_requires_reconciliation_and_is_not_replayed(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            state_path = Path(folder) / "state.json"
            atomic_write_state(state_path, {"revision": 1, "external_effects": []})
            with self.assertRaisesRegex(RuntimeError, "ambiguous failure"):
                execute_guarded_effect(state_path, "remote-2", "external_write", lambda key: (_ for _ in ()).throw(RuntimeError("ambiguous failure")))
            with self.assertRaisesRegex(RuntimeError, "uncertain"):
                execute_guarded_effect(state_path, "remote-2", "external_write", lambda key: self.fail("must not replay"))

    def test_dispatch_requires_dependency_acceptance_evidence(self) -> None:
        state = {
            "acceptance": [{"id": "lint", "status": "passed", "evidence": {"exit_code": 0}}],
            "workers": [
                {"id": "build", "status": "done", "acceptance": ["lint"]},
                {"id": "tests", "status": "pending", "dependencies": ["build"]},
                {"id": "docs", "status": "pending", "dependencies": []},
            ],
        }
        self.assertEqual(dispatchable_workers(state), ["tests", "docs"])
        self.assertEqual(resume_position(state), {"ready_workers": ["tests", "docs"], "blocked_workers": [], "resume_from": "tests"})
        state["acceptance"][0]["status"] = "passed"
        self.assertEqual(dispatchable_workers(state), ["tests", "docs"])

    def test_done_worker_without_acceptance_evidence_is_not_complete(self) -> None:
        state = {"workers": [
            {"id": "prior", "status": "done", "acceptance": ["lint"]},
            {"id": "next", "status": "pending", "dependencies": ["prior"], "acceptance": ["tests"]},
        ], "acceptance": [{"id": "lint", "status": "pending"}, {"id": "tests", "status": "pending"}]}
        self.assertEqual(dispatchable_workers(state), ["prior"])

    def test_same_failure_twice_switches_strategy(self) -> None:
        state = {"strategy_id": "strategy-1"}
        register_failure(state, "network timeout")
        self.assertEqual(state["strategy_id"], "strategy-1")
        register_failure(state, " network   timeout ")
        self.assertEqual(state["strategy_id"], "strategy-2")

    def test_budget_no_progress_and_deadline_stop(self) -> None:
        now = datetime(2026, 12, 29, 12, 0, tzinfo=timezone.utc)
        state = {"budget": {"max_rounds": 10, "current_round": 10, "max_no_progress_cycles": 3}}
        self.assertEqual(should_stop(state, now), "round_budget_exhausted")
        state = {
            "budget": {"max_rounds": 10, "current_round": 1, "max_no_progress_cycles": 3},
            "progress": {"no_progress_cycles": 3},
        }
        self.assertEqual(should_stop(state, now), "no_progress_circuit_open")
        state = {
            "budget": {
                "deadline": (now - timedelta(seconds=1)).isoformat(),
                "max_rounds": 10,
                "current_round": 1,
            }
        }
        self.assertEqual(should_stop(state, now), "deadline_exceeded")

    def test_verify_failure_goes_to_rollback(self) -> None:
        with self.assertRaises(RuntimeError):
            transition("backup", "apply")
        self.assertEqual(transition("backup", "apply", snapshot_ref="snap"), "apply")
        with self.assertRaises(RuntimeError):
            transition("verify", "commit", verified=False)
        self.assertEqual(transition("verify", "rollback", verified=False), "rollback")

    def test_v2_state_validates_and_corrupt_json_fails_safe(self) -> None:
        now = datetime(2026, 12, 29, 12, 0, tzinfo=timezone.utc)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "state.json"
            path.write_text(json.dumps(base_state_v2(now)), encoding="utf-8")
            result = subprocess.run(
                [sys.executable, str(VALIDATE_SCRIPT), str(path)],
                text=True,
                capture_output=True,
                check=False,
            )
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            path.write_text('{"schema_version": 2,', encoding="utf-8")
            result = subprocess.run(
                [sys.executable, str(VALIDATE_SCRIPT), str(path)],
                text=True,
                capture_output=True,
                check=False,
            )
            self.assertEqual(result.returncode, 2)

    def test_duplicate_committed_idempotency_key_is_rejected(self) -> None:
        now = datetime(2026, 12, 29, 12, 0, tzinfo=timezone.utc)
        item = base_state_v2(now)
        item["external_effects"].append(
            {"idempotency_key": "already-done", "kind": "external_write", "status": "committed"}
        )
        spec = importlib.util.spec_from_file_location("validate_state_v2", VALIDATE_SCRIPT)
        module = importlib.util.module_from_spec(spec)
        assert spec and spec.loader
        spec.loader.exec_module(module)
        self.assertTrue(any("duplicate committed idempotency_key" in e for e in module.validate(item)))

if __name__ == "__main__":
    unittest.main()
