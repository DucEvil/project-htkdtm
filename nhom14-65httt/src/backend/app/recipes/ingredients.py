"""Chuẩn hóa tên để so khớp, giữ riêng dòng nguyên liệu có định lượng."""

import re
import unicodedata
from functools import lru_cache

_SPACE = re.compile(r"\s+")
_AMOUNT = re.compile(r"\s*[:\d¼½¾⅓⅔(].*$")
_LEADING = re.compile(
    r"^(?:\d+(?:[.,/]\s*\d+)?|[¼½¾⅓⅔])\s*"
    r"(?:(?:kg|gram|gr|g|ml|lít|l|quả|củ|trái|gói|con|chén|nắm|tép|cái|cây|hộp|"
    r"bát|miếng|tsp|ít|chút|nhánh|lát|lon|(?:muỗng|thìa)(?: canh| cà phê| ca phê| cafe)?)\s+)?"
)
_PREP = re.compile(
    r"\s+(?:băm|xắt|cắt|thái|gọt|giã|bào|đập|rửa|lột|bóc|bỏ|chẻ|ngâm|làm sạch|"
    r"cắt nhỏ|xay nhuyễn)(?:\s.*)?$"
)
_PREFIX = re.compile(
    r"^(?:gia vị|rau nêm|rau ăn kèm|ăn kèm|rau ăn lẩu|phần nhân|nhân bánh|"
    r"phần vỏ|phần sốt|nước chấm|phần nước chấm)\s*:\s*"
)
_FRAGMENT = re.compile(
    r"^(?:băm|cắt|xắt|thái|đập|giã|gọt|bào|bóc|lột|rửa|bỏ|ngâm|lấy|để|vắt|"
    r"làm sạch|xay nhuyễn|xé nhỏ|chia|thêm|tùy thích|vừa đủ)(?:\s|$)"
)

# Từ đồng nghĩa. Tránh gộp các nguyên liệu khác nhau như bơ/bò và cà/cá.
_ALIASES = {
    "đậu hũ": "đậu phụ",
    "đậu khuôn": "đậu phụ",
    "thịt lợn": "thịt heo",
    "ba rọi": "ba chỉ",
    "thịt ba rọi": "thịt ba chỉ",
    "gà": "thịt gà",
    "bò": "thịt bò",
    "heo": "thịt heo",
    "lợn": "thịt heo",
    "lạc": "đậu phộng",
    "ngô": "bắp",
    "dứa": "thơm",
    "khóm": "thơm",
    "hành hoa": "hành lá",
    "rau mùi": "ngò rí",
    "ngò": "ngò rí",
    "xì dầu": "nước tương",
    "mộc nhĩ": "nấm mèo",
    "dưa leo": "dưa chuột",
}


def fold(value: str) -> str:
    return "".join(
        c
        for c in unicodedata.normalize("NFD", value.replace("đ", "d"))
        if not unicodedata.combining(c)
    )


_COMMON = (
    "trứng",
    "trứng gà",
    "cà chua",
    "cá",
    "đậu",
    "dầu ăn",
    "nước mắm",
    "cơm",
    "hành tím",
    "khoai tây",
    "cà rốt",
    "tỏi",
    "tôm",
    "thịt",
    "muối",
    "đường",
    "ớt",
    "cải",
    "ớt chuông",
)
_UNACCENTED = {fold(name): name for name in (*_COMMON, *_ALIASES.values())}
_UNACCENTED.update({fold(k): v for k, v in _ALIASES.items()})


def clean(value: str) -> str:
    return _SPACE.sub(" ", unicodedata.normalize("NFC", value)).strip(" .;,-")


def term(value: str) -> str:
    value = _LEADING.sub("", _PREFIX.sub("", clean(value).lower()))
    value = _PREP.sub("", _AMOUNT.sub("", value)).strip(" .;,-")
    return _ALIASES.get(value, value)


def parse_ingredients(raw: str) -> tuple[list[str], list[str]]:
    # Giữ dấu phẩy thập phân và ghép mô tả sơ chế vào nguyên liệu phía trước.
    lines: list[str] = []
    terms: dict[str, None] = {}
    for part in re.split(r"(?<!\d),|,(?!\d)|;|\n", raw):
        line = clean(part)
        if not line:
            continue
        name = term(line)
        if lines and (not name or _FRAGMENT.match(name)):
            lines[-1] += ", " + line
            continue
        lines.append(line)
        if name and any(c.isalpha() for c in name):
            terms[name] = None
    return lines, list(terms)


def pantry(values: list[str]) -> set[str]:
    result = set()
    for value in values:
        name = term(value)
        if not name or not any(c.isalpha() for c in name):
            raise ValueError("Hãy nhập tên nguyên liệu, ví dụ trứng hoặc cà chua.")
        result.add(_UNACCENTED.get(name, name) if name.isascii() else name)
    return result


# Chỉ khớp họ nguyên liệu theo chiều từ chung đến cụ thể.
_FAMILIES = {
    "trứng": {"trứng gà", "trứng vịt"},
    "thịt bò": {"bò xay", "bắp bò", "thịt thăn bò", "thăn bò", "phi lê bò"},
    "thịt gà": {"đùi gà", "ức gà", "cánh gà", "gà ta", "phi lê gà"},
    "thịt heo": {"thịt ba chỉ", "ba chỉ", "thịt nạc", "thịt xay", "sườn heo"},
    "đậu phụ": {"đậu hũ non", "đậu hũ trắng", "đậu phụ non", "đậu hũ chiên"},
    "tôm": {"tôm tươi", "tôm sú", "tôm thẻ", "tôm đất"},
    "cơm": {"cơm nguội", "cơm trắng", "cơm nóng"},
    "đường": {"đường trắng", "đường cát", "đường cát trắng"},
    "tiêu": {"tiêu xay", "tiêu đen", "hạt tiêu"},
}


@lru_cache(maxsize=16384)
def accepted_terms(name: str) -> frozenset[str]:
    options = {name}
    for group, members in _FAMILIES.items():
        if name in members or (group.startswith("thịt ") and name.startswith(group + " ")):
            options.add(group)
    # Chỉ cho phép khớp không dấu khi người dùng thật sự nhập không dấu.
    return frozenset(
        options | {fold(option) for option in options if fold(option) not in _UNACCENTED}
    )
