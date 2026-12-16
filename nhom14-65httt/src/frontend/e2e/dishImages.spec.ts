import { test, expect } from "@playwright/test";
import { dish, restaurant, noReviews } from "../tests/fixtures/catalog";

test.beforeEach(async ({ page }) => {
  await page.route("**/api/v1/menu-items/*/reviews?*", (route) =>
    route.fulfill({ json: noReviews }),
  );
});

test("ảnh minh họa local tải được, có nhãn và không cần dịch vụ ảnh ngoài", async ({
  page,
}, info) => {
  const imageUrl = "/images/dishes/rice-illustration.jpg";
  await page.route("**/api/v1/restaurants/3", (route) =>
    route.fulfill({ json: restaurant }),
  );
  await page.route("**/api/v1/menu-items/9", (route) =>
    route.fulfill({ json: { ...dish, image_url: imageUrl } }),
  );
  await page.goto("/menu-items/9");
  const illustration = page.getByRole("img", {
    name: `Ảnh minh họa món ${dish.name}`,
    exact: true,
  });
  await expect(illustration).toBeVisible();
  await expect(
    page.getByText("Ảnh minh họa · AI", { exact: true }),
  ).toHaveCount(0);
  const sizes = await page.evaluate(async () =>
    Promise.all(
      [
        "rice",
        "bun",
        "snacks",
        "fish",
        "hotpot",
        "korean",
        "drinks",
        "ricepaper",
      ].map(async (key) => {
        const image = new Image();
        image.src = `/images/dishes/${key}-illustration.jpg`;
        await image.decode();
        return image.naturalWidth;
      }),
    ),
  );
  expect(sizes.every((width) => width > 0)).toBe(true);
  for (const width of [360, 1280]) {
    await page.setViewportSize({ width, height: 900 });
    expect(
      await page.evaluate(
        () => document.documentElement.scrollWidth <= innerWidth,
      ),
    ).toBe(true);
    await page.screenshot({
      path: info.outputPath(`illustration-${width}.png`),
      fullPage: true,
    });
  }
  await page.getByRole("button", { name: "Thêm vào giỏ" }).click();
  await page.getByRole("button", { name: "Xem giỏ nhanh" }).click();
  const drawer = page.getByRole("dialog", { name: "Giỏ hàng nhanh" });
  await expect(
    drawer.getByRole("img", { name: `Ảnh minh họa món ${dish.name}` }),
  ).toHaveAttribute("src", imageUrl);
  await drawer.getByRole("link", { name: "Xem giỏ và đặt hàng" }).click();
  await expect(page).toHaveURL(/\/cart$/);
  await expect(illustration).toHaveAttribute("src", imageUrl);
});

test("ảnh món từ API hiển thị trong tìm kiếm, thực đơn, chi tiết và có fallback", async ({
  page,
}, info) => {
  const item = { ...dish, image_url: "https://images.example.vn/pho.jpg" };
  await page.route("https://images.example.vn/**", (route) =>
    route.fulfill({
      contentType: "image/svg+xml",
      body: '<svg xmlns="http://www.w3.org/2000/svg" width="640" height="480"><rect width="640" height="480" fill="#dce8d5"/></svg>',
    }),
  );
  await page.route("**/api/v1/search/dishes?*", (route) =>
    route.fulfill({
      json: {
        items: [{ ...item, restaurant, distance_km: 1 }],
        total: 1,
        offset: 0,
        limit: 12,
      },
    }),
  );
  await page.route("**/api/v1/restaurants/3", (route) =>
    route.fulfill({ json: restaurant }),
  );
  await page.route("**/api/v1/restaurants/3/menu?*", (route) =>
    route.fulfill({
      json: [item, { ...dish, id: 10, name: "Món chưa có ảnh" }],
    }),
  );
  await page.route("**/api/v1/menu-items/9", (route) =>
    route.fulfill({ json: item }),
  );
  await page.goto("/search");
  await page.getByLabel("Vĩ độ", { exact: true }).fill("21");
  await page.getByLabel("Kinh độ", { exact: true }).fill("105");
  await page.getByRole("button", { name: "Dùng tọa độ này" }).click();
  const image = page.getByRole("img", {
    name: `Ảnh món ${dish.name}`,
    exact: true,
  });
  await expect(image).toHaveAttribute("src", item.image_url);
  await page.getByRole("link", { name: dish.name, exact: true }).click();
  await expect(image).toBeVisible();
  for (const width of [360, 1280]) {
    await page.setViewportSize({ width, height: 900 });
    await expect
      .poll(() =>
        image.evaluate((element) => (element as HTMLImageElement).naturalWidth),
      )
      .toBe(640);
    expect(
      await page.evaluate(
        () => document.documentElement.scrollWidth <= innerWidth,
      ),
    ).toBe(true);
    await page.screenshot({
      path: info.outputPath(`dish-image-${width}.png`),
      fullPage: true,
    });
  }
  await page.getByRole("link", { name: "Xem thực đơn quán" }).click();
  await expect(image).toBeVisible();
  await expect(
    page.getByText("Quán chưa thêm ảnh món", { exact: true }),
  ).toBeVisible();
  await page.route("https://images.example.vn/**", (route) => route.abort());
  await page.goto("/menu-items/9");
  await expect(
    page.getByText("Chưa tải được ảnh món", { exact: true }),
  ).toBeVisible();
  await expect(
    page.getByRole("heading", { level: 1, name: dish.name }),
  ).toBeVisible();
});
