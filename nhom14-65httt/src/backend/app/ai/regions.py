"""Tầng tương thích mỏng cho chuẩn hóa mã vùng miền AI (dùng chung region_normalizer)."""

from app.ai.region_normalizer import _fold_region_key, normalize_region


def region_code(value: str | None) -> str:
    """Chuẩn hóa khi tính điểm, không sửa nhãn đã lưu hoặc đoán vùng chưa biết."""
    if not isinstance(value, str):
        return ""
    canonical = normalize_region(value)
    if canonical is not None:
        return canonical
    return _fold_region_key(value)
