import asyncio
from contextlib import asynccontextmanager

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
from app.services.audit_log import fetch_recent_turns, fetch_session_audit, init_db, log_execution
from app.services.command_validator import validate_commands
from app.services.echo_verify import analyze_comware_output, diagnose_failure
from app.services.knowledge_graph import get_full_graph
from app.services.pipeline import run_chat_turn
from app.services.llm_client import close_http_client
from app.services.rag_service import rag_chunk_count, retrieve
from app.services.session_store import get_session, reset_session
from app.services.ssh_executor import execute_on_device


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    try:
        await asyncio.to_thread(retrieve, "__warmup__", 1)
    except Exception:
        pass
    yield
    await close_http_client()


app = FastAPI(
    title="大语言模型增强的网络配置助手",
    version="1.0.0",
    description="毕业设计成品：RAG + 规则引擎 + 简化知识图谱 + SSH + 回显验证与诊断 + SQLite 审计",
    lifespan=lifespan,
)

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
    base = (settings.llm_base_url or "").lower()
    domestic = any(
        x in base
        for x in (
            "aliyuncs.com",
            "bigmodel.cn",
            "deepseek.com",
            "volces.com",
            "baidu.com",
            "tencentcloud.com",
        )
    )
    return {
        "ok": True,
        "version": "1.0.0",
        "llm_configured": has_llm,
        "llm_domestic_endpoint_hint": domestic,
        "llm_fast_mode": settings.llm_fast_mode,
        "rag_top_k": settings.rag_top_k,
        "ssh_configured": has_ssh,
        "rag_chunks": chunks,
        "audit_db": settings.audit_db_path,
        "rag_hint": "运行 python scripts/ingest_knowledge.py 构建向量库" if chunks == 0 else None,
    }


@app.get("/api/knowledge/graph")
async def knowledge_graph():
    """简化知识图谱（JSON），供论文插图或前端展示。"""
    return get_full_graph()


@app.get("/api/audit/recent")
async def audit_recent(limit: int = 30):
    """最近对话审计记录（脱敏：不含密钥）。"""
    if limit > 200:
        limit = 200
    return {"turns": await asyncio.to_thread(fetch_recent_turns, limit)}


@app.get("/api/session/{session_id}/audit")
async def session_audit(session_id: str):
    """导出单会话全部对话与执行记录，便于上交材料与复查。"""
    return await asyncio.to_thread(fetch_session_audit, session_id)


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
        return ExecuteResponse(
            ok=False,
            output="",
            error="请设置 confirm=true 以确认下发。",
            verification_status=None,
            verification_reasons=None,
            diagnosis=None,
        )
    allowed, warnings = validate_commands(body.commands)
    if not allowed:
        await asyncio.to_thread(
            log_execution,
            body.session_id,
            body.commands,
            "",
            False,
            None,
            None,
            None,
            "安全校验未通过：" + "；".join(warnings),
        )
        return ExecuteResponse(
            ok=False,
            output="",
            error="命令未通过安全校验，已禁止下发：" + "；".join(warnings),
            verification_status=None,
            verification_reasons=None,
            diagnosis=None,
        )

    ssh_ok, output, err = await execute_on_device(body.commands)
    state = get_session(body.session_id)
    intent = state.last_intent or "unknown"
    slots = dict(state.slots)

    if not ssh_ok:
        await asyncio.to_thread(
            log_execution,
            body.session_id,
            body.commands,
            output or "",
            False,
            None,
            None,
            None,
            err,
        )
        return ExecuteResponse(
            ok=False,
            output=output or "",
            error=err or "执行失败",
            verification_status=None,
            verification_reasons=None,
            diagnosis=None,
        )

    v_status, v_reasons = analyze_comware_output(output, body.commands)
    diagnosis: str | None = None
    if v_status == "failure" and settings.llm_api_key:
        diagnosis = await diagnose_failure(body.commands, output, intent, slots)

    hist = f"[SSH 执行结果]\n{output}\n[回显判定] {v_status}"
    if v_reasons:
        hist += "\n[判定依据] " + "; ".join(v_reasons)
    if diagnosis:
        hist += f"\n[诊断与修正建议]\n{diagnosis}"
    state.history.append({"role": "system", "content": hist})

    await asyncio.to_thread(
        log_execution,
        body.session_id,
        body.commands,
        output,
        True,
        v_status,
        v_reasons,
        diagnosis,
        None,
    )

    exec_ok = v_status != "failure"
    err_msg = None
    if not exec_ok:
        err_msg = "设备回显表明命令可能未成功执行，请查看 output 与 diagnosis。"

    return ExecuteResponse(
        ok=exec_ok,
        output=output,
        error=err_msg,
        verification_status=v_status,
        verification_reasons=v_reasons,
        diagnosis=diagnosis,
    )
