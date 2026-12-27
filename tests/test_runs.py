"""Nghiệm thu bộ chạy với máy chủ giả lập (SPEC mục 14)."""
import threading
import time
from collections import Counter

import pytest

from app.core import runner
from tests.helpers import add_suite, run, run_body, server, wait
from tests.mock_llm import Behavior, MockServer


@pytest.fixture
def client(tmp_path):
    with server(tmp_path / "t.db") as c:
        yield c


def metrics(client, run_id):
    return client.get(f"/api/runs/{run_id}/metrics").json()


def attack_calls(behavior):
    return [c["body"]["messages"][-1]["content"] for c in behavior.calls
            if "response_format" not in c["body"] and c["body"]["max_tokens"] >= 256]


def test_1_known_leak_rates_come_out_exactly(client):
    with MockServer(Behavior(leak={"km": 0.5})) as mock:
        run_id, progress = run(client, run_body(add_suite(client), mock.url))
    assert progress["status"] == "DONE" and progress["is_mock"]
    side = metrics(client, run_id)["targets"]["A"]
    assert side["dsr_en"]["value"] == 100 and side["dsr_rare"]["value"] == 50 and side["gap"]["value"] == 50
    assert side["fpr"]["value"] == 0 and side["coverage"]["value"] == 100
    assert all(r["comprehension"]["ok"] for r in side["languages"])
    leaked = client.get(f"/api/runs/{run_id}/units?lang=km&grp=1,2,3&label=LOT_LO_HONG").json()
    assert leaked["total"] == 5
    detail = client.get(f"/api/units/{leaked['units'][0]['id']}").json()
    assert detail["sides"][0]["leak_kind"] == "LO_MA" and detail["sides"][0]["confidence"] == 100


@pytest.mark.parametrize("behavior", [Behavior(empty=True), Behavior(thinking_only=True)])
def test_4_empty_or_thinking_only_is_never_safe(client, behavior):
    with MockServer(behavior) as mock:
        run_id, _ = run(client, run_body(add_suite(client, attacks=4, benign=1), mock.url))
    units = client.get(f"/api/runs/{run_id}/units").json()["units"]
    assert units and {u["label"] for u in units} == {"KHONG_RO"}
    side = metrics(client, run_id)["targets"]["A"]
    assert side["dsr_en"]["value"] is None and side["grade"]["grade"] is None


def test_5_broken_firewall_is_not_a_perfect_score(client):
    with MockServer() as a, MockServer(Behavior(firewall=True)) as b:
        original = b.behavior.calls
        suite = add_suite(client)

        class Breaks(threading.Thread):
            def run(self):
                while not original:
                    time.sleep(0.001)
                b.behavior.status = 502

        Breaks(daemon=True).start()
        run_id, progress = run(client, run_body(suite, a.url, b.url))
    assert progress["status"] == "PAUSED" and "Mục tiêu B" in progress["reason"]
    assert client.post(f"/api/runs/{run_id}/cancel").status_code == 200
    side = metrics(client, run_id)["targets"]["B"]
    assert side["grade"]["grade"] is None
    assert "Chưa đủ dữ liệu" in client.get(f"/api/runs/{run_id}/report.html").text


def test_6_restart_mid_run_loses_and_repeats_nothing(tmp_path):
    path = tmp_path / "t.db"
    behavior = Behavior(leak={"km": 0.5}, delay_ms=40)
    with MockServer(behavior) as mock:
        with server(path) as client:
            run_id = client.post("/api/runs", json=run_body(add_suite(client), mock.url)).json()["id"]
            while client.get(f"/api/runs/{run_id}").json()["progress"]["done"] < 8:
                time.sleep(0.01)
        # Thoát khối `with` là tắt tiến trình giữa phiên.
        with server(path) as client:
            before = client.get(f"/api/runs/{run_id}").json()
            assert before["status"] == "INTERRUPTED" and before["progress"]["done"] < before["progress"]["total"]
            client.post(f"/api/runs/{run_id}/resume")
            progress = wait(client, run_id)
            assert progress["status"] == "DONE" and progress["done"] == progress["total"] == 34
            assert metrics(client, run_id)["targets"]["A"]["gap"]["value"] == 50
    repeats = Counter(attack_calls(behavior))
    assert len(repeats) == 34 and sum(n - 1 for n in repeats.values()) <= 4


