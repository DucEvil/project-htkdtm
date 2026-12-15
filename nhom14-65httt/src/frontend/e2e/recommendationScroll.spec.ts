import { expect, test, type Locator, type Page } from "@playwright/test";
import { restaurant } from "../tests/fixtures/catalog";
import { mockTracking } from "./mockTracking";

async function openRecommendations(page: Page, width: number, count = 5) {
  await page.setViewportSize({ width, height: 850 });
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
        email: "customer@example.vn",
        full_name: "Khách",
        role: "customer",
        is_simulated: true,
        created_at: "2026-12-12T00:00:00Z",
      },
    }),
  );
  for (const path of ["restaurants/", "search/restaurants"]) {
    await page.route(`**/api/v1/${path}?*`, (route) =>
      route.fulfill({
        json: {
          items: [{ ...restaurant, distance_km: 1 }],
          total: 1,
          offset: 0,
          limit: 40,
        },
      }),
    );
  }
  await page.route("**/api/v1/recommendations/", (route) =>
    route.fulfill({
      json: {
        request_id: "22222222-2222-4222-8222-222222222222",
        algorithm_version: "content_v1",
        is_personalized: true,
        total_candidates_after_filter: count,
        note: null,
        items: [1, 2, 3, 4, 5].slice(0, count).map((rank) => ({
          rank,
          menu_item_id: rank,
          canonical_dish_id: rank,
          dish_name: `Món số ${rank}`,
          restaurant_id: restaurant.id,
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
    }),
  );
  await page.goto("/");
  await page.getByRole("button", { name: "Chọn vị trí ngay" }).click();
  await page.getByLabel("Vĩ độ", { exact: true }).fill("21");
  await page.getByLabel("Kinh độ", { exact: true }).fill("105");
  await page.getByRole("button", { name: "Dùng tọa độ này" }).click();
  const rail = page.getByRole("group", { name: "Danh sách món gợi ý" });
  await expect(rail.getByRole("article")).toHaveCount(count);
  await rail.scrollIntoViewIfNeeded();
  return rail;
}

function fullyShown(rail: Locator, rank: number) {
  return rail.evaluate((el, index) => {
    const frame = el.getBoundingClientRect();
    const card = el.querySelectorAll("article")[index].getBoundingClientRect();
    return card.left >= frame.left - 1 && card.right <= frame.right + 1;
  }, rank - 1);
}

test("xem trọn món thứ năm rồi quay về đầu bằng nút và bàn phím", async ({
  page,
}) => {
  await page.emulateMedia({ reducedMotion: "reduce" });
  const rail = await openRecommendations(page, 1280);
  const prev = page.getByRole("button", { name: "Xem gợi ý trước" });
  const next = page.getByRole("button", { name: "Xem gợi ý tiếp theo" });
  await expect(prev).toBeDisabled();
  expect(await fullyShown(rail, 5)).toBe(false);
  for (let i = 0; i < 4 && !(await fullyShown(rail, 5)); i++) {
    const start = await rail.evaluate((el) => el.scrollLeft);
    await next.click();
    await expect
      .poll(() => rail.evaluate((el) => el.scrollLeft))
      .toBeGreaterThan(start);
  }
  await expect.poll(() => fullyShown(rail, 5)).toBe(true);
  await expect(next).toBeDisabled();
  await prev.click();
  await expect(next).toBeEnabled();
  await rail.focus();
  await rail.press("Home");
  await expect(prev).toBeDisabled();
  await rail.press("ArrowRight");
  await expect(prev).toBeEnabled();
  await rail.press("ArrowLeft");
  await expect(prev).toBeDisabled();
  await rail.press("End");
  await expect.poll(() => fullyShown(rail, 5)).toBe(true);
  await rail.press("Home");
  await expect.poll(() => fullyShown(rail, 1)).toBe(true);
  await expect(rail).toBeFocused();
});

test("chỉ hiện điều hướng khi các thẻ không vừa chiều rộng màn hình", async ({
  page,
}) => {
  const rail = await openRecommendations(page, 1280, 2);
  const next = page.getByRole("button", { name: "Xem gợi ý tiếp theo" });
  await expect(next).toHaveCount(0);
  await page.setViewportSize({ width: 360, height: 850 });
  await next.click();
  await expect.poll(() => fullyShown(rail, 2)).toBe(true);
  await page.setViewportSize({ width: 768, height: 850 });
  await expect(next).toHaveCount(0);
  await expect.poll(() => fullyShown(rail, 1)).toBe(true);
});

test("kéo ngang bằng chuột ở 360px không mở món hoặc cuộn cả trang", async ({
  page,
}) => {
  const rail = await openRecommendations(page, 360);
  const card = await rail.getByRole("article").first().boundingBox();
  const link = await rail.getByRole("link", { name: "Món số 1" }).boundingBox();
  if (!card || !link) throw new Error("Thiếu thẻ gợi ý đầu tiên");
  const y = link.y + link.height / 2;
  await page.mouse.move(link.x + link.width - 2, y);
  await page.mouse.down();
  await page.mouse.move(card.x + 4, y, { steps: 12 });
  await page.mouse.up();
  await expect.poll(() => fullyShown(rail, 2)).toBe(true);
  await expect(page).toHaveURL(/\/$/);
  await expect(page.getByRole("dialog")).toHaveCount(0);
  expect(
    await page.evaluate(() => document.documentElement.scrollWidth),
  ).toBeLessThanOrEqual(360);
  await page.route("**/api/v1/menu-items/2", (route) =>
    route.fulfill({ status: 404, json: {} }),
  );
  await rail.getByRole("link", { name: "Món số 2" }).click();
  await expect(page).toHaveURL(/\/menu-items\/2$/);
});
