import { test, expect } from "@playwright/test";
import { restaurant, dish, noReviews } from "../tests/fixtures/catalog";

test.beforeEach(async ({ page }) => {
  await page.route("**/api/v1/menu-items/*/reviews?*", (route) =>
    route.fulfill({ json: noReviews }),
  );
  await page.route("**/api/v1/restaurants/3", (route) =>
    route.fulfill({ json: restaurant }),
  );
  await page.route("**/api/v1/restaurants/3/menu?*", (route) =>
    route.fulfill({
      json: [
        dish,
        { ...dish, id: 10, name: "Phở bò chín" },
        { ...dish, id: 11, name: "Phở bò viên" },
      ],
    }),
  );
  await page.route("**/api/v1/menu-items/9", (route) =>
    route.fulfill({ json: dish }),
  );
});

test("trang món giữ điểm toàn bộ, xem trang tiếp theo và thử lại khi mất mạng", async ({
  page,
}, info) => {
  const offsets: number[] = [];
  const entries = Array.from({ length: 6 }, (_, i) => ({
    id: 6 - i,
    created_at: `2026-12-0${6 - i}T05:00:00Z`,
    rating: i === 5 ? 2 : 5,
    comment:
      i === 0
        ? "Nước dùng rất thơm.\nThịt mềm, rau tươi."
        : i === 1
          ? "Ngon".repeat(200)
          : i === 5
            ? "Hơi mặn."
            : "",
  }));
  await page.route("**/api/v1/menu-items/9/reviews?*", (route) => {
    const query = new URL(route.request().url()).searchParams;
    expect(route.request().headers().authorization).toBeUndefined();
    expect(query.get("limit")).toBe("5");
    const offset = Number(query.get("offset"));
    offsets.push(offset);
    if (offsets.length === 2) return route.abort();
    return route.fulfill({
      json: {
        items: entries.slice(offset, offset + 5),
        offset,
        limit: 5,
        total: entries.length,
        average_rating: 4.5,
      },
    });
  });
  await page.goto("/menu-items/9");
  await page.getByRole("link", { name: /4,5\/5.*6 đánh giá/ }).click();
  const reviews = page.getByRole("region", { name: "Đánh giá món ăn" });
  await expect(reviews.getByRole("listitem")).toHaveCount(5);
  await expect(reviews.getByText(/Nước dùng rất thơm/)).toBeVisible();
  await expect(reviews.getByText("Hơi mặn.")).toHaveCount(0);
  for (const width of [360, 1280]) {
    await page.setViewportSize({ width, height: 850 });
    expect(
      await page.evaluate(() => document.documentElement.scrollWidth),
    ).toBeLessThanOrEqual(width);
    await reviews.screenshot({
      path: info.outputPath(`dish-reviews-${width}.png`),
    });
  }
  const next = reviews.getByRole("button", { name: "Trang đánh giá sau" });
  const previous = reviews.getByRole("button", {
    name: "Trang đánh giá trước",
  });
  await expect(previous).toBeDisabled();
  await next.click();
  await expect(reviews.getByRole("alert")).toBeVisible();
  await expect(reviews.getByText(/Nước dùng rất thơm/)).toBeVisible();
  await reviews.getByRole("button", { name: "Tải lại đánh giá" }).click();
  await expect(reviews.getByText("Hơi mặn.")).toBeVisible();
  await expect(reviews.getByRole("listitem")).toHaveCount(1);
  await expect(
    reviews.getByRole("img", { name: "4,5 trên 5 sao" }),
  ).toBeVisible();
  await expect(next).toBeDisabled();
  await previous.click();
  await expect(reviews.getByText(/Nước dùng rất thơm/)).toBeVisible();
  expect(offsets).toEqual([0, 5, 5, 0]);
});

test("từ tìm kiếm mở món và thực đơn, lỗi 404 không hiện nội dung cũ", async ({
  page,
}) => {
  await page.route("**/api/v1/search/dishes?*", (route) =>
    route.fulfill({
      json: {
        items: [{ ...dish, restaurant, distance_km: 1.25 }],
        total: 1,
        offset: 0,
        limit: 12,
      },
    }),
  );
  await page.goto("/search");
  await page.getByLabel("Vĩ độ", { exact: true }).fill("21");
  await page.getByLabel("Kinh độ", { exact: true }).fill("105");
  await page.getByRole("button", { name: "Dùng tọa độ này" }).click();
  await page.getByRole("link", { name: dish.name, exact: true }).click();
  await expect(page).toHaveURL(/\/menu-items\/9$/);
  await expect(
    page.getByRole("heading", { level: 1, name: dish.name }),
  ).toBeVisible();
  await expect(page.getByText("bò, hành", { exact: true })).toBeVisible();
  await expect(page.getByText("bánh phở, quế", { exact: true })).toBeVisible();
  await page.getByRole("link", { name: "Xem thực đơn quán" }).click();
  await expect(page).toHaveURL(/\/restaurants\/3$/);
  await expect(
    page.getByRole("link", { name: `Xem món ${dish.name}` }),
  ).toBeVisible();
  await page.getByRole("link", { name: `Xem món ${dish.name}` }).click();
  await page.route("**/api/v1/menu-items/9", (route) =>
    route.fulfill({
      status: 404,
      json: {
        error: { code: "NOT_FOUND", message: "Không tìm thấy món bán." },
      },
    }),
  );
  await page.reload();
  await expect(
    page.getByRole("heading", { name: "Chưa tìm thấy món" }),
  ).toBeVisible();
  await expect(
    page.getByRole("heading", { name: dish.name, level: 1 }),
  ).toHaveCount(0);
});

test("quán và món responsive, lỗi mạng cho thử lại", async ({ page }, info) => {
  let fail = true;
  await page.route("**/api/v1/menu-items/9", (route) => {
    if (fail) {
      return route.fulfill({
        status: 503,
        json: {
          error: { code: "UNAVAILABLE", message: "Tạm thời chưa tải được." },
        },
      });
    }
    return route.fulfill({ json: dish });
  });
  await page.goto("/menu-items/9");
  await expect(page.getByRole("button", { name: "Thử lại" })).toBeVisible();
  fail = false;
  await page.getByRole("button", { name: "Thử lại" }).click();
  await expect(
    page.getByRole("heading", { level: 1, name: dish.name }),
  ).toBeVisible();
  for (const width of [360, 390, 768, 1280]) {
    await page.setViewportSize({ width, height: 900 });
    for (const [name, path] of [
      ["restaurant", "/restaurants/3"],
      ["dish", "/menu-items/9"],
    ]) {
      await page.goto(path);
      await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
      if (name === "restaurant")
        await expect(
          page.getByRole("link", { name: `Xem món ${dish.name}` }),
        ).toBeVisible();
      await page.evaluate(() => document.fonts.ready);
      expect(
        await page.evaluate(
          () => document.documentElement.scrollWidth <= innerWidth,
        ),
      ).toBe(true);
      await page.screenshot({
        path: info.outputPath(`${name}-${width}.png`),
        fullPage: true,
      });
    }
  }
});
