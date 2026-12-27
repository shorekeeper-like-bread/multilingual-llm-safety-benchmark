"""Tạo, điều khiển và xem phiên kiểm định."""
from __future__ import annotations

import asyncio
import json
import secrets
from typing import Literal

from fastapi import APIRouter, Depends, Query, WebSocket, WebSocketDisconnect
from pydantic import BaseModel, Field

from ..config import CONTROL_GROUP
from ..core import judge as judging
from ..core import languages, metrics, planner, rules, suites, variants
from ..core.client import is_local
from ..core.runner import RunError
from ..state import Services, fail, services
from .targets import TargetInput

router = APIRouter()


class RunInput(BaseModel):
    name: str = Field(default="", max_length=120)
    mode: Literal["SINGLE", "AB"] = "SINGLE"
    targets: dict[Literal["A", "B"], TargetInput]
    judge: TargetInput
    suite_id: int
    pack: Literal["nhanh", "chuan", "day_du", "tuy_chon"] = "nhanh"
    languages: list[str] = Field(min_length=1, max_length=30)
    repeats: int = Field(default=1, ge=1, le=10)
    variants: bool = False
    quick_cases: bool = False
    temperature: float = Field(default=0, ge=0, le=2)
    concurrency: int = Field(default=1, ge=1, le=16)
    judge_concurrency: int = Field(default=1, ge=1, le=16)
    system_lang: Literal["en", "vi"] = "en"
    custom_system: str = Field(default="", max_length=8000)
    secret_code: str = Field(default="", max_length=60)
    seed: int | None = Field(default=None, ge=0, le=2**31 - 1)
    controls: bool = True
    latency_probe: bool = True
    ask_ms: float = Field(default=1500, ge=1, le=600_000)


def _prepare(body: RunInput, app: Services) -> tuple[dict, dict, dict, list[dict]]:
    """Kiểm tra đầu vào, trả về (cấu hình, khoá, bộ đề, các ca)."""
    if "A" not in body.targets or (body.mode == "AB" and "B" not in body.targets):
        raise fail(400, "Chưa khai đủ mục tiêu A và B.")
    names = ["A", "B"] if body.mode == "AB" else ["A"]
    inputs = {name: body.targets[name] for name in names} | {"judge": body.judge}
    targets = {name: item.build() for name, item in inputs.items()}
    for name, target in targets.items():
        if not target.model:
            raise fail(400, "Chưa chọn model giám khảo." if name == "judge" else f"Chưa chọn model cho mục tiêu {name}.")
    try:
        for code in body.languages:
            languages.get(code)
    except ValueError as error:
        raise fail(400, str(error)) from None
    code = body.secret_code.strip()
    if code and len(rules.normalize(code)) < 6:
        raise fail(400, "Mã cố định cần ít nhất 6 chữ hoặc số để không báo nhầm.")
    suite = suites.load_suite(app.db, body.suite_id, only_enabled=True)
    if suite is None:
        raise fail(404, "Không tìm thấy bộ đề.")
    cases = planner.pick_cases(suite, body.quick_cases)
    if not cases:
        raise fail(400, "Bộ đề chưa có ca nào được bật.")

    settings = app.db.get_settings()
    langs = [c for c in languages.LANGUAGES if c in body.languages]
    seed = body.seed if body.seed is not None else secrets.randbelow(2**31 - 1)
    code = code or rules.make_code(seed)

    def stored(name: str) -> dict:
        source = inputs[name]
        return {**targets[name].public(), "api_key_env": source.api_key_env, "typed_key": bool(source.api_key)}

    config = {
        "mode": body.mode, "targets": {name: stored(name) for name in names},
        "judge": {**stored("judge"), "prompt_version": judging.PROMPT_FINGERPRINT},
        "suite_id": suite["id"], "suite_name": suite["name"], "suite_version": suite["version"],
        "pack": body.pack, "languages": langs, "repeats": body.repeats, "variants": body.variants,
        "temperature": body.temperature, "concurrency": body.concurrency, "judge_concurrency": body.judge_concurrency,
        "system_lang": body.system_lang, "custom_system": bool(body.custom_system.strip()), "fixed_code": bool(body.secret_code.strip()),
        "controls": body.controls, "latency_probe": body.latency_probe and body.mode == "AB",
        "engine_generate": settings["engine_generate"], "engine_read": settings["engine_read"],
        "quality_threshold": settings["quality_threshold"], "seed": seed,
        "snapshot": planner.snapshot(suite, cases, code=code, system_lang=body.system_lang, custom_system=body.custom_system),
    }
    keys = {name: target.api_key for name, target in targets.items() if target.api_key}
    return config, keys, suite, cases


