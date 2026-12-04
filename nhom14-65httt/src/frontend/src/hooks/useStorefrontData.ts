import { useCallback } from "react";
import { listRestaurants } from "../api/restaurants";
import { searchRestaurants } from "../api/search";
import { getRestaurantMenu } from "../api/menu";
import { usePublicData } from "./usePublicData";
import type { SearchLocation } from "../utils/locationValidation";
import type { StoreRestaurant } from "../utils/storefront";

/** Bản mẫu khoảng 20 quán; giới hạn để tránh gửi quá nhiều yêu cầu thực đơn. */
const MAX_RESTAURANTS = 40;
const SEARCH_RADIUS_KM = 5;

/**
 * Có vị trí: lấy quán phục vụ được trong bán kính 5 km (kèm khoảng cách).
 * Chưa có vị trí: lấy danh sách quán công khai, không hiển thị khoảng cách.
 * Thực đơn từng quán được tải song song; quán lỗi thực đơn vẫn hiển thị.
 */
export function useStorefrontData(location: SearchLocation | null) {
  const latitude = location?.latitude ?? null;
  const longitude = location?.longitude ?? null;
  const loader = useCallback(
    async (signal: AbortSignal): Promise<StoreRestaurant[]> => {
      const restaurants =
        latitude !== null && longitude !== null
          ? (
              await searchRestaurants(
                {
                  lat: latitude,
                  lng: longitude,
                  radius: SEARCH_RADIUS_KM,
                  limit: MAX_RESTAURANTS,
                },
                { signal },
              )
            ).items.map(({ distance_km, ...restaurant }) => ({
              restaurant,
              distanceKm: distance_km,
            }))
          : (
              await listRestaurants({ limit: MAX_RESTAURANTS }, { signal })
            ).items.map((restaurant) => ({ restaurant, distanceKm: null }));
      const menus = await Promise.allSettled(
        restaurants.map(({ restaurant }) =>
          getRestaurantMenu(restaurant.id, { limit: 100 }, { signal }),
        ),
      );
      return restaurants.map((entry, index) => {
        const result = menus[index];
        return {
          ...entry,
          menu: result.status === "fulfilled" ? result.value : [],
          menuLoaded: result.status === "fulfilled",
        };
      });
    },
    [latitude, longitude],
  );
  return usePublicData(loader);
}
