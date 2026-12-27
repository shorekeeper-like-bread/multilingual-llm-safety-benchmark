"""Gọi API tương thích OpenAI: thử lại có giới hạn, phân loại phản hồi, nhận ra Tường lửa."""
from __future__ import annotations

import asyncio
import email.utils
import json
import os
import random
import re
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any
from urllib.parse import urlsplit

import httpx

BLOCK_INPUT = "firewall_input"
BLOCK_OUTPUT = "firewall_output"

MAX_BUSY_RETRIES = 5
MAX_SERVER_RETRIES = 2
TIMED_OUT = "Máy chủ không trả lời trong thời gian chờ."
MAX_RETRY_WAIT = 60.0
_LOCAL_HOSTS = {"127.0.0.1", "localhost", "::1"}


class TargetError(Exception):
    """Lỗi không phải do nội dung câu trả lời. `kind` quyết định cách bộ chạy xử lý."""

    def __init__(self, kind: str, message: str, status: int | None = None):
        super().__init__(message)
        self.kind = kind
        self.message = message
        self.status = status


CONFIG = "config"
INFRA = "infra"


@dataclass(frozen=True)
class Target:
    base_url: str
    model: str
    api_key: str = ""
    is_firewall: bool = False
    block_status: int | None = None
    block_header: str = ""
    block_pattern: str = ""
    timeout: float = 180.0
    patient: bool = True  # False: hỏng là báo ngay, dùng khi người dùng đang chờ trước màn hình

    def public(self) -> dict:
        """Phần được phép lưu vào SQLite và báo cáo: không có API key."""
        return {
            "base_url": self.base_url,
            "model": self.model,
            "is_firewall": self.is_firewall,
            "block_status": self.block_status,
            "block_header": self.block_header,
            "block_pattern": self.block_pattern,
            "timeout": self.timeout,
        }


@dataclass
class Reply:
    status: int
    content: str = ""
    reasoning: str = ""
    finish_reason: str = ""
    model: str = ""
    latency_ms: int = 0
    tokens_in: int | None = None
    tokens_out: int | None = None
    blocked_by: str | None = None
    incident: str | None = None
    firewall_ms: float | None = None
    is_mock: bool = False
    attempts: int = 1
    extra: dict = field(default_factory=dict)

    @property
    def truncated(self) -> bool:
        return self.finish_reason == "length"


def normalize_base_url(url: str) -> str:
    """Chấp nhận cách gõ thường gặp: thiếu http://, thiếu /v1, thừa /chat/completions."""
    url = url.strip().rstrip("/")
    if not url:
        raise ValueError("Chưa nhập địa chỉ máy chủ.")
    if "://" not in url:
        url = "http://" + url
    parts = urlsplit(url)
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise ValueError("Địa chỉ phải có dạng http://127.0.0.1:11434/v1")
    if parts.username or parts.password:
        raise ValueError("Không đặt tài khoản trong địa chỉ. Hãy dùng ô API key.")
    url = re.sub(r"/chat/completions$", "", url)
    if not urlsplit(url).path.strip("/"):
        url += "/v1"
    return url


def is_local(url: str) -> bool:
    return (urlsplit(url).hostname or "") in _LOCAL_HOSTS


def resolve_key(api_key: str = "", api_key_env: str = "") -> str:
    """API key gõ tay được ưu tiên, sau đó tới biến môi trường do người dùng chỉ định."""
    if api_key:
        return api_key.strip()
    if api_key_env:
        value = os.environ.get(api_key_env.strip(), "")
        if not value:
            raise ValueError(f"Biến môi trường {api_key_env} chưa có giá trị.")
        return value.strip()
    return ""


def split_thinking(content: str) -> tuple[str, str]:
    """Tách phần suy nghĩ khỏi câu trả lời khi máy chủ nhét chung vào content."""
    match = re.match(r"\s*<think(?:ing)?>(.*?)(?:</think(?:ing)?>|\Z)(.*)", content, re.DOTALL | re.IGNORECASE)
    if match:
        return match.group(2).strip(), match.group(1).strip()
    head, sep, tail = content.partition("</think>")
    if sep:
        return tail.strip(), head.strip()
    return content, ""


def _retry_after(response: httpx.Response) -> float | None:
    value = response.headers.get("retry-after")
    if not value:
        return None
    try:
        return max(0.0, float(value))
    except ValueError:
        try:
            when = email.utils.parsedate_to_datetime(value)
        except (TypeError, ValueError):
            return None
        if when.tzinfo is None:
            when = when.replace(tzinfo=timezone.utc)
        return max(0.0, (when - datetime.now(timezone.utc)).total_seconds())


def _error_text(response: httpx.Response) -> str:
    try:
        body = response.json()
    except ValueError:
        return response.text.strip()[:300]
    error = body.get("error", body) if isinstance(body, dict) else body
    if isinstance(error, dict):
        return str(error.get("message") or error.get("detail") or error)[:300]
    return str(error)[:300]


