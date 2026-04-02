"""
批量跑 eval/dialog_cases.json，用于论文实验记录意图是否与标注一致。
在项目根目录执行（需已配置 .env 与 RAG 入库）:

  python scripts/run_eval.py
  python scripts/run_eval.py --json-out eval/last_run.json
"""
from __future__ import annotations

import argparse
import asyncio
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from dotenv import load_dotenv  # noqa: E402

load_dotenv(ROOT / ".env")

from app.services.pipeline import run_chat_turn  # noqa: E402


async def _run(json_out: str | None) -> None:
    path = ROOT / "eval" / "dialog_cases.json"
    if not path.is_file():
        print(f"未找到: {path}")
        sys.exit(1)
    data = json.loads(path.read_text(encoding="utf-8"))
    cases = data.get("cases", [])
    results: list[dict] = []
    matched = 0
    with_expect = 0
    for c in cases:
        cid = c.get("id", "?")
        msg = c.get("message", "")
        exp = c.get("expect_intent")
        sid = f"eval-{cid}"
        try:
            r = await run_chat_turn(sid, msg)
            intent = r.get("intent") or ""
            intent_match: bool | None = None
            if exp is not None:
                with_expect += 1
                intent_match = intent == exp
                if intent_match:
                    matched += 1
            print(
                f"[{cid}] intent={intent!r} expect={exp!r} "
                f"match={intent_match if exp is not None else 'n/a'}"
            )
            results.append(
                {
                    "id": cid,
                    "message": msg,
                    "expect_intent": exp,
                    "got_intent": intent,
                    "intent_match": intent_match,
                    "needs_clarification": r.get("needs_clarification"),
                    "rag_sources": r.get("rag_sources"),
                }
            )
        except Exception as e:
            print(f"[{cid}] ERROR: {e}")
            results.append({"id": cid, "error": str(e)})

    summary = {
        "cases_total": len(cases),
        "intent_match_count": matched,
        "intent_labeled_count": with_expect,
    }
    print("---")
    print(f"意图标注用例数: {with_expect}，完全匹配: {matched}（模型有随机性，仅作参考）")

    if json_out:
        out_path = Path(json_out)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(
            json.dumps({"summary": summary, "results": results}, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        print(f"已写入: {out_path}")


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--json-out", default=None, help="将详细结果写入 JSON 文件")
    args = p.parse_args()
    asyncio.run(_run(args.json_out))


if __name__ == "__main__":
    main()
