import { useTracking } from "../../hooks/useTracking";
import { useState } from "react";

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
        {([1, 0] as const).map((value) => (
          <button
            key={value}
            type="button"
            disabled={Boolean(receipt)}
            aria-pressed={receipt?.value === value}
            onClick={() =>
              setFailed(!tracking.feedback(requestId, menuItemId, value))
            }
            className="min-h-12 rounded-full border border-gray-300 px-3 text-xs font-semibold text-navy transition hover:border-brand hover:bg-brand-soft focus-visible:outline focus-visible:outline-2 disabled:opacity-60"
          >
            {value ? "Phù hợp" : "Chưa phù hợp"}
          </button>
        ))}
      </div>
      {failed && (
        <p role="alert" className="mt-2 text-xs text-red-700">
          Chưa lưu được phản hồi. Hãy kiểm tra kết nối rồi thử lại.
        </p>
      )}
      {receipt && (
        <p role="status" className="mt-2 text-xs text-muted">
          {receipt.state === "sent"
            ? "Đã ghi nhận phản hồi của bạn."
            : receipt.state === "queued"
              ? "Phản hồi đang chờ gửi khi có kết nối."
              : "Chưa gửi được phản hồi. Hãy tải lại danh sách gợi ý."}
        </p>
      )}
    </div>
  );
}
