import { useCallback, useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import {
  AlertCircle,
  BadgeCheck,
  Clock,
  ExternalLink,
  Flame,
  MapPin,
  Minus,
  Plus,
  RefreshCw,
  Search,
  ShoppingBag,
  Star,
  UtensilsCrossed,
  X,
} from "lucide-react";
import ModalDialog from "./ModalDialog";
import { getRestaurant } from "../../api/restaurants";
import { getRestaurantMenu } from "../../api/menu";
import { errorMessage } from "../../api/client";
import { useAuth } from "../../hooks/useAuth";
import { useCart } from "../../hooks/useCart";
import {
  formatPrice,
  formatRating,
  restaurantAvailability,
  restaurantHours,
} from "../../utils/catalog";
import { dishImageUrl, isDishIllustration } from "../../utils/dishImage";
import {
  formatDistance,
  itemMatchesQuery,
  restaurantState,
  type StoreRestaurant,
} from "../../utils/storefront";
import type { MenuItemPublic } from "../../types/menu";
import type { RestaurantPublic } from "../../types/restaurant";
import { useStorefrontUi } from "./storefrontState";

export interface RestaurantModalProps {
  restaurantId: number;
  initial?: StoreRestaurant | null;
  onClose: () => void;
}

const STATE_PILL = {
  open: "bg-emerald-50 text-emerald-700 border-emerald-200",
  paused: "bg-amber-50 text-amber-800 border-amber-200",
  closed: "bg-slate-100 text-slate-700 border-slate-200",
} as const;

const SPICE_LABELS = ["Không cay", "Cay nhẹ", "Cay vừa", "Rất cay"];

export default function RestaurantModal({
  restaurantId,
  initial,
  onClose,
}: RestaurantModalProps) {
  const { user } = useAuth();
  const cart = useCart();
  const { openCart } = useStorefrontUi();

  const [restaurant, setRestaurant] = useState<RestaurantPublic | null>(
    initial?.restaurant ?? null,
  );
  const [menu, setMenu] = useState<MenuItemPublic[]>(initial?.menu ?? []);
  const [loading, setLoading] = useState(!initial?.menuLoaded);
  const [error, setError] = useState<string | null>(null);
  const [attempt, setAttempt] = useState(0);
  const [dishQuery, setDishQuery] = useState("");

  const needsFetch = !initial || !initial.menuLoaded || attempt > 0;
  const retry = useCallback(() => setAttempt((v) => v + 1), []);

  useEffect(() => {
    if (!needsFetch) return;
    const controller = new AbortController();
    setLoading(true);
    setError(null);
    const loadRestaurant = restaurant
      ? Promise.resolve(restaurant)
      : getRestaurant(restaurantId, { signal: controller.signal });
    void Promise.all([
      loadRestaurant,
      getRestaurantMenu(
        restaurantId,
        { limit: 100 },
        { signal: controller.signal },
      ),
    ])
      .then(([loadedRestaurant, loadedMenu]) => {
        if (controller.signal.aborted) return;
        setRestaurant(loadedRestaurant);
        setMenu(loadedMenu);
        setLoading(false);
      })
      .catch((err: unknown) => {
        if (controller.signal.aborted) return;
        setError(errorMessage(err));
        setLoading(false);
      });
    return () => controller.abort();
  }, [needsFetch, restaurantId, attempt]); // eslint-disable-line react-hooks/exhaustive-deps

  const filteredMenu = useMemo(() => {
    const ordered = [
      ...menu.filter((item) => item.is_available),
      ...menu.filter((item) => !item.is_available),
    ];
    return dishQuery.trim()
      ? ordered.filter((item) => itemMatchesQuery(item, dishQuery))
      : ordered;
  }, [menu, dishQuery]);

  const canOrderRole = !user || user.role === "customer";
  const sameRestaurantInCart =
    cart.items.length > 0 && cart.items[0].restaurant_id === restaurantId;

  const quantityInCart = (menuItemId: number) =>
    cart.items.find((item) => item.menu_item_id === menuItemId)?.quantity ?? 0;

  return (
    <ModalDialog
      onClose={onClose}
      labelledBy="vv-restaurant-modal-title"
      className="vv-pop fixed inset-0 m-auto flex max-h-[90vh] w-[calc(100%-1.5rem)] max-w-3xl flex-col overflow-hidden rounded-2xl bg-white p-0 shadow-2xl"
    >
      {/* Header modal */}
      <div className="flex items-start justify-between gap-4 border-b border-gray-100 px-5 py-4 sm:px-6">
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-2">
            {restaurant && (
              <span
                className={`rounded-full border px-2.5 py-0.5 text-xs font-bold ${STATE_PILL[restaurantState(restaurant)]}`}
              >
                {restaurantAvailability(restaurant)}
              </span>
            )}
            {initial?.distanceKm != null && (
              <span className="inline-flex items-center gap-1 rounded-full bg-brand-soft px-2.5 py-0.5 text-xs font-bold text-navy">
                <MapPin className="h-3 w-3" aria-hidden />
                {formatDistance(initial.distanceKm)}
              </span>
            )}
            {restaurant &&
              (restaurant.average_rating != null &&
              (restaurant.review_count ?? 0) > 0 ? (
                <span className="inline-flex items-center gap-1 rounded-full bg-amber-50 px-2.5 py-0.5 text-xs font-bold text-navy">
                  <Star
                    className="h-3 w-3 fill-amber-400 text-amber-500"
                    aria-hidden
                  />
                  {formatRating(restaurant.average_rating)}/5
                  <span className="font-medium text-muted">
                    ({(restaurant.review_count ?? 0).toLocaleString("vi-VN")}{" "}
                    đánh giá)
                  </span>
                </span>
              ) : (
                <span className="inline-flex items-center gap-1 rounded-full bg-page px-2.5 py-0.5 text-xs font-medium text-muted">
                  <Star className="h-3 w-3 text-gray-400" aria-hidden />
                  Chưa có đánh giá
                </span>
              ))}
          </div>

          <h2
            id="vv-restaurant-modal-title"
            className="mt-2 truncate text-xl font-extrabold text-navy"
          >
            {restaurant ? restaurant.name : "Thực đơn quán"}
          </h2>

          {restaurant && (
            <div className="mt-1 flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-muted">
              <span className="inline-flex items-center gap-1">
                <MapPin className="h-3.5 w-3.5 shrink-0" aria-hidden />
                {restaurant.address}
              </span>
              <span className="inline-flex items-center gap-1">
                <Clock className="h-3.5 w-3.5 shrink-0" aria-hidden />
                {restaurantHours(restaurant)}
                {` · Giao trong ${restaurant.delivery_radius_km} km`}
              </span>
            </div>
          )}
        </div>

        <div className="flex shrink-0 items-center gap-1.5">
          <Link
            to={`/restaurants/${restaurantId}`}
            onClick={onClose}
            className="hidden items-center gap-1 rounded-full border border-gray-200 px-3 py-1.5 text-xs font-semibold text-navy transition hover:border-brand hover:bg-brand-soft sm:inline-flex"
          >
            Trang quán
            <ExternalLink className="h-3.5 w-3.5" aria-hidden />
          </Link>
          <button
            type="button"
            onClick={onClose}
            autoFocus
            aria-label="Đóng thực đơn quán"
            className="rounded-full p-2 text-muted transition hover:bg-gray-100 hover:text-ink"
          >
            <X className="h-5 w-5" aria-hidden />
          </button>
        </div>
      </div>

      {/* Ô lọc món trong thực đơn (khi quán có từ 5 món trở lên) */}
      {!loading && !error && menu.length >= 5 && (
        <div className="border-b border-gray-100 px-5 py-3 sm:px-6">
          <div className="flex items-center rounded-full border border-gray-200 bg-page px-3.5 py-2 focus-within:border-navy focus-within:bg-white">
            <Search className="mr-2 h-4 w-4 text-muted" aria-hidden />
            <label htmlFor="vv-modal-dish-search" className="sr-only">
              Tìm món trong thực đơn quán
            </label>
            <input
              id="vv-modal-dish-search"
              type="search"
              value={dishQuery}
              onChange={(event) => setDishQuery(event.target.value)}
              placeholder={`Tìm trong ${menu.length} món của quán...`}
              className="w-full text-sm text-ink outline-none"
            />
            {dishQuery && (
              <button
                type="button"
                onClick={() => setDishQuery("")}
                aria-label="Xóa tìm món trong quán"
                className="ml-1 rounded-full p-1 text-muted hover:bg-gray-200"
              >
                <X className="h-3.5 w-3.5" aria-hidden />
              </button>
            )}
          </div>
        </div>
      )}

      {/* Danh sách món */}
      <div className="flex-1 overflow-y-auto px-5 py-4 sm:px-6">
        {loading ? (
          <div className="space-y-3" aria-busy="true">
            {[1, 2, 3, 4].map((slot) => (
              <div
                key={slot}
                className="flex animate-pulse gap-3 rounded-xl border border-gray-100 p-3"
              >
                <div className="h-20 w-20 shrink-0 rounded-xl bg-gray-200" />
                <div className="flex-1 space-y-2 py-1">
                  <div className="h-4 w-1/2 rounded bg-gray-200" />
                  <div className="h-3 w-3/4 rounded bg-gray-100" />
                  <div className="h-4 w-24 rounded bg-gray-200" />
                </div>
              </div>
            ))}
          </div>
        ) : error ? (
          <div
            role="alert"
            className="flex flex-col items-center gap-3 py-10 text-center"
          >
            <AlertCircle className="h-8 w-8 text-danger" aria-hidden />
            <p className="text-sm font-medium text-ink">{error}</p>
            <button
              type="button"
              onClick={retry}
              className="inline-flex items-center gap-1.5 rounded-full bg-brand px-4 py-2 text-xs font-bold text-navy hover:bg-brand-dark"
            >
              <RefreshCw className="h-3.5 w-3.5" aria-hidden />
              Thử lại
            </button>
          </div>
        ) : filteredMenu.length === 0 ? (
          <div className="py-10 text-center">
            <p className="font-semibold text-navy">
              {dishQuery
                ? "Không có món nào khớp từ khóa."
                : "Quán chưa có món trong thực đơn."}
            </p>
            {dishQuery && (
              <button
                type="button"
                onClick={() => setDishQuery("")}
                className="mt-2 text-xs font-bold text-navy underline"
              >
                Xem toàn bộ thực đơn
              </button>
            )}
          </div>
        ) : (
          <ul className="space-y-3">
            {filteredMenu.map((item) => {
              const qty = quantityInCart(item.id);
              const canAdd =
                item.is_available &&
                Boolean(restaurant?.can_receive_orders) &&
                canOrderRole;
              const imgUrl = dishImageUrl(item.image_url);
              const hasTaste = !item.canonical_dish?.labels.includes(
                "Chưa xác minh khẩu vị",
              );
              const spice =
                hasTaste && SPICE_LABELS[item.canonical_dish?.spice_level ?? 0];

              return (
                <li
                  key={item.id}
                  className={`flex gap-3.5 rounded-xl border p-3 transition sm:p-4 ${
                    item.is_available
                      ? "border-gray-200/80 bg-white hover:border-brand/70"
                      : "border-gray-100 bg-page/70 opacity-75"
                  }`}
                >
                  {/* Ảnh món */}
                  <div className="relative h-20 w-20 shrink-0 overflow-hidden rounded-xl bg-brand-soft/60 sm:h-24 sm:w-24">
                    {imgUrl ? (
                      <>
                        <img
                          src={imgUrl}
                          alt={item.name}
                          loading="lazy"
                          decoding="async"
                          referrerPolicy="no-referrer"
                          className="h-full w-full object-cover"
                        />
                        {isDishIllustration(imgUrl) && (
                          <span className="absolute bottom-1 right-1 rounded bg-black/60 px-1 py-0.5 text-[9px] font-medium text-white">
                            AI
                          </span>
                        )}
                      </>
                    ) : (
                      <span className="grid h-full w-full place-items-center text-navy/40">
                        <UtensilsCrossed className="h-6 w-6" aria-hidden />
                      </span>
                    )}
                  </div>

                  {/* Thông tin món */}
                  <div className="flex min-w-0 flex-1 flex-col justify-between gap-2">
                    <div>
                      <div className="flex items-start justify-between gap-2">
                        <Link
                          to={`/menu-items/${item.id}`}
                          onClick={onClose}
                          className="line-clamp-2 text-sm font-bold text-navy hover:underline sm:text-base"
                        >
                          {item.name}
                        </Link>
                        {!item.is_available && (
                          <span className="shrink-0 rounded-full bg-slate-200 px-2 py-0.5 text-[10px] font-bold text-slate-700">
                            Tạm hết
                          </span>
                        )}
                      </div>

                      <div className="mt-1 flex flex-wrap items-center gap-1.5 text-[11px] text-muted">
                        {item.average_rating != null &&
                        (item.review_count ?? 0) > 0 ? (
                          <span className="inline-flex items-center gap-0.5 rounded bg-amber-50 px-1.5 py-0.5 font-semibold text-navy">
                            <Star
                              className="h-3 w-3 fill-amber-400 text-amber-500"
                              aria-hidden
                            />
                            {formatRating(item.average_rating)} (
                            {(item.review_count ?? 0).toLocaleString("vi-VN")})
                          </span>
                        ) : (
                          <span className="inline-flex items-center gap-0.5 rounded bg-page px-1.5 py-0.5 text-muted">
                            <Star
                              className="h-3 w-3 text-gray-400"
                              aria-hidden
                            />
                            Chưa có đánh giá
                          </span>
                        )}
                        {hasTaste && item.canonical_dish?.region && (
                          <span className="rounded bg-page px-1.5 py-0.5 font-medium text-ink">
                            {item.canonical_dish.region}
                          </span>
                        )}
                        {hasTaste && item.canonical_dish?.method && (
                          <span className="rounded bg-page px-1.5 py-0.5">
                            {item.canonical_dish.method}
                          </span>
                        )}
                        {spice && (
                          <span className="inline-flex items-center gap-0.5 rounded bg-page px-1.5 py-0.5">
                            <Flame
                              className="h-3 w-3 text-orange-500"
                              aria-hidden
                            />
                            {spice}
                          </span>
                        )}
                        {item.ingredients_verified ? (
                          <span className="inline-flex items-center gap-0.5 rounded bg-emerald-50 px-1.5 py-0.5 font-medium text-emerald-700">
                            <BadgeCheck className="h-3 w-3" aria-hidden />
                            Đã xác minh nguyên liệu
                          </span>
                        ) : (
                          <span className="rounded bg-amber-50 px-1.5 py-0.5 text-amber-800">
                            Chưa xác minh nguyên liệu
                          </span>
                        )}
                      </div>

                      {item.ingredients.length > 0 && (
                        <p className="mt-1 line-clamp-1 text-xs text-muted">
                          Nguyên liệu:{" "}
                          {item.ingredients.map((i) => i.name).join(", ")}
                        </p>
                      )}
                    </div>

                    {/* Giá + Nút thêm vào giỏ */}
                    <div className="flex items-center justify-between gap-2 pt-1">
                      <span className="text-sm font-extrabold text-navy sm:text-base">
                        {formatPrice(item.price)}
                      </span>

                      {qty > 0 ? (
                        <div className="flex items-center gap-1.5 rounded-full border border-brand bg-brand-soft/60 p-0.5">
                          <button
                            type="button"
                            aria-label={`Giảm số phần ${item.name}`}
                            onClick={() =>
                              qty <= 1
                                ? cart.remove(item.id)
                                : cart.setQuantity(item.id, qty - 1)
                            }
                            className="grid h-7 w-7 place-items-center rounded-full bg-white text-navy shadow-sm transition hover:bg-gray-100"
                          >
                            <Minus className="h-3.5 w-3.5" aria-hidden />
                          </button>
                          <span className="min-w-[20px] text-center text-xs font-bold text-navy">
                            {qty}
                          </span>
                          <button
                            type="button"
                            aria-label={`Thêm 1 phần ${item.name}`}
                            disabled={!canAdd || qty >= 99}
                            onClick={() => cart.setQuantity(item.id, qty + 1)}
                            className="grid h-7 w-7 place-items-center rounded-full bg-brand text-navy shadow-sm transition hover:bg-brand-dark disabled:opacity-40"
                          >
                            <Plus className="h-3.5 w-3.5" aria-hidden />
                          </button>
                        </div>
                      ) : (
                        <button
                          type="button"
                          disabled={!canAdd}
                          aria-label={`Thêm ${item.name} vào giỏ`}
                          onClick={() => {
                            if (!restaurant) return;
                            cart.add(
                              {
                                menu_item_id: item.id,
                                restaurant_id: restaurant.id,
                                restaurant_name: restaurant.name,
                                image_url: item.image_url,
                                name: item.name,
                                price: item.price,
                              },
                              1,
                            );
                          }}
                          className="inline-flex items-center gap-1 rounded-full bg-brand px-3.5 py-1.5 text-xs font-bold text-navy shadow-sm transition hover:bg-brand-dark disabled:bg-gray-200 disabled:text-gray-500"
                        >
                          <Plus className="h-4 w-4" aria-hidden />
                          {!canOrderRole
                            ? "Khách mới đặt"
                            : !item.is_available
                              ? "Hết món"
                              : !restaurant?.can_receive_orders
                                ? "Chưa nhận đơn"
                                : "Thêm"}
                        </button>
                      )}
                    </div>
                  </div>
                </li>
              );
            })}
          </ul>
        )}
      </div>

      {/* Footer modal khi đã có món của quán này trong giỏ */}
      {sameRestaurantInCart && (
        <div className="flex items-center justify-between gap-4 border-t border-gray-200 bg-navy px-5 py-3.5 text-white sm:px-6">
          <div>
            <p className="text-xs text-slate-300">
              Đã chọn {cart.count} phần từ quán này
            </p>
            <p className="text-base font-extrabold text-brand">
              {formatPrice(cart.total)}
            </p>
          </div>
          <button
            type="button"
            onClick={() => {
              onClose();
              openCart();
            }}
            className="inline-flex items-center gap-2 rounded-full bg-brand px-5 py-2.5 text-sm font-bold text-navy shadow-sm transition hover:bg-brand-dark"
          >
            <ShoppingBag className="h-4 w-4" aria-hidden />
            Xem giỏ hàng
          </button>
        </div>
      )}
    </ModalDialog>
  );
}
