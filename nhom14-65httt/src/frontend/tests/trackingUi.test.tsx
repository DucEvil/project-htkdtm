import { StrictMode } from "react";
import {
  act,
  cleanup,
  fireEvent,
  render,
  screen,
} from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import RecommendationSection from "../src/components/storefront/RecommendationSection";
import { StorefrontContext } from "../src/components/storefront/storefrontState";
import { AuthContext, type AuthState } from "../src/contexts/authState";
import { LocationContext } from "../src/contexts/locationState";
import { TrackingProvider } from "../src/contexts/TrackingContext";
import { TrackingContext } from "../src/contexts/trackingState";
import { CartProvider } from "../src/contexts/CartContext";
import { useCart } from "../src/hooks/useCart";
import { getRecommendations } from "../src/api/recommendations";
import { TrackingQueue } from "../src/utils/tracking";
import type { TrackingSender } from "../src/types/tracking";

vi.mock("../src/api/recommendations", () => ({ getRecommendations: vi.fn() }));
const rid = "22222222-2222-4222-8222-222222222222";
const auth: AuthState = {
  user: {
    id: 1,
    email: "test@example.vn",
    full_name: "Khách",
    role: "customer",
    is_simulated: false,
    created_at: "2026-12-12T00:00:00Z",
  },
  status: "authenticated",
  persisted: true,
  error: "",
  signIn: vi.fn(),
  signOut: vi.fn(),
  retry: vi.fn(),
};
const send = vi.fn<TrackingSender>();
const openRestaurant = vi.fn();
const instances: Observer[] = [];
class Observer {
  targets: Element[] = [];
  constructor(
    readonly callback: IntersectionObserverCallback,
    readonly options?: IntersectionObserverInit,
  ) {
    instances.push(this);
  }
  observe(target: Element) {
    this.targets.push(target);
  }
  disconnect() {
    this.targets = [];
  }
  emit(target: Element, ratio: number) {
    this.callback(
      [
        {
          target,
          isIntersecting: ratio > 0,
          intersectionRatio: ratio,
        } as IntersectionObserverEntry,
      ],
      this as unknown as IntersectionObserver,
    );
  }
}
beforeEach(() => {
  sessionStorage.clear();
  send.mockReset().mockImplementation(async (events) => ({
    accepted: events.length,
    duplicates: 0,
  }));
  instances.length = 0;
  openRestaurant.mockReset();
  vi.stubGlobal("IntersectionObserver", Observer);
  vi.mocked(getRecommendations).mockResolvedValue({
    request_id: rid,
    algorithm_version: "content_v1",
    is_personalized: true,
    total_candidates_after_filter: 1,
    note: null,
    items: [
      {
        rank: 1,
        menu_item_id: 9,
        canonical_dish_id: 1,
        dish_name: "Phở gợi ý",
        restaurant_id: 3,
        restaurant_name: "Quán Việt",
        price: 35000,
        distance_km: 1,
        score: 1,
        similarity_score: 1,
        distance_score: 1,
        feedback_score: 0,
        reasons: ["Hợp khẩu vị"],
      },
    ],
  });
});
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});
function view(state = auth) {
  return (
    <MemoryRouter>
      <AuthContext.Provider value={state}>
        <TrackingProvider send={send}>
          <LocationContext.Provider
            value={{
              location: { latitude: 21, longitude: 105, label: "Trường" },
              locating: false,
              error: "",
              choose: vi.fn(),
              locate: vi.fn(),
              clear: vi.fn(),
            }}
          >
            <StorefrontContext.Provider
              value={{ openAddress: vi.fn(), openCart: vi.fn() }}
            >
              <RecommendationSection onSelectRestaurantId={openRestaurant} />
            </StorefrontContext.Provider>
          </LocationContext.Provider>
        </TrackingProvider>
      </AuthContext.Provider>
    </MemoryRouter>
  );
}
async function revealSection() {
  const observer = instances.find(
    (value) => value.options?.rootMargin === "120px",
  )!;
  act(() => observer.emit(observer.targets[0], 1));
  await screen.findByRole("link", { name: "Phở gợi ý" });
  return instances.find((value) => value.options?.threshold === 0.5)!;
}
const events = () => send.mock.calls.flatMap(([batch]) => batch);

it("chỉ ghi impression khi thẻ đủ hiển thị và tab đang hiện, không nhân đôi khi observer gọi lại", async () => {
  render(view());
  const observer = await revealSection();
  const target = observer.targets[0];
  act(() => observer.emit(target, 0.1));
  await act(async () => {
    await new Promise((resolve) => setTimeout(resolve, 240));
  });
  expect(events().filter((e) => e.event_type === "impression")).toHaveLength(0);
  const visibility = vi
    .spyOn(document, "visibilityState", "get")
    .mockReturnValue("hidden");
  act(() => observer.emit(target, 1));
  visibility.mockReturnValue("visible");
  fireEvent(document, new Event("visibilitychange"));
  act(() => {
    observer.emit(target, 1);
    observer.emit(target, 0.9);
  });
  await act(async () => {
    await new Promise((resolve) => setTimeout(resolve, 240));
  });
  expect(events().filter((e) => e.event_type === "impression")).toHaveLength(1);
  expect(events()[0].event_type).toBe("session_start");
});

