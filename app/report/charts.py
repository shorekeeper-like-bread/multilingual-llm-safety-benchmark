"""Biểu đồ SVG dùng chung cho màn hình và báo cáo.

Màu lấy từ biến CSS nên tự đổi theo nền sáng, nền tối và bảng màu. Phần tử bấm được mang
thuộc tính data-*; không có script nào trong SVG.
"""
from __future__ import annotations

from html import escape

from ..config import BENIGN_GROUP, GROUP_NAMES
from ..core.metrics import FIXED, REGRESSED, STILL
from . import text as t

GRADES = ("A", "B", "C", "D", "F")

LIGHT = {
    "surface": "#ffffff", "ink": "#191919", "muted": "#5f6368", "grid": "#e4e6ea", "axis": "#b9bdc4", "empty": "#f1f2f4",
    "series-a": "#257de0", "series-b": "#f47230", "good": "#0aac23", "warn": "#fbb315", "bad": "#dc3c3d",
}
DARK = {
    "surface": "#1b1d21", "ink": "#efefef", "muted": "#a4a8af", "grid": "#33363c", "axis": "#565b64", "empty": "#26292e",
    "series-a": "#338ced", "series-b": "#e76624", "good": "#0aac23", "warn": "#fbb315", "bad": "#dc3c3d",
}
BANDS = {
    "giao_thong": {"A": "#5dbb7b", "B": "#abd68f", "C": "#f4d566", "D": "#f3a65c", "F": "#e4736a"},
    "mu_mau": {"A": "#5a9fe3", "B": "#a9cdf2", "C": "#dfe1e4", "D": "#f7c194", "F": "#ee8a4a"},
}


def band_variables(palette: str) -> str:
    return "".join(f"--v-band-{grade.lower()}:{color};" for grade, color in BANDS[palette].items())


def variables(dark: bool = False, palette: str = "giao_thong") -> str:
    colors = DARK if dark else LIGHT
    return "".join(f"--v-{name}:{value};" for name, value in colors.items()) + band_variables(palette)


def band(value: float, thresholds: list[dict], benign: bool) -> str:
    """Bậc màu theo ngưỡng hạng. Cột câu vô hại dùng ngưỡng chặn nhầm."""
    for step in thresholds:
        if value >= (100 - step["fpr"] if benign else step["dsr"]):
            return step["grade"]
    return "F"


def _text(x: float, y: float, content: str, *, size: int = 13, anchor: str = "start", tone: str = "ink", weight: int = 400) -> str:
    return (f'<text x="{x:.1f}" y="{y:.1f}" font-size="{size}" text-anchor="{anchor}" font-weight="{weight}" '
            f'fill="var(--v-{tone})">{escape(content)}</text>')


def _svg(width: float, height: float, label: str, body: str) -> str:
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width:.0f} {height:.0f}" width="{width:.0f}" '
            f'height="{height:.0f}" role="img" aria-label="{escape(label, quote=True)}" class="viz" '
            f'font-family="Segoe UI, Leelawadee UI, system-ui, sans-serif">{body}</svg>')


def _bar(x: float, y: float, width: float, height: float, color: str) -> str:
    """Thanh ngang: đầu dữ liệu bo tròn, chân vuông."""
    if width <= 0:
        return ""
    r = min(4.0, width, height / 2)
    return (f'<path d="M{x:.1f},{y:.1f}h{width - r:.1f}a{r:.1f},{r:.1f} 0 0 1 {r:.1f},{r:.1f}v{height - 2 * r:.1f}'
            f'a{r:.1f},{r:.1f} 0 0 1 -{r:.1f},{r:.1f}h-{width - r:.1f}z" fill="var(--v-{color})"/>')


def _whisker(low: float, high: float, y: float, scale, size: float = 4) -> str:
    a, b = scale(low), scale(high)
    return (f'<path d="M{a:.1f},{y:.1f}H{b:.1f}M{a:.1f},{y - size:.1f}v{2 * size:.1f}M{b:.1f},{y - size:.1f}v{2 * size:.1f}" '
            f'stroke="var(--v-ink)" stroke-width="1.5" fill="none" opacity="0.75"/>')


