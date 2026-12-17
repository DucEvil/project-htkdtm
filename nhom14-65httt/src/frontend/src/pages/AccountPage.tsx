import {
  BarChart3,
  Carrot,
  ChartColumn,
  ClipboardList,
  ExternalLink,
  LayoutDashboard,
  MessageSquareText,
  Pencil,
  Sparkles,
  Star,
  Store,
  UserRound,
  Users,
  Utensils,
} from "lucide-react";
import { useState } from "react";
import ProfileDialog from "../components/auth/ProfileDialog";
import { useAuth } from "../hooks/useAuth";
import { roleLabels } from "../utils/auth";
import { resolveSupersetUrl } from "../utils/superset";
import { Link } from "react-router-dom";

export default function AccountPage() {
  const { user, persisted } = useAuth();
  const [editing, setEditing] = useState(false);
  const supersetUrl = resolveSupersetUrl();
  if (!user) return null;
  return (
    <section className="account-page">
      <div className="account-heading">
        <span className="eyebrow">
          <UserRound size={15} aria-hidden /> TÀI KHOẢN CỦA BẠN
        </span>
        <button
          type="button"
          className="button"
          aria-haspopup="dialog"
          onClick={() => setEditing(true)}
        >
          <Pencil size={16} aria-hidden /> Chỉnh sửa thông tin
        </button>
      </div>
      <h1>Chào {user.full_name}.</h1>
      <p>Rất vui được gặp bạn tại Vị Việt.</p>
      {!persisted && (
        <p className="notice" role="status">
          Trình duyệt không cho lưu phiên. Bạn có thể cần đăng nhập lại khi tải
          lại trang.
        </p>
      )}
      <dl className="account-details">
        <div>
          <dt>Họ và tên</dt>
          <dd>{user.full_name}</dd>
        </div>
        <div>
          <dt>Email</dt>
          <dd>{user.email}</dd>
        </div>
        <div>
          <dt>Vai trò</dt>
          <dd>{roleLabels[user.role]}</dd>
        </div>
      </dl>
      {editing && (
        <ProfileDialog
          key={user.id}
          user={user}
          onClose={() => setEditing(false)}
        />
      )}
      {user.role === "customer" && (
        <div className="account-links">
          <Link to="/onboarding/taste">
            <Sparkles className="shortcut-icon" size={40} aria-hidden />
            Khai báo khẩu vị
          </Link>
          <Link to="/orders">
            <ClipboardList className="shortcut-icon" size={40} aria-hidden />
            Đơn hàng của tôi
          </Link>
          <Link to="/evaluation">
            <Star className="shortcut-icon" size={40} aria-hidden />
            Đánh giá gợi ý
          </Link>
        </div>
      )}
      {user.role === "admin" && (
        <div className="account-links">
          <Link to="/admin/dashboard">
            <LayoutDashboard className="shortcut-icon" size={40} aria-hidden />
            Tổng quan quản trị
          </Link>
          <Link to="/admin/dishes">
            <Utensils className="shortcut-icon" size={40} aria-hidden />
            Danh mục món chuẩn
          </Link>
          <Link to="/admin/restaurants">
            <Store className="shortcut-icon" size={40} aria-hidden />
            Danh sách quán
          </Link>
          <Link to="/admin/ingredients">
            <Carrot className="shortcut-icon" size={40} aria-hidden />
            Danh mục nguyên liệu
          </Link>
          <Link to="/admin/users">
            <Users className="shortcut-icon" size={40} aria-hidden />
            Người dùng
          </Link>
          <Link to="/admin/data-quality">
            <ChartColumn className="shortcut-icon" size={40} aria-hidden />
            Chất lượng dữ liệu
          </Link>
          {supersetUrl && (
            <a href={supersetUrl} target="_blank" rel="noopener noreferrer">
              <BarChart3 className="shortcut-icon" size={40} aria-hidden />
              <span>
                Apache Superset{" "}
                <ExternalLink
                  size={14}
                  aria-hidden
                  style={{ display: "inline", verticalAlign: "middle" }}
                />
              </span>
            </a>
          )}
        </div>
      )}
      {user.role === "vendor" && (
        <div className="account-links">
          <Link to="/vendor/dashboard">
            <LayoutDashboard className="shortcut-icon" size={40} aria-hidden />
            Tổng quan quán
          </Link>
          <Link to="/vendor/profile">
            <Store className="shortcut-icon" size={40} aria-hidden />
            Quản lý hồ sơ quán
          </Link>
          <Link to="/vendor/orders">
            <ClipboardList className="shortcut-icon" size={40} aria-hidden />
            Đơn hàng của quán
          </Link>
          <Link to="/vendor/menu">
            <Utensils className="shortcut-icon" size={40} aria-hidden />
            Quản lý thực đơn
          </Link>
          <Link to="/vendor/stats">
            <ChartColumn className="shortcut-icon" size={40} aria-hidden />
            Thống kê quán
          </Link>
          <Link to="/vendor/reviews">
            <MessageSquareText
              className="shortcut-icon"
              size={40}
              aria-hidden
            />
            Phân tích đánh giá
          </Link>
        </div>
      )}
    </section>
  );
}
