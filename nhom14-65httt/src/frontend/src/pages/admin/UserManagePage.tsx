import { Users as UsersIcon } from "lucide-react";
import { useCallback, useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import { listAdminUsers } from "../../api/admin";
import { errorMessage } from "../../api/client";
import StatTile from "../../components/charts/StatTile";
import { useAuth } from "../../hooks/useAuth";
import { usePublicData } from "../../hooks/usePublicData";
import type { UserRole } from "../../types/auth";
import { orderTime } from "../../utils/orders";
import { roleLabels } from "../../utils/auth";
import "../insights.css";

const LIMIT = 20;
const ROLES: UserRole[] = ["customer", "vendor", "admin"];

export default function UserManagePage() {
  const { user } = useAuth();
  return user ? <Users key={user.id} /> : null;
}

function Users() {
  const [role, setRole] = useState<UserRole | undefined>();
  const [q, setQ] = useState("");
  const [search, setSearch] = useState<string | undefined>();
  const [offset, setOffset] = useState(0);
  const load = useCallback(
    (signal: AbortSignal) =>
      listAdminUsers({ offset, limit: LIMIT, role, q: search }, { signal }),
    [offset, role, search],
  );
  const result = usePublicData(load);
  const page = result.data;

  function submit(event: FormEvent) {
    event.preventDefault();
    setOffset(0);
    setSearch(q.trim() || undefined);
  }

  return (
    <section className="insights-page">
      <Link className="insights-back" to="/admin/dashboard">
        ← Tổng quan quản trị
      </Link>
      <span className="eyebrow">
        <UsersIcon size={15} aria-hidden /> VỊ VIỆT · NGƯỜI DÙNG
      </span>
      <h1>Quản lý người dùng</h1>
      <p>
        Danh sách tài khoản theo vai trò, số quán đang quản lý và số đơn đã đặt.
        Tài khoản mô phỏng được đánh dấu riêng.
      </p>
      {page && (
        <div className="insights-tiles">
          {ROLES.map((r) => (
            <StatTile
              key={r}
              title={roleLabels[r]}
              value={(page.role_counts[r] ?? 0).toLocaleString("vi-VN")}
            />
          ))}
        </div>
      )}
      <form className="insights-filters" onSubmit={submit}>
        <label>
          Vai trò
          <select
            value={role ?? ""}
            onChange={(e) => {
              setOffset(0);
              setRole((e.target.value || undefined) as UserRole | undefined);
            }}
          >
            <option value="">Tất cả</option>
            {ROLES.map((r) => (
              <option key={r} value={r}>
                {roleLabels[r]}
              </option>
            ))}
          </select>
        </label>
        <label>
          Tìm theo email hoặc họ tên
          <input
            type="search"
            maxLength={100}
            value={q}
            onChange={(e) => setQ(e.target.value)}
          />
        </label>
        <button type="submit">Tìm</button>
      </form>
      {result.loading ? (
        <p role="status">Đang tải danh sách người dùng…</p>
      ) : result.error ? (
        <div className="insights-panel">
          <p role="alert">{errorMessage(result.error)}</p>
          <button className="button secondary" onClick={result.retry}>
            Thử lại
          </button>
        </div>
      ) : (
        page && (
          <div className="insights-panel">
            <h2>{page.total.toLocaleString("vi-VN")} tài khoản</h2>
            {page.items.length === 0 ? (
              <p>Không có tài khoản phù hợp.</p>
            ) : (
              <div className="insights-table-wrap">
                <table className="insights-table">
                  <thead>
                    <tr>
                      <th>ID</th>
                      <th>Họ tên</th>
                      <th>Email</th>
                      <th>Vai trò</th>
                      <th className="num">Quán</th>
                      <th className="num">Đơn</th>
                      <th>Ngày tạo</th>
                    </tr>
                  </thead>
                  <tbody>
                    {page.items.map((u) => (
                      <tr key={u.id}>
                        <td className="num">{u.id}</td>
                        <td>
                          {u.full_name}{" "}
                          {u.is_simulated && (
                            <span className="insights-badge">Mô phỏng</span>
                          )}
                        </td>
                        <td>{u.email}</td>
                        <td>{roleLabels[u.role]}</td>
                        <td className="num">{u.restaurant_count}</td>
                        <td className="num">{u.order_count}</td>
                        <td>{orderTime(u.created_at)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
            <div className="insights-pagination">
              <button
                disabled={offset === 0}
                onClick={() => setOffset(Math.max(0, offset - LIMIT))}
              >
                Trang trước
              </button>
              <span>
                {page.total === 0
                  ? "0"
                  : `${offset + 1}–${Math.min(offset + LIMIT, page.total)}`}{" "}
                / {page.total}
              </span>
              <button
                disabled={offset + LIMIT >= page.total}
                onClick={() => setOffset(offset + LIMIT)}
              >
                Trang sau
              </button>
            </div>
          </div>
        )
      )}
    </section>
  );
}
