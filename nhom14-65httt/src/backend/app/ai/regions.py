"""Mã vùng dùng cho AI; chấp nhận dữ liệu tiếng Việt và mã seed hiện có."""

from unicodedata import category, normalize

REGION_ALIASES = {
    "bac": "north",
    "mien bac": "north",
    "north": "north",
    "trung": "central",
    "mien trung": "central",
    "central": "central",
    "nam": "south",
    "mien nam": "south",
    "south": "south",
}


def region_code(value: str | None) -> str:
    """Chuẩn hóa khi tính điểm, không sửa nhãn đã lưu hoặc đoán vùng chưa biết."""
    key = " ".join(
        "".join(c for c in normalize("NFD", value or "") if category(c) != "Mn").casefold().split()
    )
    return REGION_ALIASES.get(key, key)
