import { useCallback, useState } from "react";
import { Link } from "react-router-dom";
import {
  BarChart3,
  ChartColumn,
  CircleAlert,
  CircleCheck,
  ExternalLink,
  TriangleAlert,
} from "lucide-react";
import { getAdminDataQuality } from "../../api/admin";
import { getRecipeStats } from "../../api/recipes";
import { errorMessage } from "../../api/client";
import StatTile from "../../components/charts/StatTile";
import { useAuth } from "../../hooks/useAuth";
import { usePublicData } from "../../hooks/usePublicData";
import type { DataQualityReport } from "../../types/insights";
import { orderTime } from "../../utils/orders";
import { formatKpi } from "../../utils/insights";
import { resolveSupersetUrl } from "../../utils/superset";
import "../insights.css";

const KPI_TITLES: Record<string, string> = {
  rec_ctr: "CTR gợi ý",
  rec_add_to_cart_rate: "Thêm giỏ từ gợi ý",
  rec_session_conversion: "Phiên có gợi ý → đơn",
  attributed_revenue_share: "Doanh thu nhờ gợi ý",
  completion_rate: "Hoàn tất trong số đơn đã kết thúc",
  overall_completion_rate: "Tỷ lệ hoàn tất chung",
  completed_revenue: "Doanh thu hoàn tất",
  average_order_value: "Giá trị đơn TB",
  average_rating: "Điểm đánh giá TB",
};

function Status({
  passed,
  severity = "error",
}: {
  passed: boolean;
  severity?: "error" | "warning";
}) {
  if (passed)
    return (
      <span className="insights-badge good">
        <CircleCheck size={14} aria-hidden /> Đạt
      </span>
    );
  return severity === "warning" ? (
    <span className="insights-badge warning">
      <TriangleAlert size={14} aria-hidden /> Cảnh báo
    </span>
  ) : (
    <span className="insights-badge critical">
      <CircleAlert size={14} aria-hidden /> Lỗi
    </span>
  );
}

export default function DataQualityPage() {
  const { user } = useAuth();
  return user ? <Quality key={user.id} /> : null;
}

function Quality() {
  const [includeSimulated, setIncludeSimulated] = useState(false);
  const load = useCallback(
    (signal: AbortSignal) =>
      getAdminDataQuality({ includeSimulated }, { signal }),
    [includeSimulated],
  );
  const result = usePublicData(load);
  const recipes = usePublicData(getRecipeStats);
  const supersetUrl = resolveSupersetUrl();
  return (
    <section className="insights-page">
      <Link className="insights-back" to="/admin/dashboard">
        ← Tổng quan quản trị
      </Link>
      <span className="eyebrow">
        <ChartColumn size={15} aria-hidden /> VỊ VIỆT · CHẤT LƯỢNG DỮ LIỆU BI
      </span>
      <h1>Chất lượng dữ liệu và KPI</h1>
      <p>
        Đối soát dữ liệu giao dịch với các view BI mà Power BI dùng, kiểm tra
        lỗi dữ liệu và KPI tổng hợp. Cùng kết quả với lệnh{" "}
        <code>python -m app.etl.run_etl</code>
        {includeSimulated && <code> --include-simulated</code>}.
      </p>
      <div className="insights-filters">
        <label className="insights-check">
          <input
            type="checkbox"
            checked={includeSimulated}
            onChange={(event) => setIncludeSimulated(event.target.checked)}
          />
          Tính KPI cả dữ liệu mô phỏng
        </label>
        <button
          type="button"
          disabled={result.loading}
          onClick={() => {
            result.retry();
            recipes.retry();
          }}
        >
          Chạy lại kiểm tra
        </button>
        {supersetUrl && (
          <a
            className="insights-superset-link"
            href={supersetUrl}
            target="_blank"
            rel="noopener noreferrer"
          >
            <BarChart3 size={16} aria-hidden />
            Mở Apache Superset
            <ExternalLink size={14} aria-hidden />
          </a>
        )}
      </div>
      {result.loading ? (
        <p role="status">Đang kiểm tra dữ liệu…</p>
      ) : result.error ? (
        <div className="insights-panel">
          <p role="alert">{errorMessage(result.error)}</p>
        </div>
      ) : (
        result.data && <Report report={result.data} />
      )}
      <div className="insights-panel">
        <h2>Hôm nay nấu gì? · 30 ngày qua</h2>
        <p>
          Thống kê riêng tất cả lượt tìm công thức, kể cả lượt thử. Bộ lọc giao
          dịch ở trên không áp dụng cho phần này.
        </p>
        {recipes.loading ? (
          <p>Đang tải thống kê…</p>
        ) : recipes.error ? (
          <p>Chưa tải được thống kê công thức. {errorMessage(recipes.error)}</p>
        ) : (
          recipes.data && (
            <div className="insights-tiles">
              <StatTile
                title="Công thức hiện có"
                value={recipes.data.catalog_size.toLocaleString("vi-VN")}
              />
              <StatTile
                title="Lượt tìm"
                value={String(recipes.data.searches)}
              />
              <StatTile
                title="Có gợi ý"
                value={String(recipes.data.with_results)}
              />
              <StatTile
                title="Khớp đủ danh sách"
                value={String(recipes.data.full_matches)}
              >
                Có ít nhất một công thức khớp mọi loại nguyên liệu đã liệt kê.
              </StatTile>
            </div>
          )
        )}
      </div>
    </section>
  );
}

