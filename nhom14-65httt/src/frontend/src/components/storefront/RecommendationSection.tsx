import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import {
  AlertCircle,
  ArrowRight,
  ChevronLeft,
  ChevronRight,
  MapPin,
  RefreshCw,
  SlidersHorizontal,
  Sparkles,
  Store,
} from "lucide-react";
import { getRecommendations } from "../../api/recommendations";
import { errorMessage } from "../../api/client";
import { useAuth } from "../../hooks/useAuth";
import { useLocation } from "../../hooks/useLocation";
import { useInView } from "../../hooks/useInView";
import { formatPrice } from "../../utils/catalog";
import { formatDistance } from "../../utils/storefront";
import { browserSessionId } from "../../utils/session";
import { useTracking } from "../../hooks/useTracking";
import { useRecommendationImpression } from "../../hooks/useRecommendationImpression";
import FeedbackButtons from "../recommendation/FeedbackButtons";
import type {
  RecommendationResponse,
  RecommendedItem,
} from "../../types/recommendation";
import { useStorefrontUi } from "./storefrontState";
import { useRecommendationScroll } from "./useRecommendationScroll";

export interface RecommendationSectionProps {
  onSelectRestaurantId: (restaurantId: number) => void;
}

/**
 * Khu vực "Gợi ý cho bạn" (Top 5 thật từ POST /api/v1/recommendations/).
 * Chỉ gửi yêu cầu khi tài khoản là khách hàng, đã chọn vị trí và khối thực sự
 * hiển thị trong viewport (tránh ghi impression khi người dùng chưa nhìn thấy).
 */
