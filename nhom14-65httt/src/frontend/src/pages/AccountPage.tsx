import { useAuth } from "../hooks/useAuth";
import { roleLabels } from "../utils/auth";
import { Link } from "react-router-dom";

export default function AccountPage() {
  const { user, persisted } = useAuth();
  if (!user) return null;
  return (
    <section className="account-page">
      <span className="eyebrow">TÀI KHOẢN CỦA BẠN</span>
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
      {user.role === "customer" && (
        <div className="button-row">
          <Link className="button" to="/onboarding/taste">
            Khai báo khẩu vị
          </Link>
          <Link className="button secondary" to="/orders">
            Đơn hàng của tôi
          </Link>
          <Link className="button secondary" to="/evaluation">
            Đánh giá gợi ý
          </Link>
        </div>
      )}
      {user.role === "admin" && (
        <div className="button-row">
          <Link className="button" to="/admin/dashboard">
            Tổng quan quản trị
          </Link>
          <Link className="button secondary" to="/admin/dishes">
            Danh mục món chuẩn
          </Link>
          <Link className="button" to="/admin/restaurants">
            Danh sách quán
          </Link>
          <Link className="button secondary" to="/admin/ingredients">
            Danh mục nguyên liệu
          </Link>
          <Link className="button" to="/admin/users">
            Người dùng
          </Link>
          <Link className="button secondary" to="/admin/data-quality">
            Chất lượng dữ liệu
          </Link>
        </div>
      )}
      {user.role === "vendor" && (
        <div className="button-row">
          <Link className="button" to="/vendor/dashboard">
            Tổng quan quán
          </Link>
          <Link className="button" to="/vendor/profile">
            Quản lý hồ sơ quán
          </Link>
          <Link className="button secondary" to="/vendor/orders">
            Đơn hàng của quán
          </Link>
          <Link className="button secondary" to="/vendor/menu">
            Quản lý thực đơn
          </Link>
          <Link className="button secondary" to="/vendor/stats">
            Thống kê quán
          </Link>
        </div>
      )}
    </section>
  );
}
