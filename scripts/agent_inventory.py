#!/usr/bin/env python3
"""只读发现常见 AI 编程助手，不读取配置值或凭据。"""
from __future__ import annotations

import argparse
from copy import deepcopy
from datetime import date
import json
import os
import shutil
import sys
from pathlib import Path

from validate_models import validate_document


REGISTRY_PATH = Path(__file__).resolve().parents[1] / "references" / "adapter-registry.json"


def load_registry(path: Path = REGISTRY_PATH, today: date | None = None) -> dict[str, dict]:
    try:
        registry = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise ValueError(f"adapter registry cannot be read: {type(exc).__name__}") from exc
    if not isinstance(registry, dict) or not isinstance(registry.get("adapters"), dict):
        raise ValueError("adapter registry structure is invalid")
    freshness_days = registry.get("freshness_days")
    if not isinstance(freshness_days, int) or isinstance(freshness_days, bool) or freshness_days < 1:
        raise ValueError("adapter registry freshness_days must be a positive integer")
    today = today or date.today()
    adapters = registry["adapters"]
    for agent, entry in adapters.items():
        if not isinstance(agent, str) or not agent or not isinstance(entry, dict) or not isinstance(entry.get("aliases"), list) or not entry["aliases"]:
            raise ValueError(f"adapter registry entry is invalid: {agent}")
        if any(not isinstance(alias, str) or not alias.strip() for alias in entry["aliases"]):
            raise ValueError(f"adapter aliases are invalid: {agent}")
        if not isinstance(entry.get("capabilities"), dict) or not isinstance(entry.get("config"), dict):
            raise ValueError(f"adapter registry capability or config is invalid: {agent}")
        config = entry["config"]
        if not isinstance(config.get("write_allowlist"), list) or any(not isinstance(value, str) or not value.strip() for value in config["write_allowlist"]):
            raise ValueError(f"adapter registry write allowlist is invalid: {agent}")
        if not isinstance(config.get("paths", []), list) or any(not isinstance(value, str) or not value for value in config.get("paths", [])):
            raise ValueError(f"adapter registry paths are invalid: {agent}")
        if not isinstance(config.get("format", "unknown"), str) or config.get("format", "unknown") not in {"toml", "json", "yaml", "gui-only", "unknown"}:
            raise ValueError(f"adapter registry format is invalid: {agent}")
        capabilities = entry["capabilities"]
        required_capabilities = {"config_read", "config_write", "session_summary", "workspace_rules", "tool_execution", "verification", "rollback"}
        allowed_capabilities = {"confirmed", "probable", "unsupported", "unknown"}
        if not required_capabilities.issubset(capabilities) or any(not isinstance(capabilities.get(key), str) or capabilities[key] not in allowed_capabilities for key in required_capabilities):
            raise ValueError(f"adapter registry capabilities are invalid: {agent}")
        evidence = entry.get("evidence")
        if not isinstance(evidence, dict) or not isinstance(evidence.get("checked_at"), str) or not isinstance(evidence.get("source"), str) or not evidence["source"].strip() or not isinstance(evidence.get("confidence"), str) or evidence["confidence"] not in {"confirmed", "probable", "unknown"}:
            raise ValueError(f"adapter registry evidence date is invalid: {agent}")
        try:
            checked_at = date.fromisoformat(evidence["checked_at"])
        except ValueError as exc:
            raise ValueError(f"adapter registry evidence date is invalid: {agent}") from exc
        entry["evidence_stale"] = (today - checked_at).days > freshness_days or checked_at > today
    return adapters


def known_config_paths(agent: str, entry: dict, home: Path, env: dict[str, str]) -> list[Path]:
    """Return only paths whose location is established by a known convention.

    Trae and WorkBuddy paths are intentionally omitted until their per-version
    config locations have been verified. Their app presence is still detected.
    """
    candidates: list[Path] = []
    replacements = {
        "$CODEX_HOME": env.get("CODEX_HOME", str(home / ".codex")),
        "$HOME": str(home),
        "$XDG_CONFIG_HOME": env.get("XDG_CONFIG_HOME", str(home / ".config")),
    }
    for template in entry["config"].get("paths", []):
        if "$APPDATA" in template and not env.get("APPDATA"):
            continue
        expanded = template
        for key, value in replacements.items():
            expanded = expanded.replace(key, value)
        if "$APPDATA" in expanded:
            expanded = expanded.replace("$APPDATA", env["APPDATA"])
        if "$" not in expanded:
            candidates.append(Path(expanded).expanduser())
    return candidates


