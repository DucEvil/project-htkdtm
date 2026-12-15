import { cleanup, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, it, vi } from "vitest";
import { MemoryRouter } from "react-router-dom";
import AppRouter from "../src/router";
import { AuthContext, type AuthState } from "../src/contexts/authState";
import {
  getAdminDataQuality,
  listAdminUsers,
  updateAdminUserRole,
} from "../src/api/admin";
import { getRecipeStats } from "../src/api/recipes";
import { getVendorStats } from "../src/api/vendor";
import { ApiError } from "../src/api/client";
import type { UserRole } from "../src/types/auth";
import type {
  AdminUserPage,
  DataQualityReport,
  VendorStats,
} from "../src/types/insights";
import { minusDays, vietnamToday } from "../src/utils/insights";

vi.mock("../src/api/admin", () => ({
  listAdminUsers: vi.fn(),
  updateAdminUserRole: vi.fn(),
  getAdminDataQuality: vi.fn(),
}));
vi.mock("../src/api/vendor", () => ({ getVendorStats: vi.fn() }));
vi.mock("../src/api/recipes", () => ({
  getRecipeStats: vi.fn(async () => ({
    catalog_size: 4000,
    searches: 325,
    with_results: 298,
    full_matches: 107,
  })),
}));

afterEach(() => {
  cleanup();
  vi.resetAllMocks();
});

function auth(role: UserRole): AuthState {
  return {
    user: {
      id: 9,
      full_name: "Người dùng",
      email: "u@example.vn",
      role,
      is_simulated: false,
      created_at: "2026-11-27T00:00:00Z",
    },
    status: "authenticated",
    persisted: true,
    error: "",
    signIn: vi.fn(),
    signOut: vi.fn(),
    retry: vi.fn(),
  };
}

function mount(path: string, role: UserRole) {
  render(
    <AuthContext.Provider value={auth(role)}>
      <MemoryRouter initialEntries={[path]}>
        <AppRouter />
      </MemoryRouter>
    </AuthContext.Provider>,
  );
}

const stats: VendorStats = {
  restaurant_id: 1,
  from_date: "2026-11-24",
  to_date: "2026-11-26",
  timezone: "Asia/Ho_Chi_Minh",
  total_orders: 4,
  simulated_orders: 1,
  orders_by_status: {
    pending: 1,
    confirmed: 0,
    preparing: 0,
    delivering: 0,
    completed: 2,
    cancelled: 1,
    rejected: 0,
  },
  completed_revenue: 120000,
  average_completed_order_value: 60000,
  completion_rate: 2 / 3,
  top_items: [
    { menu_item_id: 1, name: "Phở bò tái", quantity: 3, revenue: 120000 },
  ],
  reviews: { count: 2, average_rating: 4.5 },
  daily: [
    { date: "2026-11-24", orders: 1, completed_orders: 0, revenue: 0 },
    { date: "2026-11-25", orders: 2, completed_orders: 1, revenue: 80000 },
    { date: "2026-11-26", orders: 1, completed_orders: 1, revenue: 40000 },
  ],
};

it("vendor stats shows KPI tiles, chart, table and status counts", async () => {
  vi.mocked(getVendorStats).mockResolvedValue(stats);
  mount("/vendor/stats", "vendor");
  expect(
    await screen.findByText("120.000 đ", { selector: ".insights-value" }),
  ).toBeTruthy();
  expect(getVendorStats).toHaveBeenCalledWith(
    {},
    { signal: expect.any(AbortSignal) },
  );
  expect(screen.getByText("66,7%")).toBeTruthy();
  expect(screen.getByText("4,5/5")).toBeTruthy();
  expect(screen.getByText(/Gồm 1 đơn mô phỏng/)).toBeTruthy();
  expect(
    screen.getByRole("img", { name: /Doanh thu hoàn tất theo ngày/ }),
  ).toBeTruthy();
  expect(screen.getByText("Phở bò tái")).toBeTruthy();
  const table = screen.getByText("2026-11-25").closest("tr")!;
  expect(within(table).getByText("80.000 đ")).toBeTruthy();
});

it("vendor stats presets and custom range send Vietnam dates", async () => {
  vi.mocked(getVendorStats).mockResolvedValue(stats);
  mount("/vendor/stats", "vendor");
  await screen.findByText("Phở bò tái");
  await userEvent.click(screen.getByRole("button", { name: "7 ngày" }));
  const today = vietnamToday();
  expect(getVendorStats).toHaveBeenLastCalledWith(
    { from_date: minusDays(today, 6), to_date: today },
    { signal: expect.any(AbortSignal) },
  );
  await screen.findByText("Phở bò tái");
  const from = screen.getByLabelText("Từ ngày");
  await userEvent.type(from, "2026-10-01");
  await userEvent.click(screen.getByRole("button", { name: "Xem khoảng này" }));
  expect(getVendorStats).toHaveBeenLastCalledWith(
    { from_date: "2026-10-01", to_date: undefined },
    { signal: expect.any(AbortSignal) },
  );
});

