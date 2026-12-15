import type { MenuItemPublic } from "../types/menu";
import type { RestaurantPublic } from "../types/restaurant";
import { dishImageUrl } from "./dishImage";

/** Quán kèm thực đơn công khai đã tải; distanceKm chỉ có khi khách chọn vị trí. */
export interface StoreRestaurant {
  restaurant: RestaurantPublic;
  distanceKm: number | null;
  menu: MenuItemPublic[];
  menuLoaded: boolean;
}

export type CategoryId =
  | "all"
  | "com"
  | "bun-pho"
  | "tra-sua"
  | "ga-ran"
  | "an-vat"
  | "do-uong"
  | "healthy"
  | "banh-ngot"
  | "lau-nuong";

export type FilterId = "nearby" | "open" | "under-50k" | "verified";

interface CategoryRule {
  id: Exclude<CategoryId, "all">;
  keywords: string[];
  exclude?: string[];
}

/**
 * Danh mục suy ra từ tên món, món chuẩn, nhãn và cách chế biến có thật trong
 * dữ liệu; so khớp theo cụm từ có dấu để phân biệt "chay" và "cháy".
 */
export const CATEGORY_RULES: CategoryRule[] = [
  { id: "com", keywords: ["cơm"] },
  {
    id: "bun-pho",
    keywords: ["bún", "phở", "miến", "hủ tiếu", "mì", "bánh canh", "bánh đa"],
    exclude: ["bánh mì"],
  },
  { id: "tra-sua", keywords: ["trà sữa", "trân châu"] },
  { id: "ga-ran", keywords: ["gà rán", "gà chiên", "cánh gà"] },
  {
    id: "an-vat",
    keywords: [
      "ăn vặt",
      "nem",
      "chả giò",
      "bánh tráng",
      "bánh mì",
      "xôi",
      "bột chiên",
      "bánh xèo",
      "gỏi cuốn",
      "bánh cuốn",
      "bánh bột lọc",
    ],
  },
  {
    id: "do-uong",
    keywords: [
      "đồ uống",
      "trà",
      "cà phê",
      "cafe",
      "sinh tố",
      "nước ép",
      "nước mía",
      "nước chanh",
      "soda",
      "sữa đậu",
    ],
  },
  {
    id: "healthy",
    keywords: ["salad", "gỏi", "chay", "healthy", "eat clean", "luộc", "hấp"],
  },
  {
    id: "banh-ngot",
    keywords: ["bánh ngọt", "flan", "bông lan", "tiramisu", "bánh kem", "chè"],
  },
  { id: "lau-nuong", keywords: ["lẩu", "nướng", "bbq"] },
];

/** Tách từ giữ dấu tiếng Việt, chữ thường, chuẩn NFC. */
export function tokenize(value: string): string[] {
  return value
    .normalize("NFC")
    .toLocaleLowerCase("vi")
    .split(/[^\p{L}\p{N}]+/u)
    .filter(Boolean);
}

function containsPhrase(tokens: string[], phrase: string[]): boolean {
  if (!phrase.length || phrase.length > tokens.length) return false;
  for (let start = 0; start <= tokens.length - phrase.length; start++) {
    if (phrase.every((word, offset) => tokens[start + offset] === word))
      return true;
  }
  return false;
}

function removePhrase(tokens: string[], phrase: string[]): string[] {
  const result: string[] = [];
  for (let index = 0; index < tokens.length; index++) {
    if (phrase.every((word, offset) => tokens[index + offset] === word)) {
      index += phrase.length - 1;
      result.push("|");
    } else result.push(tokens[index]);
  }
  return result;
}

function dishText(item: MenuItemPublic): string {
  const dish = item.canonical_dish;
  return [item.name, dish?.name, dish?.method, ...(dish?.labels ?? [])]
    .filter(Boolean)
    .join(" ");
}

export function itemMatchesCategory(
  item: MenuItemPublic,
  category: CategoryId,
): boolean {
  if (category === "all") return true;
  const rule = CATEGORY_RULES.find((entry) => entry.id === category);
  if (!rule) return false;
  let tokens = tokenize(dishText(item));
  for (const phrase of rule.exclude ?? [])
    tokens = removePhrase(tokens, tokenize(phrase));
  return rule.keywords.some((keyword) =>
    containsPhrase(tokens, tokenize(keyword)),
  );
}

/** Bỏ dấu để khách gõ "pho bo" vẫn tìm được "Phở bò". */
export function foldText(value: string): string {
  return value
    .normalize("NFD")
    .replace(/\p{M}/gu, "")
    .replace(/đ/g, "d")
    .replace(/Đ/g, "D")
    .toLocaleLowerCase("vi")
    .replace(/\s+/g, " ")
    .replace(/\bbanh my\b/g, "banh mi")
    .trim();
}

