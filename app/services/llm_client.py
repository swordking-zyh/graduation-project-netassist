import asyncio
import json
import logging
import re
import time
from collections import deque
from typing import Any

import httpx

from app.config import settings

logger = logging.getLogger(__name__)

_http_client: httpx.AsyncClient | None = None

_RETRY_DELAYS = (1.5, 3.0)  # 两次重试的等待秒数

# 滚动窗口：最近 N 次 LLM 调用耗时（秒），用于 /api/health 暴露 p50/p95
_call_metrics: deque[dict] = deque(maxlen=max(settings.llm_metrics_window, 20))


def _record_metric(elapsed: float, ok: bool, prompt_len: int, output_len: int) -> None:
    _call_metrics.append({
        "elapsed": round(elapsed, 3),
        "ok": ok,
        "prompt_len": prompt_len,
        "output_len": output_len,
        "ts": int(time.time()),
    })


def _percentile(values: list[float], pct: float) -> float:
    if not values:
        return 0.0
    s = sorted(values)
    k = max(0, min(len(s) - 1, int(round(pct / 100 * (len(s) - 1)))))
    return round(s[k], 3)


def get_llm_metrics() -> dict:
    """返回最近调用的耗时统计（供 /api/health 与论文实验数据使用）。"""
    if not _call_metrics:
        return {"samples": 0}
    elapsed_list = [m["elapsed"] for m in _call_metrics if m["ok"]]
    failed = sum(1 for m in _call_metrics if not m["ok"])
    return {
        "samples": len(_call_metrics),
        "failed": failed,
        "avg_seconds": round(sum(elapsed_list) / max(len(elapsed_list), 1), 3) if elapsed_list else 0.0,
        "p50_seconds": _percentile(elapsed_list, 50),
        "p95_seconds": _percentile(elapsed_list, 95),
        "max_seconds": round(max(elapsed_list), 3) if elapsed_list else 0.0,
        "avg_prompt_chars": int(sum(m["prompt_len"] for m in _call_metrics) / len(_call_metrics)),
        "avg_output_chars": int(sum(m["output_len"] for m in _call_metrics) / len(_call_metrics)),
    }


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
    last_err: Exception | None = None
    prompt_chars = sum(len(m.get("content", "")) for m in messages)
    t0 = time.perf_counter()
    for attempt, delay in enumerate((-1,) + _RETRY_DELAYS):
        if attempt > 0:
            logger.warning("LLM 重试 #%d (等待 %.1fs)", attempt, delay)
            await asyncio.sleep(delay)
        try:
            r = await client.post(url, json=body, headers=headers)
            r.raise_for_status()
            content = _extract_content(r.json())
            elapsed = time.perf_counter() - t0
            _record_metric(elapsed, True, prompt_chars, len(content))
            logger.info(
                "LLM 调用成功 elapsed=%.2fs prompt=%dch output=%dch model=%s",
                elapsed, prompt_chars, len(content), settings.llm_model,
            )
            return content
        except httpx.HTTPStatusError as e:
            detail = ""
            try:
                detail = e.response.text[:500]
            except Exception:
                pass
            # 429（限流）按 Retry-After 退避后重试，与 5xx 共享重试通道
            if e.response.status_code == 429:
                ra = e.response.headers.get("Retry-After")
                wait = float(ra) if (ra and ra.replace(".", "", 1).isdigit()) else (delay if attempt > 0 else 2.0)
                logger.warning("LLM 限流 429，等待 %.1fs 后重试", wait)
                await asyncio.sleep(wait)
                last_err = RuntimeError(f"LLM 限流（第 {attempt+1} 次）。{detail}")
                continue
            # 5xx 才重试，其余 4xx（鉴权/参数错误）直接抛出
            if e.response.status_code < 500:
                _record_metric(time.perf_counter() - t0, False, prompt_chars, 0)
                raise RuntimeError(
                    f"LLM API 返回错误 HTTP {e.response.status_code}。"
                    f"请检查 LLM_BASE_URL、LLM_MODEL 与密钥。{detail}"
                ) from e
            last_err = RuntimeError(
                f"LLM API 服务端错误 HTTP {e.response.status_code}（第 {attempt+1} 次）。{detail}"
            )
        except httpx.RequestError as e:
            last_err = RuntimeError(f"无法连接 LLM 服务（第 {attempt+1} 次）: {e}")
    _record_metric(time.perf_counter() - t0, False, prompt_chars, 0)
    raise last_err or RuntimeError("LLM 调用失败")


def _extract_content(data: dict[str, Any]) -> str:
    """兼容 OpenAI 格式；国内部分平台字段略异时尽量兜底。"""
    err = data.get("error")
    if isinstance(err, dict) and err.get("message"):
        raise RuntimeError(f"LLM 业务错误: {err.get('message')}")
    choices = data.get("choices")
    if not choices:
        raise RuntimeError(
            f"LLM 返回缺少 choices，请核对 Base URL 是否为「OpenAI 兼容」地址。原始: {str(data)[:400]}"
        )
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


# 用于从模型输出中提取嵌套 JSON 对象（应对模型在 JSON 前后附加说明文字的情况）
_JSON_BLOCK_RE = re.compile(r"```(?:json)?\s*([\s\S]*?)```", re.I)
_FIRST_BRACE_RE = re.compile(r"\{[\s\S]*\}")


def parse_json_object(text: str) -> dict[str, Any]:
    """
    健壮 JSON 解析：优先尝试直接解析，失败后依次尝试：
    1. 剥除 markdown 代码块标记后解析；
    2. 用正则从回复文本中提取第一个完整 {} 块解析；
    3. 对截断的 JSON 尝试补全末尾括号后解析。
    """
    text = text.strip()

    # 直接解析
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass

    # 剥除 ``` 代码块
    m = _JSON_BLOCK_RE.search(text)
    if m:
        candidate = m.group(1).strip()
        try:
            return json.loads(candidate)
        except json.JSONDecodeError:
            pass

    # 从文本中抽取第一个 {...} 块（贪婪匹配最长）
    m2 = _FIRST_BRACE_RE.search(text)
    if m2:
        candidate = m2.group(0)
        try:
            return json.loads(candidate)
        except json.JSONDecodeError:
            # 尝试补全截断：逐步补括号
            fixed = _try_fix_truncated(candidate)
            if fixed is not None:
                return fixed

    raise ValueError(f"模型返回非合法 JSON，请调整提示词或重试。原始片段: {text[:400]}…")


def _try_fix_truncated(s: str) -> dict[str, Any] | None:
    """对截断的 JSON 字符串，尝试逐步追加 '}' 直到可解析（最多补 5 层）。"""
    for i in range(1, 6):
        candidate = s + "}" * i
        try:
            obj = json.loads(candidate)
            if isinstance(obj, dict):
                return obj
        except json.JSONDecodeError:
            continue
    return None
