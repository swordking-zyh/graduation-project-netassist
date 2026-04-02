import asyncio
import json
from typing import Any

from app.config import settings
from app.services import audit_log, command_validator
from app.services.dialogue import combined_turn, synthesize_commands, understand_turn
from app.services.knowledge_graph import intent_topology_hint
from app.services.llm_client import chat_completion
from app.services.rag_service import retrieve
from app.services.rule_engine import analyze_dependencies
from app.services.session_store import get_session


async def _answer_general(user_message: str, rag_text: str) -> str:
    system = (
        "你是 H3C 交换机与网络运维方向的助教，用简体中文简洁回答。"
        "若提供了文档摘录，请优先依据摘录；否则说明为通用知识并建议查阅官方手册。"
    )
    user = f"用户问题：{user_message}\n\n参考摘录：\n{rag_text or '（无）'}"
    return await chat_completion(
        [{"role": "system", "content": system}, {"role": "user", "content": user}],
        temperature=0.3,
    )


def _build_config_reply(
    cmds: list[str],
    expl: str,
    verify: list[str],
    kg_hint: str,
    docs: list,
    warnings: list[str],
    ok: bool,
) -> str:
    parts = []
    if expl:
        parts.append(expl)
    if cmds:
        parts.append("建议配置命令（请在模拟器或实验环境核对后执行）：\n" + "\n".join(f"  {c}" for c in cmds))
    else:
        parts.append("当前未生成可执行命令，请补充参数或更换描述。")
    if kg_hint:
        parts.append(kg_hint)
    if not docs:
        parts.append("提示：当前向量库为空或未命中片段，请先运行 `python scripts/ingest_knowledge.py` 入库后再试，生成质量会更稳定。")
    if verify:
        parts.append("建议验证命令：\n" + "\n".join(f"  {v}" for v in verify if str(v).strip()))
    if warnings:
        parts.append("校验与规则提示：\n" + "\n".join(f"  - {w}" for w in warnings))
    if not ok:
        parts.append("（存在高危相关提示：自动下发接口将拒绝执行，仅展示。）")
    return "\n\n".join(parts)


