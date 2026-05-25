"""rule_engine 模块离线测试 — 纯确定性规则，无需 LLM/SSH"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest
from app.services.rule_engine import analyze_dependencies


# ===================== VLAN 配置依赖 =====================

class TestVlanRules:

    def test_port_access_without_vlan_create(self):
        """端口 VLAN 分配但未在同批创建 VLAN → 应有规则提示"""
        cmds = [
            "interface GigabitEthernet1/0/1",
            "port link-type access",
            "port access vlan 10",
        ]
        warnings = analyze_dependencies(cmds, "vlan_config", {})
        assert any("先执行 vlan" in w or "VLAN 已在设备上存在" in w for w in warnings)

    def test_port_access_with_vlan_create(self):
        """同批已含 vlan 创建 → 不应有该项提示"""
        cmds = [
            "vlan 10",
            "quit",
            "interface GigabitEthernet1/0/1",
            "port link-type access",
            "port access vlan 10",
        ]
        warnings = analyze_dependencies(cmds, "vlan_config", {})
        assert not any("先执行 vlan" in w for w in warnings)

    def test_trunk_and_access_conflict(self):
        """同时含 trunk 和 access vlan → 应检测冲突"""
        cmds = [
            "interface GigabitEthernet1/0/1",
            "port link-type trunk",
            "port access vlan 10",
        ]
        warnings = analyze_dependencies(cmds, "vlan_config", {})
        assert any("不可共存" in w or "Access 模式与 Trunk 模式" in w for w in warnings)

    def test_trunk_allow_pass_without_vlan(self):
        cmds = [
            "interface GigabitEthernet1/0/48",
            "port link-type trunk",
            "port trunk allow-pass vlan 10 20 30",
        ]
        warnings = analyze_dependencies(cmds, "vlan_config", {})
        assert any("VLAN" in w for w in warnings)


# ===================== 三层接口 IP 依赖 =====================

class TestInterfaceIpRules:

    def test_vlan_interface_without_vlan(self):
        """配 Vlan-interface 但未创 VLAN → 提示"""
        cmds = [
            "interface Vlan-interface 10",
            "ip address 192.168.10.1 255.255.255.0",
        ]
        warnings = analyze_dependencies(cmds, "interface_ip", {})
        assert any("Vlan-interface" in w or "先" in w for w in warnings)

    def test_vlan_interface_with_vlan(self):
        """同批含 vlan 创建 → 不应有 Vlan-interface 前置提示"""
        cmds = [
            "vlan 10",
            "quit",
            "interface Vlan-interface 10",
            "ip address 192.168.10.1 255.255.255.0",
        ]
        warnings = analyze_dependencies(cmds, "interface_ip", {})
        assert not any("先" in w and "Vlan-interface" in w for w in warnings)

    def test_physical_interface_ip(self):
        """物理接口不应触发 Vlan-interface 相关提示"""
        cmds = [
            "interface GigabitEthernet1/0/1",
            "ip address 10.0.0.1 255.255.255.252",
        ]
        warnings = analyze_dependencies(cmds, "interface_ip", {})
        assert not any("Vlan-interface" in w for w in warnings)


# ===================== ACL 配置依赖 =====================

class TestAclRules:

    def test_packet_filter_without_acl_definition(self):
        """应用 packet-filter 但未定义 ACL → 提示"""
        cmds = [
            "interface GigabitEthernet1/0/1",
            "packet-filter 3000 inbound",
        ]
        warnings = analyze_dependencies(cmds, "acl_config", {})
        assert any("packet-filter" in w or "ACL" in w for w in warnings)

    def test_packet_filter_with_acl_definition(self):
        cmds = [
            "acl number 3000",
            "rule 0 permit ip source 192.168.10.0 0.0.0.255",
            "quit",
            "interface GigabitEthernet1/0/1",
            "packet-filter 3000 inbound",
        ]
        warnings = analyze_dependencies(cmds, "acl_config", {})
        assert not any("需已定义" in w for w in warnings)

    def test_acl_number_out_of_range(self):
        """ACL 编号超出 2000-3999 范围 → 提示"""
        cmds = ["acl number 1000"]
        warnings = analyze_dependencies(cmds, "acl_config", {})
        assert any("不在" in w or "范围" in w for w in warnings)

    def test_acl_number_valid_basic(self):
        """基本 ACL 2000-2999 范围内 → 不应有编号范围提示"""
        cmds = ["acl number 2000", "rule 0 permit source 192.168.1.0 0.0.0.255"]
        warnings = analyze_dependencies(cmds, "acl_config", {})
        assert not any("不在" in w and "范围" in w for w in warnings)

    def test_acl_number_valid_advanced(self):
        """高级 ACL 3000-3999 范围内"""
        cmds = ["acl number 3500"]
        warnings = analyze_dependencies(cmds, "acl_config", {})
        assert not any("不在" in w and "范围" in w for w in warnings)


# ===================== 静态路由依赖 =====================

class TestRouteRules:

    def test_static_route_nexthop_hint(self):
        cmds = ["ip route-static 10.2.0.0 255.255.0.0 192.168.1.1"]
        warnings = analyze_dependencies(cmds, "route_static", {})
        assert any("下一跳" in w or "路由表" in w for w in warnings)

    def test_default_route_risk(self):
        cmds = ["ip route-static 0.0.0.0 0.0.0.0 192.168.1.254"]
        warnings = analyze_dependencies(cmds, "route_static", {})
        assert any("默认路由" in w or "0.0.0.0" in w for w in warnings)

    def test_non_default_route_no_default_warning(self):
        cmds = ["ip route-static 10.0.0.0 255.0.0.0 192.168.1.1"]
        warnings = analyze_dependencies(cmds, "route_static", {})
        assert not any("默认路由" in w for w in warnings)


# ===================== 查询类命令 =====================

class TestQueryCommands:

    def test_display_only_returns_meta(self):
        """纯 display 命令不应有依赖告警"""
        cmds = ["display vlan all", "display ip routing-table"]
        warnings = analyze_dependencies(cmds, "query_status", {})
        for w in warnings:
            assert "规则提示" not in w

    def test_show_commands(self):
        cmds = ["show version"]
        warnings = analyze_dependencies(cmds, "query_status", {})
        for w in warnings:
            assert "规则提示" not in w


# ===================== 无关意图 =====================

class TestIrrelevantIntents:

    def test_general_help_no_warnings(self):
        cmds = []
        warnings = analyze_dependencies(cmds, "general_help", {})
        assert warnings == []

    def test_unknown_no_warnings(self):
        warnings = analyze_dependencies([], "unknown", {})
        assert warnings == []
