import { test, expect, type Page } from "@playwright/test";
import { restaurant, dish, noReviews } from "../tests/fixtures/catalog";
import { mockTracking } from "./mockTracking";
import type { OrderCreate, OrderDetail } from "../src/types/order";

test.beforeEach(async ({ page }) => {
  await page.route("**/api/v1/menu-items/*/reviews?*", (route) =>
    route.fulfill({ json: noReviews }),
  );
  await mockTracking(page);
  await page.addInitScript(() =>
    localStorage.setItem(
      "viviet.auth.v1",
      JSON.stringify({
        access_token: "checkout-access",
        refresh_token: "checkout-refresh",
      }),
    ),
  );
  await page.route("**/api/v1/auth/me", (route) =>
    route.fulfill({
      json: {
        id: 1600,
        email: "checkout@example.vn",
        full_name: "Khách thử nghiệm",
        role: "customer",
        is_simulated: false,
        created_at: "2026-11-27T03:00:00Z",
      },
    }),
  );
  await page.route("**/api/v1/restaurants/3", (route) =>
    route.fulfill({ json: restaurant }),
  );
  await page.route("**/api/v1/menu-items/9", (route) =>
    route.fulfill({ json: dish }),
  );
});
test("đổi điểm giao bằng địa chỉ cần xác nhận lại và không ghi đè nội dung đã nhập", async ({
  page,
}) => {
  await page.route("https://photon.komoot.io/**", (route) => {
    expect(route.request().headers().authorization).toBeUndefined();
    return route.fulfill({
      json: {
        features: [
          {
            properties: {
              countrycode: "VN",
              name: "Cổng trường",
              city: "Hà Nội",
            },
            geometry: { type: "Point", coordinates: [105.825, 21.01] },
          },
        ],
      },
    });
  });
  await openCheckout(page);
  const confirmation = page.getByRole("checkbox");
  await expect(confirmation).toBeChecked();
  await page.getByLabel("Tìm địa chỉ hoặc địa điểm").fill("Tây Sơn");
  await page.getByRole("button", { name: "Tra cứu địa chỉ" }).click();
  await page.getByRole("button", { name: "Cổng trường, Hà Nội" }).click();
  await expect(confirmation).not.toBeChecked();
  await expect(page.getByLabel("Địa chỉ đầy đủ")).toHaveValue("Số 1 Hà Nội");
  await page.getByText("Dùng địa chỉ vừa chọn").click();
  await expect(page.getByLabel("Địa chỉ đầy đủ")).toHaveValue(
    "Cổng trường, Hà Nội",
  );
  await expect(confirmation).not.toBeChecked();
});

async function openCheckout(page: Page) {
  await page.goto("/menu-items/9");
  await page.getByRole("button", { name: "Thêm vào giỏ" }).click();
  await page.getByRole("link", { name: "Giỏ hàng (1)", exact: true }).click();
  await page.getByRole("link", { name: "Tiếp tục đặt hàng" }).click();
  await page.getByLabel("Vĩ độ", { exact: true }).fill("0");
  await page.getByLabel("Kinh độ", { exact: true }).fill("0");
  await page.getByRole("button", { name: "Dùng tọa độ này" }).click();
  await page.getByLabel("Địa chỉ đầy đủ").fill("Số 1 Hà Nội");
  await page.getByLabel(/Tôi xác nhận địa chỉ/).check();
}
function receipt(payload: OrderCreate): OrderDetail {
  return {
    id: 77,
    restaurant_id: payload.restaurant_id,
    status: "pending",
    total: payload.items[0].expected_price,
    delivery_address: payload.delivery_address,
    latitude: payload.latitude,
    longitude: payload.longitude,
    created_at: "2026-11-27T03:00:00Z",
    items: [
      {
        menu_item_id: 9,
        quantity: 1,
        snapshot_name: dish.name,
        snapshot_price: payload.items[0].expected_price,
      },
    ],
    history: [
      { status: "pending", reason: null, created_at: "2026-11-27T03:00:00Z" },
    ],
  };
}

