#!/usr/bin/env python3
"""Validate TaskRecord, AgentCapability, or agent inventory JSON with bundled schemas."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
SCHEMAS = {
    "task": "task-record.schema.json",
    "capability": "agent-capability.schema.json",
}
SUPPORTED_KEYWORDS = {
    "$schema", "title", "type", "required", "properties", "items", "enum",
    "minLength", "minItems", "additionalProperties",
}


def schema_compatibility_errors(schema: Any, path: str = "$schema") -> list[str]:
    """Reject schema constructs this dependency-free validator cannot enforce."""
    if isinstance(schema, list):
        return [error for index, item in enumerate(schema) for error in schema_compatibility_errors(item, f"{path}[{index}]")]
    if not isinstance(schema, dict):
        return []
    errors = [f"{path} uses unsupported keyword '{key}'" for key in schema if key not in SUPPORTED_KEYWORDS]
    for key in ("properties",):
        for name, child in schema.get(key, {}).items():
            errors.extend(schema_compatibility_errors(child, f"{path}.{name}"))
    for key in ("items",):
        if key in schema:
            errors.extend(schema_compatibility_errors(schema[key], f"{path}.{key}"))
    return errors


def matches_type(value: Any, expected: str) -> bool:
    if expected == "object":
        return isinstance(value, dict)
    if expected == "array":
        return isinstance(value, list)
    if expected == "string":
        return isinstance(value, str)
    if expected == "boolean":
        return isinstance(value, bool)
    if expected == "integer":
        return isinstance(value, int) and not isinstance(value, bool)
    if expected == "number":
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    if expected == "null":
        return value is None
    return False


def validate_value(value: Any, schema: dict[str, Any], path: str = "$ ") -> list[str]:
    errors: list[str] = []
    expected = schema.get("type")
    if expected is not None:
        types = expected if isinstance(expected, list) else [expected]
        if not any(matches_type(value, item) for item in types):
            return [f"{path.rstrip()} must be {' or '.join(types)}"]

    if "enum" in schema and value not in schema["enum"]:
        errors.append(f"{path.rstrip()} must match an allowed value")
    if isinstance(value, str):
        if len(value) < schema.get("minLength", 0):
            errors.append(f"{path.rstrip()} is shorter than minLength")
    elif isinstance(value, list):
        if len(value) < schema.get("minItems", 0):
            errors.append(f"{path.rstrip()} has fewer than minItems")
        item_schema = schema.get("items")
        if isinstance(item_schema, dict):
            for index, item in enumerate(value):
                errors.extend(validate_value(item, item_schema, f"{path.rstrip()}[{index}]"))
    elif isinstance(value, dict):
        for key in schema.get("required", []):
            if key not in value:
                errors.append(f"{path.rstrip()} missing required field '{key}'")
        properties = schema.get("properties", {})
        for key, child in value.items():
            if key in properties:
                errors.extend(validate_value(child, properties[key], f"{path.rstrip()}.{key}"))
            elif schema.get("additionalProperties") is False:
                errors.append(f"{path.rstrip()} has unknown field '{key}'")
    return errors


def validate_document(data: Any, kind: str) -> list[str]:
    if kind == "inventory":
        if not isinstance(data, list):
            return ["$ must be an array of inventory entries"]
        errors: list[str] = []
        schema_path = ROOT / "references" / "schemas" / SCHEMAS["capability"]
        schema = json.loads(schema_path.read_text(encoding="utf-8"))
        compatibility = schema_compatibility_errors(schema)
        if compatibility:
            return compatibility
        for index, item in enumerate(data):
            if not isinstance(item, dict) or "capability" not in item:
                errors.append(f"$[{index}] missing capability object")
                continue
            errors.extend(validate_value(item["capability"], schema, f"$[{index}].capability"))
        return errors
    schema_path = ROOT / "references" / "schemas" / SCHEMAS[kind]
    schema = json.loads(schema_path.read_text(encoding="utf-8"))
    compatibility = schema_compatibility_errors(schema)
    if compatibility:
        return compatibility
    return validate_value(data, schema)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("kind", choices=("task", "capability", "inventory"))
    parser.add_argument("input", type=Path, help="JSON file to validate")
    args = parser.parse_args()
    try:
        data = json.loads(args.input.read_text(encoding="utf-8"))
        errors = validate_document(data, args.kind)
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        print(f"FAIL {args.kind} JSON could not be read ({type(exc).__name__})")
        return 2
    if errors:
        for error in errors:
            print(f"FAIL {error}")
        return 1
    print(f"PASS {args.kind} schema validation")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
