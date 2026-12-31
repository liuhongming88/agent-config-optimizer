"""按 TaskRecord 生成验收项，复核覆盖和本地证据。"""
import argparse
import hashlib
import json
from pathlib import Path
import re

from validate_models import validate_document

RULES = (
    (r"恢复|续跑|续接|重启|崩溃|长任务|长续航|resume|recover", "恢复", (
        "中断后从首个未通过项继续，已完成任务不重启",
        "并发恢复只有一个执行者，原进程存活时不干扰它",
        "损坏状态或无效工作区不执行，正常任务仍可恢复",
        "持锁进程异常退出后可重新取得锁")),
    (r"配置|写入|修改|同步|更新|config|write", "变更", (
        "越界写入被拒绝，原文件保持不变", "验证失败可从已校验备份恢复原内容")),
    (r"外部操作|副作用|发送|支付|发布|重试|重放|续跑|续接|resume", "幂等", (
        "已成功动作不重复，结果未知时暂停并核对",)),
    (r"性能|提速|加速|倍速|benchmark", "性能", ("相同输入下对比基线与改后指标，同时验证结果一致",)),
)

STAGES = ("CORE", "BUILD", "DEPTH", "POLISH", "MUST_NOT_BREAK", "REVIEW", "SHIP")
PROPERTY_RULES = (
    (r"恢复|续跑|续接|重启|崩溃|长任务|长续航|resume|recover", ("state", "transitions", "invariants", "liveness")),
    (r"配置|写入|修改|副作用|发送|支付|发布|config|write", ("preconditions", "postconditions", "invariants")),
)


def read_task(path):
    task = json.loads(path.read_text(encoding="utf-8-sig"))
    errors = validate_document(task, "task")
    if errors:
        raise ValueError(errors[0])
    return task


def key(row):
    return hashlib.sha256(json.dumps([row["kind"], row["condition"].strip()]).encode()).hexdigest()


def plan(task):
    rows = list(task["acceptance"])
    seen = {row["condition"].strip() for row in rows}
    def add(source, condition, priority):
        if condition.strip() not in seen:
            rows.append(dict(kind="manual", condition=condition, status="NOT_CHECKED",
                             evidence=[], source=source, priority=priority))
            seen.add(condition.strip())
    goals = task.get("requirements", [task["goal"]])
    if not isinstance(goals, list) or not goals or not all(isinstance(g, str) and g.strip() for g in goals):
        raise ValueError("invalid requirements")
    for i, goal in enumerate(goals, 1):
        add(f"需求{i}", goal.strip(), "P1")
    for failure in task["failures"]:
        add(failure["step_id"], "回归验证：" + failure["summary"], "P0")
    context = " ".join([task["goal"], *goals, *(step["action"] for step in task["workflow"])])
    for pattern, source, checks in RULES:
        if re.search(pattern, context, re.I):
            for check in checks:
                add(source, check, "P1" if source == "性能" else "P0")
    return sorted(rows, key=lambda row: row.get("priority", "P1"))


def control(task):
    """生成精简的阶段控制面，不创建第二套任务状态。"""
    context = " ".join([task["goal"], *(step["action"] for step in task["workflow"])])
    properties = {p for pattern, values in PROPERTY_RULES if re.search(pattern, context, re.I) for p in values}
    return {"stage": task.get("stage", "CORE") if task.get("stage", "CORE") in STAGES else "CORE",
            "next": "BUILD", "open_risks": [f["summary"] for f in task["failures"] if f.get("kind") in {"blocked", "validation"}],
            "review_status": "PENDING", "properties": sorted(properties),
            "review_required": bool(properties)}


def verified(proof, root):
    if not isinstance(proof, dict):
        return False
    if proof.get("kind") == "command":
        code = proof.get("exit_code")
        label = proof.get("label")
        return type(code) is int and code == 0 and isinstance(label, str) and bool(label.strip())
    name = proof.get("name")
    if proof.get("kind") != "file" or not isinstance(name, str) or not name or Path(name).name != name:
        return False
    path = root / name
    return (path.is_file() and path.resolve().parent == root.resolve() and path.stat().st_size > 0
            and hashlib.sha256(path.read_bytes()).hexdigest() == proof.get("sha256"))


def gaps(task, root, baseline=()):
    rows = task["acceptance"]
    missing = set(baseline) - {key(row) for row in rows}
    issues = [f"缺少原验收项 {item[:12]}" for item in sorted(missing)]
    for row in plan(task):
        if row["status"] != "PASS" or not row["evidence"] or not all(verified(p, root) for p in row["evidence"]):
            issues.append(f"{row.get('priority', 'P1')} {row.get('source', '原验收项')} {key(row)[:12]} {row['status']} 缺少通过证据")
    return issues


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("task", type=Path)
    parser.add_argument("--output", type=Path, help="生成新任务文件，省略时只验收")
    args = parser.parse_args()
    task = read_task(args.task)
    if args.output:
        task["acceptance"] = plan(task)
        task["execution_control"] = control(task)
        if gaps(task, args.output.parent) and task["outcome"]["status"] == "completed":
            task["outcome"]["status"] = "partial"
        with args.output.open("x", encoding="utf-8") as out:
            json.dump(task, out, ensure_ascii=False, indent=2)
        print(len(task["acceptance"]), "项")
        return 0
    issues = gaps(task, args.task.parent)
    print("\n".join(issues) or "PASS")
    return int(bool(issues))


if __name__ == "__main__":
    raise SystemExit(main())
