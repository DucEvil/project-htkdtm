import { Link, NavLink } from "react-router-dom";
import {
  ClipboardList,
  LogOut,
  Search,
  ShoppingBag,
  ShoppingCart,
  UserRound,
} from "lucide-react";
import { useAuth } from "../../hooks/useAuth";
import { roleHome, roleLabels } from "../../utils/auth";
import { useCart } from "../../hooks/useCart";
import { useStorefrontUi } from "../storefront/storefrontState";

export default function Navbar({ onLogout }: { onLogout: () => void }) {
  const { user, status } = useAuth();
  const { count } = useCart();
  const { openCart } = useStorefrontUi();
  const cartName = count ? `Giỏ hàng (${count})` : "Giỏ hàng";
  return (
    <nav className="vv-page-nav" aria-label="Điều hướng chính">
      <NavLink to="/search" aria-label="Tìm món, quán" title="Tìm món, quán">
        <Search size={18} aria-hidden />
        <span>Tìm món, quán</span>
      </NavLink>
      {user?.role === "customer" && (
        <NavLink to="/orders" aria-label="Đơn hàng" title="Đơn hàng">
          <ClipboardList size={18} aria-hidden />
          <span>Đơn hàng</span>
        </NavLink>
      )}
      {(!user || user.role === "customer") && (
        <>
          <Link to="/cart" aria-label={cartName} title={cartName}>
            <ShoppingCart size={19} aria-hidden />
            {count > 0 && <b>{count > 99 ? "99+" : count}</b>}
          </Link>
          <button
            type="button"
            aria-haspopup="dialog"
            aria-label="Xem giỏ nhanh"
            title="Xem giỏ nhanh"
            onClick={openCart}
          >
            <ShoppingBag size={19} aria-hidden />
          </button>
        </>
      )}
      {user ? (
        <>
          <Link
            className="vv-user-link"
            to={roleHome(user.role)}
            aria-label={roleLabels[user.role]}
            title={user.full_name}
          >
            <UserRound size={18} aria-hidden />
            <span>{user.full_name || roleLabels[user.role]}</span>
          </Link>
          <button
            type="button"
            title="Đăng xuất"
            aria-label="Đăng xuất"
            onClick={onLogout}
          >
            <LogOut size={17} aria-hidden />
          </button>
        </>
      ) : status === "anonymous" ? (
        <Link className="vv-user-link" to="/login" aria-label="Đăng nhập">
          <UserRound size={17} aria-hidden />
          Đăng nhập
        </Link>
      ) : (
        <small>Đang kết nối…</small>
      )}
    </nav>
  );
}
