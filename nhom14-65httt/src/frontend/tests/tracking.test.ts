import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { ApiError, apiClient } from "../src/api/client";
import { postTrackingEvents } from "../src/api/tracking";
import { TrackingQueue } from "../src/utils/tracking";
import { browserSessionId } from "../src/utils/session";
import type { TrackingSender } from "../src/types/tracking";

const sid = "11111111-1111-4111-8111-111111111111";
const rid = "22222222-2222-4222-8222-222222222222";
const queues: TrackingQueue[] = [];
const sender = () =>
  vi.fn<TrackingSender>().mockImplementation(async (events) => ({
    accepted: events.length,
    duplicates: 0,
  }));
function queue(send = sender(), owner = 1, current = () => true) {
  const value = new TrackingQueue(owner, sid, send, sessionStorage, current);
  queues.push(value);
  value.start();
  return value;
}
beforeEach(() => {
  vi.useFakeTimers();
  sessionStorage.clear();
});
afterEach(() => {
  queues.forEach((value) => value.stop());
  queues.length = 0;
  vi.useRealTimers();
  vi.restoreAllMocks();
});

it("API gửi batch bằng client chung và có keepalive cho pagehide", async () => {
  const request = vi
    .spyOn(apiClient, "request")
    .mockResolvedValue({ accepted: 0, duplicates: 0 });
  const controller = new AbortController();
  await postTrackingEvents([], controller.signal, true);
  expect(request).toHaveBeenCalledWith(
    "/tracking/events",
    expect.objectContaining({
      method: "POST",
      body: '{"events":[]}',
      signal: controller.signal,
      keepalive: true,
    }),
  );
});

it("giữ thứ tự phiên → impression → click → cart, không nhân đôi impression", async () => {
  const send = sender(),
    value = queue(send);
  value.impression(rid, 9);
  value.impression(rid, 9);
  value.click(rid, 9);
  value.cart(9);
  await value.flush();
  const events = send.mock.calls[0][0];
  expect(events.map((e) => e.event_type)).toEqual([
    "session_start",
    "impression",
    "click",
    "add_to_cart",
  ]);
  expect(new Set(events.map((e) => e.event_id)).size).toBe(4);
  expect(events.every((e) => e.session_id === sid)).toBe(true);
  expect(events[3].request_id).toBe(rid);
  value.impression(rid, 9);
  await value.flush();
  expect(send).toHaveBeenCalledTimes(1);
});

it("mất phản hồi rồi tải lại vẫn gửi đúng UUID và thời điểm ban đầu", async () => {
  const send = sender().mockRejectedValueOnce(new Error("network"));
  const first = queue(send);
  first.click(rid, 9);
  await first.flush();
  first.stop();
  const original = structuredClone(send.mock.calls[0][0]);
  const restored = queue(send);
  await restored.flush();
  expect(send.mock.calls[1][0]).toEqual(original);
  expect(
    send.mock.calls[1][0].filter((e) => e.event_type === "session_start"),
  ).toHaveLength(1);
});

it("backoff gửi lại, không gửi song song hoặc tự tạo UUID retry", async () => {
  let reject!: (error: Error) => void;
  const send = sender().mockImplementationOnce(
    () =>
      new Promise((_resolve, fail) => {
        reject = fail;
      }),
  );
  const value = queue(send);
  value.click(rid, 9);
  const pending = value.flush();
  await value.flush();
  expect(send).toHaveBeenCalledTimes(1);
  reject(new Error("offline"));
  await pending;
  await vi.advanceTimersByTimeAsync(999);
  expect(send).toHaveBeenCalledTimes(1);
  await vi.advanceTimersByTimeAsync(1);
  expect(send).toHaveBeenCalledTimes(2);
  expect(send.mock.calls[1][0]).toEqual(send.mock.calls[0][0]);
});

it("tài khoản mới không đọc hàng đợi hoặc tham chiếu click của tài khoản cũ", async () => {
  const old = queue(sender().mockRejectedValue(new Error("offline")));
  old.click(rid, 9);
  old.stop();
  const send = sender(),
    next = queue(send, 2);
  next.cart(9);
  await next.flush();
  expect(send.mock.calls[0][0].map((e) => e.event_type)).toEqual([
    "session_start",
    "add_to_cart",
  ]);
  expect(send.mock.calls[0][0][1].request_id).toBeUndefined();
});

it("ngừng gửi khi phiên xác thực thay đổi và abort request khi dừng", async () => {
  let current = true;
  const send = sender(),
    value = queue(send, 1, () => current);
  current = false;
  value.click(rid, 9);
  await value.flush();
  expect(send).not.toHaveBeenCalled();
  current = true;
  send.mockImplementationOnce(() => new Promise(() => {}));
  void value.flush();
  const signal = send.mock.calls[0][1];
  value.stop();
  expect(signal.aborted).toBe(true);
});

