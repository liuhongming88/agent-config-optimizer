# 多 Agent 适配器契约

每个 Agent 适配器必须提供以下信息。缺少任何关键字段时只能做只读发现。字段以 `references/capability-model.md` 为准，下面的契约用于产品适配器登记。

```yaml
agent: "产品名称"
version_scope: "已验证的版本范围"
discovery:
  commands: []
  paths: []
config:
  format: "toml|json|yaml|gui-only|unknown"
  files: []
capabilities:
  read: true
  write: false
  session_summary: false
  workspace_rules: "unknown|confirmed"
  tool_execution: "unknown|confirmed"
  verification: "unknown|confirmed"
  rollback: "unknown|confirmed"
write_allowlist: []
validation:
  commands: []
  manual_steps: []
rollback:
  method: ""
evidence:
  source: "官方文档、版本实测或应用行为"
  checked_at: "ISO-8601"
  confidence: "confirmed|probable|unknown"
```

## 适配器生命周期

1. 发现产品和版本，记录原始证据。
2. 确认配置格式、优先级和生效方式。
3. 用临时副本验证最小读写和回滚。
4. 添加一项白名单动作和对应测试。
5. 记录版本范围和核验日期。
6. 产品升级后重新核验，失效时自动降级为只读。

适配器不得隐藏失败、修改未列入白名单的键、删除未知字段、读取凭据值或把另一个 Agent 的配置键当作通用标准。适配器输出必须能转换为 `AgentCapability`，任务输入和结果必须能关联到 `TaskRecord`。

