"""Feature encoder for dishes and user preference profiles."""

import math
from typing import Any

import numpy as np

from app.ai.config import MAX_SPICE_LEVEL, METHOD_WEIGHT
from app.ai.ingredient_names import ingredient_key, normalize_name
from app.ai.region_normalizer import CANONICAL_REGIONS, normalize_region, normalize_regions


def _normalize_spice(level: int | float | None) -> float:
    return min(max(float(level or 0) / MAX_SPICE_LEVEL, 0.0), 1.0)


def method_key(value: str | None) -> str:
    method = normalize_name(value or "")
    if method in {"chưa xác minh", "không rõ", "mô phỏng", "khác", "unknown"}:
        return ""
    return {"rán": "chiên", "ninh": "hầm"}.get(method, method)


class FeatureEncoder:
    """Mã hóa món ăn và khẩu vị theo cùng thứ tự đặc trưng để so sánh độ tương đồng."""

    REGIONS = list(CANONICAL_REGIONS)

    @classmethod
    def encode_dish(cls, canonical_dish: Any, all_ingredient_vocab: list[str]) -> np.ndarray:
        """Mã hóa vùng miền, độ cay và nguyên liệu của món ăn.

        Ba phần tử đầu biểu diễn miền Bắc, Trung và Nam. Phần tử tiếp theo là
        độ cay trong khoảng [0, 1]. Mỗi phần tử còn lại đánh dấu sự có mặt
        của một nguyên liệu theo thứ tự trong all_ingredient_vocab.
        """
        raw_region = (
            canonical_dish.get("region")
            if isinstance(canonical_dish, dict)
            else getattr(canonical_dish, "region", None)
        )
        canonical_region = normalize_region(raw_region)
        region_vec = [1.0 if canonical_region == r else 0.0 for r in cls.REGIONS]

        spice = getattr(canonical_dish, "spice_level", None)
        if spice is None:
            spice = getattr(canonical_dish, "spiciness_level", None)
        if spice is None and isinstance(canonical_dish, dict):
            spice = canonical_dish.get("spice_level", canonical_dish.get("spiciness_level", 0))
        spice_normalized = _normalize_spice(spice)

        dish_ingredients = getattr(canonical_dish, "ingredients", None) or (
            canonical_dish.get("ingredients", []) if isinstance(canonical_dish, dict) else []
        )
        dish_ing_set = {ingredient_key(str(ing)) for ing in dish_ingredients}

        ing_vec = [
            1.0 if ingredient_key(vocab_ing) in dish_ing_set else 0.0
            for vocab_ing in all_ingredient_vocab
        ]

        features = region_vec + [spice_normalized] + ing_vec
        return np.array(features, dtype=np.float32)

    @classmethod
    def encode_user_preference(cls, preference: Any, all_ingredient_vocab: list[str]) -> np.ndarray:
        """Mã hóa hồ sơ khẩu vị thành vector cùng chiều với món ăn.

        Chia đều trọng số giữa các vùng miền đã chọn. Độ cay dùng cùng thang
        với món ăn. Các nguyên liệu yêu thích dùng cùng thứ tự từ điển.
        """
        pref_regions = (
            preference.get("regions")
            if isinstance(preference, dict)
            else getattr(preference, "regions", None)
        )
        if not pref_regions:
            # Chưa chọn vùng miền nên ba miền có trọng số bằng nhau.
            region_vec = [1.0 / len(cls.REGIONS)] * len(cls.REGIONS)
        else:
            canonical_regions = normalize_regions(pref_regions)
            region_vec = [1.0 if r in canonical_regions else 0.0 for r in cls.REGIONS]
            total_r = sum(region_vec)
            if total_r > 0:
                region_vec = [v / total_r for v in region_vec]

        spice = getattr(preference, "spice_level", None)
        if spice is None and isinstance(preference, dict):
            spice = preference.get("spice_level", 0)
        spice_normalized = _normalize_spice(spice)

        liked_ings = getattr(preference, "liked_ingredients", None) or (
            preference.get("liked_ingredients", []) if isinstance(preference, dict) else []
        )
        liked_set = {ingredient_key(str(ing)) for ing in liked_ings}

        ing_vec = [
            1.0 if ingredient_key(vocab_ing) in liked_set else 0.0
            for vocab_ing in all_ingredient_vocab
        ]
        total_ing = sum(ing_vec)
        if total_ing > 0:
            ing_vec = [v / total_ing for v in ing_vec]

        features = region_vec + [spice_normalized] + ing_vec
        return np.array(features, dtype=np.float32)

    @staticmethod
    def content_similarity(
        dish: np.ndarray,
        user: np.ndarray,
        *,
        weights: tuple[float, float, float],
        spice_known: bool,
        method: str,
        method_vector: dict[str, float],
    ) -> float:
        """Trung bình cosine theo nhóm. Chỉ tính nhóm người dùng đã khai báo hoặc đã học."""
        region_weight, spice_weight, ingredient_weight = weights
        score = total = 0.0
        if user[:3].any():
            score += region_weight * FeatureEncoder.cosine_similarity(dish[:3], user[:3])
            total += region_weight
        if spice_weight:
            # Mức cay 0..3 là vector đơn vị ở góc 0..π/2. Cả mức 0 cũng có độ dài 1.
            if spice_known:
                delta = abs(float(dish[3]) - float(user[3]))
                score += spice_weight * math.cos(delta * math.pi / 2)
            total += spice_weight
        if user[4:].any():
            score += ingredient_weight * FeatureEncoder.cosine_similarity(dish[4:], user[4:])
            total += ingredient_weight
        if method_vector:
            # Cosine giữa vector tần suất đã chuẩn hóa và vector one-hot của món.
            score += METHOD_WEIGHT * method_vector.get(method, 0.0)
            total += METHOD_WEIGHT
        return min(1.0, max(0.0, score / total)) if total else 0.0

    @staticmethod
    def cosine_similarity(vec_a: np.ndarray, vec_b: np.ndarray) -> float:
        """Tính độ tương đồng cosine và giới hạn kết quả trong khoảng [0, 1]."""
        norm_a = np.linalg.norm(vec_a)
        norm_b = np.linalg.norm(vec_b)
        if norm_a == 0.0 or norm_b == 0.0:
            return 0.0
        dot_product = np.dot(vec_a, vec_b)
        sim = float(dot_product / (norm_a * norm_b))
        return max(min(sim, 1.0), 0.0)
