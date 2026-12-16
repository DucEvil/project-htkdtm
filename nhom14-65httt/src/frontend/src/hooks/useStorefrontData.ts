import { useCallback } from "react";
import { listRestaurants } from "../api/restaurants";
import { searchRestaurants } from "../api/search";
import { getRestaurantMenu } from "../api/menu";
import { usePublicData } from "./usePublicData";
import type { Page } from "../types/common";
import type { RestaurantPublic } from "../types/restaurant";
import type { SearchLocation } from "../utils/locationValidation";
import type { StoreRestaurant } from "../utils/storefront";

const PAGE_SIZE = 40;
const MENU_BATCH_SIZE = 8;
const SEARCH_RADIUS_KM = 5;

type RestaurantWithDistance = RestaurantPublic & { distance_km?: number };

async function loadRestaurants(
  latitude: number | null,
  longitude: number | null,
  signal: AbortSignal,
) {
  const restaurants = new Map<number, RestaurantWithDistance>();
  let offset = 0;
  while (true) {
    signal.throwIfAborted();
    const page = { offset, limit: PAGE_SIZE };
    const { items, total }: Page<RestaurantWithDistance> =
      latitude !== null && longitude !== null
        ? await searchRestaurants(
            {
              lat: latitude,
              lng: longitude,
              radius: SEARCH_RADIUS_KM,
              ...page,
            },
            { signal },
          )
        : await listRestaurants(page, { signal });
    const previousSize = restaurants.size;
    for (const item of items) restaurants.set(item.id, item);
    offset += items.length;
    // Dừng nếu máy chủ trả trang rỗng hoặc lặp lại trang trước.
    if (offset >= total || restaurants.size === previousSize) break;
  }
  return [...restaurants.values()];
}

/**
 * Có vị trí: lấy quán phục vụ được trong bán kính 5 km (kèm khoảng cách).
 * Chưa có vị trí: lấy danh sách quán công khai, không hiển thị khoảng cách.
 * Tải thực đơn theo từng đợt để hạn chế số yêu cầu đồng thời.
 */
export function useStorefrontData(location: SearchLocation | null) {
  const latitude = location?.latitude ?? null;
  const longitude = location?.longitude ?? null;
  const loader = useCallback(
    async (signal: AbortSignal): Promise<StoreRestaurant[]> => {
      const restaurants = await loadRestaurants(latitude, longitude, signal);
      const results: StoreRestaurant[] = [];
      for (let i = 0; i < restaurants.length; i += MENU_BATCH_SIZE) {
        signal.throwIfAborted();
        const batch = restaurants.slice(i, i + MENU_BATCH_SIZE);
        const menus = await Promise.allSettled(
          batch.map((restaurant) =>
            getRestaurantMenu(restaurant.id, { limit: 100 }, { signal }),
          ),
        );
        batch.forEach(({ distance_km, ...restaurant }, index) => {
          const result = menus[index];
          results.push({
            restaurant,
            distanceKm: distance_km ?? null,
            menu: result.status === "fulfilled" ? result.value : [],
            menuLoaded: result.status === "fulfilled",
          });
        });
      }
      return results;
    },
    [latitude, longitude],
  );
  return usePublicData(loader);
}
