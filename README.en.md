![Agent Config Optimizer — Plan the work. Verify the result.](docs/media/cover.png)

[![CI](https://github.com/liuhongming88/agent-config-optimizer/actions/workflows/test.yml/badge.svg?branch=main)](https://github.com/liuhongming88/agent-config-optimizer/actions/workflows/test.yml)
[![Python](https://img.shields.io/badge/Python-3.11%2B-2563a3)](scripts/install.py)
[![MIT](https://img.shields.io/badge/License-MIT-107562)](LICENSE)

[简体中文](README.md) · **English** · [Install](#install) · [Demo](#demo) · [Feedback](https://github.com/liuhongming88/agent-config-optimizer/issues/new?template=feedback.yml)

# Agent Config Optimizer

Give your coding assistant a goal and get a result you can check. The skill inventories installed tools, plans the work, sets up dependencies and records evidence. It snapshots supported configuration files before changes so you can recover if validation fails.

> **Start with a read-only request** — “Find the AI assistants installed on this machine. List their config paths and anything you couldn't verify. Don't edit files.”

## Install

Prerequisites are Git and Python 3.11+. The core scripts use only the standard library. Choose a writable working directory with no existing `aco-source` folder. Run one command below to clone the current main branch and install into `~/.agents/skills`. If your host only scans `~/.codex/skills`, change the last path. Use a single discovery directory.

**Windows · PowerShell**

~~~powershell
git clone --depth 1 https://github.com/liuhongming88/agent-config-optimizer.git aco-source; if ($LASTEXITCODE -eq 0) { python -I ./aco-source/scripts/install.py --skills-dir "~/.agents/skills" }
~~~

**macOS / Linux · Bash or Zsh**

~~~sh
git clone --depth 1 https://github.com/liuhongming88/agent-config-optimizer.git aco-source && python3 -I ./aco-source/scripts/install.py --skills-dir ~/.agents/skills
~~~

After `INSTALLED`, reload skills or start a new conversation and select `agent-config-optimizer` from the host's skill list. Installation does not overwrite an existing skill, register a background task or change your model. If Windows opens the Microsoft Store, check `python --version` and use a working `py -3` or `& "full path to python.exe"` instead.

<details>
<summary>Offline install, updates and removal</summary>

Download the ZIP and checksum for a specific version from [Releases](https://github.com/liuhongming88/agent-config-optimizer/releases). Compare the archive's SHA-256 with the published digest before extracting. A beta release can differ from main. In the directory containing SKILL.md, run the following commands.

~~~sh
python -I scripts/install.py
python -I scripts/install.py --skills-dir "~/.agents/skills"
~~~

The first command only checks files. Checksums detect changes but do not establish who published an archive. Before upgrading, stop supervised jobs and keep the previous skill outside the discovery directory as a backup. Install from a fresh checkout. To roll back, move the new copy aside and restore your backup. Removing a skill does not uninstall other software or cancel separately registered jobs.

</details>

## Demo

![Terminal replay of file verification, clean installation and rollback after an injected failure](docs/media/demo.gif)

This animation redraws actual Windows command output with shortened waits and temporary paths normalized to `./demo`. The replay deliberately fails a validation step and checks recovery using test files in an isolated directory.

## What to try

| Request | Action | Evidence |
|---|---|---|
| Install the domestic edition of WorkBuddy if missing | Check publisher, OS, edition and existing installs | Version and launch status, with any gaps |
| Run this project using its lockfile | Identify the toolchain, isolate dependencies and build | Tests or a local health check |
| Tune my Codex configuration | Inspect TOML, snapshot files and apply supported settings | Changed values, snapshot and rollback checks |
| Investigate recurring Codex disconnects | Separate client, network and service symptoms | Recheck the original operation |
| Keep going until the acceptance criteria pass | Plan tasks, checkpoint progress and delegate where available | Per-item results, blockers and next actions |
| Find repeat work in the summaries I approved | Redact sensitive data and trial a reusable workflow | Compare duration, rework and failures |

## Scope and safety

- **Portability.** [CI](https://github.com/liuhongming88/agent-config-optimizer/actions/workflows/test.yml) runs on Windows, macOS and Linux with Python 3.11 and 3.13. Some tests are Windows-only. Verify discovery, startup and sign-in in the actual host.
- **Applications.** Codex has a configuration allowlist. OpenCode, Trae and WorkBuddy start with discovery. A WinGet helper handles exact package IDs. Other installation methods depend on vendor instructions and host tools. A language preference is verified in the actual interface.
- **Recovery.** The package includes [multi-agent-loop](bundled/multi-agent-loop/SKILL.md) and recovery tools. [Supervised CLI sessions](bundled/multi-agent-loop/references/persistent-runner.md) support bounded retries. Existing GUI chats cannot be retroactively supervised. Background tasks and restart recovery require separate setup, permission and testing.
- **Permissions.** Automatic execution respects approval boundaries. Payments, elevation, production deployment and external sharing require explicit authorization. Keep credentials, full configurations and personal conversations out of public issues.

## Local verification

Run these commands from the repository root. Use python3 where appropriate.

~~~sh
python -I scripts/install.py
python scripts/behavior_replay.py
python -m unittest discover -s tests
python -m unittest discover -s bundled/multi-agent-loop/tests
~~~

[Report a bug](https://github.com/liuhongming88/agent-config-optimizer/issues/new?template=bug.yml) · [Share feedback](https://github.com/liuhongming88/agent-config-optimizer/issues/new?template=feedback.yml) · [Release notes](RELEASE.md)

[MIT License](LICENSE). Commercial use, modification and redistribution are permitted with the copyright and permission notices retained. Provided without warranty.
