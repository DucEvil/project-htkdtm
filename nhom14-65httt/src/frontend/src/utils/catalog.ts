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
      : restaurant.can_receive_orders
        ? "Đang nhận đơn"
        : "Hiện chưa thể nhận đơn";
}

export function restaurantHours(
  restaurant: RestaurantPublic,
  separator = " – ",
) {
  const shifts =
    !restaurant.accepting_orders && restaurant.reference
      ? restaurant.reference.hours
      : [`${restaurant.opens_at}-${restaurant.closes_at}`];
  return shifts
    .map((shift) => {
      const [start, end] = shift.split("-");
      if (start === end) return "Cả ngày";
      return `${start}${separator}${end}${start > end ? " (qua đêm)" : ""}`;
    })
    .join(" · ");
}
export function routeEntityId(value: string | undefined): number | null {
  if (!value || !/^[1-9]\d*$/.test(value)) return null;
  const id = Number(value);
  return Number.isSafeInteger(id) && id <= 2147483647 ? id : null;
}