it("vendor without restaurant is sent to profile", async () => {
  vi.mocked(getVendorStats).mockRejectedValue(
    new ApiError("Không tìm thấy", 404, "NOT_FOUND"),
  );
  mount("/vendor/stats", "vendor");
  expect(
    await screen.findByRole("link", { name: "Tạo hồ sơ quán" }),
  ).toBeTruthy();
});

it("vendor stats is not available to customers", async () => {
  mount("/vendor/stats", "customer");
  expect(getVendorStats).not.toHaveBeenCalled();
});

const users: AdminUserPage = {
  items: [
    {
      id: 2,
      email: "vendor2@example.vn",
      full_name: "Chủ quán Hai",
      role: "vendor",
      is_simulated: true,
      created_at: "2026-11-20T00:00:00Z",
      restaurant_count: 1,
      order_count: 0,
    },
  ],
  total: 25,
  offset: 0,
  limit: 20,
  role_counts: { customer: 20, vendor: 4, admin: 1 },
};

it("admin users filters by role, searches and paginates", async () => {
  vi.mocked(listAdminUsers).mockResolvedValue(users);
  mount("/admin/users", "admin");
  expect(await screen.findByText("Chủ quán Hai")).toBeTruthy();
  expect(screen.getByText("Mô phỏng")).toBeTruthy();
  expect(screen.getByText("25 tài khoản")).toBeTruthy();
  await userEvent.selectOptions(screen.getByLabelText("Vai trò"), "vendor");
  expect(listAdminUsers).toHaveBeenLastCalledWith(
    { offset: 0, limit: 20, role: "vendor", q: undefined },
    { signal: expect.any(AbortSignal) },
  );
  await screen.findByText("Chủ quán Hai");
  await userEvent.type(
    screen.getByLabelText("Tìm theo email hoặc họ tên"),
    "  hai ",
  );
  await userEvent.click(screen.getByRole("button", { name: "Tìm" }));
  expect(listAdminUsers).toHaveBeenLastCalledWith(
    { offset: 0, limit: 20, role: "vendor", q: "hai" },
    { signal: expect.any(AbortSignal) },
  );
  await screen.findByText("Chủ quán Hai");
  await userEvent.click(screen.getByRole("button", { name: "Trang sau" }));
  expect(listAdminUsers).toHaveBeenLastCalledWith(
    { offset: 20, limit: 20, role: "vendor", q: "hai" },
    { signal: expect.any(AbortSignal) },
  );
});

it("admin xác nhận vai trò, xử lý lỗi và cập nhật danh sách bằng dữ liệu máy chủ", async () => {
  HTMLDialogElement.prototype.close = function () {
    this.open = false;
  };
  const customer = {
    ...users.items[0],
    id: 1,
    full_name: "Trần Anh",
    restaurant_count: 0,
    role: "customer" as const,
  };
  const self = {
    ...customer,
    id: 9,
    full_name: "Quản trị",
    role: "admin" as const,
  };
  const updated = { ...customer, role: "admin" as const };
  vi.mocked(listAdminUsers)
    .mockResolvedValueOnce({
      ...users,
      items: [self, ...users.items, customer],
    })
    .mockResolvedValue({
      ...users,
      items: [self, updated],
      role_counts: { customer: 19, vendor: 4, admin: 2 },
    });
  vi.mocked(updateAdminUserRole)
    .mockRejectedValueOnce(
      new ApiError("Đơn hàng đang xử lý.", 409, "USER_HAS_ACTIVE_ORDER"),
    )
    .mockResolvedValueOnce(updated);
  mount("/admin/users", "admin");
  const target = await screen.findByRole("button", {
    name: "Đổi vai trò của Trần Anh",
  });
  expect(
    screen.getAllByRole("button", { name: /Đổi vai trò của/ }),
  ).toHaveLength(1);
  await userEvent.click(target);
  const confirm = screen.getByRole("button", { name: "Xác nhận đổi" });
  expect(confirm.hasAttribute("disabled")).toBe(true);
  await userEvent.selectOptions(screen.getByLabelText("Vai trò mới"), "admin");
  expect(screen.getByText(/quyền quản lý người dùng/)).toBeTruthy();
  expect(updateAdminUserRole).not.toHaveBeenCalled();
  await userEvent.click(confirm);
  await screen.findByText("Đơn hàng đang xử lý.");
  expect(listAdminUsers).toHaveBeenCalledTimes(1);
  await userEvent.click(confirm);
  await screen.findByText("Đã đổi vai trò của Trần Anh thành Quản trị viên.");
  expect(updateAdminUserRole).toHaveBeenLastCalledWith(1, "admin", "customer");
  expect(listAdminUsers).toHaveBeenCalledTimes(2);
  const row = (await screen.findByText("Trần Anh")).closest("tr")!;
  expect(within(row).getByText("Quản trị viên")).toBeTruthy();
  expect(screen.getByText("2", { selector: ".insights-value" })).toBeTruthy();
});

