import { useEffect, useMemo, useRef, useState } from "react";
import { AlertCircle, MapPin, RefreshCw, SearchX } from "lucide-react";
import { errorMessage } from "../api/client";
import { useLocation } from "../hooks/useLocation";
import { useStorefrontData } from "../hooks/useStorefrontData";
import {
  categoryCounts,
  filterRestaurants,
  type CategoryId,
  type FilterId,
  type StoreRestaurant,
} from "../utils/storefront";
import StorefrontShell from "../components/storefront/StorefrontShell";
import HeroCarousel from "../components/storefront/HeroCarousel";
import CategoryList from "../components/storefront/CategoryList";
import FilterChips from "../components/storefront/FilterChips";
import RecommendationSection from "../components/storefront/RecommendationSection";
import RestaurantCard from "../components/storefront/RestaurantCard";
import RestaurantModal from "../components/storefront/RestaurantModal";
import { useStorefrontUi } from "../components/storefront/storefrontState";

export default function HomePage() {
  const [query, setQuery] = useState("");
  const [category, setCategory] = useState<CategoryId>("all");
  const [filters, setFilters] = useState<Set<FilterId>>(() => new Set());
  const listRef = useRef<HTMLElement>(null);

  function scrollToList() {
    listRef.current?.scrollIntoView({ behavior: "smooth", block: "start" });
  }

  return (
    <StorefrontShell
      query={query}
      onQueryChange={setQuery}
      onSearchSubmit={scrollToList}
    >
      <HomeContent
        query={query}
        category={category}
        filters={filters}
        listRef={listRef}
        onCategoryChange={setCategory}
        onFiltersChange={setFilters}
        onResetAll={() => {
          setQuery("");
          setCategory("all");
          setFilters(new Set());
        }}
      />
    </StorefrontShell>
  );
}

