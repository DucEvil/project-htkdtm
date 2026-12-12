import { apiClient } from "./client";
import type { TrackingSender, TrackingResult } from "../types/tracking";

export const postTrackingEvents: TrackingSender = (events, signal, keepalive) =>
  apiClient.request<TrackingResult>("/tracking/events", {
    method: "POST",
    body: JSON.stringify({ events }),
    signal,
    keepalive,
  });