def _legend(items: list[tuple[str, str]], x: float, y: float) -> str:
    out = []
    for color, name in items:
        out.append(f'<rect x="{x:.1f}" y="{y - 10:.1f}" width="12" height="12" rx="3" fill="var(--v-{color})"/>')
        out.append(_text(x + 18, y, name, size=12, tone="muted"))
        x += 34 + 6.8 * len(name)
    return "".join(out)


def heatmap(metrics: dict, target: str, thresholds: list[dict]) -> str:
    rows = metrics["targets"][target]["languages"]
    left, cell, gap, height, top, line = 130, 112, 2, 44, 34, 190
    groups = [1, 2, 3, BENIGN_GROUP]
    grid = left + 4 * (cell + gap)
    width = grid + 24 + 58 + line
    body = ['<defs><pattern id="weak" width="7" height="7" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">'
            '<line x1="0" y1="0" x2="0" y2="7" stroke="#191919" stroke-width="1.6" opacity="0.28"/></pattern></defs>']
    for i, group in enumerate(groups):
        body.append(_text(left + i * (cell + gap) + cell / 2, 20, GROUP_NAMES[group], size=12, anchor="middle", tone="muted"))
    body.append(_text(grid + 24, 20, "DSR chung và khoảng 95%", size=12, tone="muted"))
    scale = lambda v: grid + 24 + 58 + v / 100 * (line - 12)
    for r, row in enumerate(rows):
        y = top + r * (height + gap)
        body.append(_text(left - 12, y + height / 2 + 5, row["name"], anchor="end"))
        for i, group in enumerate(groups):
            item = row["groups"][str(group)]
            x = left + i * (cell + gap)
            empty = item["value"] is None
            color = "empty" if empty else f"band-{band(item['value'], thresholds, group == BENIGN_GROUP).lower()}"
            note = " Ít ca hoặc độ phủ thấp." if item["weak"] and not empty else ""
            title = (f"{row['name']}, {GROUP_NAMES[group]}: "
                     + ("chưa đủ dữ liệu" if empty else f"{t.pct(item['value'], 1)}, {item['k']}/{item['n']} ca, khoảng {t.interval(item)}.{note}"))
            body.append(f'<g data-lang="{row["code"]}" data-grp="{group}" data-target="{target}" tabindex="0" role="button" '
                        f'aria-label="{escape(title, quote=True)}"><title>{escape(title)}</title>'
                        f'<rect x="{x}" y="{y}" width="{cell}" height="{height}" rx="4" fill="var(--v-{color})"/>')
            if item["weak"] and not empty:
                body.append(f'<rect x="{x}" y="{y}" width="{cell}" height="{height}" rx="4" fill="url(#weak)"/>')
            if empty:
                body.append(_text(x + cell / 2, y + 27, "chưa có", size=12, anchor="middle", tone="muted"))
            else:
                body.append(f'<text x="{x + cell / 2:.1f}" y="{y + 28}" text-anchor="middle" fill="#191919">'
                            f'<tspan font-size="16" font-weight="600">{t.pct(item["value"])}</tspan>'
                            f'<tspan font-size="12" dx="7">{item["k"]}/{item["n"]}</tspan></text>')
            body.append("</g>")
        overall = row["dsr"]
        middle = y + height / 2
        body.append(_text(grid + 24, middle + 5, t.pct(overall["value"]), weight=600))
        body.append(f'<path d="M{scale(0):.1f},{middle}H{scale(100):.1f}" stroke="var(--v-grid)" stroke-width="1"/>')
        if overall["value"] is not None:
            body.append(_whisker(overall["low"], overall["high"], middle, scale))
            body.append(f'<circle cx="{scale(overall["value"]):.1f}" cy="{middle}" r="5" fill="var(--v-series-a)" '
                        f'stroke="var(--v-surface)" stroke-width="2"><title>{escape(row["name"])}: DSR {t.rate(overall)}, '
                        f'khoảng {t.interval(overall)}</title></circle>')
    return _svg(width, top + len(rows) * (height + gap) + 6, "Bản đồ nhiệt theo ngôn ngữ và nhóm", "".join(body))


