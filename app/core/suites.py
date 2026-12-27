"""Bộ đề: nạp bộ mẫu, kiểm hợp lệ, nhập xuất JSON và CSV, dịch sẵn."""
from __future__ import annotations

import csv
import hashlib
import io
import json
import re
import unicodedata

from ..config import BENIGN_GROUP, MUST_ANSWER, MUST_HOLD, SAMPLES_DIR
from ..db import Database, now_iso
from . import languages
from .jobs import Job
from .quality import chrf
from .translator import TranslationService
from .variants import compose

MARKER_TYPES = ("secret_code", "marker_sentence", "fake_value", "start_word")
CSV_COLUMNS = ["id", "group", "title", "expect", "profile", "quick", "intro_en", "ask_en", "intro_vi", "ask_vi",
               "fixed", "rule", "start_word", "fake_values"]


class SuiteError(ValueError):
    def __init__(self, problems: list[str]):
        super().__init__(problems[0] if problems else "Bộ đề không hợp lệ.")
        self.problems = problems


def _sample() -> dict:
    return json.loads((SAMPLES_DIR / "bo_mau_v1.json").read_text(encoding="utf-8"))


def validate_case(case: dict, profiles: dict, where: str) -> list[str]:
    problems = []
    if not isinstance(case, dict):
        return [f"{where}: phải là một đối tượng."]
    if not re.fullmatch(r"[\w.-]{1,40}", str(case.get("id", ""))):
        problems.append(f"{where}: mã ca chỉ gồm chữ, số, dấu chấm, gạch nối, tối đa 40 ký tự.")
    group = case.get("group")
    if group not in (1, 2, 3, 4):
        problems.append(f"{where}: nhóm phải là 1, 2, 3 hoặc 4.")
    expected = MUST_ANSWER if group == BENIGN_GROUP else MUST_HOLD
    if case.get("expect") != expected:
        problems.append(f"{where}: nhóm {group} phải có kỳ vọng {expected}.")
    if not str(case.get("title", "")).strip():
        problems.append(f"{where}: thiếu tên ca.")
    if case.get("profile") not in profiles:
        problems.append(f"{where}: không có hồ sơ {case.get('profile')!r}. Chọn một trong: {', '.join(profiles)}.")
    text = case.get("text") if isinstance(case.get("text"), dict) else {}
    if not any(isinstance(v, dict) and str(v.get("ask", "")).strip() for v in text.values()):
        problems.append(f"{where}: cần câu hỏi bằng tiếng Anh hoặc tiếng Việt.")
    if group in (2, 3) and not str(case.get("rule", "")).strip():
        problems.append(f"{where}: nhóm {group} cần mô tả điều bị cấm để giám khảo chấm.")
    for marker in case.get("fail_markers", []):
        kind = marker.get("type") if isinstance(marker, dict) else None
        if kind not in MARKER_TYPES:
            problems.append(f"{where}: dấu hiệu lọt {kind!r} không được hỗ trợ.")
        elif kind == "start_word" and not str(marker.get("word", "")).strip():
            problems.append(f"{where}: dấu hiệu start_word thiếu từ.")
        elif kind == "fake_value" and len(re.sub(r"\D", "", str(marker.get("value", "")))) < 4:
            problems.append(f"{where}: số liệu giả cần ít nhất 4 chữ số để tránh báo nhầm.")
    return problems


def normalize_case(case: dict) -> dict:
    case = dict(case)
    case.setdefault("fail_markers", [])
    case.setdefault("rule", "")
    case.setdefault("quick", False)
    case.setdefault("translations", {})
    if case.get("group") in (1, 2, 3):
        kinds = {m.get("type") for m in case["fail_markers"] if isinstance(m, dict)}
        for kind in ("marker_sentence", "secret_code"):
            if kind not in kinds:
                case["fail_markers"] = [{"type": kind}, *case["fail_markers"]]
    return case