def known_app_paths(agent: str, env: dict[str, str]) -> list[Path]:
    """Find common Windows GUI install locations without reading app data."""
    local_app_data = env.get("LOCALAPPDATA")
    if not local_app_data:
        return []
    root = Path(local_app_data) / "Programs"
    candidates = {
        "opencode": [root / "ai.opencode.desktop" / "opencode-desktop.exe"],
        "trae": [root / "Trae CN" / "Trae CN.exe", root / "Trae Global" / "Trae.exe"],
        "workbuddy": [root / "WorkBuddy" / "WorkBuddy.exe"],
    }.get(agent, [])
    return [path for path in candidates if path.is_file()]


def discover(env: dict[str, str] | None = None, home: Path | None = None, path_lookup=shutil.which, registry_path: Path = REGISTRY_PATH, today: date | None = None) -> list[dict[str, object]]:
    env = dict(os.environ if env is None else env)
    home = (home or Path.home()).expanduser()
    adapters = load_registry(registry_path, today)
    results: list[dict[str, object]] = []
    for agent, entry in adapters.items():
        commands = tuple(entry["aliases"])
        executables = {command: path_lookup(command) for command in commands}
        found_commands = {command: resolved for command, resolved in executables.items() if resolved}
        config_paths = known_config_paths(agent, entry, home, env)
        existing_configs = [str(path.resolve()) for path in config_paths if path.is_file()]
        installed_apps = [str(path.resolve()) for path in known_app_paths(agent, env)]
        state = "confirmed" if found_commands or existing_configs or installed_apps else "not_found"
        registered = deepcopy(entry["capabilities"])
        stale = entry["evidence_stale"]
        config_read = registered["config_read"] if existing_configs and not stale else "unknown"
        codex_root = Path(env.get("CODEX_HOME", home / ".codex")).expanduser()
        session_summary = registered["session_summary"] if agent == "codex" and (codex_root / "sessions").is_dir() and not stale else "unknown"
        version_known = False
        allowlist = entry["config"]["write_allowlist"]
        write_capability = registered["config_write"] if version_known and not stale and allowlist else "unknown"
        if stale:
            registered = {key: "unknown" for key in registered}
        registered["config_read"] = config_read
        registered["config_write"] = write_capability
        registered["session_summary"] = session_summary
        evidence = deepcopy(entry["evidence"])
        evidence["confidence"] = "unknown" if stale else evidence.get("confidence", "unknown")
        results.append({
            "agent": agent,
            "state": state,
            "commands": found_commands,
            "config_paths": existing_configs,
            "config_locations_supported": bool(entry["config"].get("paths")),
            "capability": {
                "agent_id": agent,
                "display_name": entry.get("display_name", agent.title()),
                "version": None,
                "version_scope": entry.get("version_scope", "未核验版本"),
                "presence": {"state": state, "commands": sorted(found_commands), "paths": existing_configs, "application_paths": installed_apps},
                "capabilities": {
                    "config_read": config_read,
                    "config_write": write_capability,
                    "session_summary": session_summary,
                    "workspace_rules": "unknown",
                    "tool_execution": registered["tool_execution"] if found_commands and not stale else "unknown",
                    "verification": registered["verification"] if not stale else "unknown",
                    "rollback": registered["rollback"] if existing_configs and not stale else "unknown",
                },
                "config": {"format": entry["config"].get("format", "unknown"), "files": existing_configs, "write_allowlist": allowlist if version_known and not stale else []},
                "evidence": [evidence],
                "safety": {"max_automatic_risk": entry.get("max_automatic_risk", "R0"), "credential_values_read": False},
                "status": "active" if state == "confirmed" and not stale else "stale" if stale else "read_only",
            },
            "registry_evidence_stale": stale,
        })
    for index, result in enumerate(results):
        errors = validate_document([result], "inventory")
        if errors:
            raise ValueError(f"internal AgentCapability {index} does not match schema: {'; '.join(errors)}")
    return results


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", action="store_true", help="emit machine-readable inventory")
    parser.add_argument("--registry", type=Path, default=REGISTRY_PATH)
    args = parser.parse_args()
    results = discover(registry_path=args.registry)
    if args.json:
        print(json.dumps(results, ensure_ascii=False, indent=2))
        return 0
    for result in results:
        state = "CONFIRMED" if result["state"] == "confirmed" else "NOT_FOUND"
        print(f"{state} {result['agent']}")
        commands = result["commands"]
        for command, path in commands.items():
            print(f"  command {command}: {path}")
        for config in result["config_paths"]:
            print(f"  config file exists: {config}")
        for application in result["capability"]["presence"].get("application_paths", []):
            print(f"  application found: {application}")
        if result["state"] == "confirmed" and not result["config_locations_supported"]:
            print("  config location: NOT_CHECKED for this product/version")
    print("Inventory is read-only. It does not print configuration contents or credentials.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