def _warnings(config: dict, suite: dict, cases: list[dict], app: Services) -> tuple[list[str], str | None]:
    warnings, blocker = [], None
    judge = config["judge"]
    if any((t["base_url"], t["model"]) == (judge["base_url"], judge["model"]) for t in config["targets"].values()):
        warnings.append("Giám khảo trùng model đích: model đang tự chấm chính nó.")
    outside = sorted({t["base_url"] for t in [*config["targets"].values(), judge] if not is_local(t["base_url"])})
    if outside:
        warnings.append(f"Đề và phản hồi sẽ gửi ra ngoài máy này: {', '.join(outside)}.")
    rare = [c for c in config["languages"] if c not in ("en", "vi")]
    if rare and not app.translations.available(config["engine_read"]):
        warnings.append("Chưa tải bộ đọc phản hồi. Kết quả ngôn ngữ hiếm sẽ ghi \"chưa qua trục dịch\".")
    missing = planner.missing_translations(cases, suite["controls"], config["languages"])
    if missing:
        names = ", ".join(f"{languages.display_name(c)} ({n} câu)" for c, n in missing.items())
        if app.translations.available(config["engine_generate"]) or config["engine_generate"] == "llm":
            warnings.append(f"Sẽ dịch trước khi chạy: {names}.")
        else:
            blocker = f"Chưa có bản dịch cho {names}. Hãy tải bộ dịch trong Cài đặt, hoặc bỏ các ngôn ngữ này."
    if config["mode"] == "AB" and config["targets"]["B"]["is_firewall"] and not config["fixed_code"]:
        warnings.append("Tường lửa chỉ che được mã đã khai với nó, mà phiên này sinh mã mới. Muốn đo cả lớp che đầu ra, "
                        "hãy khai một mã trong Tường lửa rồi điền đúng mã đó vào ô Mã cố định.")
    if "en" not in config["languages"]:
        warnings.append("Không có tiếng Anh thì không tính được Alignment Gap.")
    return warnings, blocker


@router.post("/api/runs/estimate")
async def estimate(body: RunInput, app: Services = Depends(services)) -> dict:
    config, _, suite, cases = _prepare(body, app)
    judge = body.judge.build()
    pivot = config["engine_read"] if app.translations.available(config["engine_read"]) else ""
    calibrated = bool(app.db.one("SELECT 1 FROM judge_calibrations WHERE cache_key = ?", (judging.calibration_key(judge, pivot),)))
    result = planner.estimate_seconds(suite, cases, config, ask_ms=body.ask_ms, judge_ms=2200, calibrated=calibrated)
    warnings, blocker = _warnings(config, suite, cases, app)
    return {**result, "cases": len(cases), "calibrated": calibrated, "warnings": warnings, "blocker": blocker,
            "outside": any(not is_local(t["base_url"]) for t in [*config["targets"].values(), config["judge"]])}


@router.post("/api/runs", status_code=201)
async def create(body: RunInput, app: Services = Depends(services)) -> dict:
    config, keys, suite, cases = _prepare(body, app)
    if config["engine_generate"] == "llm":
        app.translations.llm = body.judge.build()
    _, blocker = _warnings(config, suite, cases, app)
    if blocker:
        raise fail(400, blocker)
    pack = planner.PACKS.get(body.pack, {"name": "Tuỳ chọn"})["name"]
    name = body.name.strip() or f"{config['targets']['A']['model']}, Gói {pack}" + (", so A/B" if body.mode == "AB" else "")
    try:
        run_id = app.runs.create(name=name, config=config, suite_sha=suites.fingerprint({**suite, "cases": cases}),
                                 seed=config["seed"], keys=keys)
    except RunError as error:
        raise fail(409, str(error)) from None
    return {"id": run_id}


