# 规则权威来源与维护边界

本表指定每类规则的唯一权威来源，供主技能和子流程引用。其他文档可以概述或链接规则，但不得另行定义不同门槛。发现冲突时，以本表对应的权威来源为准，并在同一变更中修正冲突副本。

| 内容 | 权威来源 | 维护范围 |
|---|---|---|
| 独立安装与快照恢复 | `scripts/install.py` 和 `scripts/config_recovery.py` | 仅全新安装，恢复前核实快照校验值与目标路径 |
| 软件安装与环境部署 | `modules/software-install.md` 和 `scripts/software_install.py` | 核验来源、部署依赖、查重和启动验收 |
| 技能触发词、总入口、子流程选择和用户交付格式 | `SKILL.md` | 入口路由和总体验收，不重复展开各领域细节 |
| `CX:/` 技能快捷语法、查询命令和长续航自然语言路由 | 已安装的 `cx` 技能（`SKILL.md`） | 快捷语法只负责路由；目标技能仍拥有执行规则，`cx_query.py` 只做查询 |
| Agent 强制执行准则、证据分级、上下文加载、验收闭环、纠错与重复任务沉淀 | `references/agent-execution-charter.md` | 技能触发后的首个必读文件；安全/合规/宿主权限优先，不重新定义领域风险级别 |
| Agent 产品发现、版本范围、配置路径与写入支持状态 | `references/agent-adapters.md` | 产品事实与当前支持边界 |
| 适配器字段、生命周期和启用条件 | `references/adapter-contract.md` | 适配器登记要求 |
| Agent 能力字段、能力路由规则 | `references/capability-model.md` 与 `references/schemas/agent-capability.schema.json` | 机器结构以 Schema 为准，能力解释以模型文档为准 |
| TaskRecord 字段、任务状态和验收记录 | `references/task-model.md` 与 `references/schemas/task-record.schema.json` | 机器结构以 Schema 为准，字段含义以模型文档为准 |
| 运行模式、风险等级、授权边界 | `references/operating-model.md` | 何时只读、何时允许应用、何时必须暂停 |
| 发现至复用或淘汰的阶段顺序 | `references/pipeline-protocol.md` | 阶段门槛、必需产物和失败处理 |
| 跨子流程顺序与文件冲突处理 | `references/full-chain-orchestration.md` | 任务依赖、共享文件所有者和集成验收 |
| 项目目标、设计原则与实证研究方法 | `modules/project-goals-design-research.md` | 三个阶段按需选择；成功条件仍归入 `TaskRecord`，不另建状态模型 |
| 用户意图识别与方案规划 | `modules/intent-planner.md` | 只负责把结果描述转成目标、路径、风险和验收，不扩大授权或创建第二套状态 |
| 技能与配置变更的收尾发布门禁 | `SKILL.md` | 统一执行核查、优化、修复、验收、备份和安装更新，失败时禁止发布 |
| 长任务外置状态、检查点和人工门 | `modules/long-task-manager.md` | 复用既有 `TaskRecord`、账本和 runtime state，不创建平行合同或状态文件 |
| 执行循环、GUI 操作、性能评测、脚本清单和结案格式 | `references/execution-guide.md` | 由主技能按需加载，入口文件只保留路由和硬约束 |
| 多智能体 Worker DAG、宿主能力适配、长时任务预检和部署验证 | 已安装的 `multi-agent-loop` 技能（主指令和 persistent-runner 参考文件） | Worker 编排和宿主适配规则；不覆盖本技能风险/授权规则 |
| 各宿主 Worker 创建、会话恢复和后台连续运行的实测状态 | `multi-agent-loop/references/host-runtime-adapter-matrix.md` | 配置读写通过不能替代宿主运行能力实测 |
| 日常任务观察、候选形成和晋级 | `modules/daily-task-evolution.md` | 隐私来源、重复模式门槛和候选试跑 |
| 逐次测量格式和对照规则 | `references/measurement-record.md` | 样本、指标、噪声、护栏和比较限制 |
| 候选状态变更的机器执行门槛 | `scripts/candidate_registry.py` | 状态转换与测量文件绑定 |
| 任务验收点生成、覆盖和证据门禁 | `scripts/acceptance.py` | 按目标、失败记录和风险关键词生成检查项，账本在验证和结案前调用 |
| 预期行为场景 | `references/behavior-cases.json` | 可执行案例为场景结果的机器权威来源 |
| 行为评测范围、解释与已知限制 | `references/evaluation-matrix.md` | 人类可读说明，不覆盖案例期望值 |
| 脚本集成回放实际操作 | `scripts/e2e_replay.py` | 隔离配置操作、恢复与证据生成 |
| 优化账本状态和关闭门槛 | `scripts/optimization_ledger.py` | 阶段合法性及结构化证据要求 |
| 安装版到桌面副本的发布同步和哈希检查 | `scripts/sync_skill_copy.py` | 只覆盖源目录对应文件，保留副本独有文件与运行数据 |

## 变更约定

1. 先定位本表对应的权威来源，再修改规则。
2. 本技能触发后先读取 `references/agent-execution-charter.md`，再读取本表并加载适用领域权威来源。
3. 若机器案例、Schema 或脚本实现也受影响，在同一变更中同步更新对应文件和测试。
4. 说明文档可以解释行为边界，但不得自行增加与权威来源不同的数值门槛或授权条件。
5. 评测通过只说明被测脚本与案例符合记录的规则，不代表真实模型的自然语言行为已通过验证。
6. 发布前运行 `python -m unittest discover -s tests -p 'test_*.py' -v`，再运行 `python scripts/sync_skill_copy.py --source <安装目录> --destination <桌面副本>` 和同命令加 `--check`。


