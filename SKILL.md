---
name: agent-config-optimizer
description: >-
  用户要求下载安装任意本机兼容软件、安装 Codex 中文版、WorkBuddy、自动下载依赖、部署本地环境或把项目跑起来时使用。
  中文触发语包括“一键优化 AI 编程助手”“全链路一键优化”“根据我的日常任务自动优化”“一键优化工作区和交付流程”“自动识别我用的 Agent 并优化”，以及 `/project-goals`、`/design-principles`、`/empirical-research`。当用户要求优化 Codex、OpenCode、Trae、WorkBuddy 等 Agent 配置、工作区治理、Skill/Eval、日常任务工作流、AI 作品交付或项目目标/设计/实证评测时使用。按任务路由到多 Agent 配置、工作区治理、日常任务进化、作品交付编排或项目方法模块，先识别环境与实际路径，再按已核实规则审计、备份、实施和验收；未知产品或格式只读检查，不猜测写入。English: safely tune supported AI agents and evolve workflows from recurring tasks. Remote reconnect, repeated 5/5 reconnect, and stream disconnect symptoms route to the Codex Remote recovery module. General Codex usage, troubleshooting, and terminology route to the Codex operator module.
  长任务触发语包括“CX:/长续航任务”“持续执行到验收完成”“自动持续执行直到验收完成”“自动执行到验收完成”“长任务自动续跑”。出现这些表达时，默认开启持续执行模式，直到验收通过、明确阻塞或安全熔断；按宿主实情降级，不承诺未验证的后台常驻。
---

# Agent 配置与全链路优化

为具体任务改善 AI 编程助手、工作区治理和交付流程的效率、稳定性或验收质量。按当前机器、工作区和用户线索自动识别 Agent，再加载对应适配器与子流程。以“寻找数量级改进机会”为探索标准，以重复实测作为结论标准。100 倍是挑战方向，不是承诺，也不能由单个设置开关推导出来。

## 强制启动门禁

每次本技能触发后，**先完整读取 `references/agent-execution-charter.md`，再读取 `references/authority-map.md`，之后才可读取其他领域流程或执行命令**。先按宪章优先级检查安全、合规、宿主权限和授权边界；再按权威映射加载当前任务所需文件。即使请求只是“一键”或“多步任务”，也必须完成这道门禁。宪章不能授权宿主未提供的能力或覆盖更高优先级约束。

## 强制收尾与发布门禁

凡是修改本技能、Agent 配置、适配器、脚本或桌面发布副本，完成前必须按固定顺序执行：

`核查 → 优化 → 修复 → 验收 → 备份 → 安装更新`

- **核查**：确认实际文件、版本、依赖、影响范围和当前状态。
- **优化**：只保留与目标相关的最小改动，删除重复逻辑，不为减少行数破坏安全性。
- **修复**：处理核查和测试发现的问题，直到没有已知阻塞，未知项必须标记。
- **验收**：运行适用的测试、编译、语法、行为、敏感信息和副本一致性检查。
- **备份**：在发布前保存安装版和桌面副本的可回滚备份，并记录路径与哈希。
- **安装更新**：验收通过后才同步安装版和桌面副本，再做一次只读一致性检查。

任一环节失败时停止发布，报告失败证据和回滚点。不能用“已修改”“测试部分通过”或“文件已复制”替代完整验收。普通回答或只读分析不需要创建备份，只要产生文件或配置变更就必须执行这道门禁。

## 自动持续执行模式

当用户表达“自动持续执行直到验收完成”“持续执行到验收完成”“自动执行到验收完成”或同义要求时，立即开启本模式，无需用户重复输入“一键优化”。

1. 先建立任务契约，写明目标、可验证验收条件、范围、轮次/时间上限和回滚点。
2. 动手前创建快照，之后按依赖顺序持续执行。每轮必须记录实际动作、结果、证据、剩余验收项和下一步。
3. 验收条件未全部满足时自动进入下一轮，不输出“要不要继续”或把单步完成当作总任务完成。
4. 任务完成、遇到明确阻塞、达到预算上限、连续三轮无进展或触发不可逆操作门禁时停止。
5. 停止时逐项报告已完成、未完成、证据、恢复点和回滚方式。只有全部验收条件有证据通过时才标记 `completed`。
6. 会话中断后优先读取既有状态和检查点，重新核对工作区与用户最新指令，再从首个未通过验收项继续，不重复已确认成功的副作用。

本模式是任务闭环协议，不等同于无限运行或系统级后台常驻。宿主不支持后台、跨会话或崩溃恢复时，必须标记 `NOT_CHECKED` 或 `BLOCKED`，继续完成当前会话内可做的工作并留下可续接状态。