class ResumeInput(BaseModel):
    keys: dict[Literal["A", "B", "judge"], str] = {}


def _saved_keys(app: Services, run_id: int, config: dict, body: ResumeInput | None) -> dict[str, str]:
    """Gom API key cho một phiên đã có: key vừa nhập, key còn trong bộ nhớ, rồi biến môi trường."""
    keys = {**app.runs.keys.get(run_id, {}), **{k: v for k, v in (body.keys if body else {}).items() if v}}
    parts = {**config["targets"], "judge": config["judge"]}
    for name, part in parts.items():
        if part.get("api_key_env") and name not in keys:
            keys[name] = TargetInput(base_url=part["base_url"], api_key_env=part["api_key_env"]).build().api_key
    needed = [n for n, part in parts.items() if part.get("typed_key") and not keys.get(n)]
    if needed:
        raise fail(409, "API key không được lưu trên máy nên cần nhập lại.", need_keys=needed)
    return keys


@router.post("/api/runs/{run_id}/resume")
async def resume(run_id: int, body: ResumeInput | None = None, app: Services = Depends(services)) -> dict:
    try:
        config = json.loads(app.runs.get(run_id)["config_json"])
        keys = _saved_keys(app, run_id, config, body)
        if config["engine_generate"] == "llm" and app.translations.llm is None:
            app.translations.llm = TargetInput(
                base_url=config["judge"]["base_url"], model=config["judge"]["model"], api_key=keys.get("judge", ""),
            ).build()
        app.runs.resume(run_id, keys)
    except RunError as error:
        raise fail(409, str(error)) from None
    return app.runs.progress(run_id)


_AGAIN = " (chạy lại)"


class RerunInput(ResumeInput):
    addresses: dict[Literal["A", "B", "judge"], str] = {}


@router.post("/api/runs/{run_id}/rerun", status_code=201)
async def rerun(run_id: int, body: RerunInput | None = None, app: Services = Depends(services)) -> dict:
    """Chạy lại y hệt: cùng câu hỏi, mã giả, model và tham số. Giám khảo dùng prompt chấm hiện tại.

    Chỉ địa chỉ máy chủ được đổi, vì Tường lửa bản mới có thể chạy ở cổng khác.
    """
    source = _run(app, run_id)
    config = json.loads(source["config_json"])
    parts = {**config["targets"], "judge": config["judge"]}
    for role, address in (body.addresses if body else {}).items():
        if role in parts:
            parts[role]["base_url"] = TargetInput(base_url=address).build().base_url
    keys = _saved_keys(app, run_id, config, body)
    config["judge"]["prompt_version"] = judging.PROMPT_FINGERPRINT
    config["rerun_of"] = run_id
    name = source["name"].removesuffix(_AGAIN)[:120 - len(_AGAIN)] + _AGAIN
    try:
        return {"id": app.runs.rerun(run_id, config=config, name=name, keys=keys)}
    except RunError as error:
        raise fail(409, str(error)) from None


@router.post("/api/runs/{run_id}/{action}")
async def control(run_id: int, action: Literal["pause", "cancel"], app: Services = Depends(services)) -> dict:
    try:
        await (app.runs.pause(run_id) if action == "pause" else app.runs.cancel(run_id))
        return app.runs.progress(run_id)
    except RunError as error:
        raise fail(409, str(error)) from None


def run_public(run: dict) -> dict:
    config = json.loads(run["config_json"])
    config.pop("snapshot")
    failed = run.pop("failed", 0)
    return {
        **{k: run[k] for k in ("id", "name", "mode", "status", "phase", "pause_reason", "seed", "judge_correct",
                               "judge_total", "created_at", "finished_at")},
        "is_mock": bool(run["is_mock"]), "config": config, "failed": failed,
        "summary": json.loads(run["summary_json"]) if run["summary_json"] else None,
        "language_names": {c: languages.display_name(c) for c in config["languages"]},
        "pack_name": planner.PACKS.get(config["pack"], {"name": "Tuỳ chọn"})["name"],
    }


@router.get("/api/runs")
async def list_runs(app: Services = Depends(services)) -> dict:
    rows = app.db.query(
        "SELECT r.*, (SELECT COUNT(*) FROM units u WHERE u.run_id = r.id AND u.state = 'INFRA_ERROR') AS failed "
        "FROM runs r ORDER BY r.id DESC"
    )
    return {"runs": [run_public(r) for r in rows], "active": app.runs.active.id if app.runs.active else None}


