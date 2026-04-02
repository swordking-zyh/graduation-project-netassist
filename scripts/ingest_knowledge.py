"""
将 data/knowledge 下 Markdown 切片写入 Chroma。
在项目根目录「毕业设计」下执行:  python scripts/ingest_knowledge.py
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from langchain_text_splitters import RecursiveCharacterTextSplitter  # noqa: E402

from app.config import settings  # noqa: E402


def main() -> None:
    import chromadb
    from chromadb.utils import embedding_functions

    kdir = Path(settings.knowledge_dir)
    if not kdir.is_dir():
        print(f"知识库目录不存在: {kdir}")
        sys.exit(1)

    md_files = sorted(kdir.glob("*.md"))
    if not md_files:
        print("未找到 .md 文件")
        sys.exit(1)

    ef = embedding_functions.SentenceTransformerEmbeddingFunction(
        model_name=settings.embedding_model,
    )
    Path(settings.chroma_path).mkdir(parents=True, exist_ok=True)
    client = chromadb.PersistentClient(path=settings.chroma_path)
    try:
        client.delete_collection(settings.rag_collection)
    except Exception:
        pass
    col = client.create_collection(
        name=settings.rag_collection,
        embedding_function=ef,
        metadata={"description": "H3C Comware snippets"},
    )

    splitter = RecursiveCharacterTextSplitter(
        chunk_size=450,
        chunk_overlap=80,
        separators=["\n## ", "\n### ", "\n\n", "\n", "。"],
    )

    ids: list[str] = []
    docs: list[str] = []
    metas: list[dict] = []
    for fp in md_files:
        text = fp.read_text(encoding="utf-8")
        chunks = splitter.split_text(text)
        for i, ch in enumerate(chunks):
            ids.append(f"{fp.stem}_{i}")
            docs.append(ch)
            metas.append({"source": fp.name})

    col.add(ids=ids, documents=docs, metadatas=metas)
    print(f"已写入 {len(ids)} 条切片，来源文件: {[f.name for f in md_files]}")


if __name__ == "__main__":
    main()
