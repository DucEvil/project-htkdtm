import { useRef } from "react";
import {
  ChevronLeft,
  ChevronRight,
  MessageSquareText,
  Star,
} from "lucide-react";
import type { useDishReviews } from "../../hooks/useDishReviews";
import type { PublicReviewPage } from "../../types/review";
import { orderTime } from "../../utils/orders";
import { formatRating } from "../../utils/catalog";
import RatingStars from "./RatingStars";
import { buildPageTokens } from "../../utils/pagination";
import "./dishReviews.css";

export function DishRatingLink({
  page,
  fallback,
}: {
  page: PublicReviewPage | null;
  fallback?: { average_rating?: number | null; review_count?: number };
}) {
  const average = page
    ? page.average_rating
    : (fallback?.average_rating ?? null);
  const total = page ? page.total : (fallback?.review_count ?? 0);
  if (average === null || total <= 0) return null;
  return (
    <a className="dish-rating-link" href="#dish-reviews">
      <Star size={16} aria-hidden fill="var(--vv-brand)" />
      <strong>{formatRating(average)}/5</strong>
      <span>{total.toLocaleString("vi-VN")} đánh giá</span>
    </a>
  );
}

export default function DishReviews({
  page,
  status,
  load,
}: ReturnType<typeof useDishReviews>) {
  const section = useRef<HTMLElement>(null);
  const busy = status === "loading";
  function changePage(offset: number) {
    load(offset);
    section.current?.focus({ preventScroll: true });
    section.current?.scrollIntoView({ block: "start" });
  }
  return (
    <section
      ref={section}
      className="dish-reviews"
      id="dish-reviews"
      tabIndex={-1}
      aria-labelledby="reviews-title"
      aria-busy={busy}
    >
      <h2 id="reviews-title">
        <MessageSquareText aria-hidden size={21} /> Đánh giá món ăn
      </h2>
      {busy && <p role="status">Đang tải đánh giá…</p>}
      {status === "error" && (
        <div className="dish-reviews-message">
          <p role="alert">Chưa tải được đánh giá. Bạn có thể thử lại.</p>
          <button
            type="button"
            className="button secondary"
            onClick={() => load()}
          >
            Tải lại đánh giá
          </button>
        </div>
      )}
      {page &&
        (page.average_rating === null ? (
          <div className="dish-reviews-message">
            <strong>Chưa có đánh giá nào</strong>
            <p>
              Bạn có thể chia sẻ cảm nhận trong chi tiết đơn hàng sau khi nhận
              món.
            </p>
          </div>
        ) : (
          <>
            <div className="dish-reviews-summary">
              <strong>
                {formatRating(page.average_rating)}
                <small>/5</small>
              </strong>
              <div>
                <RatingStars rating={page.average_rating} />
                <p>{page.total.toLocaleString("vi-VN")} lượt đánh giá</p>
              </div>
            </div>
            <p className="catalog-muted">Đánh giá mới nhất hiển thị trước.</p>
            <ul className="dish-reviews-list">
              {page.items.map((review) => (
                <li key={review.id}>
                  <div>
                    <RatingStars rating={review.rating} />
                    <time dateTime={review.created_at}>
                      {orderTime(review.created_at)}
                    </time>
                  </div>
                  {review.comment.trim() && <p>{review.comment}</p>}
                </li>
              ))}
            </ul>
            {(page.offset > 0 || page.total > page.limit) && (
              <nav
                className="dish-reviews-pages"
                aria-label="Phân trang đánh giá"
              >
                <button
                  type="button"
                  aria-label="Trang đánh giá trước"
                  disabled={busy || page.offset === 0}
                  onClick={() => changePage(page.offset - page.limit)}
                >
                  <ChevronLeft aria-hidden size={20} />
                </button>
                <div
                  className="vv-pagination-pages"
                  role="group"
                  aria-label="Số trang đánh giá"
                >
                  {buildPageTokens(
                    Math.floor(page.offset / page.limit) + 1,
                    Math.max(1, Math.ceil(page.total / page.limit)),
                  ).map((token) =>
                    typeof token === "number" ? (
                      <button
                        key={token}
                        type="button"
                        className={`vv-pagination-num${token === Math.floor(page.offset / page.limit) + 1 ? " is-active" : ""}`}
                        aria-label={`Trang đánh giá ${token}`}
                        aria-current={
                          token === Math.floor(page.offset / page.limit) + 1
                            ? "page"
                            : undefined
                        }
                        disabled={
                          busy ||
                          token === Math.floor(page.offset / page.limit) + 1
                        }
                        onClick={() => changePage((token - 1) * page.limit)}
                      >
                        {token}
                      </button>
                    ) : (
                      <span
                        key={token}
                        className="vv-pagination-ellipsis"
                        aria-hidden="true"
                      >
                        …
                      </span>
                    ),
                  )}
                </div>
                <span aria-live="polite" className="vv-pagination-summary">
                  Trang {page.offset / page.limit + 1} /{" "}
                  {Math.ceil(page.total / page.limit)}
                </span>
                <button
                  type="button"
                  aria-label="Trang đánh giá sau"
                  disabled={busy || page.offset + page.limit >= page.total}
                  onClick={() => changePage(page.offset + page.limit)}
                >
                  <ChevronRight aria-hidden size={20} />
                </button>
              </nav>
            )}
          </>
        ))}
    </section>
  );
}
