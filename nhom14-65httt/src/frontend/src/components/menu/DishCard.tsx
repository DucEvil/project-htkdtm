import { Link } from "react-router-dom";
import type { MenuItemPublic } from "../../types/menu";
import { formatPrice } from "../../utils/catalog";
import DishImage from "./DishImage";

export default function DishCard({ item }: { item: MenuItemPublic }) {
  return (
    <article className="catalog-dish-card">
      <Link
        className="dish-cover-link"
        to={`/menu-items/${item.id}`}
        aria-label={`Xem ảnh và chi tiết ${item.name}`}
      >
        <DishImage src={item.image_url} name={item.name} />
      </Link>
      <span className="catalog-tag">{item.canonical_dish.region}</span>
      <h3>
        <Link to={`/menu-items/${item.id}`}>{item.name}</Link>
      </h3>
      <p className="catalog-price">{formatPrice(item.price)}</p>
      <p>
        {item.canonical_dish.method} ·{" "}
        {item.ingredients_verified
          ? "Quán đã xác nhận nguyên liệu"
          : "Chưa xác nhận nguyên liệu"}
      </p>
      {item.data_notice && (
        <details className="sample-notice">
          <summary>Dữ liệu mẫu</summary>
          <p>{item.data_notice}</p>
        </details>
      )}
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
