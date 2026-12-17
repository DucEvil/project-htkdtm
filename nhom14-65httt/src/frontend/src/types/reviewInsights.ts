import type { PaginationQuery } from "./common";

export type Sentiment = "positive" | "neutral" | "negative";
export type ReviewAspect =
  "taste" | "portion" | "packaging" | "delivery" | "price";

export interface VendorReview {
  id: number;
  menu_item_id: number;
  dish_name: string;
  rating: number;
  comment: string;
  created_at: string;
  sentiment: Sentiment;
  aspects: Partial<Record<ReviewAspect, Sentiment>>;
}

export interface VendorReviewPage {
  items: VendorReview[];
  total: number;
  offset: number;
  limit: number;
}

export interface VendorReviewQuery extends PaginationQuery {
  days?: number;
  sentiment?: Sentiment;
  aspect?: ReviewAspect;
}

export interface AspectInsight {
  aspect: ReviewAspect;
  label: string;
  mentions: number;
  positive: number;
  neutral: number;
  negative: number;
  negative_rate: number;
}

export interface ReviewInsights {
  days: number | null;
  total: number;
  average_rating: number | null;
  sentiments: Record<Sentiment, number>;
  aspects: AspectInsight[];
  actions: {
    aspect: ReviewAspect;
    label: string;
    priority: "high" | "watch";
    reason: string;
    advice: string;
    quotes: string[];
  }[];
  dishes: {
    menu_item_id: number;
    name: string;
    reviews: number;
    negative: number;
    average_rating: number;
  }[];
  ai_configured: boolean;
  analyzed_by_ai: number;
}

export interface AnalyzeResult {
  analyzed: number;
  by_ai: number;
  ai_configured: boolean;
}