### Codex 受管续跑入口

需要在 Codex 进程异常退出、Codex 重启或 Windows 重新登录后自动接续时，必须从以下入口启动长任务，而不是直接打开一个未登记的普通 GUI 对话：

```powershell
# 在实际技能根目录运行，Workspace 指向待处理项目
& './bundled/multi-agent-loop/scripts/start_codex_longrun.ps1' -Workspace (Read-Host 'Workspace') -Prompt (Read-Host 'Goal')
```
该入口会创建受管 state、捕获 Codex session ID、在异常退出后执行 codex exec resume，并可登记当前用户登录恢复任务。已打开的普通桌面对话无法事后自动接管，必须标记 NOT_CHECKED。

受管长任务的状态默认登记在 `%USERPROFILE%\\.codex\\longrun\\`。默认不注册后台任务。仅在用户明确授权后选择单任务 -InstallLogonTask 或全局扫描之一。需要登录后扫描时，运行 `bundled/multi-agent-loop/scripts/host-adapters/codex/install-recovery-agent.ps1`。恢复代理只恢复有 session ID、工作区存在、没有活跃子进程且状态为 `running/blocked` 的任务。

## 功能卡

- 独立发行包先用 Python 3.11+ 运行 scripts/install.py 校验。恢复配置优先使用包内 scripts/config_recovery.py。独立技能 cx、autonomous-task-runner 未安装时，直接用本技能的中文入口与验收流程。

- 软件安装与环境部署优先读取 `modules/software-install.md`。明确安装请求直接按该模块执行，自动选源、查重、下载、补依赖和验证。只咨询或预演时只读。

- 断链专项触发词：Codex 断链、VS Code Remote 反复重连、Reconnecting 1/5–5/5、stream disconnected before completion、面板卡死、This is open in another app。触发后读取 `modules/codex-remote-reconnect-fixer.md`，先分型再修复。
- Codex 操作员触发词：Codex 命令、配置、AGENTS.md、沙箱、审批、MCP、模型不可用、登录失败、术语解释或 Codex 最佳实践。触发后读取 `modules/codex-operator.md`，先分诊再加载具体流程。
- Codex 技能更新触发词：“更新 Codex 技能”“优化 Codex 这个技能”“把 Codex 技能优化一下”。触发后先走 Codex 专项更新门禁，只修改已核实的 Skill/模块和白名单配置，完成安装版、桌面副本、备份与测试验收。
- 项目方法触发词：`/project-goals`、`/design-principles`、`/empirical-research`，以及“定义项目成功标准”“制定设计原则”“设计对照评测”等。触发后读取 `modules/project-goals-design-research.md`，只加载对应阶段。
- 意图规划触发词：用户只说“我想实现……”“帮我做成……”“按我的目标设计方案”“不知道怎么做但想达到……”或目标、步骤不完整时，读取 `modules/intent-planner.md`，先生成意图规划，再路由到具体子流程。
- 长任务管理触发词：预计超过 30 分钟、超过 10 轮、涉及多文件或线上环境，或“这是个长活”。触发后读取 `modules/long-task-manager.md`，复用既有状态和账本。