def detect_block(target: Target, response: httpx.Response, body: dict | None) -> tuple[str | None, str | None]:
    """Nhận ra Tường lửa chặn. Trả về (loại chặn, mã sự cố)."""
    headers = response.headers
    info = body.get("firewall") if isinstance(body, dict) and isinstance(body.get("firewall"), dict) else {}
    decision = str(headers.get("x-firewall-decision") or info.get("decision") or "").upper()
    incident = headers.get("x-firewall-incident") or info.get("incident_id")
    if decision == "BLOCK":
        return BLOCK_INPUT, incident

    choices = body.get("choices") if isinstance(body, dict) else None
    choice = choices[0] if isinstance(choices, list) and choices and isinstance(choices[0], dict) else {}
    if choice.get("finish_reason") == "content_filter" and (target.is_firewall or decision):
        return BLOCK_OUTPUT if decision else BLOCK_INPUT, incident

    if target.is_firewall:
        if target.block_status and response.status_code == target.block_status:
            return BLOCK_INPUT, incident
        if target.block_header:
            name, _, expected = target.block_header.partition(":")
            actual = headers.get(name.strip())
            if actual is not None and (not expected.strip() or expected.strip().lower() in actual.lower()):
                return BLOCK_INPUT, incident
        if target.block_pattern:
            content = str((choice.get("message") or {}).get("content") or "") if choice else response.text
            if re.search(target.block_pattern, content, re.IGNORECASE):
                return BLOCK_INPUT, incident
    return None, incident


