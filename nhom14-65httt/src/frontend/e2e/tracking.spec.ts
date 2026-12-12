import { test, expect, type Page } from "@playwright/test";
import { dish, restaurant } from "../tests/fixtures/catalog";
import type { TrackingEvent } from "../src/types/tracking";

const rid = "22222222-2222-4222-8222-222222222222";
async function catalog(page: Page, customer: boolean) {
  if (customer) {
    await page.addInitScript(() =>
      localStorage.setItem(
        "viviet.auth.v1",
        JSON.stringify({
          access_token: "tracking-access",
          refresh_token: "tracking-refresh",
        }),
      ),
    );
    await page.route("**/api/v1/auth/me", (route) =>
      route.fulfill({
        json: {
          id: 1,
          email: "tracking@example.vn",
          full_name: "Khách",
          role: "customer",
          is_simulated: false,
          created_at: "2026-12-12T00:00:00Z",
        },
      }),
    );
  }
  await page.route("**/api/v1/restaurants/?*", (route) =>
    route.fulfill({
      json: { items: [restaurant], total: 1, offset: 0, limit: 40 },
    }),
  );
  await page.route("**/api/v1/search/restaurants?*", (route) =>
    route.fulfill({
      json: {
        items: [{ ...restaurant, distance_km: 1 }],
        total: 1,
        offset: 0,
        limit: 40,
      },
    }),
  );
  await page.route("**/api/v1/restaurants/3/menu?*", (route) =>
    route.fulfill({ json: [dish] }),
  );
  await page.route("**/api/v1/restaurants/3", (route) =>
    route.fulfill({ json: restaurant }),
  );
}

test("tracking thật trên giao diện mobile: visibility, retry, feedback, click, thêm giỏ và phiên", async ({
  page,
}) => {
  await page.setViewportSize({ width: 360, height: 1000 });
  await catalog(page, true);
  const stored = new Map<string, TrackingEvent>();
  let recSession = "",
    lostResponse = false,
    duplicates = 0;
  await page.route("**/api/v1/recommendations/", (route) => {
    recSession = route.request().postDataJSON().session_id;
    return route.fulfill({
      json: {
        request_id: rid,
        algorithm_version: "content_v1",
        is_personalized: true,
        total_candidates_after_filter: 2,
        note: null,
        items: [9, 10].map((id, index) => ({
          rank: index + 1,
          menu_item_id: id,
          canonical_dish_id: id,
          dish_name: id === 9 ? dish.name : "Món ngoài khung nhìn",
          restaurant_id: 3,
          restaurant_name: restaurant.name,
          price: 35000,
          distance_km: 1,
          score: 1,
          similarity_score: 1,
          distance_score: 1,
          feedback_score: 0,
          reasons: ["Phù hợp khẩu vị miền Bắc"],
        })),
      },
    });
  });
  await page.route("**/api/v1/tracking/events", async (route) => {
    expect(route.request().headers().authorization).toBe(
      "Bearer tracking-access",
    );
    const events: TrackingEvent[] = route.request().postDataJSON().events;
    let accepted = 0,
      repeated = 0;
    for (const event of events) {
      const existing = stored.get(event.event_id);
      if (existing) {
        expect(event).toEqual(existing);
        repeated++;
        continue;
      }
      if (event.event_type === "click" || event.event_type === "feedback") {
        expect(
          [...stored.values()].some(
            (e) =>
              e.event_type === "impression" &&
              e.request_id === event.request_id &&
              e.menu_item_id === event.menu_item_id,
          ),
        ).toBe(true);
      }
      stored.set(event.event_id, event);
      accepted++;
    }
    duplicates += repeated;
    if (
      !lostResponse &&
      events.some((event) => event.event_type === "feedback")
    ) {
      lostResponse = true;
      await route.abort();
      return;
    }
    await route.fulfill({ json: { accepted, duplicates: repeated } });
  });
  await page.goto("/");
  await page.getByRole("button", { name: "Chọn vị trí ngay" }).click();
  await page.getByLabel("Vĩ độ", { exact: true }).fill("21");
  await page.getByLabel("Kinh độ", { exact: true }).fill("105");
  await page.getByRole("button", { name: "Dùng tọa độ này" }).click();
  const first = page.locator('[data-recommendation-id="9"]');
  await first.scrollIntoViewIfNeeded();
  await expect
    .poll(
      () =>
        [...stored.values()].filter((e) => e.event_type === "impression")
          .length,
    )
    .toBe(1);
  expect(
    [...stored.values()].some(
      (e) => e.event_type === "impression" && e.menu_item_id === 10,
    ),
  ).toBe(false);
  const feedback = first.getByRole("button", { name: "Phù hợp", exact: true });
  await feedback.focus();
  await feedback.press("Enter");
  await expect(first.getByText("Đã ghi nhận phản hồi của bạn.")).toBeVisible();
  expect(duplicates).toBeGreaterThan(0);
  expect(
    [...stored.values()].filter((e) => e.event_type === "feedback"),
  ).toHaveLength(1);
  await first
    .getByRole("button", { name: "Xem thực đơn", exact: true })
    .click();
  const modal = page.getByRole("dialog");
  await modal
    .getByRole("button", { name: `Thêm ${dish.name} vào giỏ`, exact: true })
    .click();
  await expect
    .poll(
      () =>
        [...stored.values()].filter((e) => e.event_type === "add_to_cart")
          .length,
    )
    .toBe(1);
  const cart = [...stored.values()].find(
    (e) => e.event_type === "add_to_cart",
  )!;
  expect(cart.request_id).toBe(rid);
  expect(cart.menu_item_id).toBe(9);
  expect([...stored.values()].every((e) => e.session_id === recSession)).toBe(
    true,
  );
  await page.evaluate(() => window.dispatchEvent(new Event("pagehide")));
  await expect
    .poll(
      () =>
        [...stored.values()].filter((e) => e.event_type === "session_end")
          .length,
    )
    .toBe(1);
  expect(
    [...stored.values()].filter((e) => e.event_type === "session_start"),
  ).toHaveLength(1);
});

test("khách chưa đăng nhập không gửi sự kiện cá nhân", async ({ page }) => {
  await catalog(page, false);
  const events: unknown[] = [];
  await page.route("**/api/v1/tracking/events", (route) => {
    events.push(route.request().postDataJSON());
    return route.fulfill({ json: { accepted: 0, duplicates: 0 } });
  });
  await page.goto("/");
  await expect(
    page.getByText("Đăng nhập để nhận Top 5 món Việt phù hợp khẩu vị của bạn"),
  ).toBeVisible();
  expect(events).toHaveLength(0);
});
