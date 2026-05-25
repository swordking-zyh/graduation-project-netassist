import time
from dataclasses import dataclass, field
from typing import Any

from app.config import settings


@dataclass
class SessionState:
    history: list[dict[str, str]] = field(default_factory=list)
    last_intent: str | None = None
    slots: dict[str, Any] = field(default_factory=dict)
    pending_commands: list[str] = field(default_factory=list)
    last_rag_snippets: list[str] = field(default_factory=list)
    last_active: float = field(default_factory=time.time)


_sessions: dict[str, SessionState] = {}


def _evict_expired() -> None:
    """淘汰超过 TTL 的不活跃会话，并在超过上限时驱逐最久未使用的会话。"""
    now = time.time()
    ttl_sec = settings.session_ttl_hours * 3600
    expired = [sid for sid, s in _sessions.items() if now - s.last_active > ttl_sec]
    for sid in expired:
        _sessions.pop(sid, None)
    # 若仍超上限，按 LRU 驱逐
    while len(_sessions) >= settings.max_sessions:
        oldest = min(_sessions, key=lambda k: _sessions[k].last_active)
        _sessions.pop(oldest, None)


def get_session(session_id: str) -> SessionState:
    _evict_expired()
    if session_id not in _sessions:
        _sessions[session_id] = SessionState()
    state = _sessions[session_id]
    state.last_active = time.time()
    return state


def reset_session(session_id: str) -> None:
    _sessions.pop(session_id, None)


def active_session_count() -> int:
    return len(_sessions)
