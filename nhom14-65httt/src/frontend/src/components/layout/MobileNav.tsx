import {
  ClipboardList,
  Home,
  LayoutDashboard,
  Search,
  Store,
  UserRound,
  Utensils,
  type LucideIcon,
} from "lucide-react";
import { NavLink, useLocation } from "react-router-dom";
import { useAuth } from "../../hooks/useAuth";
import { roleHome } from "../../utils/auth";

type Tab = [path: string, label: string, icon: LucideIcon];
const customer: Tab[] = [
  ["/", "Trang chủ", Home],
  ["/search", "Tìm món", Search],
  ["/orders", "Đơn mua", ClipboardList],
];
const vendor: Tab[] = [
  ["/vendor/dashboard", "Tổng quan", LayoutDashboard],
  ["/vendor/menu", "Thực đơn", Utensils],
  ["/vendor/orders", "Đơn quán", ClipboardList],
];
const admin: Tab[] = [
  ["/admin/dashboard", "Tổng quan", LayoutDashboard],
  ["/admin/restaurants", "Quán ăn", Store],
  ["/admin/dishes", "Món chuẩn", Utensils],
];

export default function MobileNav() {
  const { user } = useAuth();
  const { pathname } = useLocation();
  if (pathname === "/checkout") return null;
  const tabs =
    user?.role === "vendor"
      ? vendor
      : user?.role === "admin"
        ? admin
        : customer;
  const account: Tab = [
    user ? roleHome(user.role) : "/login",
    "Tài khoản",
    UserRound,
  ];
  return (
    <nav className="vv-mobile-nav" aria-label="Truy cập nhanh">
      {[...tabs, account].map(([path, label, Icon]) => (
        <NavLink key={path} to={path} end={path === account[0]}>
          <span>
            <Icon size={21} aria-hidden />
          </span>
          {label}
        </NavLink>
      ))}
    </nav>
  );
}
