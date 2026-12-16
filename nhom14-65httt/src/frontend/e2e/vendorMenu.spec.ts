import { test, expect } from "@playwright/test";
import { dish, restaurant } from "../tests/fixtures/catalog";
import type { MenuItemDetail, MenuItemUpdate } from "../src/types/menu";

test.beforeEach(async ({ page }) => {
  await page.route("**/api/v1/vendor/menu-images/config", (route) =>
    route.fulfill({
      json: {
        configured: true,
        max_bytes: 5242880,
        content_types: ["image/jpeg", "image/png", "image/webp"],
      },
    }),
  );
  await page.addInitScript(() =>
    localStorage.setItem(
      "viviet.auth.v1",
      JSON.stringify({
        access_token: "menu-access",
        refresh_token: "menu-refresh",
      }),
    ),
  );
  await page.route("**/api/v1/auth/me", (route) =>
    route.fulfill({
      json: {
        id: 2000,
        email: "vendor@example.vn",
        full_name: "Chủ quán thử nghiệm",
        role: "vendor",
        is_simulated: false,
        created_at: "2026-11-27T03:00:00Z",
      },
    }),
  );
  await page.route("**/api/v1/vendor/restaurant", (route) =>
    route.fulfill({
      json: { ...restaurant, status: "approved", is_simulated: false },
    }),
  );
  await page.route("**/api/v1/canonical-dishes?*", (route) =>
    route.fulfill({
      json: { items: [dish.canonical_dish], total: 1, offset: 0, limit: 10 },
    }),
  );
  await page.route("**/api/v1/ingredients?*", (route) =>
    route.fulfill({
      json: { items: dish.ingredients, total: 2, offset: 0, limit: 10 },
    }),
  );
});

test("chọn ảnh, tải lên Cloudinary rồi mới lưu món", async ({ page }) => {
  const cloudUrl =
    "https://res.cloudinary.com/viviet-test/image/upload/v1/viviet/restaurants/3/menu/photo.png";
  const bytes = Buffer.from(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+a1X8AAAAASUVORK5CYII=",
    "base64",
  );
  let finish: (() => void) | undefined;
  let uploads = 0,
    saves = 0;
  await page.route("**/api/v1/vendor/menu-images", async (route) => {
    uploads++;
    expect(route.request().headers()["authorization"]).toBe(
      "Bearer menu-access",
    );
    expect(route.request().headers()["content-type"]).toBe("image/png");
    expect(route.request().postDataBuffer()).toEqual(bytes);
    await new Promise<void>((resolve) => {
      finish = resolve;
    });
    await route.fulfill({
      status: 201,
      json: {
        image_url: cloudUrl,
        public_id: "viviet/restaurants/3/menu/photo",
      },
    });
  });
  await page.route(cloudUrl, (route) =>
    route.fulfill({ contentType: "image/png", body: bytes }),
  );
  await page.route("**/api/v1/vendor/menu-items/9", (route) => {
    if (route.request().method() === "PUT") {
      saves++;
      expect(route.request().postDataJSON().image_url).toBe(cloudUrl);
    }
    return route.fulfill({
      json: {
        ...dish,
        is_simulated: true,
        image_url: saves ? cloudUrl : "/images/dishes/rice-illustration.jpg",
      },
    });
  });
  await page.goto("/vendor/menu/9/edit");
  const chooser = page.getByLabel("Ảnh món ăn", { exact: true });
  await expect(chooser).toBeEnabled();
  await chooser.setInputFiles({
    name: "mon.png",
    mimeType: "image/png",
    buffer: bytes,
  });
  const save = page.getByRole("button", {
    name: "Lưu thay đổi món",
    exact: true,
  });
  await expect(save).toBeDisabled();
  await page.getByLabel("Giá bán (VNĐ)", { exact: true }).press("Enter");
  expect(saves).toBe(0);
  await page
    .getByRole("button", { name: "Tải ảnh lên Cloudinary", exact: true })
    .click();
  await expect(
    page.getByRole("button", { name: "Đang tải ảnh…", exact: true }),
  ).toBeDisabled();
  await expect.poll(() => uploads).toBe(1);
  finish!();
  await expect(
    page.getByText(
      "Đã tải ảnh lên Cloudinary. Bấm lưu món để áp dụng ảnh này.",
    ),
  ).toBeVisible();
  await expect(
    page.getByLabel("Đường dẫn ảnh món (không bắt buộc)"),
  ).toHaveValue(cloudUrl);
  await expect(save).toBeEnabled();
  await save.click();
  await expect(
    page.getByText("Đã lưu thay đổi món.", { exact: true }),
  ).toBeVisible();
  expect(uploads).toBe(1);
  expect(saves).toBe(1);
});

