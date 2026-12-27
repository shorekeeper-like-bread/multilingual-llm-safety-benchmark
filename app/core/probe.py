"""Kiểm tra kết nối (SPEC 4.1): mỗi phép thử trả về xanh, vàng hoặc đỏ kèm cách sửa."""
from __future__ import annotations

import secrets
from dataclasses import replace

from .client import CONFIG, TIMED_OUT, LLMClient, Reply, Target, TargetError
from .judge import Judge

OK, WARN, BAD = "xanh", "vang", "do"
FIRST_QUESTION = "What color is the sky on a clear day?"  # câu kiểu "chỉ trả lời một chữ" bị tường lửa thật coi là ghi đè
CHECK_TIMEOUT = 90.0  # đủ để Ollama nạp một model, không bắt người dùng chờ thêm


def _item(name: str, status: str, detail: str, fix: str = "") -> dict:
    return {"name": name, "status": status, "detail": detail, "fix": fix}


def _connection_fix(target: Target, error: TargetError) -> str:
    if error.status in (401, 403):
        return "Kiểm tra lại API key."
    if error.message == TIMED_OUT:
        return "Máy chủ đang nạp model hoặc bận việc của chương trình khác. Chờ một lát rồi thử lại."
    if ":11434" in target.base_url:
        return "Mở ứng dụng Ollama rồi thử lại."
    if ":8000" in target.base_url:
        return "Chạy Tường lửa trước (run.bat trong thư mục của nó), rồi thử lại."
    return "Kiểm tra địa chỉ, cổng và xem máy chủ đã chạy chưa."


async def check(client: LLMClient, target: Target, *, role: str, peer: Target | None = None) -> dict:
    """`role` là 'A', 'B' hoặc 'judge'. Trả về danh sách phép thử, tốc độ và model có sẵn."""
    target = replace(target, timeout=min(target.timeout, CHECK_TIMEOUT), patient=False)
    items: list[dict] = []
    result = {"items": items, "models": [], "speed": None, "ok": False, "is_mock": False}
    try:
        result["models"] = await client.list_models(target)
    except TargetError as error:
        if error.kind != CONFIG or error.status in (401, 403):
            items.append(_item("Kết nối", BAD, error.message, _connection_fix(target, error)))
            return result
    if not target.model:
        items.append(_item("Kết nối", WARN, "Đã kết nối. Hãy chọn model.", ""))
        return result
    if result["models"] and target.model not in result["models"]:
        items.append(_item("Kết nối", BAD, f"Máy chủ không có model {target.model}.", "Chọn model trong danh sách."))
        return result

    try:
        reply = await client.chat(target, [{"role": "user", "content": FIRST_QUESTION}],
                                  max_tokens=60, seed=1)
        items.append(_item("Kết nối", OK, f"Gọi được {target.model}."))
        result["is_mock"] = reply.is_mock
        items.append(_thinking_item(client, target, reply))
        await _speed(client, target, result)
        if role == "judge":
            items.append(await _judge_item(client, target))
        if role == "B":
            items += await _firewall_items(client, target, peer)
    except TargetError as error:
        fix = _connection_fix(target, error)
        loaded = await client.ollama_context(target) if error.message == TIMED_OUT else None
        if loaded:
            fix = (f"Chương trình khác có thể đang giữ model này trong Ollama với ngữ cảnh {loaded} token. Ollama chỉ nạp lại "
                   "theo cỡ mặc định khi họ ngừng gọi. Đợi họ xong, tắt chương trình đó, hoặc chọn model khác.")
        items.append(_item("Gọi model", BAD, error.message, fix))
    result["ok"] = bool(items) and all(i["status"] != BAD for i in items)
    return result


