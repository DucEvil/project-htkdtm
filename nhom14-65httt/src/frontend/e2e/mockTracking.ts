import type { Page } from "@playwright/test";

/** Các kịch bản nghiệp vụ dùng auth giả cần endpoint tracking tương ứng. */
export async function mockTracking(page: Page) {
  await page.route("**/api/v1/tracking/events", (route) =>
    route.fulfill({
      json: {
        accepted: route.request().postDataJSON().events.length,
        duplicates: 0,
      },
    }),
  );
}