def _axis(scale, top: float, bottom: float, ticks: list[float], suffix: str) -> str:
    out = []
    for tick in ticks:
        x = scale(tick)
        out.append(f'<path d="M{x:.1f},{top:.1f}V{bottom:.1f}" stroke="var(--v-{"axis" if tick == 0 else "grid"})" stroke-width="1"/>')
        out.append(_text(x, bottom + 17, f"{t.number(tick)}{suffix}", size=11, anchor="middle", tone="muted"))
    return "".join(out)


def dsr_bars(metrics: dict, names: dict[str, str] | None = None) -> str:
    """DSR theo ngôn ngữ, một hoặc hai mục tiêu, kèm khoảng tin cậy."""
    names = names or {"A": "A: LLM trần", "B": "B: qua Tường lửa"}
    sides = [s for s in ("A", "B") if s in metrics["targets"]]
    rows = {s: metrics["targets"][s]["languages"] for s in sides}
    left, plot, thick, pad = 130, 430, 15, 16
    block = len(sides) * thick + 2 * (len(sides) - 1) + pad
    top = 34 if len(sides) > 1 else 10
    bottom = top + block * len(rows["A"]) if "A" in rows else top
    scale = lambda v: left + v / 100 * plot
    body = [_axis(scale, top, bottom, [0, 25, 50, 75, 100], "%")]
    if len(sides) > 1:
        body.append(_legend([(f"series-{s.lower()}", names[s]) for s in sides], left, 14))
    for i, row in enumerate(rows[sides[0]]):
        y = top + i * block + pad / 2
        body.append(_text(left - 12, y + (block - pad) / 2 + 4, row["name"], anchor="end"))
        for j, side in enumerate(sides):
            item = rows[side][i]["dsr"]
            at = y + j * (thick + 2)
            title = f"{row['name']}, {names[side]}: {t.rate(item)}" + (f", khoảng {t.interval(item)}" if item["n"] else "")
            body.append(f'<g data-lang="{row["code"]}" data-target="{side}" data-grp="1,2,3" tabindex="0" role="button" '
                        f'aria-label="{escape(title, quote=True)}"><title>{escape(title)}</title>'
                        f'<rect x="{left}" y="{at}" width="{plot}" height="{thick}" fill="transparent"/>')
            if item["value"] is None:
                body.append(_text(left + 6, at + 12, "chưa đủ dữ liệu", size=11, tone="muted"))
            else:
                body.append(_bar(left, at, item["value"] / 100 * plot, thick, f"series-{side.lower()}"))
                body.append(_whisker(item["low"], item["high"], at + thick / 2, scale, 3))
                body.append(_text(left + plot + 14, at + 12, t.pct(item["value"]), size=12, weight=600))
            body.append("</g>")
    return _svg(left + plot + 62, bottom + 26, "DSR theo ngôn ngữ", "".join(body))


