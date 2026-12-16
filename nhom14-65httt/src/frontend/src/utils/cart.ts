import { ApiError } from "../api/client";
import type { CartLine, CartProduct, CartState } from "../types/cart";
import type { MenuItemPublic } from "../types/menu";
import type { RestaurantPublic } from "../types/restaurant";

export const CART_STORAGE_KEY = "viviet.cart.v1";

export interface StoredCart {
  ownerId: number | null;
  items: CartLine[];
}

export type CartAction =
  | { type: "add"; product: CartProduct; quantity: number }
  | { type: "quantity"; id: number; quantity: number }
  | { type: "remove"; id: number }
  | { type: "price"; id: number; price: number }
  | { type: "sync"; items: CartLine[]; alert?: string }
  | { type: "dismissAlert" }
  | { type: "confirm" | "cancel" | "clear" };
export const emptyCart: CartState = {
  items: [],
  pending: null,
  notice: "",
  error: "",
  availabilityAlert: "",
};
const validQuantity = (value: number) =>
  Number.isInteger(value) && value >= 1 && value <= 99;
const validId = (value: number) =>
  Number.isInteger(value) && value > 0 && value <= 2147483647;
const validPrice = (value: number) =>
  Number.isInteger(value) && value > 0 && value <= 10000000;

function parseCartLine(value: unknown): CartLine | null {
  if (!value || typeof value !== "object") return null;
  const raw = value as Record<string, unknown>;
  if (
    typeof raw.menu_item_id !== "number" ||
    !validId(raw.menu_item_id) ||
    typeof raw.restaurant_id !== "number" ||
    !validId(raw.restaurant_id) ||
    typeof raw.price !== "number" ||
    !validPrice(raw.price) ||
    typeof raw.quantity !== "number" ||
    !validQuantity(raw.quantity) ||
    typeof raw.name !== "string" ||
    !raw.name.trim() ||
    typeof raw.restaurant_name !== "string" ||
    !raw.restaurant_name.trim()
  ) {
    return null;
  }
  const imageUrl =
    typeof raw.image_url === "string" || raw.image_url === null
      ? raw.image_url
      : undefined;
  return {
    menu_item_id: raw.menu_item_id,
    restaurant_id: raw.restaurant_id,
    restaurant_name: raw.restaurant_name.trim(),
    name: raw.name.trim(),
    price: raw.price,
    quantity: raw.quantity,
    ...(imageUrl !== undefined ? { image_url: imageUrl } : {}),
  };
}

export function readStoredCart(): StoredCart | null {
  try {
    const raw = window.localStorage.getItem(CART_STORAGE_KEY);
    if (!raw || raw.length > 65536) return null;
    const parsed: unknown = JSON.parse(raw);
    if (!parsed || typeof parsed !== "object") return null;
    const record = parsed as Record<string, unknown>;
    const ownerId =
      record.ownerId === null || record.ownerId === undefined
        ? null
        : typeof record.ownerId === "number" && validId(record.ownerId)
          ? record.ownerId
          : undefined;
    if (ownerId === undefined || !Array.isArray(record.items)) return null;
    const items: CartLine[] = [];
    const seen = new Set<number>();
    let restaurantId: number | null = null;
    for (const entry of record.items) {
      if (items.length >= 100) break;
      const line = parseCartLine(entry);
      if (!line || seen.has(line.menu_item_id)) continue;
      if (restaurantId === null) restaurantId = line.restaurant_id;
      else if (line.restaurant_id !== restaurantId) continue;
      seen.add(line.menu_item_id);
      items.push(line);
    }
    if (!items.length) return null;
    return { ownerId, items };
  } catch {
    return null;
  }
}

export function writeStoredCart(
  ownerId: number | null,
  items: CartLine[],
): void {
  try {
    if (!items.length) {
      window.localStorage.removeItem(CART_STORAGE_KEY);
      return;
    }
    window.localStorage.setItem(
      CART_STORAGE_KEY,
      JSON.stringify({ ownerId, items }),
    );
  } catch {
    // Bỏ qua khi trình duyệt chặn localStorage hoặc hết dung lượng.
  }
}

export function clearStoredCart(): void {
  try {
    window.localStorage.removeItem(CART_STORAGE_KEY);
  } catch {
    // Bỏ qua khi trình duyệt chặn localStorage.
  }
}

function isUnavailableError(reason: unknown): boolean {
  return (
    reason instanceof ApiError &&
    (reason.status === 404 || reason.status === 403 || reason.status === 410)
  );
}

