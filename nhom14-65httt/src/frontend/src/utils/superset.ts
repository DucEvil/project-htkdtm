export const LOCAL_SUPERSET_URL =
  "http://127.0.0.1:8088/superset/dashboard/vi-viet/";

/** Trả về URL dashboard Apache Superset hợp lệ (http/https). Khi chạy dev chưa cấu hình sẽ dùng cổng local 8088. */
export function resolveSupersetUrl(
  configured: string | undefined = import.meta.env.VITE_SUPERSET_URL,
  isDev: boolean = import.meta.env.DEV,
): string | null {
  const raw = (configured ?? "").trim();
  if (raw) {
    try {
      const parsed = new URL(raw);
      if (parsed.protocol === "https:" || parsed.protocol === "http:") {
        return parsed.toString();
      }
    } catch {
      return null;
    }
    return null;
  }
  return isDev ? LOCAL_SUPERSET_URL : null;
}

