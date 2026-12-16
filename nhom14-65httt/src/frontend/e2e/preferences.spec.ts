import { test, expect } from "@playwright/test";
import { mockTracking } from "./mockTracking";

test.beforeEach(async ({ page }) => {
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
        email: "taste@example.vn",
        full_name: "Khách thử nghiệm",
        role: "customer",
        is_simulated: false,
        created_at: "2026-11-27T03:00:00Z",
      },
    }),
  );
});

test("lưu khẩu vị, giữ dữ liệu khi lỗi, tải lại và bỏ qua không ghi", async ({
  page,
}) => {
  let profile: unknown = null;
  let writes = 0;
  await page.route("**/api/v1/preferences/", async (route) => {
    if (route.request().method() === "PUT") {
      writes++;
      expect(route.request().headers()["authorization"]).toBe(
        "Bearer test-access",
      );
      if (writes === 1)
        return route.fulfill({
          status: 503,
          json: {
            error: {
              code: "UNAVAILABLE",
              message: "Chưa lưu được. Vui lòng thử lại.",
            },
          },
        });
      profile = route.request().postDataJSON();
    }
    return profile
      ? route.fulfill({ json: profile })
      : route.fulfill({
          status: 404,
          json: { error: { code: "NOT_FOUND", message: "Chưa khai báo." } },
        });
  });
  await page.goto("/onboarding/taste");
  await page.getByRole("link", { name: "Bỏ qua lúc này" }).click();
  expect(writes).toBe(0);
  await page.getByRole("link", { name: "Khai báo khẩu vị" }).click();
  await page.getByLabel("Trung", { exact: true }).check();
  await page.getByLabel("Vừa cay", { exact: true }).check();
  await page.getByLabel(/Nguyên liệu nào bạn yêu thích/).fill("bò, nấm");
  await page.getByLabel(/Bạn muốn tránh nguyên liệu nào/).fill("tôm");
  await page.getByLabel("Cân bằng quen và mới", { exact: true }).check();
  await page.getByLabel(/Tôi đồng ý lưu/).check();
  await page.getByRole("button", { name: "Lưu khẩu vị" }).click();
  await expect(page.getByRole("alert")).toHaveText(
    "Chưa lưu được. Vui lòng thử lại.",
  );
  await expect(page.getByLabel(/Nguyên liệu nào bạn yêu thích/)).toHaveValue(
    "bò, nấm",
  );
  await page.getByRole("button", { name: "Lưu khẩu vị" }).click();
  await expect(page.getByRole("status")).toHaveText("Đã lưu khẩu vị của bạn.");
  expect(profile).toEqual({
    regions: ["Trung"],
    spice_level: 2,
    liked_ingredients: ["bò", "nấm"],
    avoided_ingredients: ["tôm"],
    exploration_level: 1,
  });
  await page.reload();
  await expect(page.getByLabel("Vừa cay", { exact: true })).toBeChecked();
  await expect(page.getByLabel(/Tôi đồng ý lưu/)).not.toBeChecked();
  expect(writes).toBe(2);
});

test("khẩu vị responsive và focus lỗi bằng bàn phím", async ({
  page,
}, info) => {
  await page.route("**/api/v1/preferences/", (route) =>
    route.fulfill({
      status: 404,
      json: { error: { code: "NOT_FOUND", message: "Chưa khai báo." } },
    }),
  );
  for (const width of [360, 390, 768, 1280]) {
    await page.setViewportSize({ width, height: 900 });
    await page.goto("/onboarding/taste");
    await expect(
      page.getByRole("button", { name: "Lưu khẩu vị" }),
    ).toBeVisible();
    await page.evaluate(() => document.fonts.ready);
    expect(
      await page.evaluate(
        () => document.documentElement.scrollWidth <= innerWidth,
      ),
    ).toBe(true);
    await page.screenshot({
      path: info.outputPath(`taste-${width}.png`),
      fullPage: true,
    });
  }
  await page.getByRole("button", { name: "Lưu khẩu vị" }).focus();
  await page.keyboard.press("Enter");
  await expect(page.getByLabel("Không cay", { exact: true })).toBeFocused();
  await page.keyboard.press("Space");
  await expect(page.getByLabel("Không cay", { exact: true })).toBeChecked();
});