function Report({ report }: { report: DataQualityReport }) {
  const warnings = report.quality_checks.filter(
    (c) => !c.passed && c.severity === "warning",
  ).length;
  return (
    <>
      <div
        className={`insights-banner ${report.passed ? "good" : "critical"}`}
        role="status"
      >
        {report.passed ? (
          <CircleCheck aria-hidden />
        ) : (
          <CircleAlert aria-hidden />
        )}
        <span>
          {report.passed
            ? "Dữ liệu BI khớp nguồn, không có lỗi nghiêm trọng."
            : "Có lỗi đối soát hoặc lỗi dữ liệu cần xử lý trước khi dùng dashboard."}
          {warnings > 0 && ` ${warnings} cảnh báo.`} Kiểm tra lúc{" "}
          {orderTime(report.generated_at)}.
        </span>
      </div>
      <p className="insights-note">
        {report.include_simulated
          ? "KPI dưới đây gồm cả dữ liệu mô phỏng (is_simulated), chỉ dùng để thử nghiệp vụ, không phải số liệu kinh doanh thật."
          : "KPI dưới đây đã loại dữ liệu mô phỏng."}
      </p>
      <div className="insights-tiles">
        {report.kpis.map((kpi) => (
          <StatTile
            key={kpi.name}
            title={KPI_TITLES[kpi.name] ?? kpi.name}
            value={formatKpi(kpi.name, kpi.value)}
          >
            {kpi.description}
          </StatTile>
        ))}
      </div>
      <div className="insights-panel">
        <h2>Đối soát nguồn ↔ view BI</h2>
        <p>Hai cột phải bằng nhau; lệch nghĩa là view BI đang tính sai.</p>
        <div className="insights-table-wrap">
          <table className="insights-table">
            <thead>
              <tr>
                <th>Chỉ tiêu</th>
                <th className="num">Nguồn</th>
                <th className="num">View BI</th>
                <th>Kết quả</th>
              </tr>
            </thead>
            <tbody>
              {report.reconciliation.map((c) => (
                <tr key={c.name}>
                  <td>
                    {c.description}
                    <br />
                    <code>{c.name}</code>
                  </td>
                  <td className="num">{c.source.toLocaleString("vi-VN")}</td>
                  <td className="num">{c.fact.toLocaleString("vi-VN")}</td>
                  <td>
                    <Status passed={c.passed} />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
      <div className="insights-panel">
        <h2>Kiểm tra chất lượng dữ liệu</h2>
        <p>Số dòng vi phạm từng quy tắc; 0 là đạt.</p>
        <div className="insights-table-wrap">
          <table className="insights-table">
            <thead>
              <tr>
                <th>Quy tắc</th>
                <th className="num">Vi phạm</th>
                <th>Kết quả</th>
              </tr>
            </thead>
            <tbody>
              {report.quality_checks.map((c) => (
                <tr key={c.name}>
                  <td>
                    {c.description}
                    <br />
                    <code>{c.name}</code>
                  </td>
                  <td className="num">
                    {c.violations.toLocaleString("vi-VN")}
                  </td>
                  <td>
                    <Status passed={c.passed} severity={c.severity} />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </>
  );
}
