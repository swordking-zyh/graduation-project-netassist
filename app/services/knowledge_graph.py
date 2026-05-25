"""简化知识图谱：JSON 定义概念/关系，按意图抽取提示注入 RAG/生成。"""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

from app.config import ROOT


@lru_cache(maxsize=1)
def _data() -> dict:
    path = ROOT / "data" / "knowledge_graph.json"
    if not path.is_file():
        return {"nodes": [], "edges": [], "intent_nodes": {}}
    return json.loads(path.read_text(encoding="utf-8"))


def get_full_graph() -> dict:
    return _data()


def intent_topology_hint(intent: str) -> str:
    d = _data()
    want = set(d.get("intent_nodes", {}).get(intent, []))
    if not want:
        return ""
    nodes = {n["id"]: n for n in d.get("nodes", []) if "id" in n}
    lines = ["【简化知识图谱 — 与当前意图相关的概念关系】"]
    for e in d.get("edges", []):
        src, tgt = e.get("source"), e.get("target")
        if not src or not tgt:
            continue
        if src in want or tgt in want:
            sl = nodes.get(src, {}).get("label", src)
            tl = nodes.get(tgt, {}).get("label", tgt)
            lines.append(f"- {sl} —[{e.get('relation', '')}]→ {tl}：{e.get('description', '')}")
    return "\n".join(lines) if len(lines) > 1 else ""