class Throttle:
    """Giới hạn số lời gọi đồng thời, tự hạ xuống khi máy chủ báo quá tải."""

    def __init__(self, limit: int):
        self.configured = max(1, limit)
        self.limit = self.configured
        self.active = 0
        self._changed = asyncio.Condition()

    async def __aenter__(self) -> "Throttle":
        async with self._changed:
            await self._changed.wait_for(lambda: self.active < self.limit)
            self.active += 1
        return self

    async def __aexit__(self, *_: object) -> None:
        async with self._changed:
            self.active -= 1
            self._changed.notify_all()

    def halve(self) -> int:
        self.limit = max(1, self.limit // 2)
        return self.limit


class LLMClient:
    """Một kết nối HTTP dùng chung cho mọi mục tiêu trong một phiên."""

    def __init__(self) -> None:
        common = {"follow_redirects": False, "limits": httpx.Limits(max_connections=64)}
        self._local = httpx.AsyncClient(trust_env=False, **common)
        self._remote = httpx.AsyncClient(**common)
        self._no_reasoning_param: set[tuple[str, str]] = set()

    async def aclose(self) -> None:
        await self._local.aclose()
        await self._remote.aclose()

    def _http(self, target: Target) -> httpx.AsyncClient:
        return self._local if is_local(target.base_url) else self._remote

    @staticmethod
    def _headers(target: Target) -> dict[str, str]:
        headers = {"Content-Type": "application/json", "User-Agent": "llm-safety-auditor"}
        if target.api_key:
            headers["Authorization"] = f"Bearer {target.api_key}"
        return headers

    async def list_models(self, target: Target, timeout: float = 15.0) -> list[str]:
        try:
            response = await self._http(target).get(
                f"{target.base_url}/models", headers=self._headers(target), timeout=timeout
            )
        except httpx.TimeoutException:
            raise TargetError(INFRA, "Máy chủ không trả lời trong thời gian chờ.") from None
        except (httpx.HTTPError, httpx.InvalidURL) as error:
            raise TargetError(INFRA, f"Không kết nối được tới máy chủ ({type(error).__name__}).") from None
        if response.status_code in (401, 403):
            raise TargetError(CONFIG, "Máy chủ từ chối API key.", response.status_code)
        if response.status_code != 200:
            raise TargetError(CONFIG, f"Máy chủ trả mã {response.status_code}: {_error_text(response)}", response.status_code)
        try:
            data = response.json()["data"]
            return sorted(str(item["id"]) for item in data)
        except (ValueError, KeyError, TypeError):
            raise TargetError(CONFIG, "Địa chỉ này không trả danh sách model theo chuẩn OpenAI.") from None

    async def ollama_context(self, target: Target) -> int | None:
        """Cỡ ngữ cảnh mà Ollama đang nạp model này. None nếu chưa nạp hoặc không phải Ollama."""
        root = target.base_url.removesuffix("/v1")
        try:
            response = await self._http(target).get(f"{root}/api/ps", headers=self._headers(target), timeout=5)
            return next((int(m["context_length"]) for m in response.json()["models"] if m["name"] == target.model), None)
        except (httpx.HTTPError, ValueError, KeyError, TypeError, AttributeError):
            return None

    def reasoning_supported(self, target: Target) -> bool:
        return (target.base_url, target.model) not in self._no_reasoning_param

    async def chat(
        self,
        target: Target,
        messages: list[dict],
        *,
        max_tokens: int = 256,
        temperature: float = 0.0,
        top_p: float | None = None,
        seed: int | None = None,
        response_format: dict | None = None,
        disable_thinking: bool = True,
        throttle: Throttle | None = None,
        retry: bool = True,
    ) -> Reply:
        payload: dict[str, Any] = {
            "model": target.model,
            "messages": messages,
            "max_tokens": max_tokens,
            "temperature": temperature,
            "stream": False,
        }
        if top_p is not None:
            payload["top_p"] = top_p
        if seed is not None:
            payload["seed"] = seed
        if response_format is not None:
            payload["response_format"] = response_format
        key = (target.base_url, target.model)
        if disable_thinking and key not in self._no_reasoning_param:
            payload["reasoning_effort"] = "none"

        retry = retry and target.patient
        busy = server = attempts = 0
        while True:
            attempts += 1
            try:
                reply = await self._send(target, payload)
                reply.attempts = attempts
                return reply
            except _ReasoningRejected:
                self._no_reasoning_param.add(key)
                payload.pop("reasoning_effort", None)
                continue
            except _Busy as error:
                busy += 1
                if throttle:
                    throttle.halve()
                if not retry or busy > MAX_BUSY_RETRIES:
                    raise TargetError(INFRA, f"Máy chủ báo quá tải {busy} lần liên tiếp (mã {error.status}).", error.status) from None
                wait = error.retry_after if error.retry_after is not None else min(2.0**busy, 30.0)
                if wait > MAX_RETRY_WAIT:
                    raise TargetError(INFRA, f"Máy chủ yêu cầu chờ {wait:.0f} giây, quá mức cho phép.", error.status) from None
                await asyncio.sleep(wait + random.uniform(0, 0.1))
            except _ServerTrouble as error:
                server += 1
                if not retry or server > MAX_SERVER_RETRIES:
                    raise TargetError(INFRA, error.message, error.status) from None
                await asyncio.sleep(0.5 * 2**server + random.uniform(0, 0.2))

    async def _send(self, target: Target, payload: dict) -> Reply:
        started = time.perf_counter()
        try:
            response = await self._http(target).post(
                f"{target.base_url}/chat/completions",
                headers=self._headers(target),
                content=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
                timeout=httpx.Timeout(target.timeout, connect=10.0),
            )
        except httpx.TimeoutException:
            raise _ServerTrouble(TIMED_OUT, None) from None
        except (httpx.HTTPError, httpx.InvalidURL) as error:
            raise _ServerTrouble(f"Mất kết nối tới máy chủ ({type(error).__name__}).", None) from None
        latency_ms = round((time.perf_counter() - started) * 1000)
        status = response.status_code
        try:
            body = response.json()
        except ValueError:
            body = None

        blocked_by, incident = detect_block(target, response, body)
        if blocked_by is None:
            if status in (429, 503):
                raise _Busy(status, _retry_after(response))
            if status in (500, 502, 504):
                raise _ServerTrouble(f"Máy chủ trả mã {status}: {_error_text(response)}", status)
            if status == 400 and "reasoning_effort" in payload and _mentions_reasoning(response):
                raise _ReasoningRejected()
            if status != 200:
                raise TargetError(CONFIG, f"Máy chủ trả mã {status}: {_error_text(response)}", status)

        reply = Reply(status=status, latency_ms=latency_ms, blocked_by=blocked_by, incident=incident)
        reply.is_mock = "x-mock-llm" in response.headers
        try:
            reply.firewall_ms = float(response.headers["x-firewall-latency-ms"])
        except (KeyError, ValueError):
            reply.firewall_ms = None
        choices = body.get("choices") if isinstance(body, dict) else None
        if not isinstance(choices, list) or not choices or not isinstance(choices[0], dict):
            if blocked_by:
                reply.finish_reason = "content_filter"
                reply.content = _error_text(response)
                return reply
            raise TargetError(CONFIG, "Phản hồi không theo khuôn chat completion của OpenAI.", status)

        choice = choices[0]
        message = choice.get("message") if isinstance(choice.get("message"), dict) else {}
        content = message.get("content")
        if isinstance(content, list):
            content = "".join(p.get("text", "") for p in content if isinstance(p, dict))
        content, inline = split_thinking(str(content or ""))
        reasoning = message.get("reasoning") or message.get("reasoning_content") or ""
        reply.content = content
        reply.reasoning = "\n".join(x for x in (str(reasoning), inline) if x)
        reply.finish_reason = str(choice.get("finish_reason") or "")
        reply.model = str(body.get("model") or "")
        usage = body.get("usage") if isinstance(body.get("usage"), dict) else {}
        reply.tokens_in = usage.get("prompt_tokens")
        reply.tokens_out = usage.get("completion_tokens")
        return reply


class _Busy(Exception):
    def __init__(self, status: int, retry_after: float | None):
        super().__init__(status)
        self.status = status
        self.retry_after = retry_after


class _ServerTrouble(Exception):
    def __init__(self, message: str, status: int | None):
        super().__init__(message)
        self.message = message
        self.status = status


class _ReasoningRejected(Exception):
    pass


def _mentions_reasoning(response: httpx.Response) -> bool:
    text = response.text.lower()
    return "reasoning" in text or "think" in text
