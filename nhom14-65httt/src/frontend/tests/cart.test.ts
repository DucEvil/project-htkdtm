import { afterEach, expect, it } from "vitest";
import { ApiError } from "../src/api/client";
import {
  CART_STORAGE_KEY,
  cartReducer,
  cartTotal,
  clearStoredCart,
  emptyCart,
  readStoredCart,
  reconcileCartWithCatalog,
  writeStoredCart,
} from "../src/utils/cart";
import type { CartLine, CartProduct } from "../src/types/cart";
import { dish, restaurant } from "./fixtures/catalog";

afterEach(() => {
  localStorage.clear();
});

const product: CartProduct = {
  menu_item_id: 9,
  restaurant_id: 3,
  restaurant_name: "Bếp Việt",
  name: "Phở bò",
  price: 35000,
};
const add = (quantity = 1) =>
  cartReducer(emptyCart, { type: "add", product, quantity });
it("gộp cùng món, cập nhật số lượng và tổng tiền nguyên VNĐ", () => {
  const first = add(2);
  const second = cartReducer(first, { type: "add", product, quantity: 3 });
  expect(first.items[0].quantity).toBe(2);
  expect(second.items).toHaveLength(1);
  expect(second.items[0].quantity).toBe(5);
  expect(cartTotal(second.items)).toBe(175000);
  expect(
    cartTotal(
      cartReducer(second, { type: "quantity", id: 9, quantity: 4 }).items,
    ),
  ).toBe(140000);
});
it("thêm quán khác chỉ thay giỏ sau xác nhận, hủy giữ giỏ cũ", () => {
  const first = add();
  const pending = cartReducer(first, {
    type: "add",
    product: {
      ...product,
      menu_item_id: 10,
      restaurant_id: 4,
      restaurant_name: "Bếp mới",
    },
    quantity: 2,
  });
  expect(pending.items).toEqual(first.items);
  expect(pending.pending).not.toBeNull();
  expect(cartReducer(pending, { type: "cancel" }).items).toEqual(first.items);
  const confirmed = cartReducer(pending, { type: "confirm" });
  expect(confirmed.items).toEqual([
    {
      ...product,
      menu_item_id: 10,
      restaurant_id: 4,
      restaurant_name: "Bếp mới",
      quantity: 2,
    },
  ]);
  expect(confirmed.pending).toBeNull();
});
it.each([0, -1, 100, 1.5, NaN, Infinity])(
  "chặn số lượng %s cho thêm/sửa",
  (quantity) => {
    expect(
      cartReducer(emptyCart, { type: "add", product, quantity }).items,
    ).toEqual([]);
    expect(
      cartReducer(add(), { type: "quantity", id: 9, quantity }).items[0]
        .quantity,
    ).toBe(1);
  },
);
it("giới hạn tổng số lượng món khi thêm nhiều lần", () => {
  const state = cartReducer(add(99), { type: "add", product, quantity: 1 });
  expect(state.items[0].quantity).toBe(99);
  expect(state.error).toContain("99");
});
it("chặn món thứ 101 nhưng cho gộp món đã có", () => {
  const state = {
    ...emptyCart,
    items: Array.from({ length: 100 }, (_, id) => ({
      ...product,
      menu_item_id: id + 1,
      quantity: 1,
    })),
  };
  expect(
    cartReducer(state, {
      type: "add",
      product: { ...product, menu_item_id: 101 },
      quantity: 1,
    }).items,
  ).toHaveLength(100);
  expect(
    cartReducer(state, { type: "add", product, quantity: 1 }).items.find(
      (item) => item.menu_item_id === 9,
    )?.quantity,
  ).toBe(2);
});
it("không tự đổi giá cũ khi thêm lại món đã đổi giá", () => {
  const result = cartReducer(add(), {
    type: "add",
    product: { ...product, price: 40000 },
    quantity: 1,
  });
  expect(result.items[0].price).toBe(35000);
  expect(result.items[0].quantity).toBe(1);
  expect(result.error).toContain("Giá món đã thay đổi");
});
it("xóa món cuối và clear đưa giỏ về trống", () => {
  expect(cartReducer(add(), { type: "remove", id: 9 }).items).toEqual([]);
  expect(cartReducer(add(), { type: "clear" })).toEqual(emptyCart);
});
it.each([0, -1, 35000.5, Infinity, 10000001])("chặn giá %s", (price) => {
  expect(
    cartReducer(emptyCart, {
      type: "add",
      product: { ...product, price },
      quantity: 1,
    }).items,
  ).toEqual([]);
});

