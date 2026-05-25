"""echo_verify 模块离线测试 — 仅测试 analyze_comware_output（纯正则，无需 LLM）"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest
from app.services.echo_verify import analyze_comware_output


# ===================== 失败回显 =====================

class TestFailureDetection:

    @pytest.mark.parametrize("output,expected_reason", [
        ("% Unrecognized command found at '^' position.", "未识别命令"),
        ("% Wrong parameter found at '^' position.", "参数错误"),
        ("% Incomplete command found at '^' position.", "命令不完整"),
        ("% Ambiguous command found at '^' position.", "命令歧义"),
        ("% Invalid input detected.", "非法输入"),
        ("Error: The VLAN does not exist.", "Error 错误"),
        ("Permission denied.", "权限拒绝"),
        ("Authentication failed.", "认证失败"),
        ("The interface cannot be configured as trunk.", "无法执行配置"),
        ("配置失败：参数不合法", "执行失败"),
        ("% ^^^^", "CLI 错误标记 ^"),
    ])
    def test_failure_patterns(self, output, expected_reason):
        status, reasons = analyze_comware_output(output, ["some command"])
        assert status == "failure", f"应判为 failure: {output!r}"
        assert any(expected_reason in r for r in reasons)

    def test_multiple_failures(self):
        output = "% Unrecognized command\nError: something wrong"
        status, reasons = analyze_comware_output(output, ["cmd1"])
        assert status == "failure"
        assert len(reasons) >= 2


# ===================== 成功回显 =====================

class TestSuccessDetection:

    def test_display_only_commands(self):
        """纯 display 命令且无失败模式 → success"""
        output = """
[H3C-switch] display vlan all
VLAN ID: 10
  Name: office
  Ports: GigabitEthernet1/0/1
"""
        status, reasons = analyze_comware_output(output, ["display vlan all"])
        assert status == "success"

    def test_show_commands(self):
        status, reasons = analyze_comware_output(
            "Routing Table : Public\nRoute Entry Count: 5",
            ["show ip routing-table"],
        )
        assert status == "success"

    def test_ping_command(self):
        status, _ = analyze_comware_output(
            "Reply from 192.168.1.1: bytes=64 time=1ms TTL=64",
            ["ping 192.168.1.1"],
        )
        assert status == "success"

    def test_high_confidence_success(self):
        output = """
[H3C-switch]system-view
[H3C-switch]vlan 10
[H3C-switch-vlan10]port GigabitEthernet1/0/1
VLAN ID: 10
"""
        status, reasons = analyze_comware_output(output, ["system-view", "vlan 10"])
        assert status == "success"
        assert any("成功特征" in r or "置信度" in r for r in reasons)


# ===================== Unknown 场景 =====================

class TestUnknownDetection:

    def test_short_output(self):
        """回显过短 → unknown"""
        status, reasons = analyze_comware_output("OK", ["vlan 10"])
        assert status == "unknown"
        assert any("过短" in r for r in reasons)

    def test_interactive_prompt_yn(self):
        output = "Are you sure? [Y/N]"
        status, reasons = analyze_comware_output(output, ["reset saved-configuration"])
        assert status == "unknown"
        assert any("交互" in r for r in reasons)

    def test_interactive_confirm(self):
        output = "Confirm to delete? 确认"
        status, reasons = analyze_comware_output(output, ["some-cmd"])
        assert status == "unknown"

    def test_more_pagination(self):
        output = "---- More ----\nsome output"
        status, reasons = analyze_comware_output(output, ["display current-config"])
        assert status == "unknown"


# ===================== 边界情况 =====================

class TestEdgeCases:

    def test_empty_output_empty_commands(self):
        status, reasons = analyze_comware_output("", [])
        assert status in ("success", "unknown")

    def test_none_output(self):
        status, _ = analyze_comware_output(None, ["vlan 10"])
        assert status in ("success", "unknown")

    def test_very_long_output_no_errors(self):
        output = "[H3C-switch]\n" * 500 + "VLAN ID: 10\nGigabitEthernet1/0/1\n"
        status, _ = analyze_comware_output(output, ["display vlan all"])
        assert status == "success"