test("mất phản hồi, reload rồi thử lại giữ nguyên payload/key; checkout responsive", async ({
  page,
}, info) => {
  const requests: OrderCreate[] = [];
  await page.route("**/api/v1/orders/", async (route) => {
    expect(route.request().method()).toBe("POST");
    expect(route.request().headers()["authorization"]).toBe(
      "Bearer checkout-access",
    );
    const payload = route.request().postDataJSON() as OrderCreate;
    requests.push(payload);
    if (requests.length === 1) return route.abort("failed");
    return route.fulfill({ status: 200, json: receipt(payload) });
  });
  await openCheckout(page);
  for (const width of [360, 390, 768, 1280]) {
    await page.setViewportSize({ width, height: 900 });
    await page.evaluate(() => document.fonts.ready);
    expect(
      await page.evaluate(
        () => document.documentElement.scrollWidth <= innerWidth,
      ),
    ).toBe(true);
    await page.screenshot({
      path: info.outputPath(`checkout-${width}.png`),
      fullPage: true,
    });
  }
  await page.getByRole("button", { name: "Đặt đơn COD" }).click();
  await expect(
    page.getByRole("button", { name: "Thử lại cùng đơn" }),
  ).toBeVisible();
  await page.reload();
  await page.getByRole("button", { name: "Thử lại cùng đơn" }).click();
  await expect(
    page.getByRole("heading", { name: "Đã ghi nhận đơn #77" }),
  ).toBeVisible();
  await expect(
    page.getByRole("link", { name: "Theo dõi đơn hàng" }),
  ).toHaveAttribute("href", "/orders/77");
  await page.setViewportSize({ width: 360, height: 830 });
  await page.screenshot({ path: info.outputPath("receipt-mobile.png") });
  expect(requests).toHaveLength(2);
  expect(requests[1]).toEqual(requests[0]);
  expect(
    await page.evaluate(() =>
      Object.keys(sessionStorage).some((key) =>
        key.startsWith("viviet.checkout.pending"),
      ),
    ),
  ).toBe(false);
});

test("bỏ yêu cầu chờ cần xác nhận, không tự gửi thêm đơn", async ({
  page,
}, info) => {
  let sent = 0;
  await page.route("**/api/v1/orders/", (route) => {
    sent++;
    return route.abort("failed");
  });
  await page.route("**/api/v1/orders/?*", (route) =>
    route.fulfill({ json: [] }),
  );
  await openCheckout(page);
  await page.setViewportSize({ width: 360, height: 740 });
  await page.getByRole("button", { name: "Đặt đơn COD" }).click();
  await page.getByRole("button", { name: "Kiểm tra các đơn gần đây" }).click();
  const trigger = page.getByRole("button", {
    name: "Tôi đã kiểm tra, bỏ yêu cầu chờ",
  });
  await trigger.click();
  const dialog = page.getByRole("dialog", { name: "Bỏ yêu cầu đang chờ?" });
  await expect(
    dialog.getByRole("button", { name: "Giữ yêu cầu" }),
  ).toBeFocused();
  await page.keyboard.press("Escape");
  await expect(trigger).toBeFocused();
  await expect(
    page.getByRole("button", { name: "Thử lại cùng đơn" }),
  ).toBeVisible();
  await trigger.click();
  await expect(dialog).toBeVisible();
  await page.screenshot({
    path: info.outputPath("checkout-confirm.png"),
    animations: "disabled",
  });
  await dialog.getByRole("button", { name: "Bỏ yêu cầu chờ" }).click();
  await expect(dialog).toHaveCount(0);
  await expect(
    page.getByRole("status").filter({ hasText: "Chưa gửi đơn mới." }),
  ).toBeVisible();
  await expect(page.getByRole("button", { name: "Đặt đơn COD" })).toBeVisible();
  expect(sent).toBe(1);
});

test("backend báo đổi giá phải đồng ý và bấm gửi lại, không tự tạo đơn", async ({
  page,
}) => {
  const requests: OrderCreate[] = [];
  await page.route("**/api/v1/orders/", (route) => {
    const payload = route.request().postDataJSON() as OrderCreate;
    requests.push(payload);
    return requests.length === 1
      ? route.fulfill({
          status: 409,
          json: {
            error: {
              code: "ORDER_PRICE_CHANGED",
              message: "Giá món đã đổi.",
              details: { menu_item_id: 9, current_price: 40000 },
            },
          },
        })
      : route.fulfill({ status: 201, json: receipt(payload) });
  });
  await openCheckout(page);
  await page.getByRole("button", { name: "Đặt đơn COD" }).click();
  await expect(
    page.getByRole("heading", { name: "Giá món đã thay đổi" }),
  ).toBeVisible();
  expect(requests).toHaveLength(1);
  await page.route("**/api/v1/menu-items/9", (route) =>
    route.fulfill({ json: { ...dish, price: 40000 } }),
  );
  await page.getByRole("button", { name: "Đồng ý cập nhật giá" }).click();
  await expect(page.getByRole("button", { name: "Đặt đơn COD" })).toBeVisible();
  expect(requests).toHaveLength(1);
  await page.getByRole("button", { name: "Đặt đơn COD" }).click();
  await expect(
    page.getByRole("heading", { name: "Đã ghi nhận đơn #77" }),
  ).toBeVisible();
  expect(requests[1].items[0].expected_price).toBe(40000);
  expect(requests[1].idempotency_key).not.toBe(requests[0].idempotency_key);
});
