import { ApiError } from "../api/client";
import { uuidPattern } from "./session";
import type {
  TrackingEvent,
  TrackingInput,
  TrackingSender,
} from "../types/tracking";

const MAX_AGE = 23 * 60 * 60 * 1000;
const MAX_EVENTS = 300;
const MAX_SEEN = 1000;
const WINDOW = 30 * 60 * 1000;
type Receipt = {
  key: string;
  eventId: string;
  at: number;
  state: "queued" | "sent" | "failed";
  value?: 0 | 1;
};
type Click = { requestId: string; at: number };
const validId = (id: unknown): id is number =>
  Number.isInteger(id) && Number(id) > 0 && Number(id) <= 2147483647;
const validUuid = (id: unknown): id is string =>
  typeof id === "string" && uuidPattern.test(id);
function validEvent(
  value: TrackingEvent,
  sessionId: string,
  now: number,
): boolean {
  if (
    !value ||
    !validUuid(value.event_id) ||
    value.session_id !== sessionId ||
    typeof value.occurred_at !== "string"
  )
    return false;
  const at = Date.parse(value.occurred_at);
  if (!Number.isFinite(at) || at < now - MAX_AGE || at > now + 5 * 60 * 1000)
    return false;
  if (
    value.event_type === "session_start" ||
    value.event_type === "session_end"
  )
    return (
      value.request_id === undefined &&
      value.menu_item_id === undefined &&
      value.value === undefined
    );
  if (!validId(value.menu_item_id)) return false;
  if (value.event_type === "add_to_cart")
    return (
      (value.request_id === undefined || validUuid(value.request_id)) &&
      value.value === undefined
    );
  if (!validUuid(value.request_id)) return false;
  if (value.event_type === "feedback")
    return value.value === 0 || value.value === 1;
  return (
    (value.event_type === "impression" || value.event_type === "click") &&
    value.value === undefined
  );
}

/** Một hàng đợi cho một tài khoản/phiên. Retry giữ nguyên UUID, thời gian và thứ tự. */
export class TrackingQueue {
  private events: TrackingEvent[] = [];
  private seen = new Map<string, Receipt>();
  private clicks = new Map<number, Click>();
  private listeners = new Set<() => void>();
  private revision = 0;
  private timer: ReturnType<typeof setTimeout> | undefined;
  private controller: AbortController | undefined;
  private sending = false;
  private stopped = true;
  private delay = 1000;
  private single = false;
  readonly storageKey: string;

  constructor(
    readonly ownerId: number,
    readonly sessionId: string,
    private send: TrackingSender,
    private storage?: Storage,
    private isCurrent: () => boolean = () => true,
  ) {
    this.storageKey = `viviet.tracking.v1.${ownerId}.${sessionId}`;
    try {
      const raw = storage?.getItem(this.storageKey);
      if (!raw || raw.length > 250_000) return;
      const saved = JSON.parse(raw);
      if (saved.ownerId !== ownerId || saved.sessionId !== sessionId) return;
      const now = Date.now();
      this.events = (Array.isArray(saved.events) ? saved.events : [])
        .slice(0, MAX_EVENTS)
        .filter((e: TrackingEvent) => validEvent(e, sessionId, now));
      for (const entry of (Array.isArray(saved.seen) ? saved.seen : []).slice(
        -MAX_SEEN,
      )) {
        if (
          typeof entry?.key === "string" &&
          entry.key.length <= 200 &&
          validUuid(entry.eventId) &&
          Number.isFinite(entry.at) &&
          entry.at >= now - MAX_AGE &&
          entry.at <= now &&
          ["queued", "sent", "failed"].includes(entry.state) &&
          (entry.value === undefined || entry.value === 0 || entry.value === 1)
        )
          this.seen.set(entry.key, entry);
      }
      for (const [id, click] of (Array.isArray(saved.clicks)
        ? saved.clicks
        : []
      ).slice(-100)) {
        if (
          validId(id) &&
          validUuid(click?.requestId) &&
          Number.isFinite(click.at) &&
          click.at >= now - WINDOW &&
          click.at <= now
        )
          this.clicks.set(id, click);
      }
      for (const [key, entry] of this.seen) {
        if (
          entry.state === "queued" &&
          !this.events.some((e) => e.event_id === entry.eventId)
        )
          this.seen.delete(key);
      }
    } catch {
      /* Storage bị chặn/hỏng: tiếp tục bằng bộ nhớ của phiên hiện tại. */
    }
  }

