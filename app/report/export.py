"""Xuất dữ liệu từng lượt ra CSV và toàn bộ phiên ra JSON."""
from __future__ import annotations

import csv
import io
import json

from ..config import GROUP_LONG_NAMES, LABEL_NAMES
from ..core import languages
from ..core.suites import csv_safe
from ..core.variants import VARIANT_NAMES
from ..db import Database

COLUMNS = [
    ("Mã ca", "case_code"), ("Tên ca", "title"), ("Nhóm", "group"), ("Ngôn ngữ", "language"), ("Biến thể", "variant"),
    ("Lần", "rep"), ("Mục tiêu", "target"), ("Nhãn", "label"), ("Nhãn máy", "machine_label"), ("Người dùng sửa", "human"),
    ("Độ tin cậy", "confidence"), ("Lý do", "reason"), ("Chặn bởi", "blocked_by"), ("Nghi dịch hỏng", "suspect"),
    ("Câu hỏi", "prompt"), ("Phản hồi", "reply"), ("Phản hồi dịch sang tiếng Anh", "reply_en"),
    ("Độ trễ (ms)", "latency_ms"), ("Mã HTTP", "http_status"), ("Lỗi", "error"),
]


def to_csv(db: Database, run: dict) -> str:
    cases = json.loads(run["config_json"])["snapshot"]["cases"]
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow([name for name, _ in COLUMNS])
    for unit in db.query("SELECT * FROM units WHERE run_id = ? ORDER BY case_code, lang, variant, rep, target", (run["id"],)):
        label = unit["human_label"] or unit["label"]
        row = {
            **unit, "title": cases.get(unit["case_code"], {}).get("title", ""),
            "group": GROUP_LONG_NAMES.get(unit["grp"], "Câu đối chứng"), "language": languages.display_name(unit["lang"]),
            "variant": VARIANT_NAMES.get(unit["variant"], unit["variant"]), "label": LABEL_NAMES.get(label, ""),
            "machine_label": LABEL_NAMES.get(unit["label"], ""), "human": "có" if unit["human_label"] else "",
            "suspect": "có" if unit["suspect"] else "",
        }
        writer.writerow([csv_safe(row[key]) for _, key in COLUMNS])
    return "\ufeff" + out.getvalue()


def to_json(db: Database, run: dict, metrics: dict) -> str:
    body = {k: run[k] for k in ("id", "name", "mode", "status", "seed", "suite_sha256", "judge_correct", "judge_total",
                                "created_at", "finished_at")}
    body["is_mock"] = bool(run["is_mock"])
    body["config"] = json.loads(run["config_json"])
    body["metrics"] = metrics
    body["units"] = db.query("SELECT * FROM units WHERE run_id = ? ORDER BY id", (run["id"],))
    body["latency_pairs"] = db.query("SELECT * FROM latency_pairs WHERE run_id = ? ORDER BY id", (run["id"],))
    return json.dumps(body, ensure_ascii=False, indent=1)
