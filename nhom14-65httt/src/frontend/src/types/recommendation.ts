/** Khớp RecommendationRequestSchema/ResponseSchema của backend (app/ai/schemas.py). */
export interface RecommendationRequest {
  latitude: number;
  longitude: number;
  session_id: string;
  radius_km?: number;
  top_k?: number;
}

export interface RecommendedItem {
  rank: number;
  menu_item_id: number;
  canonical_dish_id: number;
  dish_name: string;
  restaurant_id: number;
  restaurant_name: string;
  price: number;
  distance_km: number;
  score: number;
  similarity_score: number;
  distance_score: number;
  feedback_score: number;
  reasons: string[];
}

export interface RecommendationResponse {
  request_id: string;
  algorithm_version: string;
  is_personalized: boolean;
  items: RecommendedItem[];
  total_candidates_after_filter: number;
  note: string | null;
}

export interface EvaluationProgress {
  mode: "preview" | "scheduled" | "study";
  submitted: number;
  target: number | null;
}

export interface EvaluationSheet {
  evaluation_id: string;
  is_preview: boolean;
  items: Pick<
    RecommendedItem,
    "menu_item_id" | "dish_name" | "restaurant_name" | "price" | "distance_km"
  >[];
}

export interface BlindRating {
  menu_item_id: number;
  relevant: boolean;
}
