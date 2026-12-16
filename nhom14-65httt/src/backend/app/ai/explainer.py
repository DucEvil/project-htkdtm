"""
explainer.py – Sinh lý do gợi ý (tiếng Việt) từ dữ liệu thực.

Nguyên tắc:
  - Chỉ dùng nhãn từ dữ liệu thực (region, spiciness_level, ingredients).
  - KHÔNG bịa lý do không có trong data.
  - Trả về List[str] – mỗi phần tử là 1 câu giải thích ngắn.
"""

from __future__ import annotations

from app.ai.ingredient_names import ingredient_key, normalize_name
from app.ai.region_normalizer import normalize_region, normalize_regions
from app.ai.scorer import ScoredCandidate

# Ánh xạ region code → tên tiếng Việt
_REGION_LABELS = {
    "north": "miền Bắc",
    "central": "miền Trung",
    "south": "miền Nam",
}

# Ánh xạ spiciness_level → mô tả
_SPICE_LABELS = {
    0: "không cay",
    1: "hơi cay",
    2: "cay vừa",
    3: "cay đậm",
}


class Explainer:
    """Tạo danh sách lý do gợi ý cho một ScoredCandidate."""

    @staticmethod
    def explain(
        candidate: ScoredCandidate,
        user_preference: dict,
        *,
        actual_ingredients: list[str] | None = None,
    ) -> list[str]:
        """
        Args:
            candidate:       ScoredCandidate đã có đầy đủ metadata.
            user_preference: dict với keys tùy chọn:
                               region, spiciness_level, preferred_ingredients.

        Returns:
            list[str] – tối đa 4 lý do, ít nhất 1 (khoảng cách luôn có).
        """
        reasons: list[str] = []

        # Thẻ trang chủ hiển thị hai lý do đầu, ưu tiên tín hiệu riêng của khách.
        if candidate.has_feedback and candidate.familiar:
            reasons.append("Bạn từng đánh giá món cùng loại là phù hợp.")
        elif candidate.ordered and candidate.familiar:
            reasons.append("Bạn từng đặt món cùng loại.")
        elif (
            user_preference.get("exploration_level") == 2
            and user_preference.get("has_history")
            and candidate.unseen
        ):
            reasons.append("Gợi ý để bạn thử món mới.")
        if candidate.method_matched and not candidate.familiar:
            reasons.append(
                f"Cùng cách chế biến với món bạn từng đặt hoặc thích ({candidate.method})."
            )

        # 1. Region match
        raw_user_regions = user_preference.get("regions")
        if raw_user_regions is None and user_preference.get("region") is not None:
            raw_user_regions = [user_preference["region"]]
        canonical_user_regions = normalize_regions(raw_user_regions)
        canonical_dish_region = normalize_region(candidate.region)
        if canonical_dish_region is not None and canonical_dish_region in canonical_user_regions:
            region_name = _REGION_LABELS[canonical_dish_region]
            reasons.append(f"Phù hợp sở thích ẩm thực {region_name} của bạn.")

        # 2. Spice level match
        user_spice = user_preference.get("spice_level")
        if user_spice is None:
            user_spice = user_preference.get("spiciness_level")
        dish_spice = candidate.spiciness_level
        if user_spice is not None and dish_spice == user_spice:
            spice_label = _SPICE_LABELS.get(dish_spice, str(dish_spice))
            reasons.append(f"Mức độ cay phù hợp khẩu vị của bạn ({spice_label}).")

        # 3. Ingredient overlap (chỉ khẳng định theo actual ingredients khi caller cung cấp)
        preferred = {
            ingredient_key(str(ing))
            for ing in (
                user_preference.get("liked_ingredients")
                or user_preference.get("preferred_ingredients")
                or []
            )
            if str(ing).strip()
        }
        ingredient_source = (
            candidate.ingredients if actual_ingredients is None else actual_ingredients
        )
        dish_ingredients = {
            normalize_name(str(ing)) for ing in ingredient_source if str(ing).strip()
        }
        matched_ingr = {name for name in dish_ingredients if ingredient_key(name) in preferred}
        if matched_ingr:
            ingr_list = ", ".join(sorted(matched_ingr)[:3])  # tối đa 3 nguyên liệu
            reasons.append(f"Có nguyên liệu bạn yêu thích: {ingr_list}.")

        # 4. Distance (luôn hiển thị)
        dist_km = candidate.distance_km
        if dist_km < 0.5:
            reasons.append(f"Rất gần bạn – chỉ cách khoảng {int(dist_km * 1000)} mét.")
        else:
            reasons.append(f"Cách bạn khoảng {dist_km:.1f} km – trong vùng giao hàng.")

        return [*reasons[:-1][:3], reasons[-1]]
