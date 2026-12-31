# 软件安装、依赖下载与本地部署

明确要求安装软件、配环境或让项目跑起来时自动执行，适用本机兼容的任意产品。仅咨询、预演、只下载或禁止安装时遵守原范围。无需用户自己找链接或逐步说继续。多产品逐项处理，失败不阻塞独立项。

## 识别与选源

1. 核实系统版本、架构、磁盘、权限、目标版本、语言、目录。交叉检查包管理器、系统应用清单、Appx、卸载记录、实际路径和命令版本。区分桌面端、CLI、插件、国内与国际版。满足就复用，单一来源未命中不能认定未安装。版本冲突先考虑隔离并存。
2. 优先官方商店、系统可信源或厂商官网。核实发布者、精确 ID、版本、平台和来源，排除广告、镜像、同名仿冒和非官方汉化包。只有影响选择且无法查证的歧义才问。
3. 简报来源、安装范围、必要依赖和回退方式。记录已有状态，备份并校验将改动的配置。明确安装请求覆盖产品和正常运行所必需的依赖，默认稳定版、当前用户、保留已有数据。付款、代签协议、提权、重启、驱动、生产部署、注册常驻服务、覆盖用户数据单独核对授权。不要绕过系统确认或改变安全策略。

## 安装路径

- Windows 先用系统 WinGet search、show 核对包和发布者。在技能目录运行 python -I scripts/software_install.py <精确ID> --source winget 预检。核实来源且用户要求安装后主动加 --apply 执行，保留包管理器依赖解析。可用 --version 固定版本，商店用 --source msstore。PRESENT 不重复安装，PREVIEW 只表示找到包。CHECK_VERSION 后缀需核对实际版本。无 Python 直接用系统 WinGet 等价流程，精确指定来源和 ID，加 --no-upgrade，不为助手先装 Python。
- 示例仅供消歧。WorkBuddy 国内版核对 Tencent.WorkBuddy。Codex 桌面端核对 https://developers.openai.com/codex/app/windows/、商店 9PLM9XGG6VKS 和 OpenAI 产品页。遇名称冲突再核实。要求中文版时先查已有语言包，优先在官方设置切换简体中文并验证界面。界面中文和模型中文回复分别验收。无官方支持如实标未满足。
- macOS 选 App Store、可信 Homebrew formula/cask 或官方签名包。Linux 按发行版选签名仓库，如 apt、dnf、pacman。先查精确包和依赖变更再安装，不批量升级系统。
- 缺包或无包管理器时继续到厂商官网，自动通过 HTTPS 下载匹配架构的发布件至独立临时目录，核对跳转来源。Windows 用 Get-AuthenticodeSignature 确认 Valid 和发布者，macOS 用系统签名与 Gatekeeper，其他平台核对官方签名或可信发布摘要。提供 SHA-256 时必须匹配。核验失败停止该来源。仅使用官方支持的静默参数，必要时通过可用桌面控制工具完成普通向导，拒绝捆绑。不要直接执行网络脚本。超时或失败先复查进程和安装状态，避免重复执行。

## 自动下载依赖与部署环境

- 桌面应用由安装器处理运行库，缺少时按厂商依赖表补齐对应架构版本。项目读取清单、锁文件和版本约束，按上述流程补齐必要解释器、编译工具与包管理器。先核对自定义源、路径依赖、安装钩子和构建脚本。优先项目隔离，不覆盖已有环境、全局 PATH、代理或凭据。
- Python 匹配 requires-python。uv.lock 用 uv sync --frozen。常规项目用 python -m venv 新建环境，调用环境内解释器 -m pip install -r requirements.txt，完整哈希锁加 --require-hashes。再运行 -m pip check 和导入测试。若 Windows 缺 venv 启动文件，优先用已有 uv venv --no-project --python <解释器> <新目录>，用 uv pip install --python <新环境解释器> -r requirements.txt 安装并用 uv pip check --python <新环境解释器> 复核，避免污染全局。
- Node 根据 packageManager 和锁选择 npm ci --ignore-scripts、pnpm install --frozen-lockfile --ignore-scripts 或对应版本的 Yarn。npm ci 会清空 node_modules，已有目录先在隔离副本构建。核实必要构建脚本后运行。其他生态沿用原工具链，如 dotnet restore --locked-mode 或 cargo fetch --locked。无锁则记录实际解析版本，冲突时保留原锁，不强制忽略校验。
- 按项目文档构建、测试，必要时在空闲回环端口启动并探测健康状态。缺凭据时先完成可独立验证的部分。不要自动公开端口或注册开机任务。

## 验收与恢复

逐项记录来源、实际版本、路径、依赖、启动或健康检查、语言、未完成项和回退方法。只凭退出码不能报完成。GUI 尽量检查主窗口，不代登录。无法验证标 NOT_CHECKED，无可信来源或平台不兼容标 BLOCKED。恢复时仅处理本次创建的隔离环境和已备份配置，不自动卸载已有软件、共享依赖或删除个人数据。复用现有任务记录，普通软件安装不触发技能自身发布。
