# -*- mode: python ; coding: utf-8 -*-
"""
PyInstaller spec — NetAssist 毕业设计打包配置
生成 onedir 模式分发包，用户解压后双击 NetAssist.exe 即可使用。
"""

import os
import sys
from pathlib import Path
from PyInstaller.utils.hooks import collect_data_files, collect_submodules

block_cipher = None

ROOT = os.path.abspath(".")

# ── 隐藏导入 ──
hidden = []
hidden += collect_submodules("app")
hidden += collect_submodules("app.services")
hidden += collect_submodules("uvicorn")
hidden += collect_submodules("fastapi")
hidden += collect_submodules("starlette")
hidden += collect_submodules("pydantic")
hidden += collect_submodules("pydantic_core")
hidden += collect_submodules("pydantic_settings")
hidden += collect_submodules("httpx")
hidden += collect_submodules("httpcore")
hidden += collect_submodules("anyio")
hidden += collect_submodules("chromadb")
hidden += collect_submodules("netmiko")
hidden += collect_submodules("paramiko")
hidden += collect_submodules("sentence_transformers")
hidden += collect_submodules("langchain_text_splitters")
hidden += [
    "scripts",
    "scripts.ingest_knowledge",
    "dotenv",
    "h11",
    "sniffio",
    "certifi",
    "charset_normalizer",
    "idna",
    "multipart",
    "email_validator",
    "ujson",
    "orjson",
    "cffi",
    "cryptography",
    "bcrypt",
    "nacl",
    "onnxruntime",
    "tokenizers",
    "tqdm",
    "huggingface_hub",
    "safetensors",
    "torch",
    "numpy",
    "scipy",
    "sklearn",
    "sqlite3",
    "posixpath",
    "ntpath",
]

# ── 数据文件 ──
datas = []
datas += collect_data_files("chromadb")
datas += collect_data_files("sentence_transformers")
datas += collect_data_files("pydantic")
datas += collect_data_files("starlette")
datas += collect_data_files("certifi")
datas += collect_data_files("tokenizers")
datas += collect_data_files("huggingface_hub")

a = Analysis(
    ["launcher.py"],
    pathex=[ROOT],
    binaries=[],
    datas=datas,
    hiddenimports=hidden,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        "tkinter", "matplotlib", "PIL", "IPython",
        "notebook", "pytest", "sphinx",
        "torch.cuda", "torch.distributed",
    ],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="NetAssist",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=True,
    icon=None,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=False,
    name="NetAssist",
)
