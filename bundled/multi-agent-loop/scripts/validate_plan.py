#!/usr/bin/env python3
"""校验多智能体 Worker 计划的结构、依赖图、验收条件和预算。"""
from __future__ import annotations

import argparse
import json
from pathlib import PureWindowsPath
import sys
from pathlib import Path


def validate(data: object) -> list[str]:
    errors: list[str] = []
    if not isinstance(data, dict):
        return ["plan must be a JSON object"]
    if not isinstance(data.get("schema_version"), int) or isinstance(data.get("schema_version"), bool) or data["schema_version"] != 1:
        errors.append("schema_version must equal 1")
    if not isinstance(data.get("goal"), str) or not data["goal"].strip():
        errors.append("goal must be a non-empty string")
    limits = data.get("limits")
    if not isinstance(limits, dict):
        errors.append("limits must be an object")
        limits = {}
    for key, low, high in (("max_parallel", 1, 32), ("max_rounds", 1, 1000), ("max_runtime_seconds", 1, 86400)):
        value = limits.get(key)
        if not isinstance(value, int) or isinstance(value, bool) or not low <= value <= high:
            errors.append(f"limits.{key} must be an integer from {low} to {high}")
    if not _acceptance_list(data.get("acceptance")):
        errors.append("plan acceptance must contain at least one valid check")

    workers = data.get("workers")
    if not isinstance(workers, list) or not workers:
        errors.append("workers must be a non-empty array")
        return errors
    ids: list[str] = []
    worker_by_id: dict[str, dict] = {}
    for index, worker in enumerate(workers):
        prefix = f"workers[{index}]"
        if not isinstance(worker, dict):
            errors.append(f"{prefix} must be an object")
            continue
        worker_id = worker.get("id")
        if not isinstance(worker_id, str) or not worker_id.strip():
            errors.append(f"{prefix}.id must be a non-empty string")
            continue
        if worker_id in worker_by_id:
            errors.append(f"duplicate worker id: {worker_id}")
        ids.append(worker_id)
        worker_by_id[worker_id] = worker
        if not isinstance(worker.get("goal"), str) or not worker["goal"].strip():
            errors.append(f"{prefix}.goal must be a non-empty string")
        scope = worker.get("scope")
        if not isinstance(scope, dict) or not _safe_path_list(scope.get("write")):
            errors.append(f"{prefix}.scope.write must be a non-empty string array")
        elif not _safe_path_list(scope.get("read", []), allow_empty=True):
            errors.append(f"{prefix}.scope.read must be a relative path string array")
        if not _acceptance_list(worker.get("acceptance")):
            errors.append(f"{prefix}.acceptance must contain at least one valid check")
        if "start_command" in worker or "resume_command" in worker or "shell" in worker:
            errors.append(f"{prefix} must not contain executable shell command templates")
        deps = worker.get("dependencies", [])
        if not _string_list(deps):
            errors.append(f"{prefix}.dependencies must be a string array")
            continue

    known = set(worker_by_id)
    for worker_id, worker in worker_by_id.items():
        deps = worker.get("dependencies", [])
        if isinstance(deps, list) and _string_list(deps):
            if len(deps) != len(set(deps)):
                errors.append(f"worker {worker_id} has duplicate dependencies")
            for dep in deps:
                if dep not in known:
                    errors.append(f"worker {worker_id} has unknown dependency: {dep}")
                elif dep == worker_id:
                    errors.append(f"worker {worker_id} cannot depend on itself")
    if worker_by_id and all(
        isinstance(worker.get("dependencies", []), list) and _string_list(worker.get("dependencies", []))
        for worker in worker_by_id.values()
    ):
        visiting: set[str] = set()
        visited: set[str] = set()

        def visit(node: str) -> bool:
            if node in visiting:
                return False
            if node in visited:
                return True
            visiting.add(node)
            for dep in worker_by_id[node].get("dependencies", []):
                if dep in worker_by_id and not visit(dep):
                    return False
            visiting.remove(node)
            visited.add(node)
            return True

        for worker_id in worker_by_id:
            if not visit(worker_id):
                errors.append("worker dependency graph contains a cycle")
                break

        # 只有无依赖路径的 Worker 有机会同时运行，因此只检查这些 Worker 的写范围。
        def depends_on(start: str, target: str, seen: set[str] | None = None) -> bool:
            seen = seen or set()
            if start in seen:
                return False
            seen.add(start)
            for dependency in worker_by_id[start].get("dependencies", []):
                if dependency == target or (dependency in worker_by_id and depends_on(dependency, target, seen)):
                    return True
            return False

        valid_scopes = {
            worker_id: worker.get("scope", {}).get("write", [])
            for worker_id, worker in worker_by_id.items()
            if isinstance(worker.get("scope"), dict) and _safe_path_list(worker["scope"].get("write"))
        }
        worker_ids = list(valid_scopes)
        for index, left_id in enumerate(worker_ids):
            for right_id in worker_ids[index + 1:]:
                if depends_on(left_id, right_id) or depends_on(right_id, left_id):
                    continue
                if any(_write_scopes_overlap(left, right) for left in valid_scopes[left_id] for right in valid_scopes[right_id]):
                    errors.append(f"workers {left_id} and {right_id} have overlapping write scopes without a dependency")
    return errors


