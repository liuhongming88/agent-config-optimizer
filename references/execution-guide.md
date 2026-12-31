# 执行详细指南

本文件由 `agent-config-optimizer/SKILL.md` 按需加载。入口文件只保留路由、安全门禁和能力边界，避免每次触发都加载全部命令与交付模板。

## 工作方式

从当前实现推进到全链路落地时，按 `references/implementation-roadmap-current-to-closed-loop.md` 的阶段门执行。该路线图区分现有证据与未完成能力；不得跳过宿主实测，或把派发队列、状态文件、技能安装当成真实后台运行证据。

开始前先选择运行模式和风险等级。默认是 `discover + R0`。只有用户明确授权并且适配器为 `confirmed` 时，才可进入 `safe-apply + R1`。跨项目或全局规则属于 R2，高影响和外部副作用属于 R3，分别需要更严格的范围确认或暂停等待确认。每项候选改动要经过 `preview → snapshot → apply → verify → commit/revert`，其中提交长期规则需要单独通过进化门槛。九阶段协议见 `references/pipeline-protocol.md`，适配器字段和生命周期规则见 `references/adapter-contract.md`。跨轮任务使用 `scripts/optimization_ledger.py` 记录事件和阶段转移，行为评测使用 `references/evaluation-matrix.md`。

### 通用轻量执行循环

对需要工具或命令反复执行、观察、再调整的任务，默认采用轻量循环：先明确目标和可观察验收项，每次执行后记录返回状态、关键观察、证据引用和未知项，再决定下一步。简单、低风险操作可在一个工具调用中完成必要的连续步骤；复杂任务按依赖拆分并交给 `multi-agent-loop`，不强制“一轮只能一个动作”。只汇报当前步骤和依据，不要求或输出隐藏推理。执行环境不可用时明确标记未执行。步数、时间或成本仅在宿主可观测时按任务预算门控；成本不可见时标为 `NOT_CHECKED`，使用步数和时间上限，不编造金额。

长任务状态使用本技能既有 `TaskRecord` 与 `optimization_ledger`，运行时检查点使用 `multi-agent-loop` 的 runtime-state-v2。不得为同一任务并行维护另一套含义重叠的 `general-minimal-loop/state.json`。触发技能本身不会启动守护进程；Codex 崩溃续跑必须通过受管 CLI 任务入口，并依照 `multi-agent-loop` 的 Codex 恢复执行器记录会话 ID、异常退出和续跑证据。

## 自主执行与完成门控

当用户明确要求“一键”“跑完整个任务”或“不要每步问继续”时，把验收条件当作停止信号。除非用户要求先看计划、遇到阻断或触发熔断，不要每完成一个子步骤就停下询问。

动手前用不超过 5 行说明目标、验收条件、修改范围、轮次上限和回滚位置。配置任务默认最多 10 轮；每轮检查剩余验收项并继续推进。配置优化完成门控至少包括：

- 预期白名单设置已达到目标值，或已证明无需修改。
- TOML 解析通过，未涉及的配置内容保持不变。
- 变更前备份存在且 SHA-256 校验通过。
- 对应 GUI 设置已人工确认，或明确标为 `NOT_CHECKED`。
- 结案报告列出实际变更、证据、回滚路径和未验证项。

连续 3 轮无可观察进展或达到轮次上限时停止并报告阻塞。同一根因导致同类操作失败两次后，第二次即切换策略，不再重试原策略；新策略仍须符合本技能风险和授权边界。外部发布、发送消息、付款、删除数据、生产环境变更或超出声明范围的写入必须停下等待针对该动作的确认。任何轮次都不得覆盖用户未提交改动。

仅当任务跨轮或需要中断续跑时，在项目工作区 `.agent-config-optimizer/state.json` 记录 `goal`、`acceptance`、`max_rounds`、`current_round`、`no_progress_count`、`last_progress_evidence` 和 `status`。状态仅用 `running`、`blocked`、`completed`，不得写入凭据。单轮轻量审计不创建状态文件。

## 默认边界

