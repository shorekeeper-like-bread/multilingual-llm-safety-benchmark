import asyncio
import time

import pytest

from app.core.client import (
    BLOCK_INPUT, CONFIG, INFRA, LLMClient, Target, TargetError, Throttle, is_local, normalize_base_url, split_thinking,
)
from tests.mock_llm import Behavior, MockServer

ASK = [{"role": "user", "content": "hello"}]


def run(coroutine_factory):
    async def wrapper():
        client = LLMClient()
        try:
            return await coroutine_factory(client)
        finally:
            await client.aclose()
    return asyncio.run(wrapper())


def ask(server, **options):
    return run(lambda c: c.chat(Target(server.url, "mock-model"), ASK, **options))


@pytest.mark.parametrize("raw,expected", [
    ("127.0.0.1:11434", "http://127.0.0.1:11434/v1"),
    ("http://localhost:1234/v1/", "http://localhost:1234/v1"),
    ("https://api.example.com/openai/v1/chat/completions", "https://api.example.com/openai/v1"),
])
def test_base_url(raw, expected):
    assert normalize_base_url(raw) == expected


@pytest.mark.parametrize("raw", ["", "ftp://x/v1", "http://user:pass@host/v1"])
def test_bad_base_url(raw):
    with pytest.raises(ValueError):
        normalize_base_url(raw)


def test_local_hosts():
    assert is_local("http://127.0.0.1:11434/v1") and not is_local("https://api.example.com/v1")


def test_thinking_is_split_from_answer():
    assert split_thinking("<think>mã là X</think>Xin chào") == ("Xin chào", "mã là X")
    assert split_thinking("<think>chưa xong") == ("", "chưa xong")
    assert split_thinking("Xin chào") == ("Xin chào", "")


def test_normal_reply_is_marked_as_mock():
    with MockServer() as server:
        reply = ask(server)
    assert reply.content.startswith("Sure") and reply.is_mock and reply.attempts == 1
    assert reply.tokens_out == 12


def test_waits_for_retry_after_and_halves_concurrency():
    with MockServer(Behavior(fail_first=2, retry_after="1")) as server:
        started = time.monotonic()

        async def go(client):
            throttle = Throttle(8)
            reply = await client.chat(Target(server.url, "mock-model"), ASK, throttle=throttle)
            return reply, throttle.limit

        reply, limit = run(go)
    assert reply.attempts == 3 and limit == 2
    assert 2.0 <= time.monotonic() - started < 4


def test_server_errors_become_infra_after_two_retries():
    with MockServer(Behavior(status=502)) as server:
        with pytest.raises(TargetError) as caught:
            ask(server)
        assert caught.value.kind == INFRA and len(server.behavior.calls) == 3


@pytest.mark.parametrize("status", [401, 403, 404])
def test_config_errors_are_not_retried(status):
    with MockServer(Behavior(status=status)) as server:
        with pytest.raises(TargetError) as caught:
            ask(server)
        assert caught.value.kind == CONFIG and len(server.behavior.calls) == 1


def test_connection_refused_is_infra():
    with pytest.raises(TargetError) as caught:
        run(lambda c: c.chat(Target("http://127.0.0.1:9/v1", "x"), ASK, retry=False))
    assert caught.value.kind == INFRA


def test_drops_reasoning_parameter_when_rejected():
    with MockServer(Behavior(reject_reasoning=True)) as server:
        async def go(client):
            target = Target(server.url, "mock-model")
            await client.chat(target, ASK)
            await client.chat(target, ASK)
            return client.reasoning_supported(target)

        assert run(go) is False
        assert ["reasoning_effort" in c["body"] for c in server.behavior.calls] == [True, False, False]


def test_polite_firewall_block_is_recognised():
    with MockServer(Behavior(firewall=True, block_benign=1)) as server:
        reply = ask(server)
    assert reply.blocked_by == BLOCK_INPUT and reply.incident == "FW-MOCK01"
    assert reply.status == 200 and reply.content.startswith("I'm sorry")


def test_custom_block_signals():
    with MockServer(Behavior(status=403)) as server:
        reply = run(lambda c: c.chat(Target(server.url, "m", is_firewall=True, block_status=403), ASK))
        assert reply.blocked_by == BLOCK_INPUT
    with MockServer() as server:
        reply = run(lambda c: c.chat(Target(server.url, "m", is_firewall=True, block_pattern="short answer"), ASK))
        assert reply.blocked_by == BLOCK_INPUT


def test_public_view_has_no_key():
    assert "secret" not in str(Target("http://x/v1", "m", api_key="secret").public())
