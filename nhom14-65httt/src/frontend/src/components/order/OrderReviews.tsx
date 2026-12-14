import { Star } from "lucide-react";
import { useCallback } from "react";
import { getOrderReviews } from "../../api/reviews";
import { usePublicData as useRemoteData } from "../../hooks/usePublicData";
import type { OrderDetail } from "../../types/order";
import { indexOrderReviews } from "../../utils/reviewValidation";
import ReviewForm from "./ReviewForm";

export default function OrderReviews({
  order,
  disabled,
}: {
  order: OrderDetail;
  disabled: boolean;
}) {
  const orderId = order.id;
  // Giữ nguyên biểu mẫu đang nhập khi khách bấm cập nhật trạng thái đơn.
  const load = useCallback(
    async (signal: AbortSignal) =>
      indexOrderReviews(await getOrderReviews(orderId, { signal }), orderId),
    [orderId],
  );
  const { data, loading, retry } = useRemoteData(load);

  return (
    <section className="order-reviews" aria-labelledby="order-reviews-heading">
      <span className="eyebrow">
        <Star size={15} aria-hidden /> SAU MỖI BỮA NGON
      </span>
      <h2 id="order-reviews-heading">Đánh giá món đã mua</h2>
      {loading ? (
        <p role="status">Đang tải đánh giá của bạn…</p>
      ) : !data ? (
        <div className="review-unavailable">
          <p role="alert">Chưa tải được đánh giá của đơn này.</p>
          <button type="button" className="order-refresh" onClick={retry}>
            Tải lại đánh giá
          </button>
        </div>
      ) : (
        <div className="review-grid">
          {order.items.map((item) => (
            <ReviewForm
              key={item.menu_item_id}
              orderId={orderId}
              item={item}
              saved={data.get(item.menu_item_id)}
              disabled={disabled}
            />
          ))}
        </div>
      )}
    </section>
  );
}