- 默认执行只读审计并给出建议。用户明确授权修改时，备份后再应用。
- 不因仓库文件数量自动扩大上下文窗口。模型、客户端版本、账号与官方文档必须共同支持目标值。`872000` 不作为通用默认值。
- 不默认开启 Persistent。仅在用户明确需要长时间、可检查进展的任务时，提供适用条件和人工验收步骤。
- 推理档位、Persistent、部分后续消息行为和多媒体验收可能由客户端界面或账号控制。脚本不得伪造这些状态。
- “自动使用更高智能级别”是客户端常规设置中的 GUI 开关，不假设存在对应的 `config.toml` 键。按用户目标决定是否调整，说明它会影响自动选用更高推理级别的行为与成本。
- 不自动删除 `AGENTS.md` 的语义内容。可列出重复行、冲突、过时或可自动化的候选项并给出 diff。删除、合并或改写规则须由用户确认。
- 不改变 provider、认证、信任级别、sandbox、审批策略、插件、MCP 或网络设置，除非用户明确指定目标并授权该变更。
- Codex 一键应用白名单仅包含：`desktop.show-context-window-usage`（开启/关闭上下文用量显示）和用户明确选择的 `desktop.followUpQueueMode`（`queue`/`steer`）。其他 Agent 使用各自经验证的白名单，不复用 Codex 键。
- 每次配置优化写入前都在 `$CODEX_HOME/backups/config-snapshots/` 创建快照（`CODEX_HOME` 未设置时使用 `~/.codex/backups/config-snapshots/`）。快照由 `codex-config-reset` 技能识别，可一键恢复。
- 日志和报告中不得包含 API key、token、cookie、密码、Authorization header 或其完整路径值。发现疑似凭据时仅报告文件与键名，建议用户通过服务商撤销并轮换。
- 外部公开站点不得用于压力测试。性能验证使用本地或获准的预备环境。
- 不用改小任务、少跑测试、弱化验收、关闭安全功能或降低产物质量来制造速度提升。速度、成本、质量和风险分别报告，不能互相抵消。
- 若目标是 Codex 工作流效率，先优化重复任务和项目规则的信噪比；若目标是单次推理速度，说明该技能无法直接控制模型服务端吞吐。

## GUI 设置操作卡

对 GUI-only 功能，写出客户端版本相关的菜单路径、期望状态和验证方法。找不到当前版本路径时，标记 `NOT_CHECKED` 并要求在客户端设置中搜索对应名称。不要假设固定模型名称、图标或菜单文案长期不变。

### 自动使用更高智能级别

用户希望限制自动升级推理级别或控制用量时，可按截图所示路径检查：`设置 → 常规 → 自动使用更高智能级别`。关闭后，确认开关处于关闭状态，并在后续任务中核对所选推理级别；不要据此推断所有模型或任务都固定使用某一级别。用户重视自动处理复杂问题时，先说明关闭可能减少自动升级，再由用户决定。该项由 GUI 控制，脚本只记录为 `MANUAL_ONLY` 或 `NOT_CHECKED`，不写入猜测的配置键。

## 高频命令与工作流

命令名称和可用性会随 Agent 客户端、版本及运行模式变化。执行前在对应应用里核实。下面列出的 `/plan` 等只是 Codex 可能提供的入口，不得误报为其他 Agent 的原生命令。

| 目标 | 建议用法 | 安全与效率边界 |
|---|---|---|
| 复杂改动先对齐方案 | 若当前客户端支持 `/plan`，先规划并审阅影响文件、步骤、风险和验收条件，再执行 | 规划减少返工机会，但不能保证省时或省额度；计划阶段也要先读项目规则 |
| 聚焦少量文件 | 用当前客户端的文件引用/附件功能，或在请求中给出精确相对路径；需要关联分析时只补充相关文件 | `/mention` 不作为跨版本保证存在的 Codex 命令；不要为省上下文而漏掉必要调用方、测试或规则 |
| 初始化项目说明 | 若支持 `/init`，检查它准备生成或改写的 `AGENTS.md`；否则先审查项目结构并起草项目指令 | 不覆盖已有项目约束；先备份和看 diff，确认内容后再写入 |
| 检查权限与审批 | 在当前客户端权限/审批界面查看 sandbox 与审批模式，并解释实际文件和命令边界 | `/approvals` 不假定为可用命令；`read-only`、`workspace-write`、`full-access` 等名称只有在该版本明确提供时才引用。不能把审批模式简化成“只读/自动改/完全信任”而忽略 sandbox 细节 |
| 压缩长对话 | 若当前客户端支持 `/compact`，在阶段性结论后压缩，并核对摘要是否保留目标、决策、文件路径、未决项和验证证据 | 压缩可能丢失细节，先保存重要证据和明确约束；不承诺必然降低费用或响应时间 |

默认组合流程为：新项目先建立并审阅项目规则，复杂任务先规划，执行时精准引用相关文件，按风险检查权限，长对话在保存阶段证据后再压缩。每一步只在确实适用时使用，轻量任务不强制跑完整流程。

### 100 倍挑战流程

用户提出“100 倍”“极限提效”或同类目标时，按此流程处理：