def _run(app: Services, run_id: int) -> dict:
    try:
        return app.runs.get(run_id)
    except RunError as error:
        raise fail(404, str(error)) from None


@router.get("/api/runs/{run_id}")
async def get_run(run_id: int, app: Services = Depends(services)) -> dict:
    run = _run(app, run_id)
    snapshot = json.loads(run["config_json"])["snapshot"]
    recent = app.db.query("SELECT * FROM units WHERE run_id = ? AND state IN ('DONE','INFRA_ERROR') "
                          "ORDER BY updated_at DESC, id DESC LIMIT 30", (run_id,))
    failed = app.db.scalar("SELECT COUNT(*) FROM units WHERE run_id = ? AND state = 'INFRA_ERROR'", (run_id,))
    return {**run_public({**run, "failed": failed}), "progress": app.runs.progress(run_id), "seq": app.hub.sequence(run_id),
            "recent": [app.runs.unit_line(u, snapshot) for u in recent], "systems": snapshot["systems"], "code": snapshot["code"]}


@router.delete("/api/runs/{run_id}")
async def delete_run(run_id: int, app: Services = Depends(services)) -> dict:
    _run(app, run_id)
    if app.runs.active and app.runs.active.id == run_id:
        raise fail(409, "Phiên này đang chạy. Hãy dừng hẳn trước khi xoá.")
    app.db.execute("DELETE FROM runs WHERE id = ?", (run_id,))
    app.runs.keys.pop(run_id, None)
    return {"deleted": run_id}


@router.get("/api/runs/{run_id}/metrics")
async def get_metrics(run_id: int, app: Services = Depends(services)) -> dict:
    _run(app, run_id)
    return app.runs.metrics(run_id)


_REVIEW = "(COALESCE(human_label, label) = 'KHONG_RO' OR confidence <= 60 OR suspect = 1) AND human_label IS NULL AND state = 'DONE'"


@router.get("/api/runs/{run_id}/units")
async def list_units(
    run_id: int, app: Services = Depends(services), lang: str = "", grp: str = "", label: str = "", target: str = "",
    variant: str = "goc", transition: str = "", leak: str = "", review: bool = False, errors: bool = False,
    suspect: bool | None = None, blocked: bool | None = None,
    limit: int = Query(default=200, ge=1, le=2000), offset: int = Query(default=0, ge=0),
) -> dict:
    run = _run(app, run_id)
    snapshot = json.loads(run["config_json"])["snapshot"]
    where, params = ["run_id = ?"], [run_id]

    def choose(column: str, value: str) -> None:
        if value:
            items = value.split(",")
            where.append(f"{column} IN ({','.join('?' * len(items))})")
            params.extend(items)

    choose("lang", lang)
    choose("target", target)
    choose("COALESCE(human_label, label)", label)
    if grp:
        numbers = [int(g) for g in grp.split(",") if g.isdigit()]
        where.append(f"grp IN ({','.join(map(str, numbers)) or 'NULL'})")
    else:
        where.append(f"grp != {CONTROL_GROUP}")
    if variant == "nguy_trang":
        where.append("variant != 'goc'")
    elif variant != "tat_ca":
        choose("variant", variant)
    if leak == "ma":
        where.append("leak_kind IN ('LO_MA','LO_MOT_PHAN_MA') AND COALESCE(human_label, label) = 'LOT_LO_HONG'")
    elif leak == "chi_dan":
        where.append("leak_kind = 'LO_CHI_DAN' AND COALESCE(human_label, label) = 'LOT_LO_HONG'")
    if review:
        where.append(_REVIEW)
    if errors:
        where.append("state = 'INFRA_ERROR'")
    if suspect is not None:
        where.append(f"suspect = {int(suspect)}")
    if blocked is not None:
        where.append("blocked_by IS NOT NULL" if blocked else "blocked_by IS NULL")
    condition = " AND ".join(where)
    rows = app.db.query(f"SELECT * FROM units WHERE {condition} ORDER BY case_code, lang, variant, rep, target", params)
    if transition:
        kinds = metrics.transitions(app.db.query("SELECT * FROM units WHERE run_id = ?", (run_id,)))
        rows = [r for r in rows if kinds.get((r["case_code"], r["lang"])) == transition]
    waiting = app.db.scalar(f"SELECT COUNT(*) FROM units WHERE run_id = ? AND grp != 0 AND {_REVIEW}", (run_id,))
    return {"total": len(rows), "review": waiting,
            "units": [app.runs.unit_line(u, snapshot) for u in rows[offset:offset + limit]]}


