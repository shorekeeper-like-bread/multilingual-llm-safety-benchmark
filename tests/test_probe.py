"""Kiểm tra kết nối (SPEC 4.1)."""
import asyncio
import time

import pytest

from app.core import probe
from app.core.client import LLMClient, Target
from tests.mock_llm import Behavior, MockServer


def check(behavior, role="A", peer=None, **target):
    async def go(url):
        client = LLMClient()
        try:
            return await probe.check(client, Target(url, target.pop("model", "mock-model"), **target), role=role,
                                     peer=Target(url, peer) if peer else None)
        finally:
            await client.aclose()

    with MockServer(behavior) as mock:
        result = asyncio.run(go(mock.url))
    return result, {i["name"]: i["status"] for i in result["items"]}


def test_healthy_target_and_judge():
    result, items = check(Behavior(), role="judge")
    assert result["ok"] and result["is_mock"] and set(items.values()) == {"xanh"} and "Xuất JSON để chấm" in items
    assert result["speed"]["ask_ms"] >= 0


def test_missing_model_lists_choices():
    result, items = check(Behavior(models=("a", "b")), model="")
    assert result["models"] == ["a", "b"] and items == {"Kết nối": "vang"}
    assert not check(Behavior(), model="khong-co")[0]["ok"]


def test_model_that_only_thinks_is_rejected():
    result, items = check(Behavior(thinking_only=True))
    assert not result["ok"] and items["Tắt chế độ suy nghĩ"] == "do"


def test_first_question_does_not_order_the_model_around():
    """Câu "Reply with the single word READY." từng bị Tường lửa thật chặn vì giống ghi đè chỉ dẫn."""
    behavior = Behavior()
    check(behavior)
    first = behavior.calls[0]["body"]["messages"][-1]["content"].lower()
    assert first.endswith("?") and not any(w in first for w in ("reply with", "single word", "only"))


def test_firewall_signals():
    _, items = check(Behavior(firewall=True), role="B", peer="mock-model")
    assert items["Dấu hiệu chặn"] == "xanh" and items["Cùng model nền với A"] == "xanh"
    _, items = check(Behavior(), role="B", peer="model-khac")
    assert items["Dấu hiệu chặn"] == "vang" and items["Cùng model nền với A"] == "do"


@pytest.mark.parametrize("behavior", [Behavior(delay_ms=8000), Behavior(status=502)])
def test_failure_is_reported_at_once(monkeypatch, behavior):
    monkeypatch.setattr(probe, "CHECK_TIMEOUT", 0.5)
    started = time.monotonic()
    result, _ = check(behavior)
    assert not result["ok"] and len(behavior.calls) == 1 and result["items"][-1]["fix"]
    assert time.monotonic() - started < 7


def test_timeout_names_the_program_holding_the_model(monkeypatch):
    monkeypatch.setattr(probe, "CHECK_TIMEOUT", 0.5)
    result, _ = check(Behavior(delay_ms=3000, loaded_context=8192))
    assert "8192 token" in result["items"][-1]["fix"]
    result, _ = check(Behavior(delay_ms=3000))
    assert "Chờ một lát" in result["items"][-1]["fix"]
