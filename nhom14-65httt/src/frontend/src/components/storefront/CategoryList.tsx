import {
  CakeSlice,
  Coffee,
  Cookie,
  CupSoda,
  Drumstick,
  Flame,
  LayoutGrid,
  Leaf,
  Soup,
  Utensils,
  type LucideIcon,
} from "lucide-react";
import type { CategoryId } from "../../utils/storefront";

interface CategoryItem {
  id: CategoryId;
  label: string;
  Icon: LucideIcon;
  tint: string;
}

const CATEGORIES: CategoryItem[] = [
  {
    id: "all",
    label: "Tất cả",
    Icon: LayoutGrid,
    tint: "bg-brand-soft text-navy",
  },
  {
    id: "com",
    label: "Cơm",
    Icon: Utensils,
    tint: "bg-amber-100 text-amber-800",
  },
  {
    id: "bun-pho",
    label: "Bún/Phở",
    Icon: Soup,
    tint: "bg-orange-100 text-orange-800",
  },
  {
    id: "tra-sua",
    label: "Trà sữa",
    Icon: CupSoda,
    tint: "bg-pink-100 text-pink-700",
  },
  {
    id: "ga-ran",
    label: "Gà rán",
    Icon: Drumstick,
    tint: "bg-red-100 text-red-700",
  },
  {
    id: "an-vat",
    label: "Ăn vặt",
    Icon: Cookie,
    tint: "bg-yellow-100 text-yellow-800",
  },
  {
    id: "do-uong",
    label: "Đồ uống",
    Icon: Coffee,
    tint: "bg-sky-100 text-sky-800",
  },
  {
    id: "healthy",
    label: "Healthy",
    Icon: Leaf,
    tint: "bg-emerald-100 text-emerald-800",
  },
  {
    id: "banh-ngot",
    label: "Bánh ngọt",
    Icon: CakeSlice,
    tint: "bg-purple-100 text-purple-800",
  },
  {
    id: "lau-nuong",
    label: "Lẩu/Nướng",
    Icon: Flame,
    tint: "bg-rose-100 text-rose-700",
  },
];

export interface CategoryListProps {
  selected: CategoryId;
  counts: Record<CategoryId, number>;
  menusReady: boolean;
  onSelect: (category: CategoryId) => void;
}

export default function CategoryList({
  selected,
  counts,
  menusReady,
  onSelect,
}: CategoryListProps) {
  return (
    <section
      aria-label="Danh mục món ăn nhanh"
      className="mx-auto max-w-7xl px-4 pt-6 sm:px-6 lg:px-8"
    >
      <div className="vv-no-scrollbar flex gap-3 overflow-x-auto pb-2 lg:grid lg:grid-cols-10 lg:overflow-visible">
        {CATEGORIES.map(({ id, label, Icon, tint }) => {
          const active = selected === id;
          const count = counts[id] ?? 0;
          return (
            <button
              key={id}
              type="button"
              onClick={() => onSelect(id)}
              aria-pressed={active}
              className={`group flex min-w-[82px] shrink-0 flex-col items-center gap-2 rounded-xl border p-3 text-center transition lg:min-w-0 ${
                active
                  ? "border-brand bg-brand-soft/80 shadow-sm ring-2 ring-brand"
                  : "border-transparent bg-white shadow-sm hover:-translate-y-0.5 hover:border-gray-200 hover:shadow-md"
              }`}
            >
              <span
                className={`relative grid h-11 w-11 place-items-center rounded-xl transition ${
                  active ? "bg-brand text-navy" : tint
                }`}
              >
                <Icon className="h-5 w-5" aria-hidden />
                {menusReady && count > 0 && id !== "all" && (
                  <span className="absolute -right-1.5 -top-1.5 rounded-full bg-navy px-1.5 py-0.5 text-[10px] font-bold leading-none text-white">
                    {count}
                  </span>
                )}
              </span>
              <span
                className={`text-xs font-semibold leading-tight ${
                  active ? "font-bold text-navy" : "text-ink"
                }`}
              >
                {label}
              </span>
            </button>
          );
        })}
      </div>
    </section>
  );
}
