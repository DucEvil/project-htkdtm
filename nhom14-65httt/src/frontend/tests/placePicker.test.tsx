import { act, cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, it, vi } from "vitest";
import { parsePlaces } from "../src/api/geocoding";
import LocationPicker from "../src/components/map/LocationPicker";
import { LocationProvider } from "../src/contexts/LocationContext";
import { LOCATION_STORAGE_KEY } from "../src/utils/locationValidation";

const place = {
  properties: {
    name: "Đại học Thủy Lợi",
    street: "Tây Sơn",
    housenumber: "175",
    city: "Hà Nội",
    state: "Hà Nội",
    countrycode: "VN",
  },
  geometry: { type: "Point", coordinates: [105.825, 21.007] },
};
const name = "Đại học Thủy Lợi, 175 Tây Sơn, Hà Nội";
function mount() {
  render(
    <LocationProvider>
      <LocationPicker />
    </LocationProvider>,
  );
  return screen.getByLabelText("Tìm địa chỉ hoặc địa điểm");
}
afterEach(() => {
  cleanup();
  sessionStorage.clear();
  vi.unstubAllGlobals();
});

it("đọc thứ tự kinh độ, vĩ độ và loại điểm trùng, sai định dạng hoặc ngoài Việt Nam", () => {
  expect(
    parsePlaces({
      features: [
        null,
        {},
        place,
        place,
        {
          ...place,
          properties: { name: "Khác", countrycode: "FR" },
          geometry: { type: "Point", coordinates: [2, 48] },
        },
        { ...place, geometry: { type: "Point", coordinates: [20, 120] } },
        { ...place, geometry: { type: "Point", coordinates: [null, 0] } },
      ],
    }),
  ).toEqual([
    { label: name, latitude: 21.007, longitude: 105.825, source: "address" },
  ]);
  expect(() => parsePlaces({})).toThrow();
});

it("chỉ tra khi gửi, không tự chọn kết quả hay gửi thông tin xác thực", async () => {
  const request = vi
    .fn()
    .mockResolvedValue(Response.json({ features: [place] }));
  vi.stubGlobal("fetch", request);
  const input = mount();
  await userEvent.type(input, "Ha Noi");
  expect(request).not.toHaveBeenCalled();
  await userEvent.keyboard("{Enter}");
  const choice = await screen.findByRole("button", { name });
  const [url, options] = request.mock.calls[0];
  expect(url.searchParams.get("countrycode")).toBe("VN");
  expect(url.searchParams.get("q")).toBe("Ha Noi");
  expect(options.credentials).toBe("omit");
  expect(options.headers).toEqual({ Accept: "application/json" });
  expect(screen.queryByText("Xóa vị trí")).toBeNull();
  await userEvent.click(choice);
  expect(screen.getByText("21.00700, 105.82500")).toBeTruthy();
  await userEvent.click(screen.getByText("Xóa vị trí"));
  expect(screen.queryByText(name)).toBeNull();
});

it("hủy yêu cầu cũ khi sửa từ khóa, không hiển thị kết quả trả về muộn", async () => {
  let finish!: (response: Response) => void;
  const request = vi
    .fn()
    .mockReturnValueOnce(
      new Promise<Response>((resolve) => {
        finish = resolve;
      }),
    )
    .mockResolvedValueOnce(Response.json({ features: [] }));
  vi.stubGlobal("fetch", request);
  const input = mount();
  await userEvent.type(input, "Tay Son{Enter}");
  await userEvent.type(input, " Hanoi{Enter}");
  expect(request.mock.calls[0][1].signal.aborted).toBe(true);
  await act(async () => finish(Response.json({ features: [place] })));
  expect(screen.getByText(/Chưa tìm thấy địa điểm/)).toBeTruthy();
  expect(screen.queryByText(name)).toBeNull();
});

it("lỗi dịch vụ giữ từ khóa và cho nhập tọa độ", async () => {
  const request = vi
    .fn()
    .mockResolvedValue(new Response(null, { status: 429 }));
  vi.stubGlobal("fetch", request);
  const input = mount();
  await userEvent.type(input, "Ha{Enter}");
  expect(request).not.toHaveBeenCalled();
  await userEvent.type(input, " Noi{Enter}");
  expect(await screen.findByText(/Chưa tra được địa chỉ/)).toBeTruthy();
  expect(screen.getByDisplayValue("Ha Noi")).toBeTruthy();
  await userEvent.type(screen.getByLabelText("Vĩ độ"), "21");
  await userEvent.type(screen.getByLabelText("Kinh độ"), "105");
  await userEvent.click(screen.getByText("Dùng tọa độ này"));
  expect(screen.getByText("21.00000, 105.00000")).toBeTruthy();
});

it("giữ lại địa chỉ đã chọn sau khi tải lại trang và xóa sạch khi bấm Xóa vị trí", async () => {
  const request = vi
    .fn()
    .mockResolvedValue(Response.json({ features: [place] }));
  vi.stubGlobal("fetch", request);
  const input = mount();
  await userEvent.type(input, "Ha Noi{Enter}");
  await userEvent.click(await screen.findByRole("button", { name }));
  expect(sessionStorage.getItem(LOCATION_STORAGE_KEY)).toContain("21.007");

  // Giả lập tải lại trang bằng cách unmount và mount lại LocationProvider mới.
  cleanup();
  mount();
  expect(screen.getByText(name)).toBeTruthy();
  expect(screen.getByText("21.00700, 105.82500")).toBeTruthy();

  await userEvent.click(screen.getByText("Xóa vị trí"));
  expect(sessionStorage.getItem(LOCATION_STORAGE_KEY)).toBeNull();
  cleanup();
  mount();
  expect(screen.queryByText(name)).toBeNull();
});

it("bỏ qua dữ liệu vị trí lỗi trong sessionStorage", () => {
  sessionStorage.setItem(LOCATION_STORAGE_KEY, "{invalid-json");
  mount();
  expect(screen.queryByText("Xóa vị trí")).toBeNull();
});
