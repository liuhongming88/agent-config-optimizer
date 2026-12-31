# 长时任务能力检测与部署协议

## 目标与限制

把“长时运行”拆为可核实的宿主能力，而不是用循环脚本假装 Agent 会持续工作。以下项目分别检查，不能相互替代：

1. **任务续航**：模型会话能否保留目标、证据和完成门槛并继续执行。
2. **多智能体委派**：宿主是否在当前会话实际提供子 Agent/Worker 工具。
3. **进程存活**：应用或 CLI 是否能在当前机器持续运行。
4. **恢复能力**：宿主是否能恢复原会话，而不是新开一个无上下文进程。
5. **资源条件**：电源、网络、账号额度、模型可用性和审批是否足以支撑本任务。

每项记录 `PASS`、`WARN`、`FAIL` 或 `NOT_CHECKED`，并提供命令或宿主界面证据。只有前两项通过，表示可在当前会话执行闭环或并行分工。声称跨会话续跑，还必须证明第 4 项。24 小时持续运行还依赖第 3、5 项，不能仅凭技能文件验证。

## 任务部署流程

1. **建立任务预算**：用户要求的时间长度作为上限。另设最大 Worker 数、执行轮次、失败切换规则和费用/调用上限。用户未给费用上限时，不估造金额，先按宿主可观察用量设停机提醒，无法观察则标 `NOT_CHECKED`。
2. **能力预检**：检查当前 Agent、版本、会话工具、权限、工作区、CLI 登录状态（只看状态，不输出凭据）、持久任务入口和恢复方式。缺能力即降级，不自动换用不受信任的工具。
3. **计划验证**：先创建结构化 Worker 计划，再运行 `python scripts/validate_plan.py <workers.json>`。命令参数采用 argv 数组，不接受任意 Shell 命令字符串。此校验器只验证计划结构，不能阻止合法程序自身产生危险副作用，也不构成安全沙箱。风险操作从计划中剥离，单独按授权流程处理。`manual` 验收项必须保留为 `NEEDS_REVIEW`，不得自动满足完成门控。
4. **部署预览**：列出要启用的宿主功能、用户级文件、备份路径、预计资源和停止方式。只自动启用宿主公开支持、当前版本稳定且可回滚的用户级能力。系统服务、计划任务、后台守护进程、全局包安装、提权或改审批策略必须单独预览并取得明确确认。
5. **部署并验证**：部署后重新读取功能状态、检查配置语法、执行无副作用探测，再启动目标任务。功能开关显示开启不等于任务已经持续运行。
6. **运行巡检**：每次状态汇报至少核对最后进展时间、Worker 状态、验收结果、重试原因和已用预算。心跳只证明有状态记录，不证明工作进展。连续两个巡检周期没有新证据时暂停派发并诊断。
7. **恢复**：先读取外置状态，然后重新检查当前工作区、活动会话、改动和最后证据。只从第一个未满足的验收项继续，不重做已经有当前证据证明完成的副作用。
8. **关闭和交付**：完成时停止本任务创建的调度活动，保留审计记录。删除状态、工作树、计划任务或进程属于清理操作，先列明具体对象并遵循授权要求。

## 只读状态巡检

`python scripts/validate_state.py <state.json>` 检查状态结构。`python scripts/inspect_run_health.py <state.json>` 对单次读取的状态快照计算心跳年龄、最后进展年龄、截止时间余量及阈值，输出 `STATE_FRESH`、`STALE_HEARTBEAT`、`NO_PROGRESS`、`DEADLINE_EXCEEDED`、`CLOCK_SKEW` 或 `NOT_ACTIVE`。默认心跳阈值为 300 秒、进展阈值为 1800 秒，调用时可显式调整。

检查器退出码 0 表示生成了有效报告，报告中的 `verdict` 才表示新鲜度判断；1 表示状态结构无效；2 表示文件、JSON 或时间参数无法读取/解析。它不写入状态、不调用宿主、不探测实际进程、不恢复或重启任务。`STATE_FRESH` 仅代表文件里记录的声明时间满足阈值，不能当作进程存活或后台持续执行证据。

## 当前实现边界

目前随技能提供 Worker 计划静态校验器、Codex Goals 探测脚本，以及 `scripts/runtime/` 下的轻量运行时控制层。运行时控制层提供跨进程锁、原子状态替换、revision 冲突保护、lease/epoch、带 SHA-256 校验的 checkpoint、workspace fingerprint 恢复门禁、持久副作用门禁、失败指纹、策略切换和预算熔断。恢复按 Worker 依赖和可验证验收证据生成派发队列。旧执行器仍存活时进入 `recovery_required`。

运行时不调用 Agent Worker API。`resume` 和 `dispatch-plan` 只生成宿主可消费的工作队列，编排 Agent 必须用当前会话实际提供的委派工具启动 Worker、等待结果并记录 Worker ID、输出及验收证据。没有宿主 Worker API 时，必须串行执行或交付顺序计划，不能把 JSON 队列说成已经派发。