export default function RecommendationSection({
  onSelectRestaurantId,
}: RecommendationSectionProps) {
  const { user } = useAuth();
  const { location } = useLocation();
  const { openAddress } = useStorefrontUi();
  const { ref, visible } = useInView<HTMLElement>("120px");

  const [state, setState] = useState<{
    data: RecommendationResponse | null;
    loading: boolean;
    error: string | null;
    scope: string;
  }>({ data: null, loading: false, error: null, scope: "" });
  const [attempt, setAttempt] = useState(0);

  const isCustomer = user?.role === "customer";
  const latitude = location?.latitude ?? null;
  const longitude = location?.longitude ?? null;
  const scope = `${user?.id}:${latitude}:${longitude}`;
  const data = state.scope === scope ? state.data : null;
  const { first, last, goTo, rowProps } = useRecommendationScroll(
    data?.request_id,
  );
  const shouldFetch =
    isCustomer && visible && latitude !== null && longitude !== null;

  const reload = useCallback(() => setAttempt((v) => v + 1), []);

  useEffect(() => {
    if (!shouldFetch || latitude === null || longitude === null) {
      setState({ data: null, loading: false, error: null, scope });
      return;
    }
    const controller = new AbortController();
    setState({ data: null, loading: true, error: null, scope });
    void getRecommendations(
      {
        latitude,
        longitude,
        session_id: browserSessionId(),
        radius_km: 5,
        top_k: 5,
      },
      { signal: controller.signal },
    )
      .then((data) => {
        if (!controller.signal.aborted)
          setState({ data, loading: false, error: null, scope });
      })
      .catch((err: unknown) => {
        if (!controller.signal.aborted)
          setState({
            data: null,
            loading: false,
            error: errorMessage(err),
            scope,
          });
      });
    return () => controller.abort();
  }, [shouldFetch, latitude, longitude, user?.id, attempt, scope]);

  return (
    <section
      ref={ref}
      aria-labelledby="vv-rec-heading"
      className="mx-auto max-w-7xl px-4 pt-8 sm:px-6 lg:px-8"
    >
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <span className="inline-flex items-center gap-1.5 text-xs font-bold uppercase tracking-wider text-amber-700">
            <Sparkles className="h-3.5 w-3.5" aria-hidden />
            {data
              ? data.is_personalized
                ? "Cá nhân hóa theo khẩu vị"
                : "Danh sách khám phá · Chưa cá nhân hóa"
              : "Gợi ý thông minh Vị Việt"}
          </span>
          <h2
            id="vv-rec-heading"
            className="mt-1 text-xl font-extrabold text-navy sm:text-2xl"
          >
            Gợi ý cho bạn
          </h2>
        </div>

        {isCustomer && (
          <Link
            to="/onboarding/taste"
            className="inline-flex items-center gap-1.5 rounded-full border border-gray-200 bg-white px-3.5 py-1.5 text-xs font-semibold text-navy shadow-sm transition hover:border-brand hover:bg-brand-soft"
          >
            <SlidersHorizontal className="h-3.5 w-3.5" aria-hidden />
            Chỉnh khẩu vị 5 câu
          </Link>
        )}
        {isCustomer && (
          <Link
            to="/evaluation"
            className="inline-flex min-h-12 items-center gap-2 text-sm font-semibold text-navy underline underline-offset-4"
          >
            Đánh giá gợi ý <ArrowRight className="h-4 w-4" aria-hidden />
          </Link>
        )}
        {isCustomer && location && data && (
          <div className="flex w-full items-center justify-between gap-3 lg:w-auto">
            <button
              type="button"
              onClick={reload}
              className="min-h-12 rounded-full border border-gray-300 px-4 text-xs font-semibold text-navy hover:bg-brand-soft"
            >
              Tải lại gợi ý
            </button>
            {last > 0 && (
              <div className="flex items-center gap-2">
                <span
                  aria-live="polite"
                  className="text-xs font-semibold tabular-nums text-navy"
                >
                  {first + 1}
                  {last + 1 < data.items.length &&
                    `–${first + data.items.length - last}`}{" "}
                  / {data.items.length}
                </span>
                <button
                  type="button"
                  aria-controls="vv-rec-list"
                  aria-label="Xem gợi ý trước"
                  disabled={first === 0}
                  onClick={() => goTo(first - 1)}
                  className="vv-rec-arrow"
                >
                  <ChevronLeft size={21} aria-hidden />
                </button>
                <button
                  type="button"
                  aria-controls="vv-rec-list"
                  aria-label="Xem gợi ý tiếp theo"
                  disabled={first === last}
                  onClick={() => goTo(first + 1)}
                  className="vv-rec-arrow"
                >
                  <ChevronRight size={21} aria-hidden />
                </button>
              </div>
            )}
          </div>
        )}
      </div>

      {/* Trạng thái 1: Chưa đăng nhập hoặc không phải khách hàng */}
      {!isCustomer && (
        <div className="mt-4 flex flex-col items-start justify-between gap-4 rounded-2xl border border-amber-200/90 bg-gradient-to-r from-brand-soft via-white to-white p-5 shadow-sm sm:flex-row sm:items-center sm:p-6">
          <div className="space-y-1">
            <p className="font-bold text-navy">
              {user
                ? "Gợi ý cá nhân hóa dành cho tài khoản khách hàng."
                : "Đăng nhập để nhận Top 5 món Việt phù hợp khẩu vị của bạn"}
            </p>
            <p className="text-sm text-muted">
              Mỗi gợi ý đều lọc cứng theo món còn bán, quán đang nhận đơn, phạm
              vi giao 5 km và hiển thị lý do dựa trên dữ liệu thực tế.
            </p>
          </div>
          {!user && (
            <div className="flex shrink-0 flex-wrap gap-2">
              <Link
                to="/login"
                className="inline-flex items-center gap-1.5 rounded-full bg-brand px-5 py-2.5 text-sm font-bold text-navy shadow-sm transition hover:bg-brand-dark"
              >
                Đăng nhập
                <ArrowRight className="h-4 w-4" aria-hidden />
              </Link>
              <Link
                to="/register"
                className="inline-flex items-center rounded-full border border-navy/20 bg-white px-4 py-2.5 text-sm font-semibold text-navy transition hover:bg-page"
              >
                Tạo tài khoản
              </Link>
            </div>
          )}
        </div>
      )}

      {/* Trạng thái 2: Khách hàng nhưng chưa chọn vị trí */}
      {isCustomer && !location && (
        <div className="mt-4 flex flex-col items-start justify-between gap-4 rounded-2xl border border-gray-200 bg-white p-5 shadow-sm sm:flex-row sm:items-center sm:p-6">
          <div className="space-y-1">
            <p className="font-bold text-navy">
              Chọn vị trí để xem Top 5 món gần bạn
            </p>
            <p className="text-sm text-muted">
              Hệ thống cần tọa độ để lọc quán nằm trong phạm vi giao 5 km và
              tính khoảng cách chính xác.
            </p>
          </div>
          <button
            type="button"
            onClick={openAddress}
            className="inline-flex shrink-0 items-center gap-2 rounded-full bg-brand px-5 py-2.5 text-sm font-bold text-navy shadow-sm transition hover:bg-brand-dark"
          >
            <MapPin className="h-4 w-4" aria-hidden />
            Chọn vị trí ngay
          </button>
        </div>
      )}

      {/* Trạng thái 3: Đang tải */}
      {isCustomer && location && state.loading && (
        <div
          className="vv-rec-row mt-4 overflow-hidden"
          aria-busy="true"
          aria-label="Đang tải gợi ý món ăn"
        >
          {[1, 2, 3].map((slot) => (
            <div
              key={slot}
              className="h-48 animate-pulse rounded-xl border border-gray-200 bg-white p-4"
            >
              <div className="h-5 w-16 rounded-full bg-gray-200" />
              <div className="mt-3 h-5 w-4/5 rounded bg-gray-200" />
              <div className="mt-2 h-4 w-3/5 rounded bg-gray-100" />
              <div className="mt-6 h-8 w-28 rounded-full bg-gray-100" />
            </div>
          ))}
        </div>
      )}

      {/* Trạng thái 4: Lỗi tải gợi ý */}
      {isCustomer && location && !state.loading && state.error && (
        <div
          role="alert"
          className="mt-4 flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-red-200 bg-red-50 px-5 py-4 text-sm text-red-800"
        >
          <span className="inline-flex items-center gap-2 font-medium">
            <AlertCircle className="h-4 w-4 shrink-0" aria-hidden />
            {state.error}
          </span>
          <button
            type="button"
            onClick={reload}
            className="inline-flex items-center gap-1.5 rounded-full bg-white px-3.5 py-1.5 text-xs font-bold text-navy shadow-sm transition hover:bg-gray-50"
          >
            <RefreshCw className="h-3.5 w-3.5" aria-hidden />
            Thử lại
          </button>
        </div>
      )}

      {/* Trạng thái 5: Có phản hồi từ backend */}
      {isCustomer && location && !state.loading && data && (
        <div className="mt-4 space-y-3">
          {data.note && (
            <div
              role="status"
              className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-amber-200 bg-brand-soft/80 px-4 py-3 text-xs text-navy sm:text-sm"
            >
              <span>{data.note}</span>
              {!data.is_personalized && (
                <Link
                  to="/onboarding/taste"
                  className="font-bold underline hover:text-navy-600"
                >
                  Khai báo khẩu vị ngay
                </Link>
              )}
            </div>
          )}

          {data.items.length === 0 ? (
            <div className="rounded-2xl border border-gray-200 bg-white p-6 text-center shadow-sm">
              <p className="font-semibold text-navy">
                Chưa tìm thấy món phù hợp quanh {location.label}.
              </p>
              <p className="mt-1 text-sm text-muted">
                Hệ thống không tự nới điều kiện lọc nguyên liệu hoặc phạm vi
                giao. Bạn có thể đổi vị trí hoặc điều chỉnh khẩu vị.
              </p>
            </div>
          ) : (
            <div
              key={data.request_id}
              {...rowProps}
              id="vv-rec-list"
              role="group"
              aria-label="Danh sách món gợi ý"
              tabIndex={last > 0 ? 0 : undefined}
              onDragStart={(event) => {
                if (last > 0) event.preventDefault();
              }}
              className="vv-rec-row vv-no-scrollbar overflow-x-auto overscroll-x-contain rounded-xl"
            >
              {data.items.map((item) => (
                <RecommendationCard
                  key={`${data.request_id}-${item.menu_item_id}`}
                  requestId={data.request_id}
                  item={item}
                  onOpenRestaurant={() =>
                    onSelectRestaurantId(item.restaurant_id)
                  }
                />
              ))}
            </div>
          )}
        </div>
      )}
    </section>
  );
}

