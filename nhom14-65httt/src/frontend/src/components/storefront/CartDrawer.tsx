import { Link } from "react-router-dom";
import { Minus, Plus, ShoppingBag, Trash2, X } from "lucide-react";
import ModalDialog from "./ModalDialog";
import { useCart } from "../../hooks/useCart";
import { formatPrice } from "../../utils/catalog";

/** Ngăn kéo giỏ trượt từ phải; mỗi giỏ chỉ chứa món của một quán. */
export default function CartDrawer({ onClose }: { onClose: () => void }) {
  const cart = useCart();
  const empty = cart.items.length === 0;
  return (
    <ModalDialog
      onClose={onClose}
      labelledBy="vv-cart-title"
      className="vv-drawer fixed inset-y-0 left-auto right-0 m-0 flex h-full max-h-none w-full max-w-md flex-col bg-white p-0 shadow-2xl"
    >
      <div className="flex h-full flex-col">
        <div className="flex items-center justify-between border-b border-gray-100 px-5 py-4">
          <div>
            <h2 id="vv-cart-title" className="text-lg font-bold text-navy">
              Giỏ hàng của bạn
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

        {cart.error && (
          <p
            role="alert"
            className="mx-5 mt-4 rounded-xl bg-red-50 px-4 py-3 text-sm text-red-700"
          >
            {cart.error}
          </p>
        )}

        {empty ? (
          <div className="flex flex-1 flex-col items-center justify-center gap-4 px-8 text-center">
            <span className="grid h-20 w-20 place-items-center rounded-full bg-brand-soft">
              <ShoppingBag className="h-9 w-9 text-navy" aria-hidden />
            </span>
            <p className="font-semibold text-ink">Giỏ hàng đang trống</p>
            <p className="text-sm text-muted">
              Chọn một quán và bấm “+” để thêm món bạn thích.
            </p>
            <button
              type="button"
              onClick={onClose}
              className="rounded-full bg-brand px-6 py-2.5 text-sm font-bold text-navy transition hover:bg-brand-dark"
            >
              Tiếp tục chọn món
            </button>
          </div>
        ) : (
          <>
            <ul className="flex-1 divide-y divide-gray-100 overflow-y-auto px-5">
              {cart.items.map((item) => (
                <li key={item.menu_item_id} className="flex gap-3 py-4">
                  <div className="min-w-0 flex-1">
                    <p className="line-clamp-2 font-semibold text-ink">
                      {item.name}
                    </p>
                    <p className="mt-0.5 text-sm text-muted">
                      {formatPrice(item.price)}
                    </p>
                    <button
                      type="button"
                      onClick={() => cart.remove(item.menu_item_id)}
                      className="mt-2 inline-flex items-center gap-1 text-xs font-medium text-muted transition hover:text-danger"
                    >
                      <Trash2 className="h-3.5 w-3.5" aria-hidden />
                      Xóa
                    </button>
                  </div>
                  <div className="flex flex-col items-end justify-between gap-2">
                    <p className="font-bold text-navy">
                      {formatPrice(item.price * item.quantity)}
                    </p>
                    <div className="flex items-center gap-1 rounded-full border border-gray-200 p-1">
                      <button
                        type="button"
                        aria-label={`Giảm số phần ${item.name}`}
                        disabled={item.quantity <= 1}
                        onClick={() =>
                          cart.setQuantity(item.menu_item_id, item.quantity - 1)
                        }
                        className="grid h-7 w-7 place-items-center rounded-full text-navy transition hover:bg-gray-100 disabled:opacity-40"
                      >
                        <Minus className="h-4 w-4" aria-hidden />
                      </button>
                      <span
                        className="w-6 text-center text-sm font-semibold"
                        aria-label={`${item.quantity} phần`}
                      >
                        {item.quantity}
                      </span>
                      <button
                        type="button"
                        aria-label={`Tăng số phần ${item.name}`}
                        disabled={item.quantity >= 99}
                        onClick={() =>
                          cart.setQuantity(item.menu_item_id, item.quantity + 1)
                        }
                        className="grid h-7 w-7 place-items-center rounded-full bg-brand text-navy transition hover:bg-brand-dark disabled:opacity-40"
                      >
                        <Plus className="h-4 w-4" aria-hidden />
                      </button>
                    </div>
                  </div>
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
                Xem giỏ chi tiết
              </Link>
            </div>
          </>
        )}
      </div>
    </ModalDialog>
  );
}
