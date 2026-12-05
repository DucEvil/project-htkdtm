/** Định dạng số liệu cho các trang thống kê và chất lượng dữ liệu. */

export const money = (value: number) =>
  `${Math.round(value).toLocaleString("vi-VN")} đ`;

export const compactMoney = (value: number) =>
  value >= 1_000_000
    ? `${(value / 1_000_000).toLocaleString("vi-VN", { maximumFractionDigits: 1 })}tr`
    : value >= 1_000
      ? `${(value / 1_000).toLocaleString("vi-VN", { maximumFractionDigits: 0 })}k`
      : String(value);

export const percent = (value: number | null) =>
  value === null
    ? "—"
    : value.toLocaleString("vi-VN", {
        style: "percent",
        maximumFractionDigits: 1,
      });

/** YYYY-MM-DD → DD/MM. */
export function shortDate(value: string): string {
  const [, month, day] = value.split("-");
  return `${day}/${month}`;
}

/** Ngày hôm nay theo giờ Việt Nam (UTC+7, không DST), dạng YYYY-MM-DD. */
export function vietnamToday(now = new Date()): string {
  return new Date(now.getTime() + 7 * 3600_000).toISOString().slice(0, 10);
}

export function minusDays(day: string, days: number): string {
  const d = new Date(`${day}T00:00:00Z`);
  d.setUTCDate(d.getUTCDate() - days);
  return d.toISOString().slice(0, 10);
}

const MONEY_KPIS = new Set(["completed_revenue", "average_order_value"]);

export function formatKpi(name: string, value: number | null): string {
  if (value === null) return "—";
  if (MONEY_KPIS.has(name)) return money(value);
  if (name === "average_rating")
    return `${value.toLocaleString("vi-VN", { maximumFractionDigits: 2 })}/5`;
  return percent(value);
}