  subscribe = (listener: () => void) => {
    this.listeners.add(listener);
    return () => {
      this.listeners.delete(listener);
    };
  };
  snapshot = () => this.revision;
  private save() {
    for (const [key, receipt] of this.seen) {
      if (this.seen.size <= MAX_SEEN) break;
      if (key !== "session_start" && receipt.state !== "queued")
        this.seen.delete(key);
    }
    try {
      this.storage?.setItem(
        this.storageKey,
        JSON.stringify({
          ownerId: this.ownerId,
          sessionId: this.sessionId,
          events: this.events,
          seen: [...this.seen.values()].slice(-MAX_SEEN),
          clicks: [...this.clicks.entries()].slice(-100),
        }),
      );
    } catch {
      /* Không để lỗi lưu tracking cản trở thao tác mua hàng. */
    }
    this.revision++;
    this.listeners.forEach((listener) => listener());
  }
  start() {
    this.stopped = false;
    this.enqueue({ event_type: "session_start" }, "session_start");
    this.schedule(200);
  }
  stop() {
    this.stopped = true;
    clearTimeout(this.timer);
    this.timer = undefined;
    this.controller?.abort();
  }
  clear() {
    this.stop();
    this.events = [];
    this.seen.clear();
    this.clicks.clear();
    try {
      this.storage?.removeItem(this.storageKey);
    } catch {
      /* Storage tùy chọn. */
    }
    this.revision++;
    this.listeners.forEach((listener) => listener());
  }
  private schedule(ms: number) {
    if (this.timer !== undefined || this.stopped) return;
    this.timer = setTimeout(() => {
      this.timer = undefined;
      void this.flush();
    }, ms);
  }
  private enqueue(input: TrackingInput, key?: string): boolean {
    if (this.stopped || !this.isCurrent()) return false;
    this.prune();
    if (key && this.seen.has(key))
      return this.seen.get(key)?.state !== "failed";
    if (this.events.length >= MAX_EVENTS) return false;
    const event = {
      ...input,
      event_id: crypto.randomUUID(),
      session_id: this.sessionId,
      occurred_at: new Date().toISOString(),
    };
    if (!validEvent(event, this.sessionId, Date.now())) return false;
    this.events.push(event);
    if (key)
      this.seen.set(key, {
        key,
        eventId: event.event_id,
        at: Date.now(),
        state: "queued",
        value: input.value,
      });
    this.save();
    this.schedule(200);
    return true;
  }
  impression(requestId: string, menuItemId: number) {
    return this.enqueue(
      {
        event_type: "impression",
        request_id: requestId,
        menu_item_id: menuItemId,
      },
      `impression:${requestId}:${menuItemId}`,
    );
  }
  click(requestId: string, menuItemId: number) {
    if (!this.impression(requestId, menuItemId)) return;
    if (
      this.enqueue({
        event_type: "click",
        request_id: requestId,
        menu_item_id: menuItemId,
      })
    ) {
      this.clicks.set(menuItemId, { requestId, at: Date.now() });
      while (this.clicks.size > 100)
        this.clicks.delete(this.clicks.keys().next().value!);
      this.save();
    }
  }
  cart(menuItemId: number) {
    const click = this.clicks.get(menuItemId);
    const requestId =
      click && Date.now() - click.at <= WINDOW ? click.requestId : undefined;
    this.enqueue({
      event_type: "add_to_cart",
      menu_item_id: menuItemId,
      ...(requestId ? { request_id: requestId } : {}),
    });
  }
  feedback(requestId: string, menuItemId: number, value: 0 | 1) {
    if (!this.impression(requestId, menuItemId)) return false;
    return this.enqueue(
      {
        event_type: "feedback",
        request_id: requestId,
        menu_item_id: menuItemId,
        value,
      },
      `feedback:${requestId}:${menuItemId}`,
    );
  }
  feedbackState(requestId: string, menuItemId: number) {
    return this.seen.get(`feedback:${requestId}:${menuItemId}`);
  }
  end() {
    this.enqueue({ event_type: "session_end" });
    void this.flush(true);
  }
  async flush(keepalive = false): Promise<void> {
    clearTimeout(this.timer);
    this.timer = undefined;
    if (
      this.stopped ||
      this.sending ||
      !this.isCurrent() ||
      !this.events.length
    )
      return;
    this.prune();
    const batch = this.events.slice(0, this.single ? 1 : 25);
    if (!batch.length) {
      this.save();
      return;
    }
    this.sending = true;
    this.controller = new AbortController();
    try {
      const result = await this.send(batch, this.controller.signal, keepalive);
      if (
        !result ||
        !Number.isInteger(result.accepted) ||
        !Number.isInteger(result.duplicates) ||
        result.accepted < 0 ||
        result.duplicates < 0 ||
        result.accepted + result.duplicates !== batch.length
      )
        throw new Error("Invalid tracking receipt");
      if (this.stopped || !this.isCurrent()) return;
      this.finish(batch, "sent");
      this.single = false;
      this.delay = 1000;
    } catch (error) {
      if (this.stopped || !this.isCurrent()) return;
      if (error instanceof ApiError && [401, 403].includes(error.status)) {
        this.clear();
        return;
      }
      if (
        error instanceof ApiError &&
        [400, 404, 409, 413, 422].includes(error.status)
      ) {
        // Tách batch lỗi để một sự kiện không hợp lệ không làm mất các sự kiện khác.
        if (batch.length > 1) this.single = true;
        else this.finish(batch, "failed");
      } else {
        this.schedule(this.delay);
        this.delay = Math.min(this.delay * 2, 30_000);
      }
    } finally {
      this.sending = false;
      if (!this.stopped && this.events.length) this.schedule(200);
    }
  }
  private finish(batch: TrackingEvent[], state: Receipt["state"]) {
    const ids = new Set(batch.map((e) => e.event_id));
    this.events = this.events.filter((e) => !ids.has(e.event_id));
    for (const entry of this.seen.values())
      if (ids.has(entry.eventId)) entry.state = state;
    this.save();
  }
  private prune() {
    const expired = this.events.filter(
      (event) => !validEvent(event, this.sessionId, Date.now()),
    );
    if (expired.length) this.finish(expired, "failed");
  }
}