### Codex CLI 崩溃自动续接

`scripts/runtime/codex_auto_resume.py` 提供受管 CLI 任务入口，只接受 `codex exec --json` 且拒绝 `--ephemeral`。它从 `thread.started` 事件提取并原子保存 session ID，监测子进程退出，并在非零退出时按有限重试预算调用 `codex exec resume <session-id>`。它检查状态格式、workspace 路径、session ID、单实例所有权和重启预算。它目前不核对工作区内容指纹。专用状态字段见 `references/codex-auto-resume-state.schema.json`。审计日志只保存事件摘要和退出码，不保存完整模型输出、环境变量或凭据。它不使用 `--dangerously-bypass-approvals-and-sandbox`。监督器状态中的副作用清单需要由任务编排流程维护；未接入宿主工具拦截时，执行器无法自动识别 Codex 做过的所有外部操作，不能单独保证 exactly-once。

示例：

```powershell
# 在 bundled/multi-agent-loop 目录运行，先输入实际项目路径
$project = (Resolve-Path -LiteralPath (Read-Host 'Workspace')).Path
$state = Join-Path $HOME ('.codex/longrun/' + [guid]::NewGuid().ToString('N') + '.state.json')
python scripts/runtime/codex_auto_resume.py start `
  --workspace "$project" `
  --state "$state" `
  --max-restarts 3 `
  -- exec --json -- "完成任务并持续检查验收条件"
```

进程崩溃会由同一前台监督器有限次恢复。监督器自身退出或 Windows 重启后，可对已经保存 session ID 的活动任务单独部署用户登录触发器：

```powershell
python scripts/runtime/codex_auto_resume.py install-logon-task --state "$state"
python scripts/runtime/codex_auto_resume.py remove-logon-task --state "$state"
```

用户明确要求受管任务具备登录后续接时，在 `start` 命令上附加 `--install-logon-task`。监督器会等到 session ID 成功保存后再注册当前用户登录任务，并把注册结果写入状态。它不会在没有有效 session ID 时创建任务。

注册前会检查用户、普通权限、状态路径和已有同名任务，不覆盖已有任务。登录触发任务不会在用户未登录时运行。移除触发器不会删除任务状态或日志。

仅由同一监督器启动的 CLI 任务可以自动恢复。GUI 对话 session 是否能被 CLI 稳定接管没有验证，不能宣称支持。计划任务登录启动是持久系统变更，须先预览实际任务、触发器和命令。登录启动不能保证用户未登录时执行，也不能抵御机器关机、断电、网络或账号服务故障。

副作用门禁在动作前记录 `started`，动作成功后记录 `committed`。如果执行器在动作附近崩溃，状态会保留 `started` 或 `uncertain`，恢复不会自动重放，必须先查外部系统并完成核对。只有远端服务识别并执行同一幂等键时，才能避免远端重复副作用；本地文件无法单独证明 exactly-once。该层仍不等于操作系统后台常驻。它不会自行创建或重启 Agent 进程，也没有部署 Windows 计划任务或系统级看门狗。因此，`max_runtime_seconds: 86400` 只表示最长任务预算，不能证明桌面应用关闭、机器睡眠、关机或重启后仍会自动继续。

## Windows Codex 适配器

当前官方配置把 `goals` 列为稳定功能并默认启用，CLI 可用 `codex features list` 检查，并通过 `codex features enable goals` 启用。Codex Goals 适合有明确验收条件且需要迭代的当前目标，恢复暂停目标需由 Codex 当前会话支持相应入口。桌面端 Persistent mode 的可用性还受客户端和模型支持情况影响。

- 只读检查：`codex --version`、`codex features list`、当前会话的 Goals/Persistent UI。
- `goals=true` 时不改配置，直接使用宿主目标功能。
- 仅当用户已明确要求部署长时能力且 `goals=false` 时，运行 `scripts/host-adapters/codex/ensure-goals.ps1 -EnsureGoals`。脚本先备份 `CODEX_HOME/config.toml`（未设置时为 `~/.codex/config.toml`），再启用 Goals 并复查状态。
- 脚本不启用 `multi_agent`、实验功能、自动审批、危险全自动模式或防休眠设置。Worker 委派以当前会话真实提供的工具为准。
- Goals 支持持久目标和自动继续，但不保证关机、断网、应用退出、账号额度耗尽或服务中断时持续执行，也不等同于操作系统后台服务。

官方资料：

