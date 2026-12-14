import { useNotify } from "../hooks/useNotify";
import { useEffect, useReducer, useRef, type ReactNode } from "react";
import { CartContext } from "./cartState";
import {
  cartReducer,
  cartTotal,
  emptyCart,
  type CartAction,
} from "../utils/cart";
import { useAuth } from "../hooks/useAuth";
import { useTracking } from "../hooks/useTracking";
import ReplaceCartDialog from "../components/cart/ReplaceCartDialog";
import "../components/cart/cart.css";

export function CartProvider({ children }: { children: ReactNode }) {
  const { user, status } = useAuth();
  const tracking = useTracking();
  const notify = useNotify();
  const previousOwner = useRef(user?.id ?? null);
  const owner =
    status === "loading" || status === "error"
      ? previousOwner.current
      : (user?.id ?? null);
  const [state, dispatch] = useReducer(cartReducer, emptyCart);
  const changedOwner =
    previousOwner.current !== null && previousOwner.current !== owner;
  const visible = changedOwner ? emptyCart : state;
  const current = useRef(visible);
  current.current = visible;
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
  useEffect(() => {
    if (previousOwner.current !== null && previousOwner.current !== owner)
      dispatch({ type: "clear" });
    previousOwner.current = owner;
  }, [owner]);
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
        clear: () => dispatch({ type: "clear" }),
        confirm: () => apply({ type: "confirm" }),
        cancel: () => dispatch({ type: "cancel" }),
      }}
    >
      {children}
      {visible.pending && <ReplaceCartDialog />}
    </CartContext.Provider>
  );
}
