import re
from typing import Any

# 硬阻断：命中任意一条则禁止自动下发
_DANGEROUS_BLOCK = [
    (re.compile(r"\breset\s+saved-configuration\b", re.I), "将清除保存的配置"),
    (re.compile(r"\breboot\b", re.I), "设备重启"),
    (re.compile(r"\bdelete\b.*\bflash:", re.I), "删除闪存文件"),
    (re.compile(r"\bformat\b", re.I), "格式化存储"),
    (re.compile(r"\brestore\s+factory-default\b", re.I), "恢复出厂设置"),
    (re.compile(r"\bundo\s+ip\s+route-static\b", re.I), "删除静态路由（可能影响网络可达性）"),
    (re.compile(r"\bundo\s+vlan\s+\d+\b", re.I), "删除 VLAN（可能导致相关端口流量中断）"),
    (re.compile(r"\bundo\s+acl\b", re.I), "删除 ACL（可能导致策略失效）"),
]

# 软警告：提示风险，不阻断下发
_DANGEROUS_WARN = [
    (re.compile(r"\bundo\b", re.I), "含 undo 操作，将删除或还原配置，请确认目标范围"),
    (re.compile(r"\bshutdown\b", re.I), "含 shutdown，将关闭接口，请确认接口名称无误"),
    (re.compile(r"\bno\s+service\b", re.I), "禁用服务，请谨慎操作"),
]


def validate_commands(commands: list[str]) -> tuple[bool, list[str]]:
    warnings: list[str] = []
    blocked = False
    seen_warn: set[str] = set()

    for cmd in commands:
        c = cmd.strip()
        if not c:
            continue
        # 硬阻断检查
        for pat, desc in _DANGEROUS_BLOCK:
            if pat.search(c):
                warnings.append(f"【高危阻断】命令「{c[:80]}」：{desc}，自动下发已拒绝。")
                blocked = True
        # 软警告（去重）
        if not blocked:
            for pat, desc in _DANGEROUS_WARN:
                if pat.search(c) and desc not in seen_warn:
                    warnings.append(f"【安全提示】{desc}，请人工复核后再下发。")
                    seen_warn.add(desc)
        # 注释行检测
        if c.startswith(("#", "//")):
            warnings.append("命令中包含注释风格行（以 # 或 // 开头），下发前请删除。")

    return not blocked, warnings


def merge_validation_json(
    commands: list[str],
    extra_warnings: list[str] | None = None,
) -> dict[str, Any]:
    ok, w = validate_commands(commands)
    if extra_warnings:
        w = w + list(extra_warnings)
    return {"ok": ok, "warnings": w}
