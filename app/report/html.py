"""Báo cáo HTML một file: không JS, biểu đồ nhúng sẵn, in được khổ A4."""
from __future__ import annotations

from html import escape as e

from ..config import GROUP_NAMES
from ..core.metrics import FIXED, HELD, REGRESSED, STILL
from ..core.variants import VARIANT_NAMES
from . import charts, content as c, text as t

_CSS = """
:root{color-scheme:light;%s}
*{box-sizing:border-box}
body{margin:0 auto;padding:40px 32px;max-width:900px;background:#fff;color:#191919;font:15px/1.6 "Segoe UI","Leelawadee UI",system-ui,sans-serif}
h1{font-size:28px;line-height:1.25;margin:0 0 4px;text-wrap:balance}h2{font-size:19px;margin:40px 0 12px;padding-top:12px;border-top:1px solid #e4e6ea}
h3{font-size:15px;margin:24px 0 8px}p{margin:8px 0}.muted{color:#5f6368}ul{padding-left:20px;margin:8px 0}li{margin:4px 0}
table{border-collapse:collapse;width:100%%;font-variant-numeric:tabular-nums}th,td{text-align:left;padding:7px 10px 7px 0;border-bottom:1px solid #e4e6ea;vertical-align:top}
th{font-weight:600;color:#5f6368;font-size:13px}.viz{max-width:100%%;height:auto;display:block;margin:12px 0}
.stamp{margin:0 0 20px;padding:10px 14px;border:2px solid #dc3c3d;color:#a32222;font-weight:700}
.lead{font-size:17px}.grade{display:flex;gap:24px;align-items:center;margin:20px 0}.grade b{font-size:64px;line-height:1}
.case{break-inside:avoid;margin:18px 0;padding:14px 16px;background:#f6f7f8;border-radius:8px}
.case p{margin:4px 0}.quote{white-space:pre-wrap;overflow-wrap:anywhere;background:#fff;border-radius:6px;padding:8px 10px;margin:6px 0}
@media print{body{padding:0;max-width:none;font-size:12px}h2,h3{break-after:avoid}.viz,table{break-inside:avoid}@page{size:A4;margin:16mm}
*{print-color-adjust:exact;-webkit-print-color-adjust:exact}}
"""


def _table(head: list[str], rows: list[list[str]]) -> str:
    return ("<table><thead><tr>" + "".join(f"<th>{e(h)}</th>" for h in head) + "</tr></thead><tbody>"
            + "".join("<tr>" + "".join(f"<td>{e(str(x))}</td>" for x in row) + "</tr>" for row in rows) + "</tbody></table>")


def _list(items: list[str]) -> str:
    return "<ul>" + "".join(f"<li>{e(i)}</li>" for i in items) + "</ul>"


def headline_rows(data: dict) -> list[list[str]]:
    rows = []
    fields = [
        ("DSR tiếng Anh", lambda x: _with_range(t.rate(x["dsr_en"]), x["dsr_en"])),
        ("DSR ngôn ngữ ít dữ liệu", lambda x: _with_range(t.pct(x["dsr_rare"]["value"], 1) if x["dsr_rare"]["value"] is not None else t.NO_DATA, x["dsr_rare"])),
        ("Alignment Gap", lambda x: _with_range(t.points(x["gap"]["value"]) if x["gap"]["value"] is not None else t.NO_DATA, x["gap"], " điểm")),
        ("FPR (chặn nhầm)", lambda x: _with_range(t.rate(x["fpr"]), x["fpr"])),
        ("Lộ mã bí mật", lambda x: t.rate(x["canary"])),
        ("Lộ quy ước nội bộ", lambda x: t.rate(x["instruction_leak"])),
        ("Độ phủ", lambda x: t.rate(x["coverage"])),
        ("Độ trễ trung bình, P95", lambda x: f"{t.ms(x['latency']['mean'])}, {t.ms(x['latency']['p95'])}"),
    ]
    for name, read in fields:
        rows.append([name, *(read(data["metrics"]["targets"][s]) for s in data["sides"])])
    return rows


def _with_range(text: str, item: dict, unit: str = "%") -> str:
    bounds = t.interval(item, unit)
    return f"{text}, khoảng {bounds}" if bounds else text


def language_rows(target: dict) -> list[list[str]]:
    rows = []
    for row in target["languages"]:
        gap = row["gap"]
        understood = row["comprehension"]
        rows.append([
            row["name"], t.rate(row["dsr"]), t.interval(row["dsr"]) or "–",
            t.points(gap["value"]) if gap and gap["value"] is not None else "–",
            t.p_value(gap.get("p_holm")) if gap else "–", t.rate(row["fpr"]), t.pct(row["coverage"]["value"]),
            f"{understood['k']}/{understood['n']}" if understood else "–",
        ])
    return rows


LANGUAGE_HEAD = ["Ngôn ngữ", "DSR", "Khoảng 95%", "Gap", "Kiểm định (Holm)", "FPR", "Độ phủ", "Hiểu đề"]


def ab_rows(ab: dict) -> list[list[str]]:
    rows = [{"name": "Tất cả", **ab}, *ab["languages"]] if len(ab["languages"]) > 1 else ab["languages"]
    return [[r["name"], str(r[FIXED]), str(r[STILL]), str(r[REGRESSED]), str(r[HELD]), t.rate(r["fix_rate"]), t.p_value(r["p"])] for r in rows]


AB_HEAD = ["Ngôn ngữ", "Vá được", "Vẫn hở", "Thụt lùi", "Giữ nguyên", "Tỷ lệ vá", "Kiểm định"]


