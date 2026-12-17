import {
  BarChart3,
  ExternalLink,
  LayoutDashboard,
  ClipboardCheck,
  Store,
  Utensils,
  Carrot,
  Users,
} from "lucide-react";
import { useCallback } from "react";
import { Link } from "react-router-dom";
import {
  listAdminRestaurants,
  listAdminCanonicalDishes,
  listAdminIngredients,
  listAdminUsers,
} from "../../api/admin";
import { errorMessage } from "../../api/client";
import { useAuth } from "../../hooks/useAuth";
import { usePublicData } from "../../hooks/usePublicData";
import { resolveSupersetUrl } from "../../utils/superset";
import "./restaurants.css";

const sections = [
  {
    icon: Store,
    title: "Quán trong hệ thống",
    description: "Tất cả trạng thái duyệt, gồm cả quán tạm ngừng.",
    path: "/admin/restaurants",
    link: "Quản lý quán",
    load: (signal: AbortSignal) =>
      listAdminRestaurants({ offset: 0, limit: 1 }, { signal }),
  },
  {
    icon: ClipboardCheck,
    title: "Quán chờ duyệt",
    description: "Mở danh sách quán và chọn bộ lọc Chờ duyệt để xử lý.",
    path: "/admin/restaurants",
    link: "Mở danh sách xét duyệt",
    load: (signal: AbortSignal) =>
      listAdminRestaurants(
        { offset: 0, limit: 1, status: "pending" },
        { signal },
      ),
  },
  {
    icon: Utensils,
    title: "Món chuẩn",
    description: "Đặc trưng món dùng chung cho thực đơn và gợi ý.",
    path: "/admin/dishes",
    link: "Quản lý món chuẩn",
    load: (signal: AbortSignal) =>
      listAdminCanonicalDishes({ offset: 0, limit: 1 }, { signal }),
  },
  {
    icon: Carrot,
    title: "Nguyên liệu",
    description: "Danh mục thành phần để chủ quán khai báo món bán.",
    path: "/admin/ingredients",
    link: "Quản lý nguyên liệu",
    load: (signal: AbortSignal) =>
      listAdminIngredients({ offset: 0, limit: 1 }, { signal }),
  },
  {
    icon: Users,
    title: "Người dùng",
    description: "Tài khoản khách, chủ quán và quản trị viên.",
    path: "/admin/users",
    link: "Quản lý người dùng",
    load: (signal: AbortSignal) =>
      listAdminUsers({ offset: 0, limit: 1 }, { signal }),
  },
];

export default function DashboardPage() {
  const { user } = useAuth();
  const supersetUrl = resolveSupersetUrl();
  return user ? (
    <section key={user.id} className="admin-restaurants">
      <Link className="admin-restaurants-back" to="/admin">
        ← Tài khoản quản trị
      </Link>
      <span className="eyebrow">
        <LayoutDashboard size={15} aria-hidden /> VỊ VIỆT · TỔNG QUAN QUẢN TRỊ
      </span>
      <h1>Công việc quản trị</h1>
      <p>
        Số liệu từng mục được cập nhật riêng và có thể gồm dữ liệu mô phỏng.
      </p>
      <div className="admin-bi-actions">
        <Link className="admin-bi-link" to="/admin/data-quality">
          Kiểm tra chất lượng dữ liệu và KPI BI →
        </Link>
        {supersetUrl ? (
          <a
            className="admin-superset-link"
            href={supersetUrl}
            target="_blank"
            rel="noopener noreferrer"
          >
            <BarChart3 size={16} aria-hidden />
            Mở báo cáo Apache Superset
            <ExternalLink size={14} aria-hidden />
          </a>
        ) : (
          <span className="admin-superset-note">
            Chưa cấu hình URL Apache Superset (đặt <code>VITE_SUPERSET_URL</code>{" "}
            khi triển khai).
          </span>
        )}
      </div>
      <div className="admin-restaurant-grid dashboard-grid">
        {sections.map((section) => (
          <Summary key={section.title} section={section} />
        ))}
      </div>
    </section>
  ) : null;
}
function Summary({ section }: { section: (typeof sections)[number] }) {
  const load = useCallback(
    async (signal: AbortSignal) => {
      const page = await section.load(signal);
      if (!page || !Number.isSafeInteger(page.total) || page.total < 0)
        throw new Error("Chưa nhận được số lượng hợp lệ.");
      return page.total;
    },
    [section],
  );
  const result = usePublicData(load);
  return (
    <article className="admin-restaurant-card" aria-label={section.title}>
      <section.icon size={44} className="shortcut-icon" aria-hidden />
      <h2>{section.title}</h2>
      {result.loading ? (
        <p role="status">Đang tải số lượng…</p>
      ) : result.error ? (
        <p role="alert">{errorMessage(result.error)}</p>
      ) : (
        <p className="admin-summary-count">
          {result.data?.toLocaleString("vi-VN")}
        </p>
      )}
      <p>{section.description}</p>
      <div className="admin-restaurant-actions">
        <Link className="button" to={section.path}>
          {section.link}
        </Link>
        <button
          className="button secondary"
          disabled={result.loading}
          onClick={result.retry}
        >
          {result.error ? "Thử lại" : "Cập nhật số lượng"}
        </button>
      </div>
    </article>
  );
}
