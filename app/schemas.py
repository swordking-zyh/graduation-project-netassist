from typing import Any

from pydantic import BaseModel, Field


class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=8000)
    session_id: str = Field(default="default", max_length=128)
    # 生成配置命令后是否自动 SSH 下发（须同时 confirm_auto_execute）
    auto_execute_ssh: bool = False
    confirm_auto_execute: bool = False


class ChatResponse(BaseModel):
    session_id: str
    reply: str
    intent: str | None = None
    slots: dict[str, Any] | None = None
    needs_clarification: bool = False
    generated_commands: list[str] | None = None
    validation_warnings: list[str] | None = None
    rag_sources: list[str] | None = None
    ssh_auto_executed: bool = False
    ssh_raw_output: str | None = None
    echo_analysis_report: str | None = None  # 自动下发或接口要求时的结构化回显分析
    # —— 可观测性增强 ————————————————————————————————————
    trace_id: str | None = None
    stage_timings: dict[str, float] | None = None  # 各阶段耗时（秒）
    rag_avg_distance: float | None = None  # RAG 检索平均距离（越小越相关）
    prompt_guard: dict[str, Any] | None = None  # 提示注入扫描结果


class ExecuteRequest(BaseModel):
    session_id: str = Field(default="default", max_length=128)
    commands: list[str] = Field(..., min_length=1)
    confirm: bool = False
    # 是否在回显基础上生成 LLM 结构化分析报告（额外一次调用）
    with_echo_report: bool = False


class ExecuteResponse(BaseModel):
    """ok：SSH 下发成功且回显未判为 failure 时为 True；详见 verification_status。"""
    ok: bool
    output: str
    error: str | None = None
    verification_status: str | None = None
    verification_reasons: list[str] | None = None
    diagnosis: str | None = None
    echo_analysis_report: str | None = None


class PendingResponse(BaseModel):
    session_id: str
    commands: list[str]


class SessionResetResponse(BaseModel):
    session_id: str
    ok: bool = True
    message: str = "会话已清除"


class ConfigRead(BaseModel):
    llm_api_key_set: bool
    llm_api_key_hint: str = ""
    llm_base_url: str = ""
    llm_model: str = ""
    ssh_host: str = ""
    ssh_port: int = 22
    ssh_username: str = ""
    ssh_password_set: bool = False
    ssh_device_type: str = "hp_comware"


class ConfigUpdate(BaseModel):
    llm_api_key: str | None = None
    llm_base_url: str | None = None
    llm_model: str | None = None
    ssh_host: str | None = None
    ssh_port: int | None = None
    ssh_username: str | None = None
    ssh_password: str | None = None
    ssh_device_type: str | None = None