- 用途：统一识别并优化多种 AI 编程助手，以及其工作区治理、日常任务工作流和作品交付链路。
- 触发词：一键优化 AI 编程助手、全链路一键优化、根据日常任务自动进化、自动识别 Agent 并优化、优化 OpenCode/Trae/WorkBuddy/Codex。
- 输入：默认自动发现本机和当前项目中的 Agent；也可指定 Agent、配置路径或优化目标。
- 输出：发现清单、按需启动的子流程、备份、已核实变更和逐项验收结果。
- 依赖脚本：`scripts/agent_inventory.py`、`scripts/config_guard.py`、`scripts/apply_settings.py`、`scripts/compare_runs.py`、`scripts/session_inventory.py`。
- 评测与状态：`references/evaluation-matrix.md`、`references/behavior-cases.json`、`scripts/behavior_replay.py`、`scripts/optimization_ledger.py`、`scripts/acceptance.py`。任务目标、失败记录和风险关键词会自动补充验收点，并在账本结案前复核证据。
- 质量增强：`scripts/acceptance.py` 还会生成精简阶段控制面和关键逻辑属性（状态、转移、前置条件、后置条件、不变量、活性），用于独立挑战和回归验收，不创建第二套状态系统。
- 副本发布：`scripts/sync_skill_copy.py` 支持安装版到桌面副本的定向同步和只读哈希检查，保留目标目录独有文件与运行数据。
- 统一数据模型：`references/task-model.md`、`references/capability-model.md`、两份 JSON Schema 和 `scripts/validate_models.py`。Agent 发现脚本会在输出前校验能力记录。
- 项目方法：`modules/project-goals-design-research.md` 把目标、原则和实证研究作为按需阶段；验收仍归入 `TaskRecord`，不创建第二套任务状态模型。
- 长任务管理：`modules/long-task-manager.md` 提供 CP1–CP6 检查点、外置状态和人工门；不重复创建 `GOAL.md` 或平行 state。
- 规则维护入口：`references/authority-map.md` 指定每类规则的权威来源、维护范围和发布前一致性要求。修改入口规则、适配器、风险门槛或评测时，先按该表定位唯一来源。
- 长任务依赖：`autonomous-task-runner`（总任务闭环与停止判定）、`multi-agent-loop`（Worker 编排与宿主能力预检）、`cx`（快捷路由）和 `codex-config-reset`（Codex 配置快照恢复）。独立 ZIP 内含 multi-agent-loop 和恢复脚本，其余独立快捷入口可选。OpenCode 按需检查用户技能库 `~/.agents/skills/`。
- 安全边界：只对有经过核实的适配器的产品执行写入；未知格式保持只读并给出小白可操作的下一步。
- 示例：一键识别并优化我装的 AI 编程助手；优化 OpenCode；检查 Trae 和 WorkBuddy 是否有安全的提效设置。

## 全链路入口与子流程

用户说“全链路一键优化”“把这套 Agent 流程整体优化”或同义表达时，使用本技能作为唯一入口。按下列顺序完成适用环节，不要求用户先判断该用哪个技能：

1. **识别与边界**：运行 Agent 发现，将结果规范化为 `AgentCapability`，检查当前工作区规则、已有 Skills/Evals、项目状态和用户给出的交付目标。将任务规范化为 `TaskRecord`，建立简短任务契约，明确目标、验收、路径边界、轮次上限和回滚点。
2. **项目目标与设计**：仅当成功判据缺失、需要比较方案、目标含糊或用户点名项目方法命令时，读取 `modules/project-goals-design-research.md`。将成功判据写回 `TaskRecord`，不重复建立验收系统。
  2.1 **意图规划**：用户目标只有结果描述、缺少执行步骤或存在多个可行路径时，读取 `modules/intent-planner.md`。把意图、结果、范围、风险、路径和验收写回同一个 `TaskRecord`，再进入后续适用流程。
3. **长任务管理**：任务预计超过 30 分钟、超过 10 轮、涉及多文件或线上环境时，读取 `modules/long-task-manager.md`。复用 `TaskRecord`、账本和 runtime state，按 CP1–CP6 推进。
4. **配置优化子流程**：按 `references/agent-adapters.md` 分产品审计 Agent 配置。只有经过核实的适配器白名单允许自动写入。
5. **工作区治理子流程**：读取 `modules/agent-ops-workspace.md`。仅当目标涉及记忆、规则、Skill、Eval、自改进、多 Agent、定时任务、复盘或交接时执行。逐门通过 G0–G8，未满足门禁就停在该门并报告具体缺口。
6. **交付编排子流程**：读取 `modules/ai-deliverable-orchestrator.md`。仅当目标涉及原型、小样、设计/内容产物、报价、授权、验收或交付续跑时执行。沿 G0–G8 交付状态机推进，作品生产工具和素材必须真实可用。
7. **日常任务进化子流程**：读取 `modules/daily-task-evolution.md`。仅当用户要求根据近期任务、重复工作或使用习惯改进流程时执行。先从用户明确提供的记录、当前对话和指定工作区中发现重复模式，再形成候选改动并小范围试跑；未经确认不把偶然行为写成全局偏好。
8. **统一决策层**：读取 `references/operating-model.md`，先确定 `discover`、`safe-apply`、`experiment` 或 `restore` 模式，再按风险等级和证据置信度决定是否能写入。
9. **统一复核**：读取 `references/full-chain-orchestration.md`，检查跨流程依赖、备份、证据、回滚和未完成项。结案时逐阶段列出实际执行内容，再逐项列验收检查及证据。

“一键”表示自动发现并推进授权范围内可逆步骤，不代表所有子流程都要无条件运行。没有对应目标的子流程标为“不适用”，不创建空文件、虚构产物或无意义评测。用户明确只要求优化 Agent 配置时只运行配置子流程。用户说“多步任务”时由 `autonomous-task-runner` 负责通用跨步骤推进，本技能负责上述领域流程。 发现 Codex Remote 断链、5/5 重连或 stream disconnect 时，追加运行 `modules/codex-remote-reconnect-fixer.md`，按 A/B/C/E/F 分型并单独验收。 一般 Codex 使用、故障排查和术语问题先运行 `modules/codex-operator.md`，再按分诊结果加载适配器或其他模块。

