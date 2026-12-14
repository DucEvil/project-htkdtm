import { useEffect, useRef, useState } from "react";
import { MapPin } from "lucide-react";
import type { SearchLocation } from "../../utils/locationValidation";
import "leaflet/dist/leaflet.css";

type Props = {
  initial: SearchLocation | null;
  onChoose: (place: SearchLocation) => void;
};

export default function PointMap({ initial, onChoose }: Props) {
  const container = useRef<HTMLDivElement>(null);
  const [point, setPoint] = useState<SearchLocation | null>(null);
  const [status, setStatus] = useState<"loading" | "ready" | "error">(
    "loading",
  );
  useEffect(() => {
    const element = container.current;
    if (!element) return;
    let disposed = false;
    let map: import("leaflet").Map | undefined;
    let observer: ResizeObserver | undefined;
    const timeout = window.setTimeout(() => setStatus("error"), 12000);
    void import("leaflet")
      .then((L) => {
        if (disposed) return;
        const view = L.map(element, {
          scrollWheelZoom: false,
          zoomControl: false,
          zoomAnimation: false,
          fadeAnimation: false,
          minZoom: 3,
          maxZoom: 19,
        });
        map = view;
        // The initial viewport is only a starting point, never a selected address.
        view.setView(
          initial ? [initial.latitude, initial.longitude] : [21.01, 105.8255],
          initial ? 17 : 14,
        );
        L.control
          .zoom({ zoomInTitle: "Phóng to", zoomOutTitle: "Thu nhỏ" })
          .addTo(view);
        view.attributionControl.setPrefix(false);
        const tiles = L.tileLayer(
          "https://tile.openstreetmap.org/{z}/{x}/{y}.png",
          {
            attribution:
              '© <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noopener noreferrer">OpenStreetMap contributors</a>',
            maxZoom: 19,
            updateWhenIdle: true,
          },
        );
        tiles
          .on("load", () => {
            if (disposed) return;
            window.clearTimeout(timeout);
            setStatus(
              element.querySelector(".leaflet-tile-loaded") ? "ready" : "error",
            );
          })
          .addTo(view);
        function pin() {
          const { lat, lng } = view.getCenter().wrap();
          setPoint({
            latitude: +lat.toFixed(6),
            longitude: +lng.toFixed(6),
            label: "Điểm đã ghim",
            source: "map",
          });
        }
        // Resize and zoom also emit moveend. Only deliberate navigation selects a point.
        let moved = false;
        let zooming = false;
        view.on("zoomstart", () => {
          zooming = true;
        });
        view.on("movestart", () => {
          moved = !zooming;
          setPoint(null);
        });
        view.on("moveend", () => {
          if (moved) pin();
          moved = false;
          zooming = false;
        });
        view.on("click", (e) => {
          view.panTo(e.latlng, { animate: false });
          pin();
        });
        observer = new ResizeObserver(() =>
          view.invalidateSize({ animate: false }),
        );
        observer.observe(element);
      })
      .catch(() => {
        if (!disposed) setStatus("error");
      });
    return () => {
      disposed = true;
      window.clearTimeout(timeout);
      observer?.disconnect();
      map?.off().remove();
    };
  }, [initial]);
  return (
    <div className="point-map">
      <p>
        Kéo bản đồ, dùng phím mũi tên hoặc chạm vào điểm cần chọn để đặt ghim.
      </p>
      <div className="point-frame">
        <div
          ref={container}
          className="point-canvas"
          role="region"
          aria-label="Bản đồ chọn vị trí"
        />
        <MapPin size={36} aria-hidden className="point-pin" />
      </div>
      <p role="status">
        {status === "error"
          ? "Không tải được bản đồ. Bạn vẫn có thể tra địa chỉ hoặc nhập tọa độ."
          : status === "loading"
            ? "Đang tải bản đồ…"
            : point
              ? `${point.latitude}, ${point.longitude}`
              : "Hãy di chuyển ghim để chọn điểm."}
      </p>
      <button
        type="button"
        className="place-save"
        disabled={!point || status !== "ready"}
        onClick={() => point && onChoose(point)}
      >
        Dùng điểm đã ghim
      </button>
    </div>
  );
}
