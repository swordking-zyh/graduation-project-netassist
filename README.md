# 毕业设计：大语言模型增强的网络配置助手

面向 **H3C Comware V7**（S5130/S5500 等）的原型系统：用自然语言描述运维意图 → **意图识别与填槽** → **RAG 检索手册片段** → **简化知识图谱拓扑提示** → **生成 CLI** → **高危校验 + 依赖/版本规则** →（可选）**SSH 下发** → **回显解析** →（失败）**LLM 诊断与修正建议**；全程 **SQLite 审计** 可导出。

详细架构、需求与项目管理见：**[docs/项目管理与系统设计.md](docs/项目管理与系统设计.md)**。

---

## 零、成品能力清单（与开题对齐）

| 能力 | 实现位置 |
|------|----------|
| 对话理解、多轮槽位、缺参追问 | `app/services/dialogue.py` + `pipeline.py` |
| RAG（Chroma + 切片入库） | `rag_service.py`、`scripts/ingest_knowledge.py` |
| **简化知识图谱**（概念—关系 JSON + 按意图注入） | `data/knowledge_graph.json`、`knowledge_graph.py` |
| 命令合成 + 验证命令建议 | `dialogue.synthesize_commands` |
| 高危黑名单 | `command_validator.py` |
| **依赖/版本规则**（VLAN 先于端口、SVI 与 VLAN 等） | `rule_engine.py`，`.env` 中 `DEVICE_SERIES`、`COMWARE_VERSION_HINT` |
| SSH 下发 | `ssh_executor.py` |
| **回显判定 + 失败诊断闭环** | `echo_verify.py`；执行结果写入会话与审计库 |
| **审计与导出** | `audit_log.py` → `data/audit.db`；API 导出 JSON |
| Web + Swagger | `static/index.html`、`/docs` |

答辩时可演示：**对话 → 引用来源与图谱提示 → 下发 → 判定与诊断**；浏览器打开「本会话审计 JSON」作为**可审计**佐证。

---

## 一、使用前你需要准备什么

| 项目 | 说明 |
|------|------|
| Python | **3.10 及以上** |
| 大模型 API | 任意 **OpenAI 兼容** 的 HTTP 接口（见下文「常见平台配置示例」） |
| 向量库 | 首次必须执行入库脚本，否则 RAG 为空（仍可对话，但提示质量下降） |
| 交换机 / HCL | **可选**。不配 SSH 时，系统只生成命令；配了 `.env` 后可在实验环境下发 |

---

## 二、安装与启动（Windows PowerShell）

在 **`毕业设计` 文件夹** 内操作（本仓库唯一代码根目录）。

```powershell
cd c:\毕业论文\毕业设计

python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt

copy .env.example .env
notepad .env
```

编辑 `.env`：**至少填写 `LLM_API_KEY`**。仓库**默认按国内阿里云百炼（通义千问）兼容接口**写好 `LLM_BASE_URL` / `LLM_MODEL`；若用智谱、DeepSeek、火山等，请整段替换为对应值。详见 **[docs/国内大模型对接.md](docs/国内大模型对接.md)**。

**构建向量库（必做，首次或更换 `data/knowledge/` 后）：**

```powershell
$env:PYTHONPATH = (Get-Location).Path
python scripts\ingest_knowledge.py
```

会在 `data/chroma_db/` 下生成 Chroma 数据（该目录已在 `.gitignore` 中，勿提交）。

**审计库**：首次启动服务会自动创建 **`data/audit.db`**（同样勿提交）。用于记录每轮对话与每次 SSH 执行、回显判定与诊断文本。

**启动 Web 服务：**

