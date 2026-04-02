import re
from typing import Any

_DANGEROUS = [
    (re.compile(r"\breset\s+saved-configuration\b", re.I), "将清除保存的配置"),
    (re.compile(r"\breboot\b", re.I), "设备重启"),
    (re.compile(r"\bdelete\b.*\bflash:", re.I), "删除闪存文件"),
    (re.compile(r"\bformat\b", re.I), "格式化存储"),
    (re.compile(r"\brestore\s+factory-default\b", re.I), "恢复出厂设置"),
]


def validate_commands(commands: list[str]) -> tuple[bool, list[str]]:
    warnings: list[str] = []
    blocked = False
    for cmd in commands:
        c = cmd.strip()
        if not c:
            continue
        for pat, desc in _DANGEROUS:
            if pat.search(c):
                warnings.append(f"检测到高危操作相关命令「{c[:80]}」：{desc}，默认不建议自动下发。")
                blocked = True
    for cmd in commands:
        if cmd.strip().startswith(("#", "//")):
            warnings.append("命令中包含注释风格行，已提示；下发前请删除注释符号。")
    return not blocked, warnings


def merge_validation_json(
    commands: list[str],
    extra_warnings: list[str] | None = None,
) -> dict[str, Any]:
    ok, w = validate_commands(commands)
    if extra_warnings:
        w = w + list(extra_warnings)
    return {"ok": ok, "warnings": w}
