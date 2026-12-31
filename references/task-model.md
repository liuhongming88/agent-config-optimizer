# 统一任务结构

所有任务来源都转换为同一种 `TaskRecord`。来源可以是当前对话、Codex 会话摘要、用户提供的任务清单、项目状态或一次实际执行。任务记录保存工作模式和验收证据，不保存不必要的完整对话。

## 核心字段

```json
{
  "task_id": "stable-id",
  "source": {"type": "current_session", "ref": "redacted"},
  "scope": {"agent": "codex", "project": "redacted", "privacy": "local"},
  "goal": "一句话目标",
  "intent": {"desired_outcome": "用户想改变的结果", "signals": [], "confidence": "observed|inferred|unknown"},
  "inputs": [{"kind": "file|text|command|asset", "description": ""}],
  "constraints": ["只能修改指定目录"],
  "workflow": [
    {"step_id": "s1", "action": "discover", "tool": "", "status": "PASS", "evidence": []}
  ],
  "failures": [{"step_id": "s1", "kind": "blocked|wrong_scope|validation|tool", "summary": ""}],
  "acceptance": [{"kind": "command|file|manual|metric", "condition": "", "status": "NOT_CHECKED", "evidence": []}],
  "execution_control": {"stage": "CORE", "next": "BUILD", "open_risks": [], "review_status": "PENDING", "properties": [], "review_required": false},
  "outcome": {"status": "completed|partial|blocked", "artifacts": [], "rollback": ""},
  "signals": {"rework_count": 0, "correction_count": 0, "duration_ms": null},
  "confidence": "observed|inferred|confirmed",
  "created_at": "ISO-8601",
  "updated_at": "ISO-8601"
}
```

## 使用规则

- `goal` 描述用户要达到的状态，不复制整段提示词。
- `intent` 保存意图规划的最小结果。`desired_outcome` 是用户结果，不是实施手段；`signals` 记录支持判断的用户表达或当前事实；`confidence=unknown` 时不能把推测写成验收条件。
- `workflow` 只记录实际执行步骤，计划步骤放在单独的预览中。
- `acceptance` 必须可观察。无法执行的人工检查标为 `NOT_CHECKED`。
- `signals` 是测量结果，不用任务数量代替性能。尚未观测的次数填 `null`，不要用零代替未知。
- 会话摘要没有执行与验收证据时，`outcome.status` 使用 `unknown`，不得推断为成功或失败。
- `confidence=observed` 表示来自真实记录。`inferred` 表示模型归纳，`confirmed` 需要用户或独立证据确认。
- `execution_control` 是验收辅助字段，不替代 `outcome` 或运行时状态。`stage` 按 `CORE → BUILD → DEPTH → POLISH → MUST_NOT_BREAK → REVIEW → SHIP` 推进，`review_status=UNREVIEWED` 时不得写成独立评审通过。
- 同类任务可以用脱敏后的 `task_fingerprint` 聚类。指纹不能包含完整路径、客户名、代码内容或凭据。
- 写入或传递机器可读记录前，运行 `python scripts/validate_models.py task <record.json>`。校验器只依赖 Python 标准库，字段约束以 `references/schemas/task-record.schema.json` 为准。
- 校验器仅接受其显式支持的 Schema 关键字；新增标准关键字但尚未实现时会报错，不会静默忽略。它验证结构，不证明字段里的证据真实。

## 任务状态

`captured → normalized → analyzed → templated → experimented → adopted`。

出现冲突、失败或隐私风险时转为 `quarantined`。用户拒绝或两次实验失败时转为 `retired`，不得自动再次启用。

