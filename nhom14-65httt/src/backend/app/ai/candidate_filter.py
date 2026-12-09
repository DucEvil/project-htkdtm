"""Candidate filter module for Vi Viet AI recommendation engine."""

from __future__ import annotations

import math
import unicodedata
from collections.abc import Iterable
from typing import Any


def haversine_distance(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Tinh khoang cach giua hai toa do GPS theo cong thuc Haversine (km)."""
    earth_radius_km = 6371.0
    d_lat = math.radians(lat2 - lat1)
    d_lon = math.radians(lon2 - lon1)
    a = (
        math.sin(d_lat / 2.0) ** 2
        + math.cos(math.radians(lat1)) * math.cos(math.radians(lat2)) * math.sin(d_lon / 2.0) ** 2
    )
    c = 2.0 * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))
    return earth_radius_km * c


def _normalize_ingredient_name(value: object) -> str | None:
    """Chuẩn hóa tên nguyên liệu (Unicode NFC, bỏ khoảng trắng biên, casefold)."""
    if not isinstance(value, str):
        return None
    cleaned = unicodedata.normalize("NFC", value).strip().casefold()
    return cleaned or None


def _normalize_avoided_ingredients(avoided_ingredients: Iterable[object] | None) -> set[str]:
    """Chuẩn hóa danh sách nguyên liệu cần tránh; fail closed nếu input malformed."""
    if avoided_ingredients is None:
        return set()
    if isinstance(avoided_ingredients, (str, bytes)):
        raise ValueError("avoided_ingredients must be an iterable of non-empty strings.")
    raw_items = list(avoided_ingredients)
    if not raw_items:
        return set()
    avoid_set: set[str] = set()
    for raw in raw_items:
        normalized = _normalize_ingredient_name(raw)
        if normalized is None:
            raise ValueError("avoided_ingredients contains an empty or non-string entry.")
        avoid_set.add(normalized)
    return avoid_set


def _is_ingredients_verified(menu_item: object) -> bool:
    """Chỉ chấp nhận Boolean True nghiêm ngặt cho cờ ingredients_verified."""
    raw = (
        menu_item.get("ingredients_verified")
        if isinstance(menu_item, dict)
        else getattr(menu_item, "ingredients_verified", None)
    )
    return raw is True


def _extract_actual_ingredients(item: dict[str, Any]) -> list[str] | None:
    """Trích xuất danh sách nguyên liệu thực tế đã chuẩn hóa; trả None nếu thiếu hoặc lỗi."""
    if item.get("actual_ingredients_incomplete") is True:
        return None
    if "actual_ingredients" not in item:
        return None
    raw_actual = item["actual_ingredients"]
    if raw_actual is None or isinstance(raw_actual, (str, bytes)):
        return None
    if not isinstance(raw_actual, Iterable):
        return None

    normalized_list: list[str] = []
    for ing in raw_actual:
        raw_name = ing if isinstance(ing, str) else getattr(ing, "name", None)
        normalized = _normalize_ingredient_name(raw_name)
        if normalized is None:
            return None
        normalized_list.append(normalized)
    return normalized_list or None


def _matches_avoided(normalized_name: str, avoid_set: set[str]) -> bool:
    return normalized_name in avoid_set or any(av in normalized_name for av in avoid_set)


class CandidateFilter:
    """Bo loc cung ung vien truoc khi dua vao cham diem AI.

    Quy tac loc bat buoc theo de cuong:
    1. Mon phai dang con ban tai quan (MenuItem.is_available == True).
    2. Quan phai dang mo cua nhan don (Restaurant.accepting_orders == True).
    3. Quan phai da duoc admin duyet (Restaurant.status == 'approved').
    4. Khoang cach tu khach toi quan phai nam trong pham vi giao cua quan va <= ban kinh yeu cau.
    5. Khi khach khai bao nguyen lieu can tranh: chi giu mon da duoc quan khai bao
       ingredients_verified=True, co danh sach actual_ingredients day du va khong khop avoid_set.
    """

    @staticmethod
    def filter_candidates(
        menu_items_with_context: list[dict[str, Any]],
        user_lat: float,
        user_lng: float,
        max_radius_km: float = 5.0,
        avoided_ingredients: Iterable[object] | None = None,
        liked_regions: list[str] | None = None,
    ) -> list[dict[str, Any]]:
        """Loc danh sach cac mon hop le.

        Moi phan tu trong menu_items_with_context chua:
        - menu_item: MenuItem object hoac dict
        - canonical_dish: CanonicalDish object hoac dict
        - restaurant: Restaurant object hoac dict
        - actual_ingredients: list[str] nguyen lieu thuc te tai quan (khong fallback canonical)
        - ingredients: list[str] dac trung nguyen lieu phuc vu scoring
        """
        filtered: list[dict[str, Any]] = []
        avoid_set = _normalize_avoided_ingredients(avoided_ingredients)

        for item in menu_items_with_context:
            menu_item = item["menu_item"]
            restaurant = item["restaurant"]
            canonical = item.get("canonical_dish")

            # 1. Kiem tra tinh kha dung cua mon
            is_available = getattr(menu_item, "is_available", None)
            if is_available is None and isinstance(menu_item, dict):
                is_available = menu_item.get("is_available", True)
            if not is_available:
                continue

            # 2. Kiem tra quan co nhan don va da duyet chua
            accepting = getattr(restaurant, "accepting_orders", None)
            if accepting is None:
                accepting = getattr(restaurant, "is_accepting_orders", None)
            if accepting is None and isinstance(restaurant, dict):
                accepting = restaurant.get(
                    "accepting_orders", restaurant.get("is_accepting_orders", True)
                )
            if not accepting:
                continue

            status = getattr(restaurant, "status", None)
            if status is None and isinstance(restaurant, dict):
                status = restaurant.get("status", "approved")
            if status != "approved":
                continue

            # 3. Kiem tra khoang cach dia ly (Haversine)
            r_lat = getattr(restaurant, "latitude", None) or (
                restaurant.get("latitude") if isinstance(restaurant, dict) else 0.0
            )
            r_lng = getattr(restaurant, "longitude", None) or (
                restaurant.get("longitude") if isinstance(restaurant, dict) else 0.0
            )
            dist_km = haversine_distance(user_lat, user_lng, float(r_lat), float(r_lng))

            delivery_radius = getattr(restaurant, "delivery_radius_km", None) or (
                restaurant.get("delivery_radius_km") if isinstance(restaurant, dict) else 5.0
            )
            delivery_radius = float(delivery_radius)

            # Phai nho hon hoac bang pham vi giao cua quan va ban kinh tim kiem
            if dist_km > delivery_radius or dist_km > max_radius_km:
                continue

            # 4. Loc nguyen lieu can tranh (fail-closed khi user co yeu cau tranh)
            if avoid_set:
                if not _is_ingredients_verified(menu_item):
                    continue
                actual_names = _extract_actual_ingredients(item)
                if actual_names is None:
                    continue
                if any(_matches_avoided(ing_name, avoid_set) for ing_name in actual_names):
                    continue

                # Ho tro metadata allergens tuy chon trong bo danh gia synthetic (benchmark)
                if canonical is not None:
                    raw_allergens = (
                        canonical.get("allergens")
                        if isinstance(canonical, dict)
                        else getattr(canonical, "allergens", None)
                    )
                    if (
                        raw_allergens is not None
                        and not isinstance(raw_allergens, (str, bytes))
                        and isinstance(raw_allergens, Iterable)
                    ):
                        has_allergen = False
                        for raw_allg in raw_allergens:
                            norm_allg = _normalize_ingredient_name(raw_allg)
                            if norm_allg is not None and _matches_avoided(norm_allg, avoid_set):
                                has_allergen = True
                                break
                        if has_allergen:
                            continue

            # Hop le -> Luu thong tin de tiep tuc cham diem
            candidate_record = dict(item)
            candidate_record["distance_km"] = round(dist_km, 2)
            filtered.append(candidate_record)

        return filtered
