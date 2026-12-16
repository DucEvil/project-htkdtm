"""
diversifier.py – Greedy diversity selection cho Top-K kết quả gợi ý.

Mục tiêu: tránh trả về nhiều món giống nhau (cùng canonical_dish_id)
hoặc từ cùng một nhà hàng (cùng restaurant_id) khi có đủ candidates.

Thuật toán greedy:
    1. Duyệt danh sách đã sort theo total_score giảm dần.
    2. Thêm candidate vào kết quả nếu:
       - canonical_dish_id chưa xuất hiện trong kết quả, VÀ
       - restaurant_id chưa xuất hiện trong kết quả.
    3. Nếu sau vòng 1 chưa đủ top_k, nới lỏng ràng buộc restaurant_id
       (cho phép trùng nhà hàng, nhưng vẫn không trùng canonical_dish).
    4. Nếu vẫn chưa đủ, nới lỏng hoàn toàn (thêm vào cho đủ).
"""

from __future__ import annotations

from dataclasses import dataclass

from app.ai.config import EXPLORATION_MARGIN
from app.ai.scorer import ScoredCandidate


@dataclass
class DiversifiedResult:
    """Kết quả sau bước diversify."""

    items: list[ScoredCandidate]
    note: str | None = None  # Ghi chú nếu ít hơn top_k


class Diversifier:
    """Chọn top_k candidates đa dạng từ danh sách đã được score."""

    @staticmethod
    def diversify(
        scored_candidates: list[ScoredCandidate],
        top_k: int = 5,
        *,
        exploration_level: int = 1,
    ) -> DiversifiedResult:
        """
        Args:
            scored_candidates: Đã sort giảm dần theo total_score.
            top_k:             Số lượng kết quả mong muốn (mặc định 5).
            exploration_level: 0 ưu tiên quen, 1 cân bằng, 2 khám phá món mới.

        Returns:
            DiversifiedResult với danh sách items và note (nếu có).
        """
        if not scored_candidates:
            return DiversifiedResult(
                items=[],
                note="Không có món phù hợp với bộ lọc hiện tại.",
            )

        # Chỉ đảo thứ tự các món gần điểm nhau, giữ nguyên điểm gốc trong API và tracking.
        if exploration_level in (0, 2):

            def priority(item: ScoredCandidate) -> float:
                preferred = item.familiar if exploration_level == 0 else item.unseen
                return item.total_score + (EXPLORATION_MARGIN if preferred else 0.0)

            scored_candidates = sorted(scored_candidates, key=priority, reverse=True)

        selected: list[ScoredCandidate] = []
        seen_dish_ids: set = set()
        seen_restaurant_ids: set = set()

        # ----- Vòng 1: strict – không trùng dish VÀ không trùng restaurant -----
        for cand in scored_candidates:
            if len(selected) >= top_k:
                break
            if (
                cand.canonical_dish_id not in seen_dish_ids
                and cand.restaurant_id not in seen_restaurant_ids
            ):
                selected.append(cand)
                seen_dish_ids.add(cand.canonical_dish_id)
                seen_restaurant_ids.add(cand.restaurant_id)

        # ----- Vòng 2: relaxed – cho phép trùng restaurant, không trùng dish -----
        if len(selected) < top_k:
            for cand in scored_candidates:
                if len(selected) >= top_k:
                    break
                if cand.canonical_dish_id not in seen_dish_ids:
                    selected.append(cand)
                    seen_dish_ids.add(cand.canonical_dish_id)
                    seen_restaurant_ids.add(cand.restaurant_id)

        # ----- Vòng 3: fallback – nới hoàn toàn -----
        if len(selected) < top_k:
            existing_ids = {c.menu_item_id for c in selected}
            for cand in scored_candidates:
                if len(selected) >= top_k:
                    break
                if cand.menu_item_id not in existing_ids:
                    selected.append(cand)
                    existing_ids.add(cand.menu_item_id)

        note: str | None = None
        if len(selected) < top_k:
            note = (
                f"Chỉ tìm được {len(selected)}/{top_k} món phù hợp "
                "trong bán kính và sở thích của bạn."
            )

        return DiversifiedResult(items=selected, note=note)
