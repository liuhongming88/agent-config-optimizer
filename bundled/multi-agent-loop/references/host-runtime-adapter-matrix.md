# Host Worker and Recovery Verification Matrix

This record separates configuration support from Worker creation, session recovery, and background continuity. Passing a configuration test does not imply the other capabilities.

## 新环境的初始状态

Codex、OpenCode、Trae 与 WorkBuddy 的 Worker、原会话恢复及后台能力分别从 NOT_CHECKED 开始。安装目录、版本和宿主权限以当前机器为准。发布包中的离线模拟只检验调用接口，不作为真实宿主通过的证据。

## Required per-host acceptance run

For each host and exact version, record the version, native Worker/session identifiers, evidence path, and result for each item:

1. Create a read-only review Worker and capture the host-returned Worker or child-session identifier.
2. Create an isolated write Worker with a temporary fixture, verify its write scope, returned output, and rollback.
3. Interrupt the run, resume it, and compare the session identifier. A new session is a new execution round, not same-session recovery.
4. Remove or disable Worker capability and confirm the orchestrator falls back to a serial plan with `NOT_CHECKED` where the host cannot verify behavior.
5. Resume from a checkpoint with one passed acceptance item and one pending item. Confirm only dependency-ready work is offered to the host.

Never mark a host capability `confirmed` based only on adapter prose, a config file, or the portable runtime unit tests. Windows background claims additionally require a separate restart and machine-reboot test.
