"""SQLite 审计：对话轮次与 SSH 执行记录。

本模块在原版基础上引入三层信息安全增强：
1. **trace_id 全链路串联**：每轮对话生成唯一 ID，贯穿对话/执行/日志。
2. **敏感字段脱敏**（settings.audit_redact_sensitive）：密码、token、IP 落库前正则替换。
3. **审计哈希链**（settings.audit_hash_chain）：每条记录的 record_hash 由
   `prev_hash + 当前业务字段` 经 SHA-256 派生；任一字段被改写都会导致后续所有
   record_hash 校验失败，可被 verify_chain() 检测，实现「可审计 + 不可篡改」。

哈希链思想类似区块链中区块头之间的指针链接，但不引入共识/分布式开销，是单机
原型可承担的最小完整性保护。论文中可作为「纵深防御第四层 — 执行留痕」的实现证据。
"""
from __future__ import annotations

import hashlib
import json
import logging
import re
import sqlite3
import threading
from contextlib import contextmanager
from pathlib import Path

from app.config import settings

logger = logging.getLogger(__name__)

_lock = threading.Lock()
_local = threading.local()

# 当前哈希链尾部（每张表一份），延迟初始化
_chain_heads: dict[str, str] = {}


# ── 敏感信息脱敏 ───────────────────────────────────────────────────────
_REDACT_RULES: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"(password|passwd|pwd|secret|token|api[_-]?key)\s*[:=：]\s*\S+", re.I),
     r"\1=***"),
    (re.compile(r"(密码|口令|密钥|令牌)\s*[:=：是为]\s*\S+"),
     r"\1=***"),
    # IPv4 地址（保留前两段，便于排错；私网仍部分可见）
    (re.compile(r"\b(\d{1,3}\.\d{1,3})\.\d{1,3}\.\d{1,3}\b"),
     r"\1.x.x"),
    # MAC 地址
    (re.compile(r"\b([0-9A-Fa-f]{2}[:-]){5}[0-9A-Fa-f]{2}\b"),
     "**:**:**:**:**:**"),
]


def _redact(text: str | None) -> str:
    """对文本做脱敏；未启用脱敏或文本为空时直接返回原值。"""
    if not text:
        return text or ""
    if not settings.audit_redact_sensitive:
        return text
    out = text
    for pat, repl in _REDACT_RULES:
        out = pat.sub(repl, out)
    return out


# ── 数据库连接 ─────────────────────────────────────────────────────────
_REQUIRED_COLUMNS = {
    "chat_turns": ("trace_id", "guard_flags_json", "prev_hash", "record_hash"),
    "executions": ("trace_id", "prev_hash", "record_hash"),
}