function HomeContent({
  query,
  category,
  filters,
  listRef,
  onCategoryChange,
  onFiltersChange,
  onResetAll,
}: {
  query: string;
  category: CategoryId;
  filters: Set<FilterId>;
  listRef: React.RefObject<HTMLElement>;
  onCategoryChange: (next: CategoryId) => void;
  onFiltersChange: React.Dispatch<React.SetStateAction<Set<FilterId>>>;
  onResetAll: () => void;
}) {
  const { location } = useLocation();
  const { openAddress } = useStorefrontUi();
  const { data, loading, error, retry } = useStorefrontData(location);
  const [pendingNearby, setPendingNearby] = useState(false);
  const [modalTarget, setModalTarget] = useState<{
    restaurantId: number;
    initial?: StoreRestaurant | null;
  } | null>(null);

  // Khi khách bấm "Gần tôi" lúc chưa có vị trí → tự bật ngay sau khi chọn vị trí xong.
  useEffect(() => {
    if (pendingNearby && location) {
      onFiltersChange((prev) => new Set(prev).add("nearby"));
      setPendingNearby(false);
    }
  }, [pendingNearby, location, onFiltersChange]);

  // Khi khách xóa vị trí → tự tắt bộ lọc "Gần tôi" để không rơi vào danh sách rỗng.
  useEffect(() => {
    if (!location && filters.has("nearby")) {
      onFiltersChange((prev) => {
        const next = new Set(prev);
        next.delete("nearby");
        return next;
      });
    }
  }, [location, filters, onFiltersChange]);

  const restaurants = useMemo(() => data ?? [], [data]);
  const counts = useMemo(() => categoryCounts(restaurants), [restaurants]);
  const filtered = useMemo(
    () => filterRestaurants(restaurants, { query, category, filters }),
    [restaurants, query, category, filters],
  );

  const hasActiveFilter =
    query.trim().length > 0 || category !== "all" || filters.size > 0;

  function toggleFilter(id: FilterId) {
    if (id === "nearby" && !location) {
      setPendingNearby(true);
      openAddress();
      return;
    }
    onFiltersChange((prev) => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  }

  function openRestaurantById(restaurantId: number) {
    const found =
      restaurants.find((entry) => entry.restaurant.id === restaurantId) ?? null;
    setModalTarget({ restaurantId, initial: found });
  }

  return (
    <>
      <HeroCarousel />

      <CategoryList
        selected={category}
        counts={counts}
        menusReady={!loading && Boolean(data)}
        onSelect={onCategoryChange}
      />

      <FilterChips
        activeFilters={filters}
        hasLocation={Boolean(location)}
        canReset={hasActiveFilter}
        onToggle={toggleFilter}
        onReset={onResetAll}
      />

      {/* Khi chưa lọc/tìm kiếm → hiển thị Top 5 Gợi ý cho bạn ngay trước lưới quán */}
      {!hasActiveFilter && (
        <RecommendationSection onSelectRestaurantId={openRestaurantById} />
      )}

      {/* Lưới danh sách quán ăn */}
      <section
        ref={listRef}
        id="vv-restaurant-list"
        aria-labelledby="vv-restaurants-heading"
        className="mx-auto max-w-7xl scroll-mt-24 px-4 pt-8 sm:px-6 lg:px-8"
      >
        <div className="flex flex-wrap items-end justify-between gap-3">
          <div>
            <span className="text-xs font-bold uppercase tracking-wider text-muted">
              {location
                ? `Trong bán kính 5 km quanh ${location.label}`
                : "Danh sách quán trên Vị Việt"}
            </span>
            <h2
              id="vv-restaurants-heading"
              className="mt-1 text-xl font-extrabold text-navy sm:text-2xl"
            >
              {hasActiveFilter
                ? "Kết quả phù hợp"
                : location
                  ? "Quán ngon gần bạn"
                  : "Khám phá quán ngon"}
              {data && !loading && !error && ` (${filtered.length} quán)`}
            </h2>
          </div>

          {!location && (
            <button
              type="button"
              onClick={openAddress}
              className="inline-flex items-center gap-1.5 rounded-full border border-gray-200 bg-white px-3.5 py-1.5 text-xs font-semibold text-navy shadow-sm transition hover:border-brand hover:bg-brand-soft"
            >
              <MapPin className="h-3.5 w-3.5 text-amber-500" aria-hidden />
              Chọn vị trí để xem khoảng cách
            </button>
          )}
        </div>

        {/* Loading skeleton */}
        {loading && (
          <div
            className="mt-5 grid grid-cols-1 gap-5 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4"
            aria-busy="true"
            aria-label="Đang tải danh sách quán ăn"
          >
            {[1, 2, 3, 4, 5, 6, 7, 8].map((slot) => (
              <div
                key={slot}
                className="overflow-hidden rounded-xl border border-gray-200/70 bg-white shadow-sm"
              >
                <div className="aspect-[16/10] animate-pulse bg-gray-200" />
                <div className="space-y-2.5 p-4">
                  <div className="h-4 w-3/4 animate-pulse rounded bg-gray-200" />
                  <div className="h-3 w-full animate-pulse rounded bg-gray-100" />
                  <div className="h-3 w-1/2 animate-pulse rounded bg-gray-100" />
                </div>
              </div>
            ))}
          </div>
        )}

        {/* Lỗi tải dữ liệu */}
        {!loading && Boolean(error) && (
          <div
            role="alert"
            className="mt-5 flex flex-col items-center gap-3 rounded-2xl border border-red-200 bg-white px-6 py-10 text-center shadow-sm"
          >
            <AlertCircle className="h-9 w-9 text-danger" aria-hidden />
            <p className="font-bold text-navy">
              Chưa tải được danh sách quán ăn
            </p>
            <p className="max-w-md text-sm text-muted">{errorMessage(error)}</p>
            <button
              type="button"
              onClick={retry}
              className="mt-1 inline-flex items-center gap-1.5 rounded-full bg-brand px-5 py-2.5 text-sm font-bold text-navy shadow-sm transition hover:bg-brand-dark"
            >
              <RefreshCw className="h-4 w-4" aria-hidden />
              Thử tải lại
            </button>
          </div>
        )}

        {/* Trạng thái rỗng */}
        {!loading && !error && filtered.length === 0 && (
          <div className="mt-5 flex flex-col items-center gap-3 rounded-2xl border border-gray-200 bg-white px-6 py-12 text-center shadow-sm">
            <span className="grid h-14 w-14 place-items-center rounded-full bg-brand-soft text-navy">
              <SearchX className="h-7 w-7" aria-hidden />
            </span>
            <p className="text-base font-bold text-navy">
              {hasActiveFilter
                ? "Không tìm thấy quán phù hợp bộ lọc hiện tại"
                : location
                  ? `Chưa có quán nào phục vụ quanh ${location.label}`
                  : "Hiện chưa có quán nào mở công khai"}
            </p>
            <p className="max-w-md text-sm text-muted">
              {hasActiveFilter
                ? "Thử xóa bớt bộ lọc, đổi danh mục hoặc tìm với từ khóa ngắn hơn."
                : "Bạn có thể đổi vị trí sang khu vực khác hoặc kiểm tra lại sau."}
            </p>
            <div className="mt-2 flex flex-wrap justify-center gap-2">
              {hasActiveFilter && (
                <button
                  type="button"
                  onClick={onResetAll}
                  className="rounded-full bg-brand px-5 py-2.5 text-sm font-bold text-navy shadow-sm transition hover:bg-brand-dark"
                >
                  Xóa bộ lọc
                </button>
              )}
              {location && (
                <button
                  type="button"
                  onClick={openAddress}
                  className="rounded-full border border-gray-200 bg-white px-5 py-2.5 text-sm font-semibold text-navy transition hover:bg-page"
                >
                  Đổi vị trí khác
                </button>
              )}
            </div>
          </div>
        )}

        {/* Lưới thẻ quán: 4 cột Desktop, 2-3 cột Tablet, 1 cột Mobile */}
        {!loading && !error && filtered.length > 0 && (
          <div className="mt-5 grid grid-cols-1 gap-5 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4">
            {filtered.map((entry) => (
              <RestaurantCard
                key={entry.restaurant.id}
                entry={entry}
                onOpen={(picked) =>
                  setModalTarget({
                    restaurantId: picked.restaurant.id,
                    initial: picked,
                  })
                }
              />
            ))}
          </div>
        )}
      </section>

      {/* Modal chi tiết quán & thực đơn */}
      {modalTarget && (
        <RestaurantModal
          restaurantId={modalTarget.restaurantId}
          initial={modalTarget.initial}
          onClose={() => setModalTarget(null)}
        />
      )}
    </>
  );
}
