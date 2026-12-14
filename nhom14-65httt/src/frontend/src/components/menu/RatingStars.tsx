import { Star } from "lucide-react";
import { formatRating } from "../../utils/catalog";
import "./ratingStars.css";

/** Điểm trung bình có thể lẻ, mỗi sao được tô theo đúng phần điểm còn lại. */
export default function RatingStars({ rating }: { rating: number }) {
  return (
    <span
      className="rating-stars"
      role="img"
      aria-label={`${formatRating(rating)} trên 5 sao`}
    >
      {[0, 1, 2, 3, 4].map((index) => {
        const fill = Math.min(1, Math.max(0, rating - index));
        return (
          <span className="rating-star" key={index} aria-hidden>
            <Star fill="currentColor" strokeWidth={1.5} />
            <Star
              className="rating-star-fill"
              fill="currentColor"
              strokeWidth={1.5}
              style={{ clipPath: `inset(0 ${(1 - fill) * 100}% 0 0)` }}
            />
          </span>
        );
      })}
    </span>
  );
}
