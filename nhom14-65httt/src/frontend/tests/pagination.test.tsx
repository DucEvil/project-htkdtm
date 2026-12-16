import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, it, vi } from "vitest";
import Pagination from "../src/components/common/Pagination";
import { buildPageTokens } from "../src/utils/pagination";

afterEach(cleanup);

it("rút gọn dãy số trang bằng dấu ba chấm khi có nhiều trang", () => {
  expect(buildPageTokens(1, 5)).toEqual([1, 2, 3, 4, 5]);
  expect(buildPageTokens(1, 36)).toEqual([1, 2, 3, 4, "ellipsis-right", 36]);
  expect(buildPageTokens(5, 36)).toEqual([
    1,
    "ellipsis-left",
    4,
    5,
    6,
    "ellipsis-right",
    36,
  ]);
  expect(buildPageTokens(36, 36)).toEqual([1, "ellipsis-left", 33, 34, 35, 36]);
});

it("chọn trực tiếp số trang, đánh dấu trang hiện tại và hỗ trợ chuyển trang trước/sau", async () => {
  const onChange = vi.fn();
  const user = userEvent.setup();
  render(
    <Pagination
      offset={0}
      limit={12}
      total={428}
      ariaLabel="Phân trang kết quả"
      summary="1–12 / 428"
      onChange={onChange}
    />,
  );

  const page1 = screen.getByRole("button", { name: "Trang 1" });
  expect(page1.getAttribute("aria-current")).toBe("page");
  expect((page1 as HTMLButtonElement).disabled).toBe(true);
  expect(screen.getByText("1–12 / 428")).toBeTruthy();

  await user.click(screen.getByRole("button", { name: "Trang 3" }));
  expect(onChange).toHaveBeenCalledWith(24);

  await user.click(screen.getByRole("button", { name: "Trang 36" }));
  expect(onChange).toHaveBeenCalledWith(35 * 12);

  await user.click(screen.getByRole("button", { name: "Trang sau" }));
  expect(onChange).toHaveBeenCalledWith(12);
});
