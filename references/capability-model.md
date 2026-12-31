# 统一 Agent 能力结构

所有 Agent 发现结果都转换为 `AgentCapability`。配置键和产品特有命令留在适配器中，统一模型只描述能力、证据和边界。

## 核心字段

```json
{
  "agent_id": "codex",
  "display_name": "Codex",
  "version": "redacted-or-unknown",
  "version_scope": "已核验版本范围",
  "presence": {"state": "confirmed|probable|not_found", "commands": [], "paths": []},
  "capabilities": {
    "config_read": "confirmed|probable|unsupported|unknown",
    "config_write": "confirmed|probable|unsupported|unknown",
    "session_summary": "confirmed|probable|unsupported|unknown",
    "workspace_rules": "confirmed|probable|unsupported|unknown",
    "tool_execution": "confirmed|probable|unsupported|unknown",
    "verification": "confirmed|probable|unsupported|unknown",
    "rollback": "confirmed|probable|unsupported|unknown"
  },
  "config": {"format": "toml|json|yaml|gui-only|unknown", "files": [], "write_allowlist": []},
  "evidence": [{"source": "官方文档或版本实测", "checked_at": "ISO-8601", "confidence": "confirmed"}],
  "safety": {"max_automatic_risk": "R0|R1|R2|R3", "credential_values_read": false},
  "status": "active|read_only|stale|retired"
}
```

## 路由规则

1. `presence.state=not_found` 不参与执行。
2. 任何关键能力为 `unknown` 时，只允许 `discover`。
3. `config_write=confirmed` 且有白名单、备份和验证方法时，才允许 `safe-apply`。
4. `session_summary=confirmed` 才能自动读取历史会话摘要。
5. `verification` 或 `rollback` 不可用时，不能提交不可逆或全局改动。
6. 版本超出 `version_scope` 时将 `status` 改为 `stale`，自动降级为只读。

## 机器校验

发现脚本输出前会用 `references/schemas/agent-capability.schema.json` 校验每条能力记录。其他适配器输出使用 `python scripts/validate_models.py capability <record.json>`；完整发现清单使用 `python scripts/validate_models.py inventory <inventory.json>`。缺少必需能力字段、出现未知枚举或字段类型不匹配时，校验失败并阻止该记录被当成有效能力描述。

