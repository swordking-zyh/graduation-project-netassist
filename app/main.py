import asyncio
import json
import re
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles

from app.config import ROOT, settings
from app.schemas import (
    ChatRequest,
    ChatResponse,
    ConfigRead,
    ConfigUpdate,
    ExecuteRequest,
    ExecuteResponse,
    PendingResponse,
    SessionResetResponse,
)
from app.services.audit_log import (
    fetch_by_trace,
    fetch_recent_turns,
    fetch_session_audit,
    get_statistics,
    init_db,
    log_execution,
    verify_all,
    verify_chain,
)
from app.services.command_validator import validate_commands
from app.services.echo_verify import (
    analyze_comware_output,
    build_execution_analysis_report,
    diagnose_failure,
)
from app.services.knowledge_graph import get_full_graph
from app.services.llm_client import close_http_client, get_llm_metrics
from app.services.pipeline import run_chat_turn, run_chat_turn_streaming
from app.services.rag_service import rag_chunk_count, warm_up
from app.services.session_store import active_session_count, get_session, reset_session
from app.services.ssh_executor import execute_on_device


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    # 真预热：即便向量库为空，也加载 embedding 模型权重，避免首请求承担冷启动开销
    try:
        await asyncio.to_thread(warm_up)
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
    allow_credentials=False,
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
    """系统体检报告：LLM/SSH/RAG/审计/性能 五维状态。"""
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
        "version": "1.1.0",
        "llm": {
            "configured": has_llm,
            "model": settings.llm_model,
            "fast_mode": settings.llm_fast_mode,
            "domestic_endpoint_hint": domestic,
            "metrics": get_llm_metrics(),
        },
        "rag": {
            "chunks": chunks,
            "top_k": settings.rag_top_k,
            "distance_threshold": settings.rag_distance_threshold,
            "hint": "运行 python scripts/ingest_knowledge.py 构建向量库" if chunks == 0 else None,
        },
        "ssh": {
            "configured": has_ssh,
            "device_type": settings.ssh_device_type,
        },
        "session": {
            "active": active_session_count(),
            "ttl_hours": settings.session_ttl_hours,
            "max": settings.max_sessions,
        },
        "audit": {
            "db_path": settings.audit_db_path,
            "hash_chain_enabled": settings.audit_hash_chain,
            "redact_sensitive": settings.audit_redact_sensitive,
        },
        "pipeline": {
            "parallel_understand_retrieve": settings.pipeline_parallel and not settings.llm_fast_mode,
        },
    }


@app.get("/api/config", response_model=ConfigRead)
async def get_config():
    key = settings.llm_api_key
    hint = ""
    if key:
        hint = key[:3] + "***" + key[-3:] if len(key) > 8 else "***"
    return ConfigRead(
        llm_api_key_set=bool(key),
        llm_api_key_hint=hint,
        llm_base_url=settings.llm_base_url,
        llm_model=settings.llm_model,
        ssh_host=settings.ssh_host,
        ssh_port=settings.ssh_port,
        ssh_username=settings.ssh_username,
        ssh_password_set=bool(settings.ssh_password),
        ssh_device_type=settings.ssh_device_type,
    )


def _persist_env(updates: dict[str, str]) -> None:
    """Write changed key=value pairs back to the .env file."""
    env_path = ROOT / ".env"
    if env_path.is_file():
        lines = env_path.read_text(encoding="utf-8").splitlines()
    else:
        example = ROOT / ".env.example"
        lines = example.read_text(encoding="utf-8").splitlines() if example.is_file() else []

    remaining = dict(updates)
    new_lines: list[str] = []
    for line in lines:
        stripped = line.strip()
        if stripped and not stripped.startswith("#"):
            m = re.match(r"^([A-Za-z_][A-Za-z0-9_]*)=", stripped)
            if m and m.group(1) in remaining:
                new_lines.append(f"{m.group(1)}={remaining.pop(m.group(1))}")
                continue
        new_lines.append(line)

    for k, v in remaining.items():
        new_lines.append(f"{k}={v}")

    env_path.write_text("\n".join(new_lines) + "\n", encoding="utf-8")


