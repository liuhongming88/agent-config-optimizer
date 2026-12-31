from __future__ import annotations

import importlib.util
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "validate_plan.py"
SPEC = importlib.util.spec_from_file_location("validate_plan", SCRIPT)
MODULE = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
SPEC.loader.exec_module(MODULE)


def worker(worker_id: str, dependencies: list[str] | None = None) -> dict:
    return {
        "id": worker_id,
        "goal": f"work {worker_id}",
        "scope": {"read": ["src/**"], "write": [f"src/{worker_id}/**"]},
        "dependencies": dependencies or [],
        "acceptance": [{"type": "command", "argv": ["python", "-m", "unittest"], "expect_exit": 0}],
    }


def plan(workers: list[dict] | None = None) -> dict:
    return {
        "schema_version": 1,
        "goal": "complete and verify",
        "limits": {"max_parallel": 2, "max_rounds": 20, "max_runtime_seconds": 86400},
        "acceptance": [{"type": "command", "argv": ["python", "-m", "unittest"], "expect_exit": 0}],
        "workers": [worker("a"), worker("b", ["a"])] if workers is None else workers,
    }


class ValidatePlanTests(unittest.TestCase):
    def test_accepts_valid_dependent_workers(self) -> None:
        self.assertEqual(MODULE.validate(plan()), [])

    def test_rejects_duplicate_worker_id(self) -> None:
        errors = MODULE.validate(plan([worker("a"), worker("a")]))
        self.assertTrue(any("duplicate worker id" in error for error in errors))

    def test_rejects_unknown_dependency(self) -> None:
        errors = MODULE.validate(plan([worker("a", ["missing"])]))
        self.assertTrue(any("unknown dependency" in error for error in errors))

    def test_rejects_cycle(self) -> None:
        errors = MODULE.validate(plan([worker("a", ["b"]), worker("b", ["a"])]))
        self.assertIn("worker dependency graph contains a cycle", errors)

    def test_rejects_missing_worker_acceptance(self) -> None:
        item = worker("a")
        item["acceptance"] = []
        self.assertTrue(any("acceptance" in error for error in MODULE.validate(plan([item]))))

    def test_rejects_shell_templates(self) -> None:
        item = worker("a")
        item["start_command"] = "codex exec --full-auto"
        self.assertTrue(any("executable shell command templates" in error for error in MODULE.validate(plan([item]))))

    def test_rejects_shell_string_instead_of_argv(self) -> None:
        item = worker("a")
        item["acceptance"] = [{"type": "command", "argv": "pytest", "expect_exit": 0}]
        self.assertTrue(any("acceptance" in error for error in MODULE.validate(plan([item]))))

    def test_rejects_runtime_over_24_hours(self) -> None:
        data = plan()
        data["limits"]["max_runtime_seconds"] = 86401
        self.assertTrue(any("max_runtime_seconds" in error for error in MODULE.validate(data)))

    def test_rejects_missing_root_acceptance(self) -> None:
        data = plan()
        data["acceptance"] = []
        self.assertTrue(any("plan acceptance" in error for error in MODULE.validate(data)))

    def test_accepts_pytest_config_flag(self) -> None:
        item = worker("a")
        item["acceptance"] = [
            {"type": "command", "argv": ["pytest", "-c", "pytest.ini"], "expect_exit": 0}
        ]
        self.assertEqual(MODULE.validate(plan([item])), [])

    def test_rejects_python_inline_code(self) -> None:
        item = worker("a")
        item["acceptance"] = [
            {"type": "command", "argv": ["python", "-c", "print('unsafe')"], "expect_exit": 0}
        ]
        self.assertTrue(any("acceptance" in error for error in MODULE.validate(plan([item]))))

    def test_rejects_node_inline_code(self) -> None:
        item = worker("a")
        item["acceptance"] = [
            {"type": "command", "argv": ["node", "--eval", "console.log(1)"], "expect_exit": 0}
        ]
        self.assertTrue(any("acceptance" in error for error in MODULE.validate(plan([item]))))

    def test_rejects_absolute_worker_write_scope(self) -> None:
        item = worker("a")
        item["scope"]["write"] = ["C:\\temp\\out"]
        self.assertTrue(any("scope.write" in error for error in MODULE.validate(plan([item]))))

    def test_rejects_parent_traversal_worker_scope(self) -> None:
        item = worker("a")
        item["scope"]["write"] = ["../outside"]
        self.assertTrue(any("scope.write" in error for error in MODULE.validate(plan([item]))))

    def test_rejects_drive_relative_worker_scope(self) -> None:
        item = worker("a")
        item["scope"]["write"] = ["C:outside"]
        self.assertTrue(any("scope.write" in error for error in MODULE.validate(plan([item]))))

    def test_rejects_empty_workers(self) -> None:
        self.assertTrue(any("workers must be a non-empty array" in error for error in MODULE.validate(plan([]))))

    def test_rejects_overlapping_parallel_write_scopes(self) -> None:
        first = worker("a")
        second = worker("b")
        second["scope"]["write"] = ["src/a/private/**"]
        errors = MODULE.validate(plan([first, second]))
        self.assertTrue(any("overlapping write scopes" in error for error in errors))

    def test_reports_cycle_even_when_another_plan_error_exists(self) -> None:
        data = plan([worker("a", ["b"]), worker("b", ["a"])])
        data["goal"] = ""
        self.assertIn("worker dependency graph contains a cycle", MODULE.validate(data))

    def test_rejects_absolute_file_exists_acceptance(self) -> None:
        data = plan()
        data["acceptance"] = [{"type": "file_exists", "path": "C:\\Windows\\win.ini"}]
        self.assertTrue(any("plan acceptance" in error for error in MODULE.validate(data)))


if __name__ == "__main__":
    unittest.main()
