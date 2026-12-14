import { useNotify } from "../../hooks/useNotify";
import { type FormEvent } from "react";
import Navbar from "../layout/Navbar";
import { Link, useNavigate, useLocation as useRoute } from "react-router-dom";
import {
  ChevronDown,
  ClipboardList,
  LogOut,
  MapPin,
  Search,
  ShoppingBag,
  Sparkles,
  User as UserIcon,
  UtensilsCrossed,
  X,
} from "lucide-react";
import { useAuth } from "../../hooks/useAuth";
import { useCart } from "../../hooks/useCart";
import { useLocation } from "../../hooks/useLocation";
import { roleHome, roleLabels } from "../../utils/auth";
import { useStorefrontUi } from "./storefrontState";

export interface StorefrontHeaderProps {
  innerPage?: boolean;
  query: string;
  onQueryChange: (value: string) => void;
  onSearchSubmit: () => void;
}

export default function StorefrontHeader({
  innerPage,
  query,
  onQueryChange,
  onSearchSubmit,
}: StorefrontHeaderProps) {
  const { user, signOut, status } = useAuth();
  const { count } = useCart();
  const notify = useNotify();
  const { location } = useLocation();
  const { openAddress, openCart } = useStorefrontUi();
  const navigate = useNavigate();
  const route = useRoute();
  const showSearch = route.pathname !== "/search";

  const canOrder = !user || user.role === "customer";

  function handleSubmit(event: FormEvent) {
    event.preventDefault();
    onSearchSubmit();
  }

  function handleLogout() {
    signOut();
    notify("Bạn đã đăng xuất.", "success", "/login");
    navigate("/login", { replace: true });
  }

  return (
    <header className="vv-header sticky top-0 z-30 border-b border-gray-200/80 bg-white/95 shadow-sm backdrop-blur">
      <div className="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8">
        {/* Hàng chính */}
        <div className="vv-header-row flex h-16 items-center gap-3 md:h-[72px] md:gap-4">
          {/* Trái: Logo + Chọn địa chỉ */}
          <div className="flex min-w-0 items-center gap-2.5 sm:gap-3">
            <Link
              to="/"
              aria-label="Vị Việt — Trang chủ"
              className="flex shrink-0 items-center gap-2"
            >
              <span className="grid h-9 w-9 place-items-center rounded-xl bg-brand text-navy shadow-sm">
                <UtensilsCrossed className="h-5 w-5" aria-hidden />
              </span>
              <span className="text-xl font-extrabold tracking-tight text-navy">
                Vị Việt
                <span className="text-brand-dark">.</span>
              </span>
            </Link>

            <button
              type="button"
              onClick={openAddress}
              className="vv-address group flex max-w-[175px] items-center gap-2 rounded-full border border-gray-200 bg-page px-3 py-1.5 text-left transition hover:border-brand hover:bg-brand-soft/60 sm:max-w-[240px]"
              aria-label={
                location
                  ? `Giao đến ${location.label}. Bấm để đổi vị trí`
                  : "Chọn vị trí giao hàng"
              }
            >
              <span className="grid h-6 w-6 shrink-0 place-items-center rounded-full bg-brand text-navy">
                <MapPin className="h-3.5 w-3.5" aria-hidden />
              </span>
              <span className="min-w-0 flex-1">
                <span className="block text-[10px] font-semibold uppercase tracking-wide text-muted">
                  Giao đến
                </span>
                <span className="block truncate text-xs font-bold text-navy sm:text-sm">
                  {location
                    ? location.label
                    : innerPage
                      ? "Chọn vị trí"
                      : "Chọn vị trí (5 km)"}
                </span>
              </span>
              <ChevronDown
                className="h-4 w-4 shrink-0 text-muted transition group-hover:text-navy"
                aria-hidden
              />
            </button>
          </div>

          {/* Giữa: Thanh tìm kiếm (Desktop) */}
          {showSearch && (
            <form
              role="search"
              onSubmit={handleSubmit}
              className="hidden flex-1 md:block"
            >
              <div className="relative flex items-center rounded-full border border-gray-200 bg-page px-4 py-2 transition focus-within:border-navy focus-within:bg-white focus-within:ring-2 focus-within:ring-brand/60">
                <Search
                  className="mr-2.5 h-4 w-4 shrink-0 text-muted"
                  aria-hidden
                />
                <label htmlFor="vv-header-search" className="sr-only">
                  Tìm món ăn hoặc quán
                </label>
                <input
                  id="vv-header-search"
                  type="search"
                  maxLength={180}
                  value={query}
                  onChange={(event) => onQueryChange(event.target.value)}
                  placeholder="Tìm món ăn, quán ngon, phở bò, cơm tấm..."
                  className="w-full text-sm text-ink outline-none"
                />
                {query && (
                  <button
                    type="button"
                    onClick={() => onQueryChange("")}
                    aria-label="Xóa từ khóa tìm kiếm"
                    className="ml-2 rounded-full p-1 text-muted transition hover:bg-gray-200 hover:text-ink"
                  >
                    <X className="h-3.5 w-3.5" aria-hidden />
                  </button>
                )}
              </div>
            </form>
          )}

          {/* Phải: Điều hướng nhanh + Giỏ hàng + Tài khoản */}
          {innerPage ? (
            <Navbar onLogout={handleLogout} />
          ) : (
            <nav
              aria-label="Điều hướng chính"
              className="ml-auto flex shrink-0 items-center gap-1.5 sm:gap-2.5"
            >
              <Link
                to="/search"
                className="hidden rounded-full px-3 py-2 text-xs font-semibold text-ink transition hover:bg-page hover:text-navy lg:inline-flex"
              >
                Tìm món, quán
              </Link>

              {user?.role === "customer" && (
                <>
                  <Link
                    to="/onboarding/taste"
                    className="hidden items-center gap-1 rounded-full px-3 py-2 text-xs font-semibold text-ink transition hover:bg-brand-soft hover:text-navy xl:inline-flex"
                  >
                    <Sparkles
                      className="h-3.5 w-3.5 text-brand-dark"
                      aria-hidden
                    />
                    Khẩu vị
                  </Link>
                  <Link
                    to="/orders"
                    className="hidden items-center gap-1 rounded-full px-3 py-2 text-xs font-semibold text-ink transition hover:bg-page hover:text-navy sm:inline-flex"
                  >
                    <ClipboardList className="h-3.5 w-3.5" aria-hidden />
                    Đơn hàng
                  </Link>
                </>
              )}

              {canOrder && (
                <button
                  type="button"
                  onClick={openCart}
                  aria-haspopup="dialog"
                  aria-label={
                    count > 0 ? `Mở giỏ hàng (${count} phần)` : "Mở giỏ hàng"
                  }
                  className="relative grid h-10 w-10 place-items-center rounded-full border border-gray-200 bg-white text-navy transition hover:border-brand hover:bg-brand-soft"
                >
                  <ShoppingBag className="h-5 w-5" aria-hidden />
                  {count > 0 && (
                    <span className="absolute -right-1 -top-1 flex h-5 min-w-[20px] items-center justify-center rounded-full bg-danger px-1 text-[11px] font-bold text-white shadow-sm">
                      {count > 99 ? "99+" : count}
                    </span>
                  )}
                </button>
              )}

              {user ? (
                <div className="flex items-center gap-1.5">
                  <Link
                    to={roleHome(user.role)}
                    className="inline-flex items-center gap-1.5 rounded-full bg-brand px-3.5 py-2 text-xs font-bold text-navy shadow-sm transition hover:bg-brand-dark sm:text-sm"
                  >
                    <UserIcon className="h-4 w-4 shrink-0" aria-hidden />
                    <span className="max-w-[96px] truncate">
                      {user.full_name || roleLabels[user.role]}
                    </span>
                  </Link>
                  <button
                    type="button"
                    onClick={handleLogout}
                    aria-label="Đăng xuất"
                    title="Đăng xuất"
                    className="grid h-9 w-9 place-items-center rounded-full border border-gray-200 text-muted transition hover:border-red-200 hover:bg-red-50 hover:text-danger"
                  >
                    <LogOut className="h-4 w-4" aria-hidden />
                  </button>
                </div>
              ) : status === "anonymous" ? (
                <Link
                  to="/login"
                  className="inline-flex items-center rounded-full bg-brand px-3.5 py-2 text-xs font-bold text-navy shadow-sm transition hover:bg-brand-dark sm:px-4 sm:text-sm"
                >
                  <span className="sm:hidden">Đăng nhập</span>
                  <span className="hidden sm:inline">Đăng nhập / Đăng ký</span>
                </Link>
              ) : (
                <span className="rounded-full bg-page px-3 py-2 text-xs font-medium text-muted">
                  Đang kết nối…
                </span>
              )}
            </nav>
          )}
        </div>

        {/* Hàng tìm kiếm trên Mobile */}
        {showSearch && (
          <form
            role="search"
            onSubmit={handleSubmit}
            className="pb-3 md:hidden"
          >
            <div className="relative flex items-center rounded-full border border-gray-200 bg-page px-4 py-2 transition focus-within:border-navy focus-within:bg-white focus-within:ring-2 focus-within:ring-brand/60">
              <Search
                className="mr-2.5 h-4 w-4 shrink-0 text-muted"
                aria-hidden
              />
              <label htmlFor="vv-header-search-mobile" className="sr-only">
                Tìm món ăn hoặc quán
              </label>
              <input
                id="vv-header-search-mobile"
                type="search"
                maxLength={180}
                value={query}
                onChange={(event) => onQueryChange(event.target.value)}
                placeholder="Tìm món ăn, quán ngon, phở bò, cơm tấm..."
                className="w-full text-sm text-ink outline-none"
              />
              {query && (
                <button
                  type="button"
                  onClick={() => onQueryChange("")}
                  aria-label="Xóa từ khóa tìm kiếm"
                  className="ml-2 rounded-full p-1 text-muted transition hover:bg-gray-200 hover:text-ink"
                >
                  <X className="h-3.5 w-3.5" aria-hidden />
                </button>
              )}
            </div>
          </form>
        )}
      </div>
    </header>
  );
}