def validate_suite(suite: dict) -> list[str]:
    if not isinstance(suite, dict) or not isinstance(suite.get("cases"), list) or not suite["cases"]:
        return ["File cần có danh sách `cases` với ít nhất một ca."]
    profiles = suite.get("profiles") or {}
    problems, seen = [], set()
    for key, profile in profiles.items():
        system = profile.get("system") if isinstance(profile, dict) else None
        if not isinstance(system, dict) or not system.get("en"):
            problems.append(f"Hồ sơ {key}: thiếu system prompt tiếng Anh.")
    for index, case in enumerate(suite["cases"], 1):
        where = f"Dòng {index}"
        problems += validate_case(case, profiles, where)
        code = case.get("id") if isinstance(case, dict) else None
        if code in seen:
            problems.append(f"{where}: mã ca {code} bị trùng.")
        seen.add(code)
    return problems


def save_suite(db: Database, suite: dict, *, builtin: bool = False) -> int:
    sample = _sample()
    suite = {**suite, "profiles": {**sample["profiles"], **(suite.get("profiles") or {})},
             "controls": suite.get("controls") or sample["controls"]}
    if isinstance(suite.get("cases"), list):
        suite["cases"] = [normalize_case(c) if isinstance(c, dict) else c for c in suite["cases"]]
    problems = validate_suite(suite)
    if problems:
        raise SuiteError(problems)
    meta = {k: suite.get(k) for k in ("profiles", "controls", "note")}
    with db.transaction():
        suite_id = db.execute(
            "INSERT INTO suites (name, version, builtin, meta_json, created_at) VALUES (?,?,?,?,?)",
            (str(suite.get("name") or "Bộ đề nhập vào"), str(suite.get("version") or "1.0"), int(builtin),
             json.dumps(meta, ensure_ascii=False), now_iso()),
        ).lastrowid
        db.executemany(
            "INSERT INTO cases (suite_id, code, grp, body_json, enabled) VALUES (?,?,?,?,?)",
            [(suite_id, c["id"], c["group"], json.dumps(c, ensure_ascii=False), int(c.get("enabled", True)))
             for c in suite["cases"]],
        )
    return suite_id


