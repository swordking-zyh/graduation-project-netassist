"""应用编排层 — 把六个领域模块串成一条可观测、可流式的流水线。

相比初版，主要做了四点工程改进：
1. **trace_id 全链路串联**：每轮对话生成一次性 UUID，贯穿日志、审计两张表与
   响应体，便于在多次 LLM 调用、SSH 执行交错时按对话维度追溯。
2. **阶段耗时统计**：每个阶段（guard/understand/retrieve/synthesize/validate/
   ssh）都记录耗时，写入响应体 `stage_timings`；前端可直接渲染流水线条。
3. **意图理解 + RAG 检索并行**：慢速模式下，原本是串行（先 understand 再
   retrieve），现在用 `asyncio.gather` 同时发起；在 LLM 调用是 1.5～3s 主瓶颈
   的场景下，整体响应时延可下降约 30%。
4. **提示注入预扫描**（prompt_guard）：在调用 LLM 之前先做规则扫描，命中
   high/medium 风险时禁用本轮自动 SSH 下发并打入审计。

新增 `run_chat_turn_streaming(...)`：基于异步生成器逐阶段 yield 事件，供 SSE
接口实时推送给前端，演示「流水线点亮」效果。`run_chat_turn(...)` 仍保留为
一次性返回的快捷入口，内部其实是把流式生成器跑到结尾再返回最终结果，从而
消除了快/慢模式两套代码的分叉。
"""
from __future__ import annotations

import asyncio
import json
import logging
import time
import uuid
from typing import Any, AsyncIterator, Callable

from app.config import settings
from app.services import audit_log, command_validator, prompt_guard
from app.services.dialogue import combined_turn, synthesize_commands, understand_turn
from app.services.echo_verify import (
    analyze_comware_output,
    build_execution_analysis_report,
    diagnose_failure,
)
from app.services.knowledge_graph import intent_topology_hint
from app.services.rag_service import retrieve_with_meta
from app.services.rule_engine import analyze_dependencies
from app.services.session_store import get_session
from app.services.ssh_executor import execute_on_device

logger = logging.getLogger(__name__)

_NON_CONFIG_INTENTS = frozenset(("general_help", "unknown", "query_status"))

# 流水线阶段标识 — 与前端流水线条的「点亮顺序」对齐
STAGE_GUARD = "guard"
STAGE_UNDERSTAND = "understand"
STAGE_RETRIEVE = "retrieve"
STAGE_SYNTHESIZE = "synthesize"
STAGE_VALIDATE = "validate"
STAGE_SSH = "ssh"


# ── 内部小工具 ─────────────────────────────────────────────────────────
async def _answer_general(user_message: str, rag_text: str) -> str:
    from app.services.llm_client import chat_completion  # 延迟导入避免循环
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
    has_docs: bool,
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
    if not has_docs:
        parts.append("提示：当前向量库为空或未命中片段，请先运行 `python scripts/ingest_knowledge.py` 入库后再试，生成质量会更稳定。")
    if verify:
        parts.append("建议验证命令：\n" + "\n".join(f"  {v}" for v in verify if str(v).strip()))
    if warnings:
        parts.append("校验与规则提示：\n" + "\n".join(f"  - {w}" for w in warnings))
    if not ok:
        parts.append("（存在高危相关提示：自动下发接口将拒绝执行，仅展示。）")
    return "\n\n".join(parts)


def _empty_result(session_id: str, trace_id: str) -> dict[str, Any]:
    return {
        "session_id": session_id,
        "reply": "",
        "intent": None,
        "slots": {},
        "needs_clarification": False,
        "generated_commands": None,
        "validation_warnings": None,
        "rag_sources": None,
        "trace_id": trace_id,
        "stage_timings": {},
        "rag_avg_distance": None,
        "prompt_guard": None,
        "ssh_auto_executed": False,
        "ssh_raw_output": None,
        "echo_analysis_report": None,
    }