export function itemMatchesQuery(item: MenuItemPublic, query: string): boolean {
  const words = foldText(query).split(" ").filter(Boolean);
  if (!words.length) return true;
  const text = foldText(`${item.name} ${item.canonical_dish?.name ?? ""}`);
  return words.every((word) => text.includes(word));
}

function restaurantMatchesQuery(entry: StoreRestaurant, query: string) {
  const words = foldText(query).split(" ").filter(Boolean);
  if (!words.length) return true;
  const text = foldText(`${entry.restaurant.name} ${entry.restaurant.address}`);
  return words.every((word) => text.includes(word));
}

export interface StoreFilters {
  query: string;
  category: CategoryId;
  filters: ReadonlySet<FilterId>;
}

export interface FilteredRestaurant extends StoreRestaurant {
  /** Món khớp từ khóa/danh mục để hiển thị lý do quán xuất hiện. */
  matchedItems: MenuItemPublic[];
}

const UNDER_50K = 50_000;

export function filterRestaurants(
  list: StoreRestaurant[],
  { query, category, filters }: StoreFilters,
): FilteredRestaurant[] {
  const hasQuery = foldText(query).length > 0;
  const result: FilteredRestaurant[] = [];
  for (const entry of list) {
    const { restaurant, menu } = entry;
    if (filters.has("open") && !restaurant.can_receive_orders) continue;
    if (filters.has("nearby") && entry.distanceKm === null) continue;
    if (
      filters.has("under-50k") &&
      !menu.some((item) => item.is_available && item.price <= UNDER_50K)
    )
      continue;
    if (
      filters.has("verified") &&
      !menu.some((item) => item.ingredients_verified)
    )
      continue;
    const inCategory = menu.filter((item) =>
      itemMatchesCategory(item, category),
    );
    if (category !== "all" && !inCategory.length) continue;
    const byQuery = hasQuery
      ? inCategory.filter((item) => itemMatchesQuery(item, query))
      : inCategory;
    const nameMatch = hasQuery && restaurantMatchesQuery(entry, query);
    if (hasQuery && !byQuery.length && !nameMatch) continue;
    const matched = hasQuery || category !== "all" ? byQuery : [];
    result.push({ ...entry, matchedItems: matched });
  }
  return sortRestaurants(result, filters.has("nearby"));
}

/** Quán nhận đơn đứng trước; "Gần tôi" ưu tiên khoảng cách tuyệt đối. */
export function sortRestaurants<T extends StoreRestaurant>(
  list: T[],
  nearestFirst = false,
): T[] {
  const distance = (entry: T) => entry.distanceKm ?? Number.POSITIVE_INFINITY;
  return [...list].sort((a, b) => {
    if (!nearestFirst) {
      const open =
        Number(b.restaurant.can_receive_orders) -
        Number(a.restaurant.can_receive_orders);
      if (open) return open;
    }
    const gap = distance(a) - distance(b);
    if (gap) return gap;
    return a.restaurant.name.localeCompare(b.restaurant.name, "vi");
  });
}

export function categoryCounts(
  list: StoreRestaurant[],
): Record<CategoryId, number> {
  const counts = { all: list.length } as Record<CategoryId, number>;
  for (const rule of CATEGORY_RULES)
    counts[rule.id] = list.filter((entry) =>
      entry.menu.some((item) => itemMatchesCategory(item, rule.id)),
    ).length;
  return counts;
}

/** Ảnh đại diện quán = ảnh hợp lệ đầu tiên của món còn bán (quán chưa có ảnh riêng). */
export function coverImage(menu: MenuItemPublic[]): string | null {
  const ordered = [
    ...menu.filter((item) => item.is_available),
    ...menu.filter((item) => !item.is_available),
  ];
  for (const item of ordered) {
    const url = dishImageUrl(item.image_url);
    if (url) return url;
  }
  return null;
}

export function lowestPrice(menu: MenuItemPublic[]): number | null {
  const prices = menu
    .filter((item) => item.is_available)
    .map((item) => item.price);
  return prices.length ? Math.min(...prices) : null;
}

export function formatDistance(km: number): string {
  return km < 1
    ? `${Math.max(10, Math.round((km * 1000) / 10) * 10)} m`
    : `${km.toFixed(1).replace(".", ",")} km`;
}

export type RestaurantState = "open" | "paused" | "closed";

export function restaurantState(restaurant: RestaurantPublic): RestaurantState {
  if (!restaurant.is_open) return "closed";
  return restaurant.accepting_orders && restaurant.can_receive_orders
    ? "open"
    : "paused";
}
