import { Link } from "react-router-dom";
import {
  ChefHat,
  BadgeCheck,
  Clock,
  MapPin,
  RotateCcw,
  Wallet,
  type LucideIcon,
} from "lucide-react";
import type { FilterId } from "../../utils/storefront";

interface ChipOption {
  id: FilterId;
  label: string;
  Icon: LucideIcon;
}

const CHIPS: ChipOption[] = [
  { id: "nearby", label: "Gần tôi", Icon: MapPin },
  { id: "open", label: "Đang nhận đơn", Icon: Clock },
  { id: "under-50k", label: "Món dưới 50k", Icon: Wallet },
  { id: "verified", label: "Nguyên liệu đã xác minh", Icon: BadgeCheck },
];

export interface FilterChipsProps {
  activeFilters: ReadonlySet<FilterId>;
  hasLocation: boolean;
  canReset: boolean;
  onToggle: (id: FilterId) => void;
  onReset: () => void;
}

export default function FilterChips({
  activeFilters,
  hasLocation,
  canReset,
  onToggle,
  onReset,
}: FilterChipsProps) {
  return (
    <section
      aria-label="Bộ lọc nhanh"
      className="mx-auto max-w-7xl px-4 pt-3 sm:px-6 lg:px-8"
    >
      <div className="flex flex-wrap items-center gap-2">
        <Link
          to="/recipes"
          className="inline-flex min-h-11 items-center gap-2 rounded-full bg-brand px-4 text-sm font-bold text-navy transition hover:bg-brand-dark"
        >
          <ChefHat aria-hidden size={18} /> Hôm nay nấu gì?
        </Link>
        {CHIPS.map(({ id, label, Icon }) => {
          const active = activeFilters.has(id);
          const needsLocation = id === "nearby" && !hasLocation;
          return (
            <button
              key={id}
              type="button"
              onClick={() => onToggle(id)}
              aria-pressed={active}
              className={`inline-flex items-center gap-1.5 rounded-full border px-4 py-2 text-xs font-semibold transition sm:text-sm ${
                active
                  ? "border-navy bg-navy text-white shadow-sm"
                  : "border-gray-200 bg-white text-ink hover:border-brand hover:bg-brand-soft/60"
              }`}
            >
              <Icon
                className={`h-3.5 w-3.5 ${
                  active ? "text-brand" : "text-navy/70"
                }`}
                aria-hidden
              />
              <span>{label}</span>
              {needsLocation && (
                <span className="text-[11px] font-normal text-muted">
                  (chọn vị trí)
                </span>
              )}
            </button>
          );
        })}

        {canReset && (
          <button
            type="button"
            onClick={onReset}
            className="inline-flex items-center gap-1 rounded-full px-3 py-2 text-xs font-semibold text-muted transition hover:bg-gray-200/70 hover:text-navy"
          >
            <RotateCcw className="h-3.5 w-3.5" aria-hidden />
            Xóa bộ lọc
          </button>
        )}
      </div>
    </section>
  );
}