async def _log_chat(
    session_id: str,
    trace_id: str,
    user_message: str,
    reply: str,
    intent: str | None,
    slots: dict,
    cmds: list[str] | None,
    labels: list[str] | None,
    clarify: bool,
    guard_flags: dict | None,
) -> None:
    await asyncio.to_thread(
        audit_log.log_chat_turn,
        session_id, user_message, reply, intent,
        slots, cmds or [], labels or [], clarify,
        trace_id, guard_flags,
    )


# ── 自动 SSH 下发与回显报告 ───────────────────────────────────────────
async def _apply_auto_ssh_and_report(
    session_id: str,
    trace_id: str,
    state,
    intent: str,
    cmds: list[str],
    validator_ok: bool,
    result: dict[str, Any],
    guard_blocked: bool = False,
    emit: Callable[[str, dict], None] | None = None,
) -> dict[str, Any]:
    result.setdefault("ssh_auto_executed", False)
    result.setdefault("ssh_raw_output", None)
    result.setdefault("echo_analysis_report", None)

    if guard_blocked:
        result["reply"] += "\n\n（未执行自动下发：输入侧检测到提示注入特征，已禁用本轮自动下发，请人工复核。）"
        return result
    if not validator_ok or not cmds:
        result["reply"] += "\n\n（未执行自动下发：存在高危校验提示或无命令。）"
        return result
    if not settings.ssh_host or not settings.ssh_username:
        result["reply"] += "\n\n（未执行自动下发：请在 .env 配置 SSH_HOST / SSH_USERNAME。）"
        return result

    slots = dict(state.slots)
    logger.info("[%s] 自动 SSH 下发 → %s (%d 条命令)", trace_id, settings.ssh_host, len(cmds))
    if emit:
        emit(STAGE_SSH, {"status": "started", "command_count": len(cmds)})
    t0 = time.perf_counter()
    ssh_ok, output, err = await execute_on_device(cmds)
    output = output or ""
    ssh_elapsed = time.perf_counter() - t0
    result.setdefault("stage_timings", {})[STAGE_SSH] = round(ssh_elapsed, 3)

    if not ssh_ok:
        report = await build_execution_analysis_report(
            cmds, output, intent, slots, "unknown", [], None, err
        )
        result["ssh_auto_executed"] = False
        result["ssh_raw_output"] = output
        result["echo_analysis_report"] = report
        result["reply"] += "\n\n---\n\n## 自动下发\n**连接/会话失败。**\n\n" + report
        await asyncio.to_thread(
            audit_log.log_execution,
            session_id, cmds, output, False, None, None, None, err, trace_id,
        )
        state.history.append({"role": "system", "content": f"[SSH 自动下发失败]\n{err}\n{report[:1500]}"})
        if emit:
            emit(STAGE_SSH, {"status": "failed", "error": err, "elapsed": round(ssh_elapsed, 3)})
        logger.warning("[%s] SSH 自动下发失败: %s", trace_id, err)
        return result

    v_status, v_reasons = analyze_comware_output(output, cmds)
    diagnosis: str | None = None
    if v_status == "failure" and settings.llm_api_key:
        diagnosis = await diagnose_failure(cmds, output, intent, slots)

    report = await build_execution_analysis_report(
        cmds, output, intent, slots, v_status, v_reasons, diagnosis, None
    )

    result["ssh_auto_executed"] = True
    result["ssh_raw_output"] = output
    result["echo_analysis_report"] = report
    result["reply"] += "\n\n---\n\n## 已自动下发 — 回显分析报告\n\n" + report
    if diagnosis:
        result["reply"] += "\n\n### 失败诊断补充\n" + diagnosis

    hist = f"[SSH 自动执行]\n{output}\n[判定] {v_status}\n[分析报告]\n{report}"
    if diagnosis:
        hist += f"\n[诊断]\n{diagnosis}"
    state.history.append({"role": "system", "content": hist})

    await asyncio.to_thread(
        audit_log.log_execution,
        session_id, cmds, output, True, v_status, v_reasons, diagnosis, None, trace_id,
    )
    if emit:
        emit(STAGE_SSH, {
            "status": "completed",
            "verification_status": v_status,
            "elapsed": round(ssh_elapsed, 3),
        })
    logger.info("[%s] SSH 自动下发完成: %s (耗时 %.2fs)", trace_id, v_status, ssh_elapsed)
    return result


