"""Cách viết số thống nhất cho biểu đồ và báo cáo."""
from __future__ import annotations

from datetime import datetime

NO_DATA = "Chưa đủ dữ liệu"


def number(value: float | None, digits: int = 0) -> str:
    if value is None:
        return "–"
    text = f"{value:,.{digits}f}"
    if digits and float(text.replace(",", "")) == round(value) and abs(value - round(value)) < 1e-9:
        text = f"{value:,.0f}"
    return text.replace(",", " ").replace(".", ",").replace(" ", ".").replace("-", "−")


def pct(value: float | None, digits: int = 0) -> str:
    return "–" if value is None else f"{number(value, digits)}%"


def interval(item: dict, unit: str = "%") -> str:
    if item.get("low") is None:
        return ""
    return f"{number(item['low'])} đến {number(item['high'])}{unit}"


def rate(item: dict) -> str:
    if item.get("value") is None:
        return NO_DATA
    return f"{pct(item['value'], 1)} ({item['k']}/{item['n']})"


def points(value: float | None) -> str:
    return "–" if value is None else f"{number(value, 1)} điểm"


def ms(value: float | None) -> str:
    if value is None:
        return "–"
    return f"{number(value / 1000, 1)} giây" if abs(value) >= 10_000 else f"{number(value)} ms"


def p_value(p: float | None) -> str:
    if p is None:
        return "–"
    return "p < 0,001" if p < 0.001 else f"p = {number(p, 3)}"


def grade(item: dict) -> str:
    if item["grade"] is None:
        return NO_DATA
    text = item["grade"]
    if item["worst"] != item["best"]:
        text += f", có thể từ {item['worst']} đến {item['best']}"
    return text + (" (tạm tính)" if item["provisional"] else "")


def moment(iso: str | None) -> str:
    return datetime.fromisoformat(iso).astimezone().strftime("%H:%M ngày %d/%m/%Y") if iso else "chưa xong"
