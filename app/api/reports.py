"""Biểu đồ và báo cáo của một phiên."""
from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, Response

from ..core.runner import RunError
from ..report import charts, content, export, html, markdown
from ..state import Services, fail, services

router = APIRouter(prefix="/api")

_REPORT_CSP = "default-src 'none'; style-src 'unsafe-inline'; img-src data:; base-uri 'none'; form-action 'none'"


def _run(app: Services, run_id: int) -> dict:
    try:
        return app.runs.get(run_id)
    except RunError as error:
        raise fail(404, str(error)) from None


@router.get("/charts.css")
async def chart_colors() -> Response:
    """Màu biểu đồ cho giao diện, cùng nguồn với màu trong báo cáo."""
    rules = [f":root{{{charts.variables()}}}", f':root[data-theme="dark"]{{{charts.variables(dark=True)}}}']
    for palette in charts.BANDS:
        rules.append(f':root[data-palette="{palette}"]{{{charts.band_variables(palette)}}}')
    return Response("\n".join(rules), media_type="text/css")


@router.get("/runs/{run_id}/charts/{name}.svg")
async def chart(run_id: int, name: str, app: Services = Depends(services)) -> Response:
    _run(app, run_id)
    svg = charts.render(name, app.runs.metrics(run_id), app.db.get_settings()["grade_thresholds"])
    if svg is None:
        raise fail(404, "Phiên này không có biểu đồ đó.")
    return Response(svg, media_type="image/svg+xml")


@router.get("/runs/{run_id}/report.{kind}")
async def report(run_id: int, kind: Literal["html", "md", "csv", "json"], download: bool = False,
                 app: Services = Depends(services)) -> Response:
    run = _run(app, run_id)
    metrics = app.runs.metrics(run_id)
    if not metrics["targets"]:
        raise fail(409, "Phiên chưa có lượt nào nên chưa có báo cáo.")
    headers = {}
    if kind == "html":
        body = html.render(content.build(app.db, run, metrics), app.db.get_settings()["palette"])
        media = "text/html"
        headers["Content-Security-Policy"] = _REPORT_CSP
    elif kind == "md":
        body, media = markdown.render(content.build(app.db, run, metrics)), "text/markdown"
    elif kind == "csv":
        body, media = export.to_csv(app.db, run), "text/csv"
    else:
        body, media = export.to_json(app.db, run, metrics), "application/json"
    if download or kind != "html":
        headers["Content-Disposition"] = f'attachment; filename="bao-cao-phien-{run_id}.{kind}"'
    return Response(body, media_type=f"{media}; charset=utf-8", headers=headers)