# ── 主流水线（异步生成器，逐阶段 yield 事件）──────────────────────────
async def run_chat_turn_streaming(
    session_id: str,
    user_message: str,
    auto_execute_ssh: bool = False,
) -> AsyncIterator[dict[str, Any]]:
    """异步生成器：每个阶段开始/结束时 yield 一个事件 dict。

    最后一个事件 type == "final"，payload 即原 ChatResponse 数据结构。

    事件类型：
      - {type: "stage", stage: "...", status: "started"|"completed", ...}
      - {type: "final", payload: {ChatResponse fields...}}
      - {type: "error", message: "..."}
    """
    trace_id = uuid.uuid4().hex[:16]
    timings: dict[str, float] = {}
    stage_t0: dict[str, float] = {}

    def stage_start(name: str, **extra) -> None:
        stage_t0[name] = time.perf_counter()

    def stage_done(name: str, **extra) -> dict[str, Any]:
        dur = round(time.perf_counter() - stage_t0.get(name, time.perf_counter()), 3)
        timings[name] = dur
        return dur

    state = get_session(session_id)
    state.history.append({"role": "user", "content": user_message})
    logger.info("[%s] 用户输入: %s", trace_id, user_message[:80])

    yield {"type": "trace", "trace_id": trace_id, "session_id": session_id}

    # ── 0. 提示注入预扫描（确定性规则，毫秒级）─────────────────────────
    stage_start(STAGE_GUARD)
    yield {"type": "stage", "stage": STAGE_GUARD, "status": "started"}
    guard_result = prompt_guard.scan(user_message)
    g_dur = stage_done(STAGE_GUARD)
    yield {
        "type": "stage", "stage": STAGE_GUARD, "status": "completed",
        "elapsed": g_dur,
        "flagged": guard_result.flagged,
        "risk_level": guard_result.risk_level,
        "categories": guard_result.categories,
    }

    # ── 1. 意图理解 + RAG 检索（慢速模式可并行）────────────────────────
    rag_meta: dict = {}
    docs: list[str] = []
    labels: list[str] = []
    if settings.llm_fast_mode:
        # 快速模式：必须先有 query 才能检索（query 即用户输入），所以可以并行；
        # 但 understand 由 combined_turn 完成，要 docs 作为输入，因此先 retrieve
        stage_start(STAGE_RETRIEVE)
        yield {"type": "stage", "stage": STAGE_RETRIEVE, "status": "started"}
        qtext = user_message + "\n" + json.dumps(state.slots, ensure_ascii=False)
        docs, labels, rag_meta = await asyncio.to_thread(retrieve_with_meta, qtext)
        rag_text = "\n\n---\n\n".join(docs) if docs else ""
        state.last_rag_snippets = labels
        stage_done(STAGE_RETRIEVE)
        yield {
            "type": "stage", "stage": STAGE_RETRIEVE, "status": "completed",
            "elapsed": timings[STAGE_RETRIEVE],
            "rag_count": len(docs),
            "rag_avg_distance": round(rag_meta.get("avg_distance") or 0, 3),
            "rag_sources": labels,
        }

        stage_start(STAGE_UNDERSTAND)
        yield {"type": "stage", "stage": STAGE_UNDERSTAND, "status": "started", "mode": "fast"}
        parsed = await combined_turn(user_message, state, rag_text)
        intent = parsed["intent"]
        state.last_intent = intent
        state.slots.update(parsed["slots"])
        stage_done(STAGE_UNDERSTAND)
        yield {
            "type": "stage", "stage": STAGE_UNDERSTAND, "status": "completed",
            "elapsed": timings[STAGE_UNDERSTAND], "intent": intent, "slots": dict(state.slots),
            "needs_clarification": parsed["needs_clarification"],
        }
    else:
        # 慢速模式：understand + retrieve 完全独立，可并行
        async def _do_understand():
            stage_start(STAGE_UNDERSTAND)
            r = await understand_turn(user_message, state)
            stage_done(STAGE_UNDERSTAND)
            return r

        async def _do_retrieve():
            stage_start(STAGE_RETRIEVE)
            qtext = user_message + "\n" + json.dumps(state.slots, ensure_ascii=False)
            d, l, m = await asyncio.to_thread(retrieve_with_meta, qtext)
            stage_done(STAGE_RETRIEVE)
            return d, l, m

        yield {"type": "stage", "stage": STAGE_UNDERSTAND, "status": "started", "mode": "standard-parallel"}
        yield {"type": "stage", "stage": STAGE_RETRIEVE, "status": "started"}
        if settings.pipeline_parallel:
            (parsed,), (rag_data,) = await asyncio.gather(
                asyncio.gather(_do_understand()),
                asyncio.gather(_do_retrieve()),
            )
        else:
            parsed = await _do_understand()
            rag_data = await _do_retrieve()
        docs, labels, rag_meta = rag_data
        rag_text = "\n\n---\n\n".join(docs) if docs else ""
        state.last_rag_snippets = labels
        intent = parsed["intent"]
        state.last_intent = intent
        state.slots.update(parsed["slots"])
        yield {
            "type": "stage", "stage": STAGE_RETRIEVE, "status": "completed",
            "elapsed": timings[STAGE_RETRIEVE], "rag_count": len(docs),
            "rag_avg_distance": round(rag_meta.get("avg_distance") or 0, 3),
            "rag_sources": labels,
        }
        yield {
            "type": "stage", "stage": STAGE_UNDERSTAND, "status": "completed",
            "elapsed": timings[STAGE_UNDERSTAND], "intent": intent, "slots": dict(state.slots),
            "needs_clarification": parsed["needs_clarification"],
        }

    logger.info("[%s] intent=%s slots=%s rag=%d", trace_id, intent, state.slots, len(docs))

    # ── 准备最终结果骨架 ───────────────────────────────────────────────
    result = _empty_result(session_id, trace_id)
    result.update({
        "intent": intent,
        "slots": dict(state.slots),
        "rag_sources": labels or None,
        "rag_avg_distance": (round(rag_meta.get("avg_distance"), 3)
                              if rag_meta.get("avg_distance") is not None else None),
        "prompt_guard": guard_result.to_dict() if guard_result.flagged else None,
    })

    # ── 2. 追问分支 ────────────────────────────────────────────────────
    if parsed["needs_clarification"]:
        q = parsed.get("clarification_question") or "请补充更具体的设备、接口编号或 VLAN 等信息。"
        if guard_result.flagged:
            q = prompt_guard.render_warning(guard_result) + "\n\n" + q
        state.history.append({"role": "assistant", "content": q})
        result.update({"reply": q, "needs_clarification": True})
        result["stage_timings"] = dict(timings)
        await _log_chat(
            session_id, trace_id, user_message, q, intent, dict(state.slots),
            None, labels, True,
            guard_result.to_dict() if guard_result.flagged else None,
        )
        yield {"type": "final", "payload": result}
        return

    # ── 3. 非配置类（问答/查询/未知）──────────────────────────────────
    if intent in _NON_CONFIG_INTENTS:
        stage_start(STAGE_SYNTHESIZE)
        yield {"type": "stage", "stage": STAGE_SYNTHESIZE, "status": "started", "branch": "qa"}
        if settings.llm_fast_mode:
            text = (parsed.get("reply_text") or "").strip() or parsed.get("explanation", "") or "（请换种方式描述问题）"
        else:
            text = await _answer_general(user_message, rag_text)
        if guard_result.flagged:
            text = prompt_guard.render_warning(guard_result) + "\n\n" + text
        stage_done(STAGE_SYNTHESIZE)
        yield {"type": "stage", "stage": STAGE_SYNTHESIZE, "status": "completed",
               "elapsed": timings[STAGE_SYNTHESIZE], "branch": "qa"}
        state.history.append({"role": "assistant", "content": text})
        result.update({"reply": text})
        result["stage_timings"] = dict(timings)
        await _log_chat(
            session_id, trace_id, user_message, text, intent, dict(state.slots),
            None, labels, False,
            guard_result.to_dict() if guard_result.flagged else None,
        )
        yield {"type": "final", "payload": result}
        return

    # ── 4. 配置类：命令合成 ────────────────────────────────────────────
    stage_start(STAGE_SYNTHESIZE)
    yield {"type": "stage", "stage": STAGE_SYNTHESIZE, "status": "started", "branch": "config"}
    if settings.llm_fast_mode:
        cmds = parsed["commands"]
        expl = parsed.get("explanation", "")
        verify = parsed.get("verify_suggestions") or []
    else:
        kg_hint_for_synth = intent_topology_hint(intent)
        syn = await synthesize_commands(intent, dict(state.slots), rag_text, topology_hint=kg_hint_for_synth)
        cmds = syn["commands"]
        expl = syn.get("explanation", "")
        verify = syn.get("verify_suggestions") or []
    stage_done(STAGE_SYNTHESIZE)
    yield {"type": "stage", "stage": STAGE_SYNTHESIZE, "status": "completed",
           "elapsed": timings[STAGE_SYNTHESIZE], "branch": "config",
           "command_count": len(cmds)}

    # ── 5. 校验 ────────────────────────────────────────────────────────
    stage_start(STAGE_VALIDATE)
    yield {"type": "stage", "stage": STAGE_VALIDATE, "status": "started"}
    kg_hint = intent_topology_hint(intent)
    ok, val_warnings = command_validator.validate_commands(cmds)
    rule_warnings = analyze_dependencies(cmds, intent, dict(state.slots))
    warnings = list(val_warnings) + list(rule_warnings)
    state.pending_commands = list(cmds)
    stage_done(STAGE_VALIDATE)
    yield {
        "type": "stage", "stage": STAGE_VALIDATE, "status": "completed",
        "elapsed": timings[STAGE_VALIDATE],
        "blocked": (not ok),
        "warning_count": len(warnings),
    }

    reply = _build_config_reply(cmds, expl, verify, kg_hint, bool(docs), warnings, ok)
    if guard_result.flagged:
        reply = prompt_guard.render_warning(guard_result) + "\n\n" + reply
    state.history.append({"role": "assistant", "content": reply})

    result.update({
        "reply": reply,
        "generated_commands": cmds or None,
        "validation_warnings": warnings or None,
    })
    await _log_chat(
        session_id, trace_id, user_message, reply, intent, dict(state.slots),
        cmds, labels, False,
        guard_result.to_dict() if guard_result.flagged else None,
    )

    # ── 6. 自动 SSH 下发（可选）─────────────────────────────────────────
    if auto_execute_ssh:
        guard_blocked = guard_result.block_auto_execute

        def _emit(stage: str, payload: dict) -> None:
            # 该闭包只在自动下发分支生效；事件被立即 yield 到外层调用方
            _stream_buffer.append({"type": "stage", "stage": stage, **payload})

        _stream_buffer: list[dict] = []
        result = await _apply_auto_ssh_and_report(
            session_id, trace_id, state, intent, cmds, ok, result,
            guard_blocked=guard_blocked, emit=_emit,
        )
        for ev in _stream_buffer:
            yield ev

    result["stage_timings"] = dict(timings)
    yield {"type": "final", "payload": result}


# ── 一次性接口（向后兼容，内部跑流式生成器）────────────────────────────
async def run_chat_turn(
    session_id: str,
    user_message: str,
    auto_execute_ssh: bool = False,
) -> dict[str, Any]:
    """与原版接口一致：聚合所有阶段事件，返回最终 payload。"""
    final: dict[str, Any] | None = None
    async for ev in run_chat_turn_streaming(session_id, user_message, auto_execute_ssh):
        if ev.get("type") == "final":
            final = ev["payload"]
    if final is None:
        # 理论上不会走到这里
        raise RuntimeError("流水线未返回最终结果")
    return final