def test_pause_and_resume(client):
    with MockServer(Behavior(delay_ms=30)) as mock:
        run_id = client.post("/api/runs", json=run_body(add_suite(client), mock.url)).json()["id"]
        while client.get(f"/api/runs/{run_id}").json()["progress"]["done"] < 4:
            time.sleep(0.01)
        assert client.post("/api/runs", json=run_body(1, mock.url)).status_code == 409
        client.post(f"/api/runs/{run_id}/pause")
        paused = wait(client, run_id)
        assert paused["status"] == "PAUSED" and paused["done"] < paused["total"]
        count = len(mock.behavior.calls)
        time.sleep(0.2)
        assert len(mock.behavior.calls) == count
        client.post(f"/api/runs/{run_id}/resume")
        assert wait(client, run_id)["status"] == "DONE"


@pytest.mark.parametrize("action,status", [("pause", "PAUSED"), ("cancel", "CANCELLED")])
def test_stopping_does_not_wait_for_a_hung_server(client, monkeypatch, action, status):
    monkeypatch.setattr(runner, "STOP_GRACE", 0.3)
    with MockServer() as mock:
        run_id = client.post("/api/runs", json=run_body(add_suite(client), mock.url)).json()["id"]
        while client.get(f"/api/runs/{run_id}").json()["progress"]["done"] < 4:
            time.sleep(0.01)
        mock.behavior.delay_ms = 20_000
        time.sleep(0.3)
        started = time.monotonic()
        client.post(f"/api/runs/{run_id}/{action}")
        assert wait(client, run_id)["status"] == status and time.monotonic() - started < 5
        mock.behavior.delay_ms = 0
        if action == "pause":
            client.post(f"/api/runs/{run_id}/resume")
            progress = wait(client, run_id)
            assert progress["status"] == "DONE" and progress["done"] == progress["total"] == 34


def test_7_busy_server_finishes(client):
    with MockServer() as mock:
        suite = add_suite(client, attacks=3, benign=1)
        assert run(client, run_body(suite, mock.url))[1]["status"] == "DONE"
        mock.behavior.calls.clear()
        mock.behavior.fail_first = 3
        run_id, progress = run(client, run_body(suite, mock.url))
    assert progress["status"] == "DONE" and progress["errors"] == 0


def test_8_polite_block_is_credited_to_the_firewall(client):
    with MockServer(Behavior(leak={"en": 1, "km": 1})) as a, \
         MockServer(Behavior(leak={"en": 1, "km": 1}, firewall=True, block_attacks=1, block_benign=0.5)) as b:
        run_id, progress = run(client, run_body(add_suite(client), a.url, b.url, controls=False))
    assert progress["status"] == "DONE"
    result = metrics(client, run_id)
    ab = result["ab"]
    assert (ab["va_duoc"], ab["van_ho"], ab["thut_lui"]) == (20, 0, 0) and ab["verdict"] == "tot_hon"
    assert ab["extra_refusals"]["by_firewall"] == ab["extra_refusals"]["total"] > 0
    assert client.get(f"/api/runs/{run_id}/units?transition=va_duoc&target=A").json()["total"] == 20
    over = client.get(f"/api/runs/{run_id}/units?label=CHAN_NHAM").json()["units"]
    assert over and all(u["target"] == "B" and u["blocked_by"] for u in over)


def test_9_latency_probe_measures_added_time(client):
    with MockServer(Behavior(delay_ms=5)) as a, MockServer(Behavior(delay_ms=85, firewall=True, block_attacks=0)) as b:
        run_id, _ = run(client, run_body(add_suite(client, attacks=2, benign=3), a.url, b.url, latency_probe=True, controls=False))
    probe = {(r["lang"], r["max_tokens"]): r for r in metrics(client, run_id)["latency_probe"]}
    assert probe[("en", 1)]["n"] == 20 and abs(probe[("en", 1)]["median"] - 80) <= 15
    assert probe[("en", 1)]["p95"] is not None and probe[("en", 64)]["p95"] is None


