from typing import Any

from pydantic import BaseModel, Field


class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=8000)
    session_id: str = Field(default="default", max_length=128)


class ChatResponse(BaseModel):
    session_id: str
    reply: str
    intent: str | None = None
    slots: dict[str, Any] | None = None
    needs_clarification: bool = False
    generated_commands: list[str] | None = None
    validation_warnings: list[str] | None = None
    rag_sources: list[str] | None = None


class ExecuteRequest(BaseModel):
    session_id: str = Field(default="default", max_length=128)
    commands: list[str] = Field(..., min_length=1)
    confirm: bool = False


class ExecuteResponse(BaseModel):
    """ok：SSH 下发成功且回显未判为 failure 时为 True；详见 verification_status。"""
    ok: bool
    output: str
    error: str | None = None
    verification_status: str | None = None
    verification_reasons: list[str] | None = None
    diagnosis: str | None = None


class PendingResponse(BaseModel):
    session_id: str
    commands: list[str]


class SessionResetResponse(BaseModel):
    session_id: str
    ok: bool = True
    message: str = "会话已清除"
