import { useEffect } from "react";
import { Link } from "react-router-dom";
import { AlertTriangle, ShoppingBag, X } from "lucide-react";
import ModalDialog from "../storefront/ModalDialog";
import CartItem from "./CartItem";
import "./drawer.css";
import { useCart } from "../../hooks/useCart";
import { formatPrice } from "../../utils/catalog";

/** Ngăn kéo giỏ trượt từ phải; mỗi giỏ chỉ chứa món của một quán. */
export default function CartDrawer({
  onClose,
  innerPage,
}: {
  onClose: () => void;
  innerPage: boolean;
}) {
  const cart = useCart();
  const empty = cart.items.length === 0;
  const { refreshAvailability } = cart;
  useEffect(() => {
    if (!empty) void refreshAvailability();
  }, [empty, refreshAvailability]);
  return (
    <ModalDialog
      onClose={onClose}
      labelledBy="vv-cart-title"
      className="vv-drawer fixed inset-y-0 left-auto right-0 m-0 h-full max-h-none w-full max-w-md bg-white p-0 shadow-2xl"
    >
      <div className="flex h-full flex-col overflow-y-auto break-words">
        <div className="flex items-center justify-between border-b border-gray-100 px-5 py-4">
          <div>
            <h2 id="vv-cart-title" className="text-lg font-bold text-navy">
              {innerPage ? "Giỏ hàng nhanh" : "Giỏ hàng của bạn"}
            </h2>
            {!empty && (
              <p className="text-sm text-muted">
                Món từ{" "}
                <span className="font-semibold text-ink">
                  {cart.items[0].restaurant_name}
                </span>
              </p>
            )}
          </div>
          <button
            type="button"
            onClick={onClose}
            autoFocus
            aria-label="Đóng giỏ hàng"
            className="rounded-full p-2 text-muted transition hover:bg-gray-100 hover:text-ink"
          >
            <X className="h-5 w-5" aria-hidden />
          </button>
        </div>

        {cart.availabilityAlert && (
          <div
            role="alert"
            className="mx-5 mt-4 flex items-start gap-2.5 rounded-xl border border-amber-200 bg-amber-50 px-3.5 py-3 text-xs text-amber-950"
          >
            <AlertTriangle
              className="mt-0.5 h-4 w-4 shrink-0 text-amber-600"
              aria-hidden
            />
            <p className="flex-1 leading-relaxed">{cart.availabilityAlert}</p>
            <button
              type="button"
              onClick={cart.dismissAlert}
              aria-label="Đóng thông báo giỏ hàng"
              className="rounded-full p-1 text-amber-800 transition hover:bg-amber-100"
            >
              <X className="h-3.5 w-3.5" aria-hidden />
            </button>
          </div>
        )}

        {empty ? (
          <div className="flex flex-1 flex-col items-center justify-center gap-4 px-8 text-center">
            <span className="grid h-20 w-20 place-items-center rounded-full bg-brand-soft">
              <ShoppingBag className="h-9 w-9 text-navy" aria-hidden />
            </span>
            <p className="font-semibold text-ink">Giỏ hàng đang trống.</p>
            <p className="text-sm text-muted">
              Chọn một quán và bấm “+” để thêm món bạn thích.
            </p>
            {innerPage ? (
              <Link
                className="rounded-full bg-brand px-6 py-2.5 text-sm font-bold text-navy transition hover:bg-brand-dark"
                to="/search"
                onClick={onClose}
              >
                Tìm món gần bạn
              </Link>
            ) : (
              <button
                type="button"
                onClick={onClose}
                className="rounded-full bg-brand px-6 py-2.5 text-sm font-bold text-navy transition hover:bg-brand-dark"
              >
                Tiếp tục chọn món
              </button>
            )}
          </div>
        ) : (
          <>
            <ul className="vv-page m-0 min-h-40 flex-1 list-none divide-y divide-gray-100 overflow-y-auto px-5">
              {cart.items.map((item) => (
                <li key={item.menu_item_id} className="py-4">
                  <CartItem
                    compact
                    item={item}
                    onNavigate={onClose}
                    onQuantityChange={(quantity) =>
                      cart.setQuantity(item.menu_item_id, quantity)
                    }
                    onRemove={() => cart.remove(item.menu_item_id)}
                  />
                </li>
              ))}
            </ul>

            <div className="space-y-3 border-t border-gray-100 bg-page/60 px-5 py-5">
              <dl className="space-y-2 text-sm">
                <div className="flex justify-between">
                  <dt className="text-muted">Tạm tính ({cart.count} phần)</dt>
                  <dd className="font-semibold text-ink">
                    {formatPrice(cart.total)}
                  </dd>
                </div>
                <div className="flex justify-between">
                  <dt className="text-muted">Phí giao hàng</dt>
                  <dd className="text-muted">Chưa áp dụng</dd>
                </div>
                <div className="flex justify-between border-t border-dashed border-gray-200 pt-2 text-base">
                  <dt className="font-bold text-navy">Tổng thanh toán</dt>
                  <dd className="font-extrabold text-navy">
                    {formatPrice(cart.total)}
                  </dd>
                </div>
              </dl>
              <p className="text-xs text-muted">
                Thanh toán khi nhận món, quán tự giao. Giá và khả năng phục vụ
                được kiểm tra lại khi đặt đơn.
              </p>
              <Link
                to="/checkout"
                onClick={onClose}
                className="flex w-full items-center justify-center rounded-full bg-brand px-5 py-3 text-base font-bold text-navy shadow-sm transition hover:bg-brand-dark hover:shadow-md"
              >
                Đặt hàng
              </Link>
              <Link
                to="/cart"
                onClick={onClose}
                className="block text-center text-sm font-semibold text-navy hover:underline"
              >
                {innerPage ? "Xem giỏ và đặt hàng" : "Xem giỏ chi tiết"}
              </Link>
              <p className="text-xs text-muted">
                Giỏ hàng được lưu trên trình duyệt này và tự kiểm tra tình trạng
                món, giờ mở cửa của quán khi tải lại trang.
              </p>
            </div>
          </>
        )}
      </div>
    </ModalDialog>
  );
}
