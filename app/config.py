from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=ROOT / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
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

    # 性能：复用连接见 llm_client；True 时「理解+生成」合并为 1 次 LLM 调用（约省一半往返）
    llm_fast_mode: bool = False
    # 限制输出 token，0 表示不限制；设为 2048～4096 可略加快尾段生成
    llm_max_tokens: int = 0

    # 审计与设备元数据（论文「可审计 / 版本适配」）
    audit_db_path: str = str(ROOT / "data" / "audit.db")
    device_series: str = ""
    comware_version_hint: str = ""


settings = Settings()
