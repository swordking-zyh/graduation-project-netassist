"""RAG 检索服务（Chroma + Sentence-Transformers）。

相比初版，增加两点工程优化：
1. **真预热**（warm_up）：在应用启动时显式触发 embedding 模型权重加载，避免
   首次用户请求承担 3-5 秒模型冷启动开销。
2. **距离阈值过滤**（settings.rag_distance_threshold）：超过阈值的低相关性
   片段视为噪声，丢弃后再返回，提升注入到 LLM 的上下文质量；同时返回平均
   距离指标供前端 / `/api/health` 展示。
"""
from __future__ import annotations

import logging
from pathlib import Path

import chromadb
from chromadb.utils import embedding_functions

from app.config import settings

logger = logging.getLogger(__name__)

_ef = None
_client = None
_collection = None


def _embedding_fn():
    global _ef
    if _ef is None:
        _ef = embedding_functions.SentenceTransformerEmbeddingFunction(
            model_name=settings.embedding_model,
        )
    return _ef


def get_collection():
    global _client, _collection
    if _collection is not None:
        return _collection
    Path(settings.chroma_path).mkdir(parents=True, exist_ok=True)
    _client = chromadb.PersistentClient(path=settings.chroma_path)
    _collection = _client.get_or_create_collection(
        name=settings.rag_collection,
        embedding_function=_embedding_fn(),
        metadata={"description": "H3C Comware snippets"},
    )
    return _collection


def rag_chunk_count() -> int:
    try:
        return int(get_collection().count())
    except Exception:
        return 0


def warm_up() -> bool:
    """显式预热：加载 embedding 模型并对一段空字符做一次 encode。

    即便向量库为空，也能让模型权重提前进入内存，首请求延迟从约 3-5s 降至 < 200ms。
    返回 True 表示预热成功；False 表示模型加载失败（不阻断启动）。
    """
    try:
        ef = _embedding_fn()
        # SentenceTransformerEmbeddingFunction 接受字符串列表
        _ = ef(["__warmup__"])
        # 同时把 collection 实例化（chroma 也有内存初始化开销）
        get_collection()
        logger.info("RAG warm-up 完成（embedding model + chroma collection 已加载）")
        return True
    except Exception as e:
        logger.warning("RAG warm-up 失败（不影响启动）: %s", e)
        return False


def retrieve(
    query: str,
    top_k: int | None = None,
) -> tuple[list[str], list[str]]:
    """语义检索。返回 (docs, labels)，与原版 API 兼容。"""
    docs, labels, _meta = retrieve_with_meta(query, top_k)
    return docs, labels


def retrieve_with_meta(
    query: str,
    top_k: int | None = None,
) -> tuple[list[str], list[str], dict]:
    """语义检索增强版。

    返回 (docs, labels, meta)，meta 含：
        - distances: 命中片段的距离列表
        - avg_distance: 平均距离（去过滤前）
        - filtered_count: 被距离阈值过滤掉的数量
        - threshold: 当前阈值
    """
    k = top_k if top_k is not None else settings.rag_top_k
    if k <= 0:
        logger.info("RAG 检索跳过：top_k=%d", k)
        return [], [], {"distances": [], "avg_distance": None,
                        "filtered_count": 0, "threshold": settings.rag_distance_threshold}
    col = get_collection()
    if col.count() == 0:
        logger.warning("RAG 检索跳过：向量库为空")
        return [], [], {"distances": [], "avg_distance": None,
                        "filtered_count": 0, "threshold": settings.rag_distance_threshold}

    res = col.query(query_texts=[query], n_results=min(k, max(1, col.count())))
    docs = (res.get("documents") or [[]])[0]
    ids = (res.get("ids") or [[]])[0]
    metas = (res.get("metadatas") or [[]])[0]
    distances = (res.get("distances") or [[]])[0]

    threshold = settings.rag_distance_threshold
    keep_idx: list[int] = []
    for i, d in enumerate(distances):
        if threshold <= 0 or d is None or d <= threshold:
            keep_idx.append(i)

    kept_docs = [docs[i] for i in keep_idx]
    kept_dist = [distances[i] for i in keep_idx]
    labels: list[str] = []
    for i in keep_idx:
        src = ""
        if i < len(metas) and metas[i] and isinstance(metas[i], dict):
            src = str(metas[i].get("source", ""))
        labels.append(src or (ids[i] if i < len(ids) else ""))

    avg_d = (sum(distances) / len(distances)) if distances else None
    filtered = len(distances) - len(kept_docs)

    if distances:
        logger.info(
            "RAG Top-%d，距离: %s (avg=%.3f, 阈值=%.2f, 过滤=%d)，来源: %s",
            k, [f"{d:.3f}" for d in distances[:3]],
            avg_d if avg_d is not None else 0.0,
            threshold, filtered, labels[:3],
        )

    return kept_docs, labels, {
        "distances": kept_dist,
        "avg_distance": avg_d,
        "filtered_count": filtered,
        "threshold": threshold,
    }
