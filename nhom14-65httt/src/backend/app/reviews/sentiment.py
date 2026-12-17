"""Tách khía cạnh và cảm xúc của nhận xét tiếng Việt bằng từ điển.

Chạy được khi không có Gemini và là mốc so sánh trong ``scripts.evaluate_reviews``.
Mỗi nhận xét được tách thành mệnh đề. Trong một mệnh đề, từ cảm xúc có khía cạnh riêng
("nguội" → giao hàng) dùng khía cạnh đó; từ chung ("tốt", "tệ") đi theo danh từ gần đó.
"""

import re
from dataclasses import dataclass, field
from unicodedata import combining, normalize

ASPECTS = {
    "taste": "Hương vị",
    "portion": "Khẩu phần",
    "packaging": "Đóng gói",
    "delivery": "Giao hàng",
    "price": "Giá cả",
}
POSITIVE, NEUTRAL, NEGATIVE = "positive", "neutral", "negative"

NOUNS = {
    "taste": "vị|hương vị|nước dùng|nước chấm|nước sốt|sốt|thịt|cá|cơm|bún|phở|bánh|sườn"
    "|nhân|nước lẩu|món|đồ ăn|rau|topping|gà|bò|xôi|cháo|nước lèo|quẩy",
    "portion": "phần|suất|phần ăn|suất ăn|khẩu phần|bát|lượng",
    "packaging": "đóng gói|đóng hộp|hộp|túi|bao bì|gói|đóng túi|nắp",
    "delivery": "giao|giao hàng|ship|shipper|tài xế|người giao|thời gian chờ",
    "price": "giá|giá cả|giá tiền",
}
# (khía cạnh, cực tính, các từ). Khía cạnh rỗng: lấy theo danh từ trong mệnh đề.
WORDS = (
    (
        "taste",
        1,
        "ngon|thơm|đậm đà|đậm vị|vừa miệng|vừa vị|vừa ăn|chuẩn vị|mềm|giòn|dẻo|béo ngậy"
        "|béo thơm|tươi|hài hòa|dễ ăn|dễ nghiện|chắc thịt|thịt chắc|ninh nhừ|ngậy|mọng"
        "|ngọt thanh|rất vừa",
    ),
    (
        "taste",
        -1,
        "nhạt|mặn|dở|tanh|khô|cứng|dai|ngấy|ngán|quá cay|quá ngọt|quá chua|ôi|thiu|hôi"
        "|sống|khét|nhạt nhẽo|bở|nát|mềm nhũn|ỉu|nhiều dầu|nhiều mỡ|vô vị|hỏng|đắng",
    ),
    (
        "portion",
        1,
        "đầy đặn|ăn no|no bụng|nhiều thịt|nhiều cá|nhiều topping|nhiều pate|đầy ắp|bún nhiều"
        "|đủ ăn|vừa đủ|khá nhiều|rất đã|thịt đầy|phần lớn đầy đặn",
    ),
    ("portion", -1, "ít|ít thịt|nhỏ|bé|không đủ no|lèo tèo|chưa no|không đủ|bé tí|teo tóp"),
    ("packaging", 1, "gọn gàng|cẩn thận|chắc chắn|kín|sạch sẽ|đóng riêng"),
    ("packaging", -1, "đổ|bị đổ|tràn|rò|rỉ|chảy|móp|bung|bẩn|cẩu thả|sơ sài|hở|méo|rách"),
    ("delivery", 1, "nhanh|đúng giờ|nóng hổi|còn nóng|vẫn nóng|vẫn ấm|thân thiện|nhiệt tình"),
    (
        "delivery",
        -1,
        "chậm|lâu|muộn|trễ|nguội|nguội ngắt|nguội lạnh|giao sai|giao thiếu|thiếu|nhầm món"
        "|sai món|chờ mãi|chờ hơn",
    ),
    ("price", 1, "rẻ|giá quá hợp lý|hợp lý|đáng tiền|phải chăng|hạt dẻ"),
    ("price", -1, "đắt|giá mắc|hơi mắc|quá mắc|giá chát|không đáng tiền|giá cao"),
    ("", 1, "tốt|tuyệt|tuyệt vời|hài lòng|ưng|ưng ý|thích|ổn|ấn tượng|đặt lại|ủng hộ|quay lại"),
    ("", -1, "tệ|kém|thất vọng|chán|không đúng mô tả|tồi|bực|không bao giờ"),
)
NEGATORS = {"không", "chưa", "chẳng", "đừng", "ko"}
BETWEEN = {"bị", "quá", "hề", "được", "có", "hơi", "rất", "thấy", "còn"}
# Bỏ dấu thì trùng từ thông dụng khác ("đồ ăn" và "dở" đều thành "do").
AMBIGUOUS = {"dở", "đổ", "bé", "rò", "rỉ", "bẩn", "hở", "méo", "ôi", "chán", "bực", "kín"}
CLAUSES = re.compile(
    r"[.,;!?\n]+|\b(?:nhưng mà|nhưng|tuy nhiên|tiếc là|nhung ma|nhung|tuy nhien|tiec la)\b"
)