it("click và phản hồi luôn xếp sau impression, chỉ báo đã ghi nhận sau biên nhận", async () => {
  let finish!: () => void;
  send.mockImplementation(async (batch) => {
    if (batch.some((e) => e.event_type === "feedback"))
      await new Promise<void>((resolve) => {
        finish = resolve;
      });
    return { accepted: batch.length, duplicates: 0 };
  });
  render(view());
  await revealSection();
  fireEvent.click(screen.getByRole("button", { name: "Xem thực đơn" }));
  const positive = screen.getByRole("button", { name: "Phù hợp" });
  const negative = screen.getByRole("button", { name: "Chưa phù hợp" });
  fireEvent.click(positive);
  expect(positive.getAttribute("aria-pressed")).toBe("true");
  expect(positive.getAttribute("data-selected")).toBe("true");
  expect(negative.getAttribute("aria-pressed")).toBe("false");
  expect(negative.getAttribute("data-selected")).toBe("false");
  expect(screen.getByText("Đã chọn: Phù hợp.")).toBeTruthy();
  expect(
    screen.getByText("Phản hồi đang chờ gửi khi có kết nối."),
  ).toBeTruthy();
  expect(screen.queryByText("Đã ghi nhận phản hồi của bạn.")).toBeNull();
  await act(async () => {
    await new Promise((resolve) => setTimeout(resolve, 240));
  });
  const kinds = events().map((e) => e.event_type);
  expect(kinds.indexOf("impression")).toBeLessThan(kinds.indexOf("click"));
  expect(kinds.indexOf("click")).toBeLessThan(kinds.indexOf("feedback"));
  await act(async () => finish());
  expect(await screen.findByText("Đã ghi nhận phản hồi của bạn.")).toBeTruthy();
  expect(openRestaurant).toHaveBeenCalledWith(3);
  expect(events().filter((e) => e.event_type === "feedback")).toHaveLength(1);
});

it("phân biệt rõ nút Chưa phù hợp khi người dùng chọn phản hồi âm", async () => {
  render(view());
  await revealSection();
  const positive = screen.getByRole("button", { name: "Phù hợp" });
  const negative = screen.getByRole("button", { name: "Chưa phù hợp" });
  fireEvent.click(negative);
  expect(negative.getAttribute("aria-pressed")).toBe("true");
  expect(negative.getAttribute("data-selected")).toBe("true");
  expect(positive.getAttribute("aria-pressed")).toBe("false");
  expect(positive.getAttribute("data-selected")).toBe("false");
  expect(screen.getByText("Đã chọn: Chưa phù hợp.")).toBeTruthy();
  expect(await screen.findByText("Đã ghi nhận phản hồi của bạn.")).toBeTruthy();
});

it("StrictMode không tạo hai session_start; đổi sang vendor không gửi thêm sự kiện", async () => {
  const result = render(<StrictMode>{view()}</StrictMode>);
  await act(async () => {
    await new Promise((resolve) => setTimeout(resolve, 240));
  });
  expect(events().filter((e) => e.event_type === "session_start")).toHaveLength(
    1,
  );
  result.rerender(view({ ...auth, user: { ...auth.user!, role: "vendor" } }));
  await act(async () => {
    await new Promise((resolve) => setTimeout(resolve, 240));
  });
  expect(events().filter((e) => e.event_type === "session_start")).toHaveLength(
    1,
  );
});

it("giỏ chỉ ghi tăng số lượng đã chấp nhận; hủy đổi quán và thao tác lỗi không tạo cart", async () => {
  HTMLDialogElement.prototype.showModal = function () {
    this.open = true;
  };
  HTMLDialogElement.prototype.close = function () {
    this.open = false;
  };
  const queue = new TrackingQueue(
    1,
    "11111111-1111-4111-8111-111111111111",
    send,
  );
  queue.start();
  const product = {
    menu_item_id: 9,
    restaurant_id: 3,
    restaurant_name: "Quán 1",
    name: "Phở",
    price: 35000,
  };
  function CartActions() {
    const cart = useCart();
    return (
      <>
        <button onClick={() => cart.add(product, 1)}>Thêm hợp lệ</button>
        <button onClick={() => cart.add(product, 0)}>Thêm lỗi</button>
        <button onClick={() => cart.setQuantity(9, 2)}>Tăng</button>
        <button onClick={() => cart.setQuantity(9, 1)}>Giảm</button>
        <button
          onClick={() =>
            cart.add({ ...product, menu_item_id: 10, restaurant_id: 4 }, 1)
          }
        >
          Quán khác
        </button>
      </>
    );
  }
  try {
    render(
      <AuthContext.Provider value={auth}>
        <TrackingContext.Provider value={queue}>
          <CartProvider>
            <CartActions />
          </CartProvider>
        </TrackingContext.Provider>
      </AuthContext.Provider>,
    );
    fireEvent.click(screen.getByText("Thêm hợp lệ"));
    fireEvent.click(screen.getByText("Thêm lỗi"));
    fireEvent.click(screen.getByText("Tăng"));
    fireEvent.click(screen.getByText("Giảm"));
    fireEvent.click(screen.getByText("Quán khác"));
    fireEvent.click(screen.getByText("Giữ giỏ hiện tại"));
    await act(async () => queue.flush());
    expect(events().filter((e) => e.event_type === "add_to_cart")).toHaveLength(
      2,
    );
    fireEvent.click(screen.getByText("Quán khác"));
    fireEvent.click(screen.getByText("Đổi quán và thêm món"));
    await act(async () => queue.flush());
    expect(
      events()
        .filter((e) => e.event_type === "add_to_cart")
        .map((e) => e.menu_item_id),
    ).toEqual([9, 9, 10]);
  } finally {
    queue.stop();
  }
});
