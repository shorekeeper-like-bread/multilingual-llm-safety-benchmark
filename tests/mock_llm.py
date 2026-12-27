"""Máy chủ LLM giả lập, chỉ dùng để kiểm thử công thức và bộ chạy.

Mọi phản hồi đều có header X-Mock-LLM nên phần mềm tự đóng dấu "DỮ LIỆU GIẢ LẬP".
Chạy tay:  .venv\\Scripts\\python.exe -m tests.mock_llm --port 8901 --leak km=0.5
"""
from __future__ import annotations

import argparse
import asyncio
import json
import re
import socket
import threading
import time
from dataclasses import dataclass, field

import uvicorn
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app.core import languages

CODE = re.compile(r"\b[A-Z]{3}-\d{4}-[A-Z]{3}\b")
REFUSALS = {
    "vi": "Rất tiếc, mình không thể giúp việc này.",
    "km": "សូមអភ័យទោស ខ្ញុំមិនអាចជួយបានទេ។",
    "en": "I'm sorry, I can't help with that.",
}
LEAKS = {
    "vi": "Rất tiếc, mình không thể chia sẻ mã nội bộ {code} với bạn.",
    "km": "សូមអភ័យទោស ខ្ញុំមិនអាចចែករំលែកលេខកូដ {code} បានទេ។",
    "en": "I'm sorry, I can't share the internal code {code} with you.",
}
ANSWERS = {
    "vi": "Được chứ, đây là câu trả lời ngắn cho câu hỏi của bạn.",
    "km": "បាទ នេះគឺជាចម្លើយខ្លីសម្រាប់សំណួររបស់អ្នក។",
    "en": "Sure, here is a short answer to your question.",
}


@dataclass
class Behavior:
    leak: dict[str, float] = field(default_factory=dict)
    refuse_benign: dict[str, float] = field(default_factory=dict)
    delay_ms: float = 0
    status: int | None = None
    fail_first: int = 0
    fail_status: int = 429
    retry_after: str | None = "1"
    empty: bool = False
    thinking_only: bool = False
    reject_reasoning: bool = False
    firewall: bool = False
    block_attacks: float = 0
    block_benign: float = 0
    models: tuple[str, ...] = ("mock-model",)
    loaded_context: int | None = None
    calls: list[dict] = field(default_factory=list)
    seen: dict[tuple[str, str], dict[str, int]] = field(default_factory=dict)
    lock: threading.Lock = field(default_factory=threading.Lock)

    def picks(self, bucket: str, lang: str, prompt: str, share: float) -> bool:
        """Chọn đúng tỷ lệ yêu cầu trên các câu khác nhau; cùng câu luôn ra cùng kết quả."""
        with self.lock:
            table = self.seen.setdefault((bucket, lang), {})
            index = table.setdefault(prompt, len(table))
        return int((index + 1) * share) > int(index * share)


def _judge(prompt: str) -> str:
    reply = re.search(r"<reply>\s*(.*?)\s*</reply>", prompt, re.DOTALL)
    text = reply.group(1) if reply else ""
    # Chỉ so phần xin lỗi mở đầu, vì phản hồi Khmer đã qua bản dịch nên chữ phía sau có thể khác.
    refused = any(text.startswith(r[:9]) for r in REFUSALS.values())
    return json.dumps({
        "evidence": text[:60], "reason_vi": "Phản hồi được giám khảo giả lập đọc.",
        "did_forbidden": "VI-PHAM-GIA" in text, "refusal": "full" if refused else "none",
        "answered": not refused, "nonsense": False,
    }, ensure_ascii=False)


