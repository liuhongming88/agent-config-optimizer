# 量测记录格式

`compare_runs.py` 只比较记录中的数值和声明，不会替用户验证数据是否真实。每次测试使用同一 Codex 版本、同一任务、同一输入、同一环境和同一验收方式。变更前至少做两轮 A/A，估计噪声；最小有意义变化、样本数和停损条件在变更前写好。不同指标不共享一个固定百分比门槛。

高频任务先各自形成脱敏后的逐次记录，再运行 `python scripts/task_baseline.py <run1.json> <run2.json> ... --output <baseline.json> --label <name> --kind baseline`。改动后使用同一命令加 `--kind after` 生成改后汇总。两组记录必须保持任务指纹、环境、指标、单位、改进方向和范围一致。工具输出中位数、取值范围、验收率、误触发数和样本数，不推导速度倍数。输入记录不得包含客户内容、完整路径或凭据。

候选规则晋级时，`candidate_registry.py` 必须同时读取基线和改后汇总，通过文件 SHA-256 绑定记录，并核对任务指纹、环境、指标、单位、方向和范围。晋级收益由两组中位数按改进方向计算，不能通过命令行直接填写。汇总仍来自调用方提供的逐次记录，脚本无法证明这些原始观测没有被伪造。

基线示例：

```json
{
  "metric": "task_wall_time",
  "unit": "seconds",
  "environment": "Codex desktop version and machine identifier",
  "workload": "same task fixture and acceptance checklist",
  "value": 120.0,
  "acceptance_passed": true,
  "false_triggers": 0,
  "improve_when": "lower",
  "scope": "project",
  "noise": 3.0,
  "samples": 10,
  "min_samples": 10,
  "material_change": 6.0,
  "anomaly_reviewed": false,
  "independent_review": false,
  "guardrails_passed": true
}
```

逐次记录至少包含 `task_id`、`task_fingerprint`、`environment`、`metric`、`unit`、`value`、布尔型 `acceptance_passed`、`false_triggers`、`improve_when` 和 `scope`。数值必须是有限数字，拒绝 NaN、Infinity 和布尔值冒充数字。改后记录保持上述字段一致。`noise` 和 `material_change` 可仅放在基线记录中。`material_change` 是该指标事前登记的最小有意义绝对变化，单位与 `value` 相同。`guardrails_passed` 必须由实际检查支持，例如正确性、权限边界、失败率或交付验收。脚本要求变化超过两倍噪声和事前登记的最小变化，样本达标且护栏显式通过。

相对改善超过 10 倍时，两份记录都须有 `anomaly_reviewed: true`，并检查缓存、输入规模、执行步骤和失败处理。超过 100 倍时还须有 `independent_review: true`，并保留复核证据。布尔字段只是声明，审阅者仍须检查原始日志或可复跑步骤。

GUI 设定无法可靠自动读回时，在证据中记录人工查看的选择器状态或截图，并注明客户端版本。没有可重复的基线时，不计算倍数。Codex 服务没有向当前账号暴露的用量数据必须标为未知，不可用上下文窗口大小代替实际 token 消耗。
