# 子流程：Codex Remote 断链与重复重连修复

本流程由 `agent-config-optimizer` 按需调用，处理 Codex 在 VS Code Remote、Remote-SSH 或类似远程宿主中的断链、面板卡死、`Reconnecting 1/5` 到 `5/5` 重复重连、`stream disconnected before completion`，以及自定义 provider 的模型 ID/账号组不匹配。它不负责账号登录和额度故障诊断。

## 自动触发

出现以下任一信号时自动启用：

- 用户说 Codex 断链、一直重连、卡在 5/5、面板转圈或 Remote 后不可用。
- 日志出现 `stream disconnected before completion`、`This is open in another app`、`remote port forwarding failed` 或 `worker_rpc_response_error`。
- VS Code Remote 重连、Reload Window 或崩溃后 Codex 无法恢复。

以下情况不直接启用本流程：纯登录失败、额度耗尽、官方服务故障、纯本地场景。出现模型不可用时先执行 G 类分型，不要把模型错误误判成断链或 API 基础路径故障。

## 安全门禁

- 只检查和处理用户自己的 Codex 进程、配置和远程工作区。
- 修改 `config.toml`、`.env` 或 SSH 配置前必须创建带时间戳的备份。
- 不能直接删除锁文件。先确认旧进程是否仍存活，确认没有用户任务正在执行。
- 不能扩大终止范围。只允许终止已确认属于 Codex 的残留 `app-server`，不得误杀 VS Code、SSH、Node 或整段用户会话。
- 不自动修改防火墙、账号、认证、生产环境或外部服务。不可逆动作先请求确认。
- 未验证的版本开关、GUI 状态和远程行为标记为 `NOT_CHECKED`，不报告为已修复。

## 故障分型

| 分型 | 证据 | 处理方向 |
|---|---|---|
| A 进程残留/锁阻塞 | 多个 Codex `app-server`、旧进程仍存活、`This is open in another app` | 预览并清理残留 Codex 进程，再重载窗口 |
| B 代理绕路 | 代理环境存在、WebSocket 超时、重复 1/5–5/5 | 备份后核对 `respect_system_proxy` 与版本支持 |
| C SSH 转发竞争 | `remote port forwarding failed`、多个连接争用同一转发端口 | 只读审计 SSH 配置，必要时拆分专用 Host，修改前确认 |
| D NO_PROXY 缺失 | `127.0.0.1` 或 `localhost` 流量进入外部代理 | 备份启动环境后补齐 loopback 例外 |
| E API 基础路径错误 | 自定义 provider 的 `base_url` 指向域名根路径，实际 Responses 入口要求 `/v1`；根路径可达但 `/v1/models` 才是 API 路由 | 先验证 API 路径，备份后补齐 `/v1`，重启并复测 |
| F 混合 | 同时命中两类以上 | 先处理 A/E，再处理 B/D，最后评估 C |
| G 模型 ID 或账号组不匹配 | API 路由已到达，但响应为 `model_not_found`、`Model ... is not supported by any configured account in this group` 或相近模型级 404 | 对照活动会话模型、`config.toml` 的 `model` 与经认证 `/v1/models` 返回的精确 ID；区分 `model` 字段错误和 endpoint 错误。只在证据明确时修正模型 ID 或过期目录映射 |

## 执行顺序

1. 记录宿主、Codex 版本、可见进程、Remote 类型、相关日志和当前任务状态。
2. 检查是否存在多个 `codex app-server`、旧锁持有者、代理变量、`NO_PROXY` 和 SSH 转发错误。Windows 使用进程命令行和监听端口检查，Linux/Remote 使用 `pgrep`、`/proc/<pid>/environ` 和锁目录检查。命令必须按当前宿主改写，不跨平台照抄。
3. 先处理可逆且证据充分的 A 类问题。若旧进程可能仍在执行任务，先停下请求确认，不直接终止。
4. 检查 E 类 API 基础路径。对 `wire_api = "responses"` 的自定义 provider，读取 `base_url` 的主机和路径，核对供应商文档或实际 `/v1/models`、`/v1/responses` 路由；不能把根网页 200 当作 API 正常。若根路径可达而 `/v1` 才返回 API 认证响应，且配置缺少 `/v1`，先备份 `config.toml`，只把路径补为 `/v1`，不改 token、模型或 provider 名称。
5. 检查 G 类模型错误。确认请求确实到达正确 Responses endpoint 后，安全读取 `/v1/models` 中的精确 `id`，只输出 ID，不输出认证头、token、完整环境变量或含凭据的配置。对照报错中的模型名、活动会话当前模型、`config.toml` 的 `model` 和目录配置；若只有带账号组/供应商前缀的 ID 返回模型级 404，而目录提供的无前缀 ID 可用，备份后只修正对应模型字段或目录映射。若当前会话仍绑定旧模型，关闭并重启宿主后确认活动会话元数据已刷新。不得因模型级 404 改动 `base_url`、token、provider 名称或重装 Codex。
6. B/D 类问题只在当前版本和配置格式已核实后修改。每次只改一个主要因素，重启前保存快照。
7. C 类问题默认只给出隔离方案和差异预览。只有用户明确授权后才写 SSH 配置。
8. 修改后必须彻底退出并重开 Codex。只关闭窗口或 Reload Window 不等同于进程完全退出。

## 验收门控

至少提供以下证据：

- Codex `app-server` 进程数量和命令行已符合预期。
- `base_url` 的 API 路径已核对，`/v1/models` 或等价探测得到可解释的认证/成功响应。
- 若出现模型级 404，报错模型 ID 已与活动会话、配置和认证模型列表逐字核对，且不会把模型错误误判为连接问题。验证记录不含 token 或完整认证响应。
- 代理、`NO_PROXY` 或配置开关的实际值已核对，未知项明确标注。
- 新开对话不再连续出现 `Reconnecting 1/5–5/5`。
- 面板可加载、退出登录或切换线程操作恢复。
- 观察至少 2–3 轮对话，并在一次 Remote 重连后复核稳定性。

进程变干净但对话仍断时只能标记 `PARTIAL` 或 `UNKNOWN`，不能报告 PASS。

## 交付格式

输出分型、实际动作、备份路径、验证证据、未决项和回滚方式。若仍未解决，给出下一条最小诊断命令和需要的日志范围，不要求用户盲目尝试全部路径。
