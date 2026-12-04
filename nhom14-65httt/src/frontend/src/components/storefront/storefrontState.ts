import { createContext, useContext } from "react";

/** Cho phép các khu vực trang chủ mở popup địa chỉ/giỏ hàng nằm ở Header. */
export interface StorefrontUi {
  openAddress: () => void;
  openCart: () => void;
}

export const StorefrontContext = createContext<StorefrontUi | null>(null);

export function useStorefrontUi(): StorefrontUi {
  const value = useContext(StorefrontContext);
  if (!value) throw new Error("useStorefrontUi cần nằm trong StorefrontShell.");
  return value;
}
