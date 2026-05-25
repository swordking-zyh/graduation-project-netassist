"""配置依赖与版本提示（与模型输出解耦的确定性规则）。"""
from __future__ import annotations

import re
from typing import Any

from app.config import settings


def _append_device_meta(warnings: list[str]) -> None:
    """将设备型号与版本元数据提示追加到告警列表。"""
    if settings.device_series:
        warnings.append(
            f"设备型号提示：当前配置目标系列为 {settings.device_series}，请注意接口命名与特性差异。"
        )
    if settings.comware_version_hint:
        warnings.append(
            f"系统版本提示：按 Comware {settings.comware_version_hint} 语法；跨版本请以官方命令参考为准。"
        )


def analyze_dependencies(commands: list[str], intent: str, slots: dict[str, Any]) -> list[str]:
    warnings: list[str] = []
    joined = "\n".join(commands).lower()
    stripped = [c.strip() for c in commands if c.strip()]

    # ── VLAN 配置依赖 ────────────────────────────────────────────────────
    # 注：「VLAN 创建命令」必须是行首独立 `vlan N`，否则 `port access vlan 10`
    # 这种端口分配命令会被误判为创建 VLAN。
    _vlan_create_re = re.compile(r"^\s*vlan\s+\d+\b", re.M)
    if intent == "vlan_config":
        has_vlan_create = bool(_vlan_create_re.search(joined))
        has_port_access = "port access vlan" in joined
        has_port_trunk = "port trunk allow-pass vlan" in joined
        if (has_port_access or has_port_trunk) and not has_vlan_create:
            warnings.append(
                "规则提示：命令中含端口 VLAN 分配，但未在同批命令中创建对应 VLAN；"
                "请确认该 VLAN 已在设备上存在，否则应先执行 vlan <id>。"
            )
        # Trunk 端口不应与 Access VLAN 命令共存于同一接口
        if has_port_access and "port link-type trunk" in joined:
            warnings.append(
                "规则提示：同一命令批次中同时出现 port link-type trunk 与 port access vlan，"
                "Access 模式与 Trunk 模式不可共存于同一物理接口，请检查意图。"
            )

    # ── 三层接口 IP 依赖 ─────────────────────────────────────────────────
    if intent == "interface_ip":
        if re.search(r"interface\s+vlan-interface\s*\d+", joined, re.I) and not _vlan_create_re.search(joined):
            warnings.append(
                "规则提示：配置 Vlan-interface 前通常需已存在对应 VLAN；"
                "若尚未创建，请先 vlan <id> 再配置三层接口。"
            )

    # ── ACL 配置依赖 ─────────────────────────────────────────────────────
    if intent == "acl_config":
        if "packet-filter" in joined and not re.search(r"\bacl\s+(number\s+)?\d+", joined):
            warnings.append(
                "规则提示：应用 packet-filter 前需已定义对应 ACL 编号；"
                "请确认本次命令或设备上已存在目标 ACL。"
            )
        # 高级 ACL 编号范围（Comware V7：3000-3999）
        acl_nums = re.findall(r"\bacl\s+(?:number\s+)?(\d+)", joined)
        for num in acl_nums:
            n = int(num)
            if n < 2000 or n > 3999:
                warnings.append(
                    f"规则提示：ACL 编号 {n} 不在 Comware V7 标准范围内"
                    "（基本 ACL 2000-2999，高级 ACL 3000-3999），请核实。"
                )

    # ── 静态路由依赖 ─────────────────────────────────────────────────────
    if intent == "route_static":
        # 若存在 ip route-static，检查 next-hop 是否为同网段可达（简化提示）
        if re.search(r"ip\s+route-static", joined):
            warnings.append(
                "规则提示：静态路由下一跳需在设备直连网段或已有路由可达；"
                "下发前请通过 display ip routing-table 确认路由表状态。"
            )
        # 默认路由风险
        if re.search(r"ip\s+route-static\s+0\.0\.0\.0\s+0\.0\.0\.0", joined):
            warnings.append(
                "规则提示：正在配置默认路由（0.0.0.0/0），将影响所有未知目的流量转发方向，请谨慎核实。"
            )

    # ── QoS 配置依赖 ──────────────────────────────────────────────────
    if intent == "qos_config":
        has_policy = "qos policy" in joined
        has_classifier = "traffic classifier" in joined
        has_behavior = "traffic behavior" in joined
        has_apply = "qos apply policy" in joined
        if has_apply and not has_policy:
            warnings.append(
                "规则提示：qos apply policy 需先定义对应 QoS Policy；"
                "请确认策略已存在或在同批命令中创建。"
            )
        if has_policy and not (has_classifier or has_behavior):
            warnings.append(
                "规则提示：QoS Policy 需绑定 Traffic Classifier 与 Traffic Behavior；"
                "请确认分类器和行为已定义。"
            )
        if re.search(r"\bcar\b.*\bcir\b", joined):
            warnings.append(
                "规则提示：CAR 限速中 CIR 单位为 kbps，CBS/PBS 单位为 bytes；"
                "请核实数值量纲，避免配置与预期不符。"
            )

    # ── 组播配置依赖 ──────────────────────────────────────────────────
    if intent == "multicast_config":
        has_pim = re.search(r"\bpim\s+(sm|dm|ssm)\b", joined)
        has_multicast_routing = "multicast routing-enable" in joined
        has_igmp = "igmp enable" in joined
        if (has_pim or has_igmp) and not has_multicast_routing:
            warnings.append(
                "规则提示：PIM 或 IGMP 使能前需先全局执行 multicast routing-enable；"
                "请确认同批命令或设备上已使能组播路由。"
            )
        if re.search(r"\bpim\s+sm\b", joined) and "static-rp" not in joined and "c-rp" not in joined:
            warnings.append(
                "规则提示：PIM-SM 模式需配置 RP（静态 RP 或动态 C-RP/BSR）；"
                "未配置 RP 时组播流量无法正常转发。"
            )

    # ── IPv6 配置依赖 ─────────────────────────────────────────────────
    if intent == "ipv6_config":
        has_ipv6_addr = re.search(r"\bipv6\s+address\b", joined)
        has_ipv6_global = re.search(r"^\s*ipv6\s*$", joined, re.M)
        if has_ipv6_addr and not has_ipv6_global:
            warnings.append(
                "规则提示：配置 IPv6 地址前需在系统视图执行 ipv6 命令使能全局 IPv6 转发；"
                "请确认同批命令或设备上已执行该命令。"
            )
        if re.search(r"\bipv6\s+route-static\s+::\s+0\b", joined):
            warnings.append(
                "规则提示：正在配置 IPv6 默认路由（::/0），将影响所有 IPv6 未知目的流量，请谨慎核实下一跳。"
            )
        if re.search(r"\bospfv3\b", joined) and not re.search(r"\brouter-id\b", joined):
            warnings.append(
                "规则提示：OSPFv3 需配置 router-id（IPv4 格式点分十进制）；"
                "未配置时进程可能无法正常启动。"
            )

    # ── IRF 配置依赖 ──────────────────────────────────────────────────
    if intent == "irf_config":
        has_renumber = re.search(r"\birf\s+member\s+\d+\s+renumber\b", joined)
        has_irf_port = re.search(r"\birf-port\b", joined)
        has_activate = "irf-port-configuration active" in joined
        if has_irf_port and not has_activate:
            warnings.append(
                "规则提示：IRF-Port 配置完成后需执行 irf-port-configuration active 激活，"
                "否则 IRF 链路不会生效。"
            )
        if has_renumber:
            warnings.append(
                "规则提示：irf member renumber 修改 Member ID 后需保存配置（save force）并重启设备方可生效；"
                "重启前 Member ID 变更不会应用。"
            )
        warnings.append(
            "规则提示：IRF 配置需在各成员设备上分别操作，请确认已连接到正确的设备控制台或 SSH 会话。"
        )

    # ── Telemetry 配置依赖 ────────────────────────────────────────────
    if intent == "telemetry_config":
        has_grpc = "grpc" in joined
        has_subscription = "subscription" in joined
        has_sensor = "sensor-group" in joined
        if has_subscription and not has_sensor:
            warnings.append(
                "规则提示：Telemetry 订阅（subscription）需绑定 Sensor Group；"
                "请确认同批命令中已定义对应 sensor-group。"
            )
        if has_subscription and not has_grpc:
            warnings.append(
                "规则提示：Telemetry Dial-out 模式依赖 gRPC 服务（grpc enable）；"
                "请确认已使能 gRPC。"
            )
        if re.search(r"\bsflow\b", joined) and not re.search(r"\bsflow\s+agent\s+ip\b", joined):
            warnings.append(
                "规则提示：sFlow 需先配置 sflow agent ip <本机地址> 和 sflow collector；"
                "请确认采集器地址已配置。"
            )

    # ── 纯查询类命令：仅返回设备元数据提示 ──────────────────────────────
    if stripped and all(
        s.lower().startswith(("display", "show")) for s in stripped
    ):
        meta: list[str] = []
        if settings.device_series:
            meta.append(
                f"设备型号提示：目标系列 {settings.device_series}，display 输出格式可能因机型略有差异。"
            )
        if settings.comware_version_hint:
            meta.append(f"系统版本：Comware {settings.comware_version_hint}。")
        return meta

    if intent not in ("general_help", "unknown", "query_status"):
        _append_device_meta(warnings)

    return warnings
