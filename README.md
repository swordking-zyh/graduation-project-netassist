# NetAssist — 大语言模型增强的网络配置智能助手

> 本科毕业设计 · 信息安全专业 · 面向 H3C Comware V7 园区交换机的 LLM + RAG 网络配置自动化原型

NetAssist 是一个可本地运行的网络配置智能助手。用户用中文描述配置需求后，系统会检索内置 H3C 知识库，生成符合 Comware V7 风格的 CLI 命令，并在下发前经过提示注入预扫描、命令黑名单、依赖规则、人工确认等安全控制。若配置了实验设备或 HCL 模拟器，系统还可以通过 Netmiko SSH 下发命令，解析设备回显，并将对话与执行过程写入带 SHA-256 哈希链的 SQLite 审计日志。

这个仓库适合三类使用方式：

- **毕业设计/答辩演示**：双击 `启动.bat`，浏览器中展示“自然语言 → RAG 引用 → 命令生成 → 规则校验 → 可选 SSH 下发 → 审计导出”的完整流程。
- **网络自动化学习**：阅读 `app/services/` 中的流水线、RAG、规则引擎、SSH 执行和审计模块，理解 LLM 如何安全接入网络配置场景。
- **二次开发原型**：替换 `.env` 中的大模型接口、扩充 `data/knowledge/` 文档或增加规则，即可适配更多 H3C 配置意图。

```powershell
git clone https://github.com/swordking-zyh/graduation-project-netassist.git
cd graduation-project-netassist
```

```
你: 把 GE1/0/1 配成 Trunk 口放行 VLAN 10 和 20
系统: 意图识别 → RAG检索 → 命令合成 → 规则校验 → [可选SSH下发] → 回显判定
```

## 核心亮点

- **面向 H3C Comware V7 的专用配置助手**：覆盖 VLAN、接口 IP、ACL、静态路由、QoS、组播、IPv6、IRF、Telemetry、状态查询和概念帮助等典型运维意图。
- **RAG + 规则引擎约束命令生成**：内置 18 份 H3C 知识库 Markdown，启动时自动构建 Chroma 向量库，生成命令前会引用领域片段并执行高危命令、依赖关系和厂商风格校验。
- **安全可控的下发闭环**：提示注入预扫描、JSON 结构约束、黑名单校验、人工确认、Netmiko SSH 下发、回显语义判定和失败诊断串联成完整链路。
- **可审计、可复现实验原型**：对话和执行记录写入 SQLite，并通过 SHA-256 哈希链保护完整性；项目包含评测集、冒烟脚本、单元测试和一键启动脚本，方便答辩演示或二次开发。

## 最快体验

