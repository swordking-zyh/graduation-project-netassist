"""SQLite 审计：对话轮次与 SSH 执行记录（可上交、可复查）。"""
from __future__ import annotations

import json
import sqlite3
import threading
from pathlib import Path

from app.config import settings

_lock = threading.Lock()


def _connect() -> sqlite3.Connection:
    path = Path(settings.audit_db_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    with _lock:
        c = _connect()
        c.executescript(
            """
            CREATE TABLE IF NOT EXISTS chat_turns (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id TEXT NOT NULL,
                user_message TEXT,
                assistant_reply TEXT,
                intent TEXT,
                slots_json TEXT,
                commands_json TEXT,
                rag_sources_json TEXT,
                needs_clarification INTEGER DEFAULT 0,
                created_at TEXT DEFAULT (datetime('now', 'localtime'))
            );
            CREATE TABLE IF NOT EXISTS executions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id TEXT NOT NULL,
                commands_json TEXT,
                output TEXT,
                ssh_ok INTEGER,
                verification_status TEXT,
                verification_reasons_json TEXT,
                diagnosis TEXT,
                error TEXT,
                created_at TEXT DEFAULT (datetime('now', 'localtime'))
            );
            CREATE INDEX IF NOT EXISTS idx_turns_session ON chat_turns(session_id);
            CREATE INDEX IF NOT EXISTS idx_exec_session ON executions(session_id);
            """
        )
        c.commit()
        c.close()


def log_chat_turn(
    session_id: str,
    user_message: str,
    assistant_reply: str,
    intent: str | None,
    slots: dict | None,
    commands: list[str] | None,
    rag_sources: list[str] | None,
    needs_clarification: bool,
) -> None:
    with _lock:
        c = _connect()
        c.execute(
            """INSERT INTO chat_turns
            (session_id, user_message, assistant_reply, intent, slots_json, commands_json, rag_sources_json, needs_clarification)
            VALUES (?,?,?,?,?,?,?,?)""",
            (
                session_id,
                user_message,
                assistant_reply,
                intent or "",
                json.dumps(slots or {}, ensure_ascii=False),
                json.dumps(commands or [], ensure_ascii=False),
                json.dumps(rag_sources or [], ensure_ascii=False),
                1 if needs_clarification else 0,
            ),
        )
        c.commit()
        c.close()


def log_execution(
    session_id: str,
    commands: list[str],
    output: str,
    ssh_ok: bool,
    verification_status: str | None,
    verification_reasons: list[str] | None,
    diagnosis: str | None,
    error: str | None,
) -> None:
    with _lock:
        c = _connect()
        c.execute(
            """INSERT INTO executions
            (session_id, commands_json, output, ssh_ok, verification_status, verification_reasons_json, diagnosis, error)
            VALUES (?,?,?,?,?,?,?,?)""",
            (
                session_id,
                json.dumps(commands, ensure_ascii=False),
                output or "",
                1 if ssh_ok else 0,
                verification_status or "",
                json.dumps(verification_reasons or [], ensure_ascii=False),
                diagnosis or "",
                error or "",
            ),
        )
        c.commit()
        c.close()


def fetch_session_audit(session_id: str) -> dict:
    with _lock:
        c = _connect()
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
        c.close()
    return {"session_id": session_id, "chat_turns": turns, "executions": execs}


def fetch_recent_turns(limit: int = 30) -> list[dict]:
    with _lock:
        c = _connect()
        rows = c.execute(
            "SELECT * FROM chat_turns ORDER BY id DESC LIMIT ?",
            (limit,),
        ).fetchall()
        c.close()
    return [dict(r) for r in rows]
