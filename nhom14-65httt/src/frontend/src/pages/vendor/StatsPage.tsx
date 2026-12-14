import { ChartColumn } from "lucide-react";
import { useCallback, useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import { getVendorStats } from "../../api/vendor";
import { ApiError, errorMessage } from "../../api/client";
import DailyBarChart from "../../components/charts/DailyBarChart";
import StatTile from "../../components/charts/StatTile";
import { useAuth } from "../../hooks/useAuth";
import { usePublicData } from "../../hooks/usePublicData";
import type { VendorStats, VendorStatsQuery } from "../../types/insights";
import type { OrderStatus } from "../../types/order";
import { orderStatusLabels } from "../../utils/orders";
import {
  compactMoney,
  minusDays,
  money,
  percent,
  shortDate,
  vietnamToday,
} from "../../utils/insights";
import "../insights.css";

const STATUSES: OrderStatus[] = [
  "pending",
  "confirmed",
  "preparing",
  "delivering",
  "completed",
  "cancelled",
  "rejected",
];
const PRESETS = [7, 30, 90] as const;

export default function StatsPage() {
  const { user } = useAuth();
  return user ? <Stats key={user.id} /> : null;
}

function Stats() {
  const [query, setQuery] = useState<VendorStatsQuery>({});
  const [preset, setPreset] = useState<number | null>(30);
  const [draft, setDraft] = useState({ from: "", to: "" });
  const load = useCallback(
    (signal: AbortSignal) => getVendorStats(query, { signal }),
    [query],
  );
  const result = usePublicData(load);
  const missing =
    result.error instanceof ApiError && result.error.status === 404;

  function choosePreset(days: number) {
    const to = vietnamToday();
    setPreset(days);
    setDraft({ from: "", to: "" });
    setQuery({ from_date: minusDays(to, days - 1), to_date: to });
  }
  function submit(event: FormEvent) {
    event.preventDefault();
    setPreset(null);
    setQuery({
      from_date: draft.from || undefined,
      to_date: draft.to || undefined,
    });
  }

  return (
    <section className="insights-page">
      <Link className="insights-back" to="/vendor/dashboard">
        ← Tổng quan quán
      </Link>
      <span className="eyebrow">
        <ChartColumn size={15} aria-hidden /> VỊ VIỆT · THỐNG KÊ QUÁN
      </span>
      <h1>Thống kê kinh doanh</h1>
      <p>
        Số liệu theo ngày giờ Việt Nam. Doanh thu chỉ tính đơn đã hoàn tất (thu
        tiền khi giao). Khoảng xem tối đa 92 ngày.
      </p>
      <form className="insights-filters" onSubmit={submit}>
        {PRESETS.map((days) => (
          <button
            key={days}
            type="button"
            className="insights-chip"
            aria-pressed={preset === days}
            onClick={() => choosePreset(days)}
          >
            {days} ngày
          </button>
        ))}
        <label>
          Từ ngày
          <input
            type="date"
            value={draft.from}
            onChange={(e) => setDraft({ ...draft, from: e.target.value })}
          />
        </label>
        <label>
          Đến ngày
          <input
            type="date"
            value={draft.to}
            onChange={(e) => setDraft({ ...draft, to: e.target.value })}
          />
        </label>
        <button type="submit" disabled={!draft.from && !draft.to}>
          Xem khoảng này
        </button>
        <button type="button" disabled={result.loading} onClick={result.retry}>
          Tải lại
        </button>
      </form>
      {result.loading ? (
        <p role="status">Đang tải thống kê…</p>
      ) : missing ? (
        <div className="insights-panel">
          <h2>Chưa có quán</h2>
          <p>Tạo hồ sơ quán trước khi xem thống kê.</p>
          <Link className="button" to="/vendor/profile">
            Tạo hồ sơ quán
          </Link>
        </div>
      ) : result.error ? (
        <div className="insights-panel">
          <h2>Chưa tải được thống kê</h2>
          <p role="alert">{errorMessage(result.error)}</p>
        </div>
      ) : (
        result.data && <StatsBody stats={result.data} />
      )}
    </section>
  );
}

function StatsBody({ stats }: { stats: VendorStats }) {
  const range = `${shortDate(stats.from_date)}/${stats.from_date.slice(0, 4)} – ${shortDate(stats.to_date)}/${stats.to_date.slice(0, 4)}`;
  const daily = stats.daily.map((d) => ({
    date: d.date,
    value: d.revenue,
    detail: `${d.completed_orders}/${d.orders} đơn hoàn tất`,
  }));
  return (
    <>
      <p>
        Khoảng xem: <strong>{range}</strong>
        {stats.simulated_orders > 0 &&
          ` · Gồm ${stats.simulated_orders} đơn mô phỏng`}
      </p>
      <div className="insights-tiles">
        <StatTile
          title="Tổng đơn"
          value={stats.total_orders.toLocaleString("vi-VN")}
        >
          {stats.orders_by_status.completed} hoàn tất
        </StatTile>
        <StatTile
          title="Doanh thu hoàn tất"
          value={money(stats.completed_revenue)}
        >
          Chỉ đơn completed
        </StatTile>
        <StatTile
          title="Giá trị đơn trung bình"
          value={
            stats.average_completed_order_value === null
              ? "—"
              : money(stats.average_completed_order_value)
          }
        >
          Trên đơn hoàn tất
        </StatTile>
        <StatTile title="Tỷ lệ hoàn tất" value={percent(stats.completion_rate)}>
          Hoàn tất / (hoàn tất + hủy + từ chối)
        </StatTile>
        <StatTile
          title="Điểm đánh giá"
          value={
            stats.reviews.average_rating === null
              ? "—"
              : `${stats.reviews.average_rating.toLocaleString("vi-VN", { maximumFractionDigits: 2 })}/5`
          }
        >
          {stats.reviews.count} lượt đánh giá
        </StatTile>
      </div>
      <div className="insights-panel">
        <h2>Doanh thu hoàn tất theo ngày</h2>
        <p>Rê chuột hoặc chạm vào cột để xem chi tiết từng ngày.</p>
        <DailyBarChart
          data={daily}
          label={`Doanh thu hoàn tất theo ngày từ ${stats.from_date} đến ${stats.to_date}`}
          formatValue={compactMoney}
        />
        <details>
          <summary>Xem dạng bảng</summary>
          <div className="insights-table-wrap">
            <table className="insights-table">
              <thead>
                <tr>
                  <th>Ngày</th>
                  <th className="num">Đơn</th>
                  <th className="num">Hoàn tất</th>
                  <th className="num">Doanh thu</th>
                </tr>
              </thead>
              <tbody>
                {stats.daily.map((d) => (
                  <tr key={d.date}>
                    <td>{d.date}</td>
                    <td className="num">{d.orders}</td>
                    <td className="num">{d.completed_orders}</td>
                    <td className="num">{money(d.revenue)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </details>
      </div>
      <div className="insights-columns">
        <div className="insights-panel">
          <h2>Đơn theo trạng thái</h2>
          <table className="insights-table">
            <tbody>
              {STATUSES.map((status) => (
                <tr key={status}>
                  <td>{orderStatusLabels[status]}</td>
                  <td className="num">{stats.orders_by_status[status] ?? 0}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <div className="insights-panel">
          <h2>Món bán chạy</h2>
          {stats.top_items.length === 0 ? (
            <p>Chưa có món nào được bán trong khoảng này.</p>
          ) : (
            <table className="insights-table">
              <thead>
                <tr>
                  <th>Món</th>
                  <th className="num">Phần</th>
                  <th className="num">Doanh thu</th>
                </tr>
              </thead>
              <tbody>
                {stats.top_items.map((item) => (
                  <tr key={item.menu_item_id}>
                    <td>{item.name}</td>
                    <td className="num">{item.quantity}</td>
                    <td className="num">{money(item.revenue)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
      </div>
    </>
  );
}
