import type { RestaurantPublic } from "../../types/restaurant";
import { restaurantAvailability, restaurantHours } from "../../utils/catalog";
import MapView from "../map/MapView";

export default function RestaurantInfo({
  restaurant,
}: {
  restaurant: RestaurantPublic;
}) {
  return (
    <>
      <p
        className={`catalog-availability ${restaurant.can_receive_orders ? "available" : "unavailable"}`}
      >
        {restaurantAvailability(restaurant)}
      </p>
      <dl className="catalog-facts">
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
