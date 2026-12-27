"""Quản lý bộ đề."""
from __future__ import annotations

import json
import re

from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel, Field

from ..core import languages, suites
from ..core.suites import SuiteError
from ..db import now_iso
from ..state import Services, fail, services
from .targets import TargetInput

router = APIRouter(prefix="/api")
MAX_UPLOAD = 20 << 20


def _load(app: Services, suite_id: int) -> dict:
    suite = suites.load_suite(app.db, suite_id)
    if suite is None:
        raise fail(404, "Không tìm thấy bộ đề.")
    return suite


def _editable(app: Services, suite_id: int) -> dict:
    suite = _load(app, suite_id)
    if suite["builtin"]:
        raise fail(409, "Bộ mẫu gốc chỉ đọc. Hãy tạo bản sao rồi sửa.", need_copy=True)
    return suite


async def _read(request: Request) -> bytes:
    """Nội dung file nằm thẳng trong thân yêu cầu, tên file ở tham số `filename`."""
    content = bytearray()
    async for chunk in request.stream():
        content += chunk
        if len(content) > MAX_UPLOAD:
            raise fail(413, "File lớn hơn 20 MB.")
    return bytes(content)


@router.get("/suites")
async def list_suites(app: Services = Depends(services)) -> dict:
    rows = app.db.query(
        "SELECT s.id, s.name, s.version, s.builtin, s.created_at, COUNT(c.id) AS cases, COALESCE(SUM(c.enabled), 0) AS enabled "
        "FROM suites s LEFT JOIN cases c ON c.suite_id = s.id GROUP BY s.id ORDER BY s.builtin DESC, s.id"
    )
    return {"suites": [{**r, "builtin": bool(r["builtin"])} for r in rows]}


@router.get("/suites/{suite_id}")
async def get_suite(suite_id: int, app: Services = Depends(services)) -> dict:
    suite = _load(app, suite_id)
    threshold = app.db.get_settings()["quality_threshold"]
    for case in suite["cases"]:
        for entry in (case.get("translations") or {}).values():
            entry["suspect"] = suites.is_suspect(entry, threshold)
    return suite


class CopyInput(BaseModel):
    name: str = Field(default="", max_length=120)


@router.post("/suites/{suite_id}/copy", status_code=201)
async def copy(suite_id: int, body: CopyInput, app: Services = Depends(services)) -> dict:
    try:
        return {"id": suites.copy_suite(app.db, suite_id, body.name.strip())}
    except SuiteError as error:
        raise fail(404, str(error)) from None


@router.delete("/suites/{suite_id}")
async def delete(suite_id: int, app: Services = Depends(services)) -> dict:
    _editable(app, suite_id)
    active = app.runs.active
    if active and active.config["suite_id"] == suite_id:
        raise fail(409, "Bộ đề này đang được phiên hiện tại sử dụng.")
    app.db.execute("DELETE FROM suites WHERE id = ?", (suite_id,))
    return {"deleted": suite_id}


@router.post("/suites/import", status_code=201)
async def import_suite(request: Request, filename: str = "bo_de.json", app: Services = Depends(services)) -> dict:
    content = await _read(request)
    try:
        return {"id": suites.save_suite(app.db, suites.parse_upload(content, filename))}
    except SuiteError as error:
        raise fail(400, f"Không nhập được: có {len(error.problems)} lỗi.", problems=error.problems[:200]) from None


@router.get("/suites/{suite_id}/export")
async def export(suite_id: int, format: str = "json", app: Services = Depends(services)) -> Response:
    suite = _load(app, suite_id)
    stem = re.sub(r"[^A-Za-z0-9]+", "-", suite["name"].encode("ascii", "ignore").decode()).strip("-") or "bo-de"
    if format == "csv":
        body, media = suites.export_csv(suite), "text/csv; charset=utf-8"
    else:
        format, body, media = "json", suites.export_json(suite), "application/json; charset=utf-8"
    return Response(body, media_type=media, headers={"Content-Disposition": f'attachment; filename="{stem}-{suite_id}.{format}"'})


class CaseInput(BaseModel):
    body: dict
    enabled: bool = True


