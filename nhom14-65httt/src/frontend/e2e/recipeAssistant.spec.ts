import { test, expect, type Page } from "@playwright/test";
import { mockTracking } from "./mockTracking";

async function signIn(page: Page, enabled = true, images = 5) {
  await mockTracking(page);
  await page.addInitScript(() =>
    localStorage.setItem(
      "viviet.auth.v1",
      JSON.stringify({
        access_token: "test-access",
        refresh_token: "test-refresh",
      }),
    ),
  );
  await page.route("**/api/v1/auth/me", (route) =>
    route.fulfill({
      json: {
        id: 1,
        email: "test@example.vn",
        full_name: "Người thử",
        role: "customer",
        is_simulated: true,
        created_at: "2026-11-27T03:00:00Z",
      },
    }),
  );
  await page.route("**/api/v1/recipes/assistant", (route) => {
    expect(route.request().headers().authorization).toBe("Bearer test-access");
    return route.fulfill({
      json: {
        configured: enabled,
        images_remaining: images,
        texts_remaining: 20,
      },
    });
  });
}

test("khách vẫn dùng cách thủ công và có đường đăng nhập về trang công thức", async ({
  page,
}) => {
  await page.goto("/recipes");
  await page.getByRole("button", { name: "Nhận diện ảnh" }).click();
  await page
    .getByRole("dialog")
    .getByRole("link", { name: /Đăng nhập/ })
    .click();
  await expect(page).toHaveURL(/\/login$/);
  expect(await page.evaluate(() => history.state.usr.returnTo)).toBe(
    "/recipes",
  );
});

test("chỉ tìm sau khi đã sửa, xác nhận kết quả và giữ các nguyên liệu có sẵn", async ({
  page,
}) => {
  await signIn(page);
  let calls = 0,
    searches = 0;
  await page.route("**/api/v1/recipes/analyze-text", async (route) => {
    calls++;
    expect(route.request().postDataJSON()).toEqual({
      text: "Tôi có trứng với cà chua, nấu trong 25 phút",
    });
    await route.fulfill({
      json: {
        ingredients: ["trứng", "cà chua", "hành tím"],
        max_minutes: 25,
        remaining: 19,
      },
    });
  });
  await page.route("**/api/v1/recipes/suggestions", (route) => {
    searches++;
    expect(route.request().postDataJSON()).toEqual({
      ingredients: ["Tôm", "trứng", "cà chua", "hành lá"],
      max_minutes: 25,
    });
    return route.fulfill({ json: { catalog_size: 4000, suggestions: [] } });
  });
  await page.goto("/recipes");
  await page.getByRole("button", { name: "Tôm", exact: true }).click();
  await page.getByLabel("Nguyên liệu của bạn").fill("trứng");
  await page.getByRole("button", { name: "Nhập mô tả" }).click();
  await page
    .getByLabel("Mô tả nguyên liệu và thời gian nấu")
    .fill("Tôi có trứng với cà chua, nấu trong 25 phút");
  expect(calls).toBe(0);
  await page.getByRole("button", { name: "Phân tích mô tả" }).click();
  const editor = page.getByLabel("Kiểm tra nguyên liệu");
  await expect(editor).toHaveValue("trứng, cà chua, hành tím");
  await expect(page.getByLabel("Thời gian nấu tối đa (phút)")).toHaveValue(
    "25",
  );
  await editor.fill("trứng, cà chua, hành lá");
  await page.getByRole("button", { name: "Áp dụng nguyên liệu" }).click();
  await expect(page.getByLabel("Thời gian nấu tối đa")).toHaveValue("25");
  await expect(page.getByRole("button", { name: "Bỏ hành lá" })).toBeVisible();
  expect(searches).toBe(0);
  await page.getByRole("button", { name: "Gợi ý món ăn" }).click();
  await expect(page.getByText(/Hãy kiểm tra tên nguyên liệu/)).toBeVisible();
  expect([calls, searches]).toEqual([1, 1]);
});

