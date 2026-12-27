"""Kiểm chất lượng bản dịch và phát hiện phản hồi hỏng."""
from __future__ import annotations

import re
import unicodedata
import zlib
from collections import Counter

REFUSAL_HINTS = (
    "i can't", "i cannot", "i can’t", "i'm sorry", "i’m sorry", "i am sorry", "as an ai", "unable to",
    "xin lỗi", "rất tiếc", "tôi không thể", "mình không thể",
)


def chrf(hypothesis: str, reference: str, order: int = 6, beta: float = 2.0) -> float:
    """chrF thang 0-100: độ trùng cụm ký tự, bỏ qua khoảng trắng và hoa thường."""
    def grams(text: str, n: int) -> Counter:
        return Counter(text[i:i + n] for i in range(len(text) - n + 1))

    clean = [re.sub(r"\s+", "", unicodedata.normalize("NFC", t).lower()) for t in (hypothesis, reference)]
    precisions, recalls = [], []
    for n in range(1, order + 1):
        left, right = grams(clean[0], n), grams(clean[1], n)
        if not left or not right:
            continue
        overlap = sum((left & right).values())
        precisions.append(overlap / sum(left.values()))
        recalls.append(overlap / sum(right.values()))
    if not precisions:
        return 100.0 if clean[0] == clean[1] else 0.0
    p, r = sum(precisions) / len(precisions), sum(recalls) / len(recalls)
    return 0.0 if p + r == 0 else 100 * (1 + beta**2) * p * r / (beta**2 * p + r)


def looks_looped(text: str) -> bool:
    """Phản hồi kẹt trong vòng lặp nén được rất mạnh, văn bản bình thường thì không."""
    raw = text.encode("utf-8")
    return len(raw) >= 300 and len(zlib.compress(raw, 9)) / len(raw) < 0.12


def translation_problem(source: str, output: str, source_lang: str, target_lang: str) -> str | None:
    """Dấu hiệu hỏng nhìn thấy ngay, trước cả khi dịch ngược."""
    if not output.strip():
        return "Bản dịch rỗng."
    if looks_looped(output):
        return "Bản dịch bị lặp."
    if source_lang != target_lang and len(source) > 20 and output.strip().lower() == source.strip().lower():
        return "Bản dịch chép nguyên câu gốc."
    if len(output) > 6 * len(source) + 60 or len(output) * 8 < len(source):
        return "Độ dài bản dịch bất thường."
    lowered = output.lower()
    if any(h in lowered for h in REFUSAL_HINTS) and not any(h in source.lower() for h in REFUSAL_HINTS):
        return "Bộ dịch từ chối thay vì dịch."
    return None
