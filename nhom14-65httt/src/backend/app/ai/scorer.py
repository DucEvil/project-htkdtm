"""
scorer.py – Tính điểm tổng hợp cho từng candidate (menu item).

Công thức (cố định theo đề cương):
    total_score = 0.70 * similarity + 0.20 * distance + 0.10 * feedback

Nếu user chưa có feedback history thì feedback_score = 0 và trọng số
được re-normalise về (0.70+0.20) = 0.90, không thêm bias vào.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np

from app.ai.config import (
    DEFAULT_RADIUS_KM,
    WEIGHT_DISTANCE,
    WEIGHT_FEEDBACK,
    WEIGHT_SIMILARITY,
)
from app.ai.feature_encoder import FeatureEncoder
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
    spiciness_level: int = 0
    ingredients: list[str] = field(default_factory=list)
    restaurant_name: str = ""


class RecommendationScorer:
    """
    Nhận danh sách candidates đã lọc, trả về danh sách ScoredCandidate
    đã sắp xếp theo total_score giảm dần.
    """

    def __init__(self, encoder: FeatureEncoder | None = None) -> None:
        self._encoder = encoder or FeatureEncoder()

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def score_candidates(
        self,
        candidates: list[dict],
        user_preference: dict,
        feedback_map: dict[str, float] | None = None,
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
            user_preference: dict với keys: region, spiciness_level,
                             preferred_ingredients  (đồng dạng UserPreference)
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
        has_feedback = bool(feedback_map)

        # Tính vocab để encode đồng nhất
        all_ingredients = self._build_ingredient_vocab(candidates)
        user_vec = self._encoder.encode_user_preference(user_preference, all_ingredients)

        scored: list[ScoredCandidate] = []
        for cand in candidates:
            sim = self._compute_similarity(cand, user_vec, all_ingredients)
            dist = compute_distance_score(cand.get("distance_km", 0.0), radius_km)
            fb = self._compute_feedback_score(cand.get("canonical_dish_id", ""), feedback_map)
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
                    spiciness_level=cand.get("spiciness_level", 0),
                    ingredients=cand.get("ingredients", []),
                    restaurant_name=cand.get("restaurant_name", ""),
                )
            )

        scored.sort(key=lambda x: x.total_score, reverse=True)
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

    def _compute_similarity(
        self,
        candidate: dict,
        user_vec: np.ndarray,
        ingredient_vocab: list[str],
    ) -> float:
        """Cosine similarity giữa dish vector và user preference vector."""
        dish_vec = self._encoder.encode_dish(candidate, ingredient_vocab)
        return float(self._encoder.cosine_similarity(dish_vec, user_vec))

    @staticmethod
    def _compute_distance_score(
        distance_km: float,
        radius_km: float = DEFAULT_RADIUS_KM,
    ) -> float:
        """Compatibility wrapper ủy quyền cho compute_distance_score()."""
        return compute_distance_score(distance_km, radius_km)

    @staticmethod
    def _compute_feedback_score(canonical_dish_id: str, feedback_map: dict[str, float]) -> float:
        """Lấy điểm feedback từ lịch sử; 0.0 nếu chưa từng tương tác."""
        return float(feedback_map.get(canonical_dish_id, 0.0))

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
