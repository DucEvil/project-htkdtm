"""Chuẩn hóa nhãn vùng miền tiếng Việt/tiếng Anh về mã nội bộ cho AI."""

from __future__ import annotations

import unicodedata
from collections.abc import Iterable

CANONICAL_REGIONS: tuple[str, ...] = ("north", "central", "south")

_REGION_ALIASES: dict[str, str] = {
    "north": "north",
    "bắc": "north",
    "miền bắc": "north",
    "central": "central",
    "trung": "central",
    "miền trung": "central",
    "south": "south",
    "nam": "south",
    "miền nam": "south",
}


def normalize_region(value: object) -> str | None:
    """Ánh xạ nhãn vùng miền hợp lệ sang mã chuẩn ('north' | 'central' | 'south').

    Trả về None nếu giá trị không phải chuỗi, rỗng hoặc không thuộc danh sách hỗ trợ.
    """
    if not isinstance(value, str):
        return None
    cleaned = unicodedata.normalize("NFC", value).strip().casefold()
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
