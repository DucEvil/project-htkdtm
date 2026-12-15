import { useCallback } from "react";
import { Link } from "react-router-dom";
import { Store } from "lucide-react";
import { searchDishes } from "../../api/search";
import { useLocation } from "../../hooks/useLocation";
import { usePublicData } from "../../hooks/usePublicData";
import { formatPrice } from "../../utils/catalog";
import { formatDistance } from "../../utils/storefront";
import type { SearchLocation } from "../../utils/locationValidation";

function NearbyResults({
  name,
  location,
}: {
  name: string;
  location: SearchLocation;
}) {
  const load = useCallback(
    (signal: AbortSignal) =>
      searchDishes(
        {
          q: name,
          lat: location.latitude,
          lng: location.longitude,
          radius: 5,
          limit: 3,
        },
        { signal },
      ),
    [name, location.latitude, location.longitude],
  );
  const { loading, error, data } = usePublicData(load);
  if (loading) return <p role="status">Đang tìm quán trong 5 km…</p>;
  if (error)
    return (
      <p>Chưa tải được món ở gần. Bạn có thể thử lại trên trang tìm kiếm.</p>
    );
  if (!data?.items.length)
    return (
      <p>
        Chưa tìm thấy món cùng tên trong 5 km. Bạn có thể đổi từ khóa hoặc bán
        kính tìm kiếm.
      </p>
    );
  return (
    <div className="cook-nearby">
      <h3>Món ở quán trong 5 km</h3>
      {data.items.map((item) => (
        <Link key={item.id} to={`/menu-items/${item.id}`}>
          <strong>
            {item.name} · {formatPrice(item.price)}
          </strong>
          <span>
            {item.restaurant_name} · {formatDistance(item.distance_km)}
          </span>
          {!item.restaurant.can_receive_orders && (
            <span>Quán chưa nhận đơn</span>
          )}
          {(item.data_notice || item.restaurant.data_notice) && (
            <small>{item.data_notice || item.restaurant.data_notice}</small>
          )}
        </Link>
      ))}
    </div>
  );
}

export default function NearbyDishes({ name }: { name: string }) {
  const { location } = useLocation();
  return (
    <>
      {location && <NearbyResults name={name} location={location} />}
      <Link
        to={`/search?${new URLSearchParams({ q: name })}`}
        className="button"
      >
        <Store size={19} aria-hidden /> Tìm quán bán món này
      </Link>
    </>
  );
}
