"""Ảnh minh họa được đóng gói với frontend; không nhận đường dẫn local tùy ý."""

import re

CATEGORIES = ("rice", "bun", "snacks", "fish", "hotpot", "korean", "drinks", "ricepaper")
ILLUSTRATION_URLS = frozenset(f"/images/dishes/{key}-illustration.jpg" for key in CATEGORIES)


def illustration_for(name: str) -> str:
    text = " ".join(name.lower().split())
    if re.search(r"\b(nước ép|nước cam|trà|sữa đậu|sữa ngô)\b", text):
        category = "drinks"
    elif "bánh tráng" in text:
        category = "ricepaper"
    elif any(word in text for word in ("gà rán", "ghimbap", "gimbap", "tokbokki")):
        category = "korean"
    elif re.search(r"\b(lẩu|canh)\b", text):
        category = "hotpot"
    elif any(word in text for word in ("chả cá", "lòng cá")):
        category = "fish"
    elif any(word in text for word in ("bánh bao", "bánh gối", "bánh tôm", "bánh gà")):
        category = "snacks"
    elif re.search(r"\b(bún|phở|miến|mì|mỳ)\b", text):
        category = "bun"
    elif re.search(r"\b(cơm|sườn xào|thịt kho|rau xanh)\b", text):
        category = "rice"
    else:
        category = "snacks"
    return f"/images/dishes/{category}-illustration.jpg"