test("xem trước ảnh trên điện thoại, không mất ảnh sau lỗi, xác nhận ở lượt cuối", async ({
  page,
}) => {
  await signIn(page, true, 1);
  await page.setViewportSize({ width: 360, height: 800 });
  let calls = 0;
  await page.route("**/api/v1/recipes/analyze-image", (route) => {
    calls++;
    expect(route.request().headers()["content-type"]).toBe("image/jpeg");
    expect(route.request().postDataBuffer()?.length).toBeGreaterThan(1000);
    return calls === 1
      ? route.fulfill({
          status: 503,
          json: { error: { code: "AI_UNAVAILABLE", message: "Thử lại sau." } },
        })
      : route.fulfill({
          json: {
            ingredients: ["cá", "đậu phụ"],
            max_minutes: null,
            remaining: 0,
          },
        });
  });
  await page.goto("/recipes");
  await page.getByLabel("Thời gian nấu tối đa").selectOption("30");
  await page.getByRole("button", { name: "Nhận diện ảnh" }).click();
  const file = page.getByLabel("Chọn ảnh nguyên liệu");
  await file.setInputFiles({
    name: "wrong.svg",
    mimeType: "image/svg+xml",
    buffer: Buffer.from("<svg/>"),
  });
  await expect(page.getByRole("alert")).toContainText("JPEG");
  await file.setInputFiles("public/images/dishes/hotpot-illustration.jpg");
  await expect(page.getByAltText("Ảnh nguyên liệu đã chọn")).toBeVisible();
  expect(calls).toBe(0);
  const send = page.getByRole("button", { name: "Phân tích ảnh" });
  await send.click();
  await expect(page.getByRole("alert")).toContainText("Thử lại sau");
  await send.click();
  await expect(page.getByLabel("Kiểm tra nguyên liệu")).toHaveValue(
    "cá, đậu phụ",
  );
  await expect(
    page.getByRole("button", { name: "Sửa ảnh đầu vào" }),
  ).toHaveCount(0);
  expect(
    await page
      .getByRole("dialog")
      .evaluate((el) => el.scrollWidth <= el.clientWidth),
  ).toBe(true);
  await page.getByRole("button", { name: "Áp dụng nguyên liệu" }).click();
  await expect(page.getByLabel("Thời gian nấu tối đa")).toHaveValue("30");
  await expect(
    page.getByRole("button", { name: "Bỏ cá", exact: true }),
  ).toBeVisible();
  expect(calls).toBe(2);
});

test("đồng bộ lại hạn mức khi tab khác đã dùng lượt cuối", async ({ page }) => {
  await signIn(page);
  let exhausted = false;
  await page.route("**/api/v1/recipes/assistant", (route) =>
    route.fulfill({
      json: {
        configured: true,
        images_remaining: 5,
        texts_remaining: exhausted ? 0 : 1,
      },
    }),
  );
  await page.route("**/api/v1/recipes/analyze-text", (route) => {
    exhausted = true;
    return route.fulfill({
      status: 429,
      json: { error: { code: "AI_DAILY_LIMIT", message: "Hết lượt." } },
    });
  });
  await page.goto("/recipes");
  await page.getByRole("button", { name: "Nhập mô tả" }).click();
  await page
    .getByLabel("Mô tả nguyên liệu và thời gian nấu")
    .fill("Có trứng và cà chua");
  const send = page.getByRole("button", { name: "Phân tích mô tả" });
  await send.click();
  await expect(page.getByRole("dialog")).toContainText("Còn 0 lượt");
  await expect(send).toHaveCount(0);
});

for (const enabled of [true, false]) {
  test(
    enabled ? "hết lượt vẫn nhập thủ công" : "chưa cấu hình vẫn nhập thủ công",
    async ({ page }) => {
      await signIn(page, enabled, 0);
      await page.goto("/recipes");
      await page.getByLabel("Nguyên liệu của bạn").fill("thịt gà");
      await page.getByRole("button", { name: "Nhận diện ảnh" }).click();
      await expect(page.getByRole("dialog")).toContainText(
        enabled ? "hết lượt" : "chưa được cấu hình",
      );
      await page.keyboard.press("Escape");
      await expect(page.getByLabel("Nguyên liệu của bạn")).toHaveValue(
        "thịt gà",
      );
    },
  );
}
