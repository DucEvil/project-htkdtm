import { test, expect } from "@playwright/test";
import { restaurant } from "../tests/fixtures/catalog";

test("chọn ghim trên màn hình nhỏ, chỉ tìm món sau khi xác nhận", async ({
  page,
}) => {
  await page.setViewportSize({ width: 360, height: 840 });
  const searches: URL[] = [];
  let tiles = 0;
  await page.route("https://tile.openstreetmap.org/**", (route) => {
    tiles++;
    return route.fulfill({
      contentType: "image/svg+xml",
      body: '<svg xmlns="http://www.w3.org/2000/svg" width="256" height="256"><rect width="256" height="256" fill="#ebefec"/></svg>',
    });
  });
  await page.route("**/api/v1/search/**", (route) => {
    searches.push(new URL(route.request().url()));
    return route.fulfill({
      json: { items: [], total: 0, offset: 0, limit: 12 },
    });
  });
  await page.goto("/search");
  const toggle = page.getByRole("button", { name: "Ghim trên bản đồ" });
  await toggle.waitFor();
  expect(tiles).toBe(0);
  await toggle.click();
  const map = page.getByRole("region", { name: "Bản đồ chọn vị trí" });
  await expect(
    page.getByText("Hãy di chuyển ghim để chọn điểm."),
  ).toBeVisible();
  const use = page.getByRole("button", { name: "Dùng điểm đã ghim" });
  await expect(use).toBeDisabled();
  await page.getByRole("button", { name: "Phóng to" }).click();
  await expect(use).toBeDisabled();
  await map.focus();
  await page.keyboard.press("ArrowUp");
  await expect(use).toBeEnabled();
  await map.click({ position: { x: 185, y: 100 } });
  await expect(use).toBeEnabled();
  expect(searches).toHaveLength(0);
  expect(tiles).toBeGreaterThan(0);
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= innerWidth,
    ),
  ).toBe(true);
  await use.click();
  await expect(
    page.getByRole("status").getByText("Điểm đã ghim"),
  ).toBeVisible();
  await expect(
    page.getByRole("button", { name: /Giao đến Điểm đã ghim/ }),
  ).toBeVisible();
  await expect.poll(() => searches.length).toBe(1);
  expect(Number(searches[0].searchParams.get("lat"))).toBeGreaterThan(21.01);
  expect(Number(searches[0].searchParams.get("lng"))).toBeGreaterThan(105.8255);
});

test("bản đồ lỗi vẫn cho nhập tay", async ({ page }) => {
  await page.route("https://tile.openstreetmap.org/**", (route) =>
    route.abort(),
  );
  await page.goto("/search");
  await page.getByRole("button", { name: "Ghim trên bản đồ" }).click();
  await expect(page.getByText(/Không tải được bản đồ/)).toBeVisible();
  await expect(page.getByText("Dùng điểm đã ghim")).toBeDisabled();
  await expect(page.getByLabel("Vĩ độ", { exact: true })).toBeEditable();
});

test("quán thử nghiệm có thông báo và không chỉ đường bằng tọa độ mô phỏng", async ({
  page,
}) => {
  const notice = "Dữ liệu thử nghiệm local, chưa được quán xác nhận.";
  await page.route("**/api/v1/restaurants/3", (route) =>
    route.fulfill({ json: { ...restaurant, data_notice: notice } }),
  );
  await page.route("**/api/v1/restaurants/3/menu?*", (route) =>
    route.fulfill({ json: [] }),
  );
  await page.goto("/restaurants/3");
  await expect(page.getByRole("note")).toHaveText(notice);
  await expect(
    page.getByText("Vị trí đang dùng cho thử nghiệm local", { exact: false }),
  ).toBeVisible();
  await expect(
    page.getByRole("link", { name: "Chỉ đường đến quán (tab mới)" }),
  ).toHaveCount(0);
  await expect(
    page.getByRole("button", { name: "Xem bản đồ quán" }),
  ).toHaveCount(0);
});
test("bản đồ tải theo yêu cầu, chỉ đường đúng quán và không chặn thực đơn", async ({
  page,
}, info) => {
  await page.route("**/api/v1/restaurants/3", (route) =>
    route.fulfill({ json: restaurant }),
  );
  await page.route("**/api/v1/restaurants/3/menu?*", (route) =>
    route.fulfill({ json: [] }),
  );
  let requests = 0;
  await page.route(
    "https://www.openstreetmap.org/export/embed.html?*",
    (route) => {
      requests++;
      expect(new URL(route.request().url()).searchParams.get("marker")).toBe(
        "21,105",
      );
      return route.abort("failed");
    },
  );
  await page.goto("/restaurants/3");
  await expect(
    page.getByRole("button", { name: "Xem bản đồ quán" }),
  ).toBeVisible();
  expect(requests).toBe(0);
  await expect(page.locator("iframe")).toHaveCount(0);
  const directions = page.getByRole("link", {
    name: "Chỉ đường đến quán (tab mới)",
  });
  expect(
    new URL((await directions.getAttribute("href"))!).searchParams.get(
      "destination",
    ),
  ).toBe("21,105");
  await page.getByRole("button", { name: "Xem bản đồ quán" }).click();
  await expect(
    page.getByTitle(`Bản đồ vị trí ${restaurant.name}`),
  ).toBeVisible();
  await expect(
    page.getByRole("heading", { name: "Quán chưa có món đang bán" }),
  ).toBeVisible();
  await expect(
    page.getByRole("link", { name: "mở OpenStreetMap ở tab mới" }),
  ).toBeVisible();
  await expect.poll(() => requests).toBe(1);
  for (const width of [360, 1280]) {
    await page.setViewportSize({ width, height: 900 });
    expect(
      await page.evaluate(
        () => document.documentElement.scrollWidth <= innerWidth,
      ),
    ).toBe(true);
    await page.screenshot({
      path: info.outputPath(`map-fallback-${width}.png`),
      fullPage: true,
    });
  }
  await page.getByRole("button", { name: "Ẩn bản đồ" }).click();
  await expect(page.locator("iframe")).toHaveCount(0);
});