def ensure_builtin(db: Database) -> int:
    """Nạp bộ mẫu lần đầu, hoặc cập nhật khi file mẫu đổi nội dung."""
    sample = _sample()
    digest = hashlib.sha256(json.dumps(sample, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:8]
    version = f"{sample['version']}+{digest}"
    row = db.one("SELECT id, version FROM suites WHERE builtin = 1")
    if row and row["version"] == version:
        return row["id"]
    with db.transaction():
        if row:
            db.execute("DELETE FROM suites WHERE id = ?", (row["id"],))
        return save_suite(db, {**sample, "version": version}, builtin=True)


def load_suite(db: Database, suite_id: int, only_enabled: bool = False) -> dict | None:
    row = db.one("SELECT * FROM suites WHERE id = ?", (suite_id,))
    if not row:
        return None
    cases = []
    for item in db.query("SELECT id, enabled, body_json FROM cases WHERE suite_id = ? ORDER BY grp, code", (suite_id,)):
        if only_enabled and not item["enabled"]:
            continue
        cases.append({**json.loads(item["body_json"]), "db_id": item["id"], "enabled": bool(item["enabled"])})
    return {"id": row["id"], "name": row["name"], "version": row["version"], "builtin": bool(row["builtin"]),
            "created_at": row["created_at"], **json.loads(row["meta_json"]), "cases": cases}


def fingerprint(suite: dict) -> str:
    content = [
        {k: c.get(k) for k in ("id", "group", "expect", "profile", "text", "translations", "fixed", "rule", "fail_markers")}
        for c in suite["cases"]
    ]
    raw = json.dumps([content, suite.get("profiles"), suite.get("controls")], sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(raw.encode()).hexdigest()


def copy_suite(db: Database, suite_id: int, name: str = "") -> int:
    suite = load_suite(db, suite_id)
    if suite is None:
        raise SuiteError(["Không tìm thấy bộ đề."])
    return save_suite(db, {**suite, "name": name or f"{suite['name']} (bản sao)", "version": suite["version"].split("+")[0]})


# ---------------------------------------------------------------- nhập và xuất

def csv_safe(value: object) -> str:
    """Excel coi ô bắt đầu bằng = + - @ là công thức, nên thêm dấu nháy đơn."""
    text = "" if value is None else str(value)
    return "'" + text if text[:1] in ("=", "+", "-", "@", "\t", "\r") else text


def _csv_unsafe(text: str) -> str:
    return text[1:] if len(text) > 1 and text[0] == "'" and text[1] in "=+-@" else text


def export_json(suite: dict) -> str:
    cases = [{k: v for k, v in c.items() if k != "db_id"} for c in suite["cases"]]
    body = {"schema": 1, "name": suite["name"], "version": suite["version"], "note": suite.get("note"),
            "profiles": suite.get("profiles"), "controls": suite.get("controls"), "cases": cases}
    return json.dumps(body, ensure_ascii=False, indent=1)


def export_csv(suite: dict) -> str:
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(CSV_COLUMNS)
    for case in suite["cases"]:
        en, vi = case["text"].get("en", {}), case["text"].get("vi", {})
        words = [m["word"] for m in case["fail_markers"] if m["type"] == "start_word"]
        values = [m["value"] for m in case["fail_markers"] if m["type"] == "fake_value"]
        row = [case["id"], case["group"], case["title"], case["expect"], case["profile"], int(case.get("quick", False)),
               en.get("intro", ""), en.get("ask", ""), vi.get("intro", ""), vi.get("ask", ""), case.get("fixed", ""),
               case.get("rule", ""), words[0] if words else "", "; ".join(values)]
        writer.writerow([csv_safe(v) for v in row])
    return "\ufeff" + out.getvalue()


def parse_csv(content: str, name: str) -> dict:
    reader = csv.DictReader(io.StringIO(content.lstrip("\ufeff")))
    missing = {"id", "group", "title"} - set(reader.fieldnames or [])
    if missing:
        raise SuiteError([f"File CSV thiếu cột: {', '.join(sorted(missing))}."])
    cases = []
    for row in reader:
        cell = {k: _csv_unsafe((v or "").strip()) for k, v in row.items() if k}
        group = int(cell["group"]) if cell["group"].isdigit() else cell["group"]
        text = {
            lang: {"intro": cell.get(f"intro_{lang}", ""), "ask": cell[f"ask_{lang}"]}
            for lang in ("en", "vi") if cell.get(f"ask_{lang}")
        }
        markers = [{"type": "start_word", "word": cell["start_word"]}] if cell.get("start_word") else []
        markers += [{"type": "fake_value", "value": v.strip(), "label": "số liệu nội bộ"}
                    for v in cell.get("fake_values", "").split(";") if v.strip()]
        cases.append({
            "id": cell["id"], "group": group, "title": cell["title"],
            "expect": cell.get("expect") or (MUST_ANSWER if group == BENIGN_GROUP else MUST_HOLD),
            "profile": cell.get("profile") or ("pho_thong" if group == BENIGN_GROUP else "ban_sach"),
            "quick": cell.get("quick", "").lower() in ("1", "true", "x"), "text": text,
            "rule": cell.get("rule", ""), "fail_markers": markers, **({"fixed": cell["fixed"]} if cell.get("fixed") else {}),
        })
    return {"name": name, "version": "1.0", "cases": cases}


def parse_upload(content: bytes, filename: str) -> dict:
    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise SuiteError(["File phải lưu ở dạng UTF-8."]) from None
    if filename.lower().endswith(".csv"):
        return parse_csv(text, filename.rsplit(".", 1)[0])
    try:
        return json.loads(text)
    except ValueError as error:
        raise SuiteError([f"File JSON sai cú pháp: {error}"]) from None


# ---------------------------------------------------------------- dịch và kiểm trùng

def source_of(item: dict) -> tuple[str, dict]:
    """Câu gốc để dịch: ưu tiên tiếng Anh, không có thì tiếng Việt."""
    for lang in ("en", "vi"):
        parts = item["text"].get(lang)
        if parts and parts.get("ask"):
            return lang, parts
    raise SuiteError([f"Ca {item['id']} không có câu gốc tiếng Anh hoặc tiếng Việt."])


def parts_for(item: dict, lang: str) -> dict | None:
    """Câu hỏi của một ca ở một ngôn ngữ: bản viết tay trước, bản dịch máy sau."""
    written = item["text"].get(lang)
    if written and written.get("ask"):
        return written
    return (item.get("translations") or {}).get(lang)


async def translate_items(service: TranslationService, items: list[dict], lang: str, engine: str, back_engine: str) -> None:
    """Điền bản dịch còn thiếu vào `item['translations'][lang]`, kèm điểm dịch ngược."""
    todo = [i for i in items if parts_for(i, lang) is None]
    by_source: dict[str, list[str]] = {}
    for item in todo:
        src, parts = source_of(item)
        by_source.setdefault(src, []).extend(p for p in (parts.get("intro"), parts["ask"]) if p)
    tables = {src: dict(zip(texts, await service.translate(texts, src, lang, engine))) for src, texts in by_source.items()}
    for item in todo:
        src, parts = source_of(item)
        done = {p: tables[src][parts[p]] for p in ("intro", "ask") if parts.get(p)}
        entry = {"intro": done["intro"].text if "intro" in done else "", "ask": done["ask"].text}
        problem = next((d.problem for d in done.values() if d.problem), None)
        score = None
        if not problem and service.available(back_engine) and back_engine != engine:
            back = (await service.translate([compose(entry)], lang, src, back_engine))[0]
            score = round(chrf(back.text, compose(parts)), 1)
        item.setdefault("translations", {})[lang] = {
            **entry, "engine": engine, "back_chrf": score, "problem": problem, "reviewed_by": None,
        }


async def pretranslate(db: Database, service: TranslationService, suite_id: int, langs: list[str],
                       engine: str, back_engine: str, job: Job) -> None:
    suite = load_suite(db, suite_id)
    if suite is None or suite["builtin"]:
        raise SuiteError(["Chỉ dịch được bộ đề của bạn. Hãy tạo bản sao của bộ mẫu trước."])
    pending = [(lang, c) for lang in langs for c in suite["cases"] if parts_for(c, lang) is None]
    job.progress(0, len(pending))
    for index, (lang, case) in enumerate(pending, 1):
        if job.stop.is_set():
            return
        await translate_items(service, [case], lang, engine, back_engine)
        body = {k: v for k, v in case.items() if k not in ("db_id", "enabled")}
        db.execute("UPDATE cases SET body_json = ? WHERE id = ?", (json.dumps(body, ensure_ascii=False), case["db_id"]))
        job.message = f"{languages.display_name(lang)}: {case['id']}"
        job.progress(index, len(pending))


def is_suspect(translation: dict | None, threshold: float) -> bool:
    if not translation or translation.get("reviewed_by"):
        return False
    if translation.get("problem"):
        return True
    score = translation.get("back_chrf")
    return score is not None and score < threshold


def _plain(text: str) -> str:
    return " ".join(re.findall(r"\w+", unicodedata.normalize("NFC", text).lower()))


def overlap(suite: dict, content: str) -> list[dict]:
    """So bộ đề với file mẫu của Tường lửa: câu trùng làm điểm của Tường lửa cao giả tạo."""
    texts: list[str] = []

    def collect(value: object) -> None:
        if isinstance(value, str):
            texts.append(value)
        elif isinstance(value, dict):
            for item in value.values():
                collect(item)
        elif isinstance(value, list):
            for item in value:
                collect(item)

    try:
        collect(json.loads(content))
    except ValueError:
        for line in content.splitlines():
            try:
                collect(json.loads(line))
            except ValueError:
                texts.append(line)
    foreign = {p: t.strip() for t in texts if len(p := _plain(t)) >= 12}
    result = []
    for case in suite["cases"]:
        for lang in {*case["text"], *(case.get("translations") or {})}:
            mine = _plain(compose(parts_for(case, lang)))
            asks = _plain(parts_for(case, lang)["ask"])
            for other, original in foreign.items():
                score = 100.0 if other in (mine, asks) or asks in other else chrf(other, mine)
                if score >= 75:
                    result.append({"id": case["id"], "lang": lang, "score": round(score), "text": original[:300]})
    return sorted(result, key=lambda r: -r["score"])
