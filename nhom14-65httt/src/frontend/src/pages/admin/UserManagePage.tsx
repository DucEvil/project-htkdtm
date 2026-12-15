import { UserCog, Users as UsersIcon } from "lucide-react";
import { useCallback, useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import { listAdminUsers, updateAdminUserRole } from "../../api/admin";
import { ApiError, errorMessage } from "../../api/client";
import AccountDialog from "../../components/auth/AccountDialog";
import { Notice } from "../../components/common/Feedback";
import StatTile from "../../components/charts/StatTile";
import { useAuth } from "../../hooks/useAuth";
import { useNotify } from "../../hooks/useNotify";
import { usePublicData } from "../../hooks/usePublicData";
import type { UserRole } from "../../types/auth";
import type { AdminUser } from "../../types/insights";
import { orderTime } from "../../utils/orders";
import { roleLabels } from "../../utils/auth";
import "../insights.css";
import "./users.css";

const LIMIT = 20;
const ROLES: UserRole[] = ["customer", "vendor", "admin"];

export default function UserManagePage() {
  const { user } = useAuth();
  return user ? <Users key={user.id} adminId={user.id} /> : null;
}

function RoleDialog({
  account,
  onClose,
  onRefresh,
}: {
  account: AdminUser;
  onClose: () => void;
  onRefresh: (changed: boolean) => void;
}) {
  const [role, setRole] = useState(account.role);
  const [error, setError] = useState("");
  const notify = useNotify();

  async function save() {
    setError("");
    try {
      const updated = await updateAdminUserRole(account.id, role, account.role);
      onRefresh(true);
      notify(
        `Đã đổi vai trò của ${updated.full_name} thành ${roleLabels[updated.role]}.`,
      );
    } catch (err) {
      if (
        err instanceof ApiError &&
        (err.code === "ROLE_CHANGED" || err.status === 404)
      ) {
        onRefresh(false);
        notify(
          "Tài khoản đã thay đổi. Danh sách đã được tải lại, vui lòng kiểm tra.",
          "error",
        );
      } else {
        setError(errorMessage(err));
      }
    }
  }

  return (
    <AccountDialog
      title="Đổi vai trò"
      submitLabel="Xác nhận đổi"
      disabled={role === account.role}
      onClose={onClose}
      onSave={save}
    >
      <div className="admin-user-summary">
        <strong>{account.full_name}</strong>
        <span>{account.email}</span>
        <p>Vai trò hiện tại · {roleLabels[account.role]}</p>
      </div>
      <div>
        <label htmlFor="new-role">Vai trò mới</label>
        <select
          id="new-role"
          value={role}
          onChange={(e) => {
            setRole(e.target.value as UserRole);
            setError("");
          }}
        >
          {ROLES.map((value) => (
            <option key={value} value={value}>
              {roleLabels[value]}
            </option>
          ))}
        </select>
      </div>
      {error ? (
        <Notice tone="error" reveal>
          {error}
        </Notice>
      ) : (
        role !== account.role && (
          <Notice tone="info">
            {role === "admin"
              ? "Tài khoản sẽ có quyền quản lý người dùng, duyệt quán và xem báo cáo toàn hệ thống."
              : "Tài khoản sẽ mất quyền của vai trò cũ. Lịch sử đơn hàng vẫn được lưu."}{" "}
            Thay đổi có hiệu lực ngay sau khi xác nhận.
          </Notice>
        )
      )}
    </AccountDialog>
  );
}

function Users({ adminId }: { adminId: number }) {
  const [editing, setEditing] = useState<AdminUser | null>(null);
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
    <section className="insights-page admin-users">
      <Link className="insights-back" to="/admin/dashboard">
        ← Tổng quan quản trị
      </Link>
      <span className="eyebrow">
        <UsersIcon size={15} aria-hidden /> VỊ VIỆT · NGƯỜI DÙNG
      </span>
      <h1>Quản lý người dùng</h1>
      <p>
        Tìm tài khoản và thay đổi vai trò. Tài khoản đang quản lý quán hoặc có
        đơn chưa xử lý xong cần giữ vai trò hiện tại.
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
                <table className="insights-table admin-users-table">
                  <thead>
                    <tr>
                      <th>Tài khoản</th>
                      <th>Vai trò</th>
                      <th className="num">Quán</th>
                      <th className="num">Đơn</th>
                      <th>Ngày tạo</th>
                      <th>Thao tác</th>
                    </tr>
                  </thead>
                  <tbody>
                    {page.items.map((u) => (
                      <tr key={u.id}>
                        <td>
                          <strong>{u.full_name}</strong>{" "}
                          {u.is_simulated && (
                            <span className="insights-badge">Mô phỏng</span>
                          )}
                          <span className="admin-user-email">{u.email}</span>
                          <small>ID #{u.id}</small>
                        </td>
                        <td data-label="Vai trò">{roleLabels[u.role]}</td>
                        <td data-label="Quán" className="num">
                          {u.restaurant_count}
                        </td>
                        <td data-label="Đơn" className="num">
                          {u.order_count}
                        </td>
                        <td data-label="Ngày tạo">{orderTime(u.created_at)}</td>
                        <td>
                          {u.id === adminId ? (
                            <span className="insights-badge good">
                              Tài khoản của bạn
                            </span>
                          ) : u.restaurant_count > 0 ? (
                            <span className="admin-user-linked">
                              Đang quản lý quán
                            </span>
                          ) : (
                            <button
                              className="button secondary"
                              aria-haspopup="dialog"
                              aria-label={`Đổi vai trò của ${u.full_name}`}
                              onClick={() => setEditing(u)}
                            >
                              <UserCog size={17} aria-hidden /> Đổi vai trò
                            </button>
                          )}
                        </td>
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
      {editing && (
        <RoleDialog
          account={editing}
          onClose={() => setEditing(null)}
          onRefresh={(changed) => {
            setEditing(null);
            if (changed && role && offset > 0 && page?.items.length === 1) {
              setOffset(offset - LIMIT);
            } else {
              result.retry();
            }
          }}
        />
      )}
    </section>
  );
}