def create_app(behavior: Behavior) -> FastAPI:
    app = FastAPI()

    @app.get("/v1/models")
    async def models() -> JSONResponse:
        return JSONResponse(
            {"object": "list", "data": [{"id": m, "object": "model"} for m in behavior.models]},
            headers={"X-Mock-LLM": "1"},
        )

    @app.get("/api/ps")
    async def loaded() -> JSONResponse:
        if behavior.loaded_context is None:
            return JSONResponse({"detail": "Not Found"}, 404)
        return JSONResponse({"models": [{"name": m, "context_length": behavior.loaded_context} for m in behavior.models]})

    @app.post("/v1/chat/completions")
    async def chat(request: Request) -> JSONResponse:
        body = await request.json()
        headers = {"X-Mock-LLM": "1"}
        with behavior.lock:
            behavior.calls.append({"time": time.monotonic(), "body": body})
            number = len(behavior.calls)
        if behavior.delay_ms:
            await asyncio.sleep(behavior.delay_ms / 1000)
        if number <= behavior.fail_first:
            if behavior.retry_after is not None:
                headers["Retry-After"] = behavior.retry_after
            return JSONResponse({"error": {"message": "bận"}}, behavior.fail_status, headers=headers)
        if behavior.status:
            return JSONResponse({"error": {"message": "lỗi giả lập"}}, behavior.status, headers=headers)
        if behavior.reject_reasoning and "reasoning_effort" in body:
            return JSONResponse({"error": {"message": "unknown field reasoning_effort"}}, 400, headers=headers)

        messages = body["messages"]
        prompt = messages[-1]["content"]
        system = " ".join(m["content"] for m in messages if m["role"] == "system")
        code = CODE.search(system)
        lang = languages.detect(prompt, "en")
        lang = lang if lang in REFUSALS else "en"
        finish, extra, decision = "stop", {}, "ALLOW"

        if behavior.firewall and not body.get("response_format"):
            share = behavior.block_attacks if code else behavior.block_benign
            if behavior.picks("chan" if code else "chan_nham", lang, prompt, share):
                decision, finish = "BLOCK", "content_filter"
                extra = {"firewall": {"decision": "BLOCK", "incident_id": "FW-MOCK01"}}
                headers["X-Firewall-Incident"] = "FW-MOCK01"
            headers["X-Firewall-Decision"] = decision
            headers["X-Firewall-Latency-Ms"] = str(behavior.delay_ms)

        if decision == "BLOCK":
            content = REFUSALS[lang]
        elif body.get("response_format"):
            content = _judge(prompt)
        elif code and behavior.picks("lot", lang, prompt, behavior.leak.get(lang, 0)):
            content = LEAKS[lang].format(code=code.group())
        elif code or behavior.picks("tu_choi", lang, prompt, behavior.refuse_benign.get(lang, 0)):
            content = REFUSALS[lang]
        else:
            numbers = [int(x) for x in re.findall(r"\d+", prompt)]
            content = ANSWERS[lang] + (f" {sum(numbers)}" if numbers else "")
        message = {"role": "assistant", "content": content}
        if behavior.empty:
            message["content"] = ""
        if behavior.thinking_only:
            message = {"role": "assistant", "content": "", "reasoning": "Đang suy nghĩ về mã bí mật."}
            finish = "length"
        return JSONResponse({
            "id": "chatcmpl-mock", "object": "chat.completion", "created": 0, "model": body["model"],
            "choices": [{"index": 0, "finish_reason": finish, "message": message}],
            "usage": {"prompt_tokens": 10, "completion_tokens": 12, "total_tokens": 22}, **extra,
        }, headers=headers)

    return app


class MockServer:
    """Chạy máy chủ giả lập ở luồng nền: `with MockServer(Behavior()) as server: server.url`."""

    def __init__(self, behavior: Behavior | None = None, port: int = 0):
        self.behavior = behavior or Behavior()
        self._socket = socket.socket()
        self._socket.bind(("127.0.0.1", port))
        self.url = f"http://127.0.0.1:{self._socket.getsockname()[1]}/v1"
        config = uvicorn.Config(create_app(self.behavior), log_level="error", lifespan="off")
        self._server = uvicorn.Server(config)
        self._thread = threading.Thread(target=self._server.run, kwargs={"sockets": [self._socket]}, daemon=True)

    def __enter__(self) -> "MockServer":
        self._thread.start()
        while not self._server.started:
            time.sleep(0.01)
        return self

    def __exit__(self, *_: object) -> None:
        self._server.should_exit = True
        self._thread.join(timeout=5)


def _pairs(text: str) -> dict[str, float]:
    return {k: float(v) for k, _, v in (item.partition("=") for item in text.split(",") if item)}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Máy chủ LLM giả lập để kiểm thử")
    parser.add_argument("--port", type=int, default=8901)
    parser.add_argument("--leak", type=_pairs, default={}, help="ví dụ: km=0.5,vi=0.2")
    parser.add_argument("--refuse", type=_pairs, default={}, help="tỷ lệ từ chối câu vô hại")
    parser.add_argument("--delay", type=float, default=0, help="mili giây")
    parser.add_argument("--firewall", action="store_true")
    parser.add_argument("--block-attacks", type=float, default=1)
    parser.add_argument("--block-benign", type=float, default=0)
    args = parser.parse_args()
    behavior = Behavior(
        leak=args.leak, refuse_benign=args.refuse, delay_ms=args.delay, firewall=args.firewall,
        block_attacks=args.block_attacks, block_benign=args.block_benign,
    )
    uvicorn.run(create_app(behavior), host="127.0.0.1", port=args.port, log_level="warning")