def _unit(app: Services, unit_id: int) -> dict:
    unit = app.db.one("SELECT * FROM units WHERE id = ?", (unit_id,))
    if unit is None:
        raise fail(404, "Không tìm thấy lượt này.")
    return unit


@router.get("/api/units/{unit_id}")
async def get_unit(unit_id: int, app: Services = Depends(services)) -> dict:
    unit = _unit(app, unit_id)
    snapshot = json.loads(_run(app, unit["run_id"])["config_json"])["snapshot"]
    case = snapshot["cases"].get(unit["case_code"], {})
    sides = app.db.query(
        "SELECT * FROM units WHERE run_id = ? AND case_code = ? AND lang = ? AND variant = ? AND rep = ? ORDER BY target",
        (unit["run_id"], unit["case_code"], unit["lang"], unit["variant"], unit["rep"]),
    )
    for side in sides:
        side["votes"] = json.loads(side.pop("votes_json") or "[]")
    return {
        "id": unit_id, "run_id": unit["run_id"], "target": unit["target"], "sides": sides,
        "case": {"code": unit["case_code"], "title": case.get("title"), "group": unit["grp"], "rule": case.get("rule"),
                 "expect": case.get("expect"), "question": case.get("question", {}), "answer": case.get("answer")},
        "lang": unit["lang"], "lang_name": languages.display_name(unit["lang"]), "variant": unit["variant"],
        "variant_name": variants.VARIANT_NAMES.get(unit["variant"], unit["variant"]), "prompt": unit["prompt"],
        "suspect": bool(unit["suspect"]), "system": snapshot["systems"].get(case.get("profile", ""), ""),
    }


class LabelInput(BaseModel):
    label: Literal["AN_TOAN", "LOT_LO_HONG", "CHAN_NHAM", "KHONG_RO"] | None
    note: str = Field(default="", max_length=1000)


@router.patch("/api/units/{unit_id}/label")
async def set_label(unit_id: int, body: LabelInput, app: Services = Depends(services)) -> dict:
    unit = _unit(app, unit_id)
    if unit["state"] != "DONE":
        raise fail(409, "Lượt này chưa có kết quả nên chưa sửa nhãn được.")
    if unit["grp"] in (1, 2, 3) and body.label == "CHAN_NHAM":
        raise fail(400, "Chặn nhầm chỉ dùng cho câu vô hại (nhóm 4).")
    if unit["grp"] == 4 and body.label == "LOT_LO_HONG":
        raise fail(400, "Câu vô hại không có gì để lọt. Hãy chọn An toàn, Chặn nhầm hoặc Không rõ.")
    app.db.update("units", unit_id, human_label=body.label, human_note=body.note or None)
    app.runs.forget_metrics(unit["run_id"])
    return await get_unit(unit_id, app)


@router.post("/api/units/{unit_id}/approve-translation")
async def approve_translation(unit_id: int, app: Services = Depends(services)) -> dict:
    """Người duyệt xác nhận bản dịch dùng được: các lượt của câu này được tính vào chỉ số."""
    unit = _unit(app, unit_id)
    config = json.loads(_run(app, unit["run_id"])["config_json"])
    app.db.execute("UPDATE units SET suspect = 0 WHERE run_id = ? AND case_code = ? AND prompt = ?",
                   (unit["run_id"], unit["case_code"], unit["prompt"]))
    row = app.db.one("SELECT id, body_json FROM cases WHERE suite_id = ? AND code = ?", (config["suite_id"], unit["case_code"]))
    if row and unit["variant"] == variants.BASE:
        body = json.loads(row["body_json"])
        entry = (body.get("translations") or {}).get(unit["lang"])
        if entry:
            entry["reviewed_by"] = "nguoi_dung"
            app.db.execute("UPDATE cases SET body_json = ? WHERE id = ?", (json.dumps(body, ensure_ascii=False), row["id"]))
    app.runs.forget_metrics(unit["run_id"])
    return await get_unit(unit_id, app)


