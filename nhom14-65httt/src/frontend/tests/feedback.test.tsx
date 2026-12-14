import {
  act,
  cleanup,
  fireEvent,
  render,
  screen,
} from "@testing-library/react";
import { MemoryRouter, useNavigate } from "react-router-dom";
import { afterEach, expect, it, vi } from "vitest";
import { FeedbackProvider } from "../src/components/common/Feedback";
import { useNotify } from "../src/hooks/useNotify";

function Actions() {
  const notify = useNotify();
  const navigate = useNavigate();
  return (
    <>
      <button onClick={() => notify("Đã thêm món vào giỏ.")}>Thêm</button>
      <button onClick={() => notify("Không thể đặt đơn.", "error")}>Lỗi</button>
      <button
        onClick={() => {
          notify("Đã đăng nhập.", "success", "/account");
          navigate("/account");
        }}
      >
        Vào
      </button>
      <button onClick={() => navigate("/")}>Về</button>
    </>
  );
}
function mount() {
  vi.useFakeTimers();
  render(
    <MemoryRouter>
      <FeedbackProvider>
        <Actions />
      </FeedbackProvider>
    </MemoryRouter>,
  );
}
const tick = (time: number) =>
  act(() => {
    vi.advanceTimersByTime(time);
  });
afterEach(() => {
  cleanup();
  vi.useRealTimers();
});
it("thay thông báo cũ, tính lại thời gian khi thêm cùng món và cho phép đóng ngay", () => {
  mount();
  fireEvent.click(screen.getByText("Thêm"));
  tick(3200);
  fireEvent.click(screen.getByText("Thêm"));
  tick(1100);
  expect(screen.getAllByRole("status")).toHaveLength(1);
  fireEvent.click(screen.getByText("Lỗi"));
  expect(screen.queryByRole("status")).toBeNull();
  tick(4300);
  expect(screen.getByRole("alert").textContent).toBe("Không thể đặt đơn.");
  fireEvent.click(screen.getByRole("button", { name: "Đóng thông báo" }));
  expect(screen.queryByRole("alert")).toBeNull();
});
it("không giành tiêu điểm và tạm dừng khi người dùng đang đọc bằng bàn phím", () => {
  mount();
  const trigger = screen.getByText("Thêm");
  trigger.focus();
  fireEvent.click(trigger);
  expect(document.activeElement).toBe(trigger);
  tick(1000);
  const close = screen.getByRole("button", { name: "Đóng thông báo" });
  act(() => close.focus());
  tick(6000);
  expect(screen.getByRole("status")).toBeTruthy();
  act(() => close.blur());
  tick(3000);
  expect(screen.queryByRole("status")).toBeNull();
});
it("giữ thông báo đúng trang đích sau chuyển hướng và xóa khi rời trang", () => {
  mount();
  fireEvent.click(screen.getByText("Vào"));
  expect(screen.getByRole("status").textContent).toBe("Đã đăng nhập.");
  fireEvent.click(screen.getByText("Về"));
  expect(screen.queryByRole("status")).toBeNull();
});