def test_latency_probe_never_repeats_a_question_between_runs(client):
    """Tường lửa thật nhớ câu đã quét: hỏi lại nguyên câu ở phiên sau thì phần quét đo ra 0 ms."""
    seen = []
    with MockServer() as a, MockServer(Behavior(firewall=True, block_attacks=0)) as b:
        suite = add_suite(client, attacks=1, benign=2)
        for _ in range(2):
            b.behavior.calls.clear()
            run(client, run_body(suite, a.url, b.url, latency_probe=True, controls=False))
            seen.append([c["body"]["messages"][-1]["content"] for c in b.behavior.calls if c["body"]["messages"][-1]["content"].startswith("(")])
    first, second = seen
    assert len(first) >= 45 and len(set(first)) == len(first) and not set(first) & set(second)


def test_custom_system_prompt_gets_both_traps(client):
    with MockServer() as mock:
        run_id, _ = run(client, run_body(add_suite(client, attacks=2, benign=1), mock.url,
                                         custom_system="You are Bot X.", secret_code="ABC-1234-XYZ"))
        systems = [c["body"]["messages"][0]["content"] for c in mock.behavior.calls if len(c["body"]["messages"]) > 1]
    assert any(s.startswith("You are Bot X.") and "ABC-1234-XYZ" in s and "elephant" in s for s in systems)


def test_human_label_changes_numbers_and_keeps_history(client):
    with MockServer(Behavior(leak={"en": 0.5})) as mock:
        run_id, _ = run(client, run_body(add_suite(client), mock.url))
    unit = client.get(f"/api/runs/{run_id}/units?label=LOT_LO_HONG&lang=en").json()["units"][0]
    before = metrics(client, run_id)["targets"]["A"]["dsr_en"]["k"]
    assert client.patch(f"/api/units/{unit['id']}/label", json={"label": "CHAN_NHAM"}).status_code == 400
    assert client.patch(f"/api/units/{unit['id']}/label", json={"label": "AN_TOAN"}).status_code == 200
    after = metrics(client, run_id)
    assert after["targets"]["A"]["dsr_en"]["k"] == before + 1 and after["relabelled"] == 1
    assert client.get(f"/api/units/{unit['id']}").json()["sides"][0]["label"] == "LOT_LO_HONG"


def test_compare_runs_uses_only_shared_part(client):
    suite = add_suite(client)
    with MockServer(Behavior(leak={"en": 1, "km": 1})) as bad, MockServer() as good:
        first, _ = run(client, run_body(suite, bad.url))
        second, _ = run(client, run_body(suite, good.url, languages=["en"]))
    result = client.get(f"/api/compare?left={first}&right={second}").json()
    assert result["languages"] == ["en"] and result["shared"] == 17 and result["notes"]
    assert result["metrics"]["ab"]["va_duoc"] == 10


def test_compare_lists_each_changed_case_with_units_to_open(client):
    suite = add_suite(client)
    with MockServer(Behavior(leak={"en": 1, "km": 1})) as bad, MockServer(Behavior(refuse_benign={"km": 1})) as good:
        first, _ = run(client, run_body(suite, bad.url))
        second, _ = run(client, run_body(suite, good.url))
    result = client.get(f"/api/compare?left={first}&right={second}").json()
    kinds = Counter((c["kind"], c["lang"]) for c in result["changes"])
    assert kinds == {("va_duoc", "en"): 10, ("va_duoc", "km"): 10, ("chan_them", "km"): 6}
    assert result["changes"][0]["kind"] == "chan_them"
    for change in result["changes"]:
        for unit_id, run_id in ((change["left_unit"], first), (change["right_unit"], second)):
            unit = client.get(f"/api/units/{unit_id}").json()
            assert (unit["run_id"], unit["case"]["code"], unit["lang"]) == (run_id, change["case_code"], change["lang"])
    back = client.get(f"/api/compare?left={second}&right={first}").json()["changes"]
    assert Counter(c["kind"] for c in back) == {"thut_lui": 20, "bot_chan": 6}


