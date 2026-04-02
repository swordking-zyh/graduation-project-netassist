from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.config import ROOT, settings
from app.schemas import (
    ChatRequest,
    ChatResponse,
    ExecuteRequest,
    ExecuteResponse,
    PendingResponse,
    SessionResetResponse,
)
from app.services.command_validator import validate_commands
from app.services.pipeline import run_chat_turn
from app.services.rag_service import rag_chunk_count
from app.services.session_store import get_session, reset_session
from app.services.ssh_executor import execute_on_device

app = FastAPI(title="大语言模型增强的网络配置助手", version="0.3.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

static_dir = ROOT / "static"
if static_dir.is_dir():
    app.mount("/static", StaticFiles(directory=str(static_dir)), name="static")


@app.get("/")
async def index_page():
    index = static_dir / "index.html"
    if index.is_file():
        return FileResponse(str(index))
    return {"message": "请访问 /docs 查看 API；或添加 static/index.html"}


@app.get("/api/health")
async def health():
    has_llm = bool(settings.llm_api_key)
    has_ssh = bool(settings.ssh_host and settings.ssh_username)
    chunks = rag_chunk_count()
    return {
        "ok": True,
        "llm_configured": has_llm,
        "ssh_configured": has_ssh,
        "rag_chunks": chunks,
        "rag_hint": "运行 python scripts/ingest_knowledge.py 构建向量库" if chunks == 0 else None,
    }


@app.post("/api/chat", response_model=ChatResponse)
async def chat(body: ChatRequest):
    try:
        data = await run_chat_turn(body.session_id, body.message)
        return ChatResponse(**data)
    except RuntimeError as e:
        raise HTTPException(status_code=503, detail=str(e)) from e
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e)) from e
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"处理失败: {e}") from e


@app.get("/api/session/{session_id}/pending", response_model=PendingResponse)
async def pending_commands(session_id: str):
    state = get_session(session_id)
    return PendingResponse(session_id=session_id, commands=list(state.pending_commands))


@app.post("/api/session/{session_id}/reset", response_model=SessionResetResponse)
async def reset_session_route(session_id: str):
    reset_session(session_id)
    return SessionResetResponse(session_id=session_id)


@app.post("/api/execute", response_model=ExecuteResponse)
async def execute(body: ExecuteRequest):
    if not body.confirm:
        return ExecuteResponse(ok=False, output="", error="请设置 confirm=true 以确认下发。")
    allowed, warnings = validate_commands(body.commands)
    if not allowed:
        return ExecuteResponse(
            ok=False,
            output="",
            error="命令未通过安全校验，已禁止下发：" + "；".join(warnings),
        )
    ok, output, err = await execute_on_device(body.commands)
    if not ok:
        return ExecuteResponse(ok=False, output=output or "", error=err or "执行失败")
    state = get_session(body.session_id)
    state.history.append({"role": "system", "content": f"[SSH 执行结果]\n{output}"})
    return ExecuteResponse(ok=True, output=output, error=None)
