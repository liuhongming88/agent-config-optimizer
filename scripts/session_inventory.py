#!/usr/bin/env python3
"""读取 Codex 本地会话的最小任务摘要，不输出完整对话或凭据。"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import time
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

from validate_models import validate_document

SECRET_PATTERNS = (
    re.compile(r"(?i)(api[_-]?key|token|password|secret|authorization)\s*[:=]\s*[^\s,;]+"),
    re.compile(r"(?i)bearer\s+[a-z0-9._-]+"),
)
PATH_RE = re.compile(r"(?:[A-Za-z]:\\[^\s]+|/[^\s]+)")
URL_RE = re.compile(r"https?://[^\s]+")
TASK_CATEGORIES = {
    "代码": ("代码", "编程", "bug", "修复", "测试", "重构", "开发"),
    "配置": ("配置", "安装", "设置", "启动", "连接", "优化"),
    "文档": ("文档", "README", "说明", "教程", "总结"),
    "交付": ("交付", "原型", "小样", "海报", "视频", "课件", "游戏"),
    "分析": ("分析", "核查", "审查", "评估", "研究"),
}


def redact(value: str) -> str:
    value = URL_RE.sub("<URL>", value)
    value = PATH_RE.sub("<PATH>", value)
    for pattern in SECRET_PATTERNS:
        value = pattern.sub("<REDACTED>", value)
    return " ".join(value.split())[:240]


def text_parts(value: Any) -> Iterable[str]:
    if isinstance(value, str):
        yield value
    elif isinstance(value, list):
        for item in value:
            yield from text_parts(item)
    elif isinstance(value, dict):
        if value.get("type") in {"input_text", "output_text", "text"}:
            yield from text_parts(value.get("text", value.get("content", "")))
        elif "content" in value:
            yield from text_parts(value["content"])


def classify(text: str) -> list[str]:
    lowered = text.lower()
    return [name for name, words in TASK_CATEGORIES.items() if any(word.lower() in lowered for word in words)]


def fingerprint(goal: str, categories: list[str]) -> str:
    normalized = "|".join([" ".join(goal.lower().split()), *sorted(categories)])
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()[:16]


def load_index(path: Path) -> dict[str, dict[str, str]]:
    result: dict[str, dict[str, str]] = {}
    if not path.is_file():
        return result
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        try:
            item = json.loads(line)
        except json.JSONDecodeError:
            continue
        if item.get("id"):
            result[item["id"]] = {
                "thread_name": redact(str(item.get("thread_name", ""))),
                "updated_at": str(item.get("updated_at", "")),
            }
    return result


def read_session(path: Path) -> tuple[str | None, list[str], Counter[str]]:
    session_id = None
    snippets: list[str] = []
    categories: Counter[str] = Counter()
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        try:
            row = json.loads(line)
        except json.JSONDecodeError:
            continue
        payload = row.get("payload", {})
        if row.get("type") == "session_meta":
            session_id = payload.get("id") or payload.get("session_id")
        if row.get("type") != "response_item" or payload.get("role") != "user":
            continue
        text = redact(" ".join(text_parts(payload.get("content", []))))
        if text:
            snippets.append(text)
            categories.update(classify(text))
    return session_id, snippets[-5:], categories


def main() -> int:
    parser = argparse.ArgumentParser(description="安全读取 Codex 会话任务摘要")
    parser.add_argument("--codex-home", type=Path, default=Path.home() / ".codex")
    parser.add_argument("--days", type=int, default=30)
    parser.add_argument("--limit", type=int, default=30)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()

    sessions_dir = args.codex_home / "sessions"
    index = load_index(args.codex_home / "session_index.jsonl")
    candidates = sorted(sessions_dir.rglob("rollout-*.jsonl"), key=lambda p: p.stat().st_mtime, reverse=True)
    cutoff = max(0, args.days) * 86400
    now = time.time()
    rows = []
    totals: Counter[str] = Counter()
    for path in candidates:
        if cutoff and now - path.stat().st_mtime > cutoff:
            continue
        session_id, snippets, categories = read_session(path)
        if not session_id and not snippets:
            continue
        meta = index.get(session_id or "", {})
        totals.update(categories)
        updated_at = datetime.fromtimestamp(path.stat().st_mtime, timezone.utc).isoformat()
        goal = meta.get("thread_name", "") or (snippets[-1] if snippets else "未命名任务")
        task_record = {
            "task_id": session_id or fingerprint(goal, sorted(categories)),
            "source": {"type": "session_summary", "ref": session_id or "redacted"},
            "scope": {"agent": "codex", "privacy": "local"},
            "goal": goal,
            "inputs": [],
            "constraints": [],
            "workflow": [],
            "failures": [],
            "acceptance": [],
            "outcome": {"status": "unknown", "artifacts": [], "rollback": ""},
            "signals": {"rework_count": None, "correction_count": None, "duration_ms": None},
            "confidence": "observed",
            "created_at": updated_at,
            "updated_at": updated_at,
        }
        errors = validate_document(task_record, "task")
        if errors:
            raise ValueError(f"internal TaskRecord does not match schema: {'; '.join(errors)}")
        rows.append({
            "session_id": session_id,
            "thread_name": meta.get("thread_name", ""),
            "updated_at": meta.get("updated_at", "") or updated_at,
            "source_file": str(path.relative_to(args.codex_home)),
            "user_message_count_sampled": len(snippets),
            "task_categories": sorted(categories),
            "task_snippets": snippets,
            "task_fingerprint": fingerprint(goal, sorted(categories)),
            "task_record": task_record,
            "evidence_count": len(snippets),
            "categories": sorted(categories),
        })
        if len(rows) >= max(1, args.limit):
            break
    result = {
        "mode": "local_codex_sessions_metadata_and_redacted_user_snippets",
        "source": str(sessions_dir),
        "days": args.days,
        "sessions": rows,
        "category_counts": dict(totals),
        "privacy": ["不读取 SQLite", "不输出助手内部推理", "路径、URL 和疑似凭据已脱敏"],
    }
    if args.json:
        for row in rows:
            errors = validate_document(row["task_record"], "task")
            if errors:
                print(f"FAIL generated TaskRecord does not match schema: {'; '.join(errors)}", file=sys.stderr)
                return 2
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print(f"发现 {len(rows)} 个会话，分类统计 {dict(totals)}")
        for row in rows:
            print(f"- {row['updated_at']} {row['thread_name'] or row['session_id']}")
            for snippet in row["task_snippets"][-2:]:
                print(f"  {snippet}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
