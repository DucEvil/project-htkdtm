"""
service.py – Orchestration pipeline cho API gợi ý món ăn Top-K (Vị Việt AI).

Luồng xử lý:
  1. Validate session_id (UUID v4) và load Preference của user từ DB.
  2. Load danh sách MenuItem kèm Restaurant, CanonicalDish, Ingredient từ DB.
  3. CandidateFilter.filter_candidates() – lọc cứng (khả dụng, bán kính, dị ứng).
  4. Nếu có hồ sơ khẩu vị (content_v1):
     - Lấy lịch sử feedback (InteractionEvent.FEEDBACK) theo canonical_dish_id.
     - RecommendationScorer.score_candidates()
     - Diversifier.diversify()
     - Explainer.explain()
  5. Nếu chưa có hồ sơ khẩu vị (cold-start / explore_v1):
     - BaselineRecommender.recommend() (theo độ phổ biến order_count / view_count).
  6. Ghi nhận RecommendationRequest & RecommendationImpression vào DB.
  7. Trả về RecommendationResponseSchema.
"""

from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID, uuid4

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload, selectinload

from app.ai.baseline import BaselineRecommender
from app.ai.candidate_filter import CandidateFilter
from app.ai.config import (
    ALGORITHM_VERSION_CONTENT,
    ALGORITHM_VERSION_EXPLORE,
    DEFAULT_RADIUS_KM,
    DEFAULT_TOP_K,
    MAX_TOP_K,
)
from app.ai.diversifier import DiversifiedResult, Diversifier
from app.ai.explainer import Explainer
from app.ai.schemas import (
    RecommendationRequestSchema,
    RecommendationResponseSchema,
    RecommendedItemSchema,
)
from app.ai.scorer import RecommendationScorer, ScoredCandidate, compute_distance_score
from app.menu.models import CanonicalDish, MenuItem, MenuItemIngredient
from app.orders.models import Order, OrderItem, OrderStatus
from app.preferences.models import Preference
from app.restaurants import service as restaurant_service
from app.restaurants.models import Restaurant, RestaurantStatus
from app.search.service import area_filters
from app.tracking.models import (
    EventType,
    InteractionEvent,
    RecommendationImpression,
    RecommendationRequest,
)
from app.tracking.simulation import simulated_menu_ids
from app.users.models import User