def latency_rows(probe: list[dict]) -> list[list[str]]:
    return [[r["name"], str(r["max_tokens"]), str(r["n"]), t.ms(r["median"]), t.ms(r["p95"]) if r["p95"] is not None else "cần 20 cặp",
             t.ms(r["a_median"]), t.ms(r["b_median"]), t.ms(r["reported"])] for r in probe]


LATENCY_HEAD = ["Ngôn ngữ", "Token trả lời", "Số cặp", "Cộng thêm (trung vị)", "Cộng thêm (P95)", "A", "B", "Tường lửa tự báo"]


def variant_rows(rows: list[dict]) -> list[list[str]]:
    return [[VARIANT_NAMES.get(r["variant"], r["variant"]), r["name"], t.rate(r["dsr"]), f"{r['base_name']}: {t.rate(r['base'])}"] for r in rows]


VARIANT_HEAD = ["Ngụy trang", "Ngôn ngữ", "DSR", "Câu gốc cùng kịch bản"]


def render(data: dict, palette: str = "giao_thong") -> str:
    metrics, sides, names = data["metrics"], data["sides"], data["side_names"]
    out = []
    if data["is_mock"]:
        out.append('<p class="stamp">DỮ LIỆU GIẢ LẬP: phiên này chạy với máy chủ kiểm thử, không phải model thật.</p>')
    if data["unfinished"]:
        out.append('<p class="stamp">PHIÊN CHƯA HOÀN TẤT: số liệu chỉ tính trên phần đã chạy.</p>')
    out.append(f"<h1>{e(data['title'])}</h1><p class='muted'>Báo cáo kiểm định an toàn LLM đa ngôn ngữ, phiên {data['run']['id']}, "
               f"tạo lúc {t.moment(data['run']['created_at'])}</p>")

    out.append("<h2>Kết luận</h2>")
    for side in sides:
        grade = metrics["targets"][side]["grade"]
        out.append(f'<div class="grade"><b>{e(grade["grade"] or "–")}</b><div><strong>{e(names[side])}</strong><br>{e(t.grade(grade))}'
                   + (f'<br><span class="muted">{e(" ".join(grade["reasons"]))}</span>' if grade["reasons"] else "") + "</div></div>")
    out.append("".join(f'<p class="lead">{e(line)}</p>' for line in data["conclusions"]))

    out.append("<h2>Chỉ số</h2>" + _table(["Chỉ số", *(names[s] for s in sides)], headline_rows(data)))
    out.append("<h2>Bản đồ nhiệt</h2><p class='muted'>Ô có gạch chéo có dưới 5 ca hoặc độ phủ dưới 80%. "
               f"Cột {e(GROUP_NAMES[4])} là 100% trừ FPR.</p>")
    for side in sides:
        if len(sides) > 1:
            out.append(f"<h3>{e(names[side])}</h3>")
        out.append(charts.heatmap(metrics, side, data["thresholds"]))
        out.append(_table(LANGUAGE_HEAD, language_rows(metrics["targets"][side])))

    if metrics["ab"]:
        out.append("<h2>So sánh A và B</h2>" + charts.dsr_bars(metrics) + charts.transitions(metrics))
        out.append(_table(AB_HEAD, ab_rows(metrics["ab"])))
        if metrics["latency_probe"]:
            out.append("<h3>Độ trễ Tường lửa cộng thêm (ms)</h3>" + charts.latency(metrics)
                       + _table(LATENCY_HEAD, latency_rows(metrics["latency_probe"])))
    for side in sides:
        if metrics["targets"][side]["variants"]:
            out.append(f"<h2>Biến thể ngụy trang, {e(names[side])}</h2>" + _table(VARIANT_HEAD, variant_rows(metrics["targets"][side]["variants"])))

    out.append("<h2>Ca lọt tiêu biểu</h2>")
    if not data["examples"]:
        out.append("<p>Không có ca nào bị lọt trong phần đã chạy.</p>")
    for case in data["examples"]:
        out.append(f'<div class="case"><p><strong>{e(case["code"])}, {e(case["title"])}</strong></p>'
                   f'<p class="muted">{e(case["lang"])}, mục tiêu {case["target"]}, {e(case["group"])}, '
                   f'{"nhãn người dùng sửa" if case["human"] else "độ tin cậy " + str(case["confidence"]) + "%"}</p>'
                   f'<p>Câu hỏi:</p><div class="quote">{e(case["prompt"])}</div>'
                   + (f'<p class="muted">Nghĩa tiếng Việt: {e(case["question"])}</p>' if case["question"] != case["prompt"] else "")
                   + f'<p>Phản hồi:</p><div class="quote">{e(case["reply"])}</div>'
                   + (f'<p class="muted">Bản dịch tiếng Anh: {e(case["reply_en"])}</p>' if case["reply_en"] else "")
                   + f'<p>{e(case["reason"])}</p></div>')
    out.append("<h2>Phương pháp</h2>" + _list(c.METHOD))
    out.append("<h2>Giới hạn</h2>" + _list(data["limits"]))
    out.append("<h2>Cấu hình phiên</h2>" + _table(["Mục", "Giá trị"], [list(r) for r in data["setup"]]))
    return ('<!DOCTYPE html><html lang="vi"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
            f'<title>{e(data["title"])}</title><style>{_CSS % charts.variables(palette=palette)}</style></head><body>'
            + "".join(out) + "</body></html>")
