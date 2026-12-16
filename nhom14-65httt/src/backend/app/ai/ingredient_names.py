"""Từ vựng dùng chung cho khẩu vị, lọc món bán và bộ kiểm thử gợi ý."""

import re
import unicodedata
from functools import lru_cache

_SYNONYMS = {
    "thịt lợn": ("thịt heo", "heo", "lợn", "pork"),
    "thịt bò": ("bò", "beef"),
    "thịt gà": ("gà", "chicken"),
    "đậu phộng": ("lạc", "peanut", "peanuts"),
    "hải sản": ("seafood",),
    "trứng": ("egg",),
    "sữa": ("dairy",),
    "đậu phụ": ("đậu hũ", "đậu khuôn"),
    "ngô": ("bắp",),
    "dứa": ("thơm", "khóm"),
    "dưa chuột": ("dưa leo",),
    "xì dầu": ("nước tương",),
    "bún": ("bún tươi",),
}
_KEYS = {alias: key for key, aliases in _SYNONYMS.items() for alias in aliases}
# "Rau thơm" và "bắp bò" không chứa dứa hay ngô.
_EXACT_ONLY = {"thơm", "bắp"}

# Nhóm mở rộng chỉ áp dụng khi loại trừ. Ví dụ thích tôm không có nghĩa là thích mực.
_GROUPS = {
    "thịt lợn": (
        "ba chỉ",
        "sườn cốt lết",
        "bì lợn",
        "chân giò",
        "móng giò",
        "giò lụa",
        "sườn sụn",
        "thịt xá xíu",
        "ba rọi",
        "dăm bông",
        "lạp xưởng",
        "giò tai",
        "giò thủ",
    ),
    "hải sản": ("tôm", "cua", "cá", "mực", "bề bề", "nước mắm", "nghêu", "sò"),
    "sữa": ("phô mai", "kem sữa", "bơ sữa"),
    "gluten": ("mì", "bột chiên xù"),
    "đậu nành": ("đậu phụ", "đậu hũ", "xì dầu", "nước tương", "tương miso"),
}


@lru_cache(maxsize=4096)
def normalize_name(value: str) -> str:
    return " ".join(unicodedata.normalize("NFC", value).casefold().split())


@lru_cache(maxsize=4096)
def ingredient_key(value: str) -> str:
    name = normalize_name(value)
    return _KEYS.get(name, name)


def exclusion_terms(avoided: set[str]) -> set[str]:
    terms = set()
    for name in avoided:
        key = ingredient_key(name)
        terms.add(key)
        terms.update(_SYNONYMS.get(key, ()))
        terms.update(_GROUPS.get(key, ()))
    return terms


@lru_cache(maxsize=4096)
def _words(value: str) -> str:
    # So theo ranh giới từ, tránh loại "cánh gà" khi khách yêu cầu tránh "cá".
    return " " + re.sub(r"[^\w]+", " ", normalize_name(value)).strip() + " "


def contains_excluded(value: str, terms: set[str]) -> bool:
    if not terms:
        return False
    if normalize_name(value) in terms:
        return True
    words = _words(value)
    return any(_words(term) in words for term in terms if term not in _EXACT_ONLY)
