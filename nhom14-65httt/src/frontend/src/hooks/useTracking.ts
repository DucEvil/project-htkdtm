import { useContext, useSyncExternalStore } from "react";
import { TrackingContext } from "../contexts/trackingState";

const subscribe = () => () => {};
const snapshot = () => 0;

/** Tracking có thể vắng mặt trong cây UI độc lập; không chặn nghiệp vụ chính. */
export function useTracking() {
  const queue = useContext(TrackingContext);
  useSyncExternalStore(
    queue?.subscribe ?? subscribe,
    queue?.snapshot ?? snapshot,
  );
  return queue;
}