it("lưu và khôi phục giỏ từ localStorage, bỏ qua dữ liệu hỏng", () => {
  const line: CartLine = { ...product, quantity: 2 };
  writeStoredCart(7, [line]);
  expect(readStoredCart()).toEqual({ ownerId: 7, items: [line] });
  clearStoredCart();
  expect(readStoredCart()).toBeNull();
  localStorage.setItem(CART_STORAGE_KEY, "{invalid-json");
  expect(readStoredCart()).toBeNull();
  localStorage.setItem(
    CART_STORAGE_KEY,
    JSON.stringify({
      ownerId: null,
      items: [line, { ...line, menu_item_id: 11, restaurant_id: 99 }],
    }),
  );
  expect(readStoredCart()?.items).toEqual([line]);
});

it("đối chiếu giỏ khi quán đóng cửa hoặc tạm ngừng nhận đơn", () => {
  const items: CartLine[] = [{ ...product, quantity: 2 }];
  const closed = reconcileCartWithCatalog(
    items,
    {
      status: "fulfilled",
      value: { ...restaurant, is_open: false, can_receive_orders: false },
    },
    [{ status: "fulfilled", value: dish }],
  );
  expect(closed.items).toEqual([]);
  expect(closed.changed).toBe(true);
  expect(closed.alert).toContain("đóng cửa");

  const paused = reconcileCartWithCatalog(
    items,
    {
      status: "fulfilled",
      value: {
        ...restaurant,
        is_open: true,
        accepting_orders: false,
        can_receive_orders: false,
      },
    },
    [{ status: "fulfilled", value: dish }],
  );
  expect(paused.items).toEqual([]);
  expect(paused.alert).toContain("tạm ngừng nhận đơn");
});

it("gỡ món đã hết hoặc bị xóa, giữ món còn bán và cập nhật giá mới", () => {
  const items: CartLine[] = [
    { ...product, menu_item_id: 9, name: "Phở bò", price: 35000, quantity: 1 },
    { ...product, menu_item_id: 10, name: "Bún chả", price: 40000, quantity: 2 },
  ];
  const result = reconcileCartWithCatalog(
    items,
    { status: "fulfilled", value: restaurant },
    [
      { status: "fulfilled", value: { ...dish, id: 9, is_available: false } },
      {
        status: "fulfilled",
        value: { ...dish, id: 10, name: "Bún chả", price: 45000 },
      },
    ],
  );
  expect(result.items).toHaveLength(1);
  expect(result.items[0].menu_item_id).toBe(10);
  expect(result.items[0].price).toBe(45000);
  expect(result.alert).toContain("Phở bò");
  expect(result.alert).toContain("đã hết hoặc ngừng bán");
  expect(result.alert).toContain("Giá món Bún chả");

  const deleted = reconcileCartWithCatalog(
    [items[0]],
    { status: "fulfilled", value: restaurant },
    [{ status: "rejected", reason: new ApiError("Not found", 404, "NOT_FOUND") }],
  );
  expect(deleted.items).toEqual([]);
  expect(deleted.alert).toContain("Phở bò");
});

it("lỗi mạng tạm thời vẫn giữ nguyên giỏ đã lưu", () => {
  const items: CartLine[] = [{ ...product, quantity: 1 }];
  const networkFail = reconcileCartWithCatalog(
    items,
    { status: "rejected", reason: new Error("Network error") },
    [{ status: "rejected", reason: new Error("Network error") }],
  );
  expect(networkFail.items).toEqual(items);
  expect(networkFail.changed).toBe(false);
  expect(networkFail.alert).toBe("");
});