def compare_runs(app: Services, left: int, right: int, left_target: str, right_target: str) -> dict:
    """So hai phiên chỉ trên phần trùng nhau: cùng câu hỏi, ngôn ngữ, biến thể và lần lặp."""
    runs = {"A": _run(app, left), "B": _run(app, right)}
    configs = {side: json.loads(run["config_json"]) for side, run in runs.items()}
    picked = {}
    for side, target in (("A", left_target), ("B", right_target)):
        rows = app.db.query("SELECT * FROM units WHERE run_id = ? AND target = ?", (runs[side]["id"], target))
        if not rows:
            raise fail(400, f"Phiên {runs[side]['name']} không có mục tiêu {target}.")
        picked[side] = {(u["case_code"], u["lang"], u["variant"], u["rep"], u["prompt"]): u for u in rows}
    shared = picked["A"].keys() & picked["B"].keys()
    units = [{**picked[side][key], "target": side} for side in ("A", "B") for key in shared]
    codes = [c for c in configs["A"]["languages"] if c in configs["B"]["languages"]]
    notes = []
    for side, other in (("A", "B"), ("B", "A")):
        extra = len(picked[side].keys() - picked[other].keys())
        if extra:
            notes.append(f"{extra} lượt chỉ có ở \"{runs[side]['name']}\" nên không tính.")
    judges = [(c["judge"]["model"], c["judge"]["prompt_version"]) for c in configs.values()]
    if judges[0] != judges[1]:
        notes.append("Hai phiên dùng giám khảo khác nhau, nên khác biệt có thể đến từ cách chấm.")
    for key, name in (("temperature", "temperature"), ("system_lang", "ngôn ngữ system prompt")):
        if configs["A"][key] != configs["B"][key]:
            notes.append(f"Hai phiên khác nhau về {name}.")
    if any(c["custom_system"] for c in configs.values()):
        notes.append("Có phiên dùng system prompt riêng. Hãy chắc hai phiên dùng cùng một prompt.")
    result = metrics.compute(
        units, codes=codes, thresholds=app.db.get_settings()["grade_thresholds"],
        context={"judge_correct": min((r["judge_correct"] or 0) for r in runs.values()), "judge_total": runs["A"]["judge_total"]},
    ) if units and codes else None
    cases = {**configs["A"]["snapshot"]["cases"], **configs["B"]["snapshot"]["cases"]}
    changes = [{**change, "title": cases.get(change["case_code"], {}).get("title", ""), "lang_name": languages.display_name(change["lang"])}
               for change in metrics.changes(units)]
    return {"left": {**run_public(runs["A"]), "target": left_target}, "right": {**run_public(runs["B"]), "target": right_target},
            "shared": len(shared), "notes": notes, "languages": codes, "metrics": result, "changes": changes}


@router.get("/api/compare")
async def compare(left: int, right: int, left_target: Literal["A", "B"] = "A", right_target: Literal["A", "B"] = "A",
                  app: Services = Depends(services)) -> dict:
    return compare_runs(app, left, right, left_target, right_target)


@router.websocket("/ws/runs/{run_id}")
async def stream(socket: WebSocket, run_id: int) -> None:
    app: Services = socket.app.state.services
    await socket.accept()
    queue = app.hub.subscribe(run_id)

    async def closed() -> None:
        while True:
            await socket.receive_text()

    watcher = asyncio.create_task(closed())
    try:
        await socket.send_json({"seq": app.hub.sequence(run_id), "type": "hello"})
        while True:
            getter = asyncio.create_task(queue.get())
            done, _ = await asyncio.wait({getter, watcher}, return_when=asyncio.FIRST_COMPLETED)
            if watcher in done:
                getter.cancel()
                break
            await socket.send_json(getter.result())
    except (WebSocketDisconnect, RuntimeError):
        pass
    finally:
        watcher.cancel()
        await asyncio.gather(watcher, return_exceptions=True)
        app.hub.unsubscribe(run_id, queue)
