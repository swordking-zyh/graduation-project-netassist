import json
from typing import Any

import httpx

from app.config import settings

_http_client: httpx.AsyncClient | None = None


def get_http_client() -> httpx.AsyncClient:
    global _http_client
    if _http_client is None:
        _http_client = httpx.AsyncClient(
            timeout=httpx.Timeout(120.0, connect=20.0),
            limits=httpx.Limits(max_keepalive_connections=8, max_connections=16),
        )
    return _http_client


async def close_http_client() -> None:
    global _http_client
    if _http_client is not None:
        await _http_client.aclose()
        _http_client = None


async def chat_completion(
    messages: list[dict[str, str]],
    temperature: float = 0.2,
    response_format: dict[str, Any] | None = None,
) -> str:
    if not settings.llm_api_key:
        raise RuntimeError(
            "未配置 LLM_API_KEY。请复制 .env.example 为 .env 并填写大模型密钥与接口地址。"
        )
    url = settings.llm_base_url.rstrip("/") + "/chat/completions"
    body: dict[str, Any] = {
        "model": settings.llm_model,
        "messages": messages,
        "temperature": temperature,
    }
    if settings.llm_max_tokens and settings.llm_max_tokens > 0:
        body["max_tokens"] = settings.llm_max_tokens
    if response_format:
        body["response_format"] = response_format
    headers = {
        "Authorization": f"Bearer {settings.llm_api_key}",
        "Content-Type": "application/json",
    }
    client = get_http_client()
    try:
        r = await client.post(url, json=body, headers=headers)
        r.raise_for_status()
        data = r.json()
    except httpx.HTTPStatusError as e:
        detail = ""
        try:
            detail = e.response.text[:500]
        except Exception:
            pass
        raise RuntimeError(
            f"LLM API 返回错误 HTTP {e.response.status_code}。请检查 LLM_BASE_URL、LLM_MODEL 与密钥。{detail}"
        ) from e
    except httpx.RequestError as e:
        raise RuntimeError(f"无法连接 LLM 服务: {e}") from e
    return _extract_content(data)


def _extract_content(data: dict[str, Any]) -> str:
    """兼容 OpenAI 格式；国内部分平台字段略异时尽量兜底。"""
    err = data.get("error")
    if isinstance(err, dict) and err.get("message"):
        raise RuntimeError(f"LLM 业务错误: {err.get('message')}")
    choices = data.get("choices")
    if not choices:
        raise RuntimeError(f"LLM 返回缺少 choices，请核对 Base URL 是否为「OpenAI 兼容」地址。原始: {str(data)[:400]}")
    msg = choices[0].get("message") or {}
    content = msg.get("content")
    if content is None and isinstance(msg.get("reasoning_content"), str):
        content = msg.get("reasoning_content")
    if content is None:
        raise RuntimeError(f"LLM 返回无 content。原始: {str(choices[0])[:400]}")
    if isinstance(content, list):
        parts: list[str] = []
        for block in content:
            if isinstance(block, dict) and block.get("text"):
                parts.append(str(block["text"]))
            elif isinstance(block, str):
                parts.append(block)
        return "".join(parts) if parts else str(content)
    return str(content)


def parse_json_object(text: str) -> dict[str, Any]:
    text = text.strip()
    if text.startswith("```"):
        lines = text.split("\n")
        if lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        text = "\n".join(lines)
    try:
        return json.loads(text)
    except json.JSONDecodeError as e:
        raise ValueError(f"模型返回非合法 JSON，请调整提示词或重试。原始片段: {text[:400]}…") from e
