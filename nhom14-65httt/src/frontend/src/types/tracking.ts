export type EventType =
  | "session_start"
  | "session_end"
  | "impression"
  | "click"
  | "add_to_cart"
  | "feedback";

export interface TrackingInput {
  event_type: EventType;
  request_id?: string;
  menu_item_id?: number;
  value?: 0 | 1;
}
export interface TrackingEvent extends TrackingInput {
  event_id: string;
  session_id: string;
  occurred_at: string;
}
export interface TrackingResult {
  accepted: number;
  duplicates: number;
}
export type TrackingSender = (
  events: TrackingEvent[],
  signal: AbortSignal,
  keepalive: boolean,
) => Promise<TrackingResult>;
