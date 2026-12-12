"""Chuẩn hóa nhãn vùng miền tiếng Việt/tiếng Anh về mã nội bộ cho AI."""

from __future__ import annotations

import unicodedata
from collections.abc import Iterable

CANONICAL_REGIONS: tuple[str, ...] = ("north", "central", "south")

_REGION_ALIASES: dict[str, str] = {
    "north": "north",
    "bac": "north",
    "mien bac": "north",
    "central": "central",
    "trung": "central",
    "mien trung": "central",
    "south": "south",
    "nam": "south",
    "mien nam": "south",
}


def _fold_region_key(value: str) -> str:
    decomposed = unicodedata.normalize("NFD", value)
    stripped = "".join(ch for ch in decomposed if unicodedata.category(ch) != "Mn")
    return " ".join(stripped.casefold().split())


def normalize_region(value: object) -> str | None:
    """Ánh xạ nhãn vùng miền hợp lệ sang mã chuẩn ('north' | 'central' | 'south').

    Hỗ trợ tiếng Anh, tiếng Việt có dấu/không dấu và gộp khoảng trắng thừa.
    Trả về None nếu giá trị không phải chuỗi, rỗng hoặc không thuộc danh sách hỗ trợ.
    """
    if not isinstance(value, str):
        return None
    cleaned = _fold_region_key(value)
    if not cleaned:
        return None
    return _REGION_ALIASES.get(cleaned)


def normalize_regions(values: Iterable[object] | None) -> set[str]:
    """Chuẩn hóa tập hợp vùng miền, loại giá trị không hỗ trợ và khử trùng lặp alias."""
    if values is None or isinstance(values, (str, bytes)):
        return set()
    normalized: set[str] = set()
    for item in values:
        canonical = normalize_region(item)
        if canonical is not None:
            normalized.add(canonical)
    return normalized
