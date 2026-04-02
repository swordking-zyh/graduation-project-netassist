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
    rag_top_k: int = 5

    embedding_model: str = "paraphrase-multilingual-MiniLM-L12-v2"

    # 审计与设备元数据（论文「可审计 / 版本适配」）
    audit_db_path: str = str(ROOT / "data" / "audit.db")
    device_series: str = ""
    comware_version_hint: str = ""


settings = Settings()
