"""
NetAssist 启动器 — 同时作为 PyInstaller 打包入口和日常启动脚本。
双击 NetAssist.exe（或 python launcher.py）即可完成：
  1. 自动生成 .env（首次）
  2. 自动构建 RAG 知识库（首次）
  3. 启动 Web 服务并打开浏览器
"""

import os
import shutil
import sys
import threading
import time
import webbrowser


def _banner():
    print()
    print("=" * 52)
    print("   NetAssist  —  网络配置智能助手")
    print("   LLM-Enhanced Network Automation System")
    print("=" * 52)
    print()


def _ensure_env():
    if not os.path.exists(".env"):
        if os.path.exists(".env.example"):
            shutil.copy(".env.example", ".env")
            print("[初始化] 已从 .env.example 生成 .env")
            print("[提示]   启动后点击右上角 ⚙ 设置按钮配置 API Key")
        else:
            print("[警告] 未找到 .env.example，请手动创建 .env 文件")


def _ensure_knowledge_base():
    chroma_dir = os.path.join("data", "chroma_db")
    if os.path.isdir(chroma_dir):
        return
    print("[初始化] 首次启动，正在构建 RAG 知识库（约 30 秒）...")
    try:
        from scripts.ingest_knowledge import main as ingest_main
        ingest_main()
        print("[初始化] 知识库构建完成")
    except Exception as e:
        print(f"[警告] 知识库构建失败: {e}")
        print("       RAG 检索功能暂不可用，其他功能不受影响")


def _open_browser_later(url: str, delay: float = 2.5):
    def _open():
        time.sleep(delay)
        webbrowser.open(url)
    t = threading.Thread(target=_open, daemon=True)
    t.start()


def main():
    if getattr(sys, "frozen", False):
        os.chdir(os.path.dirname(sys.executable))

    sys.path.insert(0, os.getcwd())

    _banner()
    _ensure_env()
    _ensure_knowledge_base()

    host, port = "127.0.0.1", 8000
    url = f"http://{host}:{port}"

    print()
    print(f"  访问地址:  {url}")
    print(f"  API 文档:  {url}/docs")
    print(f"  关闭此窗口停止服务")
    print()

    _open_browser_later(url)

    import uvicorn
    from app.main import app
    uvicorn.run(app, host=host, port=port)


if __name__ == "__main__":
    main()
