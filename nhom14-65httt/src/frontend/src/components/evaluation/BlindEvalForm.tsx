import { useRef, useState, type FormEvent } from "react";
import { Check, X } from "lucide-react";
import { errorMessage } from "../../api/client";
import { submitEvaluation } from "../../api/recommendations";
import type { EvaluationSheet } from "../../types/recommendation";
import { formatPrice } from "../../utils/catalog";
import { formatDistance } from "../../utils/storefront";

export default function BlindEvalForm({
  sheet,
  onSaved,
}: {
  sheet: EvaluationSheet;
  onSaved: () => void;
}) {
  const [answers, setAnswers] = useState<Record<number, boolean>>({});
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const lock = useRef(false);
  const count = Object.keys(answers).length;
  const complete = count === sheet.items.length;

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (!complete || lock.current) return;
    lock.current = true;
    setSaving(true);
    setError("");
    try {
      await submitEvaluation(
        sheet.evaluation_id,
        sheet.items.map(({ menu_item_id }) => ({
          menu_item_id,
          relevant: answers[menu_item_id],
        })),
      );
      onSaved();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      lock.current = false;
      setSaving(false);
    }
  }

  return (
    <form onSubmit={submit}>
      {sheet.is_preview && (
        <p className="eval-preview">
          Phiếu chạy thử · Không tính vào kết quả chính thức.
        </p>
      )}
      <div className="eval-list">
        {sheet.items.map((item) => (
          <fieldset
            key={item.menu_item_id}
            disabled={saving}
            className="eval-item"
          >
            <legend>{item.dish_name}</legend>
            <p>
              {item.restaurant_name} · {formatDistance(item.distance_km)}
            </p>
            <strong>{formatPrice(item.price)}</strong>
            <div className="eval-choices">
              {[true, false].map((value) => (
                <label key={String(value)}>
                  <input
                    type="radio"
                    name={`dish-${item.menu_item_id}`}
                    required
                    checked={answers[item.menu_item_id] === value}
                    onChange={() =>
                      setAnswers((prev) => ({
                        ...prev,
                        [item.menu_item_id]: value,
                      }))
                    }
                  />
                  <span>
                    {value ? (
                      <Check size={17} aria-hidden />
                    ) : (
                      <X size={17} aria-hidden />
                    )}
                    {value ? "Phù hợp" : "Không phù hợp"}
                  </span>
                </label>
              ))}
            </div>
          </fieldset>
        ))}
      </div>
      <footer className="eval-submit">
        {error && (
          <p role="alert" className="search-error">
            {error}
          </p>
        )}
        <div>
          <strong aria-live="polite">
            Đã chấm {count}/{sheet.items.length} món
          </strong>
          <progress
            aria-label="Tiến độ đánh giá"
            value={count}
            max={sheet.items.length}
          />
        </div>
        <button className="button" type="submit" disabled={!complete || saving}>
          {saving ? "Đang gửi…" : "Gửi đánh giá"}
        </button>
      </footer>
    </form>
  );
}
