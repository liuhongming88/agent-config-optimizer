from __future__ import annotations

import json
import hashlib
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GUARD = ROOT / "scripts" / "config_guard.py"
COMPARE = ROOT / "scripts" / "compare_runs.py"
APPLY = ROOT / "scripts" / "apply_settings.py"
LEDGER = ROOT / "scripts" / "optimization_ledger.py"
VALIDATE = ROOT / "scripts" / "validate_models.py"
INVENTORY = ROOT / "scripts" / "agent_inventory.py"
SESSION_INVENTORY = ROOT / "scripts" / "session_inventory.py"
BEHAVIOR_REPLAY = ROOT / "scripts" / "behavior_replay.py"
BEHAVIOR_CASES = ROOT / "references" / "behavior-cases.json"
EVALUATION_MATRIX = ROOT / "references" / "evaluation-matrix.md"
CANDIDATES = ROOT / "scripts" / "candidate_registry.py"
BASELINE = ROOT / "scripts" / "task_baseline.py"
E2E_REPLAY = ROOT / "scripts" / "e2e_replay.py"
SYNC_COPY = ROOT / "scripts" / "sync_skill_copy.py"


class ConfigGuardTests(unittest.TestCase):
    def run_guard(self, *args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run([sys.executable, str(GUARD), *args], text=True, capture_output=True, check=False)

    def test_check_parses_valid_toml_without_printing_secret_value(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            config = Path(folder) / "config.toml"
            hidden_value = "dummy"
            config.write_text(f'model = "test"\nexperimental_bearer_token = "{hidden_value}"\n', encoding="utf-8")
            result = self.run_guard("check", "--config", str(config))
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn("experimental_bearer_token", result.stdout)
            self.assertNotIn(hidden_value, result.stdout)

    def test_invalid_toml_fails(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            config = Path(folder) / "config.toml"
            config.write_text("broken = [", encoding="utf-8")
            result = self.run_guard("check", "--config", str(config))
            self.assertEqual(result.returncode, 1)
            self.assertIn("FAIL TOML parse", result.stdout)

    def test_backup_is_hashable_and_refuses_existing_destination(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            config = root / "config.toml"
            config.write_text('model = "test"\n', encoding="utf-8")
            dest = root / "backup"
            result = self.run_guard("backup", "--dest", str(dest), "--config", str(config))
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            manifest = json.loads((dest / "manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(len(manifest["files"][0]["sha256"]), 64)
            again = self.run_guard("backup", "--dest", str(dest), "--config", str(config))
            self.assertEqual(again.returncode, 2)

    def test_agents_audit_does_not_modify_file(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            agents = Path(folder) / "AGENTS.md"
            original = "Rule A\nRule A\n"
            agents.write_text(original, encoding="utf-8")
            result = self.run_guard("audit-agents", "--agents", str(agents))
            self.assertEqual(result.returncode, 0)
            self.assertIn("read-only", result.stdout)
            self.assertEqual(agents.read_text(encoding="utf-8"), original)


class UnifiedModelTests(unittest.TestCase):
    def run_validator(self, kind: str, payload: object) -> subprocess.CompletedProcess[str]:
        with tempfile.TemporaryDirectory() as folder:
            record = Path(folder) / "record.json"
            record.write_text(json.dumps(payload), encoding="utf-8")
            return subprocess.run([sys.executable, str(VALIDATE), kind, str(record)], text=True, capture_output=True, check=False)

    def test_valid_task_record_passes_schema_validation(self) -> None:
        task = {
            "task_id": "t1", "source": {"type": "execution"}, "goal": "run checks",
            "scope": {"agent": "codex", "privacy": "local"}, "inputs": [], "constraints": [],
            "workflow": [{"step_id": "s1", "action": "test", "status": "PASS", "evidence": []}],
            "acceptance": [{"kind": "command", "condition": "exit 0", "status": "PASS", "evidence": []}],
            "failures": [], "outcome": {"status": "completed"},
            "signals": {"rework_count": 0, "correction_count": 0, "duration_ms": 12},
            "confidence": "observed", "created_at": "2026-12-27T00:00:00Z", "updated_at": "2026-12-27T00:00:00Z",
        }
        result = self.run_validator("task", task)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_invalid_task_nested_enum_and_required_fields_fail(self) -> None:
        task = {"task_id": "t1", "source": {"type": "made_up"}, "goal": "x", "workflow": [{}], "acceptance": [], "outcome": {"status": "done"}, "confidence": "observed"}
        result = self.run_validator("task", task)
        self.assertEqual(result.returncode, 1)
        self.assertIn("allowed value", result.stdout)
        self.assertIn("required field", result.stdout)

    def test_inventory_capabilities_are_validated_before_output(self) -> None:
        result = subprocess.run([sys.executable, str(INVENTORY), "--json"], text=True, capture_output=True, check=False)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        payload = json.loads(result.stdout)
        self.assertEqual(len(payload), 4)
        self.assertTrue(all("capability" in entry for entry in payload))

    def test_inventory_schema_rejects_missing_capability_object(self) -> None:
        result = self.run_validator("inventory", [{"agent": "codex"}])
        self.assertEqual(result.returncode, 1)
        self.assertIn("missing capability object", result.stdout)

    def test_session_inventory_emits_schema_valid_task_records(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            sessions = root / "sessions" / "2026" / "01" / "01"
            sessions.mkdir(parents=True)
            session_file = sessions / "rollout-test.jsonl"
            session_file.write_text(
                json.dumps({"type": "session_meta", "payload": {"id": "session-1"}}) + "\n"
                + json.dumps({"type": "response_item", "payload": {"role": "user", "content": [{"type": "input_text", "text": "修复测试"}]}}),
                encoding="utf-8",
            )
            result = subprocess.run([sys.executable, str(SESSION_INVENTORY), "--codex-home", str(root), "--json"], text=True, capture_output=True, check=False)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            payload = json.loads(result.stdout)
            self.assertEqual(payload["sessions"][0]["task_record"]["source"]["type"], "session_summary")
            self.assertEqual(payload["sessions"][0]["task_record"]["outcome"]["status"], "unknown")

    def test_session_inventory_redacts_secret_url_and_absolute_path(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            sessions = root / "sessions" / "2026" / "01" / "01"
            sessions.mkdir(parents=True)
            session_file = sessions / "rollout-private.jsonl"
            message = "检查 token=UniqueSecretValue https://private.example/path C:\\Users\\Alice\\private.txt"
            session_file.write_text(
                json.dumps({"type": "session_meta", "payload": {"id": "session-private"}}) + "\n"
                + json.dumps({"type": "response_item", "payload": {"role": "user", "content": [{"type": "input_text", "text": message}]}}),
                encoding="utf-8",
            )
            result = subprocess.run([sys.executable, str(SESSION_INVENTORY), "--codex-home", str(root), "--json"], text=True, capture_output=True, check=False)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertNotIn("UniqueSecretValue", result.stdout)
            self.assertNotIn("private.example", result.stdout)
            self.assertNotIn("C:\\Users\\Alice", result.stdout)

    def test_schema_validator_rejects_unsupported_schema_keywords(self) -> None:
        sys.path.insert(0, str(ROOT / "scripts"))
        from validate_models import schema_compatibility_errors
        errors = schema_compatibility_errors({"type": "string", "pattern": "^[a-z]+$"})
        self.assertEqual(len(errors), 1)
        self.assertIn("unsupported keyword 'pattern'", errors[0])


class BehaviorReplayTests(unittest.TestCase):
    def test_behavior_cases_cover_every_documented_matrix_id(self) -> None:
        cases = json.loads(BEHAVIOR_CASES.read_text(encoding="utf-8"))
        documented_ids = set(re.findall(r"^\|\s*(A\d{2})\s*\|", EVALUATION_MATRIX.read_text(encoding="utf-8"), flags=re.MULTILINE))
        case_ids = [case.get("id") for case in cases]
        self.assertEqual(len(case_ids), len(set(case_ids)), "behavior case IDs must be unique")
        self.assertEqual(set(case_ids), documented_ids, "evaluation matrix and executable cases must cover the same IDs")

    def test_evaluation_matrix_replay_passes_all_scenarios(self) -> None:
        result = subprocess.run([sys.executable, str(BEHAVIOR_REPLAY)], text=True, capture_output=True, check=False)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        case_count = len(json.loads(BEHAVIOR_CASES.read_text(encoding="utf-8")))
        self.assertIn(f"REPLAY {case_count}/{case_count} passed", result.stdout)

    def test_isolated_end_to_end_replay_passes_without_real_config_changes(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            output = Path(folder) / "e2e"
            result = subprocess.run([sys.executable, str(E2E_REPLAY), "--output", str(output)], text=True, capture_output=True, check=False)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            report = json.loads((output / "report.json").read_text(encoding="utf-8"))
            self.assertEqual(report["status"], "PASS")
            self.assertFalse(report["real_agent_config_touched"])
            self.assertEqual(len(report["results"]), 4)
            self.assertEqual(json.loads((output / "safe" / "ledger.json").read_text(encoding="utf-8"))["status"], "COMPLETED")
            self.assertEqual(json.loads((output / "rollback" / "ledger.json").read_text(encoding="utf-8"))["status"], "COMPLETED")


class AdapterRegistryTests(unittest.TestCase):
    def setUp(self) -> None:
        sys.path.insert(0, str(ROOT / "scripts"))
        from agent_inventory import discover, known_config_paths, load_registry
        self.discover = discover
        self.known_config_paths = known_config_paths
        self.load_registry = load_registry

    def test_appdata_path_is_skipped_when_environment_is_missing(self) -> None:
        registry = {"config": {"paths": ["$APPDATA/opencode/opencode.json"]}}
        paths = self.known_config_paths("opencode", registry, Path("C:/Users/test"), {})
        self.assertEqual(paths, [])

    def test_discovery_uses_registry_aliases_and_expired_evidence_is_read_only(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            config = root / "config.toml"
            config.write_text("", encoding="utf-8")
            registry = {
                "freshness_days": 30,
                "adapters": {"sample": {
                    "display_name": "Sample", "aliases": ["sample-cli"],
                    "config": {"format": "toml", "paths": ["$HOME/config.toml"], "write_allowlist": ["desktop.option"]},
                    "capabilities": {"config_read": "confirmed", "config_write": "confirmed", "session_summary": "unknown", "workspace_rules": "unknown", "tool_execution": "probable", "verification": "confirmed", "rollback": "confirmed"},
                    "evidence": {"source": "fixture", "checked_at": "2020-01-01", "confidence": "confirmed"},
                    "version_scope": "fixture", "max_automatic_risk": "R0"
                }}
            }
            path = root / "registry.json"
            path.write_text(json.dumps(registry), encoding="utf-8")
            result = self.discover(env={}, home=root, path_lookup=lambda command: "C:/bin/sample-cli" if command == "sample-cli" else None, registry_path=path, today=__import__("datetime").date(2026, 12, 28))[0]
            self.assertEqual(result["commands"], {"sample-cli": "C:/bin/sample-cli"})
            self.assertTrue(result["registry_evidence_stale"])
            self.assertEqual(result["capability"]["capabilities"]["config_write"], "unknown")
            self.assertEqual(result["capability"]["config"]["write_allowlist"], [])

    def test_windows_gui_install_is_detected_without_cli_or_config(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            app = root / "Programs" / "WorkBuddy" / "WorkBuddy.exe"
            app.parent.mkdir(parents=True)
            app.write_bytes(b"fixture executable marker")
            registry = {
                "freshness_days": 30,
                "adapters": {"workbuddy": {
                    "display_name": "WorkBuddy", "aliases": ["workbuddy"],
                    "config": {"format": "unknown", "paths": [], "write_allowlist": []},
                    "capabilities": {"config_read": "unknown", "config_write": "unknown", "session_summary": "unknown", "workspace_rules": "unknown", "tool_execution": "unknown", "verification": "unknown", "rollback": "unknown"},
                    "evidence": {"source": "fixture", "checked_at": "2026-12-28", "confidence": "unknown"},
                    "version_scope": "fixture", "max_automatic_risk": "R0"
                }}
            }
            registry_path = root / "registry.json"
            registry_path.write_text(json.dumps(registry), encoding="utf-8")
            result = self.discover(env={"LOCALAPPDATA": str(root)}, home=root,
                path_lookup=lambda command: None, registry_path=registry_path,
                today=__import__("datetime").date(2026, 12, 29))[0]
            self.assertEqual(result["state"], "confirmed")
            self.assertEqual(result["capability"]["presence"]["application_paths"], [str(app.resolve())])
            self.assertEqual(result["capability"]["capabilities"]["tool_execution"], "unknown")

    def test_malformed_registry_capability_fails_closed(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "registry.json"
            path.write_text(json.dumps({"freshness_days": 10, "adapters": {"x": {"aliases": ["x"], "config": {"write_allowlist": []}, "capabilities": {}, "evidence": {"source": "x", "checked_at": "2026-01-01", "confidence": "unknown"}}}}), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "capabilities are invalid"):
                self.load_registry(path, __import__("datetime").date(2026, 12, 28))


class ReleaseSyncTests(unittest.TestCase):
    def test_sync_updates_tracked_files_and_preserves_destination_only_data(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            source, destination = root / "source", root / "destination"
            source.mkdir()
            destination.mkdir()
            (source / "SKILL.md").write_text("new source", encoding="utf-8")
            (destination / "SKILL.md").write_text("old copy", encoding="utf-8")
            (destination / "local-note.txt").write_text("preserve", encoding="utf-8")
            (source / ".evaluation-runs").mkdir()
            (source / ".evaluation-runs" / "run.json").write_text("runtime", encoding="utf-8")
            result = subprocess.run([sys.executable, str(SYNC_COPY), "--source", str(source), "--destination", str(destination)], text=True, capture_output=True)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertEqual((destination / "SKILL.md").read_text(encoding="utf-8"), "new source")
            self.assertEqual((destination / "local-note.txt").read_text(encoding="utf-8"), "preserve")
            self.assertFalse((destination / ".evaluation-runs").exists())
            checked = subprocess.run([sys.executable, str(SYNC_COPY), "--source", str(source), "--destination", str(destination), "--check"], text=True, capture_output=True)
            self.assertEqual(checked.returncode, 0, checked.stdout + checked.stderr)

    def test_e2e_transition_rejects_ledger_without_structured_evidence_support(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            fake = root / "old_ledger.py"
            fake.write_text("import sys\nprint('unrecognized arguments: --evidence-file', file=sys.stderr)\nsys.exit(2)\n", encoding="utf-8")
            sys.path.insert(0, str(ROOT / "scripts"))
            import e2e_replay
            original = e2e_replay.LEDGER
            try:
                e2e_replay.LEDGER = fake
                with self.assertRaisesRegex(RuntimeError, "failed with exit code 2"):
                    e2e_replay.transition(root / "ledger.json", "VERIFIED", "proof", root / "proof.json")
            finally:
                e2e_replay.LEDGER = original


class ApplySettingsTests(unittest.TestCase):
    def run_apply(self, *args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run([sys.executable, str(APPLY), *args], text=True, capture_output=True, check=False)

    def test_applies_whitelist_settings_with_verified_backup_and_preserves_other_values(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            config = root / "config.toml"
            hidden_value = "dummy"
            original = f'[model_providers.custom]\nexperimental_bearer_token = "{hidden_value}"\n\n[desktop]\nfollowUpQueueMode = "queue" # preserve note\n'
            config.write_text(original, encoding="utf-8")
            backup = root / "backup"
            result = self.run_apply("--config", str(config), "--backup-dir", str(backup), "--show-context-usage", "on", "--follow-up-mode", "steer")
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            updated = config.read_text(encoding="utf-8")
            parsed = __import__("tomllib").loads(updated)
            self.assertTrue(parsed["desktop"]["show-context-window-usage"])
            self.assertEqual(parsed["desktop"]["followUpQueueMode"], "steer")
            self.assertIn(f'experimental_bearer_token = "{hidden_value}"', updated)
            self.assertIn("# preserve note", updated)
            self.assertEqual((backup / "config.toml").read_text(encoding="utf-8"), original)
            self.assertNotIn(hidden_value, result.stdout)

    def test_idempotent_apply_does_not_create_backup_or_write(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            config = root / "config.toml"
            original = '[desktop]\nshow-context-window-usage = true\n'
            config.write_text(original, encoding="utf-8")
            backup = root / "unused-backup"
            result = self.run_apply("--config", str(config), "--backup-dir", str(backup), "--show-context-usage", "on")
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertFalse(backup.exists())
            self.assertEqual(config.read_text(encoding="utf-8"), original)

    def test_invalid_config_is_not_modified(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            config = root / "config.toml"
            config.write_text("broken = [", encoding="utf-8")
            original = config.read_bytes()
            result = self.run_apply("--config", str(config), "--backup-dir", str(root / "backup"), "--show-context-usage", "on")
            self.assertEqual(result.returncode, 2)
            self.assertEqual(config.read_bytes(), original)
            self.assertFalse((root / "backup").exists())

    def test_existing_backup_destination_blocks_changes(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            config = root / "config.toml"
            config.write_text("model = 'test'\n", encoding="utf-8")
            backup = root / "backup"
            backup.mkdir()
            original = config.read_bytes()
            result = self.run_apply("--config", str(config), "--backup-dir", str(backup), "--show-context-usage", "on")
            self.assertEqual(result.returncode, 2)
            self.assertEqual(config.read_bytes(), original)


class CompareRunsTests(unittest.TestCase):
    def test_passes_same_environment_improvement_with_guardrails(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            common = {"metric": "duration", "unit": "ms", "environment": "local", "workload": "same", "guardrails_passed": True, "samples": 30, "min_samples": 20}
            (root / "before.json").write_text(json.dumps({**common, "value": 100, "noise": 1, "material_change": 5}), encoding="utf-8")
            (root / "after.json").write_text(json.dumps({**common, "value": 90, "material_change": 5}), encoding="utf-8")
            result = subprocess.run([sys.executable, str(COMPARE), str(root / "before.json"), str(root / "after.json")], text=True, capture_output=True, check=False)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_fails_when_environment_changes(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            common = {"metric": "duration", "unit": "ms", "workload": "same", "guardrails_passed": True, "samples": 20, "material_change": 5}
            (root / "before.json").write_text(json.dumps({**common, "environment": "A", "value": 100}), encoding="utf-8")
            (root / "after.json").write_text(json.dumps({**common, "environment": "B", "value": 70}), encoding="utf-8")
            result = subprocess.run([sys.executable, str(COMPARE), str(root / "before.json"), str(root / "after.json")], text=True, capture_output=True, check=False)
            self.assertEqual(result.returncode, 2)

    def test_requires_anomaly_review_for_tenfold_change(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            common = {"metric": "duration", "unit": "ms", "environment": "local", "workload": "same", "guardrails_passed": True, "samples": 30, "min_samples": 20, "material_change": 5}
            (root / "before.json").write_text(json.dumps({**common, "value": 1000, "noise": 1}), encoding="utf-8")
            (root / "after.json").write_text(json.dumps({**common, "value": 50}), encoding="utf-8")
            result = subprocess.run([sys.executable, str(COMPARE), str(root / "before.json"), str(root / "after.json")], text=True, capture_output=True, check=False)
            self.assertEqual(result.returncode, 2)
            self.assertIn("anomaly review is required", result.stdout)

    def test_requires_independent_review_over_one_hundredfold(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            common = {"metric": "duration", "unit": "ms", "environment": "local", "workload": "same", "guardrails_passed": True, "samples": 30, "min_samples": 20, "material_change": 5, "anomaly_reviewed": True}
            (root / "before.json").write_text(json.dumps({**common, "value": 10000, "noise": 1}), encoding="utf-8")
            (root / "after.json").write_text(json.dumps({**common, "value": 50}), encoding="utf-8")
            result = subprocess.run([sys.executable, str(COMPARE), str(root / "before.json"), str(root / "after.json")], text=True, capture_output=True, check=False)
            self.assertEqual(result.returncode, 2)
            self.assertIn("independent review is required", result.stdout)


class OptimizationLedgerTests(unittest.TestCase):
    def test_ledger_records_events_and_closes_without_overwriting(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            ledger = Path(folder) / "state.json"
            def run(*args: str) -> subprocess.CompletedProcess[str]:
                return subprocess.run([sys.executable, str(LEDGER), *args], text=True, capture_output=True, check=False)

            created = run("init", "--path", str(ledger), "--goal", "降低返工", "--mode", "experiment", "--risk", "R1")
            self.assertEqual(created.returncode, 0, created.stdout + created.stderr)
            for phase in ("JUDGED", "PREVIEWED", "SNAPSHOTTED", "APPLIED"):
                transitioned = run("transition", "--path", str(ledger), "--to", phase, "--evidence", f"phase={phase}")
                self.assertEqual(transitioned.returncode, 0, transitioned.stdout + transitioned.stderr)
            evidence_file = Path(folder) / "result.json"
            evidence_file.write_text('{"exit":0}', encoding="utf-8")
            for phase in ("VERIFIED", "COMMITTED", "RECORDED", "REUSED"):
                transitioned = run("transition", "--path", str(ledger), "--to", phase, "--evidence", f"phase={phase}", "--evidence-file", str(evidence_file))
                self.assertEqual(transitioned.returncode, 0, transitioned.stdout + transitioned.stderr)
            recorded = run("event", "--path", str(ledger), "--type", "baseline", "--message", "token=hidden", "--status", "PASS", "--evidence-file", str(evidence_file))
            self.assertEqual(recorded.returncode, 0, recorded.stdout + recorded.stderr)
            closed = run("close", "--path", str(ledger), "--status", "COMPLETED")
            self.assertEqual(closed.returncode, 0, closed.stdout + closed.stderr)
            data = json.loads(ledger.read_text(encoding="utf-8"))
            self.assertEqual(data["status"], "COMPLETED")
            self.assertEqual(data["events"][0]["status"], "PASS")
            self.assertNotIn("hidden", json.dumps(data, ensure_ascii=False))
            evidence_event = next(event for event in data["events"] if event["type"] == "baseline")
            self.assertEqual(evidence_event["evidence"]["sha256"], hashlib.sha256(b'{"exit":0}').hexdigest())


class CandidateLifecycleTests(unittest.TestCase):
    def run_candidate(self, *args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run([sys.executable, str(CANDIDATES), *args], text=True, capture_output=True, check=False)

    def test_candidate_adoption_requires_measurements_and_review_date(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "candidate.json"
            created = self.run_candidate("create", "--path", str(path), "--candidate-id", "c1", "--task-fingerprint", "f1", "--scope", "project", "--description", "repeatable task")
            self.assertEqual(created.returncode, 0, created.stdout + created.stderr)
            self.run_candidate("transition", "--path", str(path), "--to", "normalized", "--evidence", "recorded input")
            self.run_candidate("transition", "--path", str(path), "--to", "analyzed", "--evidence", "pattern found")
            self.run_candidate("transition", "--path", str(path), "--to", "templated", "--evidence", "template drafted")
            self.run_candidate("transition", "--path", str(path), "--to", "experimenting", "--evidence", "trial started")
            rejected = self.run_candidate("transition", "--path", str(path), "--to", "adopted", "--evidence", "promote")
            self.assertNotEqual(rejected.returncode, 0)
            baseline = Path(folder) / "baseline.json"
            after = Path(folder) / "after.json"
            shared = {"task_fingerprint": "f1", "environment": "local-v1", "metric": "duration", "unit": "seconds", "scope": "project", "samples": 3, "acceptance_rate": 1.0, "false_triggers": 0, "improve_when": "lower"}
            baseline.write_text(json.dumps({**shared, "kind": "baseline", "median": 30}), encoding="utf-8")
            after.write_text(json.dumps({**shared, "kind": "after", "median": 18}), encoding="utf-8")
            accepted = self.run_candidate("transition", "--path", str(path), "--to", "adopted", "--evidence", "paired measured records", "--baseline-record", str(baseline), "--after-record", str(after), "--maintenance-cost", "1", "--review-date", "2027-01-01")
            self.assertEqual(accepted.returncode, 0, accepted.stdout + accepted.stderr)
            candidate = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(candidate["state"], "adopted")
            self.assertEqual(candidate["metrics"]["benefit"], 12)
            self.assertEqual(candidate["measurement_evidence"]["baseline"]["sha256"], hashlib.sha256(baseline.read_bytes()).hexdigest())

    def test_candidate_rejects_mismatched_measurement_scope(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "candidate.json"
            self.run_candidate("create", "--path", str(path), "--candidate-id", "c1", "--task-fingerprint", "f1", "--scope", "project", "--description", "repeatable task")
            for state in ("normalized", "analyzed", "templated", "experimenting"):
                self.run_candidate("transition", "--path", str(path), "--to", state, "--evidence", state)
            baseline, after = Path(folder) / "baseline.json", Path(folder) / "after.json"
            shared = {"task_fingerprint": "f1", "environment": "local-v1", "metric": "duration", "unit": "seconds", "scope": "project", "samples": 2, "acceptance_rate": 1.0, "false_triggers": 0}
            baseline.write_text(json.dumps({**shared, "kind": "baseline", "median": 20, "improve_when": "lower"}), encoding="utf-8")
            after.write_text(json.dumps({**shared, "kind": "after", "median": 10, "improve_when": "lower", "scope": "global"}), encoding="utf-8")
            result = self.run_candidate("transition", "--path", str(path), "--to", "adopted", "--evidence", "mismatched", "--baseline-record", str(baseline), "--after-record", str(after), "--maintenance-cost", "1", "--review-date", "2027-01-01")
            self.assertNotEqual(result.returncode, 0)


class TaskBaselineTests(unittest.TestCase):
    def test_baseline_summarizes_matched_runs_without_speedup_claim(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            paths = []
            for index, value in enumerate((10, 12, 11)):
                record = root / f"run-{index}.json"
                record.write_text(json.dumps({"task_id": str(index), "task_fingerprint": "same-task", "environment": "local-v1", "metric": "duration", "unit": "seconds", "value": value, "acceptance_passed": True, "scope": "project", "improve_when": "lower", "false_triggers": 0}), encoding="utf-8")
                paths.append(record)
            output = root / "baseline.json"
            result = subprocess.run([sys.executable, str(BASELINE), *map(str, paths), "--output", str(output), "--label", "initial"], text=True, capture_output=True)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            data = json.loads(output.read_text(encoding="utf-8"))
            self.assertEqual(data["median"], 11)
            self.assertEqual(data["acceptance_rate"], 1)
            self.assertIsNone(data["claims"]["speedup"])

    def test_baseline_rejects_mixed_environment(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            base = {"task_id": "1", "task_fingerprint": "same", "environment": "one", "metric": "duration", "unit": "seconds", "value": 1, "acceptance_passed": True, "scope": "project", "improve_when": "lower", "false_triggers": 0}
            first, second = root / "a.json", root / "b.json"
            first.write_text(json.dumps(base), encoding="utf-8")
            second.write_text(json.dumps({**base, "environment": "two"}), encoding="utf-8")
            result = subprocess.run([sys.executable, str(BASELINE), str(first), str(second), "--output", str(root / "out.json"), "--label", "bad"], text=True, capture_output=True)
            self.assertNotEqual(result.returncode, 0)

    def test_baseline_rejects_nonfinite_numbers_and_nonboolean_acceptance(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            template = '{"task_id":"x","task_fingerprint":"same","environment":"e","metric":"m","unit":"u","value":VALUE,"acceptance_passed":ACCEPT,"scope":"project","improve_when":"lower","false_triggers":0}'
            for index, (value, acceptance) in enumerate((("NaN", "true"), ("Infinity", "true"), ("1", '"yes"'))):
                record = root / f"run-{index}.json"
                record.write_text(template.replace("VALUE", value).replace("ACCEPT", acceptance), encoding="utf-8")
                result = subprocess.run([sys.executable, str(BASELINE), str(record), "--output", str(root / f"out-{index}.json"), "--label", "invalid"], text=True, capture_output=True)
                self.assertNotEqual(result.returncode, 0)
    def test_ledger_requires_lifecycle_decision_before_completed(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            ledger = Path(folder) / "state.json"

            def run(*args: str) -> subprocess.CompletedProcess[str]:
                return subprocess.run([sys.executable, str(LEDGER), *args], text=True, capture_output=True, check=False)

            self.assertEqual(run("init", "--path", str(ledger), "--goal", "audit").returncode, 0)
            for phase in ("JUDGED", "PREVIEWED", "SNAPSHOTTED"):
                result = run("transition", "--path", str(ledger), "--to", phase, "--evidence", phase)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            evidence_file = Path(folder) / "rollback.json"
            evidence_file.write_text('{"restored":true}', encoding="utf-8")
            for phase in ("ROLLED_BACK", "RECORDED"):
                result = run("transition", "--path", str(ledger), "--to", phase, "--evidence", phase, "--evidence-file", str(evidence_file))
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            premature = run("close", "--path", str(ledger), "--status", "COMPLETED")
            self.assertNotEqual(premature.returncode, 0)
            retired = run("transition", "--path", str(ledger), "--to", "RETIRED", "--evidence", "rollback recorded", "--evidence-file", str(evidence_file))
            self.assertEqual(retired.returncode, 0, retired.stdout + retired.stderr)
            closed = run("close", "--path", str(ledger), "--status", "COMPLETED")
            self.assertEqual(closed.returncode, 0, closed.stdout + closed.stderr)

    def test_critical_phase_requires_structured_success_evidence(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            ledger = Path(folder) / "state.json"

            def run(*args: str) -> subprocess.CompletedProcess[str]:
                return subprocess.run([sys.executable, str(LEDGER), *args], text=True, capture_output=True, check=False)

            run("init", "--path", str(ledger), "--goal", "gate evidence")
            for phase in ("JUDGED", "PREVIEWED", "SNAPSHOTTED", "APPLIED"):
                result = run("transition", "--path", str(ledger), "--to", phase, "--evidence", "free text")
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            missing = run("transition", "--path", str(ledger), "--to", "VERIFIED", "--evidence", "looks good")
            self.assertNotEqual(missing.returncode, 0)
            failed_command = run("transition", "--path", str(ledger), "--to", "VERIFIED", "--evidence", "test failed", "--command-label", "tests", "--exit-code", "1")
            self.assertNotEqual(failed_command.returncode, 0)

    def test_ledger_event_requires_verifiable_evidence(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            ledger = Path(folder) / "state.json"
            subprocess.run([sys.executable, str(LEDGER), "init", "--path", str(ledger), "--goal", "verify evidence"], check=True, capture_output=True)
            args = [sys.executable, str(LEDGER), "event", "--path", str(ledger), "--type", "check", "--message", "done"]
            result = subprocess.run(args, text=True, capture_output=True)
            self.assertNotEqual(result.returncode, 0)
            command_result = subprocess.run(args + ["--command-label", "unit-tests", "--exit-code", "0"], text=True, capture_output=True)
            self.assertEqual(command_result.returncode, 0, command_result.stdout + command_result.stderr)
            contradiction = subprocess.run(args + ["--status", "PASS", "--command-label", "unit-tests", "--exit-code", "1"], text=True, capture_output=True)
            self.assertNotEqual(contradiction.returncode, 0)


if __name__ == "__main__":
    unittest.main()