function RecommendationCard({
  item,
  requestId,
  onOpenRestaurant,
}: {
  item: RecommendedItem;
  requestId: string;
  onOpenRestaurant: () => void;
}) {
  const tracking = useTracking();
  const ref = useRecommendationImpression(requestId, item.menu_item_id);
  return (
    <article
      ref={ref}
      data-recommendation-id={item.menu_item_id}
      className="flex min-w-0 snap-start flex-col justify-between rounded-xl border border-gray-200/80 bg-white p-4 shadow-sm transition hover:-translate-y-0.5 hover:border-brand hover:shadow-md"
    >
      <div>
        <div className="flex items-center justify-between gap-2">
          <span className="inline-flex items-center rounded-full bg-brand px-2.5 py-0.5 text-xs font-extrabold text-navy">
            Top #{item.rank}
          </span>
          <span className="inline-flex items-center gap-1 text-xs font-semibold text-muted">
            <MapPin className="h-3.5 w-3.5 text-navy/70" aria-hidden />
            {formatDistance(item.distance_km)}
          </span>
        </div>

        <h3 className="mt-2.5 line-clamp-1 text-base font-bold text-navy">
          <Link
            to={`/menu-items/${item.menu_item_id}`}
            onClick={() => tracking?.click(requestId, item.menu_item_id)}
            onAuxClick={(event) => {
              if (event.button === 1)
                tracking?.click(requestId, item.menu_item_id);
            }}
            className="hover:underline"
          >
            {item.dish_name}
          </Link>
        </h3>

        <p className="mt-1 flex items-center gap-1.5 text-xs text-muted">
          <Store className="h-3.5 w-3.5 shrink-0" aria-hidden />
          <span className="truncate">{item.restaurant_name}</span>
        </p>

        {item.reasons.length > 0 && (
          <ul className="mt-3 flex flex-wrap gap-1.5">
            {item.reasons.slice(0, 2).map((reason) => (
              <li
                key={reason}
                className="rounded-lg bg-page px-2.5 py-1 text-[11px] font-medium text-ink"
              >
                {reason}
              </li>
            ))}
          </ul>
        )}
      </div>

      <div className="mt-4 flex items-center justify-between gap-2 border-t border-gray-100 pt-3">
        <span className="text-base font-extrabold text-navy">
          {formatPrice(item.price)}
        </span>
        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={() => {
              tracking?.click(requestId, item.menu_item_id);
              onOpenRestaurant();
            }}
            className="rounded-full bg-brand px-3.5 py-1.5 text-xs font-bold text-navy transition hover:bg-brand-dark"
          >
            Xem thực đơn
          </button>
        </div>
      </div>
      <FeedbackButtons requestId={requestId} menuItemId={item.menu_item_id} />
    </article>
  );
}
