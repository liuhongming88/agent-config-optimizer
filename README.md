![Agent Config Optimizer — Plan the work. Verify the result.](docs/media/cover.png)

[![CI](https://github.com/liuhongming88/agent-config-optimizer/actions/workflows/test.yml/badge.svg?branch=main)](https://github.com/liuhongming88/agent-config-optimizer/actions/workflows/test.yml)
[![Python](https://img.shields.io/badge/Python-3.11%2B-2563a3)](scripts/install.py)
[![MIT](https://img.shields.io/badge/License-MIT-107562)](LICENSE)

**简体中文** · [English](README.en.md) · [安装](#安装) · [查看演示](#实际演示) · [提交反馈](https://github.com/liuhongming88/agent-config-optimizer/issues/new?template=feedback.yml)

# Agent Config Optimizer

让 AI 编程助手把一句需求变成可检查的结果。它先识别机器上已有的工具和配置，再按任务补依赖、运行检查、记录证据。配置变更前保留快照，便于验证失败时恢复。

> **从只读检查开始**　“看看这台电脑有哪些 AI 助手，列出配置位置和无法确认的项目，先不要改文件。”

## 安装

需要 Git 和 Python 3.11+，核心脚本仅依赖标准库。在一个**可写、没有 aco-source 子目录**的位置运行一条命令。命令拉取当前 main，并安装到 ~/.agents/skills。请先确认你的助手会扫描这个目录。若只读取 ~/.codex/skills，替换最后的路径即可，两个位置选一个。

**Windows · PowerShell**

~~~powershell
git clone --depth 1 https://github.com/liuhongming88/agent-config-optimizer.git aco-source; if ($LASTEXITCODE -eq 0) { python -I ./aco-source/scripts/install.py --skills-dir "~/.agents/skills" }
~~~

**macOS / Linux · Bash 或 Zsh**

~~~sh
git clone --depth 1 https://github.com/liuhongming88/agent-config-optimizer.git aco-source && python3 -I ./aco-source/scripts/install.py --skills-dir ~/.agents/skills
~~~

看到 `INSTALLED` 后，重新加载技能或新建对话，在宿主技能列表中选择 `agent-config-optimizer`。安装器不会覆盖已有技能、注册后台任务或更改模型。若 Windows 的 python 打开 Microsoft Store，请先运行 `python --version` 确认解释器，可替换为可用的 `py -3` 或 `& "完整的 python.exe 路径"`。

<details>
<summary>离线安装、更新与卸载</summary>

从 [Releases](https://github.com/liuhongming88/agent-config-optimizer/releases) 下载指定版本的安装 ZIP 和对应校验文件。先对照发布页核对压缩包 SHA-256，再解压进入包含 SKILL.md 的目录。已发布的 beta 版本与 main 内容可能不同。

~~~sh
python -I scripts/install.py
python -I scripts/install.py --skills-dir "~/.agents/skills"
~~~

第一条只校验文件。校验清单能发现内容变化，不能代替来源核验。升级前停止受管任务，将旧技能移到扫描目录之外并保留备份。用新目录安装；回退时移走新版、放回旧版。卸载只需移出技能目录，之前装过的软件或另行注册的任务需单独管理。

</details>

## 实际演示

![终端回放：核验清单，安装到临时目录，注入验证失败并确认配置回滚](docs/media/demo.gif)

动图由 Windows 上的真实命令输出重绘，缩短了等待时间，临时目录显示为 `./demo`。演示在隔离目录注入失败，检查能否恢复原配置，不会改动个人设置。

## 可以交给它什么任务

| 你可以这样说 | 它会做什么 | 如何验收 |
|---|---|---|
| 帮我安装 WorkBuddy 国内版，已有就复用 | 核对厂商、系统、版本和安装记录，按需安装 | 检查版本和主窗口，未验证项单列 |
| 按锁文件把这个项目跑起来 | 识别 Python、Node 等工具链，隔离依赖，按项目说明构建 | 运行测试或本机健康检查 |
| 一键优化 Codex 配置 | 检查 TOML，仅对已核实的白名单选项实施可逆修改 | 核对变更值、快照与回滚结果 |
| 排查 Codex 反复重连 | 区分客户端、网络和服务端症状 | 按原操作路径复查，保留未解决项 |
| 持续执行到验收完成 | 拆解目标、记录检查点，按宿主能力安排串行或并行任务 | 列出每项通过证据、阻塞和下一步 |
| 从我授权的摘要里找重复工作 | 脱敏后提炼候选流程，先小范围试跑 | 比较耗时、返工与失败记录 |

## 支持范围与安全边界

- **跨平台脚本**　[自动化测试](https://github.com/liuhongming88/agent-config-optimizer/actions/workflows/test.yml) 覆盖 Windows、macOS、Linux，分别运行 Python 3.11 和 3.13。部分测试仅适用于 Windows。客户端能否自动加载、启动和登录需在目标机器另验。
- **助手与安装**　Codex 有配置白名单。OpenCode、Trae、WorkBuddy 先发现再判断支持范围。WinGet 提供精确包安装脚本，其他平台按厂商说明和宿主能力处理。不可用的中文界面不会用中文回答代替验收。
- **任务恢复**　内置 [multi-agent-loop](bundled/multi-agent-loop/SKILL.md) 和恢复工具。普通 GUI 对话无法事后自动接管。[受管 CLI](bundled/multi-agent-loop/references/persistent-runner.md) 的自动重试有次数上限。持续后台运行、登录任务和真实机器重启恢复需单独授权和验证。
- **权限**　“自动执行”不会放宽审批。付款、提权、生产部署和外发需要明确授权。请勿在公开 Issue 中粘贴密钥、配置原文或私人对话。

## 本地验收

在源码根目录运行，macOS / Linux 可将 python 换成 python3。

~~~sh
python -I scripts/install.py
python scripts/behavior_replay.py
python -m unittest discover -s tests
python -m unittest discover -s bundled/multi-agent-loop/tests
~~~

[报告故障](https://github.com/liuhongming88/agent-config-optimizer/issues/new?template=bug.yml) · [体验反馈](https://github.com/liuhongming88/agent-config-optimizer/issues/new?template=feedback.yml) · [历史发布记录](RELEASE.md)

[MIT 许可证](LICENSE) · 允许商用、修改及分发，须保留版权与许可声明。软件按现状提供，不附担保。