def _string_list(value: object) -> bool:
    return isinstance(value, list) and all(isinstance(item, str) and item.strip() for item in value)


def _nonempty_string_list(value: object) -> bool:
    return _string_list(value) and bool(value)


def _safe_path_list(value: object, allow_empty: bool = False) -> bool:
    if not isinstance(value, list) or (not allow_empty and not value):
        return False
    for item in value:
        if not isinstance(item, str) or not item.strip():
            return False
        normalized = item.replace("\\", "/")
        windows_path = PureWindowsPath(item)
        if (
            normalized.startswith("/")
            or windows_path.is_absolute()
            or bool(windows_path.drive)
            or ":" in normalized
            or ".." in normalized.split("/")
        ):
            return False
    return True


def _write_scopes_overlap(left: str, right: str) -> bool:
    """Conservative lexical overlap check. Runtime must still resolve links under workspace root."""
    def parts(pattern: str) -> list[str]:
        normalized = pattern.replace("\\", "/").strip("/")
        result: list[str] = []
        for segment in normalized.split("/"):
            if any(char in segment for char in "*?["):
                break
            result.append(segment.casefold())
        return result

    left_parts, right_parts = parts(left), parts(right)
    if not left_parts or not right_parts:
        return True
    common = min(len(left_parts), len(right_parts))
    return left_parts[:common] == right_parts[:common]


def _acceptance_list(value: object) -> bool:
    if not isinstance(value, list) or not value:
        return False
    for check in value:
        if not isinstance(check, dict):
            return False
        kind = check.get("type")
        if kind == "command":
            argv = check.get("argv")
            if not _nonempty_string_list(argv) or not isinstance(check.get("expect_exit"), int) or isinstance(check.get("expect_exit"), bool):
                return False
            executable = Path(argv[0]).name.lower()
            if executable in {"sh", "bash", "zsh", "fish", "cmd", "cmd.exe", "powershell", "powershell.exe", "pwsh", "pwsh.exe", "wsl"}:
                return False
            lowered = [part.lower() for part in argv[1:]]
            # 仅拒绝已知解释器的“内联执行”入口，避免误伤 pytest -c pytest.ini
            # 这类合法参数。shell 本身已在上方整体拒绝。
            inline_flags = {
                "python": {"-c"},
                "python.exe": {"-c"},
                "python3": {"-c"},
                "python3.exe": {"-c"},
                "node": {"-e", "--eval", "-p", "--print"},
                "node.exe": {"-e", "--eval", "-p", "--print"},
                "ruby": {"-e"},
                "ruby.exe": {"-e"},
                "perl": {"-e"},
                "perl.exe": {"-e"},
            }
            if any(part in inline_flags.get(executable, set()) for part in lowered):
                return False
        elif kind == "file_exists":
            path = check.get("path")
            if not isinstance(path, str) or not path.strip() or not _safe_path_list([path]):
                return False
        elif kind == "manual":
            if not isinstance(check.get("condition"), str) or not check["condition"].strip():
                return False
        else:
            return False
    return True


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("plan", type=Path)
    args = parser.parse_args()
    try:
        data = json.loads(args.plan.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        print(f"FAIL cannot read plan: {type(exc).__name__}")
        return 2
    errors = validate(data)
    if errors:
        for error in errors:
            print(f"FAIL {error}")
        return 1
    print(f"PASS worker plan validated: workers={len(data['workers'])}; max_parallel={data['limits']['max_parallel']}; max_runtime_seconds={data['limits']['max_runtime_seconds']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