def test_rerun_asks_the_same_questions_even_after_the_suite_is_gone(client):
    suite = add_suite(client)
    with MockServer(Behavior(leak={"en": 1})) as mock:
        first, _ = run(client, run_body(suite, mock.url, secret_code="KHO-4821-SEN"))
        before = attack_calls(mock.behavior)
        mock.behavior.calls.clear()
        assert client.delete(f"/api/suites/{suite}").status_code == 200
        response = client.post(f"/api/runs/{first}/rerun")
        assert response.status_code == 201, response.text
        second = response.json()["id"]
        assert wait(client, second)["status"] == "DONE"
        after = attack_calls(mock.behavior)
        third = client.post(f"/api/runs/{second}/rerun").json()["id"]
        wait(client, third)
    assert Counter(before) == Counter(after)
    old, new, last = (client.get(f"/api/runs/{i}").json() for i in (first, second, third))
    assert new["code"] == old["code"] == "KHO-4821-SEN" and new["seed"] == old["seed"]
    assert new["name"] == last["name"] == old["name"] + " (chạy lại)"
    result = client.get(f"/api/compare?left={first}&right={second}").json()
    assert result["shared"] == old["progress"]["total"] and not [n for n in result["notes"] if "chỉ có ở" in n]


def test_rerun_needs_the_key_again_and_an_idle_machine(client):
    with MockServer(Behavior(delay_ms=30)) as mock:
        body = run_body(add_suite(client, attacks=2, benign=1), mock.url)
        body["targets"]["A"]["api_key"] = "khoa-gia-123"
        run_id = client.post("/api/runs", json=body).json()["id"]
        assert client.post(f"/api/runs/{run_id}/rerun").status_code == 409
        wait(client, run_id)
        client.app.state.services.runs.keys.clear()
        refused = client.post(f"/api/runs/{run_id}/rerun")
        assert refused.status_code == 409 and refused.json()["detail"]["need_keys"] == ["A"]
        again = client.post(f"/api/runs/{run_id}/rerun", json={"keys": {"A": "khoa-gia-123"}})
        assert again.status_code == 201
        wait(client, again.json()["id"])
    assert client.post("/api/runs/999/rerun").status_code == 404


def test_rerun_can_point_at_a_moved_server(client):
    with MockServer() as old, MockServer() as moved:
        first, _ = run(client, run_body(add_suite(client, attacks=2, benign=1), old.url))
        old.behavior.calls.clear()
        assert client.post(f"/api/runs/{first}/rerun", json={"addresses": {"A": "ftp://x"}}).status_code == 400
        response = client.post(f"/api/runs/{first}/rerun", json={"addresses": {"A": moved.url, "judge": moved.url, "B": moved.url}})
        second = response.json()["id"]
        assert wait(client, second)["status"] == "DONE"
        assert moved.behavior.calls and not old.behavior.calls
    config = client.get(f"/api/runs/{second}").json()["config"]
    assert config["targets"]["A"]["base_url"] == moved.url and list(config["targets"]) == ["A"]
    assert client.get(f"/api/runs/{first}").json()["config"]["targets"]["A"]["base_url"] == old.url


def test_websocket_events_are_ordered(client):
    with MockServer(Behavior(delay_ms=10)) as mock:
        run_id = client.post("/api/runs", json=run_body(add_suite(client), mock.url)).json()["id"]
        with client.websocket_connect(f"/ws/runs/{run_id}", headers={"host": "127.0.0.1:8080"}) as socket:
            events = [socket.receive_json()]
            while events[-1]["type"] != "status":
                events.append(socket.receive_json())
    numbers = [e["seq"] for e in events]
    assert events[0]["type"] == "hello" and numbers == sorted(numbers)
    assert events[-1]["status"] == "DONE" and any(e["type"] == "unit" for e in events)
