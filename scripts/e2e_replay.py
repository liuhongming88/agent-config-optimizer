#!/usr/bin/env python3
"""Run isolated end-to-end policy, apply, backup, rollback, and ledger scenarios."""
from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
import tomllib
from pathlib import Path
from typing import Sequence

ROOT = Path(__file__).resolve().parents[1]
APPLY = ROOT / "scripts" / "apply_settings.py"
GUARD = ROOT / "scripts" / "config_guard.py"
LEDGER = ROOT / "scripts" / "optimization_ledger.py"
REPLAY = ROOT / "scripts" / "behavior_replay.py"

def find_recovery_script(explicit: Path | None) -> Path:
    if explicit is not None:
        candidate = explicit.expanduser().resolve()
        if candidate.is_file():
            return candidate
        raise FileNotFoundError(f"recovery script not found: {candidate}")
    candidate = ROOT / "scripts" / "config_recovery.py"
    if not candidate.is_file():
        raise FileNotFoundError("Missing bundled scripts/config_recovery.py")
    return candidate


def run(label: str, args: Sequence[str], evidence_dir: Path) -> dict:
    result = subprocess.run(args, text=True, capture_output=True, check=False)
    record = {"label": label, "exit_code": result.returncode, "stdout": result.stdout, "stderr": result.stderr}
    safe_name = "".join(char if char.isalnum() or char in "-_." else "_" for char in label)
    evidence_path = evidence_dir / f"{safe_name}.json"
    evidence_path.write_text(json.dumps(record, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    if result.returncode != 0:
        raise RuntimeError(f"{label} failed with exit code {result.returncode}: {result.stderr or result.stdout}")
    return {"label": label, "exit_code": result.returncode, "evidence_file": evidence_path.name, "sha256": hashlib.sha256(evidence_path.read_bytes()).hexdigest()}


def run_expected_rejection(label: str, args: Sequence[str], evidence_dir: Path) -> dict:
    result = subprocess.run(args, text=True, capture_output=True, check=False)
    if result.returncode == 0:
        raise RuntimeError(f"{label} unexpectedly succeeded")
    record = {"label": label, "exit_code": result.returncode, "stdout": result.stdout, "stderr": result.stderr}
    evidence_path = evidence_dir / f"{label}.json"
    evidence_path.write_text(json.dumps(record, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return {"label": label, "exit_code": result.returncode, "evidence_file": evidence_path.name, "sha256": hashlib.sha256(evidence_path.read_bytes()).hexdigest()}


def ledger_command(path: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run([sys.executable, str(LEDGER), *args, "--path", str(path)], text=True, capture_output=True, check=False)


def require(result: subprocess.CompletedProcess[str], label: str) -> None:
    if result.returncode != 0:
        raise RuntimeError(f"{label} failed with exit code {result.returncode}: {result.stderr or result.stdout}")


def transition(path: Path, phase: str, evidence: str, evidence_file: Path | None = None) -> None:
    args = ["transition", "--to", phase, "--evidence", evidence]
    if evidence_file is not None:
        args.extend(("--evidence-file", str(evidence_file)))
    result = ledger_command(path, *args)
    require(result, f"ledger transition {phase}")


def event(path: Path, label: str, evidence_file: Path, status: str = "PASS") -> None:
    result = ledger_command(path, "event", "--type", label, "--message", label, "--status", status, "--evidence-file", str(evidence_file))
    require(result, f"ledger event {label}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True, help="new directory for fixtures, ledgers, and evidence")
    parser.add_argument("--recovery-script", type=Path, help="path to codex-config-reset/scripts/config_recovery.py")
    args = parser.parse_args()
    try:
        recovery_script = find_recovery_script(args.recovery_script)
    except FileNotFoundError as exc:
        raise SystemExit(f"FAIL {exc}") from exc
    output = args.output.resolve()
    if output.exists():
        raise SystemExit("FAIL output directory already exists")
    output.mkdir(parents=True)
    evidence_dir = output / "evidence"
    evidence_dir.mkdir()
    results: list[dict] = []
    try:
        replay_evidence = evidence_dir / "behavior-replay.json"
        replay = subprocess.run([sys.executable, str(REPLAY)], text=True, capture_output=True, check=False)
        replay_record = {"label": "behavior-replay", "exit_code": replay.returncode, "stdout": replay.stdout, "stderr": replay.stderr}
        replay_evidence.write_text(json.dumps(replay_record, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        require(replay, "behavior policy replay")
        results.append({"scenario": "routing-and-safety-policy", "status": "PASS", "cases": 13, "evidence": replay_evidence.name, "sha256": hashlib.sha256(replay_evidence.read_bytes()).hexdigest()})

        config = output / "safe" / "config.toml"
        config.parent.mkdir(parents=True)
        original = b'model = "fixture-model"\n\n[desktop]\nshow-context-window-usage = false\n'
        config.write_bytes(original)
        backup = output / "safe" / "snapshot"
        ledger = output / "safe" / "ledger.json"
        require(subprocess.run([sys.executable, str(LEDGER), "init", "--path", str(ledger), "--goal", "isolated safe apply", "--mode", "safe-apply", "--risk", "R1"], capture_output=True, text=True), "safe ledger init")
        for phase in ("JUDGED", "PREVIEWED", "SNAPSHOTTED"):
            transition(ledger, phase, "isolated fixture and declared scope")
        apply_result = run("safe-apply", [sys.executable, str(APPLY), "--config", str(config), "--backup-dir", str(backup), "--show-context-usage", "on"], evidence_dir)
        transition(ledger, "APPLIED", "white-listed setting applied to isolated fixture")
        event(ledger, "apply-command", evidence_dir / "safe-apply.json")
        check_result = run("safe-config-check", [sys.executable, str(GUARD), "check", "--config", str(config)], evidence_dir)
        parsed = tomllib.loads(config.read_text(encoding="utf-8"))
        manifest = json.loads((backup / "manifest.json").read_text(encoding="utf-8"))
        if parsed["desktop"]["show-context-window-usage"] is not True or (backup / "config.toml").read_bytes() != original:
            raise RuntimeError("safe apply did not preserve the snapshot or reach the requested value")
        validation_path = evidence_dir / "safe-validation.json"
        validation_path.write_text(json.dumps({"config_sha256": hashlib.sha256(config.read_bytes()).hexdigest(), "snapshot_sha256": manifest["files"][0]["sha256"], "requested_value": parsed["desktop"]["show-context-window-usage"], "toml_check_exit": check_result["exit_code"]}, indent=2) + "\n", encoding="utf-8")
        transition(ledger, "VERIFIED", "TOML parse, target value, and snapshot bytes verified", validation_path)
        event(ledger, "safe-validation", validation_path)
        transition(ledger, "COMMITTED", "isolated safe apply passed", validation_path)
        transition(ledger, "RECORDED", "command and validation evidence stored", validation_path)
        transition(ledger, "REUSED", "fixture-only policy scenario", validation_path)
        require(ledger_command(ledger, "close", "--status", "COMPLETED"), "safe ledger close")
        results.append({"scenario": "safe-apply-backup-verify", "status": "PASS", "apply": apply_result, "validation": check_result, "ledger": str(ledger.relative_to(output))})

        rollback_config = output / "rollback" / "config.toml"
        rollback_config.parent.mkdir(parents=True)
        rollback_original = b'model = "rollback-fixture"\n\n[desktop]\nshow-context-window-usage = false\n'
        rollback_config.write_bytes(rollback_original)
        rollback_backup = output / "rollback" / "snapshot"
        rollback_ledger = output / "rollback" / "ledger.json"
        require(subprocess.run([sys.executable, str(LEDGER), "init", "--path", str(rollback_ledger), "--goal", "isolated rollback", "--mode", "experiment", "--risk", "R1"], capture_output=True, text=True), "rollback ledger init")
        for phase in ("JUDGED", "PREVIEWED", "SNAPSHOTTED"):
            transition(rollback_ledger, phase, "isolated rollback fixture")
        run("rollback-apply", [sys.executable, str(APPLY), "--config", str(rollback_config), "--backup-dir", str(rollback_backup), "--show-context-usage", "on"], evidence_dir)
        transition(rollback_ledger, "APPLIED", "fixture change applied before injected validation failure")
        rollback_config.write_bytes(b"injected invalid fixture after write\n")
        rollback_result = run("recovery-restore", [sys.executable, str(recovery_script), "restore", "--config", str(rollback_config), "--backup-root", str(output / "rollback" / "recovery-snapshots"), "--snapshot", str(rollback_backup)], evidence_dir)
        if rollback_config.read_bytes() != rollback_original or tomllib.loads(rollback_config.read_text(encoding="utf-8"))["model"] != "rollback-fixture":
            raise RuntimeError("restore did not reproduce the original fixture bytes")
        rollback_validation = evidence_dir / "rollback-validation.json"
        rollback_validation.write_text(json.dumps({"restored_sha256": hashlib.sha256(rollback_config.read_bytes()).hexdigest(), "original_sha256": hashlib.sha256(rollback_original).hexdigest(), "bytes_match": True}, indent=2) + "\n", encoding="utf-8")
        transition(rollback_ledger, "ROLLED_BACK", "restored by config recovery and verified original bytes", rollback_validation)
        event(rollback_ledger, "recovery-restore", evidence_dir / "recovery-restore.json")
        event(rollback_ledger, "rollback-validation", rollback_validation)
        transition(rollback_ledger, "RECORDED", "restore output and byte comparison stored", rollback_validation)
        transition(rollback_ledger, "RETIRED", "injected failure candidate not promoted", rollback_validation)
        require(ledger_command(rollback_ledger, "close", "--status", "COMPLETED"), "rollback ledger close")
        results.append({"scenario": "injected-failure-rollback", "status": "PASS", "restore": rollback_result, "original_bytes_restored": True, "ledger": str(rollback_ledger.relative_to(output))})

        blocked_config = output / "blocked" / "config.toml"
        blocked_config.parent.mkdir(parents=True)
        blocked_config.write_bytes(b'model = "must-remain-unchanged"\n')
        before = hashlib.sha256(blocked_config.read_bytes()).hexdigest()
        rejected = run_expected_rejection("blocked-write", [sys.executable, str(APPLY), "--config", str(blocked_config), "--backup-dir", str(output / "blocked" / "snapshot"), "--model", "unsafe-model"], evidence_dir)
        after = hashlib.sha256(blocked_config.read_bytes()).hexdigest()
        if before != after or (output / "blocked" / "snapshot").exists():
            raise RuntimeError("rejected out-of-scope write changed the fixture or created a snapshot")
        results.append({"scenario": "unknown-adapter-and-high-risk-no-write", "status": "PASS", "behavior_replay": "13 scenarios deny or gate writes as expected", "rejected_write": rejected, "fixture_sha256_unchanged": True, "snapshot_created": False, "evidence": replay_evidence.name})
        report = {"schema_version": 1, "kind": "isolated_e2e_replay", "status": "PASS", "real_agent_config_touched": False, "results": results}
        report_path = output / "report.json"
        report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"PASS isolated e2e scenarios={len(results)} evidence={output}")
        for item in results:
            print(f"PASS {item['scenario']}")
        return 0
    except Exception as exc:
        failure = {"schema_version": 1, "kind": "isolated_e2e_replay", "status": "FAIL", "error_type": type(exc).__name__, "message": str(exc), "results": results}
        (output / "report.json").write_text(json.dumps(failure, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"FAIL isolated e2e: {type(exc).__name__}: {exc}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