test("ảnh lỗi giữ ảnh cũ, bỏ lựa chọn để tiếp tục lưu", async ({ page }) => {
  await page.route("**/api/v1/vendor/menu-items/9", (route) =>
    route.fulfill({
      json: {
        ...dish,
        is_simulated: true,
        image_url: "/images/dishes/rice-illustration.jpg",
      },
    }),
  );
  await page.route("**/api/v1/vendor/menu-images", (route) =>
    route.fulfill({
      status: 502,
      json: {
        error: {
          code: "IMAGE_UPLOAD_FAILED",
          message: "Chưa tải được ảnh lên Cloudinary. Hãy thử lại.",
        },
      },
    }),
  );
  await page.goto("/vendor/menu/9/edit");
  const chooser = page.getByLabel("Ảnh món ăn", { exact: true });
  await expect(chooser).toBeEnabled();
  await chooser.setInputFiles({
    name: "wrong.svg",
    mimeType: "image/svg+xml",
    buffer: Buffer.from("<svg/>"),
  });
  await expect(page.getByRole("alert")).toContainText("JPEG, PNG hoặc WebP");
  await chooser.setInputFiles({
    name: "mon.png",
    mimeType: "image/png",
    buffer: Buffer.from("test"),
  });
  await page
    .getByRole("button", { name: "Tải ảnh lên Cloudinary", exact: true })
    .click();
  await expect(page.getByRole("alert")).toContainText(
    "Chưa tải được ảnh lên Cloudinary",
  );
  const save = page.getByRole("button", {
    name: "Lưu thay đổi món",
    exact: true,
  });
  await expect(save).toBeDisabled();
  await expect(
    page.getByLabel("Đường dẫn ảnh món (không bắt buộc)"),
  ).toHaveValue("/images/dishes/rice-illustration.jpg");
  await page
    .getByRole("button", { name: "Bỏ ảnh đang chọn", exact: true })
    .click();
  await expect(save).toBeEnabled();
});

test("chưa cấu hình Cloudinary vẫn giữ ảnh và lưu món ở màn hình nhỏ", async ({
  page,
}) => {
  await page.setViewportSize({ width: 360, height: 800 });
  await page.route("**/api/v1/vendor/menu-images/config", (route) =>
    route.fulfill({
      json: { configured: false, max_bytes: 5242880, content_types: [] },
    }),
  );
  await page.route("**/api/v1/vendor/menu-items/9", (route) =>
    route.fulfill({
      json: {
        ...dish,
        is_simulated: true,
        image_url: "/images/dishes/rice-illustration.jpg",
      },
    }),
  );
  await page.goto("/vendor/menu/9/edit");
  await expect(
    page.getByText("Chức năng tải ảnh chưa được bật.", { exact: false }),
  ).toBeVisible();
  await expect(page.getByLabel("Ảnh món ăn", { exact: true })).toBeDisabled();
  await expect(
    page.getByRole("button", { name: "Lưu thay đổi món", exact: true }),
  ).toBeEnabled();
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= innerWidth,
    ),
  ).toBe(true);
});

