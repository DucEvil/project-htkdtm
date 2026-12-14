import type { Page } from "./common";

export interface ReviewCreate {
  menu_item_id: number;
  rating: 1 | 2 | 3 | 4 | 5;
  comment?: string;
}

export interface PublicReview {
  id: number;
  rating: ReviewCreate["rating"];
  comment: string;
  created_at: string;
}

export interface PublicReviewPage extends Page<PublicReview> {
  average_rating: number | null;
}

export interface ReviewOut extends PublicReview {
  order_id: number;
  menu_item_id: number;
  snapshot_name: string;
  snapshot_price: number;
}