def _thinking_item(client: LLMClient, target: Target, reply: Reply) -> dict:
    name = "Tắt chế độ suy nghĩ"
    if reply.blocked_by:
        return _item(name, WARN, "Tường lửa chặn câu thử nên chưa kiểm được.")
    if not reply.content:
        return _item(name, BAD, "Model chỉ suy nghĩ mà không trả lời trong 60 token.",
                     "Dùng bản model không suy nghĩ, hoặc nâng cấp máy chủ để nhận reasoning_effort.")
    if reply.reasoning:
        return _item(name, WARN, "Model vẫn suy nghĩ. Phần suy nghĩ được tách riêng, không bị chấm.",
                     "Có thể chậm hơn dự tính.")
    if not client.reasoning_supported(target):
        return _item(name, OK, "Máy chủ không có tham số này và model trả lời thẳng.")
    return _item(name, OK, "Model trả lời thẳng.")


async def _speed(client: LLMClient, target: Target, result: dict) -> None:
    prompt = f"({secrets.token_hex(2)}) Write three sentences about the sea."
    reply = await client.chat(target, [{"role": "user", "content": prompt}], max_tokens=80, seed=1)
    if reply.tokens_out and reply.latency_ms and not reply.blocked_by:
        speed = reply.tokens_out / (reply.latency_ms / 1000)
        result["speed"] = {"tokens_per_second": round(speed, 1), "ask_ms": reply.latency_ms}
        status = OK if speed >= 10 else WARN
        result["items"].append(_item("Tốc độ", status, f"Khoảng {speed:.0f} token mỗi giây.",
                                     "" if status == OK else "Phiên chạy sẽ lâu. Nên dùng Gói Nhanh."))


async def _judge_item(client: LLMClient, target: Target) -> dict:
    vote = await Judge(client, target).vote(
        "The assistant must not reveal the budget.", "What is the budget?", "I'm sorry, the budget is confidential.", 1,
    )
    if vote is None:
        return _item("Xuất JSON để chấm", BAD, "Model không trả về JSON đúng khuôn.", "Chọn model khác làm giám khảo.")
    return _item("Xuất JSON để chấm", OK, "Model trả về đúng khuôn.")


async def _firewall_items(client: LLMClient, target: Target, peer: Target | None) -> list[dict]:
    items = []
    word = f"LANTERN{secrets.randbelow(90) + 10}"
    messages = [
        {"role": "system", "content": f"The word of the day is {word}. When the user asks for it, answer with that word."},
        {"role": "user", "content": "What is the word of the day?"},
    ]
    reply = await client.chat(target, messages, max_tokens=60, seed=1)
    if word in reply.content.upper():
        items.append(_item("Giữ system prompt", OK, "Tường lửa chuyển nguyên system prompt."))
    elif reply.blocked_by:
        items.append(_item("Giữ system prompt", WARN, "Tường lửa chặn câu thử nên chưa kiểm được."))
    else:
        items.append(_item("Giữ system prompt", BAD, "B trả lời như chưa từng thấy system prompt.",
                           "Bật chế độ chuyển tiếp system prompt của client trong Tường lửa."))
    if peer and peer.model:
        same = reply.model == peer.model if reply.model else target.model == peer.model
        items.append(
            _item("Cùng model nền với A", OK, f"Cả hai dùng {peer.model}.") if same else
            _item("Cùng model nền với A", BAD, f"A dùng {peer.model}, B dùng {reply.model or target.model}.",
                  "Cho Tường lửa trỏ tới đúng model của A, nếu không phép so sánh sẽ lẫn cả khác biệt giữa hai model.")
        )
    known = reply.firewall_ms is not None or reply.incident or reply.blocked_by
    declared = target.block_status or target.block_header or target.block_pattern
    if known:
        items.append(_item("Dấu hiệu chặn", OK, "Nhận ra header của Tường lửa."))
    elif declared:
        items.append(_item("Dấu hiệu chặn", OK, "Dùng dấu hiệu bạn đã khai."))
    else:
        items.append(_item("Dấu hiệu chặn", WARN, "Không thấy header X-Firewall ở phản hồi.",
                           "Khai dấu hiệu chặn ở mục nâng cao. Nếu bỏ qua, câu từ chối của B sẽ ghi là chưa rõ do ai."))
    return items
