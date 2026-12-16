import { CircleAlert, Eye, MessageSquareText, Sparkles } from "lucide-react";
import { useCallback, useState } from "react";
import { Link } from "react-router-dom";
import {
  analyzeVendorReviews,
  getReviewInsights,
  listVendorReviews,
} from "../../api/vendor";
import { ApiError, errorMessage } from "../../api/client";
import StatTile from "../../components/charts/StatTile";
import { useAuth } from "../../hooks/useAuth";
import { usePublicData } from "../../hooks/usePublicData";
import type {
  AspectInsight,
  ReviewAspect,
  ReviewInsights,
  Sentiment,
} from "../../types/reviewInsights";
import { percent } from "../../utils/insights";
import "../insights.css";
import "./reviews.css";

const PAGE_SIZE = 10;
const PERIODS = [
  { label: "30 ngày", days: 30 },
  { label: "90 ngày", days: 90 },
  { label: "Tất cả", days: undefined },
];
const SENTIMENTS: { value: Sentiment; label: string; badge: string }[] = [
  { value: "positive", label: "Khen", badge: "good" },
  { value: "neutral", label: "Trung tính", badge: "" },
  { value: "negative", label: "Chê", badge: "critical" },
];
const ASPECT_LABELS: Record<ReviewAspect, string> = {
  taste: "Hương vị",
  portion: "Khẩu phần",
  packaging: "Đóng gói",
  delivery: "Giao hàng",
  price: "Giá cả",
};
const sentimentOf = (value: Sentiment) =>
  SENTIMENTS.find((item) => item.value === value)!;
const score = (value: number | null) =>
  value === null
    ? "—"
    : `${value.toLocaleString("vi-VN", { maximumFractionDigits: 2 })}/5`;

export default function ReviewsPage() {
  const { user } = useAuth();
  return user ? <Reviews key={user.id} /> : null;
}