- [Codex 配置和功能标志](https://developers.openai.com/zh-Hans/docs/config-file/config-basic)
- [Using Goals in Codex](https://developers.openai.com/cookbook/examples/codex/using_goals_in_codex)
- [Run long horizon tasks with Codex](https://developers.openai.com/blog/run-long-horizon-tasks-with-codex)

## OpenCode 适配器

在 OpenCode（桌面应用或兼容会话）中，按下列边界核实长任务能力，不把安装技能当作已部署后台：

- **技能位置**：OpenCode 用户技能库为 `~/.agents/skills/`。运行 `python ~/.agents/skills/cx/scripts/cx_query.py doctor` 确认 `autonomous-task-runner`、`multi-agent-loop`、`cx` 与相关技能已安装且没有同名冲突；再用 `info autonomous-task-runner` 核对入口。缺失依赖时先报告缺口，不假装长续航路由可用。
- **委派能力**：只有当前会话真实提供 `subagent` 工具（如 `general`、`explore`）时，才通过“多智能体委派”检查。子 Agent 在后台运行并自动返回结果，可用于读写范围互不重叠的 Worker；每个 Worker 仍须有明确验收条件，计划先通过 `validate_plan.py`。当前会话未提供该工具时按依赖顺序串行执行，不伪造并行。
- **会话状态与恢复**：OpenCode 会话工具可以管理会话，但应用退出、重启或断网后自动恢复原会话与未完成任务的能力未经核实，标 `NOT_CHECKED`。需要跨轮续跑时，按主执行技能只选一个状态文件（`.autonomous-task-runner/state.json` 或 `.agent-config-optimizer/state.json`），恢复前重新核对工作区、改动和命令证据。
- **后台与定时任务**：`CX:/长续航任务` 不自动创建定时任务、守护进程或系统服务。若当前 OpenCode 版本另行提供自动化调度能力，必须先完成部署预览、取得用户明确授权，并在重启后实测验证，才可声称后台持续运行。
- **容量与限制**：`24 小时` 只作为任务预算上限。没有宿主实测证据时，“进程存活”“原会话恢复”“后台连续执行”均保持 `NOT_CHECKED`；结案时按实际完成阶段、验收证据和剩余项汇报，不把状态文件或心跳当作运行证据。

## 结构化 Worker 计划

`validate_plan.py` 检查格式和可确定性约束，不运行 Worker 命令，也不替代真实验收。命令验收必须使用 argv 数组。运行时的 `dispatch-plan` 仅派生可运行 Worker 队列，要求依赖 Worker 的状态为 `done`，并且其 `acceptance` 所引用的每项验收记录均为 `passed` 且带 evidence。完成标记没有对应证据时，依赖 Worker 不会进入就绪队列。例如：

运行状态同时支持 `references/runtime-state-v1.json` 与 `references/runtime-state-v2.json`。v2 增加 lease、heartbeat、progress、checkpoint、budget、failure、transaction 和 external_effects。可用 `python scripts/validate_state.py <state.json>` 校验结构。断点恢复入口为 `scripts/runtime/recovery.py`。校验器和运行时模块都不会替代宿主创建或重启 Agent 进程。

## 本地检查点与续跑命令

从技能目录的 `scripts/` 作为当前目录运行以下命令。每个 `--workspace` 参数可重复指定，命令按提供的路径计算指纹。

```powershell
python -m runtime.cli checkpoint `
  --state .run/state.json `
  --checkpoint-dir .run/checkpoints `
  --id cp-001 `
  --workspace ..\..\..\project `
  --completed-acceptance lint `
  --pending-acceptance unit-tests

python -m runtime.cli resume `
  --state .run/state.json `
  --checkpoint .run/checkpoints/cp-001.json `
  --workspace ..\..\..\project `
  --owner-id current-session `
  --old-owner-stopped
```

状态变更由跨进程文件锁保护，并通过原子替换写入。`resume` 输出恢复计划，不负责实际调度。若检查点缺失、工作区指纹变化、状态损坏、租约仍有效或未确认旧执行器停止，命令失败并保留原状态。

检查点保存时对规范化 JSON 计算 SHA-256。恢复时先验证摘要和工作区指纹，再从检查点恢复已验证的验收证据。`--completed-acceptance` 只记录为 `unverified_acceptance_claims`，不会被当作通过证据。需要查看队列时运行：

```powershell
python -m runtime.cli dispatch-plan --state .run/state.json
```

该命令输出 `queue`、`ready_workers`、`blocked_workers` 和 `host_dispatch`。`host_dispatch` 表示还需由编排 Agent 调用宿主原生 Worker API，不代表脚本已创建 Worker。

```json
{
  "schema_version": 1,
  "goal": "完成模块重构并通过回归",
  "limits": {
    "max_parallel": 3,
    "max_rounds": 20,
    "max_runtime_seconds": 86400
  },
  "acceptance": [
    {"type": "command", "argv": ["python", "-m", "unittest", "discover", "-s", "tests"], "expect_exit": 0}
  ],
  "workers": [
    {
      "id": "implementation",
      "goal": "实现核心逻辑",
      "scope": {"read": ["src/**"], "write": ["src/core/**"]},
      "dependencies": [],
      "acceptance": [
        {"type": "command", "argv": ["python", "-m", "unittest", "tests.test_core"], "expect_exit": 0}
      ]
    }
  ]
}
```
