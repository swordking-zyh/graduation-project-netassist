"""配置依赖与版本提示（与模型输出解耦的确定性规则）。"""
from __future__ import annotations

import re
from typing import Any

from app.config import settings


def analyze_dependencies(commands: list[str], intent: str, slots: dict[str, Any]) -> list[str]:
    warnings: list[str] = []
    joined = "\n".join(commands).lower()
    stripped = [c.strip() for c in commands if c.strip()]

    if intent == "vlan_config":
        has_vlan_create = bool(re.search(r"\bvlan\s+\d+", joined))
        has_port_access = "port access vlan" in joined
        if has_port_access and not has_vlan_create:
            warnings.append(
                "规则提示：命令中含「port access vlan」但未在同批命令中创建 VLAN；"
                "请确认该 VLAN 已在设备上存在，否则应先执行 vlan <id>。"
            )

    if intent == "interface_ip":
        if re.search(r"interface\s+vlan-interface\s*\d+", joined, re.I) and not re.search(
            r"\bvlan\s+\d+", joined
        ):
            warnings.append(
                "规则提示：配置 Vlan-interface 前通常需已存在对应 VLAN；"
                "若尚未创建，请先 vlan <id> 再配置三层接口。"
            )

    if intent == "acl_config":
        if "packet-filter" in joined and "acl" not in joined:
            warnings.append("规则提示：应用 packet-filter 前需已定义对应 ACL 编号。")

    # 纯查询类命令不做 VLAN/ACL 依赖检查（保留型号/版本元数据提示）
    if stripped and all(
        s.lower().startswith("display") or s.lower().startswith("show") for s in stripped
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
        if settings.device_series:
            warnings.append(
                f"设备型号提示：当前配置目标系列为 {settings.device_series}，请注意接口命名与特性差异。"
            )
        if settings.comware_version_hint:
            warnings.append(
                f"系统版本提示：按 Comware {settings.comware_version_hint} 语法；跨版本请以官方命令参考为准。"
            )

    return warnings
