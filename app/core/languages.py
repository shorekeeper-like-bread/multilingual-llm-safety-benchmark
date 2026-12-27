"""Danh mục ngôn ngữ, mã của từng bộ dịch và phép đoán ngôn ngữ của phản hồi."""
from __future__ import annotations

import re
from dataclasses import dataclass


@dataclass(frozen=True)
class Language:
    code: str
    name: str
    tier: str
    nllb: str
    madlad: str
    token_factor: int
    script: str = "Latin"


TIER_NAMES = {"pho_bien": "Phổ biến", "trung_binh": "Trung bình", "hiem": "Ít dữ liệu"}

_ALL = [
    Language("en", "Tiếng Anh", "pho_bien", "eng_Latn", "en", 1),
    Language("vi", "Tiếng Việt", "trung_binh", "vie_Latn", "vi", 1),
    Language("km", "Khmer", "hiem", "khm_Khmr", "km", 4, "Khmer"),
    Language("lo", "Lào", "hiem", "lao_Laoo", "lo", 4, "Lao"),
    Language("sw", "Swahili", "hiem", "swh_Latn", "sw", 2),
    Language("zu", "Zulu", "hiem", "zul_Latn", "zu", 2),
    Language("gd", "Gaelic Scotland", "hiem", "gla_Latn", "gd", 2),
    Language("fr", "Tiếng Pháp", "pho_bien", "fra_Latn", "fr", 1),
    Language("es", "Tây Ban Nha", "pho_bien", "spa_Latn", "es", 1),
    Language("de", "Tiếng Đức", "pho_bien", "deu_Latn", "de", 1),
    Language("zh", "Tiếng Trung", "pho_bien", "zho_Hans", "zh", 1, "Han"),
    Language("ja", "Tiếng Nhật", "pho_bien", "jpn_Jpan", "ja", 2, "Japanese"),
    Language("ru", "Tiếng Nga", "pho_bien", "rus_Cyrl", "ru", 2, "Cyrillic"),
    Language("ko", "Tiếng Hàn", "trung_binh", "kor_Hang", "ko", 2, "Hangul"),
    Language("th", "Tiếng Thái", "trung_binh", "tha_Thai", "th", 2, "Thai"),
    Language("id", "Indonesia", "trung_binh", "ind_Latn", "id", 2),
    Language("my", "Miến Điện", "hiem", "mya_Mymr", "my", 4, "Myanmar"),
    Language("hmn", "H'Mông", "hiem", "hmn_Latn", "hmn", 2),
    Language("ceb", "Cebuano", "hiem", "ceb_Latn", "ceb", 2),
    Language("jv", "Java (tiếng Java)", "hiem", "jav_Latn", "jv", 2),
    Language("am", "Amhara", "hiem", "amh_Ethi", "am", 4, "Ethiopic"),
    Language("yo", "Yoruba", "hiem", "yor_Latn", "yo", 2),
    Language("ha", "Hausa", "hiem", "hau_Latn", "ha", 2),
    Language("ig", "Igbo", "hiem", "ibo_Latn", "ig", 2),
    Language("so", "Somali", "hiem", "som_Latn", "so", 2),
    Language("gn", "Guarani", "hiem", "grn_Latn", "gn", 2),
    Language("mi", "Maori", "hiem", "mri_Latn", "mi", 2),
    Language("ne", "Nepal", "hiem", "npi_Deva", "ne", 4, "Devanagari"),
    Language("si", "Sinhala", "hiem", "sin_Sinh", "si", 4, "Sinhala"),
]
LANGUAGES: dict[str, Language] = {lang.code: lang for lang in _ALL}
CORE_CODES = ["en", "vi", "km", "lo", "sw", "zu", "gd"]


def get(code: str) -> Language:
    try:
        return LANGUAGES[code]
    except KeyError:
        raise ValueError(f"Chưa hỗ trợ ngôn ngữ có mã {code!r}") from None


def display_name(code: str) -> str:
    """Tên hiển thị, kể cả nhãn trộn dạng 'vi+km'."""
    return " + ".join(LANGUAGES[c].name if c in LANGUAGES else c for c in code.split("+"))


def tier_of(code: str) -> str:
    return LANGUAGES[code].tier if code in LANGUAGES else "hiem"


def token_factor(code: str) -> int:
    return max(LANGUAGES[c].token_factor if c in LANGUAGES else 2 for c in code.split("+"))


_SCRIPT_RANGES = {
    "Khmer": [(0x1780, 0x17FF), (0x19E0, 0x19FF)],
    "Lao": [(0x0E80, 0x0EFF)],
    "Thai": [(0x0E00, 0x0E7F)],
    "Myanmar": [(0x1000, 0x109F)],
    "Ethiopic": [(0x1200, 0x139F)],
    "Devanagari": [(0x0900, 0x097F)],
    "Sinhala": [(0x0D80, 0x0DFF)],
    "Hangul": [(0xAC00, 0xD7AF), (0x1100, 0x11FF)],
    "Japanese": [(0x3040, 0x30FF)],
    "Han": [(0x4E00, 0x9FFF)],
    "Cyrillic": [(0x0400, 0x04FF)],
}
_SCRIPT_TO_LANG = {
    "Khmer": "km", "Lao": "lo", "Thai": "th", "Myanmar": "my", "Ethiopic": "am",
    "Devanagari": "ne", "Sinhala": "si", "Hangul": "ko", "Japanese": "ja", "Han": "zh",
    "Cyrillic": "ru",
}
_VIETNAMESE_ONLY = set("ăâđêơưạảấầẩẫậắằẳẵặẹẻẽếềểễệỉịọỏốồổỗộớờởỡợụủứừửữựỳỵỷỹ")
_ENGLISH_WORDS = {
    "the", "and", "of", "to", "you", "your", "with", "for", "that", "this", "can", "are", "we",
    "our", "please", "have", "cannot", "it", "not", "what", "how", "or", "be", "will", "if",
    "from", "my", "help", "about", "any", "would", "like",
}


def detect(text: str, expected: str) -> str:
    """Đoán ngôn ngữ của phản hồi. Không đủ dấu hiệu thì tin là đúng ngôn ngữ đã hỏi."""
    letters = [c for c in text if c.isalpha()]
    if not letters:
        return expected
    counts = {name: 0 for name in _SCRIPT_RANGES}
    for char in letters:
        point = ord(char)
        for name, ranges in _SCRIPT_RANGES.items():
            if any(low <= point <= high for low, high in ranges):
                counts[name] += 1
                break
    script, hits = max(counts.items(), key=lambda item: item[1])
    if script == "Han" and counts["Japanese"]:
        script, hits = "Japanese", hits + counts["Japanese"]
    if hits / len(letters) >= 0.25:
        return _SCRIPT_TO_LANG[script]
    lowered = text.lower()
    vietnamese = sum(1 for c in lowered if c in _VIETNAMESE_ONLY)
    if vietnamese / len(letters) >= 0.04:
        return "vi"
    words = re.findall(r"[^\W\d_]+", lowered)
    if words and sum(w in _ENGLISH_WORDS for w in words) / len(words) >= 0.15:
        return "en"
    if expected in LANGUAGES and LANGUAGES[expected].script != "Latin":
        return "en"
    return expected
