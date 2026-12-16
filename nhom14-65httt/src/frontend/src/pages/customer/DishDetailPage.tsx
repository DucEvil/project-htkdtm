import { useCallback } from "react";
import { Link, useParams } from "react-router-dom";
import { getMenuItem } from "../../api/menu";
import { getRestaurant } from "../../api/restaurants";
import { ApiError } from "../../api/client";
import { usePublicData } from "../../hooks/usePublicData";
import { useDishReviews } from "../../hooks/useDishReviews";
import { formatPrice, routeEntityId } from "../../utils/catalog";
import IngredientInfo from "../../components/menu/IngredientInfo";
import DishImage from "../../components/menu/DishImage";
import DishReviews, { DishRatingLink } from "../../components/menu/DishReviews";
import RestaurantInfo from "../../components/menu/RestaurantInfo";
import PublicResourceState from "../../components/common/PublicResourceState";
import AddToCart from "../../components/cart/AddToCart";
import "./catalog.css";

const spiceLabels = ["Không cay", "Ít cay", "Vừa cay", "Rất cay"];
export default function DishDetailPage() {
  const { id } = useParams();
  const parsed = routeEntityId(id);
  return (
    <section className="catalog-page">
      {parsed === null ? (
        <PublicResourceState
          error={new ApiError("", 404, "NOT_FOUND")}
          name="món"
        />
      ) : (
        <DishContent key={parsed} id={parsed} />
      )}
    </section>
  );
}

function DishContent({ id }: { id: number }) {
  const load = useCallback(
    async (signal: AbortSignal) => {
      const item = await getMenuItem(id, { signal });
      if (signal.aborted) throw new DOMException("Đã hủy", "AbortError");
      const restaurant = await getRestaurant(item.restaurant_id, { signal });
      return { item, restaurant };
    },
    [id],
  );
  const result = usePublicData(load);
  const reviews = useDishReviews(result.data?.item.id);
  if (result.loading) return <p role="status">Đang tải thông tin món…</p>;
  if (result.error)
    return (
      <PublicResourceState
        name="món"
        error={result.error}
        retry={result.retry}
      />
    );
  if (!result.data) return null;
  const { item, restaurant } = result.data;
  const canonical = item.canonical_dish;
  const unverifiedTaste = canonical.labels.includes("Chưa xác minh khẩu vị");
  return (
    <>
      <Link className="catalog-back" to={`/restaurants/${restaurant.id}`}>
        ← Thực đơn {restaurant.name}
      </Link>
      <article className="catalog-detail-layout">
        <div className="catalog-detail-card">
          <div className="catalog-overview">
            <DishImage src={item.image_url} name={item.name} />
            <span className="eyebrow">
              {unverifiedTaste
                ? "THỰC ĐƠN TẠI QUÁN"
                : `HƯƠNG VỊ TỪ ${canonical.region.toLocaleUpperCase("vi-VN")}`}
            </span>
            <h1>{item.name}</h1>
            <div className="dish-price-row">
              <p className="catalog-price">{formatPrice(item.price)}</p>
              <DishRatingLink page={reviews.page} fallback={item} />
            </div>
            <div className="catalog-tags">
              {!unverifiedTaste && <span>{canonical.region}</span>}
              {!unverifiedTaste && <span>{canonical.method}</span>}
              <span>
                {unverifiedTaste
                  ? "Chưa xác minh mức cay"
                  : (spiceLabels[canonical.spice_level] ?? "Chưa rõ mức cay")}
              </span>
            </div>
          </div>
          <div className="catalog-more">
            <IngredientInfo item={item} />
            {!unverifiedTaste && (
              <section className="catalog-canonical">
                <h2>Đặc trưng món chuẩn</h2>
                <p className="catalog-muted">
                  Thông tin tham khảo của {canonical.name}, có thể khác cách chế
                  biến tại quán.
                </p>
                <p>
                  {canonical.ingredients.length
                    ? canonical.ingredients.join(", ")
                    : "Chưa có thông tin nguyên liệu tham khảo."}
                </p>
                {canonical.labels.length > 0 && (
                  <div className="catalog-tags">
                    {canonical.labels.map((label) => (
                      <span key={label}>{label}</span>
                    ))}
                  </div>
                )}
              </section>
            )}
            <DishReviews {...reviews} />
          </div>
        </div>
        <div className="catalog-side">
          <AddToCart item={item} restaurant={restaurant} />
          <aside className="catalog-restaurant-card">
            <span className="eyebrow">ĐƯỢC CHẾ BIẾN TẠI</span>
            <h2>
              <Link to={`/restaurants/${restaurant.id}`}>
                {restaurant.name}
              </Link>
            </h2>
            <RestaurantInfo restaurant={restaurant} />
            <Link
              className="button secondary"
              to={`/restaurants/${restaurant.id}`}
            >
              Xem thực đơn quán
            </Link>
          </aside>
        </div>
      </article>
    </>
  );
}
