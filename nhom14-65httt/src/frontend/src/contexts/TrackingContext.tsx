import { useLayoutEffect, useMemo, type ReactNode } from "react";
import { apiClient } from "../api/client";
import { postTrackingEvents } from "../api/tracking";
import { useAuth } from "../hooks/useAuth";
import { browserSessionId } from "../utils/session";
import { TrackingQueue } from "../utils/tracking";
import type { TrackingSender } from "../types/tracking";
import { TrackingContext } from "./trackingState";

export function TrackingProvider({
  children,
  send = postTrackingEvents,
}: {
  children: ReactNode;
  send?: TrackingSender;
}) {
  const { user, status } = useAuth();
  const id =
    status === "authenticated" && user?.role === "customer" ? user.id : null;
  const version = apiClient.version;
  const queue = useMemo(() => {
    if (id === null) return null;
    let storage: Storage | undefined;
    try {
      storage = window.sessionStorage;
    } catch {
      /* Dùng bộ nhớ nếu storage bị chặn. */
    }
    return new TrackingQueue(
      id,
      browserSessionId(),
      send,
      storage,
      () => apiClient.version === version,
    );
  }, [id, version, send]);
  useLayoutEffect(() => {
    if (!queue) return;
    queue.start();
    const online = () => {
      void queue.flush();
    };
    const pagehide = () => queue.end();
    const unsubscribe = apiClient.subscribe((event) => {
      if (event.kind !== "profile") queue.clear();
    });
    window.addEventListener("online", online);
    window.addEventListener("pagehide", pagehide);
    return () => {
      queue.stop();
      unsubscribe();
      window.removeEventListener("online", online);
      window.removeEventListener("pagehide", pagehide);
    };
  }, [queue]);
  return (
    <TrackingContext.Provider value={queue}>
      {children}
    </TrackingContext.Provider>
  );
}
