import type { SearchLocation } from "../utils/locationValidation";

function record(value: unknown): value is Record<string, unknown> {
  return value !== null && typeof value === "object" && !Array.isArray(value);
}

function part(value: unknown) {
  return typeof value === "string" ? value.trim() : "";
}

export function parsePlaces(data: unknown): SearchLocation[] {
  if (!record(data) || !Array.isArray(data.features)) {
    throw new Error("Phản hồi địa điểm không hợp lệ.");
  }
  const places = new Map<string, SearchLocation>();
  for (const feature of data.features) {
    if (!record(feature)) continue;
    const { geometry, properties: p } = feature;
    if (
      !record(geometry) ||
      geometry.type !== "Point" ||
      !Array.isArray(geometry.coordinates) ||
      !record(p) ||
      part(p.countrycode).toUpperCase() !== "VN"
    )
      continue;
    const [longitude, latitude] = geometry.coordinates;
    if (
      typeof latitude !== "number" ||
      typeof longitude !== "number" ||
      !Number.isFinite(latitude) ||
      !Number.isFinite(longitude) ||
      Math.abs(latitude) > 90 ||
      Math.abs(longitude) > 180
    )
      continue;
    const street = [part(p.housenumber), part(p.street)]
      .filter(Boolean)
      .join(" ");
    const parts = [
      part(p.name),
      street,
      part(p.district),
      part(p.city),
      part(p.state),
    ];
    const label = [...new Set(parts.filter(Boolean))].join(", ");
    if (!label || label.length > 500) continue;
    places.set(`${latitude},${longitude}`, {
      latitude,
      longitude,
      label,
      source: "address",
    });
    if (places.size === 5) break;
  }
  return [...places.values()];
}

/** Public place search is independent from the authenticated Vị Việt API. */
export async function findPlaces(query: string, signal: AbortSignal) {
  const url = new URL(
    import.meta.env.VITE_PHOTON_URL || "https://photon.komoot.io/api/",
  );
  url.search = new URLSearchParams({
    q: query.trim(),
    countrycode: "VN",
    limit: "5",
  }).toString();
  const response = await fetch(url, {
    signal,
    credentials: "omit",
    referrerPolicy: "no-referrer",
    headers: { Accept: "application/json" },
  });
  if (!response.ok) throw new Error("Không thể tra cứu địa điểm.");
  return parsePlaces(await response.json());
}
