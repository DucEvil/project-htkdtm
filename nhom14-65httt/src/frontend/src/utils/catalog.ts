import type { RestaurantPublic } from "../types/restaurant";

const ratingFormat = new Intl.NumberFormat("vi-VN", {
  maximumFractionDigits: 2,
});
export function formatRating(value: number) {
  return ratingFormat.format(value);
}

export const formatPrice = (amount: number) =>
  new Intl.NumberFormat("vi-VN", { style: "currency", currency: "VND" }).format(
    amount,
  );
export function restaurantAvailability(restaurant: RestaurantPublic) {
  return !restaurant.is_open
    ? "Đang đóng cửa"
    : !restaurant.accepting_orders
      ? "Đang tạm ngừng nhận đơn"
      : "Đang nhận đơn";
}
export function routeEntityId(value: string | undefined): number | null {
  if (!value || !/^[1-9]\d*$/.test(value)) return null;
  const id = Number(value);
  return Number.isSafeInteger(id) && id <= 2147483647 ? id : null;
}
