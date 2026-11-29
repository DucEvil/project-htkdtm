"""
baseline.py – Popularity-based recommender (Baseline cho A/B evaluation).

Dùng để so sánh với content_v1 trong benchmark Precision@5.
Không sử dụng sở thích người dùng – chỉ sắp xếp theo độ phổ biến.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Optional


@dataclass
class BaselineResult:
    """Kết quả từ baseline recommender."""
    items: List[dict]
    note: Optional[str] = None


class BaselineRecommender:
    """
    Popularity-based recommender.

    Sắp xếp candidates theo:
      1. order_count  (ưu tiên)
      2. view_count   (phụ)
      3. menu_item_id (tiebreak)

    Áp dụng cùng hard-filter với CandidateFilter (đã lọc từ trước).
    """

    @staticmethod
    def recommend(
        candidates: List[dict],
        top_k: int = 5,
    ) -> BaselineResult:
        """
        Args:
            candidates: List[dict] đã qua CandidateFilter.filter_candidates().
                        Mỗi phần tử có tùy chọn 'order_count', 'view_count'.
            top_k:      Số kết quả trả về.

        Returns:
            BaselineResult với danh sách items (dict gốc) đã sort.
        """
        if not candidates:
            return BaselineResult(
                items=[],
                note="Không có món phù hợp với bộ lọc hiện tại.",
            )

        sorted_candidates = sorted(
            candidates,
            key=lambda c: (
                -c.get("order_count", 0),
                -c.get("view_count", 0),
                c.get("menu_item_id", 0),
            ),
        )

        top = sorted_candidates[:top_k]
        note: Optional[str] = None
        if len(top) < top_k:
            note = (
                f"Baseline chỉ tìm được {len(top)}/{top_k} món "
                "trong bán kính hiện tại."
            )

        return BaselineResult(items=top, note=note)
