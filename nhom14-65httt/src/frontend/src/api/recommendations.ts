import { apiClient } from "./client";
import type { ReadOptions } from "./query";
import type {
  RecommendationRequest,
  RecommendationResponse,
} from "../types/recommendation";

/**
 * Chỉ tài khoản khách hàng gọi được. Backend tự ghi RecommendationRequest và
 * RecommendationImpression với displayed_at=null cho kết quả trả về. Giao diện
 * có thể tải trước; useRecommendationImpression ghi hiển thị thực tế riêng.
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