@app.put("/api/config")
async def update_config(body: ConfigUpdate):
    field_map = {
        "llm_api_key": "LLM_API_KEY",
        "llm_base_url": "LLM_BASE_URL",
        "llm_model": "LLM_MODEL",
        "ssh_host": "SSH_HOST",
        "ssh_port": "SSH_PORT",
        "ssh_username": "SSH_USERNAME",
        "ssh_password": "SSH_PASSWORD",
        "ssh_device_type": "SSH_DEVICE_TYPE",
    }
    env_updates: dict[str, str] = {}
    for field, env_key in field_map.items():
        val = getattr(body, field, None)
        if val is not None:
            setattr(settings, field, val)
            env_updates[env_key] = str(val)

    if env_updates:
        await asyncio.to_thread(_persist_env, env_updates)

    return {"ok": True, "message": "配置已更新并保存", "updated_keys": list(env_updates.keys())}


@app.get("/api/knowledge/graph")
async def knowledge_graph():
    """简化知识图谱（JSON），供论文插图或前端展示。"""
    return get_full_graph()


@app.get("/api/audit/stats")
async def audit_stats():
    """审计数据库统计摘要（论文实验用）。"""
    return await asyncio.to_thread(get_statistics)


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


@app.get("/api/audit/trace/{trace_id}")
async def audit_by_trace(trace_id: str):
    """按 trace_id 拉取一次对话相关的所有审计记录（含执行）。"""
    return await asyncio.to_thread(fetch_by_trace, trace_id)


@app.get("/api/audit/verify")
async def audit_verify(table: str | None = None):
    """校验审计哈希链完整性。

    table 可选 'chat_turns' 或 'executions'；不传则校验全部。
    返回 ok=True 表示链未被篡改；ok=False 时 tampered_ids 给出首个被改写的记录 ID。
    """
    if table:
        return await asyncio.to_thread(verify_chain, table)
    return await asyncio.to_thread(verify_all)


@app.post("/api/chat", response_model=ChatResponse)
async def chat(body: ChatRequest):
    try:
        auto = bool(body.auto_execute_ssh and body.confirm_auto_execute)
        data = await run_chat_turn(body.session_id, body.message, auto_execute_ssh=auto)
        return ChatResponse(**data)
    except RuntimeError as e:
        raise HTTPException(status_code=503, detail=str(e)) from e
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e)) from e
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"处理失败: {e}") from e


@app.post("/api/chat/stream")
async def chat_stream(body: ChatRequest):
    """流式对话接口（Server-Sent Events）。

    每个流水线阶段开始/完成时即推送一条事件，前端可实时点亮流水线条；最后一条
    事件 type=="final"，payload 即标准 ChatResponse。

    事件格式（SSE）：
        event: stage|trace|final|error
        data: <JSON>
        \\n\\n
    """
    auto = bool(body.auto_execute_ssh and body.confirm_auto_execute)

    async def _gen():
        try:
            async for ev in run_chat_turn_streaming(
                body.session_id, body.message, auto_execute_ssh=auto,
            ):
                ev_type = ev.get("type", "stage")
                yield f"event: {ev_type}\ndata: {json.dumps(ev, ensure_ascii=False)}\n\n"
        except RuntimeError as e:
            yield f"event: error\ndata: {json.dumps({'message': str(e), 'kind': 'runtime'}, ensure_ascii=False)}\n\n"
        except ValueError as e:
            yield f"event: error\ndata: {json.dumps({'message': str(e), 'kind': 'value'}, ensure_ascii=False)}\n\n"
        except Exception as e:  # noqa: BLE001
            yield f"event: error\ndata: {json.dumps({'message': f'处理失败: {e}', 'kind': 'unknown'}, ensure_ascii=False)}\n\n"

    return StreamingResponse(
        _gen(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache, no-transform",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",  # 阻止反代缓冲
        },
    )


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
            echo_analysis_report=None,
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
            echo_analysis_report=None,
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
        echo_rep = None
        if body.with_echo_report:
            echo_rep = await build_execution_analysis_report(
                body.commands,
                output or "",
                state.last_intent or "unknown",
                dict(state.slots),
                "unknown",
                [],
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
            echo_analysis_report=echo_rep,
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

    echo_rep = None
    if body.with_echo_report:
        echo_rep = await build_execution_analysis_report(
            body.commands,
            output,
            intent,
            slots,
            v_status,
            v_reasons,
            diagnosis,
            None,
        )

    return ExecuteResponse(
        ok=exec_ok,
        output=output,
        error=err_msg,
        verification_status=v_status,
        verification_reasons=v_reasons,
        diagnosis=diagnosis,
        echo_analysis_report=echo_rep,
    )
