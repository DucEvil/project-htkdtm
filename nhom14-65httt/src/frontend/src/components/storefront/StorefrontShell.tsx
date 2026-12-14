import {
  useLayoutEffect,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from "react";
import {
  useNavigationType,
  useLocation as useRouteLocation,
} from "react-router-dom";
import { useAuth } from "../../hooks/useAuth";
import StorefrontHeader from "./StorefrontHeader";
import CartDrawer from "../cart/CartDrawer";
import Footer from "../layout/Footer";
import MobileNav from "../layout/MobileNav";
import StorefrontFooter from "./StorefrontFooter";
import AddressModal from "./AddressModal";
import { StorefrontContext } from "./storefrontState";
import "./storefront.css";

export interface StorefrontShellProps {
  query: string;
  onQueryChange: (value: string) => void;
  onSearchSubmit: () => void;
  children: ReactNode;
  innerPage?: boolean;
}

export default function StorefrontShell({
  query,
  onQueryChange,
  onSearchSubmit,
  children,
  innerPage = false,
}: StorefrontShellProps) {
  const { user } = useAuth();
  const route = useRouteLocation();
  const [addressOpen, setAddressOpen] = useState(false);
  const [cartOpen, setCartOpen] = useState(false);

  const navigation = useNavigationType();
  useLayoutEffect(() => {
    if (navigation === "PUSH" && !route.hash)
      document.documentElement.scrollTop = 0;
  }, [route.pathname, route.hash, navigation]);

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
          innerPage={innerPage}
          query={query}
          onQueryChange={onQueryChange}
          onSearchSubmit={onSearchSubmit}
        />
        <main
          id="main-content"
          tabIndex={-1}
          className={innerPage ? "vv-page flex-1" : "flex-1"}
        >
          {children}
        </main>
        {innerPage ? <Footer /> : <StorefrontFooter />}
        <MobileNav />
        {addressOpen && <AddressModal onClose={() => setAddressOpen(false)} />}
        {cartOpen && (
          <CartDrawer
            innerPage={innerPage}
            onClose={() => setCartOpen(false)}
          />
        )}
      </div>
    </StorefrontContext.Provider>
  );
}