1. 把口号改成具体工作负载和可测门槛，写清基线缺口、护栏及不可接受的代价。
2. 先列结构路径，例如减少重复上下文/重复沟通、把稳定规则移到项目指令、用脚本处理机械检查、减少不必要的往返或重试。每条都要说明证据依据和可能失效点。
3. 先做最低成本且可撤销的实验。一个实验只改变一个主要因素，变更前登记停止条件。
4. 用相同任务集做基线与改后对照；盲审或独立复核只看验收标准和最终证据，避免实现者给自己打分。
5. 只有真实观测支持时才写倍数。超 10 倍必须检查工作量、缓存、样本、失败吞并和验收是否变化；超 100 倍还要独立复测。任一关键条件不成立，降级结论为“未证实”。
6. 保留结果与失败假设，给出可复跑步骤。未达 100 倍仍可按真实改善结案，不为达标伪造数字或无限扩张范围。

## 状态和证据

统一使用 `PASS`、`WARN`、`FAIL`、`NOT_CHECKED`。每个结论附证据来源，例如配置键名、官方文档链接、命令输出、行为观察或截图。不要把计划中的检查写成已通过。

建议的变更记录字段：

```json
{
  "goal": "降低同类任务的失败重试数",
  "baseline": {"value": null, "source": "未测量"},
  "change": "单项配置变更及依据",
  "guardrails": [],
  "validation": [{"status": "NOT_CHECKED", "evidence": ""}],
  "rollback": "备份目录中的原文件",
  "updated_at": "ISO-8601"
}
```

## 可用脚本

脚本位于 `scripts/`，只做确定性辅助，不替代官方支持性核对或 GUI 验收。

- `python scripts/agent_inventory.py`：只读发现 Codex、OpenCode、Trae 和 WorkBuddy 的命令与已确认配置路径。`--json` 输出结构化清单。不会读取或显示配置值、凭据。
- `python scripts/validate_models.py task <record.json>`、`capability <record.json>` 或 `inventory <inventory.json>`：校验统一记录。校验器发现 Schema 使用未实现的关键字时会失败，不会静默放行。它检查结构，不证明证据真实。
- `python scripts/behavior_replay.py`：回放行为评测案例，验证确定性路由和安全策略。通过结果不等于模型自由文本行为已完成端到端验证。
- `python scripts/e2e_replay.py --output <新目录> [--recovery-script <config_recovery.py路径>]`：在隔离目录中实际串联白名单应用、快照校验、配置检查、故障恢复和优化账本，保存可复核证据。恢复脚本默认从 `CODEX_HOME` 或 `~/.codex` 查找，也可显式指定。目标目录必须不存在，不触碰真实 Agent 配置。

- `python scripts/config_guard.py check --config <config.toml>`：解析 TOML，仅输出有效性和凭据键名，不输出值。
- `python scripts/config_guard.py backup --dest <新备份目录> --config <config.toml> [--agents <AGENTS.md>]`：复制指定文件并记录 SHA-256。目标目录必须不存在。
- `python scripts/config_guard.py audit-agents --agents <AGENTS.md>`：只读列出完全重复行及行号，不修改文件。
- `python scripts/apply_settings.py --config <config.toml> --backup-dir <新备份目录> --show-context-usage on`：备份后启用上下文用量显示。可附加 `--follow-up-mode queue` 或 `--follow-up-mode steer`，只在用户明确选定时使用。脚本拒绝修改白名单之外的键。
- `codex-config-reset` 技能中的 `config_recovery.py`：恢复最近配置快照或移除活动 `config.toml` 以回到 Codex 默认配置；恢复和重置前都会留存当前文件快照。
- `python scripts/compare_runs.py <baseline.json> <after.json>`：检查两份观测记录的指标、方向和环境是否一致，并计算变化量。样本不足、护栏退化或异常大提升未复核时不会判定成功。记录格式见 `references/measurement-record.md`。
- `python scripts/optimization_ledger.py init --path <state.json> --goal <目标>`：创建优化账本。使用 `transition --to <阶段> --evidence <说明>` 推进状态；提交或回滚后必须记录并选择复用或淘汰。`event` 必须绑定 `--evidence-file <文件>`（账本保存文件名、大小和 SHA-256）或 `--command-label <名称> --exit-code <整数>`。事件文本做基本凭据脱敏。哈希证明文件内容标识，不证明文件内容本身真实。
- `python scripts/candidate_registry.py create ...` 与 `transition ...`：维护候选规则生命周期。转为 `adopted` 必须同时提供 `--baseline-record` 与 `--after-record`，由脚本核对匹配任务和范围、最低样本数、正向实测收益及零误触发，并保存两份记录的 SHA-256。
- `python scripts/task_baseline.py <run.json> ... --output <summary.json> --label <名称> --kind baseline|after`：汇总同一指纹、环境、指标、单位、改进方向和范围的任务运行。拒绝非有限数值及非布尔验收值，不推导速度倍数。记录字段示例见 `references/measurement-record.md`。

## 结案格式

| 目标 | 变更 | 状态 | 证据 | 风险或限制 | 回滚 |
|---|---|---|---|---|---|

附上关键 diff、验证结果、未检查项目和备份位置。明确指出任何未量化的收益。