test("đánh giá gợi ý trên điện thoại, giữ lựa chọn khi gửi lại", async ({
  page,
}, info) => {
  await page.setViewportSize({ width: 360, height: 800 });
  let starts = 0;
  let submissions = 0;
  await page.route("**/api/v1/recommendations/evaluations/progress", (route) =>
    route.fulfill({ json: { mode: "preview", submitted: 0, target: null } }),
  );
  await page.route("**/api/v1/recommendations/evaluations/", (route) => {
    expect(route.request().postDataJSON()).toEqual({
      latitude: 21,
      longitude: 105,
      radius_km: 3,
    });
    expect(route.request().headers().authorization).toBe("Bearer test-access");
    starts++;
    return route.fulfill({
      status: 201,
      json: {
        evaluation_id: "sheet-1",
        is_preview: true,
        items:
          starts === 1
            ? []
            : [
                {
                  menu_item_id: 3,
                  dish_name: "Bún chả",
                  restaurant_name: "Bếp nhỏ",
                  price: 45000,
                  distance_km: 1.2,
                },
                {
                  menu_item_id: 7,
                  dish_name: "Phở bò",
                  restaurant_name: "Quán phố",
                  price: 50000,
                  distance_km: 0.7,
                },
              ],
      },
    });
  });
  await page.route(
    "**/api/v1/recommendations/evaluations/sheet-1/ratings",
    (route) => {
      submissions++;
      expect(route.request().postDataJSON()).toEqual({
        ratings: [
          { menu_item_id: 3, relevant: true },
          { menu_item_id: 7, relevant: false },
        ],
      });
      return submissions === 1
        ? route.fulfill({
            status: 503,
            json: { error: { code: "UNAVAILABLE", message: "Hãy thử lại." } },
          })
        : route.fulfill({ status: 204 });
    },
  );
  await page.goto("/account");
  await page.getByRole("link", { name: "Đánh giá gợi ý" }).click();
  const start = page.getByRole("button", { name: "Bắt đầu đánh giá" });
  await expect(start).toBeDisabled();
  await page.getByLabel("Vĩ độ", { exact: true }).fill("21");
  await page.getByLabel("Kinh độ", { exact: true }).fill("105");
  await page.getByRole("button", { name: "Dùng tọa độ này" }).click();
  await page.getByLabel("Bán kính tìm món").selectOption("3");
  await start.click();
  await expect(page.getByRole("alert")).toContainText(
    "Chưa có món đủ điều kiện",
  );
  await start.click();
  await expect(page.getByText(/chạy thử/i)).toHaveCount(0);
  const submit = page.getByRole("button", { name: "Gửi đánh giá" });
  const yes = page
    .getByRole("group", { name: "Bún chả" })
    .getByLabel("Phù hợp", { exact: true });
  await yes.focus();
  await page.keyboard.press("Space");
  await expect(submit).toBeDisabled();
  await page
    .getByRole("group", { name: "Phở bò" })
    .getByLabel("Không phù hợp")
    .check();
  await expect(page.getByText("Đã chấm 2/2 món")).toBeVisible();
  for (const width of [360, 1280]) {
    await page.setViewportSize({ width, height: 800 });
    expect(
      await page.evaluate(
        () => document.documentElement.scrollWidth <= innerWidth,
      ),
    ).toBe(true);
    await page.screenshot({
      path: info.outputPath(`evaluation-${width}.png`),
      fullPage: true,
    });
  }
  await submit.click();
  await expect(page.getByRole("alert")).toHaveText("Hãy thử lại.");
  await expect(yes).toBeChecked();
  await submit.click();
  await expect(page.getByRole("status")).toContainText(
    "Đã ghi nhận đánh giá của bạn.",
  );
  await page.getByRole("button", { name: "Đánh giá tình huống khác" }).click();
  await expect(start).toBeEnabled();
  expect(starts).toBe(2);
  expect(submissions).toBe(2);
});