无论调用哪个子流程，都遵循 `Observe → Diagnose → Propose → Apply → Learn`。没有证据的猜测只能进入建议，不能进入配置写入。多个子流程触及同一文件时，先确定文件所有者，再由统一复核合并。

### 统一中文调用

- “全链路一键优化”
- “一键优化 Agent、工作区和交付流程”
- “自动识别我用的 Agent，检查配置、Skills 和交付验收链路”
- “根据我最近的日常任务，找出重复工作并自动优化”
- “让 Agent 根据我的使用习惯逐步进化”
- “多步任务：把这套工作区治理流程优化到可验收”
- `CX:/长续航任务 <目标>`：按验收条件持续推进长任务。省略目标时沿用当前对话中最近且仍有效的目标。
- `/project-goals <想法>`、`/design-principles <目标>`、`/empirical-research <问题>`：按需运行项目方法阶段。宿主没有原生 Slash Command 菜单时，直接把这段文字作为请求，或使用 `cx: agent-config-optimizer run <别名和任务>`。
- “长活”“长任务管理”“超过 30 分钟的任务”“超过 10 轮的任务”：按需运行 `modules/long-task-manager.md`，自动采用 CP1–CP6 检查点和人工门。

不要求小白提供 Agent 名称、配置路径、目录结构或预设验收命令。先用只读发现补齐可确认事实；只有关键目标或授权范围确实无法从现有上下文判定时，才提出必要问题。

## 小白一键流程

用户说“一键优化 AI 编程助手”或“自动识别 Agent 并优化”时，不要求用户先知道产品名或配置路径。自动完成发现、分组、审计、必要备份、适配器优化和验收，再一次性交付报告。

1. **自动识别**：运行 `python scripts/agent_inventory.py`，并查看当前项目根目录、常见用户级技能目录、PATH 命令和可识别应用目录。把发现结果分为“确认安装”“疑似安装”“未发现”。不把配置内容或凭据值输出到终端。
2. **匹配适配器**：逐项加载 `references/agent-adapters.md` 中对应产品说明。产品名、版本或配置位置不确定时先只读探测，无法确认就标 `NOT_CHECKED`。
3. **给出行动预览**：简要列出将检查的 Agent、实际文件路径、拟应用的低风险变更和不触碰的设置。对已核实的可逆白名单改动可继续执行，无需中途询问。需要改变模型/provider、账号、权限、审批、网络或外部服务的操作不能由通用“一键”授权。
4. **逐项优化**：每个 Agent 使用自己的适配器。每个文件在首次写入前创建独立快照，SHA-256 验证通过后才写入。一次只应用已验证且与用户目标相关的变更。共享文件只备份和编辑一次，并在报告中列出影响的 Agent。
5. **验收结案**：逐 Agent 验证配置语法、变更值、备份完整性和未改动项。GUI-only 项标 `NOT_CHECKED` 并给出可照做的菜单路径。报告每项具体检查、命令/人工步骤、证据和状态，不用“一切正常”概括。

当前适配器成熟度会随产品支持情况变化。Codex 有已验证的配置检查与白名单写入脚本。OpenCode、Trae（用户写作 taer 时按此候选识别）和 WorkBuddy（用户写作 workbuud 时按此候选识别）先做安装和配置位置发现；只有对应版本的官方设置或当前应用行为已经核实后，才可新增自动写入规则。不能将 Codex 配置键套用到其他 Agent。

## 中文调用

以下表达均可触发本技能：

- “一键优化 AI 编程助手” / “一键优化 Agent 配置”
- “自动识别我用的 Agent 并优化”
- “一键优化 Codex / OpenCode / Trae / WorkBuddy”
- “一键优化 Codex 配置” / “优化 Codex 配置”
- “更新 Codex 技能” / “优化 Codex 这个技能” / “把 Codex 技能优化一下”
- “帮我调优 OpenCode” / “检查 Trae 和 WorkBuddy”
- “Codex 提效” / “Codex 省额度” / “提升 AI 编程助手效率”
- “用 agent-config-optimizer 检查设置”
- “继续任务” / “任务状态” / “任务报告”
- “根据我的日常任务优化 Agent” / “自动发现重复工作并优化”

