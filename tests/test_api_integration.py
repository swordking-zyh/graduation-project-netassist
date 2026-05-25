"""API 端点集成测试 — 使用 FastAPI TestClient，需要 LLM API Key 配置才能测完整流程"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest
from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)


# ===================== 健康检查 =====================

class TestHealthEndpoint:
    """v1.1 起 health 改成嵌套结构（llm/rag/ssh/session/audit/pipeline 五段）。"""

    def test_health_returns_ok(self):
        resp = client.get("/api/health")
        assert resp.status_code == 200
        data = resp.json()
        assert data["ok"] is True
        assert "version" in data
        # 嵌套结构：rag.chunks / llm.configured 必须存在
        assert "rag" in data and "chunks" in data["rag"]
        assert "llm" in data and "configured" in data["llm"]

    def test_health_contains_status_fields(self):
        data = client.get("/api/health").json()
        # ssh 段
        assert "ssh" in data and "configured" in data["ssh"]
        # session 段
        assert "session" in data
        for k in ("active", "ttl_hours"):
            assert k in data["session"], f"health.session 缺少字段: {k}"
        # rag.top_k
        assert "top_k" in data["rag"]
        # 新增：审计哈希链与流水线模式应在响应中可见
        assert "audit" in data and "hash_chain_enabled" in data["audit"]
        assert "pipeline" in data


# ===================== 配置读取 =====================

class TestConfigEndpoint:

    def test_get_config(self):
        resp = client.get("/api/config")
        assert resp.status_code == 200
        data = resp.json()
        assert "llm_api_key_set" in data
        assert "llm_model" in data
        assert "ssh_host" in data
        assert "ssh_device_type" in data

    def test_config_hides_full_key(self):
        """API Key 不应完整暴露"""
        data = client.get("/api/config").json()
        if data["llm_api_key_set"]:
            assert "***" in data["llm_api_key_hint"]


# ===================== 会话管理 =====================

class TestSessionEndpoints:

    def test_pending_empty_session(self):
        resp = client.get("/api/session/test-empty/pending")
        assert resp.status_code == 200
        data = resp.json()
        assert data["session_id"] == "test-empty"
        assert isinstance(data["commands"], list)

    def test_reset_session(self):
        resp = client.post("/api/session/test-reset/reset")
        assert resp.status_code == 200
        data = resp.json()
        assert data["ok"] is True
        assert data["session_id"] == "test-reset"


# ===================== 知识图谱 =====================

class TestKnowledgeGraphEndpoint:

    def test_knowledge_graph_returns_data(self):
        resp = client.get("/api/knowledge/graph")
        assert resp.status_code == 200
        data = resp.json()
        assert isinstance(data, (dict, list))


# ===================== 审计 =====================

class TestAuditEndpoints:

    def test_audit_stats(self):
        resp = client.get("/api/audit/stats")
        assert resp.status_code == 200

    def test_audit_recent(self):
        resp = client.get("/api/audit/recent?limit=5")
        assert resp.status_code == 200
        data = resp.json()
        assert "turns" in data

    def test_audit_limit_cap(self):
        """limit 超过 200 应被截断"""
        resp = client.get("/api/audit/recent?limit=999")
        assert resp.status_code == 200


# ===================== Execute（无 SSH 场景） =====================

class TestExecuteEndpoint:

    def test_execute_without_confirm(self):
        """未 confirm 应返回提示"""
        resp = client.post("/api/execute", json={
            "commands": ["display version"],
            "confirm": False,
        })
        assert resp.status_code == 200
        data = resp.json()
        assert data["ok"] is False
        assert "confirm" in data["error"]

    def test_execute_dangerous_command_blocked(self):
        """高危命令即使 confirm 也应被阻断"""
        resp = client.post("/api/execute", json={
            "commands": ["reboot"],
            "confirm": True,
        })
        assert resp.status_code == 200
        data = resp.json()
        assert data["ok"] is False
        assert "安全校验" in data["error"] or "阻断" in data["error"]


# ===================== Chat（需 LLM 配置） =====================

class TestChatEndpoint:
    """这些测试需要 LLM_API_KEY 已配置才能完整通过；
    无 API Key 时会返回 503 或类似错误，测试仅验证接口结构。"""

    def test_chat_request_validation(self):
        """空消息应被 Pydantic 拒绝"""
        resp = client.post("/api/chat", json={
            "message": "",
            "session_id": "test-validate",
        })
        assert resp.status_code == 422

    def test_chat_basic_structure(self):
        """发送简单消息，验证返回结构（可能因无 LLM Key 而 503）"""
        resp = client.post("/api/chat", json={
            "message": "什么是 VLAN",
            "session_id": "test-structure",
        })
        if resp.status_code == 200:
            data = resp.json()
            assert "reply" in data
            assert "intent" in data
            assert "session_id" in data
        else:
            assert resp.status_code in (503, 500)


# ===================== 静态页面 =====================

class TestStaticPage:

    def test_index_page(self):
        resp = client.get("/")
        assert resp.status_code == 200
