import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import {
  ArrowRight,
  ChevronLeft,
  ChevronRight,
  MapPin,
  Sparkles,
  Store,
} from "lucide-react";
import { useAuth } from "../../hooks/useAuth";
import { useLocation } from "../../hooks/useLocation";
import { useStorefrontUi } from "./storefrontState";

interface SlideItem {
  id: string;
  eyebrow: string;
  title: string;
  description: string;
  image: string;
  imageAlt: string;
  accentBg: string;
  badgeText: string;
  ctaLabel: string;
  ctaKind: "address" | "link";
  ctaTo?: string;
  secondaryLabel?: string;
  secondaryTo?: string;
}

export default function HeroCarousel() {
  const { user } = useAuth();
  const { location } = useLocation();
  const { openAddress } = useStorefrontUi();
  const [active, setActive] = useState(0);
  const [paused, setPaused] = useState(false);

  const slides: SlideItem[] = [
    {
      id: "hero-main",
      eyebrow: "VỊ VIỆT · ĐẶT MÓN QUANH BẠN",
      title: "Hẹn bạn bên bữa ngon chuẩn Vị Việt",
      description:
        "Chọn vị trí để xem quán đang nhận đơn trong bán kính 5 km. Quán tự giao, thanh toán khi nhận món và kiểm tra lại khả dụng trước khi đặt.",
      image: "/images/dishes/bun-illustration.jpg",
      imageAlt: "Ảnh minh họa món bún phở Việt Nam",
      accentBg: "from-navy via-navy-700 to-navy-600",
      badgeText: location
        ? `Đang lọc quanh: ${location.label}`
        : "Bán kính tìm kiếm mặc định 5 km",
      ctaLabel: location ? "Đổi vị trí giao hàng" : "Chọn vị trí giao hàng",
      ctaKind: "address",
      secondaryLabel: "Xem bản đồ quán",
      secondaryTo: "/search",
    },
    {
      id: "hero-taste",
      eyebrow: "GỢI Ý CÁ NHÂN HÓA",
      title: "Top 5 món hợp khẩu vị kèm lý do rõ ràng",
      description:
        "Khai báo 5 câu về vùng miền, độ cay và nguyên liệu tránh. Hệ thống chỉ gợi ý món còn bán, quán đang nhận đơn và không suy đoán nguyên liệu.",
      image: "/images/dishes/rice-illustration.jpg",
      imageAlt: "Ảnh minh họa món cơm Việt Nam",
      accentBg: "from-amber-950 via-navy to-navy-700",
      badgeText: "Lọc cứng theo nguyên liệu tránh",
      ctaLabel:
        user?.role === "customer"
          ? "Cập nhật khẩu vị 5 câu"
          : "Tạo tài khoản nhận gợi ý",
      ctaKind: "link",
      ctaTo: user?.role === "customer" ? "/onboarding/taste" : "/register",
      secondaryLabel: user ? undefined : "Đăng nhập",
      secondaryTo: user ? undefined : "/login",
    },
    {
      id: "hero-vendor",
      eyebrow: "QUÁN THAM GIA HỆ THỐNG",
      title: "Thực đơn minh bạch, xác nhận từ từng quán",
      description:
        "Giá bán, giờ mở cửa, phạm vi giao và nguyên liệu thực tế do chủ quán trực tiếp cập nhật. Đơn hàng lưu snapshot giá tại thời điểm đặt.",
      image: "/images/dishes/hotpot-illustration.jpg",
      imageAlt: "Ảnh minh họa món lẩu nướng Việt Nam",
      accentBg: "from-emerald-950 via-navy to-navy-700",
      badgeText: "Chỉ quán được duyệt mới nhận đơn",
      ctaLabel:
        user?.role === "vendor" ? "Vào kênh chủ quán" : "Đăng ký quán tham gia",
      ctaKind: "link",
      ctaTo: user?.role === "vendor" ? "/vendor/dashboard" : "/register",
      secondaryLabel: "Tìm món, quán",
      secondaryTo: "/search",
    },
  ];

  useEffect(() => {
    if (paused) return;
    if (
      typeof window !== "undefined" &&
      window.matchMedia?.("(prefers-reduced-motion: reduce)").matches
    )
      return;
    const timer = window.setInterval(() => {
      setActive((current) => (current + 1) % slides.length);
    }, 6500);
    return () => window.clearInterval(timer);
  }, [paused, slides.length]);

  const slide = slides[active];
  const prev = () => setActive((c) => (c - 1 + slides.length) % slides.length);
  const next = () => setActive((c) => (c + 1) % slides.length);

  return (
    <section
      aria-label="Giới thiệu nổi bật"
      className="mx-auto max-w-7xl px-4 pt-5 sm:px-6 lg:px-8"
      onMouseEnter={() => setPaused(true)}
      onMouseLeave={() => setPaused(false)}
      onFocus={() => setPaused(true)}
      onBlur={() => setPaused(false)}
    >
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
        {/* Banner chính (Carousel) */}
        <div
          className={`relative overflow-hidden rounded-2xl bg-gradient-to-br ${slide.accentBg} text-white shadow-sm lg:col-span-8`}
        >
          <div className="grid min-h-[260px] grid-cols-1 sm:min-h-[290px] sm:grid-cols-12">
            <div className="relative z-10 flex flex-col justify-between p-6 pb-16 sm:col-span-7 sm:p-8 sm:pb-16">
              <div>
                <span className="inline-flex items-center gap-1.5 rounded-full bg-brand px-3 py-1 text-[11px] font-extrabold uppercase tracking-wide text-navy">
                  {slide.eyebrow}
                </span>
                {active === 0 ? (
                  <h1 className="mt-3.5 text-2xl font-extrabold leading-tight tracking-tight text-white sm:text-3xl lg:text-[34px]">
                    {slide.title}
                  </h1>
                ) : (
                  <h2 className="mt-3.5 text-2xl font-extrabold leading-tight tracking-tight text-white sm:text-3xl lg:text-[34px]">
                    {slide.title}
                  </h2>
                )}
                <p className="mt-2.5 max-w-xl text-sm leading-relaxed text-slate-200">
                  {slide.description}
                </p>
              </div>

              <div className="mt-5 flex flex-wrap items-center gap-2.5">
                {slide.ctaKind === "address" ? (
                  <button
                    type="button"
                    onClick={openAddress}
                    className="inline-flex items-center gap-2 rounded-full bg-brand px-5 py-2.5 text-sm font-bold text-navy shadow-sm transition hover:bg-brand-dark"
                  >
                    <MapPin className="h-4 w-4" aria-hidden />
                    {slide.ctaLabel}
                  </button>
                ) : (
                  <Link
                    to={slide.ctaTo ?? "/"}
                    className="inline-flex items-center gap-2 rounded-full bg-brand px-5 py-2.5 text-sm font-bold text-navy shadow-sm transition hover:bg-brand-dark"
                  >
                    {slide.ctaLabel}
                    <ArrowRight className="h-4 w-4" aria-hidden />
                  </Link>
                )}

                {slide.secondaryLabel && slide.secondaryTo && (
                  <Link
                    to={slide.secondaryTo}
                    className="inline-flex items-center gap-1.5 rounded-full border border-white/25 bg-white/10 px-4 py-2.5 text-sm font-semibold text-white transition hover:bg-white/20"
                  >
                    {slide.secondaryLabel}
                  </Link>
                )}
              </div>
            </div>

            {/* Hình minh họa món ăn */}
            <div className="relative hidden sm:col-span-5 sm:block">
              <img
                src={slide.image}
                alt={slide.imageAlt}
                className="h-full w-full object-cover"
              />
              <div className="absolute inset-0 bg-gradient-to-r from-navy/85 via-navy/25 to-transparent" />
              <span className="absolute bottom-3 right-3 rounded-full bg-black/60 px-2.5 py-1 text-[10px] font-medium text-white backdrop-blur-sm">
                Ảnh minh họa · AI
              </span>
              <span className="absolute right-3 top-3 rounded-full bg-white/95 px-3 py-1 text-xs font-bold text-navy shadow-sm">
                {slide.badgeText}
              </span>
            </div>
          </div>

          {/* Điều hướng trái/phải & chấm tròn */}
          <div className="absolute bottom-4 left-6 z-10 flex items-center gap-3 sm:left-8">
            <div
              className="flex items-center gap-1.5"
              role="tablist"
              aria-label="Chọn banner"
            >
              {slides.map((item, index) => (
                <button
                  key={item.id}
                  type="button"
                  role="tab"
                  aria-selected={index === active}
                  aria-label={`Banner ${index + 1}: ${item.title}`}
                  onClick={() => setActive(index)}
                  className={`h-2 rounded-full transition-all ${
                    index === active
                      ? "w-6 bg-brand"
                      : "w-2 bg-white/40 hover:bg-white/70"
                  }`}
                />
              ))}
            </div>
            <div className="ml-2 flex items-center gap-1">
              <button
                type="button"
                onClick={prev}
                aria-label="Banner trước"
                className="grid h-7 w-7 place-items-center rounded-full bg-white/15 text-white transition hover:bg-white/30"
              >
                <ChevronLeft className="h-4 w-4" aria-hidden />
              </button>
              <button
                type="button"
                onClick={next}
                aria-label="Banner tiếp theo"
                className="grid h-7 w-7 place-items-center rounded-full bg-white/15 text-white transition hover:bg-white/30"
              >
                <ChevronRight className="h-4 w-4" aria-hidden />
              </button>
            </div>
          </div>
        </div>

        {/* 2 thẻ nổi bật bên phải (Desktop) */}
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:col-span-4 lg:grid-cols-1">
          <div className="flex flex-col justify-between rounded-2xl border border-amber-200/80 bg-brand-soft p-5 shadow-sm transition hover:shadow-md">
            <div className="flex items-start justify-between gap-3">
              <div>
                <span className="inline-flex items-center gap-1 text-xs font-bold uppercase tracking-wide text-navy">
                  <Sparkles
                    className="h-3.5 w-3.5 text-amber-600"
                    aria-hidden
                  />
                  Cá nhân hóa khẩu vị
                </span>
                <p className="mt-1.5 text-base font-extrabold text-navy">
                  Trả lời 5 câu, nhận Top 5 món hợp gu
                </p>
                <p className="mt-1 text-xs leading-relaxed text-ink/80">
                  Lọc theo vùng miền, mức cay và loại trừ nguyên liệu bạn không
                  dùng.
                </p>
              </div>
            </div>
            <Link
              to={user?.role === "customer" ? "/onboarding/taste" : "/register"}
              className="mt-3 inline-flex items-center gap-1.5 text-xs font-bold text-navy hover:underline"
            >
              {user?.role === "customer"
                ? "Thiết lập khẩu vị ngay"
                : "Đăng ký để khai báo khẩu vị"}
              <ArrowRight className="h-3.5 w-3.5" aria-hidden />
            </Link>
          </div>

          <div className="flex flex-col justify-between rounded-2xl border border-gray-200 bg-white p-5 shadow-sm transition hover:shadow-md">
            <div>
              <span className="inline-flex items-center gap-1 text-xs font-bold uppercase tracking-wide text-success">
                <Store className="h-3.5 w-3.5" aria-hidden />
                Đặt món minh bạch
              </span>
              <p className="mt-1.5 text-base font-extrabold text-navy">
                Quán tự giao · Thanh toán khi nhận món
              </p>
              <p className="mt-1 text-xs leading-relaxed text-muted">
                Mỗi đơn thuộc một quán đang mở cửa và nằm trong phạm vi giao đã
                đăng ký.
              </p>
            </div>
            <button
              type="button"
              onClick={openAddress}
              className="mt-3 inline-flex items-center gap-1.5 text-xs font-bold text-navy hover:underline"
            >
              {location
                ? `Đang xem quanh ${location.label}`
                : "Chọn vị trí để xem khoảng cách"}
              <ArrowRight className="h-3.5 w-3.5" aria-hidden />
            </button>
          </div>
        </div>
      </div>
    </section>
  );
}