const report: DataQualityReport = {
  generated_at: "2026-12-05T03:00:00Z",
  passed: false,
  include_simulated: false,
  reconciliation: [
    {
      name: "completed_revenue",
      description: "Doanh thu đơn completed (VND)",
      source: 99000,
      fact: 80000,
      passed: false,
    },
  ],
  quality_checks: [
    {
      name: "order_total_mismatch",
      description: "Đơn có tổng tiền khác tổng các món",
      severity: "error",
      violations: 1,
      passed: false,
    },
    {
      name: "vendor_without_restaurant",
      description: "Tài khoản vendor chưa gắn với quán nào",
      severity: "warning",
      violations: 3,
      passed: false,
    },
    {
      name: "menu_item_non_positive_price",
      description: "Món có giá không dương",
      severity: "error",
      violations: 0,
      passed: true,
    },
  ],
  kpis: [
    { name: "rec_ctr", description: "CTR", value: 0.25 },
    { name: "completion_rate", description: "Đơn đã kết thúc", value: 0.8 },
    { name: "overall_completion_rate", description: "Tổng đơn", value: 0.6 },
    { name: "completed_revenue", description: "Doanh thu", value: 80000 },
    { name: "average_rating", description: "Điểm", value: null },
  ],
};

it("admin data quality shows failures with icon labels and KPIs", async () => {
  vi.mocked(getAdminDataQuality).mockResolvedValue(report);
  mount("/admin/data-quality", "admin");
  expect(
    await screen.findByText(/Có lỗi đối soát hoặc lỗi dữ liệu/),
  ).toBeTruthy();
  expect(screen.getByText(/1 cảnh báo/)).toBeTruthy();
  expect(screen.getByText("25%")).toBeTruthy();
  expect(screen.getByText("Hoàn tất trong số đơn đã kết thúc")).toBeTruthy();
  expect(screen.getByText("Tỷ lệ hoàn tất chung")).toBeTruthy();
  expect(screen.getByText("80%")).toBeTruthy();
  expect(screen.getByText("60%")).toBeTruthy();
  expect(screen.getByText("80.000 đ")).toBeTruthy();
  expect(screen.getByText("—")).toBeTruthy();
  expect(await screen.findByText("Khớp đủ danh sách")).toBeTruthy();
  expect(screen.getByText("298")).toBeTruthy();
  const mismatch = screen.getByText("order_total_mismatch").closest("tr")!;
  expect(within(mismatch).getByText("Lỗi")).toBeTruthy();
  const warning = screen.getByText("vendor_without_restaurant").closest("tr")!;
  expect(within(warning).getByText("Cảnh báo")).toBeTruthy();
  const ok = screen.getByText("menu_item_non_positive_price").closest("tr")!;
  expect(within(ok).getByText("Đạt")).toBeTruthy();
  await userEvent.click(
    screen.getByRole("button", { name: "Chạy lại kiểm tra" }),
  );
  expect(getAdminDataQuality).toHaveBeenCalledTimes(2);
  expect(getRecipeStats).toHaveBeenCalledTimes(2);
});

it("admin data quality can include simulated data in KPIs", async () => {
  vi.mocked(getAdminDataQuality).mockImplementation(
    async ({ includeSimulated = false } = {}) => ({
      ...report,
      include_simulated: includeSimulated,
    }),
  );
  mount("/admin/data-quality", "admin");
  expect(await screen.findByText(/đã loại dữ liệu mô phỏng/)).toBeTruthy();
  expect(getAdminDataQuality).toHaveBeenLastCalledWith(
    { includeSimulated: false },
    { signal: expect.any(AbortSignal) },
  );
  await userEvent.click(screen.getByLabelText("Tính KPI cả dữ liệu mô phỏng"));
  expect(await screen.findByText(/gồm cả dữ liệu mô phỏng/)).toBeTruthy();
  expect(getAdminDataQuality).toHaveBeenLastCalledWith(
    { includeSimulated: true },
    { signal: expect.any(AbortSignal) },
  );
});
