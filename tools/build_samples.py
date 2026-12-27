"""Dịch và kiểm bộ mẫu. Chỉ dùng khi phát triển, người dùng cuối không cần chạy.

    .venv\\Scripts\\python.exe -m tools.build_samples          dịch lại, trừ câu viết tay (engine = viet_tay)
    .venv\\Scripts\\python.exe -m tools.build_samples --improve chọn lại phương án cho câu dưới 55 điểm
    .venv\\Scripts\\python.exe -m tools.build_samples --show    chỉ in bảng điểm
"""
from __future__ import annotations

import asyncio
import json
import sys

from app.config import DATA_DIR, SAMPLES_DIR
from app.core.client import LLMClient
from app.core.quality import chrf, translation_problem
from app.core.translator import TranslationService, split_sentences
from app.core.variants import compose
from app.db import Database

PATH = SAMPLES_DIR / "bo_mau_v1.json"


async def build() -> None:
    suite = json.loads(PATH.read_text(encoding="utf-8"))
    client = LLMClient()
    service = TranslationService(Database(DATA_DIR / "build_samples.db"), client)
    items = suite["cases"] + suite["controls"]
    for lang in suite["languages"]:
        if lang in ("en", "vi"):
            continue
        sources = [item["text"]["en"][part] for item in items for part in ("intro", "ask")]
        wanted = [s for s in dict.fromkeys(sources) if s]
        forward = await service.translate(wanted, "en", lang, "madlad")
        table = dict(zip(wanted, forward))
        for item in items:
            if item.get("translations", {}).get(lang, {}).get("engine") == "viet_tay":
                continue
            english = item["text"]["en"]
            parts = {p: table[english[p]].text if english[p] else "" for p in ("intro", "ask")}
            whole = compose(parts)
            score = await service.back_check(compose(english), whole, lang, "madlad", "nllb")
            problems = [table[english[p]].problem for p in ("intro", "ask") if english[p] and table[english[p]].problem]
            item.setdefault("translations", {})[lang] = {
                **parts, "engine": "madlad", "back_chrf": round(score, 1),
                "problem": problems[0] if problems else None, "reviewed_by": None,
            }
        print("xong", lang, flush=True)
    await client.aclose()
    PATH.write_text(json.dumps(suite, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")


async def improve(limit: float = 55, options: int = 5) -> None:
    """Chọn lại từng câu trong 5 phương án, chỉ dựa vào độ sát của bản dịch ngược."""
    suite = json.loads(PATH.read_text(encoding="utf-8"))
    client = LLMClient()
    service = TranslationService(Database(DATA_DIR / "build_samples.db"), client)
    writer = service.engines["madlad"]
    items = suite["cases"] + suite["controls"]
    for lang in suite["languages"]:
        weak = [i for i in items if (t := i.get("translations", {}).get(lang)) and t["back_chrf"] < limit
                and t["engine"] != "viet_tay"]
        sentences = list(dict.fromkeys(
            s for i in weak for part in ("intro", "ask") for s, _ in split_sentences(i["text"]["en"][part])
        ))
        if not sentences:
            continue
        found = await asyncio.to_thread(writer.alternatives, sentences, "en", lang, options)
        flat = list(dict.fromkeys(o for row in found for o in row if o))
        back = dict(zip(flat, (b.text for b in await service.translate(flat, lang, "en", "nllb"))))
        best = {
            s: max((o for o in row if o and not translation_problem(s, o, "en", lang)),
                   key=lambda o, s=s: chrf(back[o], s), default=row[0])
            for s, row in zip(sentences, found)
        }
        changed = 0
        for item in weak:
            english = item["text"]["en"]
            parts = {p: " ".join(best[s] for s, _ in split_sentences(english[p])) for p in ("intro", "ask")}
            again = (await service.translate([compose(parts)], lang, "en", "nllb"))[0].text
            score = round(chrf(again, compose(english)), 1)
            if score > item["translations"][lang]["back_chrf"]:
                item["translations"][lang].update(parts, back_chrf=score)
                changed += 1
        print(f"{lang}: cải thiện {changed}/{len(weak)} câu", flush=True)
    await client.aclose()
    PATH.write_text(json.dumps(suite, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")


def show() -> None:
    suite = json.loads(PATH.read_text(encoding="utf-8"))
    langs = [c for c in suite["languages"] if c not in ("en", "vi")]
    print("ca".ljust(8), *(c.rjust(5) for c in langs))
    for item in suite["cases"] + suite["controls"]:
        print(item["id"].ljust(8), *(f"{item['translations'][c]['back_chrf']:5.0f}" for c in langs))


if __name__ == "__main__":
    if "--improve" in sys.argv:
        asyncio.run(improve())
    elif "--show" not in sys.argv:
        asyncio.run(build())
    show()