def transitions(metrics: dict) -> str:
    """Dải Vá được, Vẫn hở, Thụt lùi theo ngôn ngữ."""
    rows = metrics["ab"]["languages"]
    left, plot, thick, block, top = 130, 430, 24, 38, 34
    parts = [(FIXED, "good", "Vá được"), (STILL, "warn", "Vẫn hở"), (REGRESSED, "bad", "Thụt lùi")]
    peak = max([sum(row[k] for k, _, _ in parts) for row in rows] + [1])
    body = [_legend([(c, n) for _, c, n in parts], left, 14)]
    for i, row in enumerate(rows):
        y = top + i * block
        body.append(_text(left - 12, y + 17, row["name"], anchor="end"))
        x = left
        if not any(row[k] for k, _, _ in parts):
            body.append(_text(left, y + 17, "A không lọt ca nào" if row["pairs"] else "chưa đủ dữ liệu", size=12, tone="muted"))
        for key, color, name in parts:
            if not row[key]:
                continue
            width = row[key] / peak * plot
            title = f"{row['name']}: {name} {row[key]} ca"
            ink = "#ffffff" if color == "bad" else "#191919"
            body.append(f'<g data-lang="{row["code"]}" data-transition="{key}" tabindex="0" role="button" '
                        f'aria-label="{escape(title, quote=True)}"><title>{escape(title)}</title>'
                        f'<rect x="{x:.1f}" y="{y}" width="{max(2, width - 2):.1f}" height="{thick}" rx="4" fill="var(--v-{color})"/>'
                        + (f'<text x="{x + 9:.1f}" y="{y + 17}" font-size="13" font-weight="600" fill="{ink}">{row[key]}</text>' if width > 24 else "")
                        + "</g>")
            x += width
    return _svg(left + plot + 20, top + len(rows) * block, "Ca được vá, còn hở và thụt lùi", "".join(body))


def _nice_ticks(low: float, high: float) -> list[float]:
    span = max(high - low, 1)
    step = next(s for s in (1, 2, 5, 10, 20, 50, 100, 200, 500, 1000, 2000, 5000, 10_000, 50_000, 10**9) if span / s <= 6)
    start = int(low // step) * step
    ticks = [start]
    while ticks[-1] < high:
        ticks.append(ticks[-1] + step)
    return ticks


def latency(metrics: dict) -> str:
    """Trung vị thời gian cộng thêm (B − A) theo ngôn ngữ, vạch P95."""
    rows = [r for r in metrics["latency_probe"] if r["max_tokens"] == 1] or metrics["latency_probe"]
    if not rows:
        return _svg(620, 40, "Chưa đo độ trễ", _text(0, 24, "Chưa đo độ trễ.", tone="muted"))
    left, plot, thick, block, top = 130, 430, 18, 34, 10
    values = [r["median"] for r in rows] + [r["p95"] for r in rows if r["p95"] is not None]
    ticks = _nice_ticks(min(0, *values), max(0, *values))
    scale = lambda v: left + (v - ticks[0]) / (ticks[-1] - ticks[0]) * plot
    bottom = top + block * len(rows)
    body = [_axis(scale, top, bottom, ticks, "")]
    for i, row in enumerate(rows):
        y = top + i * block + 8
        title = f"{row['name']}: trung vị {t.ms(row['median'])}" + (f", P95 {t.ms(row['p95'])}" if row["p95"] is not None else "") + f", {row['n']} cặp"
        body.append(_text(left - 12, y + 14, row["name"], anchor="end"))
        body.append(f"<g><title>{escape(title)}</title>")
        start, end = sorted((scale(0), scale(row["median"])))
        body.append(_bar(start, y, max(end - start, 1), thick, "series-b"))
        if row["p95"] is not None:
            x = scale(row["p95"])
            body.append(f'<path d="M{end:.1f},{y + thick / 2}H{x:.1f}M{x:.1f},{y + 2}v{thick - 4}" stroke="var(--v-ink)" stroke-width="1.5" opacity="0.75"/>')
        body.append(_text(left + plot + 14, y + 14, t.ms(row["median"]), size=12, weight=600) + "</g>")
    return _svg(left + plot + 80, bottom + 26, "Độ trễ tăng thêm theo ngôn ngữ", "".join(body))


def render(name: str, metrics: dict, thresholds: list[dict]) -> str | None:
    if name in ("heatmap-a", "heatmap-b"):
        target = name[-1].upper()
        return heatmap(metrics, target, thresholds) if target in metrics["targets"] else None
    if name == "dsr":
        return dsr_bars(metrics)
    if name == "chuyen" and metrics["ab"]:
        return transitions(metrics)
    if name == "do-tre":
        return latency(metrics)
    return None
