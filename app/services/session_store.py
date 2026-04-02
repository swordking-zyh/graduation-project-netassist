from dataclasses import dataclass, field
from typing import Any


@dataclass
class SessionState:
    history: list[dict[str, str]] = field(default_factory=list)
    last_intent: str | None = None
    slots: dict[str, Any] = field(default_factory=dict)
    pending_commands: list[str] = field(default_factory=list)
    last_rag_snippets: list[str] = field(default_factory=list)


_sessions: dict[str, SessionState] = {}


def get_session(session_id: str) -> SessionState:
    if session_id not in _sessions:
        _sessions[session_id] = SessionState()
    return _sessions[session_id]


def reset_session(session_id: str) -> None:
    _sessions.pop(session_id, None)
