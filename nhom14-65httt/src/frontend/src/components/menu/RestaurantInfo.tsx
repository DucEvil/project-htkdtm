import { Star } from "lucide-react";
import type { RestaurantPublic } from "../../types/restaurant";
import {
  formatRating,
  restaurantAvailability,
  restaurantHours,
} from "../../utils/catalog";
import MapView from "../map/MapView";

export default function RestaurantInfo({
  restaurant,
}: {
  restaurant: RestaurantPublic;
}) {
  const reviewCount = restaurant.review_count ?? 0;
  const hasRating = restaurant.average_rating != null && reviewCount > 0;
  return (
    <>
      <p
        className={`catalog-availability ${restaurant.can_receive_orders ? "available" : "unavailable"}`}
      >
        {restaurantAvailability(restaurant)}
      </p>
      <dl className="catalog-facts">
        <div>
          <dt>Đánh giá</dt>
          <dd className="catalog-rating-inline">
            <Star
              size={15}
              aria-hidden
              fill={hasRating ? "var(--vv-brand)" : "none"}
              color={hasRating ? "#965a00" : "var(--vv-muted)"}
            />
            {hasRating ? (
              <>
                <strong>{formatRating(restaurant.average_rating!)}/5</strong>
                <small>{reviewCount.toLocaleString("vi-VN")} đánh giá</small>
              </>
            ) : (
              <span>Chưa có đánh giá</span>
            )}
          </dd>
        </div>
        <div>
          <dt>Địa chỉ</dt>
          <dd>{restaurant.address}</dd>
        </div>
        <div>
          <dt>Giờ phục vụ</dt>
          <dd>
            {restaurantHours(restaurant)}
            <small>Giờ Việt Nam</small>
          </dd>
        </div>
        <div>
          <dt>Bán kính phục vụ</dt>
          <dd>{restaurant.delivery_radius_km} km</dd>
        </div>
      </dl>
      <MapView
        dataNotice={restaurant.data_notice}
        latitude={restaurant.latitude}
        longitude={restaurant.longitude}
        name={restaurant.name}
      />
    </>
  );
}
