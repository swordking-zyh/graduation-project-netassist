from pathlib import Path

import chromadb
from chromadb.utils import embedding_functions

from app.config import settings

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


def retrieve(query: str, top_k: int | None = None) -> tuple[list[str], list[str]]:
    k = top_k or settings.rag_top_k
    col = get_collection()
    if col.count() == 0:
        return [], []
    res = col.query(query_texts=[query], n_results=min(k, max(1, col.count())))
    docs = (res.get("documents") or [[]])[0]
    ids = (res.get("ids") or [[]])[0]
    metas = (res.get("metadatas") or [[]])[0]
    labels: list[str] = []
    for i, mid in enumerate(ids):
        src = ""
        if i < len(metas) and metas[i] and isinstance(metas[i], dict):
            src = str(metas[i].get("source", ""))
        labels.append(src or mid)
    return docs, labels
