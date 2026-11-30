"""Candidate filter module for Vi Viet AI recommendation engine."""

import math
from typing import List, Optional, Set, Dict, Any


def haversine_distance(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Tinh khoang cach giua hai toa do GPS theo cong thuc Haversine (km)."""
    R = 6371.0  # Ban kinh trai dat (km)
    d_lat = math.radians(lat2 - lat1)
    d_lon = math.radians(lon2 - lon1)
    a = (
        math.sin(d_lat / 2.0) ** 2
        + math.cos(math.radians(lat1))
        * math.cos(math.radians(lat2))
        * math.sin(d_lon / 2.0) ** 2
    )
    c = 2.0 * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))
    return R * c


class CandidateFilter:
    """Bo loc cung ung vien truoc khi dua vao cham diem AI.
    
    Quy tac loc bat buoc theo de cuong:
    1. Mon phai dang con ban tai quan (MenuItem.is_available == True).
    2. Quan phai dang mo cua nhan don (Restaurant.is_accepting_orders == True).
    3. Quan phai da duoc admin duyet (Restaurant.status == 'approved').
    4. Khoang cach tu khach toi quan phai nam trong pham vi giao hang cua quan va <= ban kinh yeu cau.
    5. LOAI BO TUYET DOI mon co chua nguyen lieu ma khach khai bao tranh (di ung / an kieng).
    """

    @staticmethod
    def filter_candidates(
        menu_items_with_context: List[Dict[str, Any]],
        user_lat: float,
        user_lng: float,
        max_radius_km: float = 5.0,
        avoided_ingredients: Optional[List[str]] = None,
        liked_regions: Optional[List[str]] = None,
    ) -> List[Dict[str, Any]]:
        """Loc danh sach cac mon hop le.
        
        Moi phan tu trong menu_items_with_context chua:
        - menu_item: MenuItem object hoac dict
        - canonical_dish: CanonicalDish object hoac dict
        - restaurant: Restaurant object hoac dict
        - ingredients: List[str] (danh sach ma hoac ten nguyen lieu thuc te)
        """
        filtered: List[Dict[str, Any]] = []
        avoid_set: Set[str] = {ing.lower().strip() for ing in (avoided_ingredients or [])}

        for item in menu_items_with_context:
            menu_item = item["menu_item"]
            restaurant = item["restaurant"]
            canonical = item.get("canonical_dish")
            ingredients = item.get("ingredients") or []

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
            r_lat = getattr(restaurant, "latitude", None) or (restaurant.get("latitude") if isinstance(restaurant, dict) else 0.0)
            r_lng = getattr(restaurant, "longitude", None) or (restaurant.get("longitude") if isinstance(restaurant, dict) else 0.0)
            dist_km = haversine_distance(user_lat, user_lng, float(r_lat), float(r_lng))

            delivery_radius = getattr(restaurant, "delivery_radius_km", None) or (restaurant.get("delivery_radius_km") if isinstance(restaurant, dict) else 5.0)
            delivery_radius = float(delivery_radius)

            # Phai nho hon hoac bang pham vi giao cua quan va ban kinh tim kiem
            if dist_km > delivery_radius or dist_km > max_radius_km:
                continue

            # 4. Loc an toan nguyen lieu (Dị ứng & Kiêng)
            # Khong bao gio suy doan an toan tu ten mon. Neu co nguyen lieu trung voi avoid_set thi loai ngay
            has_avoided = False
            for ing in ingredients:
                ing_str = ing.lower().strip() if isinstance(ing, str) else getattr(ing, "name", "").lower()
                if ing_str in avoid_set or any(av in ing_str for av in avoid_set):
                    has_avoided = True
                    break
            
            # Kiem tra ca allergens cua canonical neu co
            if not has_avoided and canonical:
                canon_allergens = getattr(canonical, "allergens", None) or (canonical.get("allergens") if isinstance(canonical, dict) else [])
                for allg in canon_allergens:
                    if allg.lower() in avoid_set:
                        has_avoided = True
                        break

            if has_avoided:
                continue

            # Hop le -> Luu thong tin de tiep tuc cham diem
            candidate_record = dict(item)
            candidate_record["distance_km"] = round(dist_km, 2)
            filtered.append(candidate_record)

        return filtered
