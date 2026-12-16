import { cleanup, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { MemoryRouter } from "react-router-dom";
import AppRouter from "../src/router";
import { AuthContext, type AuthState } from "../src/contexts/authState";
import {
  analyzeVendorReviews,
  getReviewInsights,
  listVendorReviews,
} from "../src/api/vendor";
import { ApiError } from "../src/api/client";
import type { ReviewInsights } from "../src/types/reviewInsights";

vi.mock("../src/api/vendor", () => ({
  analyzeVendorReviews: vi.fn(),
  getReviewInsights: vi.fn(),
  listVendorReviews: vi.fn(),
}));

const insights: ReviewInsights = {
  days: 90,
  total: 4,
  average_rating: 2.5,
  sentiments: { positive: 1, neutral: 0, negative: 3 },
  aspects: [
    {
      aspect: "delivery",
      label: "Giao hàng",
      mentions: 4,
      positive: 1,
      neutral: 0,
      negative: 3,
      negative_rate: 0.75,
    },
  ],
  actions: [
    {
      aspect: "delivery",
      label: "Giao hàng",
      priority: "high",
      reason: "3/4 lượt nhắc tới là chê",
      advice: "Dùng túi giữ nhiệt.",
      quotes: ["Món nguội ngắt."],
    },
  ],
  dishes: [
    {
      menu_item_id: 1,
      name: "Phở bò tái",
      reviews: 4,
      negative: 3,
      average_rating: 2.5,
    },
  ],
  ai_configured: false,
  analyzed_by_ai: 0,
};

beforeEach(() => {
  vi.mocked(getReviewInsights).mockResolvedValue(insights);
  vi.mocked(listVendorReviews).mockResolvedValue({
    items: [
      {
        id: 7,
        menu_item_id: 1,
        dish_name: "Phở bò tái",
        rating: 2,
        comment: "Giao quá chậm.",
        created_at: "2026-12-10T05:00:00Z",
        sentiment: "negative",
        aspects: { delivery: "negative" },
      },
    ],
    total: 1,
    offset: 0,
    limit: 10,
  });
});
afterEach(() => {
  cleanup();
  vi.resetAllMocks();
});

function mount(role: "vendor" | "customer" = "vendor") {
  const auth: AuthState = {
    user: {
      id: 9,
      full_name: "Chủ quán",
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
  render(
    <AuthContext.Provider value={auth}>
      <MemoryRouter initialEntries={["/vendor/reviews"]}>
        <AppRouter />
      </MemoryRouter>
    </AuthContext.Provider>,
  );
}

it("shows the priority action with evidence and the reviews behind it", async () => {
  mount();
  expect(await screen.findByText("Ưu tiên xử lý")).toBeTruthy();
  expect(screen.getByText("3/4 lượt nhắc tới là chê")).toBeTruthy();
  expect(screen.getByText("Món nguội ngắt.")).toBeTruthy();
  expect(await screen.findByText("Giao quá chậm.")).toBeTruthy();
  expect(screen.getByText("Giao hàng: Chê")).toBeTruthy();
});

it("filters reviews by the chosen aspect and sentiment", async () => {
  mount();
  await userEvent.click(
    await screen.findByRole("button", { name: /Giao hàng: 1 khen/ }),
  );
  expect(await screen.findByText("Nhận xét về giao hàng")).toBeTruthy();
  await userEvent.click(screen.getByRole("button", { name: "Chê" }));
  await waitFor(() =>
    expect(listVendorReviews).toHaveBeenLastCalledWith(
      {
        days: 90,
        aspect: "delivery",
        sentiment: "negative",
        offset: 0,
        limit: 10,
      },
      { signal: expect.any(AbortSignal) },
    ),
  );
});

it("runs the analysis, reports the result and reloads", async () => {
  vi.mocked(analyzeVendorReviews).mockResolvedValue({
    analyzed: 4,
    by_ai: 3,
    ai_configured: true,
  });
  mount();
  await screen.findByText("Ưu tiên xử lý");
  await userEvent.click(
    screen.getByRole("button", { name: "Phân tích nhận xét mới" }),
  );
  expect(
    await screen.findByText("Đã phân tích 4 nhận xét, 3 bằng Gemini."),
  ).toBeTruthy();
  expect(getReviewInsights).toHaveBeenCalledTimes(2);
});

it("explains empty periods, missing restaurants and blocks other roles", async () => {
  vi.mocked(getReviewInsights).mockResolvedValueOnce({ ...insights, total: 0 });
  mount();
  expect(
    await screen.findByText("Chưa có đánh giá trong khoảng này"),
  ).toBeTruthy();
  cleanup();
  vi.mocked(getReviewInsights).mockRejectedValueOnce(
    new ApiError("Chưa liên kết quán.", 404, "NOT_FOUND"),
  );
  mount();
  expect(await screen.findByText("Chưa có quán")).toBeTruthy();
  cleanup();
  mount("customer");
  expect(
    await screen.findByText("Trang này dành cho vai trò khác."),
  ).toBeTruthy();
});