class RecommendationService:
    """Điều phối toàn bộ pipeline gợi ý món ăn cá nhân hóa."""

    def __init__(self) -> None:
        self._scorer = RecommendationScorer()

    def recommend(
        self,
        db: Session,
        user_id: int,
        payload: RecommendationRequestSchema,
    ) -> RecommendationResponseSchema:
        """Thực thi pipeline gợi ý và lưu tracking vào cơ sở dữ liệu."""
        session_uuid = self._parse_session_uuid(payload.session_id)
        radius_km = payload.radius_km if payload.radius_km is not None else DEFAULT_RADIUS_KM
        top_k = payload.top_k or DEFAULT_TOP_K

        # 1. Load người dùng (tươi từ DB để lấy cờ mô phỏng) và hồ sơ khẩu vị
        user = db.get(User, user_id, populate_existing=True)
        is_simulated = bool(user.is_simulated) if user is not None else False
        preference = db.get(Preference, user_id)
        is_personalized = preference is not None
        algorithm_version = (
            ALGORITHM_VERSION_CONTENT if is_personalized else ALGORITHM_VERSION_EXPLORE
        )

        filtered = self.eligible_items(
            db, preference, payload.latitude, payload.longitude, radius_km
        )
        total_after_filter = len(filtered)

        # 4. Chuẩn hóa candidate dict cho Scorer / Baseline
        popularity_map = (
            self._load_popularity_counts(db) if not is_personalized and filtered else {}
        )
        flat_candidates = self._flatten_candidates(filtered, popularity_map)

        # 5. Chấm điểm, đa dạng hóa & giải thích
        note: str | None = None
        recommended_items: list[RecommendedItemSchema] = []

        if is_personalized and preference is not None:
            diversified, pref_dict = self.rank_content(
                db, preference, flat_candidates, radius_km, top_k
            )
            note = diversified.note

            verified_actual_by_item: dict[int, list[str]] = {}
            for item in filtered:
                mi: MenuItem = item["menu_item"]
                actual = item.get("actual_ingredients") or []
                if (
                    mi.ingredients_verified is True
                    and not item.get("actual_ingredients_incomplete")
                    and actual
                ):
                    verified_actual_by_item[mi.id] = list(actual)
                else:
                    verified_actual_by_item[mi.id] = []

            for rank_idx, cand in enumerate(diversified.items, start=1):
                reasons = Explainer.explain(
                    cand,
                    pref_dict,
                    actual_ingredients=verified_actual_by_item.get(cand.menu_item_id, []),
                )
                recommended_items.append(self._to_schema(rank=rank_idx, cand=cand, reasons=reasons))
        else:
            baseline_res = BaselineRecommender.recommend(flat_candidates, top_k=top_k)
            note = "Chưa có hồ sơ khẩu vị cá nhân, đang gợi ý các món phù hợp gần bạn."
            if baseline_res.note and total_after_filter < top_k:
                note = f"{note} {baseline_res.note}"

            for rank_idx, item in enumerate(baseline_res.items, start=1):
                dist_km = float(item.get("distance_km", 0.0))
                dist_score = round(compute_distance_score(dist_km, radius_km), 4)
                reasons = self._cold_start_reasons(item, dist_km)
                recommended_items.append(
                    RecommendedItemSchema(
                        rank=rank_idx,
                        menu_item_id=item["menu_item_id"],
                        canonical_dish_id=int(item["canonical_dish_id"]),
                        dish_name=item["dish_name"],
                        restaurant_id=item["restaurant_id"],
                        restaurant_name=item["restaurant_name"],
                        price=int(item["price"]),
                        distance_km=dist_km,
                        score=dist_score,
                        similarity_score=0.0,
                        distance_score=dist_score,
                        feedback_score=0.0,
                        reasons=reasons,
                    )
                )

        # 6. Lưu tracking RecommendationRequest & RecommendationImpression
        request_uuid = self._save_tracking(
            db=db,
            user_id=user_id,
            session_uuid=session_uuid,
            algorithm_version=algorithm_version,
            items=recommended_items,
            is_simulated=is_simulated,
        )

        return RecommendationResponseSchema(
            request_id=str(request_uuid),
            algorithm_version=algorithm_version,
            is_personalized=is_personalized,
            items=recommended_items,
            total_candidates_after_filter=total_after_filter,
            note=note,
        )

    def eligible_items(
        self,
        db: Session,
        preference: Preference | None,
        latitude: float,
        longitude: float,
        radius_km: float,
    ) -> list[dict]:
        context = self._load_menu_context(
            db, user_lat=latitude, user_lng=longitude, radius_km=radius_km
        )
        return CandidateFilter.filter_candidates(
            menu_items_with_context=context,
            user_lat=latitude,
            user_lng=longitude,
            max_radius_km=radius_km,
            avoided_ingredients=list(preference.avoided_ingredients) if preference else [],
            liked_regions=list(preference.regions) if preference else None,
        )

    def rank_content(
        self,
        db: Session,
        preference: Preference,
        candidates: list[dict],
        radius_km: float,
        top_k: int,
        *,
        cutoff: datetime | None = None,
    ) -> tuple[DiversifiedResult, dict]:
        profile = {
            "regions": list(preference.regions),
            "spice_level": preference.spice_level,
            "liked_ingredients": list(preference.liked_ingredients),
        }
        scored = self._scorer.score_candidates(
            candidates=candidates,
            user_preference=profile,
            feedback_map=self._load_user_feedback_map(db, preference.user_id, cutoff),
            radius_km=radius_km,
        )
        return Diversifier.diversify(scored, top_k=top_k), profile

    @staticmethod
    def _parse_session_uuid(session_id: str) -> UUID:
        try:
            parsed = UUID(session_id)
            if parsed.version != 4:
                raise ValueError("not uuid4")
            return parsed
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="session_id phải là UUID v4 hợp lệ.",
            ) from exc

    @staticmethod
    def _load_menu_context(
        db: Session,
        *,
        user_lat: float | None = None,
        user_lng: float | None = None,
        radius_km: float | None = None,
    ) -> list[dict]:
        """Tải món đang bán tại quán đã duyệt, nhận đơn và đang mở cửa."""
        where_clauses = [
            MenuItem.is_available.is_(True),
            Restaurant.accepting_orders.is_(True),
            Restaurant.status == RestaurantStatus.APPROVED,
        ]
        if user_lat is not None and user_lng is not None and radius_km is not None:
            where_clauses.extend(area_filters(user_lat, user_lng, radius_km))

        stmt = (
            select(MenuItem)
            .join(MenuItem.restaurant)
            .join(MenuItem.canonical_dish)
            .options(
                joinedload(MenuItem.restaurant),
                joinedload(MenuItem.canonical_dish),
                selectinload(MenuItem.ingredient_links).selectinload(MenuItemIngredient.ingredient),
            )
            .where(*where_clauses)
        )
        menu_items = db.scalars(stmt).all()

        context_list: list[dict] = []
        now = restaurant_service.utcnow()
        for mi in menu_items:
            if not restaurant_service.is_open(mi.restaurant, now):
                continue
            actual_ingredients: list[str] = []
            actual_ingredients_incomplete = False
            for link in mi.ingredient_links:
                if (
                    link.ingredient is None
                    or not isinstance(link.ingredient.name, str)
                    or not link.ingredient.name.strip()
                ):
                    actual_ingredients_incomplete = True
                else:
                    actual_ingredients.append(link.ingredient.name)
            # Đặc trưng scoring dùng nguyên liệu thực tế trước, fallback mô tả món chuẩn
            feature_ingredients = actual_ingredients or list(mi.canonical_dish.ingredients)
            context_list.append(
                {
                    "menu_item": mi,
                    "restaurant": mi.restaurant,
                    "canonical_dish": mi.canonical_dish,
                    "actual_ingredients": actual_ingredients,
                    "actual_ingredients_incomplete": actual_ingredients_incomplete,
                    "ingredients": feature_ingredients,
                }
            )
        return context_list

    @staticmethod
    def _load_popularity_counts(db: Session) -> dict[int, tuple[int, int]]:
        """Trả về map {menu_item_id: (order_count, view_count)} từ dữ liệu thật hợp lệ.

        - order_count: tổng số lượng mua từ đơn hàng hoàn tất (COMPLETED) không mô phỏng.
        - view_count: tổng lượt tương tác CLICK / ADD_TO_CART không mô phỏng có menu_item_id.
        """
        order_rows = db.execute(
            select(OrderItem.menu_item_id, func.coalesce(func.sum(OrderItem.quantity), 0))
            .join(Order, OrderItem.order_id == Order.id)
            .where(
                Order.status == OrderStatus.COMPLETED,
                Order.is_simulated.is_(False),
            )
            .group_by(OrderItem.menu_item_id)
        ).all()
        orders_by_item = {int(row[0]): int(row[1]) for row in order_rows}

        click_rows = db.execute(
            select(InteractionEvent.menu_item_id, func.count(InteractionEvent.event_id))
            .where(
                InteractionEvent.menu_item_id.is_not(None),
                InteractionEvent.event_type.in_([EventType.CLICK, EventType.ADD_TO_CART]),
                InteractionEvent.is_simulated.is_(False),
            )
            .group_by(InteractionEvent.menu_item_id)
        ).all()
        clicks_by_item = {int(row[0]): int(row[1]) for row in click_rows}

        all_ids = set(orders_by_item) | set(clicks_by_item)
        return {mid: (orders_by_item.get(mid, 0), clicks_by_item.get(mid, 0)) for mid in all_ids}

    @staticmethod
    def _load_user_feedback_map(
        db: Session, user_id: int, cutoff: datetime | None = None
    ) -> dict[int, float]:
        """Tính điểm feedback trung bình [0, 1] của user theo canonical_dish_id."""
        query = (
            select(MenuItem.canonical_dish_id, func.avg(InteractionEvent.value))
            .join(MenuItem, InteractionEvent.menu_item_id == MenuItem.id)
            .where(
                InteractionEvent.user_id == user_id,
                InteractionEvent.event_type == EventType.FEEDBACK,
                InteractionEvent.value.is_not(None),
            )
            .group_by(MenuItem.canonical_dish_id)
        )
        if cutoff is not None:
            query = query.where(
                InteractionEvent.is_simulated.is_(False),
                InteractionEvent.occurred_at < cutoff,
                InteractionEvent.received_at < cutoff,
            )
        rows = db.execute(query).all()
        return {int(row[0]): float(row[1]) for row in rows if row[1] is not None}

    @staticmethod
    def _flatten_candidates(
        filtered: list[dict],
        popularity_map: dict[int, tuple[int, int]],
    ) -> list[dict]:
        flat: list[dict] = []
        for item in filtered:
            mi: MenuItem = item["menu_item"]
            rest: Restaurant = item["restaurant"]
            canon: CanonicalDish = item["canonical_dish"]
            order_count, view_count = popularity_map.get(mi.id, (0, 0))
            flat.append(
                {
                    "menu_item_id": mi.id,
                    "restaurant_id": rest.id,
                    "restaurant_name": rest.name,
                    "canonical_dish_id": canon.id,
                    "dish_name": mi.name,
                    "price": mi.price,
                    "distance_km": item["distance_km"],
                    "region": canon.region,
                    "spiciness_level": canon.spice_level,
                    "ingredients": item["ingredients"],
                    "order_count": order_count,
                    "view_count": view_count,
                }
            )
        return flat

    @staticmethod
    def _to_schema(
        rank: int,
        cand: ScoredCandidate,
        reasons: list[str],
    ) -> RecommendedItemSchema:
        return RecommendedItemSchema(
            rank=rank,
            menu_item_id=cand.menu_item_id,
            canonical_dish_id=int(cand.canonical_dish_id),
            dish_name=cand.dish_name,
            restaurant_id=cand.restaurant_id,
            restaurant_name=cand.restaurant_name,
            price=int(cand.price),
            distance_km=cand.distance_km,
            score=cand.total_score,
            similarity_score=cand.similarity_score,
            distance_score=cand.distance_score,
            feedback_score=cand.feedback_score,
            reasons=reasons,
        )

    @staticmethod
    def _cold_start_reasons(item: dict, dist_km: float) -> list[str]:
        reasons: list[str] = []
        order_count = int(item.get("order_count", 0) or 0)
        view_count = int(item.get("view_count", 0) or 0)
        if order_count > 0:
            reasons.append("Món ăn đã có lượt mua hoàn tất.")
        elif view_count > 0:
            reasons.append("Món ăn đã có lượt tương tác.")
        else:
            reasons.append("Món ăn phù hợp với phạm vi tìm kiếm của bạn.")
        if dist_km < 0.5:
            reasons.append(f"Rất gần bạn – chỉ cách khoảng {int(dist_km * 1000)} mét.")
        else:
            reasons.append(f"Cách bạn khoảng {dist_km:.1f} km – trong vùng giao hàng.")
        return reasons

    @staticmethod
    def _save_tracking(
        db: Session,
        user_id: int,
        session_uuid: UUID,
        algorithm_version: str,
        items: list[RecommendedItemSchema],
        *,
        is_simulated: bool,
    ) -> UUID:
        if len(items) > MAX_TOP_K:
            raise ValueError(
                f"Recommendation item count ({len(items)}) exceeds MAX_TOP_K ({MAX_TOP_K})."
            )
        seen_menu_item_ids: set[int] = set()
        for expected_rank, item in enumerate(items, start=1):
            if item.rank != expected_rank or not (1 <= item.rank <= MAX_TOP_K):
                raise ValueError(
                    f"Recommendation ranks must be contiguous 1..{len(items)}; "
                    f"got rank={item.rank} at position {expected_rank}."
                )
            if item.menu_item_id in seen_menu_item_ids:
                raise ValueError(
                    f"Duplicate menu_item_id={item.menu_item_id} in recommendation items."
                )
            seen_menu_item_ids.add(item.menu_item_id)

        request_uuid = uuid4()
        now = datetime.now(UTC)
        simulated_items = simulated_menu_ids(db, (item.menu_item_id for item in items))

        rec_request = RecommendationRequest(
            id=request_uuid,
            user_id=user_id,
            session_id=session_uuid,
            algorithm_version=algorithm_version,
            created_at=now,
            # Kế thừa cờ mô phỏng từ tài khoản hoặc danh mục món trả về.
            is_simulated=bool(is_simulated or simulated_items),
        )
        db.add(rec_request)
        db.flush()

        for item in items:
            db.add(
                RecommendationImpression(
                    request_id=request_uuid,
                    menu_item_id=item.menu_item_id,
                    rank=item.rank,
                    displayed_at=None,
                    is_simulated=bool(is_simulated or item.menu_item_id in simulated_items),
                )
            )

        db.commit()
        return request_uuid


recommendation_service = RecommendationService()
