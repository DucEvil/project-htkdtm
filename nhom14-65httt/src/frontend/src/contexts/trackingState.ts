import { createContext } from "react";
import type { TrackingQueue } from "../utils/tracking";

export const TrackingContext = createContext<TrackingQueue | null>(null);
