import { apiClient } from "./client";
import type { ReadOptions } from "./query";
import type {
  RecommendationRequest,
  RecommendationResponse,
} from "../types/recommendation";

/**
 * Chỉ tài khoản khách hàng gọi được. Backend tự ghi RecommendationRequest và
 * RecommendationImpression cho kết quả trả về, nên chỉ gọi khi danh sách
 * thực sự hiển thị trên màn hình.
 */
export function getRecommendations(
  payload: RecommendationRequest,
  { signal }: ReadOptions = {},
): Promise<RecommendationResponse> {
  return apiClient.request("/recommendations/", {
    method: "POST",
    body: JSON.stringify(payload),
    signal,
  });
}
