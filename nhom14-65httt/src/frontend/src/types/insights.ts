import type { UserRole } from "./auth";
import type { OrderStatus } from "./order";
import type { PaginationQuery } from "./common";

/** GET /vendor/stats — ngày theo giờ Việt Nam, doanh thu chỉ tính đơn completed. */
export interface VendorStats {
  restaurant_id: number;
  from_date: string;
  to_date: string;
  timezone: string;
  total_orders: number;
  simulated_orders: number;
  orders_by_status: Record<OrderStatus, number>;
  completed_revenue: number;
  average_completed_order_value: number | null;
  completion_rate: number | null;
  top_items: {
    menu_item_id: number;
    name: string;
    quantity: number;
    revenue: number;
  }[];
  reviews: { count: number; average_rating: number | null };
  daily: {
    date: string;
    orders: number;
    completed_orders: number;
    revenue: number;
  }[];
}

export interface VendorStatsQuery {
  from_date?: string;
  to_date?: string;
}

export interface AdminUser {
  id: number;
  email: string;
  full_name: string;
  role: UserRole;
  is_simulated: boolean;
  created_at: string;
  restaurant_count: number;
  order_count: number;
}

export interface AdminUserPage {
  items: AdminUser[];
  total: number;
  offset: number;
  limit: number;
  role_counts: Record<UserRole, number>;
}

export interface AdminUserQuery extends PaginationQuery {
  role?: UserRole;
  q?: string;
}

export interface DataQualityReport {
  generated_at: string;
  passed: boolean;
  include_simulated: boolean;
  reconciliation: {
    name: string;
    description: string;
    source: number;
    fact: number;
    passed: boolean;
  }[];
  quality_checks: {
    name: string;
    description: string;
    severity: "error" | "warning";
    violations: number;
    passed: boolean;
  }[];
  kpis: { name: string; description: string; value: number | null }[];
}