it("tham chiếu click qua tải lại còn hiệu lực 30 phút, không gán cho món khác", async () => {
  const first = queue();
  first.click(rid, 9);
  await first.flush();
  first.stop();
  const send = sender(),
    next = queue(send);
  next.cart(9);
  next.cart(10);
  await next.flush();
  expect(send.mock.calls[0][0].map((e) => e.request_id)).toEqual([
    rid,
    undefined,
  ]);
  vi.setSystemTime(Date.now() + 30 * 60 * 1000 + 1);
  next.cart(9);
  await next.flush();
  expect(send.mock.calls[1][0][0].request_id).toBeUndefined();
});

it("không báo phản hồi đã lưu trước khi server xác nhận, retry không tạo phản hồi mới", async () => {
  const send = sender().mockRejectedValueOnce(new Error("offline"));
  const value = queue(send);
  value.feedback(rid, 9, 1);
  value.feedback(rid, 9, 0);
  expect(value.feedbackState(rid, 9)).toMatchObject({
    state: "queued",
    value: 1,
  });
  await value.flush();
  expect(value.feedbackState(rid, 9)?.state).toBe("queued");
  await value.flush();
  expect(value.feedbackState(rid, 9)?.state).toBe("sent");
  expect(
    send.mock.calls[0][0].filter((e) => e.event_type === "feedback"),
  ).toHaveLength(1);
});

it("biên nhận sai không làm mất batch khi chưa xác nhận được kết quả", async () => {
  const send = sender().mockResolvedValueOnce({ accepted: 0, duplicates: 0 });
  const value = queue(send);
  value.feedback(rid, 9, 0);
  await value.flush();
  await value.flush();
  expect(send.mock.calls[1][0]).toEqual(send.mock.calls[0][0]);
  expect(value.feedbackState(rid, 9)?.state).toBe("sent");
});

it("tách sự kiện lỗi vĩnh viễn để sự kiện hợp lệ tiếp tục gửi", async () => {
  const send = sender().mockImplementation(async (events) => {
    if (events.length > 1)
      throw new ApiError("bad batch", 422, "VALIDATION_ERROR");
    if (events[0].request_id)
      throw new ApiError("removed request", 404, "NOT_FOUND");
    return { accepted: events.length, duplicates: 0 };
  });
  const value = queue(send);
  value.click(rid, 9);
  value.cart(10);
  for (let i = 0; i < 10; i++) await value.flush();
  expect(
    send.mock.calls.some(
      ([events]) =>
        events.length === 1 && events[0].event_type === "add_to_cart",
    ),
  ).toBe(true);
  const calls = send.mock.calls.length;
  await value.flush();
  expect(send).toHaveBeenCalledTimes(calls);
});

it("loại sự kiện đã quá cũ trước khi gửi lại và dừng khi bị từ chối quyền", async () => {
  const old = queue(sender().mockRejectedValue(new Error("offline")));
  old.click(rid, 9);
  old.stop();
  vi.setSystemTime(Date.now() + 24 * 60 * 60 * 1000);
  const send = sender().mockRejectedValue(
    new ApiError("forbidden", 403, "FORBIDDEN"),
  );
  const value = queue(send);
  await value.flush();
  await value.flush();
  expect(send).toHaveBeenCalledTimes(1);
  expect(send.mock.calls[0][0]).toHaveLength(1);
  expect(sessionStorage.getItem(value.storageKey)).toBeNull();
});

it("pagehide dùng keepalive; storage bị chặn vẫn giữ session_id nhất quán", async () => {
  const send = sender(),
    value = queue(send);
  value.end();
  await Promise.resolve();
  expect(send.mock.calls[0][2]).toBe(true);
  expect(send.mock.calls[0][0].at(-1)?.event_type).toBe("session_end");
  vi.spyOn(Storage.prototype, "getItem").mockImplementation(() => {
    throw new Error("blocked");
  });
  expect(browserSessionId()).toBe(browserSessionId());
});

it("queue đầy không giả ghi nhận phản hồi; sự kiện quá hạn chuyển sang lỗi", async () => {
  const full = queue();
  for (let i = 0; i < 300; i++) full.cart(9);
  expect(full.feedback(rid, 9, 1)).toBe(false);
  expect(full.feedbackState(rid, 9)).toBeUndefined();
  full.stop();
  sessionStorage.clear();
  const send = sender(),
    value = queue(send);
  value.feedback(rid, 9, 0);
  vi.setSystemTime(Date.now() + 24 * 60 * 60 * 1000);
  await value.flush();
  expect(value.feedbackState(rid, 9)?.state).toBe("failed");
  expect(send).not.toHaveBeenCalled();
});
