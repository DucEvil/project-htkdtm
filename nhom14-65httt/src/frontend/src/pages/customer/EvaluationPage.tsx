import { Notice } from "../../components/common/Feedback";
import { useRef, useState } from "react";
import { Link } from "react-router-dom";
import { Star, CircleCheck, MapPin, Shuffle } from "lucide-react";
import { errorMessage } from "../../api/client";
import {
  getEvaluationProgress,
  startEvaluation,
} from "../../api/recommendations";
import BlindEvalForm from "../../components/evaluation/BlindEvalForm";
import LocationPicker from "../../components/map/LocationPicker";
import { useAuth } from "../../hooks/useAuth";
import { useLocation } from "../../hooks/useLocation";
import { usePublicData } from "../../hooks/usePublicData";
import type { EvaluationSheet } from "../../types/recommendation";
import "./search.css";
import "./evaluation.css";

export default function EvaluationPage() {
  const { user } = useAuth();
  return user ? <Evaluation key={user.id} /> : null;
}

function Evaluation() {
  const { location, locating } = useLocation();
  const progress = usePublicData(getEvaluationProgress);
  const { data } = progress;
  const finished =
    data?.mode === "study" &&
    data.target !== null &&
    data.submitted >= data.target;
  const [sheet, setSheet] = useState<EvaluationSheet | null>(null);
  const [done, setDone] = useState(false);
  const [loading, setLoading] = useState(false);
  const [radius, setRadius] = useState(5);
  const [error, setError] = useState("");
  const lock = useRef(false);
  const heading = useRef<HTMLHeadingElement>(null);

  async function start() {
    if (lock.current || !location || locating) return;
    lock.current = true;
    setLoading(true);
    setError("");
    try {
      const result = await startEvaluation({
        latitude: location.latitude,
        longitude: location.longitude,
        radius_km: radius,
      });
      if (!result.items.length) {
        setError(
          "Chưa có món đủ điều kiện. Bạn có thể đổi vị trí hoặc mở rộng bán kính. Bộ lọc nguyên liệu cần tránh vẫn được áp dụng.",
        );
        return;
      }
      setSheet(result);
      heading.current?.focus();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      lock.current = false;
      setLoading(false);
    }
  }

  return (
    <section
      className="search-page evaluation-page"
      aria-labelledby="evaluation-title"
    >
      <header className="search-heading">
        <span className="eyebrow">
          <Star size={15} aria-hidden /> VỊ VIỆT · ĐÁNH GIÁ GỢI Ý
        </span>
        <h1 id="evaluation-title" ref={heading} tabIndex={-1}>
          {done || finished ? "Cảm ơn bạn đã góp ý!" : "Món nào hợp với bạn?"}
        </h1>
        {!done && !finished && (
          <p>
            Hãy nghĩ đến bữa ăn bạn muốn đặt ngay lúc này. Cân nhắc khẩu vị, giá
            và khoảng cách khi chọn món.
          </p>
        )}
      </header>
      {data?.mode === "study" && data.target !== null && (
        <div className="eval-progress">
          <strong>
            Đã gửi {data.submitted}/{data.target} tình huống
          </strong>
          <div className="eval-steps" aria-hidden>
            {Array.from({ length: data.target }, (_, index) => (
              <span
                key={index}
                className={index < data.submitted ? "filled" : undefined}
              />
            ))}
          </div>
          {!finished && !sheet && (
            <p>
              Mỗi lượt, hãy chọn địa điểm và bán kính phù hợp với một bữa ăn
              khác.
            </p>
          )}
        </div>
      )}
      {progress.error != null && (
        <div className="eval-panel">
          <Notice tone="error">{errorMessage(progress.error)}</Notice>
          <button className="button secondary" onClick={progress.retry}>
            Tải lại tiến độ
          </button>
        </div>
      )}
      {done || finished ? (
        <div className="eval-panel">
          <CircleCheck size={36} aria-hidden />
          <p role="status">
            {finished
              ? "Bạn đã hoàn thành tất cả tình huống của đợt đánh giá này."
              : sheet?.is_preview
                ? "Đã lưu phiếu chạy thử. Phiếu này được tổng hợp riêng."
                : "Đã ghi nhận đánh giá của bạn."}
          </p>
          <div className="button-row">
            <Link className="button" to="/">
              Về trang chủ
            </Link>
            {data && !finished && data.mode !== "scheduled" && (
              <button
                className="button secondary"
                onClick={() => {
                  setSheet(null);
                  setDone(false);
                }}
              >
                Đánh giá tình huống khác
              </button>
            )}
          </div>
        </div>
      ) : sheet ? (
        <BlindEvalForm
          sheet={sheet}
          onSaved={() => {
            setDone(true);
            progress.retry();
            heading.current?.focus();
          }}
        />
      ) : !data ? (
        progress.loading && <p role="status">Đang tải tiến độ…</p>
      ) : data.mode === "scheduled" ? (
        <div className="eval-panel">
          <p role="status">
            Đợt đánh giá chưa bắt đầu. Hãy quay lại theo lịch hẹn của nhóm.
          </p>
          <button className="button secondary" onClick={progress.retry}>
            Kiểm tra lại
          </button>
        </div>
      ) : (
        <div className="eval-setup">
          <div className="eval-panel">
            <h2>
              <Shuffle aria-hidden size={21} /> Cách đánh giá
            </h2>
            {data.mode === "preview" && (
              <p className="eval-preview">
                Đây là lượt chạy thử. Kết quả sẽ được lưu riêng.
              </p>
            )}
            <p>
              Bạn sẽ xem tối đa 10 món theo thứ tự ngẫu nhiên. Mỗi món chỉ xuất
              hiện một lần. Câu trả lời được lưu riêng để so sánh chất lượng gợi
              ý.
            </p>
            <Link to="/onboarding/taste">Khai báo hoặc chỉnh khẩu vị</Link>
            <label htmlFor="eval-radius">Bán kính tìm món</label>
            <select
              id="eval-radius"
              value={radius}
              disabled={loading}
              onChange={(event) => setRadius(Number(event.target.value))}
            >
              {[1, 3, 5, 10].map((km) => (
                <option key={km} value={km}>
                  {km} km
                </option>
              ))}
            </select>
            <p className="eval-point">
              <MapPin size={19} aria-hidden />
              {location?.label || "Chọn vị trí để bắt đầu."}
            </p>
            {error && <Notice tone="error">{error}</Notice>}
            <button
              className="button"
              disabled={!location || loading || locating}
              onClick={start}
            >
              {loading ? "Đang tìm món…" : "Bắt đầu đánh giá"}
            </button>
          </div>
          <fieldset disabled={loading}>
            <LocationPicker />
          </fieldset>
        </div>
      )}
    </section>
  );
}
