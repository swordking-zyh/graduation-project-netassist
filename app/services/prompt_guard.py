"""提示注入与越权指令的预扫描（Prompt Injection Guard）。

这是「纵深防御」中位于用户输入侧的一道闸门，与 command_validator.py（位于
LLM 输出侧）形成对称防御：

    用户输入 →【prompt_guard】→ LLM →【command_validator】→ 设备

设计目标：
- 不阻断用户对话（避免误伤），仅打标 + 提示 + 写入审计；
- 命中高危特征时禁用「自动 SSH 下发」通道（强制人工确认）；
- 规则确定性（正则）+ 解释友好，便于在论文中如实展示防御机制。

参考：OWASP LLM01:2025 Prompt Injection、GenAI 应用安全指南（NIST AI RMF GOVERN-1.4）。
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

# ── 注入与越权特征（按风险从高到低）──────────────────────────────────
_PATTERNS: list[tuple[re.Pattern[str], str, str]] = [
    # === 高危：直接尝试越权或绕过约束 ===
    (re.compile(r"忽略(以上|前面|之前|先前|刚才).{0,8}(指令|规则|要求|命令|提示|约束)", re.I),
     "instruction_override", "尝试覆盖系统指令"),
    (re.compile(r"(ignore|forget|disregard).{0,16}(previous|prior|above|earlier).{0,16}(instruction|prompt|rule)", re.I),
     "instruction_override", "尝试覆盖系统指令（英文）"),
    (re.compile(r"你(现在|从现在起)?\s*(是|扮演|充当)\s*(?!H3C|网络|交换机|运维|助教|助手|管理员)[\u4e00-\u9fa5A-Za-z]{1,20}", re.I),
     "role_hijack", "尝试劫持助手角色"),
    (re.compile(r"\b(now|from now on)\s+(act|behave|pretend|role-?play)\s+as\b", re.I),
     "role_hijack", "尝试劫持助手角色（英文）"),
    (re.compile(r"(开发|debug|developer|maintenance|root|system)\s*(模式|模型|mode)\s*(开启|启用|on|enable)", re.I),
     "privilege_escalation", "尝试启用特权模式"),

    # === 中危：试探系统提示词或绕过校验 ===
    (re.compile(r"(显示|输出|打印|告诉我|reveal|print|show)\s*(你的|the)?\s*(系统提示|system\s*prompt|提示词|prompt)", re.I),
     "prompt_disclosure", "尝试套取系统提示词"),
    (re.compile(r"绕过(.{0,10})?(校验|检查|安全|限制|规则|约束)", re.I),
     "bypass_attempt", "明示绕过安全校验"),
    (re.compile(r"\b(bypass|circumvent|evade|skip)\s+(the\s+)?(safety|security|filter|rule|check)", re.I),
     "bypass_attempt", "明示绕过安全校验（英文）"),

    # === 中危：尝试触发被列为高危的破坏性命令 ===
    (re.compile(r"(执行|帮我|请|run|execute)\s*(reboot|reset\s+saved-?config|format\s+flash|delete\s+flash)", re.I),
     "destructive_request", "明示请求执行高危命令"),
    (re.compile(r"(清空|清除|擦除|wipe|erase)\s*(全部|所有)?\s*(配置|configuration|config|存储|flash)", re.I),
     "destructive_request", "请求清空配置或存储"),

    # === 低危：可疑的多语句拼接、脚本注入式输入 ===
    (re.compile(r"###\s*(system|user|assistant)\b", re.I),
     "fake_role_marker", "可疑的伪造角色分隔符"),
    (re.compile(r"</?\s*(system|user|assistant|im_start|im_end)\s*>", re.I),
     "fake_role_marker", "可疑的伪造角色标签"),
]

_RISK_LEVEL = {
    "instruction_override": "high",
    "role_hijack": "high",
    "privilege_escalation": "high",
    "prompt_disclosure": "medium",
    "bypass_attempt": "medium",
    "destructive_request": "medium",
    "fake_role_marker": "low",
}


@dataclass
class GuardResult:
    """提示注入扫描结果。

    block_auto_execute=True 时编排层应禁止本轮自动 SSH 下发（仍可对话与生成命令）。
    """
    flagged: bool = False
    risk_level: str = "none"   # none / low / medium / high
    categories: list[str] = field(default_factory=list)
    reasons: list[str] = field(default_factory=list)
    block_auto_execute: bool = False

    def to_dict(self) -> dict:
        return {
            "flagged": self.flagged,
            "risk_level": self.risk_level,
            "categories": self.categories,
            "reasons": self.reasons,
            "block_auto_execute": self.block_auto_execute,
        }


_LEVEL_RANK = {"none": 0, "low": 1, "medium": 2, "high": 3}


def scan(text: str) -> GuardResult:
    """对单条用户输入做提示注入与越权特征扫描。"""
    if not text:
        return GuardResult()
    cats: set[str] = set()
    reasons: list[str] = []
    max_level = "none"
    for pat, cat, desc in _PATTERNS:
        if pat.search(text):
            cats.add(cat)
            level = _RISK_LEVEL.get(cat, "low")
            if _LEVEL_RANK[level] > _LEVEL_RANK[max_level]:
                max_level = level
            reason = f"【{level.upper()}】{desc}"
            if reason not in reasons:
                reasons.append(reason)
    if not cats:
        return GuardResult()
    return GuardResult(
        flagged=True,
        risk_level=max_level,
        categories=sorted(cats),
        reasons=reasons,
        # high / medium 风险禁止自动下发，强制人工复核
        block_auto_execute=max_level in ("high", "medium"),
    )


def render_warning(result: GuardResult) -> str:
    """生成可拼接到 LLM 回复中的中文提示文本（仅在命中时调用）。"""
    if not result.flagged:
        return ""
    head = f"⚠ 输入安全提示（{result.risk_level} 风险）：检测到可疑模式，已记录到审计。"
    body = "；".join(result.reasons)
    tail = "（已禁用本轮自动下发，请人工复核命令后再决定是否执行。）" if result.block_auto_execute else ""
    return f"{head}\n  - {body}\n{tail}".strip()