async def run_chat_turn(session_id: str, user_message: str) -> dict[str, Any]:
    state = get_session(session_id)
    state.history.append({"role": "user", "content": user_message})

    if settings.llm_fast_mode:
        qtext = user_message + "\n" + json.dumps(state.slots, ensure_ascii=False)
        docs, labels = await asyncio.to_thread(retrieve, qtext)
        rag_text = "\n\n---\n\n".join(docs) if docs else ""
        state.last_rag_snippets = labels

        c = await combined_turn(user_message, state, rag_text)
        intent = c["intent"]
        state.last_intent = intent
        state.slots.update(c["slots"])

        if c["needs_clarification"]:
            q = c["clarification_question"] or "请补充更具体的设备、接口编号或 VLAN 等信息。"
            state.history.append({"role": "assistant", "content": q})
            result = {
                "session_id": session_id,
                "reply": q,
                "intent": intent,
                "slots": dict(state.slots),
                "needs_clarification": True,
                "generated_commands": None,
                "validation_warnings": None,
                "rag_sources": None,
            }
            await asyncio.to_thread(
                audit_log.log_chat_turn,
                session_id,
                user_message,
                q,
                intent,
                dict(state.slots),
                None,
                None,
                True,
            )
            return result

        if intent in ("general_help", "unknown", "query_status"):
            text = (c.get("reply_text") or "").strip() or c.get("explanation", "") or "（请换种方式描述问题）"
            state.history.append({"role": "assistant", "content": text})
            result = {
                "session_id": session_id,
                "reply": text,
                "intent": intent,
                "slots": dict(state.slots),
                "needs_clarification": False,
                "generated_commands": None,
                "validation_warnings": None,
                "rag_sources": labels or None,
            }
            await asyncio.to_thread(
                audit_log.log_chat_turn,
                session_id,
                user_message,
                text,
                intent,
                dict(state.slots),
                None,
                labels or [],
                False,
            )
            return result

        cmds = c["commands"]
        expl = c.get("explanation", "")
        verify = c.get("verify_suggestions") or []
        kg_hint = intent_topology_hint(intent)
        ok, val_warnings = command_validator.validate_commands(cmds)
        rule_warnings = analyze_dependencies(cmds, intent, dict(state.slots))
        warnings = list(val_warnings) + list(rule_warnings)
        state.pending_commands = list(cmds)

        reply = _build_config_reply(cmds, expl, verify, kg_hint, docs, warnings, ok)
        state.history.append({"role": "assistant", "content": reply})

        result = {
            "session_id": session_id,
            "reply": reply,
            "intent": intent,
            "slots": dict(state.slots),
            "needs_clarification": False,
            "generated_commands": cmds or None,
            "validation_warnings": warnings or None,
            "rag_sources": labels or None,
        }
        await asyncio.to_thread(
            audit_log.log_chat_turn,
            session_id,
            user_message,
            reply,
            intent,
            dict(state.slots),
            cmds or [],
            labels or [],
            False,
        )
        return result

    u = await understand_turn(user_message, state)
    intent = u["intent"]
    slots = u["slots"]
    state.last_intent = intent
    state.slots.update(slots)

    if u["needs_clarification"]:
        q = u["clarification_question"] or "请补充更具体的设备、接口编号或 VLAN 等信息。"
        state.history.append({"role": "assistant", "content": q})
        result = {
            "session_id": session_id,
            "reply": q,
            "intent": intent,
            "slots": dict(state.slots),
            "needs_clarification": True,
            "generated_commands": None,
            "validation_warnings": None,
            "rag_sources": None,
        }
        await asyncio.to_thread(
            audit_log.log_chat_turn,
            session_id,
            user_message,
            q,
            intent,
            dict(state.slots),
            None,
            None,
            True,
        )
        return result

    q_ret = user_message + "\n" + json.dumps(slots, ensure_ascii=False)
    docs, labels = await asyncio.to_thread(retrieve, q_ret)
    rag_text = "\n\n---\n\n".join(docs) if docs else ""
    state.last_rag_snippets = labels
    kg_hint = intent_topology_hint(intent)

    if intent in ("general_help", "unknown", "query_status"):
        text = await _answer_general(user_message, rag_text)
        state.history.append({"role": "assistant", "content": text})
        result = {
            "session_id": session_id,
            "reply": text,
            "intent": intent,
            "slots": dict(state.slots),
            "needs_clarification": False,
            "generated_commands": None,
            "validation_warnings": None,
            "rag_sources": labels or None,
        }
        await asyncio.to_thread(
            audit_log.log_chat_turn,
            session_id,
            user_message,
            text,
            intent,
            dict(state.slots),
            None,
            labels or [],
            False,
        )
        return result

    syn = await synthesize_commands(intent, dict(state.slots), rag_text, topology_hint=kg_hint)
    cmds = syn["commands"]
    expl = syn.get("explanation", "")
    verify = syn.get("verify_suggestions") or []
    ok, val_warnings = command_validator.validate_commands(cmds)
    rule_warnings = analyze_dependencies(cmds, intent, dict(state.slots))
    warnings = list(val_warnings) + list(rule_warnings)
    state.pending_commands = list(cmds)

    reply = _build_config_reply(cmds, expl, verify, kg_hint, docs, warnings, ok)
    state.history.append({"role": "assistant", "content": reply})

    result = {
        "session_id": session_id,
        "reply": reply,
        "intent": intent,
        "slots": dict(state.slots),
        "needs_clarification": False,
        "generated_commands": cmds or None,
        "validation_warnings": warnings or None,
        "rag_sources": labels or None,
    }
    await asyncio.to_thread(
        audit_log.log_chat_turn,
        session_id,
        user_message,
        reply,
        intent,
        dict(state.slots),
        cmds or [],
        labels or [],
        False,
    )
    return result