test("phiếu chính thức cập nhật tiến độ và dừng sau tình huống thứ năm", async ({
  page,
}, info) => {
  let submitted = 4;
  await page.setViewportSize({ width: 360, height: 800 });
  await page.route(
    "**/api/v1/recommendations/evaluations/progress",
    (route) => {
      expect(route.request().headers().authorization).toBe(
        "Bearer test-access",
      );
      return route.fulfill({ json: { mode: "study", submitted, target: 5 } });
    },
  );
  await page.route("**/api/v1/recommendations/evaluations/", (route) =>
    route.fulfill({
      status: 201,
      json: {
        evaluation_id: "study-5",
        is_preview: false,
        items: [
          {
            menu_item_id: 1,
            dish_name: "Cơm tấm",
            restaurant_name: "Bếp nhỏ",
            price: 35000,
            distance_km: 1,
          },
        ],
      },
    }),
  );
  await page.route(
    "**/api/v1/recommendations/evaluations/study-5/ratings",
    (route) => {
      submitted++;
      return route.fulfill({ status: 204 });
    },
  );
  await page.goto("/evaluation");
  await expect(page.getByText("Đã gửi 4/5 tình huống")).toBeVisible();
  await expect(page.getByText(/chạy thử/i)).toHaveCount(0);
  await page.getByLabel("Vĩ độ", { exact: true }).fill("21");
  await page.getByLabel("Kinh độ", { exact: true }).fill("105");
  await page.getByRole("button", { name: "Dùng tọa độ này" }).click();
  await page.getByRole("button", { name: "Bắt đầu đánh giá" }).click();
  await page.getByLabel("Phù hợp", { exact: true }).check();
  await page.screenshot({
    path: info.outputPath("study-4.png"),
    fullPage: true,
  });
  await page.getByRole("button", { name: "Gửi đánh giá" }).click();
  await expect(page.getByText("Đã gửi 5/5 tình huống")).toBeVisible();
  await expect(page.getByText("Đánh giá tình huống khác")).toHaveCount(0);
  await page.reload();
  await expect(page.getByText("Đã gửi 5/5 tình huống")).toBeVisible();
  await expect(page.getByText("Bắt đầu đánh giá")).toHaveCount(0);
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= innerWidth,
    ),
  ).toBe(true);
  expect(submitted).toBe(5);
});

test("tải lại tiến độ sau lỗi và kiểm tra thời gian mở đợt", async ({
  page,
}) => {
  let state: "error" | "scheduled" | "study" = "error";
  await page.route("**/api/v1/recommendations/evaluations/progress", (route) =>
    state === "error"
      ? route.fulfill({
          status: 503,
          json: {
            error: { code: "UNAVAILABLE", message: "Chưa tải được tiến độ." },
          },
        })
      : route.fulfill({ json: { mode: state, submitted: 0, target: 5 } }),
  );
  await page.goto("/evaluation");
  await expect(page.getByRole("alert")).toContainText("Chưa tải được tiến độ.");
  state = "scheduled";
  await page.getByRole("button", { name: "Tải lại tiến độ" }).click();
  await expect(page.getByText(/Đợt đánh giá chưa bắt đầu/)).toBeVisible();
  await expect(page.getByText("Bắt đầu đánh giá")).toHaveCount(0);
  state = "study";
  await page.getByRole("button", { name: "Kiểm tra lại" }).click();
  await expect(page.getByText("Đã gửi 0/5 tình huống")).toBeVisible();
});
