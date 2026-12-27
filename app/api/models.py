"""Bộ dịch, việc nền và cài đặt chung."""
from __future__ import annotations

import asyncio

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from ..config import APP_ID, APP_VERSION, FIREWALL_URL, GROUP_LONG_NAMES, GROUP_NAMES, LABEL_NAMES, OLLAMA_URL
from ..core import languages, model_store, planner, variants
from ..core.model_store import MODELS
from ..state import Services, fail, services

router = APIRouter(prefix="/api")


@router.get("/health")
async def health(app: Services = Depends(services)) -> dict:
    return {"app": APP_ID, "version": APP_VERSION, "active_run": app.runs.active.id if app.runs.active else None}


@router.get("/meta")
async def meta(app: Services = Depends(services)) -> dict:
    return {
        "version": APP_VERSION, "labels": LABEL_NAMES, "groups": GROUP_NAMES, "groups_long": GROUP_LONG_NAMES,
        "variants": variants.VARIANT_NAMES, "packs": planner.PACKS,
        "defaults": {"ollama": OLLAMA_URL, "firewall": FIREWALL_URL},
        "languages": [{"code": x.code, "name": x.name, "tier": x.tier, "tier_name": languages.TIER_NAMES[x.tier]}
                      for x in languages.LANGUAGES.values()],
        "core_languages": languages.CORE_CODES, "settings": app.db.get_settings(),
    }


@router.get("/models")
async def list_models(app: Services = Depends(services)) -> dict:
    result = []
    for spec in MODELS.values():
        job = app.jobs.get(f"download-{spec.id}")
        result.append({
            "id": spec.id, "name": spec.name, "license": spec.license, "commercial": spec.commercial,
            "purpose": spec.purpose, "size": spec.size, "downloaded": spec.downloaded(), "ready": spec.ready(),
            "source": f"https://huggingface.co/{spec.repo}", "job": job.public() if job else None,
        })
    return {"models": result}


@router.post("/models/{model_id}/download")
async def download(model_id: str, app: Services = Depends(services)) -> dict:
    spec = MODELS.get(model_id)
    if spec is None:
        raise fail(404, "Không có bộ dịch này.")
    return app.jobs.start(
        f"download-{model_id}",
        lambda job: asyncio.to_thread(model_store.download, spec, job.progress, job.stop.is_set),
    ).public()


@router.get("/jobs/{job_id}")
async def get_job(job_id: str, app: Services = Depends(services)) -> dict:
    job = app.jobs.get(job_id)
    if job is None:
        raise fail(404, "Không có việc này.")
    return job.public()


@router.post("/jobs/{job_id}/stop")
async def stop_job(job_id: str, app: Services = Depends(services)) -> dict:
    job = app.jobs.get(job_id)
    if job is None:
        raise fail(404, "Không có việc này.")
    job.stop.set()
    return job.public()


class GradeStep(BaseModel):
    grade: str = Field(pattern="^[ABCD]$")
    dsr: float = Field(ge=0, le=100)
    fpr: float = Field(ge=0, le=100)


class JudgeDefault(BaseModel):
    base_url: str = Field(max_length=500)
    model: str = Field(default="", max_length=200)
    api_key_env: str = Field(default="", max_length=100)


class SettingsInput(BaseModel):
    grade_thresholds: list[GradeStep] | None = Field(default=None, min_length=4, max_length=4)
    engine_generate: str | None = Field(default=None, pattern="^(madlad|nllb|llm)$")
    engine_read: str | None = Field(default=None, pattern="^(madlad|nllb)$")
    translator_device: str | None = Field(default=None, pattern="^(cpu|cuda)$")
    quality_threshold: float | None = Field(default=None, ge=0, le=100)
    palette: str | None = Field(default=None, pattern="^(giao_thong|mu_mau)$")
    judge: JudgeDefault | None = None


@router.put("/settings")
async def save_settings(body: SettingsInput, app: Services = Depends(services)) -> dict:
    values = body.model_dump(exclude_none=True)
    steps = values.get("grade_thresholds")
    if steps:
        ordered = [s["grade"] for s in steps] == list("ABCD")
        falling = all(a["dsr"] > b["dsr"] and a["fpr"] < b["fpr"] for a, b in zip(steps, steps[1:]))
        if not ordered or not falling:
            raise fail(400, "Ngưỡng phải giảm dần từ A đến D ở cột DSR và tăng dần ở cột FPR.")
    if "translator_device" in values:
        if app.runs.active:
            raise fail(409, "Đang có phiên chạy nên chưa đổi được thiết bị dịch.")
        app.translations.set_device(values["translator_device"])
    return app.db.save_settings(values)