1. 安装 Python 3.10+。
2. 克隆本仓库。
3. 双击 `启动.bat`。
4. 首次运行时填写 OpenAI 兼容大模型 API Key。
5. 如果网络访问 HuggingFace 较慢，从 [Release v1.0.0](https://github.com/swordking-zyh/graduation-project-netassist/releases/tag/v1.0.0) 下载模型包并解压到项目根目录。

---

## 一、一键启动（推荐）

**双击 `启动.bat`，全自动完成以下步骤：**

1. 检测 Python 版本（需 3.10+）
2. 创建虚拟环境 `.venv` 并安装依赖
3. 首次运行时弹出记事本让你填写 `LLM_API_KEY`
4. 自动构建 RAG 知识库
5. 启动 Web 服务并打开浏览器 `http://127.0.0.1:8000`

> 首次运行约需 3–5 分钟（装依赖 + 下载嵌入模型），之后每次启动约 15 秒。

### 嵌入模型获取方式

项目默认不把 Sentence-Transformers 模型文件提交到 Git 仓库，以免仓库体积过大。首次构建 RAG 知识库时，程序会自动下载 `paraphrase-multilingual-MiniLM-L12-v2`。

如果运行环境访问 HuggingFace 较慢，可以改用 Release 附件中的离线模型包：

1. 打开 [GitHub Releases](https://github.com/swordking-zyh/graduation-project-netassist/releases/tag/v1.0.0)。
2. 下载 `models--sentence-transformers--paraphrase-multilingual-MiniLM-L12-v2.zip`。
3. 解压到项目根目录，确保出现 `models--sentence-transformers--paraphrase-multilingual-MiniLM-L12-v2/` 文件夹。
4. 再双击 `启动.bat` 或运行 `python scripts/ingest_knowledge.py`，系统会优先使用本地模型快照。

| 脚本 | 作用 | 使用方式 |
|------|------|----------|
| **`启动.bat`** | 一键完整启动 | 双击运行 |
| `重建知识库.bat` | 新增知识文档后重建向量索引 | 双击运行 |
| `跑评测.bat` | 32 条用例批量评测 | 双击运行 |

---

## 二、配置说明（前端图形界面，无需手动编辑文件）

启动后在浏览器中点击右上角 **⚙ 设置按钮**，即可配置以下所有参数，保存后立即生效并自动写入 `.env`。

### 必填：大模型 API

| 配置项 | 说明 |
|--------|------|
| `API Key` | 大模型 API 密钥（必填） |
| `Base URL` | API 地址 |
| `模型名称` | 模型名称 |

常用厂商配置：

| 厂商 | Base URL | 模型名称 |
|------|-------------|-----------|
| DeepSeek | `https://api.deepseek.com/v1` | `deepseek-chat` |
| 阿里通义 | `https://dashscope.aliyuncs.com/compatible-mode/v1` | `qwen-plus` |
| 智谱 GLM4 | `https://open.bigmodel.cn/api/paas/v4` | `glm-4-flash` |

### 可选：SSH 设备连接

不配置 SSH 也能正常使用（生成命令 + 复制），配置后可直接下发到设备。在设置面板中填写：

| 字段 | 示例 |
|------|------|
| 主机地址 | `192.168.56.10` |
| 端口 | `22` |
| 用户名 | `admin` |
| 密码 | 你的密码 |
| 设备类型 | `H3C Comware`（默认） |

如使用 HCL 模拟器，需先在设备上开启 SSH 服务：

```
system-view
local-user admin class manage
 password simple 你的密码
 service-type ssh terminal
 authorization-attribute user-role network-admin
quit
ssh server enable
line vty 0 4
 authentication-mode scheme
quit
```

### 可选：性能调优（需手动编辑 `.env` 文件）

| 参数 | 说明 | 默认值 |
|------|------|--------|
| `LLM_FAST_MODE` | 合并理解+生成为 1 次调用 | `false` |
| `LLM_MAX_TOKENS` | 限制输出长度 | `3072` |
| `RAG_TOP_K` | 检索片段数 | `3` |
| `SESSION_TTL_HOURS` | 会话过期时间 | `2` |
| `LOG_LEVEL` | 日志级别 | `INFO` |

---

## 三、使用指南

### 界面布局

| 区域 | 功能 |
|------|------|
| **左栏** | 会话 ID、自动下发开关（双确认）、5 个快捷场景按钮、审计导出 |
| **中栏** | 对话区 — 管线状态条 + 命令代码块 + 校验告警 + RAG 来源标签 |
| **右栏** | 命令面板（复制/SSH下发）、执行结果（回显/诊断）、详情（意图/槽位/审计统计） |

### 操作流程

1. 在输入框用中文描述需求，例如：
   - "创建 VLAN 100 名字叫 finance"
   - "把 GE1/0/1 配成 Access 口加入 VLAN 10"
   - "配一条静态路由到 192.168.2.0/24 下一跳 10.1.1.1"
   - "查看当前所有 VLAN"
2. 系统自动执行：意图识别 → RAG 检索 → 命令合成 → 规则校验
3. 生成的命令显示在右栏，可一键复制
4. 如配置了 SSH，可点「SSH 下发」执行并查看回显验证结果

### SSH 下发

- **手动下发**：右栏命令面板 → 勾选确认 → 点击 SSH 下发
- **自动下发**：左栏勾选「自动 SSH 下发」+ 勾选确认 → 对话时自动执行

### 审计导出

左栏底部「导出审计 JSON」按钮，包含该会话全部对话与执行记录。

---

## 四、系统架构

```
┌───────────────────────────────────────────────┐
│         交互层（Web UI / RESTful API）         │
│   Markdown渲染 · 管线状态 · 审计统计          │
└───────────────────┬───────────────────────────┘
                    │ HTTP/JSON
┌───────────────────▼───────────────────────────┐
│          应用编排层（pipeline.py）              │
│   提示预扫描 · 并行检索 · 规则校验 · 审计写入 │
└──┬──────┬──────┬────────┬────────┬──────────┘
   │      │      │        │        │
┌──▼──┐┌─▼──┐┌─▼──┐┌───▼───┐┌──▼────┐┌───▼───────┐
│Guard││对话││RAG ││命令   ││规则   ││SSH 执行与 │
│扫描 ││理解││检索││合成   ││校验   ││回显验证   │
└─────┘└────┘└────┘└───────┘└───────┘└───────────┘
   │      │      │        │        │       │
┌──▼──────▼──────▼────────▼────────▼───────▼───┐
│  数据与外部资源层                              │
│  Chroma向量库 · SQLite/SHA-256审计 · LLM API · SSH │
└──────────────────────────────────────────────┘
```

### 核心技术栈

| 类别 | 技术 | 说明 |
|------|------|------|
| Web 框架 | FastAPI + Uvicorn | 异步路由，自动 Swagger 文档 |
| 大语言模型 | OpenAI 兼容 API | 通义、DeepSeek、智谱等均可 |
| 向量数据库 | Chroma 持久化 | 本地存储，18 文档 153 切片 |
| 文本嵌入 | Sentence-BERT | `paraphrase-multilingual-MiniLM-L12-v2`（384 维） |
| SSH 执行 | Netmiko | `hp_comware` 设备类型，配置/查询自动分段 |
| 审计日志 | SQLite WAL | 线程安全连接池，统计与导出接口 |
| 知识图谱 | JSON 定义 | 11 节点 13 边，按意图注入拓扑提示 |
| 前端 | HTML/JS + marked.js | 三栏布局，Markdown 渲染 |

---

## 五、知识库管理

知识库位于 `data/knowledge/`，当前包含 18 个 Markdown 文件（按默认切分参数生成 153 个向量切片）：

| 文件 | 覆盖场景 |
|------|----------|
| `h3c_vlan.md` | VLAN 创建/批量/命名、Access/Trunk/管理 VLAN |
| `h3c_interface_ip.md` | Vlan-interface IP、物理三层口、Loopback、Secondary IP |
| `h3c_acl_basic.md` | 基本/高级 ACL、协议端口过滤、VTY 线路 ACL |
| `h3c_route_static.md` | 静态路由、默认路由、浮动路由、黑洞路由、策略路由 PBR |
| `h3c_display_commands.md` | 60+ 条常用 display 命令（全类别） |
| `h3c_trunk_hybrid.md` | Trunk/Hybrid/Access 三种链路类型对比与切换 |
| `h3c_stp_rstp.md` | STP/RSTP/MSTP、根桥选举、边缘端口、BPDU 保护 |
| `h3c_dhcp.md` | DHCP Server/Relay、地址池、静态绑定、租约管理 |
| `h3c_device_manage.md` | SSH/Telnet 服务、NTP、SNMPv2c/v3、Syslog 日志 |
| `h3c_link_aggregation.md` | 静态/LACP 聚合、负载均衡、端口镜像 |
| `h3c_port_security.md` | 端口安全、MAC 限制、AAA 本地/RADIUS 认证 |
| `h3c_nat_config.md` | Easy IP、动态 NAT、静态 NAT、NAT Server 端口映射 |
| `h3c_ipv6.md` | IPv6 地址、IPv6 默认路由、OSPFv3 等 |
| `h3c_irf.md` | IRF 成员、IRF-Port 绑定、激活与重启提示 |
| `h3c_multicast.md` | 组播路由、PIM、IGMP 与 RP 配置 |
| `h3c_qos.md` | QoS Classifier/Behavior/Policy、CAR 限速 |
| `h3c_telemetry.md` | Telemetry 订阅、Sensor Group、gRPC Dial-out |
| `h3c_troubleshooting.md` | 常见故障排查流程（端口/VLAN/Trunk/DHCP/SSH） |

**扩充方法**：在 `data/knowledge/` 下新增 `.md` 文件，然后双击 `重建知识库.bat`。

---

## 六、批量评测（论文实验）

```powershell
# 基本评测（32 条用例）
python scripts/run_eval.py

# 有/无 RAG 对照实验
python scripts/run_eval.py --compare-no-rag --json-out eval/rag_compare.json

# 导出详细结果用于论文制表
python scripts/run_eval.py --json-out eval/last_run.json
```

输出指标：意图识别准确率（全局 + 按类别）、追问触发准确率、命令生成率、平均响应时间。

快速自检：

```powershell
# 不下发真实设备，用于检查关键流水线、提示注入扫描与审计链
python scripts/smoke_test.py

# 单元测试
python -m pytest
```

---

## 七、API 接口

| 路径 | 方法 | 功能 |
|------|------|------|
| `/` | GET | Web 主界面 |
| `/api/health` | GET | 系统状态 |
| `/api/config` | GET | 读取当前配置（密钥脱敏） |
| `/api/config` | PUT | 更新配置（立即生效 + 写入 .env） |
| `/api/chat` | POST | 对话（含意图识别、RAG、命令生成、可选自动下发） |
| `/api/execute` | POST | 手动 SSH 执行 |
| `/api/session/{id}/pending` | GET | 待下发命令列表 |
| `/api/session/{id}/reset` | POST | 重置会话 |
| `/api/session/{id}/audit` | GET | 导出会话审计 JSON |
| `/api/audit/stats` | GET | 审计统计摘要 |
| `/api/audit/recent` | GET | 最近对话记录 |
| `/api/knowledge/graph` | GET | 知识图谱 JSON |
| `/docs` | GET | Swagger UI |

---

## 八、项目结构

```
毕业设计/
├── 启动.bat                    # 一键启动
├── 重建知识库.bat              # 重建向量索引
├── 跑评测.bat                  # 批量评测
├── requirements.txt            # Python 依赖
├── .env.example                # 配置模板
│
├── app/
│   ├── __init__.py             # 全局 logging
│   ├── config.py               # Pydantic Settings（17 项）
│   ├── schemas.py              # 请求/响应模型（8 个）
│   ├── main.py                 # FastAPI 路由（13 端点，含前端设置 API）
│   └── services/
│       ├── pipeline.py         # 编排层：提示预扫描、并行检索、命令合成、校验与审计
│       ├── dialogue.py         # 意图理解 + 命令合成
│       ├── llm_client.py       # LLM 客户端：重试 + 四步 JSON 解析
│       ├── rag_service.py      # Chroma 语义检索
│       ├── command_validator.py # 高危命令校验（8 硬阻断 + 3 软警告）
│       ├── rule_engine.py      # 配置依赖规则分析
│       ├── ssh_executor.py     # Netmiko SSH 执行
│       ├── echo_verify.py      # 回显判定（12 失败模式 + 6 成功信号）
│       ├── session_store.py    # 会话管理（TTL + LRU）
│       ├── audit_log.py        # SQLite 审计（WAL + 统计）
│       └── knowledge_graph.py  # 知识图谱（11 节点 13 边）
│
├── static/index.html           # Web 前端
├── data/
│   ├── knowledge/              # RAG 源文件（18 个 .md）
│   ├── knowledge_graph.json    # 知识图谱定义
│   ├── chroma_db/              # 向量库（自动生成）
│   └── audit.db                # 审计库（自动生成）
├── scripts/
│   ├── ingest_knowledge.py     # 知识库构建脚本
│   └── run_eval.py             # 批量评测脚本
└── eval/dialog_cases.json      # 评测用例（32 条）
```

---

## 九、安全设计

- **双层命令校验**：`command_validator` 对 `reboot`、`reset saved-configuration` 等 8 类高危命令硬阻断；`rule_engine` 对 VLAN 依赖、Trunk/Access 冲突、ACL 编号范围等软警告
- **SSH 双确认机制**：自动下发需同时勾选两个确认项
- **审计全程留痕**：每轮对话和每次 SSH 执行均写入 SQLite，支持 JSON 导出
- `.env` 含密钥和密码，已在 `.gitignore` 中排除
- 提交毕设材料时删除 `.env` 和 `.venv` 目录

---

## 十、常见问题

**Q: 启动后显示 `LLM 未配置`**
A: 点击右上角 ⚙ 设置按钮，在弹窗中填写 API Key 后保存即可。

**Q: RAG 片段数为 0**
A: 双击 `重建知识库.bat` 或运行 `python scripts/ingest_knowledge.py`。

**Q: SSH 连接失败**
A: 点击右上角 ⚙ 设置按钮，检查 SSH 主机、用户名、密码是否正确，确保设备 SSH 可达。不配置 SSH 不影响命令生成功能。

**Q: 模型返回 JSON 解析错误**
A: 在 `.env` 中设 `LLM_FAST_MODE=false` 或增大 `LLM_MAX_TOKENS`。

**Q: 首次启动很慢**
A: 首次需下载嵌入模型（约 100MB），后续使用缓存。可设 `SENTENCE_TRANSFORMERS_HOME` 指定缓存目录。

---

## 手动安装（命令行方式）

如果不想用 `启动.bat`，可以手动操作：

```powershell
# 1. 进入项目目录
git clone https://github.com/swordking-zyh/graduation-project-netassist.git
cd graduation-project-netassist

# 2. 创建虚拟环境并安装依赖
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt

# 3. 配置环境变量
copy .env.example .env
notepad .env    # 填写 LLM_API_KEY

# 4. 构建知识库
$env:PYTHONPATH = (Get-Location).Path
python scripts/ingest_knowledge.py

# 5. 启动
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

浏览器打开 `http://127.0.0.1:8000`，Swagger 文档访问 `http://127.0.0.1:8000/docs`。
