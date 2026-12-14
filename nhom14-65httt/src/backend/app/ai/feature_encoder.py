"""Feature encoder for dishes and user preference profiles."""

from typing import Any

import numpy as np

from app.ai.region_normalizer import CANONICAL_REGIONS, normalize_region, normalize_regions


class FeatureEncoder:
    """Ma hoa dac trung mon an va ho so khau vi nguoi dung thanh vector so hoc."""

    REGIONS = list(CANONICAL_REGIONS)

    @classmethod
    def encode_dish(cls, canonical_dish: Any, all_ingredient_vocab: list[str]) -> np.ndarray:
        """Ma hoa mon an thanh vector dac trung.

        Vector gom 3 phan:
        1. Vung mien: One-hot vector 3 chieu (north, central, south)
        2. Muc cay: 1 chieu chuan hoa ve [0.0, 1.0] (spice_level / 3.0)
        3. Nguyen lieu: Multi-hot vector N chieu dua tren tu dien all_ingredient_vocab
        """
        # 1. Vung mien
        raw_region = (
            canonical_dish.get("region")
            if isinstance(canonical_dish, dict)
            else getattr(canonical_dish, "region", None)
        )
        canonical_region = normalize_region(raw_region)
        region_vec = [1.0 if canonical_region == r else 0.0 for r in cls.REGIONS]

        # 2. Muc cay
        spice = getattr(canonical_dish, "spice_level", None)
        if spice is None:
            spice = getattr(canonical_dish, "spiciness_level", None)
        if spice is None and isinstance(canonical_dish, dict):
            spice = canonical_dish.get("spice_level", canonical_dish.get("spiciness_level", 0))
        spice_normalized = min(max(float(spice or 0) / 3.0, 0.0), 1.0)

        # 3. Nguyen lieu
        dish_ingredients = getattr(canonical_dish, "ingredients", None) or (
            canonical_dish.get("ingredients", []) if isinstance(canonical_dish, dict) else []
        )
        dish_ing_set = {str(ing).lower().strip() for ing in dish_ingredients}

        ing_vec = [
            1.0 if vocab_ing.lower() in dish_ing_set else 0.0 for vocab_ing in all_ingredient_vocab
        ]

        # Gop thanh vector duy nhat
        features = region_vec + [spice_normalized] + ing_vec
        return np.array(features, dtype=np.float32)

    @classmethod
    def encode_user_preference(cls, preference: Any, all_ingredient_vocab: list[str]) -> np.ndarray:
        """Mã hóa hồ sơ khẩu vị thành vector cùng chiều với món ăn.

        1. Vung mien yeu thich: Co the chon nhieu mien -> Multi-hot chia deu trong so
        2. Muc cay ua thich: spice_level / 3.0
        3. Nguyen lieu ua thich: Multi-hot dua tren liked_ingredients
        """
        # 1. Vung mien
        pref_regions = (
            preference.get("regions")
            if isinstance(preference, dict)
            else getattr(preference, "regions", None)
        )
        if not pref_regions:
            # Mac dinh chia deu cho 3 mien neu nguoi dung khong chon ro
            region_vec = [1.0 / len(cls.REGIONS)] * len(cls.REGIONS)
        else:
            canonical_regions = normalize_regions(pref_regions)
            region_vec = [1.0 if r in canonical_regions else 0.0 for r in cls.REGIONS]
            total_r = sum(region_vec)
            if total_r > 0:
                region_vec = [v / total_r for v in region_vec]

        # 2. Muc cay
        spice = getattr(preference, "spice_level", None)
        if spice is None and isinstance(preference, dict):
            spice = preference.get("spice_level", 0)
        spice_normalized = min(max(float(spice or 0) / 3.0, 0.0), 1.0)

        # 3. Nguyen lieu ua thich
        liked_ings = getattr(preference, "liked_ingredients", None) or (
            preference.get("liked_ingredients", []) if isinstance(preference, dict) else []
        )
        liked_set = {str(ing).lower().strip() for ing in liked_ings}

        ing_vec = [
            1.0 if vocab_ing.lower() in liked_set else 0.0 for vocab_ing in all_ingredient_vocab
        ]
        total_ing = sum(ing_vec)
        if total_ing > 0:
            ing_vec = [v / total_ing for v in ing_vec]

        features = region_vec + [spice_normalized] + ing_vec
        return np.array(features, dtype=np.float32)

    @staticmethod
    def cosine_similarity(vec_a: np.ndarray, vec_b: np.ndarray) -> float:
        """Tinh do tuong dong Cosine giua 2 vector (gia tri trong khoang [0.0, 1.0])."""
        norm_a = np.linalg.norm(vec_a)
        norm_b = np.linalg.norm(vec_b)
        if norm_a == 0.0 or norm_b == 0.0:
            return 0.0
        dot_product = np.dot(vec_a, vec_b)
        sim = float(dot_product / (norm_a * norm_b))
        # Gioi han chat che trong khoang [0, 1]
        return max(min(sim, 1.0), 0.0)