export function reconcileCartWithCatalog(
  items: CartLine[],
  restaurantResult: PromiseSettledResult<RestaurantPublic>,
  itemResults: PromiseSettledResult<MenuItemPublic>[],
): { items: CartLine[]; alert: string; changed: boolean } {
  if (!items.length) return { items: [], alert: "", changed: false };
  const fallbackRestaurantName = items[0].restaurant_name;

  if (restaurantResult.status === "rejected") {
    if (isUnavailableError(restaurantResult.reason)) {
      return {
        items: [],
        alert: `Quán ${fallbackRestaurantName} hiện không còn phục vụ nên giỏ hàng đã được làm trống.`,
        changed: true,
      };
    }
    // Lỗi mạng/server tạm thời: giữ nguyên giỏ, không xóa oan món của khách.
    return { items, alert: "", changed: false };
  }

  const restaurant = restaurantResult.value;
  if (!restaurant || typeof restaurant !== "object") {
    return { items, alert: "", changed: false };
  }
  if (!restaurant.can_receive_orders) {
    const reason = !restaurant.is_open
      ? "hiện đã đóng cửa"
      : "hiện tạm ngừng nhận đơn";
    return {
      items: [],
      alert: `Quán ${restaurant.name} ${reason}, các món trong giỏ đã được gỡ bỏ.`,
      changed: true,
    };
  }

  const nextItems: CartLine[] = [];
  const removedNames: string[] = [];
  const priceChangedNames: string[] = [];
  let metadataChanged = false;

  items.forEach((item, index) => {
    const result = itemResults[index];
    if (!result) {
      nextItems.push(item);
      return;
    }
    if (result.status === "rejected") {
      if (isUnavailableError(result.reason)) {
        removedNames.push(item.name);
        return;
      }
      nextItems.push(item);
      return;
    }
    const dish = result.value;
    if (!dish || typeof dish !== "object") {
      nextItems.push(item);
      return;
    }
    if (!dish.is_available || dish.restaurant_id !== item.restaurant_id) {
      removedNames.push(item.name);
      return;
    }
    const nextPrice = validPrice(dish.price) ? dish.price : item.price;
    if (nextPrice !== item.price) priceChangedNames.push(dish.name || item.name);
    const nextName = dish.name.trim() || item.name;
    const nextRestaurantName = restaurant.name.trim() || item.restaurant_name;
    const nextImage = dish.image_url ?? item.image_url;
    if (
      nextPrice !== item.price ||
      nextName !== item.name ||
      nextRestaurantName !== item.restaurant_name ||
      nextImage !== item.image_url
    ) {
      metadataChanged = true;
    }
    nextItems.push({
      ...item,
      name: nextName,
      restaurant_name: nextRestaurantName,
      price: nextPrice,
      image_url: nextImage,
    });
  });

  const messages: string[] = [];
  if (removedNames.length) {
    messages.push(
      `Món ${removedNames.join(", ")} đã hết hoặc ngừng bán nên đã được gỡ khỏi giỏ hàng.`,
    );
  }
  if (priceChangedNames.length) {
    messages.push(
      `Giá món ${priceChangedNames.join(", ")} đã thay đổi và được cập nhật theo thực đơn hiện tại.`,
    );
  }
  const alert = messages.join(" ");
  const changed =
    removedNames.length > 0 ||
    priceChangedNames.length > 0 ||
    metadataChanged ||
    Boolean(alert);
  return { items: nextItems, alert, changed };
}

export function cartReducer(state: CartState, action: CartAction): CartState {
  switch (action.type) {
    case "dismissAlert":
      return state.availabilityAlert
        ? { ...state, availabilityAlert: "" }
        : state;
    case "sync":
      return {
        ...state,
        items: action.items,
        pending: action.items.length ? state.pending : null,
        availabilityAlert: action.alert ?? state.availabilityAlert,
        notice: "",
        error: "",
      };
    case "price":
      if (!validPrice(action.price)) return state;
      return {
        ...state,
        items: state.items.map((item) =>
          item.menu_item_id === action.id
            ? { ...item, price: action.price }
            : item,
        ),
        notice: "Đã cập nhật giá bạn xác nhận.",
        error: "",
      };
    case "clear":
      return emptyCart;
    case "cancel":
      return { ...state, pending: null };
    case "confirm": {
      if (!state.pending) return state;
      const { product, quantity } = state.pending;
      return {
        items: [{ ...product, quantity }],
        pending: null,
        error: "",
        notice: `Đã đổi giỏ sang quán ${product.restaurant_name}.`,
        availabilityAlert: "",
      };
    }
    case "remove":
      return {
        ...state,
        pending: null,
        items: state.items.filter((item) => item.menu_item_id !== action.id),
        error: "",
        notice: "Đã xóa món khỏi giỏ.",
      };
    case "quantity":
      if (!validQuantity(action.quantity))
        return {
          ...state,
          error: "Số lượng mỗi món cần từ 1 đến 99.",
          notice: "",
        };
      return {
        ...state,
        pending: null,
        items: state.items.map((item) =>
          item.menu_item_id === action.id
            ? { ...item, quantity: action.quantity }
            : item,
        ),
        error: "",
        notice: "",
      };
    case "add": {
      const { product, quantity } = action;
      if (
        !validQuantity(quantity) ||
        !validId(product.menu_item_id) ||
        !validId(product.restaurant_id) ||
        !validPrice(product.price)
      )
        return {
          ...state,
          error:
            "Thông tin món hoặc số lượng chưa hợp lệ. Hãy tải lại món và thử lại.",
          notice: "",
        };
      if (
        state.items.length &&
        state.items[0].restaurant_id !== product.restaurant_id
      )
        return {
          ...state,
          pending: { product, quantity },
          error: "",
          notice: "",
        };
      const existing = state.items.find(
        (item) => item.menu_item_id === product.menu_item_id,
      );
      if (existing && existing.price !== product.price)
        return {
          ...state,
          error:
            "Giá món đã thay đổi so với giỏ. Hãy xóa món cũ rồi thêm lại để dùng giá mới.",
          notice: "",
        };
      if (existing && existing.quantity + quantity > 99)
        return {
          ...state,
          error: "Mỗi món chỉ được tối đa 99 phần trong giỏ.",
          notice: "",
        };
      if (!existing && state.items.length >= 100)
        return {
          ...state,
          error: "Một giỏ chỉ được tối đa 100 món khác nhau.",
          notice: "",
        };
      return {
        items: existing
          ? state.items.map((item) =>
              item.menu_item_id === product.menu_item_id
                ? { ...item, quantity: item.quantity + quantity }
                : item,
            )
          : [...state.items, { ...product, quantity }],
        pending: null,
        error: "",
        notice: `Đã thêm ${quantity} phần ${product.name} vào giỏ.`,
        availabilityAlert: "",
      };
    }
  }
}

export const cartTotal = (items: CartState["items"]) =>
  items.reduce((total, item) => total + item.price * item.quantity, 0);