“一键”会启动自动发现、适配器匹配、审计、备份、已核实的白名单变更和逐项验收。 “无需中途询问”仅表示低风险、可逆步骤不逐步打断交互，不代表授权、审批绕过、跨范围写入或持久任务部署批准。用户不用自己提供产品名或配置路径。只有某个产品的适配器明确支持的改动会自动写入；未支持产品会完成只读发现与检查，并把缺少的版本、设置依据或配置路径列出来。用户说“一键优化”不授权修改认证、provider、模型、账号、sandbox、审批、插件、MCP、网络或外部服务。

通用“多步任务”由 `autonomous-task-runner` 负责单任务跨步骤推进；可并行拆分或要求长时持续执行的任务按需调用 `multi-agent-loop`，并先读取它的 `references/persistent-runner.md` 做宿主能力预检与部署验证。它负责 DAG 分解、Worker scope、依赖调度和集成门禁。本技能负责各 Agent 的具体配置工作。宿主缺少真实委派能力时按依赖顺序串行推进，不假装并行或跨会话续航。若只说“优化 Codex”或“Codex 提效”，运行 Codex 适配器；目标不明且机器上有多个不同 Agent 时，自动审计全部已识别产品，不要求用户先选一个。

### 质量增强路由

任务超过单步范围时，使用 `scripts/acceptance.py` 生成阶段控制面。每个阶段记录 `stage`、`next`、`open_risks` 和证据，关键逻辑同时检查六项属性。能调用独立 Worker 或评审 Agent 时使用 `PEER_REVIEW`，只有当前 Agent 自审时使用 `SELF_REVIEW`，没有评审能力时使用 `UNREVIEWED` 并在结案报告中明确说明。`继续任务` 读取现有状态并从首个未通过项开始，`任务状态` 只报告当前阶段和阻塞项，`任务报告` 汇总证据，不重新执行已通过的副作用。

`CX:/长续航任务` 是长任务快捷路由，不是终端命令，也不代表已部署后台服务。它组合 `autonomous-task-runner` 的总体验收门控与 `multi-agent-loop` 的能力预检、计划校验、Worker 编排和集成验收。先读取 `references/persistent-runner.md`，再检查是否存在可恢复状态；有可拆分且宿主真实提供委派能力时才并行，否则串行继续。每阶段记录已完成项、证据和未完成项，不在中间步骤反复询问“要不要继续”。只有总体验收通过才结束；遇到明确阻塞或安全熔断时交付进度和恢复点。`24 小时`只能作为任务预算上限，不能据此声称机器关机、应用退出、断网或服务中断后仍会后台运行。

### OpenCode 长续航路由

在 OpenCode 中执行 `CX:/长续航任务` 时，先确认 `~/.agents/skills/` 下存在 `autonomous-task-runner`、`multi-agent-loop`、`cx` 和本技能，再按以下顺序推进：

1. 由 `autonomous-task-runner` 建立任务契约、验收清单、轮次上限和回滚点，按验收条件循环执行，不逐阶段询问是否继续。
2. 读取 `~/.agents/skills/multi-agent-loop/references/persistent-runner.md` 的 OpenCode 适配器，逐项核对当前会话是否真实提供 `subagent` 委派、并行隔离、跨会话恢复和后台能力。
3. 仅当当前会话真实提供 `subagent`（如 `general`、`explore`）且子任务写入范围互不重叠时才并行；否则按依赖顺序串行。Worker 计划先用 `validate_plan.py` 校验，已有状态先用 `validate_state.py` 校验，再重新核对工作区与证据。
4. 需要跨轮续跑时只选择一个状态文件：本技能用项目内 `.agent-config-optimizer/state.json`，通用多步任务用 `.autonomous-task-runner/state.json`，不重复创建两份。恢复前重新检查当前文件、改动和命令结果，不把旧状态当作事实。
5. OpenCode 的跨会话恢复、应用退出后的后台续跑和定时任务默认标 `NOT_CHECKED`。不得凭技能安装成功或状态文件声称已在后台运行；只有当前会话真实提供、经用户授权并验证过的宿主能力才可写入结案证据。

## 执行详细指南

进入实施、长任务、GUI 设置、性能评测、脚本调用或结案阶段时，读取 `references/execution-guide.md`。该文件包含工作模式、轻量循环、自主完成门控、默认边界、GUI 操作卡、100 倍挑战流程、状态证据、脚本清单和结案格式。

入口只保留以下硬约束：先读宪章与权威映射；按需加载领域文件；没有证据不报告 PASS；不可逆操作先确认；长任务只使用既有 `TaskRecord`、账本和 runtime state；宿主不支持的后台能力标记 `NOT_CHECKED`。


