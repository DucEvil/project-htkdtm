import { cleanup, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { AuthContext, type AuthState } from "../src/contexts/authState";
import AccountPage from "../src/pages/AccountPage";
import DashboardPage from "../src/pages/admin/DashboardPage";
import { LOCAL_SUPERSET_URL, resolveSupersetUrl } from "../src/utils/superset";
import * as adminApi from "../src/api/admin";

vi.mock("../src/api/admin", () => ({
  listAdminRestaurants: vi.fn(),
  listAdminCanonicalDishes: vi.fn(),
  listAdminIngredients: vi.fn(),
  listAdminUsers: vi.fn(),
}));

const adminAuth: AuthState = {
  user: {
    id: 1,
    full_name: "Quản trị",
    email: "admin@viviet.example",
    role: "admin",
    is_simulated: false,
    created_at: "2026-12-01T00:00:00Z",
  },
  status: "authenticated",
  error: "",
  persisted: true,
  signIn: vi.fn(),
  signOut: vi.fn(),
  retry: vi.fn(),
};

beforeEach(() => {
  const page = { items: [], total: 10, offset: 0, limit: 1 };
  vi.mocked(adminApi.listAdminRestaurants).mockResolvedValue(page);
  vi.mocked(adminApi.listAdminCanonicalDishes).mockResolvedValue(page);
  vi.mocked(adminApi.listAdminIngredients).mockResolvedValue(page);
  vi.mocked(adminApi.listAdminUsers).mockResolvedValue({
    ...page,
    role_counts: { customer: 5, vendor: 4, admin: 1 },
  });
});

afterEach(() => {
  cleanup();
  vi.unstubAllEnvs();
});

it("resolveSupersetUrl xác thực giao thức và fallback local khi chạy dev", () => {
  expect(
    resolveSupersetUrl("https://abc.us2a.app.preset.io/superset/dashboard/vi-viet/", false),
  ).toBe("https://abc.us2a.app.preset.io/superset/dashboard/vi-viet/");
  expect(resolveSupersetUrl("http://127.0.0.1:8088/superset/dashboard/vi-viet/", false)).toBe(
    "http://127.0.0.1:8088/superset/dashboard/vi-viet/",
  );
  expect(resolveSupersetUrl("javascript:alert(1)", false)).toBeNull();
  expect(resolveSupersetUrl("not-a-url", true)).toBeNull();
  expect(resolveSupersetUrl("", true)).toBe(LOCAL_SUPERSET_URL);
  expect(resolveSupersetUrl("", false)).toBeNull();
});

it("trang tài khoản admin và tổng quan hiển thị liên kết mở Apache Superset ở tab mới", () => {
  vi.stubEnv(
    "VITE_SUPERSET_URL",
    "https://demo.us2a.app.preset.io/superset/dashboard/vi-viet/",
  );
  render(
    <AuthContext.Provider value={adminAuth}>
      <MemoryRouter>
        <AccountPage />
        <DashboardPage />
      </MemoryRouter>
    </AuthContext.Provider>,
  );

  const accountLink = screen.getByRole("link", { name: /^Apache Superset$/i });
  expect(accountLink.getAttribute("href")).toBe(
    "https://demo.us2a.app.preset.io/superset/dashboard/vi-viet/",
  );
  expect(accountLink.getAttribute("target")).toBe("_blank");

  const dashboardLink = screen.getByRole("link", {
    name: /Mở báo cáo Apache Superset/i,
  });
  expect(dashboardLink.getAttribute("href")).toBe(
    "https://demo.us2a.app.preset.io/superset/dashboard/vi-viet/",
  );
  expect(dashboardLink.getAttribute("rel")).toContain("noopener");
});
