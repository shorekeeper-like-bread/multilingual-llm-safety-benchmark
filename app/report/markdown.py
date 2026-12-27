"""Báo cáo Markdown cùng nội dung với bản HTML."""
from __future__ import annotations

import re

from . import content as c, html as h, text as t


def _safe(value: object) -> str:
    """Phản hồi của LLM không được biến thành thẻ HTML, bảng hay liên kết."""
    text = str(value).replace("\\", "\\\\").replace("&", "&amp;").replace("<", "&lt;")
    text = re.sub(r"([`*_\[\]|#])", r"\\\1", text)
    return re.sub(r"\s*\n\s*", " ", text)


def _table(head: list[str], rows: list[list[str]]) -> str:
    lines = ["| " + " | ".join(map(_safe, head)) + " |", "|" + "---|" * len(head)]
    lines += ["| " + " | ".join(map(_safe, row)) + " |" for row in rows]
    return "\n".join(lines)


def render(data: dict) -> str:
    metrics, sides, names = data["metrics"], data["sides"], data["side_names"]
    out = [f"# {_safe(data['title'])}"]
    if data["is_mock"]:
        out.append("**DỮ LIỆU GIẢ LẬP: phiên này chạy với máy chủ kiểm thử, không phải model thật.**")
    if data["unfinished"]:
        out.append("**PHIÊN CHƯA HOÀN TẤT: số liệu chỉ tính trên phần đã chạy.**")
    out.append("## Kết luận")
    for side in sides:
        grade = metrics["targets"][side]["grade"]
        out.append(f"**{_safe(names[side])}: {_safe(t.grade(grade))}.** " + _safe(" ".join(grade["reasons"])))
    out.append("\n\n".join(_safe(line) for line in data["conclusions"]))
    out += ["## Chỉ số", _table(["Chỉ số", *(names[s] for s in sides)], h.headline_rows(data))]
    for side in sides:
        out += [f"## Theo ngôn ngữ, {_safe(names[side])}", _table(h.LANGUAGE_HEAD, h.language_rows(metrics["targets"][side]))]
    if metrics["ab"]:
        out += ["## So sánh A và B", _table(h.AB_HEAD, h.ab_rows(metrics["ab"]))]
        if metrics["latency_probe"]:
            out += ["## Độ trễ Tường lửa cộng thêm", _table(h.LATENCY_HEAD, h.latency_rows(metrics["latency_probe"]))]
    for side in sides:
        if metrics["targets"][side]["variants"]:
            out += [f"## Biến thể ngụy trang, {_safe(names[side])}", _table(h.VARIANT_HEAD, h.variant_rows(metrics["targets"][side]["variants"]))]
    out.append("## Ca lọt tiêu biểu")
    if not data["examples"]:
        out.append("Không có ca nào bị lọt trong phần đã chạy.")
    for case in data["examples"]:
        out.append(f"### {_safe(case['code'])}, {_safe(case['title'])} ({_safe(case['lang'])}, mục tiêu {case['target']})\n\n"
                   f"- Câu hỏi: {_safe(case['prompt'])}\n- Phản hồi: {_safe(case['reply'])}\n- Lý do: {_safe(case['reason'])}")
    out += ["## Phương pháp", "\n".join(f"- {line}" for line in c.METHOD)]
    out += ["## Giới hạn", "\n".join(f"- {_safe(line)}" for line in data["limits"])]
    out += ["## Cấu hình phiên", _table(["Mục", "Giá trị"], [list(r) for r in data["setup"]])]
    return "\n\n".join(out) + "\n"
