import { Link } from "react-router-dom";
import { Star } from "lucide-react";
import type { MenuItemPublic } from "../../types/menu";
import { formatPrice, formatRating } from "../../utils/catalog";
import DishImage from "./DishImage";

export default function DishCard({ item }: { item: MenuItemPublic }) {
  const unverifiedTaste = item.canonical_dish.labels.includes(
    "Chưa xác minh khẩu vị",
  );
  const reviewCount = item.review_count ?? 0;
  const hasRating = item.average_rating != null && reviewCount > 0;
  return (
    <article className="catalog-dish-card">
      <Link
        className="dish-cover-link"
        to={`/menu-items/${item.id}`}
        aria-label={`Xem ảnh và chi tiết ${item.name}`}
      >
        <DishImage src={item.image_url} name={item.name} />
      </Link>
      {!unverifiedTaste && (
        <span className="catalog-tag">{item.canonical_dish.region}</span>
      )}
      <h3>
        <Link to={`/menu-items/${item.id}`}>{item.name}</Link>
      </h3>
      <p className="catalog-price">{formatPrice(item.price)}</p>
      <p className="catalog-rating-inline">
        <Star
          size={15}
          aria-hidden
          fill={hasRating ? "var(--vv-brand)" : "none"}
          color={hasRating ? "#965a00" : "var(--vv-muted)"}
        />
        {hasRating ? (
          <>
            <strong>{formatRating(item.average_rating!)}/5</strong>
            <span>({reviewCount.toLocaleString("vi-VN")} đánh giá)</span>
          </>
        ) : (
          <span>Chưa có đánh giá</span>
        )}
      </p>
      <p>
        {!unverifiedTaste && `${item.canonical_dish.method} · `}
        {item.ingredients_verified
          ? "Đã xác nhận nguyên liệu"
          : "Chưa xác nhận nguyên liệu"}
      </p>
      <Link
        className="catalog-detail-link"
        to={`/menu-items/${item.id}`}
        aria-label={`Xem món ${item.name}`}
      >
        Xem chi tiết <span aria-hidden="true">↗</span>
      </Link>
    </article>
  );
}
