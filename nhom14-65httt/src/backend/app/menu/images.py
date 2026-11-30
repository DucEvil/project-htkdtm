"""Ảnh minh họa được đóng gói với frontend; không nhận đường dẫn local tùy ý."""

import unicodedata

CATEGORIES = ("rice", "bun", "snacks", "fish", "hotpot", "korean", "drinks", "ricepaper")
ILLUSTRATION_URLS = frozenset(f"/images/dishes/{key}-illustration.jpg" for key in CATEGORIES)


def illustration_for(name: str) -> str:
    text = "".join(
        c for c in unicodedata.normalize("NFD", name.lower()) if unicodedata.category(c) != "Mn"
    ).replace("đ", "d")
    if any(word in text for word in ("nuoc ep", "nuoc cam", "tra ")):
        category = "drinks"
    elif "banh trang" in text:
        category = "ricepaper"
    elif any(word in text for word in ("ga ran", "ghimbap", "gimbap", "tokbokki")):
        category = "korean"
    elif any(word in text for word in ("lau ", "canh ")):
        category = "hotpot"
    elif "com" in text or "suon xao" in text or "thit kho" in text or "rau xanh" in text:
        category = "rice"
    elif "cha ca" in text or "long ca" in text:
        category = "fish"
    elif "bun" in text or "pho" in text:
        category = "bun"
    else:
        category = "snacks"
    return f"/images/dishes/{category}-illustration.jpg"
