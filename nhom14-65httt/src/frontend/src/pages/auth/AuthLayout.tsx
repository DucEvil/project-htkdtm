import { UtensilsCrossed } from "lucide-react";
import type { ReactNode } from "react";
import { Link } from "react-router-dom";
import MaterialIcon from "../../components/auth/MaterialIcon";
import type { AuthDialogKind } from "../../components/auth/AuthDialog";
import "@fontsource/be-vietnam-pro/400.css";
import "@fontsource/be-vietnam-pro/500.css";
import "@fontsource/be-vietnam-pro/600.css";
import "@fontsource/be-vietnam-pro/700.css";
import "../../auth.css";

export default function AuthLayout({
  children,
  title,
  intro,
  mode = "login",
  onOpenDialog,
}: {
  children: ReactNode;
  title: string;
  intro: string;
  mode?: "login" | "register";
  onOpenDialog: (kind: AuthDialogKind) => void;
}) {
  return (
    <div className={`auth-root auth-root--${mode}`}>
      <a className="skip-link" href="#auth-main">
        Đến biểu mẫu
      </a>
      <header className="auth-topbar">
        <Link to="/" className="auth-back-link">
          <MaterialIcon name="arrow_back" />
          Về trang chủ
        </Link>
        <span>Hương vị Việt, gần bạn hơn.</span>
      </header>
      <main className="auth-card" id="auth-main" tabIndex={-1}>
        <aside className="auth-brand-panel" aria-label="Về Vị Việt">
          <Link to="/" className="auth-brand" aria-label="Vị Việt — Trang chủ">
            <span className="auth-brand-logo">
              <UtensilsCrossed size={24} aria-hidden />
            </span>
            <span>
              Vị Việt<span className="auth-brand-period">.</span>
            </span>
          </Link>
          <div className="auth-brand-copy">
            <span className="auth-overline">GẦN GŨI TỪ HƯƠNG VỊ</span>
            <h2>
              Món quen mỗi ngày.
              <br />
              <span>Niềm vui mỗi bữa.</span>
            </h2>
            <p>
              Một chút thân quen, một chút khám phá.
              <br />
              Cùng Vị Việt bắt đầu từ bữa ăn bạn yêu.
            </p>
          </div>
          <figure className="auth-illustration">
            <img
              src={
                mode === "register"
                  ? "/images/dishes/rice-illustration.jpg"
                  : "/images/dishes/bun-illustration.jpg"
              }
              alt=""
            />
            <figcaption>Ảnh minh họa · AI</figcaption>
          </figure>
          <div className="auth-brand-note">
            <MaterialIcon name="check_circle" />
            <span>Đậm vị Việt. Trọn niềm vui.</span>
          </div>
        </aside>
        <section className="auth-form-panel-md" aria-labelledby="auth-title">
          <div className="auth-form-content">
            <span className="auth-form-overline">
              {mode === "register"
                ? "BẮT ĐẦU CÙNG VỊ VIỆT"
                : "CHÀO BẠN ĐẾN VỚI VỊ VIỆT"}
            </span>
            <h1 id="auth-title">{title}</h1>
            <p className="auth-intro">{intro}</p>
            {children}
          </div>
        </section>
      </main>
      <footer className="auth-footer">
        <span>Vị Việt · Nhóm 14 · 65HTTT</span>
        <div>
          <button type="button" onClick={() => onOpenDialog("terms")}>
            Điều khoản sử dụng
          </button>
          <button type="button" onClick={() => onOpenDialog("privacy")}>
            Chính sách bảo mật
          </button>
        </div>
      </footer>
    </div>
  );
}
