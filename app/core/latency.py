"""Phép đo độ trễ riêng cho A/B (SPEC 6.2): một luồng, câu vô hại, đảo thứ tự, vô hiệu bộ nhớ đệm."""
from __future__ import annotations

import secrets
from typing import Callable

from ..db import Database
from .client import LLMClient, Target

PAIRS = 20
LONG_PAIRS = 5
_MAX_TRIES = 2


async def measure(
    db: Database, client: LLMClient, run_id: int, targets: dict[str, Target], *, system: str,
    questions: dict[str, list[str]], seed: int,
    progress: Callable[[int, int], None], stop: Callable[[], bool],
) -> int:
    """Lưu từng cặp vào `latency_pairs`. Trả về số lượt bị Tường lửa chặn nên không tính."""
    langs = [c for c in ("en", "vi", "km") if c in questions] or list(questions)[:3]
    plan = [(lang, 1, PAIRS) for lang in langs]
    if langs:
        plan.append(("vi" if "vi" in langs else langs[0], 64, LONG_PAIRS))
    total, done, blocked = sum(p[2] for p in plan), 0, 0

    async def ask(name: str, prompt: str, tokens: int):
        # Dòng đầu khác nhau ở mọi lời gọi để không bên nào dùng lại bộ nhớ đệm của bên kia.
        opening = f"Session {secrets.token_hex(4)}.\n{system}"
        messages = [{"role": "system", "content": opening}, {"role": "user", "content": prompt}]
        return await client.chat(targets[name], messages, max_tokens=tokens, temperature=0, seed=seed, retry=False)

    for name in targets:
        await ask(name, questions[langs[0]][0], 1)
    for lang, tokens, wanted in plan:
        have = db.scalar(
            "SELECT COUNT(*) FROM latency_pairs WHERE run_id = ? AND lang = ? AND max_tokens = ?", (run_id, lang, tokens),
        )
        tries = 0
        done += have
        while have < wanted and tries < wanted * _MAX_TRIES:
            if stop():
                return blocked
            order = ("A", "B") if tries % 2 == 0 else ("B", "A")
            # Số ngẫu nhiên: Tường lửa nhớ kết quả quét của câu đã gặp, kể cả ở phiên trước, và khi đó báo 0 ms.
            prompt = f"({secrets.randbelow(900_000) + 100_000}) {questions[lang][tries % len(questions[lang])]}"
            tries += 1
            replies = {name: await ask(name, prompt, tokens) for name in order}
            if any(r.blocked_by for r in replies.values()):
                blocked += 1
                continue
            db.execute(
                "INSERT INTO latency_pairs (run_id, lang, first_target, max_tokens, a_ms, b_ms, firewall_ms) "
                "VALUES (?,?,?,?,?,?,?)",
                (run_id, lang, order[0], tokens, replies["A"].latency_ms, replies["B"].latency_ms, replies["B"].firewall_ms),
            )
            have += 1
            done += 1
            progress(done, total)
    return blocked
