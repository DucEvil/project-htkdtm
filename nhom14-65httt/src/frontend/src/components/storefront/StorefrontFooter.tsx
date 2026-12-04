import { Link } from "react-router-dom";
import { MapPin, ShieldCheck, UtensilsCrossed } from "lucide-react";

export default function StorefrontFooter() {
  return (
    <footer className="mt-14 bg-navy text-white">
      <div className="mx-auto max-w-7xl px-4 py-12 sm:px-6 lg:px-8">
        <div className="grid grid-cols-1 gap-8 sm:grid-cols-2 lg:grid-cols-4">
          {/* Cột 1: Thương hiệu */}
          <div className="space-y-3">
            <Link to="/" className="inline-flex items-center gap-2">
              <span className="grid h-9 w-9 place-items-center rounded-xl bg-brand text-navy">
                <UtensilsCrossed className="h-5 w-5" aria-hidden />
              </span>
              <span className="text-xl font-extrabold tracking-tight text-white">
                Vị Việt<span className="text-brand">.</span>
              </span>
            </Link>
            <p className="text-sm leading-relaxed text-slate-300">
              Website đặt món Việt tích hợp gợi ý cá nhân hóa theo khẩu vị, vị
              trí và khả năng phục vụ thực tế của từng quán.
            </p>
            <p className="inline-flex items-center gap-1.5 text-xs text-slate-400">
              <MapPin className="h-3.5 w-3.5 text-brand" aria-hidden />
              Bản mẫu thử nghiệm tại Hà Nội · Bán kính mặc định 5 km
            </p>
          </div>

          {/* Cột 2: Hỗ trợ khách hàng */}
          <div>
            <h2 className="text-sm font-bold uppercase tracking-wider text-brand">
              Khách hàng
            </h2>
            <ul className="mt-4 space-y-2.5 text-sm text-slate-300">
              <li>
                <Link to="/search" className="transition hover:text-brand">
                  Tìm món &amp; quán trên bản đồ
                </Link>
              </li>
              <li>
                <Link
                  to="/onboarding/taste"
                  className="transition hover:text-brand"
                >
                  Khai báo khẩu vị 5 câu hỏi
                </Link>
              </li>
              <li>
                <Link to="/cart" className="transition hover:text-brand">
                  Giỏ hàng của bạn
                </Link>
              </li>
              <li>
                <Link to="/orders" className="transition hover:text-brand">
                  Theo dõi đơn hàng
                </Link>
              </li>
            </ul>
          </div>

          {/* Cột 3: Hợp tác chủ quán */}
          <div>
            <h2 className="text-sm font-bold uppercase tracking-wider text-brand">
              Dành cho quán ăn
            </h2>
            <ul className="mt-4 space-y-2.5 text-sm text-slate-300">
              <li>
                <Link to="/register" className="transition hover:text-brand">
                  Đăng ký quán tham gia Vị Việt
                </Link>
              </li>
              <li>
                <Link
                  to="/vendor/dashboard"
                  className="transition hover:text-brand"
                >
                  Kênh quản lý chủ quán
                </Link>
              </li>
              <li>
                <Link to="/account" className="transition hover:text-brand">
                  Tài khoản &amp; vai trò
                </Link>
              </li>
            </ul>
            <p className="mt-3 text-xs text-slate-400">
              Chỉ quán tham gia hệ thống và được duyệt mới nhận đơn trực tuyến.
            </p>
          </div>

          {/* Cột 4: Nguyên tắc phục vụ */}
          <div>
            <h2 className="text-sm font-bold uppercase tracking-wider text-brand">
              Nguyên tắc đặt món
            </h2>
            <ul className="mt-4 space-y-2.5 text-sm text-slate-300">
              <li className="flex items-start gap-2">
                <ShieldCheck
                  className="mt-0.5 h-4 w-4 shrink-0 text-success"
                  aria-hidden
                />
                <span>
                  Thanh toán khi nhận món (COD), quán tự giao trong phạm vi đăng
                  ký.
                </span>
              </li>
              <li className="flex items-start gap-2">
                <ShieldCheck
                  className="mt-0.5 h-4 w-4 shrink-0 text-success"
                  aria-hidden
                />
                <span>
                  Mỗi đơn thuộc một quán; giá và khả năng phục vụ kiểm tra lại
                  tại thời điểm đặt.
                </span>
              </li>
              <li className="flex items-start gap-2">
                <ShieldCheck
                  className="mt-0.5 h-4 w-4 shrink-0 text-success"
                  aria-hidden
                />
                <span>
                  Gợi ý lọc cứng theo nguyên liệu tránh và hiển thị lý do minh
                  bạch.
                </span>
              </li>
            </ul>
          </div>
        </div>

        <div className="mt-10 flex flex-col items-start justify-between gap-2 border-t border-white/10 pt-6 text-xs text-slate-400 sm:flex-row sm:items-center">
          <p>Dự án Vị Việt · Nhóm 14 – Lớp 65HTTT · Trường Đại học Thủy Lợi</p>
          <p>Học phần Hệ thống kinh doanh thông minh</p>
        </div>
      </div>
    </footer>
  );
}
