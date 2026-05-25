"""把毕业论文要求里的 .doc / .docx / .pdf 全部转成文本，方便阅读。"""
import os, sys, subprocess
from pathlib import Path
sys.stdout.reconfigure(encoding="utf-8")

ROOT = Path(r"c:\毕业论文\毕业论文要求")
OUT = Path(r"c:\毕业论文\毕业论文要求\_extracted")
OUT.mkdir(exist_ok=True)


def from_docx(p: Path) -> str:
    from docx import Document
    doc = Document(str(p))
    parts = []
    for para in doc.paragraphs:
        if para.text.strip():
            parts.append(para.text)
    for tbl in doc.tables:
        for row in tbl.rows:
            cells = [c.text.strip() for c in row.cells]
            if any(cells):
                parts.append(" | ".join(cells))
    return "\n".join(parts)


def from_pdf(p: Path) -> str:
    import pdfplumber
    parts = []
    with pdfplumber.open(str(p)) as pdf:
        for i, page in enumerate(pdf.pages):
            t = page.extract_text() or ""
            parts.append(f"---- 第 {i+1} 页 ----\n{t}")
    return "\n\n".join(parts)


def from_doc(p: Path) -> str:
    """老 .doc 用 docx2txt 不兼容；尝试 antiword 或简单读取（实际上 .doc 是 binary OLE，
    没装 antiword 的话只能跳过）。改用 win32 com 把 doc 转成 docx 再读。"""
    try:
        import win32com.client  # type: ignore
        word = win32com.client.Dispatch("Word.Application")
        word.Visible = False
        try:
            tmp_docx = p.with_suffix(".docx")
            doc = word.Documents.Open(str(p), ReadOnly=True)
            doc.SaveAs(str(tmp_docx), FileFormat=16)  # wdFormatDocumentDefault
            doc.Close(False)
            text = from_docx(tmp_docx)
            try:
                tmp_docx.unlink()
            except Exception:
                pass
            return text
        finally:
            word.Quit()
    except Exception as e:
        return f"[无法解析 .doc：{e}]"


for p in ROOT.rglob("*"):
    if not p.is_file():
        continue
    if p.name.startswith("~"):
        continue
    if p.parent == OUT:
        continue
    name_safe = "_".join(p.relative_to(ROOT).parts).replace(":", "")
    out_path = OUT / (name_safe + ".txt")
    if p.suffix.lower() == ".docx":
        text = from_docx(p)
    elif p.suffix.lower() == ".pdf":
        text = from_pdf(p)
    elif p.suffix.lower() == ".doc":
        text = from_doc(p)
    else:
        continue
    out_path.write_text(text, encoding="utf-8")
    print(f"-> {out_path.relative_to(ROOT)}  ({len(text)} chars)")