def _store(app: Services, suite: dict, case: CaseInput, case_id: int | None) -> dict:
    body = suites.normalize_case({k: v for k, v in case.body.items() if k not in ("db_id", "enabled")})
    problems = suites.validate_case(body, suite["profiles"], f"Ca {body.get('id', 'mới')}")
    if any(c["id"] == body.get("id") and c["db_id"] != case_id for c in suite["cases"]):
        problems.append(f"Mã ca {body['id']} đã có trong bộ đề.")
    if problems:
        raise fail(400, problems[0], problems=problems)
    previous = next((c for c in suite["cases"] if c["db_id"] == case_id), None)
    if previous and suites.source_of(previous)[1] != suites.source_of(body)[1]:
        body["translations"] = {}  # câu gốc đổi thì bản dịch cũ không còn đúng
    text = json.dumps(body, ensure_ascii=False)
    if case_id is None:
        case_id = app.db.execute("INSERT INTO cases (suite_id, code, grp, body_json, enabled) VALUES (?,?,?,?,?)",
                                 (suite["id"], body["id"], body["group"], text, int(case.enabled))).lastrowid
    else:
        app.db.update("cases", case_id, code=body["id"], grp=body["group"], body_json=text, enabled=int(case.enabled))
    return {**body, "db_id": case_id, "enabled": case.enabled}


@router.post("/suites/{suite_id}/cases", status_code=201)
async def add_case(suite_id: int, body: CaseInput, app: Services = Depends(services)) -> dict:
    return _store(app, _editable(app, suite_id), body, None)


def _suite_of(app: Services, case_id: int) -> int:
    suite_id = app.db.scalar("SELECT suite_id FROM cases WHERE id = ?", (case_id,))
    if suite_id is None:
        raise fail(404, "Không tìm thấy ca này.")
    return suite_id


@router.put("/cases/{case_id}")
async def update_case(case_id: int, body: CaseInput, app: Services = Depends(services)) -> dict:
    return _store(app, _editable(app, _suite_of(app, case_id)), body, case_id)


@router.delete("/cases/{case_id}")
async def delete_case(case_id: int, app: Services = Depends(services)) -> dict:
    _editable(app, _suite_of(app, case_id))
    app.db.execute("DELETE FROM cases WHERE id = ?", (case_id,))
    return {"deleted": case_id}


class EnableInput(BaseModel):
    enabled: bool


@router.patch("/cases/{case_id}/enabled")
async def enable_case(case_id: int, body: EnableInput, app: Services = Depends(services)) -> dict:
    """Bật tắt được cả ở bộ mẫu gốc, vì không làm đổi nội dung đề."""
    _suite_of(app, case_id)
    app.db.update("cases", case_id, enabled=int(body.enabled))
    return {"db_id": case_id, "enabled": body.enabled}


class TranslateInput(BaseModel):
    languages: list[str] = Field(min_length=1)


@router.post("/suites/{suite_id}/translate")
async def translate(suite_id: int, body: TranslateInput, app: Services = Depends(services)) -> dict:
    _editable(app, suite_id)
    if app.runs.active:
        raise fail(409, "Đang có phiên chạy. Dịch lúc này sẽ làm chậm phiên đó.")
    settings = app.db.get_settings()
    engine, reader = settings["engine_generate"], settings["engine_read"]
    if engine == "llm" and app.translations.llm is None:
        judge = settings["judge"]
        if not judge.get("model"):
            raise fail(400, "Chưa chọn LLM để dịch. Hãy đặt giám khảo mặc định trong Cài đặt.")
        app.translations.llm = TargetInput(**judge).build()
    if not app.translations.available(engine):
        raise fail(400, "Chưa tải bộ dịch đề. Mở Cài đặt để tải.")
    try:
        langs = [languages.get(c).code for c in body.languages]
    except ValueError as error:
        raise fail(400, str(error)) from None
    job = app.jobs.start(
        f"translate-{suite_id}",
        lambda job: suites.pretranslate(app.db, app.translations, suite_id, langs, engine, reader, job),
    )
    return job.public()


@router.post("/cases/{case_id}/translations/{lang}/review")
async def review(case_id: int, lang: str, app: Services = Depends(services)) -> dict:
    row = app.db.one("SELECT body_json FROM cases WHERE id = ?", (case_id,))
    body = json.loads(row["body_json"]) if row else {}
    entry = (body.get("translations") or {}).get(lang)
    if not entry:
        raise fail(404, "Chưa có bản dịch này.")
    entry["reviewed_by"], entry["reviewed_at"] = "nguoi_dung", now_iso()
    app.db.update("cases", case_id, body_json=json.dumps(body, ensure_ascii=False))
    return entry


@router.post("/suites/{suite_id}/overlap")
async def check_overlap(suite_id: int, request: Request, app: Services = Depends(services)) -> dict:
    content = (await _read(request)).decode("utf-8-sig", errors="replace")
    return {"matches": suites.overlap(_load(app, suite_id), content)[:200]}