@dataclass
class Reading:
    sentiment: str
    aspects: dict[str, str] = field(default_factory=dict)


def strip_marks(value: str) -> str:
    decomposed = normalize("NFD", value.replace("đ", "d"))
    return "".join(char for char in decomposed if not combining(char))


class _Lexicon:
    def __init__(self, transform, skip=frozenset()):
        self.negators = {transform(word) for word in NEGATORS}
        self.between = {transform(word) for word in BETWEEN}
        self.words: dict[str, tuple[str, int]] = {}
        for aspect, polarity, words in WORDS:
            for word in set(words.split("|")) - skip:
                self.words.setdefault(transform(word), (aspect, polarity))
        self.nouns: dict[str, str] = {}
        for aspect, words in NOUNS.items():
            for word in words.split("|"):
                self.nouns.setdefault(transform(word), aspect)
        self.word_pattern = self._pattern(self.words)
        self.noun_pattern = self._pattern(self.nouns)

    @staticmethod
    def _pattern(words):
        # Cụm dài đứng trước để "không đủ no" không bị đọc thành từ ngắn hơn.
        ordered = sorted(words, key=lambda word: (-len(word), word))
        return re.compile(r"(?<!\w)(?:" + "|".join(map(re.escape, ordered)) + r")(?!\w)")

    def negated(self, before: str) -> bool:
        words = before.split()[-3:]
        while words and words[-1] in self.between:
            words.pop()
        return bool(words) and words[-1] in self.negators


_ACCENTED = _Lexicon(lambda word: word)
_PLAIN = _Lexicon(strip_marks, AMBIGUOUS)


def _label(score: int) -> str:
    return POSITIVE if score > 0 else NEGATIVE if score < 0 else NEUTRAL


def analyze(comment: str, rating: int) -> Reading:
    """Đọc một nhận xét. Số sao chỉ dùng khi phần chữ không cho biết cảm xúc."""
    by_rating = 1 if rating >= 4 else -1 if rating <= 2 else 0
    text = normalize("NFC", comment).casefold()
    text = re.sub(r"(\w)\1{2,}", r"\1", text)  # "ngonnnn" → "ngon"
    # Người viết không dấu cần từ điển không dấu; có dấu thì so đúng dấu để "chấm" khác "chậm".
    lexicon = _ACCENTED
    if strip_marks(text) == text:
        lexicon = _PLAIN
        text = text.replace("nuoc cham", "nuoc sot")
    scores: dict[str, int] = {}
    total = 0
    for clause in CLAUSES.split(text):
        nouns = {lexicon.nouns[match.group()] for match in lexicon.noun_pattern.finditer(clause)}
        found = False
        for match in lexicon.word_pattern.finditer(clause):
            aspect, polarity = lexicon.words[match.group()]
            if lexicon.negated(clause[: match.start()]):
                polarity = -polarity
            found = True
            total += polarity
            # Từ chung chỉ gán khi mệnh đề nói về đúng một khía cạnh.
            target = aspect or (next(iter(nouns)) if len(nouns) == 1 else "")
            if target:
                scores[target] = scores.get(target, 0) + polarity
        if not found and len(nouns) == 1 and by_rating:
            # "Giao hàng?" một sao: có nhắc khía cạnh nhưng không có từ cảm xúc.
            scores.setdefault(next(iter(nouns)), by_rating)
    aspects = {aspect: _label(scores[aspect]) for aspect in ASPECTS if aspect in scores}
    return Reading(_label(total or by_rating), aspects)
