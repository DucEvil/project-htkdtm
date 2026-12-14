import { Link } from "react-router-dom";
import { UtensilsCrossed } from "lucide-react";
import { useAuth } from "../../hooks/useAuth";
import { roleHome } from "../../utils/auth";

export default function Footer() {
  const { user } = useAuth();
  return (
    <footer className="vv-page-footer">
      <div>
        <Link to="/" className="vv-signature">
          <UtensilsCrossed aria-hidden size={18} /> Vị Việt.
        </Link>
        <span>Hương vị Việt, gần bạn hơn.</span>
        <Link to="/search">Khám phá món ngon</Link>
        {user ? (
          <Link to={roleHome(user.role)}>Tài khoản của bạn</Link>
        ) : (
          <Link to="/register">Tạo tài khoản</Link>
        )}
        <small>Nhóm 14 · 65HTTT</small>
      </div>
    </footer>
  );
}
