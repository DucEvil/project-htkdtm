"""
scorer.py – Tính điểm tổng hợp cho từng candidate (menu item).

Công thức (cố định theo đề cương):
    total_score = 0.70 * similarity + 0.20 * distance + 0.10 * feedback

Thiếu phản hồi về món nào thì chuẩn hóa hai trọng số còn lại cho riêng món đó.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

from app.ai.config import (
    CONTENT_WEIGHTS,
    DEFAULT_RADIUS_KM,
    WEIGHT_DISTANCE,
    WEIGHT_FEEDBACK,
    WEIGHT_SIMILARITY,
)
from app.ai.feature_encoder import FeatureEncoder, method_key
from app.ai.ingredient_names import ingredient_key


def compute_distance_score(
    distance_km: float,
    radius_km: float = DEFAULT_RADIUS_KM,
) -> float:
    """Chuyển khoảng cách thành điểm [0.0, 1.0] theo bán kính tìm kiếm thực tế."""
    if not math.isfinite(radius_km) or radius_km <= 0:
        raise ValueError("radius_km must be a finite positive number.")
    if not math.isfinite(distance_km) or distance_km < 0:
        raise ValueError("distance_km must be a finite non-negative number.")
    return max(0.0, min(1.0, 1.0 - distance_km / radius_km))


@dataclass
class ScoredCandidate:
    """Candidate đã được tính điểm, sẵn sàng để diversify & explain."""

    menu_item_id: int
    restaurant_id: int
    canonical_dish_id: int | str  # DB id (int) hoac seed id (e.g. "CANON_001")
    dish_name: str
    price: float
    distance_km: float

    similarity_score: float = 0.0  # [0, 1] – nội dung / sở thích
    distance_score: float = 0.0  # [0, 1] – càng gần càng cao
    feedback_score: float = 0.0  # [0, 1] – lịch sử tương tác
    total_score: float = 0.0  # điểm tổng hợp sau công thức

    # Metadata gốc từ candidate (để Explainer & Response dùng)
    region: str = ""
    spiciness_level: int | None = None
    ingredients: list[str] = field(default_factory=list)
    restaurant_name: str = ""
    method: str = ""
    method_matched: bool = False
    ordered: bool = False
    has_feedback: bool = False

    @property
    def familiar(self) -> bool:
        return self.feedback_score > 0.5 if self.has_feedback else self.ordered

    @property
    def unseen(self) -> bool:
        return not self.ordered and not self.has_feedback


class RecommendationScorer:
    """
    Nhận danh sách candidates đã lọc, trả về danh sách ScoredCandidate
    đã sắp xếp theo total_score giảm dần.
    """

    def __init__(
        self,
        encoder: FeatureEncoder | None = None,
        *,
        weights: tuple[float, float, float] = CONTENT_WEIGHTS,
    ) -> None:
        self._encoder = encoder or FeatureEncoder()
        self.weights = weights

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def score_candidates(
        self,
        candidates: list[dict],
        user_preference: dict,
        feedback_map: dict[int | str, float] | None = None,
        *,
        radius_km: float = DEFAULT_RADIUS_KM,
    ) -> list[ScoredCandidate]:
        """
        Args:
            candidates:      list[dict] từ CandidateFilter.filter_candidates().
                             Mỗi phần tử CÓ các key:
                               menu_item_id, restaurant_id, canonical_dish_id,
                               dish_name, price, distance_km,
                               region, spiciness_level, ingredients,
                               restaurant_name
            user_preference: regions, spice_level, liked_ingredients và hai tín hiệu
                             lịch sử tùy chọn method_vector, ordered_dishes.
            feedback_map:    dict[canonical_dish_id, float] | None
                             – điểm feedback [0,1] từ InteractionEvent history.
                             Nếu None / empty → feedback bị bỏ qua.
            radius_km:       Bán kính tìm kiếm thực tế dùng làm mẫu số distance_score.

        Returns:
            list[ScoredCandidate] sắp xếp giảm dần theo total_score.
        """
        if not candidates:
            return []

        feedback_map = feedback_map or {}
        method_vector = user_preference.get("method_vector", {})
        ordered = user_preference.get("ordered_dishes", set())
        # Giữ cả nguyên liệu yêu thích chưa có món nào chứa để điểm không phụ thuộc tập lọc.
        all_ingredients = self._build_ingredient_vocab(
            [*candidates, {"ingredients": user_preference.get("liked_ingredients") or []}]
        )
        user_vec = self._encoder.encode_user_preference(user_preference, all_ingredients)
        if not user_preference.get("regions"):
            user_vec[:3] = 0
        weights = self.weights
        if user_preference.get("spice_level") is None:
            weights = (weights[0], 0.0, weights[2])

        scored: list[ScoredCandidate] = []
        for cand in candidates:
            dish_id = cand["canonical_dish_id"]
            method = method_key(cand.get("method"))
            spice = cand.get("spiciness_level")
            sim = self._encoder.content_similarity(
                self._encoder.encode_dish(cand, all_ingredients),
                user_vec,
                weights=weights,
                spice_known=spice is not None,
                method=method,
                method_vector=method_vector,
            )
            dist = compute_distance_score(cand.get("distance_km", 0.0), radius_km)
            has_feedback = dish_id in feedback_map
            fb = float(feedback_map.get(dish_id, 0.0))
            total = self._weighted_total(sim, dist, fb, has_feedback)

            scored.append(
                ScoredCandidate(
                    menu_item_id=cand["menu_item_id"],
                    restaurant_id=cand["restaurant_id"],
                    canonical_dish_id=cand.get("canonical_dish_id", ""),
                    dish_name=cand.get("dish_name", ""),
                    price=cand.get("price", 0.0),
                    distance_km=cand.get("distance_km", 0.0),
                    similarity_score=round(sim, 4),
                    distance_score=round(dist, 4),
                    feedback_score=round(fb, 4),
                    total_score=round(total, 4),
                    region=cand.get("region", ""),
                    spiciness_level=spice,
                    ingredients=cand.get("ingredients", []),
                    restaurant_name=cand.get("restaurant_name", ""),
                    method=method,
                    method_matched=method in method_vector,
                    ordered=dish_id in ordered,
                    has_feedback=has_feedback,
                )
            )

        scored.sort(key=lambda x: (-x.total_score, x.distance_km, x.menu_item_id))
        return scored

    # ------------------------------------------------------------------
    # Private helpers
    # ------------------------------------------------------------------

    def _build_ingredient_vocab(self, candidates: list[dict]) -> list[str]:
        """Tập hợp toàn bộ ingredients xuất hiện trong candidate pool."""
        vocab: set = set()
        for cand in candidates:
            vocab.update(ingredient_key(str(name)) for name in cand.get("ingredients", []))
        return sorted(vocab)

    @staticmethod
    def _compute_distance_score(
        distance_km: float,
        radius_km: float = DEFAULT_RADIUS_KM,
    ) -> float:
        """Compatibility wrapper ủy quyền cho compute_distance_score()."""
        return compute_distance_score(distance_km, radius_km)

    @staticmethod
    def _weighted_total(
        sim: float,
        dist: float,
        fb: float,
        has_feedback: bool,
    ) -> float:
        """
        Áp dụng công thức cố định. Nếu không có feedback thì
        re-normalise trọng số similarity + distance về tổng = 1.0.
        """
        if has_feedback:
            return WEIGHT_SIMILARITY * sim + WEIGHT_DISTANCE * dist + WEIGHT_FEEDBACK * fb
        # Cold-start: feedback bị bỏ, re-normalise 2 trọng số còn lại
        total_weight = WEIGHT_SIMILARITY + WEIGHT_DISTANCE  # = 0.90
        return (WEIGHT_SIMILARITY * sim + WEIGHT_DISTANCE * dist) / total_weight
