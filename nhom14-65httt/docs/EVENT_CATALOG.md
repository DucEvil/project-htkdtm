# Danh mục sự kiện tương tác Vị Việt

Client chỉ theo dõi tài khoản `customer` đã xác thực. Backend xác định người dùng và cờ mô phỏng từ DB, kiểm tra quyền sở hữu request/phiên và ngữ cảnh món. Payload chi tiết, mã lỗi và giới hạn xem [API contract](API_CONTRACT.md#ghi-nhận-sự-kiện-tương-tác--f108).

| Sự kiện | Thời điểm tạo | Tham chiếu |
| :--- | :--- | :--- |
| `session_start` | Khởi tạo tracking của customer trong tab | `session_id` dùng chung với gợi ý và checkout |
| `impression` | Ít nhất 50% thẻ gợi ý nằm trong khung nhìn, tab đang hiện | `request_id`, `menu_item_id`; một lần cho mỗi cặp |
| `click` | Mở chi tiết món hoặc bấm xem thực đơn từ thẻ gợi ý | Cùng request/món; xếp sau impression |
| `add_to_cart` | Giỏ chấp nhận thêm món, tăng số phần hoặc xác nhận đổi quán | Món được tăng số phần; đính kèm request nếu có click cùng món trong 30 phút |
| `feedback` | Chọn **Phù hợp** (1) hoặc **Chưa phù hợp** (0) | Một lựa chọn cho mỗi request/món; xếp sau impression |
| `session_end` | Sự kiện `pagehide` của tab đang đăng nhập customer | Gửi bằng fetch có JWT và `keepalive`, đồng thời lưu vào hàng đợi |

Không tạo sự kiện thêm giỏ khi mới mở hộp thoại đổi quán, hủy đổi quán, giảm/xóa món, giá không khớp hoặc thao tác bị từ chối. Click ở một món không được gán cho món khác. Click hoặc feedback từ tương tác trực tiếp bảo đảm có impression trước nó trong hàng đợi; việc tải trước danh sách chưa được tính là hiển thị. Đổi tài khoản hoặc vị trí không sử dụng danh sách gợi ý cũ để tạo sự kiện mới.

## Gửi lại và lưu tạm

`event_id` là UUID v4 được cấp một lần lúc phát sinh hành động; retry giữ nguyên ID, payload và `occurred_at`. Mỗi batch tối đa 25 sự kiện, chỉ một request đang gửi. Khi nhận được `accepted + duplicates` khớp số sự kiện mới bỏ batch khỏi hàng đợi. Lỗi mạng, 429, lỗi server hoặc biên nhận không hợp lệ được gửi lại theo khoảng chờ tăng dần 1–30 giây; sự kiện `online` thử gửi ngay.

Hàng đợi nằm trong `sessionStorage`, khóa theo tài khoản và `session_id`, giới hạn 300 sự kiện, 1.000 biên nhận chống trùng và 100 tham chiếu click. Sự kiện quá 23 giờ bị loại để không vượt cửa sổ tiếp nhận 24 giờ của backend. Batch lỗi 400/404/409/413/422 được tách từng sự kiện để loại bản ghi hỏng và tiếp tục phần hợp lệ. 401/403 dừng gửi. Đăng xuất/đổi phiên xác thực xóa hàng đợi cũ và hủy request; dữ liệu của tài khoản cũ không được gửi bằng token tài khoản mới.

Không lưu token, email, tên, địa chỉ hoặc tọa độ trong journal tracking. Khi storage bị chặn, dùng bộ nhớ; mã phiên vẫn nhất quán giữa các lần gọi trong trang hiện tại. Khi queue đầy hoặc bị dừng, phản hồi không giả thông báo thành công. UI chỉ báo **Đã ghi nhận phản hồi** sau biên nhận từ server; trong lúc mất mạng hiển thị đang chờ gửi.

`session_end` là best effort: trình duyệt đóng đột ngột có thể không gửi được. Queue được lưu để tiếp tục sau reload trong cùng tab nếu storage còn tồn tại; không bảo đảm phục hồi sau khi đóng tab/xóa storage. Luồng này chỉ tạo sự kiện cho customer đã xác thực. Cờ `is_simulated` chỉ do server tính; không dùng các sự kiện từ bộ mô phỏng làm kết quả người dùng thật.

## Phạm vi đã kiểm chứng

- Unit: retry/biên nhận/UUID, thứ tự, giới hạn phiên, tách bản ghi lỗi, thời hạn click, storage lỗi và pagehide.
- UI: observer, tab ẩn, StrictMode, phản hồi chờ xác nhận, thao tác giỏ đã được chấp nhận/hủy.
- Playwright với API được kiểm soát: giao diện 360px, món ngoài khung nhìn, mất phản hồi và dedup, phản hồi bàn phím, click → thêm giỏ và session_start/end; khách chưa đăng nhập không gửi tracking.

Chưa chứng minh luồng trình duyệt → PostgreSQL/BI thật trong đợt frontend này. Quy thuộc ETL/KPI và đối soát sẽ kiểm tra ở đợt tiếp theo.
