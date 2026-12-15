import { describe, expect, it } from "vitest";
import { restaurantAvailability, restaurantHours } from "../src/utils/catalog";
import {
  categoryCounts,
  coverImage,
  filterRestaurants,
  foldText,
  formatDistance,
  itemMatchesCategory,
  lowestPrice,
  restaurantState,
  type StoreRestaurant,
} from "../src/utils/storefront";
import { dish, restaurant } from "./fixtures/catalog";
import type { MenuItemPublic } from "../src/types/menu";

function makeDish(overrides: Partial<MenuItemPublic>): MenuItemPublic {
  return {
    ...dish,
    ...overrides,
    canonical_dish: {
      ...dish.canonical_dish,
      ...(overrides.canonical_dish ?? {}),
    },
  };
}

const pho = makeDish({
  id: 1,
  name: "Phở bò tái",
  price: 45000,
  is_available: true,
  ingredients_verified: true,
  image_url: "/images/dishes/bun-illustration.jpg",
  canonical_dish: {
    id: 1,
    name: "Phở bò",
    region: "Miền Bắc",
    method: "nước",
    spice_level: 1,
    ingredients: ["thịt bò"],
    labels: ["bún phở"],
  },
});

const banhMi = makeDish({
  id: 2,
  name: "Bánh mì pate",
  price: 25000,
  is_available: true,
  ingredients_verified: false,
  image_url: null,
  canonical_dish: {
    id: 2,
    name: "Bánh mì",
    region: "Miền Nam",
    method: "nướng",
    spice_level: 0,
    ingredients: ["thịt heo"],
    labels: ["ăn vặt"],
  },
});

const comChay = makeDish({
  id: 3,
  name: "Cơm cháy kho quẹt",
  price: 65000,
  is_available: true,
  ingredients_verified: false,
  image_url: null,
  canonical_dish: {
    id: 3,
    name: "Cơm cháy",
    region: "Miền Bắc",
    method: "chiên",
    spice_level: 1,
    ingredients: ["gạo"],
    labels: ["cơm"],
  },
});

describe("utils/storefront", () => {
  it("tìm bánh mỳ và lọc quán theo quyền nhận đơn dù có nguồn thực đơn", () => {
    const entry = {
      restaurant: {
        ...restaurant,
        is_open: true,
        accepting_orders: true,
        can_receive_orders: true,
        opens_at: "00:00",
        closes_at: "00:00",
        reference: {
          source:
            "https://food.be.com.vn/ha-noi/banh-mi-dan-to-dang-tien-dong-126785",
          collected_on: "2026-12-15",
          hours: ["07:00-11:00", "17:00-02:00"],
        },
      },
      distanceKm: null,
      menu: [banhMi],
      menuLoaded: true,
    };
    const paused = {
      ...entry.restaurant,
      accepting_orders: false,
      can_receive_orders: false,
    };
    const results = filterRestaurants(
      [entry, { ...entry, restaurant: paused }],
      {
        query: "bánh mỳ",
        category: "all",
        filters: new Set(["open"]),
      },
    );
    expect(results.map((row) => row.restaurant)).toEqual([entry.restaurant]);
    expect(restaurantAvailability(entry.restaurant)).toBe("Đang nhận đơn");
    expect(restaurantHours(entry.restaurant)).toBe("Cả ngày");
    expect(restaurantAvailability(paused)).toBe("Đang tạm ngừng nhận đơn");
    expect(restaurantHours(paused)).toBe(
      "07:00 – 11:00 · 17:00 – 02:00 (qua đêm)",
    );
  });

  it("phân loại đúng danh mục, loại 'bánh mì' khỏi bún/phở và phân biệt 'cháy' với 'chay'", () => {
    expect(itemMatchesCategory(pho, "bun-pho")).toBe(true);
    expect(itemMatchesCategory(banhMi, "bun-pho")).toBe(false);
    expect(itemMatchesCategory(banhMi, "an-vat")).toBe(true);
    expect(itemMatchesCategory(comChay, "com")).toBe(true);
    expect(itemMatchesCategory(comChay, "healthy")).toBe(false);
  });

  it("lọc theo từ khóa không dấu, danh mục, trạng thái nhận đơn, giá <= 50k và xác minh nguyên liệu", () => {
    const entries: StoreRestaurant[] = [
      {
        restaurant: {
          ...restaurant,
          id: 1,
          name: "Quán Phở A",
          can_receive_orders: true,
        },
        distanceKm: 1.5,
        menu: [pho],
        menuLoaded: true,
      },
      {
        restaurant: {
          ...restaurant,
          id: 2,
          name: "Quán Cơm B",
          is_open: false,
          can_receive_orders: false,
        },
        distanceKm: 0.4,
        menu: [comChay, banhMi],
        menuLoaded: true,
      },
    ];

    expect(foldText("Phở Bò Đắk Lắk")).toBe("pho bo dak lak");

    const byQuery = filterRestaurants(entries, {
      query: "pho bo",
      category: "all",
      filters: new Set(),
    });
    expect(byQuery.map((e) => e.restaurant.id)).toEqual([1]);
    expect(byQuery[0].matchedItems.map((m) => m.id)).toEqual([1]);

    const openOnly = filterRestaurants(entries, {
      query: "",
      category: "all",
      filters: new Set(["open", "under-50k", "verified"]),
    });
    expect(openOnly.map((e) => e.restaurant.id)).toEqual([1]);

    const nearest = filterRestaurants(entries, {
      query: "",
      category: "all",
      filters: new Set(["nearby"]),
    });
    // Chế độ "Gần tôi" ưu tiên khoảng cách tuyệt đối
    expect(nearest.map((e) => e.restaurant.id)).toEqual([2, 1]);

    const counts = categoryCounts(entries);
    expect(counts.all).toBe(2);
    expect(counts["bun-pho"]).toBe(1);
    expect(counts.com).toBe(1);
    expect(counts["an-vat"]).toBe(1);
  });

  it("chọn ảnh đại diện hợp lệ, giá thấp nhất, định dạng khoảng cách và trạng thái quán", () => {
    expect(coverImage([banhMi, pho])).toBe(
      "/images/dishes/bun-illustration.jpg",
    );
    expect(lowestPrice([comChay, banhMi])).toBe(25000);
    expect(formatDistance(0.345)).toBe("350 m");
    expect(formatDistance(1.26)).toBe("1,3 km");
    expect(restaurantState(restaurant)).toBe("open");
    expect(
      restaurantState({
        ...restaurant,
        accepting_orders: false,
        can_receive_orders: false,
      }),
    ).toBe("paused");
    expect(
      restaurantState({
        ...restaurant,
        is_open: false,
        can_receive_orders: false,
      }),
    ).toBe("closed");
  });
});
