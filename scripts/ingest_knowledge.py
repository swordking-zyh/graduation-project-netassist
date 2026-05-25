"""
将 data/knowledge 下 Markdown 切片写入 Chroma。
在项目根目录「毕业设计」下执行:  python scripts/ingest_knowledge.py
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.config import settings  # noqa: E402


def _recursive_split(text: str, chunk_size: int = 450, chunk_overlap: int = 80) -> list[str]:
    """不依赖 langchain 的递归文本切分，按 Markdown 标题→段落→换行→句号逐级分割。"""
    separators = ["\n## ", "\n### ", "\n\n", "\n", "。", ""]
    
    def _split(t: str, seps: list[str]) -> list[str]:
        if not seps:
            return [t] if t.strip() else []
        sep = seps[0]
        parts = t.split(sep) if sep else list(t)
        chunks: list[str] = []
        for part in parts:
            part = (sep.lstrip("\n") + part) if sep.startswith("\n") and chunks else part
            if len(part) <= chunk_size:
                if part.strip():
                    chunks.append(part)
            else:
                chunks.extend(_split(part, seps[1:]))
        return chunks

    raw_chunks = _split(text, separators)
    # 合并过短的相邻块，加入重叠
    merged: list[str] = []
    buf = ""
    for ch in raw_chunks:
        if not ch.strip():
            continue
        if len(buf) + len(ch) <= chunk_size:
            buf = (buf + "\n" + ch).strip() if buf else ch.strip()
        else:
            if buf:
                merged.append(buf)
            # 重叠：取上一块末尾 chunk_overlap 字符作为前缀
            overlap = buf[-chunk_overlap:] if buf and chunk_overlap else ""
            buf = (overlap + "\n" + ch).strip() if overlap else ch.strip()
    if buf:
        merged.append(buf)
    return merged


def _resolve_model_path(model_name: str) -> str:
    """
    优先使用项目根目录下预置的模型快照（解决 Windows 无符号链接问题）。
    目录格式：models--<org>--<name>/snapshots/<hash>/
    若找不到则返回原始 model_name，由 sentence-transformers 自行下载。
    """
    # 尝试 sentence-transformers/<name> 和裸名两种格式
    candidates = [
        f"models--sentence-transformers--{model_name}",
        f"models--{model_name.replace('/', '--')}",
    ]
    snapshots_dir = None
    cache_dir = None
    for candidate in candidates:
        d = ROOT / candidate
        if (d / "snapshots").is_dir():
            cache_dir = d
            snapshots_dir = d / "snapshots"
            break
    if snapshots_dir is None:
        print(f"[ingest] 未找到本地快照，将使用模型名: {model_name}（需联网）")
        return model_name

    hashes = sorted(snapshots_dir.iterdir(), key=lambda p: p.stat().st_mtime, reverse=True)
    for snap in hashes:
        config_file = snap / "config.json"
        if not config_file.exists():
            continue
        raw = config_file.read_text(encoding="utf-8").strip()
        if raw.startswith("{"):
            print(f"[ingest] 使用本地模型快照: {snap}")
            return str(snap)
        # 指针文件：自动解引用
        print(f"[ingest] 检测到 HF 指针文件，正在解引用 blobs...")
        _dereference_snapshot(snap, cache_dir)
        return str(snap)
    print(f"[ingest] 未找到本地快照，将使用模型名: {model_name}（需联网）")
    return model_name


def _dereference_snapshot(snap: Path, cache_dir: Path) -> None:
    """将快照目录中的 HF 指针文件替换为实际 blob 内容（Windows 无法创建符号链接时的修复）。"""
    import shutil
    blobs_dir = cache_dir / "blobs"
    for ptr in snap.rglob("*"):
        if not ptr.is_file():
            continue
        try:
            content = ptr.read_text(encoding="utf-8").strip()
        except Exception:
            continue
        if content.startswith("../../blobs/") or content.startswith("../blobs/"):
            # 解析 blob 相对路径
            blob_path = (ptr.parent / content).resolve()
            if blob_path.exists():
                shutil.copy2(blob_path, ptr)
                print(f"  resolved: {ptr.name}")
    print("[ingest] 快照目录解引用完成，后续启动将直接使用本地文件。")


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

    model_path = _resolve_model_path(settings.embedding_model)
    ef = embedding_functions.SentenceTransformerEmbeddingFunction(
        model_name=model_path,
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

    ids: list[str] = []
    docs: list[str] = []
    metas: list[dict] = []
    for fp in md_files:
        text = fp.read_text(encoding="utf-8")
        chunks = _recursive_split(text, chunk_size=450, chunk_overlap=80)
        for i, ch in enumerate(chunks):
            ids.append(f"{fp.stem}_{i}")
            docs.append(ch)
            metas.append({"source": fp.name})

    col.add(ids=ids, documents=docs, metadatas=metas)
    print(f"已写入 {len(ids)} 条切片，来源文件: {[f.name for f in md_files]}")


if __name__ == "__main__":
    main()
