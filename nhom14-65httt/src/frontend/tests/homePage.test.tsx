import { cleanup, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import {
  afterEach,
  beforeAll,
  beforeEach,
  describe,
  expect,
  it,
  vi,
} from "vitest";
import { MemoryRouter } from "react-router-dom";
import AppRouter from "../src/router";
import { AuthContext, type AuthState } from "../src/contexts/authState";
import * as restaurantsApi from "../src/api/restaurants";
import * as searchApi from "../src/api/search";
import * as menuApi from "../src/api/menu";
import * as recApi from "../src/api/recommendations";
import { dish, restaurant } from "./fixtures/catalog";
import type { MenuItemPublic } from "../src/types/menu";
import type { RestaurantPublic } from "../src/types/restaurant";

vi.mock("../src/api/restaurants", () => ({
  listRestaurants: vi.fn(),
  getRestaurant: vi.fn(),
}));
vi.mock("../src/api/search", () => ({
  searchDishes: vi.fn(),
  searchRestaurants: vi.fn(),
}));
vi.mock("../src/api/menu", () => ({
  getMenuItem: vi.fn(),
  getRestaurantMenu: vi.fn(),
  listCanonicalDishes: vi.fn(),
  listIngredients: vi.fn(),
}));
vi.mock("../src/api/recommendations", () => ({
  getRecommendations: vi.fn(),
}));

const r1: RestaurantPublic = {
  ...restaurant,
  id: 1,
  name: "Phở Gia Truyền Hà Nội",
  address: "175 Tây Sơn, Đống Đa",
  opens_at: "06:30",
  closes_at: "21:30",
  accepting_orders: true,
  is_open: true,
  can_receive_orders: true,
};

const r2: RestaurantPublic = {
  ...restaurant,
  id: 2,
  name: "Cơm Tấm Sài Gòn 68",
  address: "12 Chùa Bộc, Đống Đa",
  opens_at: "10:00",
  closes_at: "22:00",
  accepting_orders: true,
  is_open: true,
  can_receive_orders: true,
};

const m1: MenuItemPublic = {
  ...dish,
  id: 101,
  restaurant_id: 1,
  restaurant_name: r1.name,
  name: "Phở bò tái chín",
  price: 45000,
  is_available: true,
  ingredients_verified: true,
  image_url: "/images/dishes/bun-illustration.jpg",
  canonical_dish: {
    id: 1,
    name: "Phở bò",
    region: "Miền Bắc",
    method: "nước",
    spice_level: 0,
    ingredients: ["thịt bò", "bánh phở"],
    labels: ["bún phở"],
  },
};

const m2: MenuItemPublic = {
  ...dish,
  id: 201,
  restaurant_id: 2,
  restaurant_name: r2.name,
  name: "Cơm tấm sườn bì chả",
  price: 55000,
  is_available: true,
  ingredients_verified: false,
  image_url: "/images/dishes/rice-illustration.jpg",
  canonical_dish: {
    id: 2,
    name: "Cơm tấm",
    region: "Miền Nam",
    method: "nướng",
    spice_level: 1,
    ingredients: ["gạo tấm", "sườn heo"],
    labels: ["cơm"],
  },
};

const guestAuth: AuthState = {
  user: null,
  status: "anonymous",
  persisted: true,
  error: "",
  signIn: vi.fn(),
  signOut: vi.fn(),
  retry: vi.fn(),
};

const customerAuth: AuthState = {
  ...guestAuth,
  status: "authenticated",
  user: {
    id: 10,
    email: "khach@example.vn",
    full_name: "Minh Anh",
    role: "customer",
    is_simulated: false,
    created_at: "2026-11-26T00:00:00Z",
  },
};

function mountHome(auth: AuthState = guestAuth) {
  return render(
    <MemoryRouter
      initialEntries={["/"]}
      future={{ v7_startTransition: true, v7_relativeSplatPath: true }}
    >
      <AuthContext.Provider value={auth}>
        <AppRouter />
      </AuthContext.Provider>
    </MemoryRouter>,
  );
}

beforeAll(() => {
  HTMLDialogElement.prototype.showModal = function () {
    this.open = true;
  };
  HTMLDialogElement.prototype.close = function () {
    this.open = false;
  };
});

beforeEach(() => {
  sessionStorage.clear();
  localStorage.clear();
  vi.mocked(restaurantsApi.listRestaurants).mockResolvedValue({
    items: [r1, r2],
    total: 2,
    offset: 0,
    limit: 40,
  });
  vi.mocked(menuApi.getRestaurantMenu).mockImplementation(async (id) =>
    id === 1 ? [m1] : [m2],
  );
  vi.mocked(searchApi.searchRestaurants).mockResolvedValue({
    items: [
      { ...r1, distance_km: 0.8 },
      { ...r2, distance_km: 1.4 },
    ],
    total: 2,
    offset: 0,
    limit: 40,
  });
  vi.mocked(recApi.getRecommendations).mockResolvedValue({
    request_id: "11111111-1111-4111-8111-111111111111",
    algorithm_version: "content_v2",
    is_personalized: true,
    total_candidates_after_filter: 2,
    note: null,
    items: [
      {
        rank: 1,
        menu_item_id: 101,
        canonical_dish_id: 1,
        dish_name: "Phở bò tái chín",
        restaurant_id: 1,
        restaurant_name: r1.name,
        price: 45000,
        distance_km: 0.8,
        score: 0.91,
        similarity_score: 0.95,
        distance_score: 0.85,
        feedback_score: 0.7,
        reasons: [
          "Bạn từng đặt món cùng loại.",
          "Hợp vị Miền Bắc",
          "Cách bạn 0,8 km",
        ],
      },
    ],
  });
});

afterEach(() => {
  cleanup();
});

describe("Trang chủ Vị Việt (Storefront)", () => {
  it("hiển thị cả quán và thực đơn ở trang sau khi có hơn 40 quán", async () => {
    const firstPage = Array.from({ length: 40 }, (_, i) => ({
      ...r1,
      id: i + 10,
      name: `Quán ${i + 1}`,
    }));
    vi.mocked(restaurantsApi.listRestaurants)
      .mockResolvedValueOnce({
        items: firstPage,
        total: 41,
        offset: 0,
        limit: 40,
      })
      .mockResolvedValueOnce({ items: [r2], total: 41, offset: 40, limit: 40 });
    vi.mocked(menuApi.getRestaurantMenu).mockImplementation(async (id) =>
      id === r2.id ? [m2] : [],
    );

    mountHome();
    expect(
      await screen.findByText("Khám phá quán ngon (41 quán)"),
    ).toBeTruthy();
    expect(restaurantsApi.listRestaurants).toHaveBeenCalledWith(
      expect.objectContaining({ offset: 40 }),
      expect.anything(),
    );
    expect(
      screen.getByRole("button", { name: `Xem thực đơn quán ${r2.name}` }),
    ).toBeTruthy();
    expect(menuApi.getRestaurantMenu).toHaveBeenCalledWith(
      r2.id,
      expect.anything(),
      expect.anything(),
    );
  });

  it("cho phép đặt món theo trạng thái quán và không hiện nhãn nguồn", async () => {
    const user = userEvent.setup();
    const active = {
      ...r1,
      reference: {
        source: "https://food.be.com.vn/ha-noi/quan-1",
        collected_on: "2026-12-15",
        hours: ["09:00-13:00"],
      },
    };
    vi.mocked(restaurantsApi.listRestaurants).mockResolvedValueOnce({
      items: [active, { ...r2, data_notice: "Dữ liệu mẫu" }],
      total: 2,
      offset: 0,
      limit: 40,
    });
    vi.mocked(restaurantsApi.getRestaurant).mockResolvedValueOnce(active);
    mountHome(customerAuth);
    await user.click(
      await screen.findByRole("button", {
        name: `Xem thực đơn quán ${r1.name}`,
      }),
    );
    const modal = screen.getByRole("dialog", { name: r1.name });
    expect(
      screen.queryByText(/Dữ liệu mẫu|Thực đơn tham khảo|Chỉ xem thực đơn/),
    ).toBeNull();
    await user.click(
      await within(modal).findByRole("button", {
        name: `Thêm ${m1.name} vào giỏ`,
      }),
    );
    expect(
      within(modal).getByRole("button", { name: "Xem giỏ hàng" }),
    ).toBeTruthy();
  });

  it("hiển thị quán thật, lọc trực tiếp theo tìm kiếm/danh mục/bộ lọc và mở thực đơn thêm vào giỏ", async () => {
    const user = userEvent.setup();
    mountHome();

    expect(
      await screen.findByRole("button", {
        name: "Xem thực đơn quán Phở Gia Truyền Hà Nội",
      }),
    ).toBeTruthy();
    expect(
      screen.getByRole("button", {
        name: "Xem thực đơn quán Cơm Tấm Sài Gòn 68",
      }),
    ).toBeTruthy();
    // Khách vãng lai không gọi API gợi ý
    expect(recApi.getRecommendations).not.toHaveBeenCalled();

    // Lọc bằng thanh tìm kiếm (không dấu)
    const searchInputs = screen.getAllByPlaceholderText(/Tìm món ăn/i);
    await user.type(searchInputs[0], "pho bo");
    expect(
      screen.getByRole("button", {
        name: "Xem thực đơn quán Phở Gia Truyền Hà Nội",
      }),
    ).toBeTruthy();
    expect(
      screen.queryByRole("button", {
        name: "Xem thực đơn quán Cơm Tấm Sài Gòn 68",
      }),
    ).toBeNull();

    // Xóa bộ lọc và bấm danh mục Cơm
    await user.click(screen.getByRole("button", { name: "Xóa bộ lọc" }));
    const categorySection = screen.getByRole("region", {
      name: "Danh mục món ăn nhanh",
    });
    await user.click(
      within(categorySection).getByRole("button", { name: /Cơm/ }),
    );
    expect(
      screen.getByRole("button", {
        name: "Xem thực đơn quán Cơm Tấm Sài Gòn 68",
      }),
    ).toBeTruthy();
    expect(
      screen.queryByRole("button", {
        name: "Xem thực đơn quán Phở Gia Truyền Hà Nội",
      }),
    ).toBeNull();

    // Mở modal thực đơn, thêm món vào giỏ rồi mở CartDrawer
    await user.click(
      screen.getByRole("button", {
        name: "Xem thực đơn quán Cơm Tấm Sài Gòn 68",
      }),
    );
    const modal = screen.getByRole("dialog", { name: "Cơm Tấm Sài Gòn 68" });
    await user.click(
      within(modal).getByRole("button", {
        name: "Thêm Cơm tấm sườn bì chả vào giỏ",
      }),
    );
    await user.click(
      within(modal).getByRole("button", { name: "Xem giỏ hàng" }),
    );

    const drawer = screen.getByRole("dialog", { name: "Giỏ hàng của bạn" });
    expect(within(drawer).getByText("Cơm tấm sườn bì chả")).toBeTruthy();
    expect(within(drawer).getByText(/Tạm tính \(1 phần\)/)).toBeTruthy();
    await user.click(
      within(drawer).getByRole("button", {
        name: "Tăng số lượng Cơm tấm sườn bì chả",
      }),
    );
    expect(within(drawer).getByText(/Tạm tính \(2 phần\)/)).toBeTruthy();
    expect(
      within(drawer)
        .getByRole("link", { name: "Đặt hàng" })
        .getAttribute("href"),
    ).toBe("/checkout");
  });

  it("chọn địa chỉ giao hàng gọi searchRestaurants và hiển thị Top 5 gợi ý cho khách đã đăng nhập", async () => {
    const user = userEvent.setup();
    vi.mocked(searchApi.searchRestaurants)
      .mockResolvedValueOnce({
        items: [{ ...r1, distance_km: 0.8 }],
        total: 2,
        offset: 0,
        limit: 1,
      })
      .mockResolvedValueOnce({
        items: [{ ...r2, distance_km: 1.4 }],
        total: 2,
        offset: 1,
        limit: 1,
      });
    mountHome(customerAuth);

    expect(
      await screen.findByText("Chọn vị trí để xem Top 5 món gần bạn"),
    ).toBeTruthy();
    await user.click(
      within(screen.getByRole("banner")).getByRole("button", {
        name: "Chọn vị trí giao hàng",
      }),
    );

    const dialog = screen.getByRole("dialog", { name: "Giao đến đâu?" });
    await user.type(
      within(dialog).getByLabelText("Tên địa điểm (không bắt buộc)"),
      "ĐH Thủy Lợi",
    );
    await user.type(within(dialog).getByLabelText("Vĩ độ"), "21.0074");
    await user.type(within(dialog).getByLabelText("Kinh độ"), "105.8245");
    await user.click(
      within(dialog).getByRole("button", { name: "Dùng tọa độ này" }),
    );

    expect(await screen.findByText("Top #1")).toBeTruthy();
    expect(screen.getByText("Bạn từng đặt món cùng loại.")).toBeTruthy();
    expect(screen.getByText("Hợp vị Miền Bắc")).toBeTruthy();
    expect(await screen.findByText("Quán ngon gần bạn (2 quán)")).toBeTruthy();
    expect(searchApi.searchRestaurants).toHaveBeenCalledWith(
      expect.objectContaining({
        lat: 21.0074,
        lng: 105.8245,
        radius: 5,
        offset: 1,
      }),
      expect.anything(),
    );
    expect(recApi.getRecommendations).toHaveBeenCalledWith(
      expect.objectContaining({
        latitude: 21.0074,
        longitude: 105.8245,
        top_k: 5,
      }),
      expect.anything(),
    );
  });

  it("hiển thị số sao trung bình của quán trên trang chủ và điểm sao từng món trong modal", async () => {
    const user = userEvent.setup();
    vi.mocked(restaurantsApi.listRestaurants).mockResolvedValue({
      items: [
        { ...r1, average_rating: 4.75, review_count: 12 },
        { ...r2, average_rating: null, review_count: 0 },
      ],
      total: 2,
      offset: 0,
      limit: 40,
    });
    vi.mocked(menuApi.getRestaurantMenu).mockImplementation(async (id) =>
      id === 1
        ? [{ ...m1, average_rating: 4.8, review_count: 5 }]
        : [{ ...m2, average_rating: null, review_count: 0 }],
    );
    mountHome();

    expect(await screen.findByText("Phở Gia Truyền Hà Nội")).toBeTruthy();
    const card1 = screen
      .getByRole("button", { name: /Phở Gia Truyền Hà Nội/ })
      .closest("article")!;
    expect(within(card1).getByText("4,75")).toBeTruthy();
    expect(within(card1).getByText("(12)")).toBeTruthy();

    const card2 = screen
      .getByRole("button", { name: /Cơm Tấm Sài Gòn 68/ })
      .closest("article")!;
    expect(within(card2).getByText("Chưa có đánh giá")).toBeTruthy();

    await user.click(
      screen.getByRole("button", { name: /Phở Gia Truyền Hà Nội/ }),
    );
    const modal = screen.getByRole("dialog");
    expect(within(modal).getByText("4,75/5")).toBeTruthy();
    expect(within(modal).getByText(/12 đánh giá/)).toBeTruthy();
    expect(within(modal).getByText(/4,8 \(5\)/)).toBeTruthy();
  });
});
