import { useRef, useState, type FormEvent } from "react";
import { LocateFixed, MapPin, X } from "lucide-react";
import ModalDialog from "./ModalDialog";
import { useLocation } from "../../hooks/useLocation";
import { parseCoordinates } from "../../utils/locationValidation";

const inputClass =
  "w-full rounded-xl border border-gray-200 bg-white px-4 py-3 text-sm text-ink outline-none transition focus:border-navy focus:ring-2 focus:ring-brand/60";

/**
 * Chọn vị trí giao: định vị trình duyệt hoặc nhập tọa độ thủ công.
 * Dự án chưa có tra cứu địa chỉ tự động nên không giả lập ô tìm địa chỉ.
 */
export default function AddressModal({ onClose }: { onClose: () => void }) {
  const { location, locating, error, locate, choose, clear } = useLocation();
  const [label, setLabel] = useState(location?.label ?? "");
  const [latitude, setLatitude] = useState(
    location ? String(location.latitude) : "",
  );
  const [longitude, setLongitude] = useState(
    location ? String(location.longitude) : "",
  );
  const [errors, setErrors] = useState<{
    latitude?: string;
    longitude?: string;
  }>({});
  const latRef = useRef<HTMLInputElement>(null);
  const lngRef = useRef<HTMLInputElement>(null);

  function submit(event: FormEvent) {
    event.preventDefault();
    const result = parseCoordinates(latitude, longitude);
    setErrors(result.errors);
    if (!result.point) {
      (result.errors.latitude ? latRef : lngRef).current?.focus();
      return;
    }
    choose({ ...result.point, label: label.trim() || "Vị trí đã chọn" });
    onClose();
  }

  return (
    <ModalDialog
      onClose={onClose}
      labelledBy="vv-address-title"
      className="vv-pop fixed inset-0 m-auto h-fit max-h-[90vh] w-[calc(100%-2rem)] max-w-lg overflow-y-auto rounded-2xl bg-white p-0 shadow-2xl"
    >
      <div className="flex items-start justify-between gap-4 border-b border-gray-100 px-6 py-5">
        <div>
          <h2 id="vv-address-title" className="text-lg font-bold text-navy">
            Giao đến đâu?
          </h2>
          <p className="mt-1 text-sm text-muted">
            Vị trí dùng để tìm quán phục vụ được trong bán kính 5 km và chỉ giữ
            trong trang đang mở.
          </p>
        </div>
        <button
          type="button"
          onClick={onClose}
          aria-label="Đóng chọn vị trí"
          className="rounded-full p-2 text-muted transition hover:bg-gray-100 hover:text-ink"
        >
          <X className="h-5 w-5" aria-hidden />
        </button>
      </div>

      <div className="space-y-5 px-6 py-5">
        <button
          type="button"
          onClick={locate}
          disabled={locating}
          className="flex w-full items-center justify-center gap-2 rounded-full bg-brand px-5 py-3 text-sm font-bold text-navy shadow-sm transition hover:bg-brand-dark disabled:opacity-60"
        >
          <LocateFixed className="h-5 w-5" aria-hidden />
          {locating ? "Đang định vị…" : "Dùng vị trí hiện tại"}
        </button>
        {error && (
          <p
            role="alert"
            className="rounded-xl bg-red-50 px-4 py-3 text-sm text-red-700"
          >
            {error}
          </p>
        )}
        {location && (
          <div
            role="status"
            className="flex items-center gap-3 rounded-xl bg-emerald-50 px-4 py-3 text-sm"
          >
            <MapPin className="h-5 w-5 shrink-0 text-success" aria-hidden />
            <div className="min-w-0 flex-1">
              <p className="truncate font-semibold text-ink">
                {location.label}
              </p>
              <p className="text-xs text-muted">
                {location.latitude.toFixed(5)}, {location.longitude.toFixed(5)}
              </p>
            </div>
            <button
              type="button"
              onClick={() => {
                clear();
                setLabel("");
                setLatitude("");
                setLongitude("");
              }}
              className="text-xs font-semibold text-red-600 hover:underline"
            >
              Xóa vị trí
            </button>
          </div>
        )}

        <div className="flex items-center gap-3 text-xs font-semibold uppercase tracking-wider text-muted">
          <span className="h-px flex-1 bg-gray-200" />
          hoặc nhập thủ công
          <span className="h-px flex-1 bg-gray-200" />
        </div>

        <form onSubmit={submit} noValidate className="space-y-4">
          <p className="text-xs text-muted">
            Chưa có tra cứu địa chỉ tự động. Bạn có thể lấy tọa độ từ bản đồ rồi
            nhập tại đây; tên địa điểm chỉ để bạn dễ nhận biết.
          </p>
          <div>
            <label
              htmlFor="vv-location-label"
              className="mb-1.5 text-sm font-semibold text-ink"
            >
              Tên địa điểm (không bắt buộc)
            </label>
            <input
              id="vv-location-label"
              value={label}
              maxLength={160}
              onChange={(event) => setLabel(event.target.value)}
              placeholder="Ví dụ: Cổng trường, Ký túc xá…"
              className={inputClass}
            />
          </div>
          <div className="grid gap-4 sm:grid-cols-2">
            <div>
              <label
                htmlFor="vv-latitude"
                className="mb-1.5 text-sm font-semibold text-ink"
              >
                Vĩ độ
              </label>
              <input
                id="vv-latitude"
                ref={latRef}
                inputMode="decimal"
                value={latitude}
                onChange={(event) => {
                  setLatitude(event.target.value);
                  setErrors((prev) => ({ ...prev, latitude: undefined }));
                }}
                placeholder="21.0285"
                aria-invalid={Boolean(errors.latitude)}
                aria-describedby={
                  errors.latitude ? "vv-latitude-error" : undefined
                }
                className={inputClass}
              />
              {errors.latitude && (
                <p id="vv-latitude-error" className="mt-1 text-xs text-danger">
                  {errors.latitude}
                </p>
              )}
            </div>
            <div>
              <label
                htmlFor="vv-longitude"
                className="mb-1.5 text-sm font-semibold text-ink"
              >
                Kinh độ
              </label>
              <input
                id="vv-longitude"
                ref={lngRef}
                inputMode="decimal"
                value={longitude}
                onChange={(event) => {
                  setLongitude(event.target.value);
                  setErrors((prev) => ({ ...prev, longitude: undefined }));
                }}
                placeholder="105.8542"
                aria-invalid={Boolean(errors.longitude)}
                aria-describedby={
                  errors.longitude ? "vv-longitude-error" : undefined
                }
                className={inputClass}
              />
              {errors.longitude && (
                <p id="vv-longitude-error" className="mt-1 text-xs text-danger">
                  {errors.longitude}
                </p>
              )}
            </div>
          </div>
          <button
            type="submit"
            className="w-full rounded-full bg-navy px-5 py-3 text-sm font-bold text-white transition hover:bg-navy-600"
          >
            Dùng tọa độ này
          </button>
        </form>
      </div>
    </ModalDialog>
  );
}