```powershell
$env:PYTHONPATH = (Get-Location).Path
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

也可直接运行 **`.\run.ps1`**（需已创建虚拟环境并安装依赖）。

---

## 三、如何使用本系统

### 1. Web 对话界面

浏览器打开：**http://127.0.0.1:8000/**

- 顶部徽章：**LLM 已配置**、**SSH**、**RAG 条数**。若 RAG 为 0，请先执行 `ingest_knowledge.py`。
- **session_id**：同一 ID 共享多轮上下文与槽位；换题目可改 ID 或点 **清空会话**。
- 输入自然语言，例如：「把 GigabitEthernet1/0/1 配成 Access 加入 VLAN 10」。
- 右侧 **最近一次生成的命令** 可 **复制**；勾选「实验环境」后 **SSH 下发**（需 `.env` 中 SSH 已配置且命令通过安全校验）。
- 含 **reboot / reset saved-configuration** 等高危语法的命令会被后端拒绝自动下发。

### 2. 交互式 API 文档

打开：**http://127.0.0.1:8000/docs**

可调试：

| 接口 | 方法 | 作用 |
|------|------|------|
| `/api/health` | GET | 健康检查：LLM / SSH / RAG 片段数量 |
| `/api/chat` | POST | 发送用户消息，返回回复、意图、命令列表、RAG 来源等 |
| `/api/session/{session_id}/pending` | GET | 当前会话待下发命令列表 |
| `/api/session/{session_id}/reset` | POST | **清空该会话**（历史、槽位、待下发命令） |
| `/api/execute` | POST | `confirm: true` 时 SSH 执行；返回 **`verification_status`**（success/failure/unknown）、**`diagnosis`**（失败且已配 LLM 时） |
| `/api/knowledge/graph` | GET | 返回简化知识图谱 JSON（节点、边、意图绑定） |
| `/api/session/{session_id}/audit` | GET | **导出该会话**全部对话轮次与执行记录（上交/复查） |
| `/api/audit/recent` | GET | 最近若干条对话审计（`limit` 默认 30） |

`/api/chat` 请求体示例：

```json
{
  "message": "给 Vlan-interface10 配置 IP 192.168.10.1 255.255.255.0",
  "session_id": "demo"
}
```

`/api/execute` 请求体示例：

```json
{
  "session_id": "demo",
  "commands": ["system-view", "display version"],
  "confirm": true
}
```

### 3. 命令行批量评测（论文用）

在已配置 `.env` 且已入库的前提下：

```powershell
$env:PYTHONPATH = (Get-Location).Path
python scripts\run_eval.py
python scripts\run_eval.py --json-out eval\last_run.json
```

会读取 `eval/dialog_cases.json` 中的用例，打印意图是否与 `expect_intent` 一致，并可导出 JSON 便于写实验章节。

---

## 四、`.env` 配置说明

| 变量 | 含义 |
|------|------|
| `LLM_API_KEY` | 大模型密钥 |
| `LLM_BASE_URL` | 兼容 OpenAI 的网关地址，**不要**末尾多余路径，程序会自动拼 `/chat/completions` |
| `LLM_MODEL` | 模型名称（以服务商文档为准） |
| `SSH_HOST` / `SSH_PORT` / `SSH_USERNAME` / `SSH_PASSWORD` | 设备 SSH；留空则不下发 |
| `SSH_DEVICE_TYPE` | 默认 `hp_comware`（H3C Comware） |
| `CHROMA_PATH` | 向量库目录，默认 `./data/chroma_db` |
| `AUDIT_DB_PATH` | 审计库路径，默认 `./data/audit.db` |
| `DEVICE_SERIES` | （可选）如 `S5130`，写入规则提示 |
| `COMWARE_VERSION_HINT` | （可选）如 `V7`，写入规则提示 |
| `SENTENCE_TRANSFORMERS_HOME` | （可选）本地嵌入模型缓存目录 |

### 国内大模型（推荐，与代码默认一致）

| 厂商 | 典型 `LLM_BASE_URL` | 典型 `LLM_MODEL`（以控制台为准） |
|------|---------------------|----------------------------------|
| **阿里云百炼 · 通义** | `https://dashscope.aliyuncs.com/compatible-mode/v1` | `qwen-plus`、`qwen-turbo`、`qwen-max` 等 |
| **DeepSeek** | `https://api.deepseek.com/v1` | `deepseek-chat` |
| **智谱 GLM** | `https://open.bigmodel.cn/api/paas/v4` | `glm-4-flash`、`glm-4` |
| **火山方舟（豆包等）** | `https://ark.cn-beijing.volces.com/api/v3` | 接入点 ID `ep-xxx` |

**详细步骤与排错**：**[docs/国内大模型对接.md](docs/国内大模型对接.md)**。

### 境外 OpenAI（可选）

- `LLM_BASE_URL=https://api.openai.com/v1`，`LLM_MODEL` 如 `gpt-4o-mini`（需网络与账号可达）。

若返回 HTTP 401/404：核对 **是否为「OpenAI 兼容」文档中的 Base URL**（程序会自动拼 `/chat/completions`，**不要**在 Base 里重复写该路径）、**模型名与密钥是否同一产品**。

---

