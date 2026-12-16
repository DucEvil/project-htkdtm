import { useState } from "react";
import { Check } from "lucide-react";
import { useTracking } from "../../hooks/useTracking";

const feedbackLabel = (value: 0 | 1) => (value ? "Phù hợp" : "Chưa phù hợp");

export default function FeedbackButtons({
  requestId,
  menuItemId,
}: {
  requestId: string;
  menuItemId: number;
}) {
  const tracking = useTracking();
  const [failed, setFailed] = useState(false);
  if (!tracking) return null;
  const receipt = tracking.feedbackState(requestId, menuItemId);
  const locked = Boolean(receipt);
  return (
    <div className="mt-3 border-t border-gray-100 pt-3">
      <p className="text-xs font-semibold text-navy">
        Gợi ý này có hợp khẩu vị bạn?
      </p>
      <div
        className="mt-2 flex flex-wrap gap-2"
        role="group"
        aria-label="Phản hồi độ phù hợp"
      >
        {([1, 0] as const).map((value) => {
          const selected = receipt?.value === value;
          const style = selected
            ? value === 1
              ? "border-emerald-700 bg-emerald-700 text-white shadow-sm"
              : "border-rose-700 bg-rose-700 text-white shadow-sm"
            : locked
              ? "border-gray-200 bg-gray-50 text-gray-400 opacity-50"
              : "border-gray-300 bg-white text-navy hover:border-brand hover:bg-brand-soft";
          return (
            <button
              key={value}
              type="button"
              disabled={locked}
              aria-pressed={selected}
              data-selected={selected ? "true" : "false"}
              onClick={() =>
                setFailed(!tracking.feedback(requestId, menuItemId, value))
              }
              className={`inline-flex min-h-12 items-center gap-1.5 rounded-full border px-3 text-xs font-semibold transition focus-visible:outline focus-visible:outline-2 disabled:cursor-default ${style}`}
            >
              {selected && (
                <Check className="h-3.5 w-3.5 shrink-0" aria-hidden />
              )}
              {feedbackLabel(value)}
            </button>
          );
        })}
      </div>
      {failed && (
        <p role="alert" className="mt-2 text-xs text-red-700">
          Chưa lưu được phản hồi. Hãy kiểm tra kết nối rồi thử lại.
        </p>
      )}
      {receipt && (
        <p
          role="status"
          className="mt-2 flex flex-wrap items-center gap-x-1.5 text-xs text-muted"
        >
          {receipt.value !== undefined && (
            <span className="font-semibold text-navy">
              Đã chọn: {feedbackLabel(receipt.value)}.
            </span>
          )}
          <span>
            {receipt.state === "sent"
              ? "Đã ghi nhận phản hồi của bạn."
              : receipt.state === "queued"
                ? "Phản hồi đang chờ gửi khi có kết nối."
                : "Chưa gửi được phản hồi. Hãy tải lại danh sách gợi ý."}
          </span>
        </p>
      )}
    </div>
  );
}
