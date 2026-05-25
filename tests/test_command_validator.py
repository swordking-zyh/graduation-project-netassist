"""command_validator 模块离线测试 — 无需 LLM/SSH"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest
from app.services.command_validator import validate_commands, merge_validation_json


# ===================== 高危命令硬阻断 =====================

class TestHardBlock:
    """verify that truly dangerous commands are blocked"""

    @pytest.mark.parametrize("cmd,keyword", [
        ("reset saved-configuration", "清除保存的配置"),
        ("reboot", "设备重启"),
        ("delete flash:/startup.cfg", "删除闪存文件"),
        ("format flash:", "格式化存储"),
        ("restore factory-default", "恢复出厂设置"),
        ("undo ip route-static 0.0.0.0 0.0.0.0 192.168.1.1", "删除静态路由"),
        ("undo vlan 10", "删除 VLAN"),
        ("undo acl number 3000", "删除 ACL"),
    ])
    def test_single_dangerous_command_blocked(self, cmd, keyword):
        allowed, warnings = validate_commands([cmd])
        assert not allowed, f"应阻断: {cmd}"
        assert any(keyword in w for w in warnings), f"警告中应含 '{keyword}'"

    def test_dangerous_mixed_with_safe(self):
        """安全命令和高危命令混合时，整体应被阻断"""
        cmds = [
            "system-view",
            "vlan 10",
            "reboot",
        ]
        allowed, warnings = validate_commands(cmds)
        assert not allowed

    def test_case_insensitive_block(self):
        allowed, _ = validate_commands(["REBOOT"])
        assert not allowed
        allowed2, _ = validate_commands(["Reset Saved-Configuration"])
        assert not allowed2


# ===================== 安全命令放行 =====================

class TestSafeCommands:

    @pytest.mark.parametrize("cmd", [
        "system-view",
        "vlan 10",
        "interface GigabitEthernet1/0/1",
        "port link-type access",
        "port access vlan 10",
        "display vlan all",
        "display ip routing-table",
        "ip address 192.168.1.1 255.255.255.0",
        "ip route-static 10.0.0.0 255.255.0.0 192.168.1.1",
        "acl number 3000",
        "rule 0 permit ip source 192.168.10.0 0.0.0.255",
    ])
    def test_safe_command_allowed(self, cmd):
        allowed, _ = validate_commands([cmd])
        assert allowed, f"安全命令应放行: {cmd}"

    def test_empty_list(self):
        allowed, warnings = validate_commands([])
        assert allowed
        assert warnings == []

    def test_blank_commands_ignored(self):
        allowed, warnings = validate_commands(["", "  ", ""])
        assert allowed
        assert warnings == []


# ===================== 软警告（不阻断） =====================

class TestSoftWarnings:

    def test_undo_warns_but_allows(self):
        """普通 undo 只产生软警告，不会阻断（除非是高危 undo 项）"""
        allowed, warnings = validate_commands(["undo stp enable"])
        assert allowed
        assert any("undo" in w for w in warnings)

    def test_shutdown_warns(self):
        allowed, warnings = validate_commands(["interface GigabitEthernet1/0/1", "shutdown"])
        assert allowed
        assert any("shutdown" in w for w in warnings)

    def test_comment_line_warns(self):
        allowed, warnings = validate_commands(["# 这是注释", "vlan 10"])
        assert allowed
        assert any("注释" in w for w in warnings)


# ===================== merge_validation_json =====================

class TestMergeValidation:

    def test_merge_with_extra(self):
        result = merge_validation_json(
            ["system-view", "vlan 10"],
            extra_warnings=["额外提示：请确认"],
        )
        assert result["ok"] is True
        assert "额外提示：请确认" in result["warnings"]

    def test_merge_blocked(self):
        result = merge_validation_json(["reboot"])
        assert result["ok"] is False
