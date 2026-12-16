import { useNotify } from "../hooks/useNotify";
import {
  useCallback,
  useEffect,
  useReducer,
  useRef,
  useState,
  type ReactNode,
} from "react";
import { CartContext } from "./cartState";
import {
  cartReducer,
  cartTotal,
  clearStoredCart,
  emptyCart,
  readStoredCart,
  reconcileCartWithCatalog,
  writeStoredCart,
  type CartAction,
} from "../utils/cart";
import { getRestaurant } from "../api/restaurants";
import { getMenuItem } from "../api/menu";
import { useAuth } from "../hooks/useAuth";
import { useTracking } from "../hooks/useTracking";
import ReplaceCartDialog from "../components/cart/ReplaceCartDialog";
import "../components/cart/cart.css";

export function CartProvider({ children }: { children: ReactNode }) {
  const { user, status } = useAuth();
  const tracking = useTracking();
  const notify = useNotify();
  const [initialStored] = useState(() => readStoredCart());
  const previousOwner = useRef<number | null>(
    user?.id ?? initialStored?.ownerId ?? null,
  );
  const owner =
    status === "loading" || status === "error"
      ? previousOwner.current
      : (user?.id ?? null);
  const [state, dispatch] = useReducer(
    cartReducer,
    initialStored ? { ...emptyCart, items: initialStored.items } : emptyCart,
  );
  const changedOwner =
    previousOwner.current !== null && previousOwner.current !== owner;
  const visible = changedOwner ? emptyCart : state;
  const current = useRef(visible);
  current.current = visible;
  const notifyRef = useRef(notify);
  notifyRef.current = notify;
  const checkIdRef = useRef(0);
  const mountedRef = useRef(true);

  useEffect(() => {
    mountedRef.current = true;
    return () => {
      mountedRef.current = false;
    };
  }, []);

  function apply(action: CartAction) {
    const previous = current.current;
    const next = cartReducer(previous, action);
    current.current = next;
    dispatch(action);
    if (next.error && !next.pending) notify(next.error, "error");
    else if (next.notice && next !== previous && !next.pending)
      notify(next.notice);

    if (
      action.type === "add" ||
      action.type === "quantity" ||
      action.type === "confirm"
    ) {
      for (const item of next.items) {
        const before =
          previous.items.find((line) => line.menu_item_id === item.menu_item_id)
            ?.quantity ?? 0;
        if (item.quantity > before) tracking?.cart(item.menu_item_id);
      }
    }
  }

  const refreshAvailability = useCallback(async (signal?: AbortSignal) => {
    const snapshot = current.current.items;
    if (!snapshot.length) return;
    const restaurantId = snapshot[0].restaurant_id;
    const checkId = ++checkIdRef.current;
    const [restaurantResult, ...itemResults] = await Promise.allSettled([
      getRestaurant(restaurantId, { signal }),
      ...snapshot.map((item) => getMenuItem(item.menu_item_id, { signal })),
    ]);
    if (
      checkId !== checkIdRef.current ||
      !mountedRef.current ||
      signal?.aborted
    ) {
      return;
    }
    const latest = current.current.items;
    if (!latest.length || latest[0].restaurant_id !== restaurantId) return;

    const latestById = new Map(latest.map((line) => [line.menu_item_id, line]));
    const checkedItems = snapshot.map(
      (line) => latestById.get(line.menu_item_id) ?? line,
    );
    const result = reconcileCartWithCatalog(
      checkedItems,
      restaurantResult,
      itemResults,
    );
    // Giữ lại các món mới được khách thêm vào trong lúc đang kiểm tra.
    const checkedIds = new Set(snapshot.map((line) => line.menu_item_id));
    const addedWhileChecking = result.items.length
      ? latest.filter((line) => !checkedIds.has(line.menu_item_id))
      : [];
    const mergedItems = result.items
      .filter((line) => latestById.has(line.menu_item_id))
      .concat(addedWhileChecking);

    if (result.changed) {
      dispatch({
        type: "sync",
        items: mergedItems,
        alert: result.alert || undefined,
      });
      if (result.alert) {
        const hadRemoval = mergedItems.length < latest.length;
        notifyRef.current(result.alert, hadRemoval ? "error" : "info");
      }
    }
  }, []);

  useEffect(() => {
    if (previousOwner.current !== null && previousOwner.current !== owner) {
      dispatch({ type: "clear" });
      clearStoredCart();
    }
    previousOwner.current = owner;
  }, [owner]);

  useEffect(() => {
    if (changedOwner) {
      clearStoredCart();
      return;
    }
    writeStoredCart(owner, visible.items);
  }, [changedOwner, owner, visible.items]);

  // Khi tải lại trang và khôi phục giỏ từ localStorage, tự kiểm tra món/quán.
  const checkedRestore = useRef(false);
  useEffect(() => {
    if (checkedRestore.current) return;
    if (!initialStored?.items.length || changedOwner) {
      checkedRestore.current = true;
      return;
    }
    if (status === "loading") return;
    const controller = new AbortController();
    void refreshAvailability(controller.signal).then(() => {
      if (!controller.signal.aborted) checkedRestore.current = true;
    });
    return () => controller.abort();
  }, [changedOwner, initialStored, refreshAvailability, status]);

  return (
    <CartContext.Provider
      value={{
        ...visible,
        total: cartTotal(visible.items),
        count: visible.items.reduce((count, item) => count + item.quantity, 0),
        add: (product, quantity) => apply({ type: "add", product, quantity }),
        setQuantity: (id, quantity) =>
          apply({ type: "quantity", id, quantity }),
        remove: (id) => apply({ type: "remove", id }),
        updatePrice: (id, price) => dispatch({ type: "price", id, price }),
        clear: () => {
          dispatch({ type: "clear" });
          clearStoredCart();
        },
        confirm: () => apply({ type: "confirm" }),
        cancel: () => dispatch({ type: "cancel" }),
        dismissAlert: () => dispatch({ type: "dismissAlert" }),
        refreshAvailability: () => refreshAvailability(),
      }}
    >
      {children}
      {visible.pending && <ReplaceCartDialog />}
    </CartContext.Provider>
  );
}
