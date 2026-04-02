# 毕业设计：大语言模型增强的网络配置助手

面向 **H3C Comware V7** 的原型系统：自然语言 → 意图/槽位 → **RAG** → 命令生成 → 规则校验 →（可选）**SSH** 下发。

## 环境要求

- Python 3.10+
- 可访问的大模型 **OpenAI 兼容** API（`.env` 中配置）

## 快速开始

```powershell
cd 毕业设计
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env
# 编辑 .env 填写 LLM_API_KEY、LLM_BASE_URL、LLM_MODEL
python scripts\ingest_knowledge.py
$env:PYTHONPATH = (Get-Location).Path
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

浏览器打开 <http://127.0.0.1:8000/> ，或查看 API 文档 <http://127.0.0.1:8000/docs> 。

## 目录说明

| 路径 | 说明 |
|------|------|
| `app/` | FastAPI 应用与业务模块 |
| `data/knowledge/` | 待入库的 Markdown 知识（可替换为你的 H3C 摘录） |
| `data/chroma_db/` | 向量库（运行入库脚本后生成，**勿提交 Git**） |
| `scripts/ingest_knowledge.py` | 构建/重建 Chroma |
| `static/` | Web 对话页 |
| `docs/` | 项目管理与系统设计 |
| `eval/` | 评测用对话样例 |

## SSH 下发（可选）

在 `.env` 中配置 `SSH_HOST`、`SSH_USERNAME`、`SSH_PASSWORD`，设备类型默认 `hp_comware`。前端勾选确认后调用「SSH 下发」。**仅在实验环境使用。**

## 版本管理

本仓库已提供 `.gitignore`；本地初始化：

```powershell
git init
git add .
git commit -m "chore: initial graduation project baseline"
```

勿将 `.env` 与 `data/chroma_db/` 提交入库。