def _ensure_schema(conn: sqlite3.Connection) -> None:
    """对老库做幂等的 schema 升级 — 每个新建连接首次使用时调用。

    分三步执行（顺序不能颠倒）：
      1) CREATE TABLE IF NOT EXISTS：建库时初始化全部列；老库不会改动。
      2) ALTER TABLE ADD COLUMN：对老库补齐新增的列（trace_id / hash 等）；
         try/except 容忍列已存在的情况。
      3) CREATE INDEX IF NOT EXISTS：在确认列存在后再建索引，否则
         `idx_turns_trace ON chat_turns(trace_id)` 会因列缺失而报错。
    """
    # —— 1) 基础表（仅新库生效）——————————————————————————
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS chat_turns (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            trace_id TEXT,
            session_id TEXT NOT NULL,
            user_message TEXT,
            assistant_reply TEXT,
            intent TEXT,
            slots_json TEXT,
            commands_json TEXT,
            rag_sources_json TEXT,
            guard_flags_json TEXT,
            needs_clarification INTEGER DEFAULT 0,
            prev_hash TEXT,
            record_hash TEXT,
            created_at TEXT DEFAULT (datetime('now', 'localtime'))
        );
        CREATE TABLE IF NOT EXISTS executions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            trace_id TEXT,
            session_id TEXT NOT NULL,
            commands_json TEXT,
            output TEXT,
            ssh_ok INTEGER,
            verification_status TEXT,
            verification_reasons_json TEXT,
            diagnosis TEXT,
            error TEXT,
            prev_hash TEXT,
            record_hash TEXT,
            created_at TEXT DEFAULT (datetime('now', 'localtime'))
        );
        CREATE INDEX IF NOT EXISTS idx_turns_session ON chat_turns(session_id);
        CREATE INDEX IF NOT EXISTS idx_exec_session  ON executions(session_id);
        """
    )
    # —— 2) 补齐缺失的列（对老库特别重要）——————————————————
    for tbl, cols in _REQUIRED_COLUMNS.items():
        for col in cols:
            try:
                conn.execute(f"ALTER TABLE {tbl} ADD COLUMN {col} TEXT")
            except sqlite3.OperationalError:
                pass
    # —— 3) 列已就绪后再建依赖列的索引 ————————————————————
    conn.executescript(
        """
        CREATE INDEX IF NOT EXISTS idx_turns_trace ON chat_turns(trace_id);
        CREATE INDEX IF NOT EXISTS idx_exec_trace  ON executions(trace_id);
        """
    )
    conn.commit()


@contextmanager
def _get_conn():
    """每线程复用一个 SQLite 连接，并在首次使用时自动升级 schema。"""
    conn = getattr(_local, "conn", None)
    if conn is None:
        path = Path(settings.audit_db_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(str(path), check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL")
        # 关键：每个新连接首次使用前都做一次幂等升级，
        # 这样即便 lifespan 未触发（如 pytest 直接构造 TestClient），
        # 老 audit.db 仍能自动补齐新增的列。
        _ensure_schema(conn)
        _local.conn = conn
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise


# ── 哈希链 ─────────────────────────────────────────────────────────────
GENESIS_HASH = "0" * 64


def _compute_hash(prev_hash: str, payload: dict) -> str:
    """SHA-256(prev_hash || canonical_json(payload))。"""
    canonical = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    h = hashlib.sha256()
    h.update(prev_hash.encode("utf-8"))
    h.update(canonical.encode("utf-8"))
    return h.hexdigest()


def _load_chain_head(table: str) -> str:
    """读取该表最后一条记录的 record_hash 作为新一条的 prev_hash。"""
    if table in _chain_heads:
        return _chain_heads[table]
    with _get_conn() as c:
        try:
            row = c.execute(
                f"SELECT record_hash FROM {table} ORDER BY id DESC LIMIT 1"
            ).fetchone()
        except sqlite3.OperationalError:
            row = None
    head = (row["record_hash"] if row and row["record_hash"] else GENESIS_HASH)
    _chain_heads[table] = head
    return head


# ── 表结构与初始化 ─────────────────────────────────────────────────────
def init_db() -> None:
    """显式触发首次连接，间接调用 _ensure_schema。"""
    with _lock, _get_conn() as _c:
        _ = _c
    logger.info("审计数据库已初始化: %s (hash_chain=%s, redact=%s)",
                settings.audit_db_path, settings.audit_hash_chain, settings.audit_redact_sensitive)


# ── 写入：对话轮次 ────────────────────────────────────────────────────
def log_chat_turn(
    session_id: str,
    user_message: str,
    assistant_reply: str,
    intent: str | None,
    slots: dict | None,
    commands: list[str] | None,
    rag_sources: list[str] | None,
    needs_clarification: bool,
    trace_id: str | None = None,
    guard_flags: dict | None = None,
) -> None:
    user_msg = _redact(user_message)
    reply = _redact(assistant_reply)
    cmd_list = [_redact(c) for c in (commands or [])]
    payload = {
        "trace_id": trace_id or "",
        "session_id": session_id,
        "user_message": user_msg,
        "assistant_reply": reply,
        "intent": intent or "",
        "slots": slots or {},
        "commands": cmd_list,
        "rag_sources": rag_sources or [],
        "guard_flags": guard_flags or {},
        "needs_clarification": bool(needs_clarification),
    }
    with _lock:
        prev = _load_chain_head("chat_turns") if settings.audit_hash_chain else ""
        rec_hash = _compute_hash(prev, payload) if settings.audit_hash_chain else ""
        with _get_conn() as c:
            c.execute(
                """INSERT INTO chat_turns
                (trace_id, session_id, user_message, assistant_reply, intent, slots_json,
                 commands_json, rag_sources_json, guard_flags_json, needs_clarification,
                 prev_hash, record_hash)
                VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
                (
                    trace_id or "",
                    session_id,
                    user_msg,
                    reply,
                    intent or "",
                    json.dumps(slots or {}, ensure_ascii=False),
                    json.dumps(cmd_list, ensure_ascii=False),
                    json.dumps(rag_sources or [], ensure_ascii=False),
                    json.dumps(guard_flags or {}, ensure_ascii=False),
                    1 if needs_clarification else 0,
                    prev,
                    rec_hash,
                ),
            )
        if settings.audit_hash_chain:
            _chain_heads["chat_turns"] = rec_hash
    logger.debug("审计 chat_turn: trace=%s intent=%s hash=%s", trace_id, intent, rec_hash[:12])


