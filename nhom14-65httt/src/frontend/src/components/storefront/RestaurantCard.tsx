import { useState } from "react";
import { BadgeCheck, Clock, MapPin, Star, UtensilsCrossed } from "lucide-react";
import {
  formatPrice,
  formatRating,
  restaurantAvailability,
  restaurantHours,
} from "../../utils/catalog";
import { isDishIllustration } from "../../utils/dishImage";
import {
  coverImage,
  formatDistance,
  lowestPrice,
  restaurantState,
  type FilteredRestaurant,
} from "../../utils/storefront";

export interface RestaurantCardProps {
  entry: FilteredRestaurant;
  onOpen: (entry: FilteredRestaurant) => void;
}

const STATE_BADGE = {
  open: "bg-success text-white",
  paused: "bg-amber-500 text-white",
  closed: "bg-slate-600 text-white",
} as const;

export default function RestaurantCard({ entry, onOpen }: RestaurantCardProps) {
  const { restaurant, distanceKm, menu, menuLoaded, matchedItems } = entry;
  const state = restaurantState(restaurant);
  const cover = coverImage(menu);
  const [imageFailed, setImageFailed] = useState(false);

  const availableCount = menu.filter((item) => item.is_available).length;
  const minPrice = lowestPrice(menu);
  const hasVerified = menu.some((item) => item.ingredients_verified);
  const reviewCount = restaurant.review_count ?? 0;
  const hasRating = restaurant.average_rating != null && reviewCount > 0;

  return (
    <article className="group flex flex-col overflow-hidden rounded-xl border border-gray-200/80 bg-white shadow-sm transition hover:-translate-y-0.5 hover:border-brand/80 hover:shadow-md">
      <button
        type="button"
        onClick={() => onOpen(entry)}
        className="flex flex-1 flex-col text-left"
        aria-label={`Xem thực đơn quán ${restaurant.name}`}
      >
        {/* Ảnh đại diện 16:10 */}
        <div className="relative aspect-[16/10] w-full overflow-hidden bg-brand-soft/60">
          {cover && !imageFailed ? (
            <img
              src={cover}
              alt={`${isDishIllustration(cover) ? "Ảnh minh họa món tại" : "Món ăn tại"} ${restaurant.name}`}
              loading="lazy"
              decoding="async"
              referrerPolicy="no-referrer"
              onError={() => setImageFailed(true)}
              className="h-full w-full object-cover transition duration-300 group-hover:scale-105"
            />
          ) : (
            <div className="flex h-full w-full flex-col items-center justify-center gap-1.5 text-navy/50">
              <UtensilsCrossed className="h-8 w-8" aria-hidden />
              <span className="text-xs font-medium">
                {menuLoaded ? "Chưa có ảnh món" : "Đang cập nhật thực đơn"}
              </span>
            </div>
          )}

          {/* Badge trạng thái thật góc trên trái */}
          <span
            className={`absolute left-3 top-3 rounded-full px-2.5 py-1 text-[11px] font-bold shadow-sm ${STATE_BADGE[state]}`}
          >
            {restaurantAvailability(restaurant)}
          </span>

          {/* Nhãn ảnh minh họa AI khi dùng ảnh đóng gói */}
          {cover && !imageFailed && isDishIllustration(cover) && (
            <span className="absolute bottom-2 right-2 rounded-md bg-black/55 px-2 py-0.5 text-[10px] font-medium text-white backdrop-blur-sm">
              Ảnh minh họa · AI
            </span>
          )}
        </div>

        {/* Nội dung thẻ */}
        <div className="flex flex-1 flex-col justify-between p-4">
          <div>
            <h3 className="line-clamp-2 text-base font-bold leading-snug text-navy group-hover:text-navy-600">
              {restaurant.name}
            </h3>
            <p className="mt-1 line-clamp-1 text-xs text-muted">
              {restaurant.address}
            </p>

            {/* Dòng thông tin nhanh (dữ liệu thật) */}
            <div className="mt-2.5 flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-muted">
              {hasRating ? (
                <span className="inline-flex items-center gap-1 font-semibold text-navy">
                  <Star
                    className="h-3.5 w-3.5 fill-amber-400 text-amber-500"
                    aria-hidden
                  />
                  {formatRating(restaurant.average_rating!)}
                  <span className="font-normal text-muted">
                    ({reviewCount.toLocaleString("vi-VN")})
                  </span>
                </span>
              ) : (
                <span className="inline-flex items-center gap-1 text-muted">
                  <Star className="h-3.5 w-3.5 text-gray-400" aria-hidden />
                  Chưa có đánh giá
                </span>
              )}
              <span className="inline-flex items-center gap-1 font-medium text-ink">
                <MapPin className="h-3.5 w-3.5 text-amber-500" aria-hidden />
                {distanceKm !== null
                  ? formatDistance(distanceKm)
                  : `Giao ${restaurant.delivery_radius_km} km`}
              </span>
              <span className="inline-flex items-center gap-1">
                <Clock className="h-3.5 w-3.5" aria-hidden />
                {restaurantHours(restaurant)}
              </span>
            </div>
          </div>

          {/* Đáy thẻ: giá thấp nhất / món khớp / trạng thái xác minh */}
          <div className="mt-3.5 flex flex-wrap items-center gap-1.5 border-t border-gray-100 pt-3">
            {minPrice !== null ? (
              <span className="rounded-md bg-brand-soft px-2 py-0.5 text-xs font-bold text-navy">
                Từ {formatPrice(minPrice)}
              </span>
            ) : (
              <span className="rounded-md bg-page px-2 py-0.5 text-xs font-medium text-muted">
                {menuLoaded ? "Chưa có món mở bán" : "Xem thực đơn"}
              </span>
            )}

            {availableCount > 0 && (
              <span className="rounded-md bg-page px-2 py-0.5 text-xs font-medium text-muted">
                {availableCount} món
              </span>
            )}

            {hasVerified && (
              <span className="inline-flex items-center gap-1 rounded-md bg-emerald-50 px-2 py-0.5 text-[11px] font-semibold text-emerald-700">
                <BadgeCheck className="h-3 w-3" aria-hidden />
                Đã xác minh NL
              </span>
            )}
          </div>

          {matchedItems.length > 0 && (
            <p className="mt-2 line-clamp-1 text-xs text-navy/80">
              Khớp món:{" "}
              <span className="font-semibold">
                {matchedItems
                  .slice(0, 3)
                  .map((item) => item.name)
                  .join(", ")}
              </span>
            </p>
          )}
        </div>
      </button>
    </article>
  );
}
