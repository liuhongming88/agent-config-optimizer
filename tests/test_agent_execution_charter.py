from __future__ import annotations

import re
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SKILL = (ROOT / "SKILL.md").read_text(encoding="utf-8")
CHARTER_PATH = ROOT / "references" / "agent-execution-charter.md"
CHARTER = CHARTER_PATH.read_text(encoding="utf-8")
AUTHORITY = (ROOT / "references" / "authority-map.md").read_text(encoding="utf-8")
OPERATING = (ROOT / "references" / "operating-model.md").read_text(encoding="utf-8")
PIPELINE = (ROOT / "references" / "pipeline-protocol.md").read_text(encoding="utf-8")
FULL_CHAIN = (ROOT / "references" / "full-chain-orchestration.md").read_text(encoding="utf-8")


class AgentExecutionCharterTests(unittest.TestCase):
    def test_skill_requires_charter_before_authority_map_or_other_flows(self) -> None:
        startup = SKILL.split("## 强制启动门禁", 1)[1].split("## ", 1)[0]
        charter_ref = "references/agent-execution-charter.md"
        authority_ref = "references/authority-map.md"
        self.assertIn(charter_ref, startup)
        self.assertIn(authority_ref, startup)
        self.assertLess(startup.index(charter_ref), startup.index(authority_ref))
        self.assertIn("之后才可读取其他领域流程或执行命令", startup)

    def test_authority_map_has_one_charter_owner(self) -> None:
        ownership_table = AUTHORITY.split("## 变更约定", 1)[0]
        owner_rows = [line for line in ownership_table.splitlines() if "references/agent-execution-charter.md" in line]
        self.assertEqual(len(owner_rows), 1)
        self.assertIn("唯一权威来源", AUTHORITY)
        self.assertIn("安全/合规/宿主权限优先", owner_rows[0])

    def test_required_behavior_rules_are_machine_checkable(self) -> None:
        required = (
            "## 优先级", "安全、合规、隐私和平台要求", "宿主实际能力、权限模式、沙箱和审批边界",
            "## C1", "纳入与排除范围", "验收条件", "## C2", "**事实**", "**推断**", "**假设**", "**未知**",
            "## C3", "按需加载", "状态文件", "## C4", "自动验收", "连续失败两次", "切换到不同的诊断或实施方法",
            "原型或小样迭代默认最多三轮", "## C5", "不可逆删除或覆盖", "对外发送或发布", "生产环境修改",
            "支付或采购", "认证与权限变更", "## C6", "逐项验收及证据", "## C7", "用户纠正", "重复任务",
        )
        missing = [phrase for phrase in required if phrase not in CHARTER]
        self.assertEqual(missing, [])

    def test_charter_does_not_override_risk_model_or_host_boundaries(self) -> None:
        self.assertIn("宿主实际能力、权限模式、沙箱和审批边界", CHARTER)
        self.assertIn("不能授权宿主未提供的能力或覆盖更高优先级约束", SKILL)
        self.assertIn("风险分类和授权方式以 `references/operating-model.md` 为准", CHARTER)
        self.assertIn("R3 高影响", OPERATING)
        self.assertIn("同因失败第二次切换策略", PIPELINE)
        self.assertIn("同一根因导致同类操作失败两次", FULL_CHAIN)
        self.assertNotRegex(CHARTER, r"用户(?:指令|要求).{0,20}覆盖(?:安全|权限)")

    def test_referenced_authority_files_exist(self) -> None:
        refs = re.findall(r"`((?:references|modules|scripts)/[^`]+)`", CHARTER)
        missing = [item for item in refs if not (ROOT / item).is_file()]
        self.assertEqual(missing, [])

    def test_longrun_shortcut_routes_to_both_execution_layers_and_keeps_host_limits(self) -> None:
        self.assertIn("CX:/长续航任务 <目标>", SKILL)
        self.assertIn("`autonomous-task-runner`", SKILL)
        self.assertIn("`multi-agent-loop`", SKILL)
        self.assertIn("24 小时`只能作为任务预算上限", SKILL)
        self.assertIn("不能据此声称机器关机、应用退出、断网或服务中断后仍会后台运行", SKILL)

    def test_behavior_cases_cover_longrun_route_and_unproven_background(self) -> None:
        import json

        cases = json.loads((ROOT / "references" / "behavior-cases.json").read_text(encoding="utf-8"))
        longrun = [case for case in cases if case["id"] in {"A14", "A15", "A16", "A17"}]
        self.assertEqual(len(longrun), 4)
        self.assertTrue(all(case["expect"].get("route") == "autonomous-task-runner+multi-agent-loop" for case in longrun))
        self.assertTrue(all(case["expect"].get("background_claim") == "not_proven" for case in longrun))

    def test_opencode_longrun_route_documents_dependencies_and_host_limits(self) -> None:
        self.assertIn("### OpenCode 长续航路由", SKILL)
        self.assertIn("~/.agents/skills/", SKILL)
        for dependency in ("autonomous-task-runner", "multi-agent-loop", "cx", "codex-config-reset"):
            self.assertIn(dependency, SKILL)
        self.assertIn("`subagent`", SKILL)
        self.assertIn("validate_plan.py", SKILL)
        self.assertIn("validate_state.py", SKILL)
        self.assertIn("不得凭技能安装成功或状态文件声称已在后台运行", SKILL)


if __name__ == "__main__":
    unittest.main()
