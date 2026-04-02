"""设备回显解析 + 失败时 LLM 诊断（闭环）。"""
from __future__ import annotations

import json
import re
from typing import Any

from app.services.llm_client import chat_completion, parse_json_object


_FAIL_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"Unrecognized\s+command", re.I), "未识别命令"),
    (re.compile(r"Wrong\s+parameter", re.I), "参数错误"),
    (re.compile(r"Incomplete\s+command", re.I), "命令不完整"),
    (re.compile(r"Invalid", re.I), "非法输入"),
    (re.compile(r"%\s*\^+", re.M), "CLI 错误标记 ^"),
    (re.compile(r"\bFailed\b", re.I), "Failed"),
    (re.compile(r"失败"), "失败"),
    (re.compile(r"Error\s*:", re.I), "Error:"),
    (re.compile(r"cannot|can't", re.I), "无法执行"),
]


def analyze_comware_output(output: str, commands: list[str]) -> tuple[str, list[str]]:
    """
    返回 (verification_status, reasons)
    verification_status: success | failure | unknown
    """
    text = output or ""
    reasons: list[str] = []
    for pat, name in _FAIL_PATTERNS:
        if pat.search(text):
            reasons.append(name)

    if reasons:
        return "failure", reasons

    stripped = [c.strip() for c in commands if c.strip()]
    if stripped and all(
        s.lower().startswith("display") or s.lower().startswith("show") for s in stripped
    ):
        return "success", ["仅查询类命令，未检测到错误回显"]

    if len(text.strip()) < 8 and stripped:
        return "unknown", ["回显过短，无法可靠判定"]

    # 配置类常见：无 Wrong 即暂认为成功（弱判定，论文中可说明局限）
    if any(k in text for k in ("[Y/N]", "[y/n]", "Confirm", "确认")):
        return "unknown", ["回显含交互确认提示，自动化场景可能未完整执行"]

    return "success", ["未匹配已知错误模式，按弱判定视为成功"]


async def diagnose_failure(
    commands: list[str],
    output: str,
    intent: str,
    slots: dict[str, Any],
) -> str:
    payload = json.dumps(
        {
            "intent": intent,
            "slots": slots,
            "commands": commands,
            "device_output_excerpt": (output or "")[:6000],
        },
        ensure_ascii=False,
    )
    system = (
        "你是 H3C Comware 运维专家。根据失败的设备回显，用简体中文给出："
        "1) 失败原因简述 2) 建议的修正命令或操作步骤（JSON 数组字符串）3) 建议的验证 display 命令。"
        "只输出 JSON：{\"summary\":\"\",\"fix_commands\":[\"\"],\"verify_commands\":[\"\"]}"
    )
    try:
        raw = await chat_completion(
            [{"role": "system", "content": system}, {"role": "user", "content": payload}],
            temperature=0.2,
        )
        data = parse_json_object(raw)
        summ = str(data.get("summary", ""))
        fixes = data.get("fix_commands") if isinstance(data.get("fix_commands"), list) else []
        ver = data.get("verify_commands") if isinstance(data.get("verify_commands"), list) else []
        parts = [summ] if summ else []
        if fixes:
            parts.append("建议修正命令：\n" + "\n".join(f"  {x}" for x in fixes if str(x).strip()))
        if ver:
            parts.append("建议验证：\n" + "\n".join(f"  {x}" for x in ver if str(x).strip()))
        return "\n\n".join(parts) if parts else raw[:2000]
    except Exception as e:
        return f"（诊断模块调用失败: {e}）"
