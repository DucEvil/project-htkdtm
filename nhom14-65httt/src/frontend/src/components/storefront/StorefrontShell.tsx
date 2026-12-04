import { useEffect, useMemo, useState, type ReactNode } from "react";
import { useLocation as useRouteLocation } from "react-router-dom";
import { useAuth } from "../../hooks/useAuth";
import StorefrontHeader from "./StorefrontHeader";
import StorefrontFooter from "./StorefrontFooter";
import AddressModal from "./AddressModal";
import CartDrawer from "./CartDrawer";
import { StorefrontContext } from "./storefrontState";
import "./storefront.css";

export interface StorefrontShellProps {
  query: string;
  onQueryChange: (value: string) => void;
  onSearchSubmit: () => void;
  children: ReactNode;
}

export default function StorefrontShell({
  query,
  onQueryChange,
  onSearchSubmit,
  children,
}: StorefrontShellProps) {
  const { user } = useAuth();
  const route = useRouteLocation();
  const [addressOpen, setAddressOpen] = useState(false);
  const [cartOpen, setCartOpen] = useState(false);

  const sessionKey = `${route.key}-${user?.id ?? "guest"}`;
  useEffect(() => {
    setCartOpen(false);
    setAddressOpen(false);
  }, [sessionKey]);

  const ui = useMemo(
    () => ({
      openAddress: () => setAddressOpen(true),
      openCart: () => setCartOpen(true),
    }),
    [],
  );

  return (
    <StorefrontContext.Provider value={ui}>
      <div id="vv-storefront">
        <a
          href="#main-content"
          className="sr-only focus:not-sr-only focus:fixed focus:left-3 focus:top-3 focus:z-50 focus:rounded-lg focus:bg-white focus:px-4 focus:py-2 focus:text-sm focus:font-bold focus:text-navy focus:shadow-lg"
        >
          Đến nội dung chính
        </a>
        <StorefrontHeader
          query={query}
          onQueryChange={onQueryChange}
          onSearchSubmit={onSearchSubmit}
        />
        <main id="main-content" tabIndex={-1} className="flex-1">
          {children}
        </main>
        <StorefrontFooter />
        {addressOpen && <AddressModal onClose={() => setAddressOpen(false)} />}
        {cartOpen && <CartDrawer onClose={() => setCartOpen(false)} />}
      </div>
    </StorefrontContext.Provider>
  );
}
