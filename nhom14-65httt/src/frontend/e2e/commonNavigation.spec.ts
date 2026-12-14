import { test, expect } from "@playwright/test";

for (const width of [360, 1280]) {
  test(`Tìm món từ giỏ hàng và giữ từ khóa khi chọn vị trí ở ${width}px`, async ({
    page,
  }) => {
    await page.setViewportSize({ width, height: 820 });
    const term = "Bún & phở";
    await page.route("**/api/v1/search/dishes?*", (route) =>
      route.fulfill({ json: { items: [], total: 0, offset: 0, limit: 12 } }),
    );
    await page.goto("/cart");
    const input = page.getByRole("searchbox", { name: "Tìm món ăn hoặc quán" });
    await input.fill("  " + term + "  ");
    await input.press("Enter");
    await expect(page.getByLabel("Bạn muốn tìm gì?")).toHaveValue(term);
    expect(new URL(page.url()).searchParams.get("q")).toBe(term);
    await page.getByLabel("Vĩ độ", { exact: true }).fill("21");
    await page.getByLabel("Kinh độ", { exact: true }).fill("105");
    const request = page.waitForRequest("**/api/v1/search/dishes?*");
    await page.getByRole("button", { name: "Dùng tọa độ này" }).click();
    expect(new URL((await request).url()).searchParams.get("q")).toBe(term);
    expect(
      await page.evaluate(() => document.documentElement.scrollWidth),
    ).toBeLessThanOrEqual(width);
  });
}

test("thanh điều hướng nhanh đúng trang trên điện thoại", async ({ page }) => {
  await page.setViewportSize({ width: 360, height: 800 });
  await page.goto("/cart");
  const nav = page.getByRole("navigation", { name: "Truy cập nhanh" });
  await nav.getByRole("link", { name: "Tìm món" }).click();
  await expect(nav.getByRole("link", { name: "Tìm món" })).toHaveAttribute(
    "aria-current",
    "page",
  );
  await page.setViewportSize({ width: 1280, height: 800 });
  await expect(nav).not.toBeVisible();
});

test("Biểu mẫu xác thực hiển thị ngay trên màn hình nhỏ", async ({ page }) => {
  await page.setViewportSize({ width: 360, height: 780 });
  for (const path of ["/login", "/register"]) {
    await page.goto(path);
    await expect(page.getByLabel("Email", { exact: true })).toBeInViewport();
    await expect(page.getByLabel("Mật khẩu", { exact: true })).toBeInViewport();
    expect(
      await page.evaluate(() => document.documentElement.scrollWidth),
    ).toBeLessThanOrEqual(360);
  }
});

test("404 có đường về và xóa vị trí xóa nội dung nhập dự phòng", async ({
  page,
}) => {
  await page.route("**/api/v1/search/dishes?*", (route) =>
    route.fulfill({ json: { items: [], total: 0, offset: 0, limit: 12 } }),
  );
  await page.goto("/duong-dan-khong-ton-tai");
  await expect(
    page.getByRole("heading", { name: "Chưa tìm thấy trang bạn cần." }),
  ).toBeVisible();
  await page.getByRole("link", { name: "Về trang chủ", exact: true }).click();
  await expect(page).toHaveURL(/\/$/);
  await page.getByRole("link", { name: "Tìm món, quán", exact: true }).click();
  await page.getByLabel("Tên địa điểm (không bắt buộc)").fill("Cổng trường");
  await page.getByLabel("Vĩ độ", { exact: true }).fill("21");
  await page.getByLabel("Kinh độ", { exact: true }).fill("105");
  await page.getByRole("button", { name: "Dùng tọa độ này" }).click();
  await page.getByRole("button", { name: "Xóa vị trí" }).click();
  await expect(page.getByLabel("Vĩ độ", { exact: true })).toHaveValue("");
  await expect(page.getByLabel("Kinh độ", { exact: true })).toHaveValue("");
  await expect(page.getByLabel("Tên địa điểm (không bắt buộc)")).toHaveValue(
    "",
  );
});
