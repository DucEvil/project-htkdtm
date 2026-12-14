import { apiClient } from "./client";
import { queryString, type ReadOptions } from "./query";
import type { PaginationQuery } from "../types/common";
import type {
  PublicReviewPage,
  ReviewCreate,
  ReviewOut,
} from "../types/review";

export function getOrderReviews(
  orderId: number,
  { signal }: ReadOptions = {},
): Promise<ReviewOut[]> {
  return apiClient.request(`/orders/${orderId}/reviews`, { signal });
}

export function getMenuItemReviews(
  itemId: number,
  { offset, limit }: PaginationQuery = {},
  { signal }: ReadOptions = {},
): Promise<PublicReviewPage> {
  return apiClient.request(
    `/menu-items/${itemId}/reviews${queryString({ offset, limit })}`,
    { authenticated: false, signal },
  );
}

/** Chỉ món trong đơn completed; gửi trùng trả lỗi 409 từ backend. */
export function createReview(
  orderId: number,
  payload: ReviewCreate,
): Promise<ReviewOut> {
  return apiClient.request(`/orders/${orderId}/review`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}