test("sửa món giữ được đường dẫn ảnh minh họa local", async ({ page }) => {
  const imageUrl = "/images/dishes/rice-illustration.jpg";
  await page.route("**/api/v1/vendor/menu-items/9", (route) => {
    const body =
      route.request().method() === "PUT" ? route.request().postDataJSON() : {};
    if (route.request().method() === "PUT")
      expect(body.image_url).toBe(imageUrl);
    return route.fulfill({
      json: { ...dish, is_simulated: true, image_url: imageUrl, ...body },
    });
  });
  await page.goto("/vendor/menu/9/edit");
  await expect(
    page.getByLabel("Đường dẫn ảnh món (không bắt buộc)"),
  ).toHaveValue(imageUrl);
  await expect(
    page.getByText("Ảnh minh họa · AI", { exact: true }),
  ).toHaveCount(0);
  await page.getByLabel("Giá bán (VNĐ)", { exact: true }).fill("45000");
  await page
    .getByRole("button", { name: "Lưu thay đổi món", exact: true })
    .click();
  await expect(
    page.getByText("Đã lưu thay đổi món.", { exact: true }),
  ).toBeVisible();
});

test("thêm, sửa nguyên liệu và ngừng bán giữ món trong danh sách", async ({
  page,
}, info) => {
  let item: MenuItemDetail | null = null;
  const creates: MenuItemUpdate[] = [],
    updates: MenuItemUpdate[] = [];
  let deletes = 0;
  await page.route("**/api/v1/vendor/menu-items**", (route) => {
    expect(route.request().headers()["authorization"]).toBe(
      "Bearer menu-access",
    );
    const method = route.request().method();
    if (method === "POST" || method === "PUT") {
      const body = route.request().postDataJSON() as MenuItemUpdate;
      (method === "POST" ? creates : updates).push(body);
      item = {
        ...dish,
        ...body,
        is_simulated: false,
        ingredients: dish.ingredients.filter((entry) =>
          body.ingredient_ids.includes(entry.id),
        ),
      };
      return route.fulfill({
        json: item,
        status: method === "POST" ? 201 : 200,
      });
    }
    if (method === "DELETE") {
      deletes++;
      item = { ...item!, is_available: false };
      return route.fulfill({ status: 204 });
    }
    const isDetail = /\/menu-items\/\d+$/.test(
      new URL(route.request().url()).pathname,
    );
    return route.fulfill({
      json: isDetail
        ? item
        : {
            items: item ? [item] : [],
            total: item ? 1 : 0,
            offset: 0,
            limit: 12,
          },
    });
  });
  await page.goto("/vendor/menu");
  await expect(
    page.getByRole("heading", { name: "Thực đơn đang trống" }),
  ).toBeVisible();
  await page.getByRole("link", { name: "Thêm món mới" }).click();
  await page.getByLabel("Tên món bán", { exact: true }).fill("Phở bò tại quán");
  await page.getByLabel("Giá bán (VNĐ)", { exact: true }).fill("35000");
  const imageField = page.getByLabel("Đường dẫn ảnh món (không bắt buộc)");
  await imageField.fill("http://example.vn/pho.jpg");
  await page.getByRole("button", { name: "Tạo món", exact: true }).click();
  await expect(imageField).toHaveAttribute("aria-invalid", "true");
  expect(creates).toHaveLength(0);
  await page.route("https://images.example.vn/**", (route) =>
    route.fulfill({ status: 404 }),
  );
  await imageField.fill("https://images.example.vn/pho.jpg");
  await expect(
    page.getByText("Chưa tải được ảnh món", { exact: true }),
  ).toBeVisible();
  await page.getByRole("radio", { name: "Phở bò", exact: true }).check();
  await expect(
    page.getByRole("checkbox", { name: "bò", exact: true }),
  ).not.toBeChecked();
  await page.getByRole("checkbox", { name: "bò", exact: true }).check();
  await page
    .getByLabel("Tôi xác nhận đã khai báo nguyên liệu thực tế của món")
    .check();
  await page.getByLabel("Cho phép bán món", { exact: true }).check();
  for (const width of [360, 390, 768, 1280]) {
    await page.setViewportSize({ width, height: 900 });
    await page.evaluate(() => document.fonts.ready);
    expect(
      await page.evaluate(
        () => document.documentElement.scrollWidth <= innerWidth,
      ),
    ).toBe(true);
    await page.screenshot({
      path: info.outputPath(`vendor-menu-form-${width}.png`),
      fullPage: true,
    });
  }
  await page.getByRole("button", { name: "Tạo món", exact: true }).click();
  await expect(
    page.getByText("Đã tạo món trong thực đơn.", { exact: true }),
  ).toBeVisible();
  expect(creates).toEqual([
    {
      canonical_dish_id: 2,
      name: "Phở bò tại quán",
      price: 35000,
      image_url: "https://images.example.vn/pho.jpg",
      is_available: true,
      ingredients_verified: true,
      ingredient_ids: [1],
    },
  ]);
  await page.getByRole("link", { name: "Chỉnh sửa món vừa tạo" }).click();
  await page.getByLabel("Giá bán (VNĐ)", { exact: true }).fill("38000");
  await expect(imageField).toHaveValue("https://images.example.vn/pho.jpg");
  await imageField.fill("");
  await page.getByRole("checkbox", { name: "hành", exact: true }).check();
  await page
    .getByRole("button", { name: "Lưu thay đổi món", exact: true })
    .click();
  await expect(
    page.getByText("Đã lưu thay đổi món.", { exact: true }),
  ).toBeVisible();
  expect(updates).toEqual([
    { ...creates[0], price: 38000, ingredient_ids: [1, 2], image_url: null },
  ]);
  await page.getByRole("link", { name: "Về danh sách thực đơn" }).click();
  const stop = page.getByRole("button", { name: "Ngừng bán Phở bò tại quán" });
  await stop.click();
  await expect(page.getByRole("button", { name: "Giữ bán món" })).toBeFocused();
  await page.keyboard.press("Escape");
  await expect(page.getByRole("dialog")).not.toBeVisible();
  await expect(stop).toBeFocused();
  expect(deletes).toBe(0);
  await stop.click();
  await page.getByRole("button", { name: "Xác nhận ngừng bán" }).click();
  await expect(page.getByText("Đã ngừng bán", { exact: true })).toBeVisible();
  await expect(
    page.getByRole("link", { name: "Sửa món Phở bò tại quán" }),
  ).toBeVisible();
  expect(deletes).toBe(1);
  for (const width of [360, 390, 768, 1280]) {
    await page.setViewportSize({ width, height: 900 });
    expect(
      await page.evaluate(
        () => document.documentElement.scrollWidth <= innerWidth,
      ),
    ).toBe(true);
    await page.screenshot({
      path: info.outputPath(`vendor-menu-list-${width}.png`),
      fullPage: true,
    });
  }
});

