import sys
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

if getattr(sys, "frozen", False):
    ROOT = Path(sys.executable).resolve().parent
else:
    ROOT = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=ROOT / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
        validate_assignment=True,
    )

    llm_api_key: str = ""
    # 默认指向阿里云百炼「OpenAI 兼容」北京端点；可通过 .env 改为智谱、DeepSeek、火山等
    llm_base_url: str = "https://dashscope.aliyuncs.com/compatible-mode/v1"
    llm_model: str = "qwen-plus"

    ssh_host: str = ""
    ssh_port: int = 22
    ssh_username: str = ""
    ssh_password: str = ""
    ssh_device_type: str = "hp_comware"

    chroma_path: str = str(ROOT / "data" / "chroma_db")
    knowledge_dir: str = str(ROOT / "data" / "knowledge")
    rag_collection: str = "h3c_comware_v7"
    # 检索条数越少越快，一般 3～5
    rag_top_k: int = 3

    embedding_model: str = "paraphrase-multilingual-MiniLM-L12-v2"
    # RAG 相关性阈值：检索结果距离超过该值视为噪声并丢弃（cosine distance，0 表示不过滤）
    rag_distance_threshold: float = 1.2
    # 慢速模式下，意图理解与 RAG 检索是否并行（仅 LLM_FAST_MODE=False 生效）
    pipeline_parallel: bool = True

    # 性能：复用连接见 llm_client；True 时「理解+生成」合并为 1 次 LLM 调用（约省一半往返）
    llm_fast_mode: bool = False
    # 限制输出 token，0 表示不限制；设为 2048～4096 可略加快尾段生成
    llm_max_tokens: int = 0
    # 滚动统计最近 N 次 LLM 调用耗时（用于 /api/health 暴露 p50/p95）
    llm_metrics_window: int = 50

    # 审计与设备元数据（论文「可审计 / 版本适配」）
    audit_db_path: str = str(ROOT / "data" / "audit.db")
    device_series: str = ""
    comware_version_hint: str = ""
    # 审计完整性保护：开启后每条记录附 SHA-256 哈希链，可被 /api/audit/verify 校验
    audit_hash_chain: bool = True
    # 审计敏感字段脱敏：对密码 / IP 等做正则脱敏后再入库
    audit_redact_sensitive: bool = True

    # 会话生命周期管理：超过 ttl 小时未活跃的会话自动回收，max_sessions 限制内存中最大会话数
    session_ttl_hours: int = 2
    max_sessions: int = 200

    # 日志级别
    log_level: str = "INFO"


settings = Settings()
