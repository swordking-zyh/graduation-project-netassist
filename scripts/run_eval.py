"""
批量评测脚本 — 用于论文实验数据采集
=============================================

功能：
1. 意图识别准确率（全部 / 按类别分）
2. 追问触发率检测（缺参场景）
3. 命令生成率统计
4. 可选：有/无 RAG 对照实验（--compare-no-rag）

用法：
  python scripts/run_eval.py
  python scripts/run_eval.py --json-out eval/last_run.json
  python scripts/run_eval.py --compare-no-rag --json-out eval/rag_compare.json
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
import time
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from dotenv import load_dotenv  # noqa: E402

load_dotenv(ROOT / ".env")

from app.services.pipeline import run_chat_turn  # noqa: E402
from app.services.session_store import reset_session  # noqa: E402


async def _eval_single(case: dict, prefix: str = "eval") -> dict:
    cid = case.get("id", "?")
    msg = case.get("message", "")
    exp_intent = case.get("expect_intent")
    exp_clarify = case.get("expect_clarification", False)
    sid = f"{prefix}-{cid}"

    reset_session(sid)
    t0 = time.perf_counter()
    try:
        r = await run_chat_turn(sid, msg)
        elapsed = time.perf_counter() - t0
        intent = r.get("intent") or ""
        cmds = r.get("generated_commands") or []
        clarify = r.get("needs_clarification", False)
        rag_sources = r.get("rag_sources") or []

        intent_match = (intent == exp_intent) if exp_intent else None
        clarify_match = (clarify == exp_clarify) if case.get("expect_clarification") is not None else None

        status = "PASS" if intent_match else ("FAIL" if intent_match is False else "N/A")
        print(
            f"  [{cid:12s}] {status:4s}  intent={intent:16s}  "
            f"expect={str(exp_intent):16s}  cmds={len(cmds):2d}  "
            f"clarify={clarify}  rag={len(rag_sources)}  "
            f"time={elapsed:.2f}s"
        )
        return {
            "id": cid,
            "message": msg,
            "expect_intent": exp_intent,
            "got_intent": intent,
            "intent_match": intent_match,
            "expect_clarification": exp_clarify if case.get("expect_clarification") is not None else None,
            "got_clarification": clarify,
            "clarification_match": clarify_match,
            "commands_count": len(cmds),
            "commands": cmds,
            "rag_sources": rag_sources,
            "rag_count": len(rag_sources),
            "reply_length": len(r.get("reply", "")),
            "elapsed_seconds": round(elapsed, 3),
        }
    except Exception as e:
        elapsed = time.perf_counter() - t0
        print(f"  [{cid:12s}] ERROR: {e}")
        return {"id": cid, "error": str(e), "elapsed_seconds": round(elapsed, 3)}


def _compute_stats(results: list[dict]) -> dict:
    """生成统计摘要。"""
    total = len(results)
    errors = sum(1 for r in results if "error" in r)
    valid = [r for r in results if "error" not in r]

    labeled = [r for r in valid if r.get("intent_match") is not None]
    matched = sum(1 for r in labeled if r["intent_match"])

    by_intent: dict[str, dict] = defaultdict(lambda: {"total": 0, "match": 0})
    for r in labeled:
        key = r["expect_intent"]
        by_intent[key]["total"] += 1
        if r["intent_match"]:
            by_intent[key]["match"] += 1

    clarify_labeled = [r for r in valid if r.get("clarification_match") is not None]
    clarify_matched = sum(1 for r in clarify_labeled if r["clarification_match"])

    config_cases = [r for r in valid if r.get("expect_intent") not in ("general_help", "unknown", "query_status", None)]
    with_cmds = sum(1 for r in config_cases if r.get("commands_count", 0) > 0 and not r.get("got_clarification"))

    avg_time = sum(r.get("elapsed_seconds", 0) for r in valid) / max(len(valid), 1)
    avg_rag = sum(r.get("rag_count", 0) for r in valid) / max(len(valid), 1)

    per_intent = {}
    for k, v in sorted(by_intent.items()):
        acc = v["match"] / v["total"] * 100 if v["total"] else 0
        per_intent[k] = {"total": v["total"], "match": v["match"], "accuracy": round(acc, 1)}

    return {
        "cases_total": total,
        "errors": errors,
        "intent_labeled": len(labeled),
        "intent_matched": matched,
        "intent_accuracy": round(matched / max(len(labeled), 1) * 100, 2),
        "per_intent_accuracy": per_intent,
        "clarification_labeled": len(clarify_labeled),
        "clarification_matched": clarify_matched,
        "clarification_accuracy": round(clarify_matched / max(len(clarify_labeled), 1) * 100, 2),
        "config_cases": len(config_cases),
        "config_with_commands": with_cmds,
        "command_generation_rate": round(with_cmds / max(len(config_cases), 1) * 100, 2),
        "avg_response_seconds": round(avg_time, 3),
        "avg_rag_sources": round(avg_rag, 2),
    }


def _print_report(stats: dict, label: str = "评测报告") -> None:
    print(f"\n{'=' * 60}")
    print(f"  {label}")
    print(f"{'=' * 60}")
    print(f"  用例总数:       {stats['cases_total']}")
    print(f"  执行错误:       {stats['errors']}")
    print(f"  意图识别准确率: {stats['intent_matched']}/{stats['intent_labeled']}  = {stats['intent_accuracy']}%")
    print(f"  追问触发准确率: {stats['clarification_matched']}/{stats['clarification_labeled']}  = {stats['clarification_accuracy']}%")
    print(f"  命令生成率:     {stats['config_with_commands']}/{stats['config_cases']}  = {stats['command_generation_rate']}%")
    print(f"  平均响应时间:   {stats['avg_response_seconds']}s")
    print(f"  平均 RAG 来源:  {stats['avg_rag_sources']}")
    print()
    print("  按意图分类准确率:")
    for k, v in stats.get("per_intent_accuracy", {}).items():
        print(f"    {k:20s} {v['match']}/{v['total']}  = {v['accuracy']}%")
    print(f"{'=' * 60}\n")


async def _run(json_out: str | None, compare_no_rag: bool) -> None:
    path = ROOT / "eval" / "dialog_cases.json"
    if not path.is_file():
        print(f"未找到: {path}")
        sys.exit(1)
    data = json.loads(path.read_text(encoding="utf-8"))
    cases = data.get("cases", [])

    # ── 正常模式评测 ──────────────────────────────────────────────────
    print(f"\n正常模式评测（{len(cases)} 条用例）:")
    print("-" * 80)
    results = []
    for c in cases:
        results.append(await _eval_single(c, prefix="eval"))

    stats = _compute_stats(results)
    _print_report(stats, "正常模式评测报告")

    output = {"mode": "normal", "summary": stats, "results": results}

    # ── 可选：无 RAG 对照实验 ─────────────────────────────────────────
    if compare_no_rag:
        from app.config import settings as _settings
        original_top_k = _settings.rag_top_k
        _settings.rag_top_k = 0

        print(f"\n无 RAG 对照实验（{len(cases)} 条用例）:")
        print("-" * 80)
        no_rag_results = []
        for c in cases:
            no_rag_results.append(await _eval_single(c, prefix="norag"))

        no_rag_stats = _compute_stats(no_rag_results)
        _print_report(no_rag_stats, "无 RAG 对照组报告")

        _settings.rag_top_k = original_top_k

        output["no_rag"] = {"summary": no_rag_stats, "results": no_rag_results}

        # 对比
        print("=" * 60)
        print("  有/无 RAG 对比")
        print("=" * 60)
        print(f"  意图准确率: {stats['intent_accuracy']}% → {no_rag_stats['intent_accuracy']}%")
        print(f"  命令生成率: {stats['command_generation_rate']}% → {no_rag_stats['command_generation_rate']}%")
        print(f"  平均响应:   {stats['avg_response_seconds']}s → {no_rag_stats['avg_response_seconds']}s")
        print("=" * 60 + "\n")

    # ── 写出 JSON ─────────────────────────────────────────────────────
    if json_out:
        out_path = Path(json_out)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(
            json.dumps(output, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        print(f"结果已写入: {out_path}")


def main() -> None:
    p = argparse.ArgumentParser(description="NetAssist 批量评测工具")
    p.add_argument("--json-out", default=None, help="将详细结果写入 JSON 文件")
    p.add_argument("--compare-no-rag", action="store_true", help="增加无 RAG 对照组实验")
    args = p.parse_args()
    asyncio.run(_run(args.json_out, args.compare_no_rag))


if __name__ == "__main__":
    main()
