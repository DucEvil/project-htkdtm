import { apiClient } from "./client";
import type { ReadOptions } from "./query";
import type {
  BlindRating,
  EvaluationProgress,
  EvaluationSheet,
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

export function getEvaluationProgress(
  signal: AbortSignal,
): Promise<EvaluationProgress> {
  return apiClient.request("/recommendations/evaluations/progress", {
    signal,
    cache: "no-store",
  });
}

export function startEvaluation(
  point: Pick<RecommendationRequest, "latitude" | "longitude" | "radius_km">,
): Promise<EvaluationSheet> {
  return apiClient.request("/recommendations/evaluations/", {
    method: "POST",
    body: JSON.stringify(point),
  });
}

export function submitEvaluation(
  id: string,
  ratings: BlindRating[],
): Promise<void> {
  return apiClient.request(
    `/recommendations/evaluations/${encodeURIComponent(id)}/ratings`,
    {
      method: "POST",
      body: JSON.stringify({ ratings }),
    },
  );
}
