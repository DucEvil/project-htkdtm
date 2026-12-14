import { useEffect, useId, useRef, useState, type FormEvent } from "react";
import { MapPinned, MapPin, Search } from "lucide-react";
import { findPlaces } from "../../api/geocoding";
import { useLocation } from "../../hooks/useLocation";
import type { SearchLocation } from "../../utils/locationValidation";
import PointMap from "./PointMap";
import "./placePicker.css";

export default function PlacePicker({ onChosen }: { onChosen?: () => void }) {
  const { location, choose } = useLocation();
  const id = useId();
  const [query, setQuery] = useState("");
  const [results, setResults] = useState<SearchLocation[]>([]);
  const [message, setMessage] = useState("");
  const [loading, setLoading] = useState(false);
  const [showMap, setShowMap] = useState(false);
  const active = useRef<AbortController | null>(null);
  useEffect(
    () => () => {
      active.current?.abort();
      active.current = null;
    },
    [],
  );

  function reset() {
    active.current?.abort();
    active.current = null;
    setResults([]);
    setMessage("");
    setLoading(false);
  }
  function select(place: SearchLocation) {
    reset();
    setShowMap(false);
    setQuery("");
    choose(place);
    onChosen?.();
  }
  async function submit(event: FormEvent) {
    event.preventDefault();
    if (active.current) return;
    reset();
    if (query.trim().length < 3) {
      setMessage("Nhập ít nhất 3 ký tự để tra cứu.");
      return;
    }
    setShowMap(false);
    const controller = new AbortController();
    active.current = controller;
    setLoading(true);
    const timeout = window.setTimeout(() => controller.abort(), 10000);
    try {
      const places = await findPlaces(query, controller.signal);
      if (active.current !== controller) return;
      setResults(places);
      if (!places.length)
        setMessage(
          "Chưa tìm thấy địa điểm. Hãy thêm tên quận, tỉnh hoặc thành phố.",
        );
    } catch {
      if (active.current === controller)
        setMessage(
          "Chưa tra được địa chỉ. Hãy thử lại, ghim trên bản đồ hoặc nhập tọa độ.",
        );
    } finally {
      window.clearTimeout(timeout);
      if (active.current === controller) {
        active.current = null;
        setLoading(false);
      }
    }
  }

  return (
    <div className="place-picker">
      <form onSubmit={submit} noValidate>
        <label htmlFor={id}>Tìm địa chỉ hoặc địa điểm</label>
        <div className="place-query">
          <input
            id={id}
            value={query}
            maxLength={180}
            autoComplete="off"
            placeholder="Tên đường, trường học…"
            aria-describedby={id + "-note"}
            onChange={(e) => {
              reset();
              setQuery(e.target.value);
            }}
          />
          <button type="submit" aria-label="Tra cứu địa chỉ" disabled={loading}>
            <Search aria-hidden size={20} />
          </button>
        </div>
        <p id={id + "-note"}>
          Khi bấm tra cứu, nội dung tìm sẽ được gửi tới Photon. Tránh nhập thông
          tin riêng tư.
        </p>
      </form>
      <div role="status">
        {loading
          ? "Đang tìm địa điểm…"
          : message ||
            (results.length ? `Chọn một trong ${results.length} địa điểm` : "")}
      </div>
      {results.length > 0 && (
        <div className="place-results">
          {results.map((place) => (
            <button
              type="button"
              key={`${place.latitude},${place.longitude}`}
              onClick={() => select(place)}
            >
              <MapPin size={18} aria-hidden />
              <span>{place.label}</span>
            </button>
          ))}
          <a
            href="https://www.openstreetmap.org/copyright"
            target="_blank"
            rel="noopener noreferrer"
          >
            © OpenStreetMap contributors
          </a>
        </div>
      )}
      <button
        className="place-toggle"
        type="button"
        aria-expanded={showMap}
        onClick={() => {
          reset();
          setShowMap(!showMap);
        }}
      >
        <MapPinned size={18} aria-hidden />
        {showMap ? "Đóng bản đồ" : "Ghim trên bản đồ"}
      </button>
      {showMap ? (
        <PointMap initial={location} onChoose={select} />
      ) : (
        <p>Mở bản đồ sẽ tải khu vực đang xem từ OpenStreetMap.</p>
      )}
    </div>
  );
}