# ── 写入：SSH 执行 ─────────────────────────────────────────────────────
def log_execution(
    session_id: str,
    commands: list[str],
    output: str,
    ssh_ok: bool,
    verification_status: str | None,
    verification_reasons: list[str] | None,
    diagnosis: str | None,
    error: str | None,
    trace_id: str | None = None,
) -> None:
    cmd_list = [_redact(c) for c in (commands or [])]
    out_text = _redact(output)
    diag = _redact(diagnosis or "")
    err = _redact(error or "")
    payload = {
        "trace_id": trace_id or "",
        "session_id": session_id,
        "commands": cmd_list,
        "output": out_text,
        "ssh_ok": bool(ssh_ok),
        "verification_status": verification_status or "",
        "verification_reasons": verification_reasons or [],
        "diagnosis": diag,
        "error": err,
    }
    with _lock:
        prev = _load_chain_head("executions") if settings.audit_hash_chain else ""
        rec_hash = _compute_hash(prev, payload) if settings.audit_hash_chain else ""
        with _get_conn() as c:
            c.execute(
                """INSERT INTO executions
                (trace_id, session_id, commands_json, output, ssh_ok, verification_status,
                 verification_reasons_json, diagnosis, error, prev_hash, record_hash)
                VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
                (
                    trace_id or "",
                    session_id,
                    json.dumps(cmd_list, ensure_ascii=False),
                    out_text,
                    1 if ssh_ok else 0,
                    verification_status or "",
                    json.dumps(verification_reasons or [], ensure_ascii=False),
                    diag,
                    err,
                    prev,
                    rec_hash,
                ),
            )
        if settings.audit_hash_chain:
            _chain_heads["executions"] = rec_hash
    logger.debug("审计 execution: trace=%s ok=%s status=%s hash=%s",
                 trace_id, ssh_ok, verification_status, rec_hash[:12])


# ── 读取 ───────────────────────────────────────────────────────────────
def fetch_session_audit(session_id: str) -> dict:
    with _lock, _get_conn() as c:
        turns = [
            dict(row)
            for row in c.execute(
                "SELECT * FROM chat_turns WHERE session_id = ? ORDER BY id",
                (session_id,),
            )
        ]
        execs = [
            dict(row)
            for row in c.execute(
                "SELECT * FROM executions WHERE session_id = ? ORDER BY id",
                (session_id,),
            )
        ]
    return {"session_id": session_id, "chat_turns": turns, "executions": execs}


def fetch_recent_turns(limit: int = 30) -> list[dict]:
    with _lock, _get_conn() as c:
        rows = c.execute(
            "SELECT * FROM chat_turns ORDER BY id DESC LIMIT ?",
            (limit,),
        ).fetchall()
    return [dict(r) for r in rows]


def fetch_by_trace(trace_id: str) -> dict:
    """按 trace_id 拉取一次对话相关的所有审计记录（含执行）。"""
    if not trace_id:
        return {"trace_id": "", "chat_turns": [], "executions": []}
    with _lock, _get_conn() as c:
        turns = [dict(r) for r in c.execute(
            "SELECT * FROM chat_turns WHERE trace_id = ? ORDER BY id", (trace_id,))]
        execs = [dict(r) for r in c.execute(
            "SELECT * FROM executions WHERE trace_id = ? ORDER BY id", (trace_id,))]
    return {"trace_id": trace_id, "chat_turns": turns, "executions": execs}


# ── 哈希链验证 ─────────────────────────────────────────────────────────
def _payload_from_chat_row(row: dict) -> dict:
    return {
        "trace_id": row.get("trace_id") or "",
        "session_id": row.get("session_id") or "",
        "user_message": row.get("user_message") or "",
        "assistant_reply": row.get("assistant_reply") or "",
        "intent": row.get("intent") or "",
        "slots": json.loads(row.get("slots_json") or "{}"),
        "commands": json.loads(row.get("commands_json") or "[]"),
        "rag_sources": json.loads(row.get("rag_sources_json") or "[]"),
        "guard_flags": json.loads(row.get("guard_flags_json") or "{}"),
        "needs_clarification": bool(row.get("needs_clarification")),
    }


def _payload_from_exec_row(row: dict) -> dict:
    return {
        "trace_id": row.get("trace_id") or "",
        "session_id": row.get("session_id") or "",
        "commands": json.loads(row.get("commands_json") or "[]"),
        "output": row.get("output") or "",
        "ssh_ok": bool(row.get("ssh_ok")),
        "verification_status": row.get("verification_status") or "",
        "verification_reasons": json.loads(row.get("verification_reasons_json") or "[]"),
        "diagnosis": row.get("diagnosis") or "",
        "error": row.get("error") or "",
    }


def verify_chain(table: str = "chat_turns") -> dict:
    """逐条校验哈希链，定位首个被篡改的记录 ID。"""
    if table not in ("chat_turns", "executions"):
        return {"ok": False, "error": "table must be chat_turns or executions"}
    payload_fn = _payload_from_chat_row if table == "chat_turns" else _payload_from_exec_row

    with _lock, _get_conn() as c:
        rows = [dict(r) for r in c.execute(f"SELECT * FROM {table} ORDER BY id")]

    if not rows:
        return {"ok": True, "table": table, "checked": 0, "tampered_ids": []}

    prev = GENESIS_HASH
    tampered: list[int] = []
    missing_chain: list[int] = []
    for row in rows:
        rec_hash_stored = row.get("record_hash") or ""
        prev_stored = row.get("prev_hash") or ""
        if not rec_hash_stored:
            missing_chain.append(row["id"])
            continue
        expected = _compute_hash(prev, payload_fn(row))
        if expected != rec_hash_stored or prev_stored != prev:
            tampered.append(row["id"])
        prev = rec_hash_stored

    return {
        "ok": (not tampered),
        "table": table,
        "checked": len(rows),
        "tampered_ids": tampered,
        "without_chain_ids": missing_chain,
        "head_hash": prev,
    }


def verify_all() -> dict:
    """同时校验对话表与执行表，给出完整审计完整性报告。"""
    chat = verify_chain("chat_turns")
    execs = verify_chain("executions")
    return {
        "ok": chat["ok"] and execs["ok"],
        "audit_hash_chain_enabled": settings.audit_hash_chain,
        "audit_redact_sensitive": settings.audit_redact_sensitive,
        "chat_turns": chat,
        "executions": execs,
    }


# ── 统计 ───────────────────────────────────────────────────────────────
def get_statistics() -> dict:
    """返回审计统计数据，供健康检查和论文实验使用。"""
    with _lock, _get_conn() as c:
        total_turns = c.execute("SELECT COUNT(*) FROM chat_turns").fetchone()[0]
        total_execs = c.execute("SELECT COUNT(*) FROM executions").fetchone()[0]
        success_execs = c.execute(
            "SELECT COUNT(*) FROM executions WHERE verification_status = 'success'"
        ).fetchone()[0]
        failure_execs = c.execute(
            "SELECT COUNT(*) FROM executions WHERE verification_status = 'failure'"
        ).fetchone()[0]
        unknown_execs = c.execute(
            "SELECT COUNT(*) FROM executions WHERE verification_status NOT IN ('success','failure') OR verification_status IS NULL"
        ).fetchone()[0]
        distinct_sessions = c.execute(
            "SELECT COUNT(DISTINCT session_id) FROM chat_turns"
        ).fetchone()[0]
        guard_flagged = c.execute(
            "SELECT COUNT(*) FROM chat_turns WHERE guard_flags_json IS NOT NULL "
            "AND guard_flags_json != '' AND guard_flags_json != '{}'"
        ).fetchone()[0]
    return {
        "total_chat_turns": total_turns,
        "total_executions": total_execs,
        "success_executions": success_execs,
        "failure_executions": failure_execs,
        "unknown_executions": unknown_execs,
        "distinct_sessions": distinct_sessions,
        "guard_flagged_turns": guard_flagged,
        "audit_hash_chain_enabled": settings.audit_hash_chain,
    }