function Reviews() {
  const [days, setDays] = useState<number | undefined>(90);
  const [aspect, setAspect] = useState<ReviewAspect>();
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState("");
  const load = useCallback(
    (signal: AbortSignal) => getReviewInsights(days, { signal }),
    [days],
  );
  const result = usePublicData(load);
  const missing =
    result.error instanceof ApiError && result.error.status === 404;

  async function analyze() {
    setBusy(true);
    setNotice("");
    try {
      const done = await analyzeVendorReviews();
      setNotice(
        done.analyzed === 0
          ? "Mọi nhận xét đã được phân tích."
          : done.by_ai > 0
            ? `Đã phân tích ${done.analyzed} nhận xét, ${done.by_ai} bằng Gemini.`
            : `Đã phân tích ${done.analyzed} nhận xét bằng bộ từ điển${done.ai_configured ? " vì Gemini chưa phản hồi" : ""}.`,
      );
      result.retry();
    } catch (error) {
      setNotice(errorMessage(error));
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="insights-page">
      <Link className="insights-back" to="/vendor/dashboard">
        ← Tổng quan quán
      </Link>
      <span className="eyebrow">
        <MessageSquareText size={15} aria-hidden /> VỊ VIỆT · PHÂN TÍCH ĐÁNH GIÁ
      </span>
      <h1>Khách nói gì về quán</h1>
      <p>
        Hệ thống đọc từng nhận xét, tách điều khách khen và chê, rồi gợi ý việc
        nên làm trước.
      </p>
      <div className="insights-filters" role="group" aria-label="Khoảng xem">
        {PERIODS.map((period) => (
          <button
            key={period.label}
            type="button"
            className="insights-chip"
            aria-pressed={days === period.days}
            onClick={() => setDays(period.days)}
          >
            {period.label}
          </button>
        ))}
        <button
          type="button"
          disabled={busy || missing || result.loading}
          onClick={() => void analyze()}
        >
          <Sparkles size={16} aria-hidden />{" "}
          {busy ? "Đang phân tích…" : "Phân tích nhận xét mới"}
        </button>
      </div>
      {notice && (
        <p role="status" className="insights-note">
          {notice}
        </p>
      )}
      {result.loading ? (
        <p role="status">Đang đọc nhận xét…</p>
      ) : missing ? (
        <div className="insights-panel">
          <h2>Chưa có quán</h2>
          <p>Tạo hồ sơ quán trước khi xem đánh giá.</p>
          <Link className="button" to="/vendor/profile">
            Tạo hồ sơ quán
          </Link>
        </div>
      ) : result.error ? (
        <div className="insights-panel">
          <h2>Chưa tải được đánh giá</h2>
          <p role="alert">{errorMessage(result.error)}</p>
          <button type="button" onClick={result.retry}>
            Thử lại
          </button>
        </div>
      ) : result.data?.total === 0 ? (
        <div className="insights-panel">
          <h2>Chưa có đánh giá trong khoảng này</h2>
          <p>Khách có thể đánh giá từng món sau khi đơn hoàn tất.</p>
        </div>
      ) : (
        result.data && (
          <>
            <Summary
              data={result.data}
              selected={aspect}
              onSelect={(value) =>
                setAspect(value === aspect ? undefined : value)
              }
            />
            <ReviewList
              key={`${days}-${aspect}`}
              days={days}
              aspect={aspect}
              onClear={() => setAspect(undefined)}
            />
          </>
        )
      )}
    </section>
  );
}

function Summary({
  data,
  selected,
  onSelect,
}: {
  data: ReviewInsights;
  selected?: ReviewAspect;
  onSelect: (aspect: ReviewAspect) => void;
}) {
  return (
    <>
      <div className="insights-tiles">
        <StatTile title="Lượt đánh giá" value={String(data.total)}>
          {data.analyzed_by_ai > 0
            ? `${data.analyzed_by_ai} nhận xét do Gemini đọc`
            : "Đọc bằng bộ từ điển tiếng Việt"}
        </StatTile>
        <StatTile title="Điểm trung bình" value={score(data.average_rating)} />
        {SENTIMENTS.filter((item) => item.value !== "neutral").map((item) => (
          <StatTile
            key={item.value}
            title={`Nhận xét ${item.label.toLowerCase()}`}
            value={percent(data.sentiments[item.value] / data.total)}
          >
            {data.sentiments[item.value]}/{data.total} đánh giá
          </StatTile>
        ))}
      </div>
      <div className="insights-panel">
        <h2>Việc nên làm</h2>
        {data.actions.length === 0 ? (
          <p>Chưa có khía cạnh nào bị chê trong khoảng này.</p>
        ) : (
          <ol className="review-actions">
            {data.actions.map((action) => (
              <li key={action.aspect}>
                <div className="review-action-head">
                  <h3>{action.label}</h3>
                  <span
                    className={`insights-badge ${action.priority === "high" ? "critical" : "warning"}`}
                  >
                    {action.priority === "high" ? (
                      <CircleAlert size={14} aria-hidden />
                    ) : (
                      <Eye size={14} aria-hidden />
                    )}
                    {action.priority === "high" ? "Ưu tiên xử lý" : "Theo dõi"}
                  </span>
                  <span className="review-reason">{action.reason}</span>
                </div>
                <p>{action.advice}</p>
                {action.quotes.map((quote) => (
                  <blockquote key={quote}>{quote}</blockquote>
                ))}
              </li>
            ))}
          </ol>
        )}
      </div>
      <div className="insights-columns">
        <div className="insights-panel">
          <h2>Khách nhắc tới điều gì</h2>
          <p>Chọn một khía cạnh để xem nhận xét liên quan.</p>
          {data.aspects.length === 0 ? (
            <p>Các nhận xét chưa nhắc tới khía cạnh cụ thể.</p>
          ) : (
            <AspectChart
              aspects={data.aspects}
              selected={selected}
              onSelect={onSelect}
            />
          )}
        </div>
        <div className="insights-panel">
          <h2>Món cần xem lại</h2>
          {data.dishes.length === 0 ? (
            <p>Chưa có món nào bị chê.</p>
          ) : (
            <div className="insights-table-wrap">
              <table className="insights-table">
                <thead>
                  <tr>
                    <th>Món</th>
                    <th className="num">Lượt chê</th>
                    <th className="num">Điểm TB</th>
                  </tr>
                </thead>
                <tbody>
                  {data.dishes.map((dish) => (
                    <tr key={dish.menu_item_id}>
                      <td>{dish.name}</td>
                      <td className="num">
                        {dish.negative}/{dish.reviews}
                      </td>
                      <td className="num">{score(dish.average_rating)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      </div>
    </>
  );
}

function AspectChart({
  aspects,
  selected,
  onSelect,
}: {
  aspects: AspectInsight[];
  selected?: ReviewAspect;
  onSelect: (aspect: ReviewAspect) => void;
}) {
  const largest = Math.max(...aspects.map((item) => item.mentions));
  return (
    <>
      <ul className="aspect-legend" aria-hidden>
        {SENTIMENTS.map((item) => (
          <li key={item.value}>
            <i className={item.value} /> {item.label}
          </li>
        ))}
      </ul>
      <div className="aspect-chart">
        {aspects.map((item) => (
          <button
            key={item.aspect}
            type="button"
            aria-pressed={selected === item.aspect}
            aria-label={`${item.label}: ${item.positive} khen, ${item.neutral} trung tính, ${item.negative} chê`}
            onClick={() => onSelect(item.aspect)}
          >
            <span>{item.label}</span>
            <span className="aspect-track">
              <span
                className="aspect-bar"
                style={{ width: `${(item.mentions / largest) * 100}%` }}
              >
                {SENTIMENTS.map(
                  ({ value }) =>
                    item[value] > 0 && (
                      <i
                        key={value}
                        className={value}
                        style={{ flexGrow: item[value] }}
                      >
                        {item[value]}
                      </i>
                    ),
                )}
              </span>
            </span>
          </button>
        ))}
      </div>
    </>
  );
}

function ReviewList({
  days,
  aspect,
  onClear,
}: {
  days?: number;
  aspect?: ReviewAspect;
  onClear: () => void;
}) {
  const [sentiment, setSentiment] = useState<Sentiment>();
  const [offset, setOffset] = useState(0);
  const load = useCallback(
    (signal: AbortSignal) =>
      listVendorReviews(
        { days, aspect, sentiment, offset, limit: PAGE_SIZE },
        { signal },
      ),
    [days, aspect, sentiment, offset],
  );
  const result = usePublicData(load);
  const page = result.data;

  function filter(value?: Sentiment) {
    setSentiment(value);
    setOffset(0);
  }

  return (
    <div className="insights-panel">
      <h2>
        {aspect
          ? `Nhận xét về ${ASPECT_LABELS[aspect].toLowerCase()}`
          : "Tất cả nhận xét"}
      </h2>
      <div className="insights-filters" role="group" aria-label="Lọc cảm xúc">
        <button
          type="button"
          className="insights-chip"
          aria-pressed={!sentiment}
          onClick={() => filter()}
        >
          Tất cả
        </button>
        {SENTIMENTS.map((item) => (
          <button
            key={item.value}
            type="button"
            className="insights-chip"
            aria-pressed={sentiment === item.value}
            onClick={() => filter(item.value)}
          >
            {item.label}
          </button>
        ))}
        {aspect && (
          <button type="button" onClick={onClear}>
            Bỏ lọc khía cạnh
          </button>
        )}
      </div>
      {result.loading ? (
        <p role="status">Đang tải nhận xét…</p>
      ) : result.error ? (
        <p role="alert">{errorMessage(result.error)}</p>
      ) : !page || page.items.length === 0 ? (
        <p>Không có nhận xét phù hợp.</p>
      ) : (
        <>
          <ul className="review-list">
            {page.items.map((review) => (
              <li key={review.id}>
                <div className="review-action-head">
                  <strong>{review.dish_name}</strong>
                  <span>{review.rating}/5 sao</span>
                  <time dateTime={review.created_at}>
                    {new Date(review.created_at).toLocaleDateString("vi-VN", {
                      timeZone: "Asia/Ho_Chi_Minh",
                    })}
                  </time>
                </div>
                <p>{review.comment || "Khách không viết nhận xét."}</p>
                <div className="review-tags">
                  {(
                    Object.entries(review.aspects) as [
                      ReviewAspect,
                      Sentiment,
                    ][]
                  ).map(([name, value]) => (
                    <span
                      key={name}
                      className={`insights-badge ${sentimentOf(value).badge}`}
                    >
                      {ASPECT_LABELS[name]}: {sentimentOf(value).label}
                    </span>
                  ))}
                </div>
              </li>
            ))}
          </ul>
          <div className="insights-pagination">
            <button
              type="button"
              disabled={offset === 0}
              onClick={() => setOffset(offset - PAGE_SIZE)}
            >
              Trang trước
            </button>
            <span>
              {offset + 1}–{offset + page.items.length} / {page.total}
            </span>
            <button
              type="button"
              disabled={offset + PAGE_SIZE >= page.total}
              onClick={() => setOffset(offset + PAGE_SIZE)}
            >
              Trang sau
            </button>
          </div>
        </>
      )}
    </div>
  );
}