## 五、知识库：如何扩充

1. 在 **`data/knowledge/`** 下添加或修改 **`.md`** 文件（建议按章节用 `##` 标题，便于切片）。
2. 重新执行：`python scripts/ingest_knowledge.py`（会**重建**当前集合，旧向量被替换）。
3. 重启或热重载后端后，新文档即可被检索。

可将 H3C 官方《配置指导》《命令参考》整理为 Markdown 再入库，答辩时说明「知识来源与切片策略」即可。

---

## 六、项目结构

```
毕业设计/
├── app/
│   ├── main.py              # FastAPI 路由
│   ├── config.py            # 配置（.env）
│   ├── schemas.py           # 请求/响应模型
│   └── services/            # 对话理解、RAG、合成、校验、SSH、编排 pipeline
├── data/
│   ├── knowledge/           # 入库用的 Markdown（可提交 Git）
│   └── chroma_db/           # 向量库（本地生成，勿提交）
├── scripts/
│   ├── ingest_knowledge.py  # 构建 Chroma
│   └── run_eval.py          # 批量跑评测用例
├── static/
│   └── index.html           # Web 前端
├── eval/
│   └── dialog_cases.json    # 评测样例
├── docs/
│   └── 项目管理与系统设计.md
├── requirements.txt
├── .env.example
├── run.ps1
└── README.md
```

---

## 七、常见问题（FAQ）

**Q：提示「未配置 LLM_API_KEY」**  
A：确认项目根目录下有 `.env`（由 `.env.example` 复制），且变量名无误。

**Q：RAG 条数为 0**  
A：执行 `python scripts\ingest_knowledge.py`，并确认 `data/knowledge/` 内有 `.md` 文件。

**Q：SSH 连接失败**  
A：检查管理网连通性、账号权限、`SSH_DEVICE_TYPE`；Comware 需开启 SSH 登录类型等（按实验环境文档）。

**Q：模型返回的不是合法 JSON**  
A：会返回 422；可换更强模型或降低温度；也可重试同一问题。

**Q：只想演示不下发设备**  
A：不配置 SSH 即可；或使用「仅 display 类」只读命令在实验环境演示。

---

## 八、Git 与隐私

- 不要将 **`.env`**、**`data/chroma_db/`** 提交到 Git。
- 若尚未配置全局用户名，可在本仓库内设置：

```powershell
git config user.name "你的姓名"
git config user.email "你的邮箱@example.com"
```

---

## 九、上交/打包建议（成品提交）

建议向学校提交的压缩包内包含：

- **全部源代码**（不含 `.env`、`data/chroma_db/`、`data/audit.db`、`.venv/`）。
- **`README.md`（本文件）**、`docs/项目管理与系统设计.md`、**`docs/国内大模型对接.md`**、开题/论文 PDF（若允许）。
- **`eval/dialog_cases.json`** 及你跑评测生成的 **`eval/last_run.json`**（若已运行 `run_eval.py --json-out`）。

审阅人可按 README **重建环境**：复制 `.env.example` → `.env`、安装依赖、`ingest_knowledge.py`、启动 `uvicorn` 复现。

---

## 十、响应慢？可做的优化

| 手段 | 说明 |
|------|------|
| **开启 `LLM_FAST_MODE=true`** | 在 `.env` 中设置：配置类对话由 **2 次** LLM 调用改为 **1 次**（理解+生成合并），通常 **总耗时接近减半**。若个别场景 JSON 解析失败，可改回 `false`。 |
| **换更快模型** | 如 DeepSeek 的 `deepseek-chat`、通义 `qwen-turbo` 等；推理/思考类模型会明显更慢。 |
| **减小 `RAG_TOP_K`** | 默认已为 `3`；可在 `.env` 设 `RAG_TOP_K=2`（检索更少，略损召回）。 |
| **可选 `LLM_MAX_TOKENS`** | 如 `3072`，限制输出长度，尾段生成会略快（过长 JSON 可能被截断，需酌情调大）。 |
| **网络** | 国内 API 走稳定网络；本服务已 **复用 HTTP 连接**，启动时会 **预热 RAG**，减少首次请求卡顿。 |

`/api/health` 中会显示 `llm_fast_mode`、`rag_top_k`。

---

## 十一、许可证与声明

本仓库为 **毕业设计原型**，生成命令 **不构成**对生产环境操作的授权；**高危操作**须人工审核，作者与指导教师不对误操作承担责任。