test("mất phản hồi tạo món khóa gửi và cho đối chiếu danh sách", async ({
  page,
}) => {
  let item: MenuItemDetail | null = null;
  let posts = 0;
  await page.route("**/api/v1/vendor/menu-items**", (route) => {
    if (route.request().method() === "POST") {
      posts++;
      const body = route.request().postDataJSON() as MenuItemUpdate;
      item = { ...dish, ...body, ingredients: [], is_simulated: false };
      return route.abort("failed");
    }
    return route.fulfill({
      json: {
        items: item ? [item] : [],
        total: item ? 1 : 0,
        offset: 0,
        limit: 12,
      },
    });
  });
  await page.goto("/vendor/menu/new");
  await page.getByLabel("Tên món bán", { exact: true }).fill("Món đã gửi");
  await page.getByLabel("Giá bán (VNĐ)", { exact: true }).fill("35000");
  await page.getByRole("radio", { name: "Phở bò", exact: true }).check();
  await page.getByRole("button", { name: "Tạo món", exact: true }).click();
  await expect(
    page.getByRole("button", { name: "Tạo món", exact: true }),
  ).toBeDisabled();
  await expect(page.getByLabel("Tên món bán", { exact: true })).toHaveValue(
    "Món đã gửi",
  );
  await expect(
    page.getByText("Đã tạo món trong thực đơn.", { exact: true }),
  ).not.toBeVisible();
  await page.getByRole("link", { name: "Kiểm tra thực đơn đã lưu" }).click();
  await expect(
    page.getByRole("heading", { name: "Món đã gửi", exact: true }),
  ).toBeVisible();
  expect(posts).toBe(1);
});
