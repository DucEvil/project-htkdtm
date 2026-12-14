import { Link } from "react-router-dom";
import { ShoppingBag, ArrowRight } from "lucide-react";
import { useCart } from "../../hooks/useCart";
import CartItem from "../../components/cart/CartItem";
import { formatPrice } from "../../utils/catalog";

export default function CartPage() {
  const cart = useCart();
  const restaurant = cart.items[0];
  return (
    <section className="cart-page" aria-labelledby="cart-heading">
      <span className="eyebrow">
        <ShoppingBag size={15} aria-hidden /> BỮA NGON BẠN ĐÃ CHỌN
      </span>
      <h1 id="cart-heading">Giỏ hàng của bạn</h1>
      {cart.error && (
        <p className="cart-error" role="alert">
          {cart.error}
        </p>
      )}
      {cart.notice && (
        <p className="cart-success" role="status">
          {cart.notice}
        </p>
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
              <Link className="button" to="/checkout">
                Tiếp tục đặt hàng <ArrowRight size={18} aria-hidden />
              </Link>
            </aside>
          </div>
        </>
      )}
      <p className="cart-storage-note">
        Giỏ chỉ được giữ trong lần mở trang này; tải lại hoặc đóng trang sẽ làm
        trống giỏ.
      </p>
    </section>
  );
}
