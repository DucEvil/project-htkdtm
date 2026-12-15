import { expect, test } from "@playwright/test";
import { dish, restaurant, noReviews } from "../tests/fixtures/catalog";

test("tìm công thức, giữ nguyên liệu sau lỗi và tìm quán từ chi tiết", async ({
  page,
}) => {
  let attempts = 0;
  await page.route("**/api/v1/recipes/suggestions", (route) => {
    attempts++;
    expect(route.request().postDataJSON()).toEqual({
      ingredients: ["Trứng", "cà chua"],
      max_minutes: 30,
    });
    return attempts === 1
      ? route.fulfill({
          status: 503,
          json: {
            error: { code: "UNAVAILABLE", message: "Vui lòng thử lại." },
          },
        })
      : route.fulfill({
          json: {
            catalog_size: 4000,
            suggestions: [
              {
                food_id: 0,
                name: "Trứng chiên cà chua",
                minutes: 25,
                servings: 2,
                ingredients: [
                  "Trứng gà 2 quả",
                  "Cà chua 1 trái",
                  "Hành lá 1 nhánh",
                ],
                matched: ["trứng gà", "cà chua"],
                missing: ["hành lá"],
                coverage: 0.6667,
                steps: ["Thái nhỏ cà chua.", "Chiên trứng."],
              },
            ],
          },
        });
  });
  await page.setViewportSize({ width: 360, height: 800 });
  await page.goto("/recipes");
  const submit = page.getByRole("button", { name: "Gợi ý món ăn" });
  await submit.click();
  await expect(page.getByRole("alert")).toContainText("từ 1 đến 30");
  await page.getByRole("button", { name: "Trứng", exact: true }).click();
  await page.getByLabel("Thời gian nấu tối đa").selectOption("30");
  const input = page.getByLabel("Nguyên liệu của bạn");
  await input.fill("cà chua, cà chua");
  await input.press("Enter");
  await expect(page.getByRole("alert")).toHaveText("Vui lòng thử lại.");
  await expect(page.getByRole("button", { name: "Bỏ cà chua" })).toBeVisible();
  await submit.click();
  const card = page.getByRole("button", { name: /Xem công thức/ });
  await expect(card).toContainText("Khớp 67%");
  await expect(card).toContainText("Cần thêm · hành lá");
  await card.click();
  await expect(page.getByRole("dialog")).toContainText("Chiên trứng.");
  await expect(page.getByRole("dialog")).toContainText("Trứng gà 2 quả");
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= innerWidth,
    ),
  ).toBe(true);
  await page.keyboard.press("Escape");
  await expect(card).toBeFocused();
  await card.click();
  await page.getByRole("link", { name: "Tìm quán bán món này" }).click();
  await expect(page).toHaveURL(/search\?q=/);
  expect(new URL(page.url()).searchParams.get("q")).toBe("Trứng chiên cà chua");
  expect(attempts).toBe(2);
});

test("phân biệt thư viện trống với tìm không có món", async ({ page }) => {
  let count = 0;
  await page.route("**/api/v1/recipes/suggestions", (route) =>
    route.fulfill({ json: { catalog_size: count, suggestions: [] } }),
  );
  await page.goto("/recipes");
  await page.getByRole("button", { name: /Cơm, Trứng/ }).click();
  await expect(page.getByText(/Thư viện công thức đang trống/)).toBeVisible();
  count = 4;
  await page.getByRole("button", { name: "Gợi ý món ăn" }).click();
  await expect(page.getByText(/Hãy kiểm tra tên nguyên liệu/)).toBeVisible();
  await page.getByRole("button", { name: "Xóa hết" }).click();
  await expect(page.getByText(/Thử một nhóm nguyên liệu/)).toBeVisible();
});

test("từ công thức xem món của quán gần vị trí đã chọn", async ({ page }) => {
  const shop = {
    ...restaurant,
    name: "Quán thử",
    can_receive_orders: false,
    data_notice: "Dữ liệu mô phỏng",
  };
  const friedRice = {
    ...dish,
    id: 82,
    name: "Cơm chiên",
    restaurant_name: shop.name,
    ingredients: [],
    canonical_dish: {
      ...dish.canonical_dish,
      name: "Cơm chiên",
      ingredients: ["cơm"],
      labels: [],
      method: "Chiên",
    },
  };
  await page.route("**/api/v1/search/dishes?*", (route) => {
    const params = new URL(route.request().url()).searchParams;
    const nearby =
      params.get("q") === "Cơm chiên" &&
      params.get("radius") === "5" &&
      params.get("lat") === "21" &&
      params.get("lng") === "105" &&
      params.get("limit") === "3";
    const items = nearby
      ? [{ ...friedRice, distance_km: 1.2, restaurant: shop }]
      : [];
    return route.fulfill({
      json: { items, total: items.length, offset: 0, limit: 3 },
    });
  });
  await page.route("**/api/v1/recipes/suggestions", (route) =>
    route.fulfill({
      json: {
        catalog_size: 1,
        suggestions: [
          {
            food_id: 1,
            name: "Cơm chiên",
            minutes: 15,
            servings: 1,
            ingredients: ["Cơm 1 bát"],
            matched: ["cơm"],
            missing: [],
            coverage: 1,
            steps: ["Chiên cơm."],
          },
        ],
      },
    }),
  );
  await page.route("**/api/v1/search/restaurants?*", (route) =>
    route.fulfill({ json: { items: [], total: 0, offset: 0, limit: 40 } }),
  );
  await page.route("**/api/v1/menu-items/82", (route) =>
    route.fulfill({ json: friedRice }),
  );
  await page.route("**/api/v1/menu-items/82/reviews?*", (route) =>
    route.fulfill({ json: noReviews }),
  );
  await page.route("**/api/v1/restaurants/3", (route) =>
    route.fulfill({ json: shop }),
  );
  await page.goto("/search");
  await page.getByLabel("Vĩ độ", { exact: true }).fill("21");
  await page.getByLabel("Kinh độ", { exact: true }).fill("105");
  await page.getByRole("button", { name: "Dùng tọa độ này" }).click();
  await page.getByRole("link", { name: "Vị Việt — Trang chủ" }).click();
  await page.getByRole("link", { name: "Hôm nay nấu gì?" }).click();
  await page.getByRole("button", { name: /Cơm, Trứng/ }).click();
  await page.getByRole("button", { name: /Xem công thức/ }).click();
  const item = page.getByRole("dialog").getByRole("link", { name: /Quán thử/ });
  await expect(item).toContainText("Quán chưa nhận đơn");
  await expect(item).toContainText("Dữ liệu mô phỏng");
  await item.click();
  await expect(page).toHaveURL(/menu-items\/82$/);
  await expect(
    page.getByRole("heading", { level: 1, name: "Cơm chiên" }),
  ).toBeVisible();
});
