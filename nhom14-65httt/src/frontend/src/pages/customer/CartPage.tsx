import { useEffect } from "react";
import { Link } from "react-router-dom";
import { AlertTriangle, ShoppingBag, ArrowRight, X } from "lucide-react";
import { useCart } from "../../hooks/useCart";
import CartItem from "../../components/cart/CartItem";
import { formatPrice } from "../../utils/catalog";

export default function CartPage() {
  const cart = useCart();
  const restaurant = cart.items[0];
  const { refreshAvailability } = cart;
  const hasItems = cart.items.length > 0;
  useEffect(() => {
    if (hasItems) void refreshAvailability();
  }, [hasItems, refreshAvailability]);
  return (
    <section className="cart-page" aria-labelledby="cart-heading">
      <span className="eyebrow">
        <ShoppingBag size={15} aria-hidden /> BỮA NGON BẠN ĐÃ CHỌN
      </span>
      <h1 id="cart-heading">Giỏ hàng của bạn</h1>
      {cart.availabilityAlert && (
        <div role="alert" className="cart-availability-alert">
          <AlertTriangle size={18} aria-hidden />
          <p>{cart.availabilityAlert}</p>
          <button
            type="button"
            onClick={cart.dismissAlert}
            aria-label="Đóng thông báo giỏ hàng"
          >
            <X size={16} aria-hidden />
          </button>
        </div>
      )}
      {!restaurant ? (
        <div className="cart-empty">
          <ShoppingBag size={70} aria-hidden className="empty-icon" />
          <h2>Giỏ hàng đang trống</h2>
          <p>Khám phá một món ngon và thêm vào giỏ nhé.</p>
          <Link className="button" to="/search">
            Tìm món gần bạn
          </Link>
        </div>
      ) : (
        <>
          <p className="cart-restaurant">
            Món từ{" "}
            <Link to={`/restaurants/${restaurant.restaurant_id}`}>
              {restaurant.restaurant_name}
            </Link>
          </p>
          <div className="cart-layout">
            <div className="cart-lines">
              {cart.items.map((item) => (
                <CartItem
                  key={item.menu_item_id}
                  item={item}
                  onQuantityChange={(quantity) =>
                    cart.setQuantity(item.menu_item_id, quantity)
                  }
                  onRemove={() => cart.remove(item.menu_item_id)}
                />
              ))}
              <Link
                className="cart-continue"
                to={`/restaurants/${restaurant.restaurant_id}`}
              >
                ← Chọn thêm món cùng quán
              </Link>
            </div>
            <aside className="cart-summary">
              <h2>Tạm tính</h2>
              <dl>
                <div>
                  <dt>Số phần</dt>
                  <dd>{cart.count}</dd>
                </div>
                <div>
                  <dt>Tiền món</dt>
                  <dd>{formatPrice(cart.total)}</dd>
                </div>
              </dl>
              <p>
                Giá trong giỏ là giá lúc bạn thêm món. Giá và khả năng phục vụ
                cần được kiểm tra lại khi đặt đơn.
              </p>
              <div className="cart-checkout-bar">
                <Link
                  className="button"
                  to="/checkout"
                  aria-label="Tiếp tục đặt hàng"
                >
                  <span>Tiếp tục đặt hàng</span>
                  <strong aria-hidden>{formatPrice(cart.total)}</strong>
                  <ArrowRight size={18} aria-hidden />
                </Link>
              </div>
            </aside>
          </div>
        </>
      )}
      <p className="cart-storage-note">
        Giỏ hàng được lưu trên trình duyệt này và tự kiểm tra tình trạng món,
        giờ mở cửa của quán khi tải lại trang.
      </p>
    </section>
  );
}
