export interface SearchLocation {
  latitude: number;
  longitude: number;
  label: string;
  source?: "address" | "map";
}

export const LOCATION_STORAGE_KEY = "viviet.location.v1";

function isValidLocation(value: unknown): value is SearchLocation {
  if (!value || typeof value !== "object") return false;
  const point = value as Record<string, unknown>;
  if (
    typeof point.latitude !== "number" ||
    !Number.isFinite(point.latitude) ||
    point.latitude < -90 ||
    point.latitude > 90
  )
    return false;
  if (
    typeof point.longitude !== "number" ||
    !Number.isFinite(point.longitude) ||
    point.longitude < -180 ||
    point.longitude > 180
  )
    return false;
  if (
    typeof point.label !== "string" ||
    !point.label.trim() ||
    point.label.length > 240
  )
    return false;
  if (
    point.source !== undefined &&
    point.source !== "address" &&
    point.source !== "map"
  )
    return false;
  return true;
}

/** Đọc vị trí đã chọn trong phiên mở tab hiện tại; dữ liệu lỗi hoặc storage bị chặn sẽ trả null. */
export function readStoredLocation(): SearchLocation | null {
  try {
    const raw = window.sessionStorage.getItem(LOCATION_STORAGE_KEY);
    if (!raw || raw.length > 2048) return null;
    const parsed: unknown = JSON.parse(raw);
    if (!isValidLocation(parsed)) return null;
    return {
      latitude: parsed.latitude,
      longitude: parsed.longitude,
      label: parsed.label.trim(),
      ...(parsed.source ? { source: parsed.source } : {}),
    };
  } catch {
    return null;
  }
}

/** Lưu hoặc xóa vị trí trong sessionStorage của tab hiện tại (không lưu vĩnh viễn sang localStorage). */
export function writeStoredLocation(point: SearchLocation | null): void {
  try {
    if (!point) window.sessionStorage.removeItem(LOCATION_STORAGE_KEY);
    else
      window.sessionStorage.setItem(
        LOCATION_STORAGE_KEY,
        JSON.stringify(point),
      );
  } catch {
    /* Trình duyệt chặn storage: tiếp tục giữ vị trí trong bộ nhớ. */
  }
}

export function parseCoordinates(latitude: string, longitude: string) {
  const lat = Number(latitude),
    lng = Number(longitude);
  const decimal = /^[+-]?(?:\d+(?:\.\d*)?|\.\d+)$/;
  const errors: { latitude?: string; longitude?: string } = {};
  if (
    !decimal.test(latitude.trim()) ||
    !Number.isFinite(lat) ||
    lat < -90 ||
    lat > 90
  )
    errors.latitude = "Vĩ độ cần là số từ -90 đến 90.";
  if (
    !decimal.test(longitude.trim()) ||
    !Number.isFinite(lng) ||
    lng < -180 ||
    lng > 180
  )
    errors.longitude = "Kinh độ cần là số từ -180 đến 180.";
  return {
    errors,
    point: Object.keys(errors).length
      ? null
      : { latitude: lat, longitude: lng },
  };
}
