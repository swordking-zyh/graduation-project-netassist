"""设备回显解析 + 失败时 LLM 诊断（闭环）。"""
from __future__ import annotations

import json
import re
from typing import Any

from app.config import settings
from app.services.llm_client import chat_completion, parse_json_object


# ── 失败模式：命中任意一条即判定 failure ─────────────────────────────────
_FAIL_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"Unrecognized\s+command", re.I), "未识别命令"),
    (re.compile(r"Wrong\s+parameter", re.I), "参数错误"),
    (re.compile(r"Incomplete\s+command", re.I), "命令不完整"),
    (re.compile(r"Ambiguous\s+command", re.I), "命令歧义"),
    (re.compile(r"Invalid\s+(parameter|input|command)", re.I), "非法输入"),
    (re.compile(r"%\s*\^+", re.M), "CLI 错误标记 ^"),
    (re.compile(r"(?:^|%\s*)\bFailed\b", re.I | re.M), "操作失败"),
    (re.compile(r"(?:配置|执行|操作|命令)失败"), "执行失败"),
    (re.compile(r"Error\s*:", re.I), "Error 错误"),
    (re.compile(r"Permission\s+denied", re.I), "权限拒绝"),
    (re.compile(r"Authentication\s+failed", re.I), "认证失败"),
    (re.compile(r"cannot\s+be\s+(used|configured)", re.I), "无法执行配置"),
]

# ── 成功置信度加分项（每命中一条 +1 分，>= 2 判定 high confidence） ─────
_SUCCESS_SIGNALS: list[re.Pattern[str]] = [
    re.compile(r"\[H3C[^\]]*\]", re.I),          # 命令提示符更新（进入视图）
    re.compile(r"^\s*\d+\s+[\w/:.]+", re.M),      # display 命令的表格输出行
    re.compile(r"GigabitEthernet|Ten-GigabitEthernet|Vlan-interface", re.I),
    re.compile(r"inet\s+addr:|IP\s+Address\s*:", re.I),
    re.compile(r"VLAN\s+ID\s*:\s*\d+", re.I),
    re.compile(r"Routing\s+Table|Route\s+Entry", re.I),
]


def analyze_comware_output(output: str, commands: list[str]) -> tuple[str, list[str]]:
    """
    返回 (verification_status, reasons)
    verification_status: success | failure | unknown

    判定逻辑（已收紧，避免「无信号 → success」的弱判定）：
    1. 命中任意失败模式 → failure
    2. 纯查询命令且无失败模式 → success
    3. 回显过短 → unknown
    4. 含交互式确认提示 → unknown
    5. 成功信号打分：
       - score ≥ 2  → success（高置信度）
       - score == 1 → success（含命令视图前缀或 H3C 提示符等弱信号）
       - score == 0 → **unknown**（保守判定：无证据不能视为成功）
    """
    text = output or ""
    reasons: list[str] = []

    for pat, name in _FAIL_PATTERNS:
        if pat.search(text):
            reasons.append(name)
    if reasons:
        return "failure", reasons

    stripped = [c.strip() for c in commands if c.strip()]

    # 交互/分页提示先于"纯查询命令"判定，避免 display 大输出被切片误判
    if any(k in text for k in ("[Y/N]", "[y/n]", "Confirm", "确认", "---- More ----")):
        return "unknown", ["回显含交互提示（确认/分页），自动化场景可能未完整执行"]

    # 纯查询类
    if stripped and all(s.lower().startswith(("display", "show", "ping", "tracert")) for s in stripped):
        return "success", ["仅查询/诊断类命令，未检测到错误回显"]

    if len(text.strip()) < 8 and stripped:
        return "unknown", ["回显过短（少于 8 字符），无法可靠判定执行结果"]

    score = sum(1 for pat in _SUCCESS_SIGNALS if pat.search(text))
    if score >= 2:
        return "success", [f"回显命中 {score} 项成功特征，置信度较高"]
    if score == 1:
        return "success", ["回显命中 1 项成功特征，置信度中等（建议结合 display 命令复查）"]

    # 命令视图前缀作为最低保底信号（如 [H3C-vlan10]、[H3C-GigabitEthernet1/0/1]）
    if re.search(r"\[H3C[^\]]*\]", text):
        return "success", ["回显含命令视图前缀，弱信号成功（建议人工复查）"]

    return "unknown", ["回显既无错误也无成功特征信号，无法判定（请人工核对或 display 复查）"]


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


async def build_execution_analysis_report(
    commands: list[str],
    output: str,
    intent: str,
    slots: dict[str, Any],
    verification_status: str,
    verification_reasons: list[str],
    diagnosis: str | None,
    ssh_transport_error: str | None,
) -> str:
    """基于回显与判定生成 Markdown 风格分析报告（成功/失败/连接失败均适用）。"""
    if not settings.llm_api_key:
        lines = [
            "## 执行概要",
            f"- 判定状态: {verification_status}",
            f"- 规则依据: {'; '.join(verification_reasons) if verification_reasons else '无'}",
        ]
        if ssh_transport_error:
            lines.append(f"- 连接错误: {ssh_transport_error}")
        lines.extend(["", "## 原始回显（摘录）", "```", (output or "")[:2500], "```"])
        if diagnosis:
            lines.extend(["", "## 失败诊断（摘要）", diagnosis[:2000]])
        return "\n".join(lines)

    payload = json.dumps(
        {
            "intent": intent,
            "slots": slots,
            "commands_executed": commands,
            "raw_output": (output or "")[:8000],
            "verification_status": verification_status,
            "verification_reasons": verification_reasons,
            "failure_diagnosis": diagnosis or "",
            "ssh_transport_error": ssh_transport_error or "",
        },
        ensure_ascii=False,
    )
    system = (
        "你是 H3C Comware 网络运维分析助手。根据一次远程命令执行结果，用简体中文输出一份结构化分析报告。"
        "必须使用 Markdown，且包含以下二级标题（按顺序）：\n"
        "## 执行概要\n## 命令与回显要点\n## 规则判定说明\n## 结论与后续建议\n\n"
        "要求：\n"
        "- 基于 raw_output 与 verification 信息归纳，不要编造输出中不存在的具体参数值。\n"
        "- 若 ssh_transport_error 非空，在概要中说明为连接/会话层失败，并给出排查方向。\n"
        "- 若 verification_status 为 failure，结合 failure_diagnosis 说明风险与修正方向。\n"
        "- 若为 success，说明可做的 display 复查建议（若输出中已有可引用）。\n"
        "- 全文控制在 800 字以内，条理清晰。"
    )
    try:
        text = await chat_completion(
            [{"role": "system", "content": system}, {"role": "user", "content": payload}],
            temperature=0.2,
        )
        return text.strip()
    except Exception as e:
        return f"（分析报告生成失败: {e}）\n\n```\n{(output or '')[:2000]}\n```"
