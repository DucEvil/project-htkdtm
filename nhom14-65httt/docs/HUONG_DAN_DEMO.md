# Trình diễn Vị Việt trong 8 phút

**Mục tiêu** là theo dõi cùng một món từ lúc quán đăng bán đến khi khách nhận hàng, chấm sao và nhóm đối chiếu báo cáo. Dùng ba hồ sơ trình duyệt riêng để giữ đồng thời phiên chủ quán, quản trị viên và khách hàng. Các ảnh dưới đây chụp ngày 15/12/2026 trên dữ liệu kiểm thử riêng.

## Chuẩn bị trước buổi trình bày

1. Bật Docker Desktop. Trong thư mục `nhom14-65httt`, làm theo [hướng dẫn Docker và Superset](HUONG_DAN_CAI_DAT.md#docker-và-apache-superset). Kiểm tra bằng `docker compose --profile bi ps -a`. Bốn dịch vụ `db`, `backend`, `frontend`, `superset` cần ở trạng thái `healthy`. Tác vụ `superset-init` cần kết thúc với mã 0.
2. Mở trang ứng dụng theo cổng `FRONTEND_PORT` trong `.env` (mặc định [5173](http://127.0.0.1:5173)). Các đường dẫn bên dưới đều tính từ trang này. Dùng cùng máy chủ và cùng cơ sở dữ liệu cho ba vai trò.
3. Chuẩn bị tài khoản quản trị **Vị Việt** đã cấp trên PostgreSQL. Trang `/register` chỉ cho đăng ký khách hàng và chủ quán. Superset có tài khoản quản trị riêng. Tránh chiếu màn hình mật khẩu.
4. Chọn một trong hai cách mở đầu.

| Dữ liệu sẵn có | Bắt đầu từ đâu |
| --- | --- |
| Có quán đã duyệt, đang nhận đơn và có món đang bán | Đăng nhập bằng tài khoản quản lý đúng quán. Ghi lại tên món, giá và vị trí rồi chuyển tới bước 3. |
| Có tài khoản chủ quán chưa liên kết quán | Tạo quán theo bước 1. Nếu thiếu danh mục, quản trị viên vào `/admin/ingredients` thêm nguyên liệu, sau đó vào `/admin/dishes` tạo món chuẩn. |

Dùng môi trường thực hành riêng để tránh phát sinh đơn trong dữ liệu vận hành. Ví dụ dưới đây dùng **Bếp Tây Sơn**, vĩ độ **21.007**, kinh độ **105.824**, bán kính 5 km. Món chuẩn là **Bún chả**, nguyên liệu thực tế trong bài thử gồm bún và thịt heo. Các tên và số liệu này minh họa cho buổi demo. Khởi động Compose không tự tạo chúng.

## 1. Chủ quán gửi hồ sơ và quản trị viên duyệt quán · 1 phút

- Chủ quán mở `/vendor/profile`, điền tên, địa chỉ, tọa độ và giờ phục vụ. Chọn **Tạo quán và gửi duyệt**. Quán mới ở trạng thái **Chờ duyệt**.
- Quản trị viên vào `/admin/restaurants`, tìm đúng tên, chọn **Duyệt quán** rồi **Xác nhận thao tác**.
- Chỉ ra hai thông tin có thể cùng đúng trên thẻ quán. Quán đã được duyệt nhưng vẫn chưa nhận đơn cho đến khi chủ quán bật tính năng này.

![Thẻ Bếp Tây Sơn sau khi được quản trị viên duyệt](images/demo/duyet-quan.jpg)

## 2. Chủ quán mở bán · 1 phút

Tại hồ sơ quán, chọn **Kiểm tra trạng thái duyệt** hoặc tải lại trang. Đặt giờ phục vụ bao gồm thời điểm trình diễn, bật **Bật nhận đơn khi quán trong giờ phục vụ** rồi **Lưu thay đổi**.

Mở `/vendor/menu` → **Thêm món mới**. Nhập **Bún chả nướng**, giá **40000**, chọn món chuẩn và nguyên liệu thực tế. Xác nhận thông tin nguyên liệu, đánh dấu **Cho phép bán món** rồi chọn **Tạo món**. Ảnh là tùy chọn. Nếu muốn minh họa tải ảnh, [cấu hình Cloudinary](HUONG_DAN_CAI_DAT.md#cấu-hình-ảnh-món-với-cloudinary) trước buổi trình bày.

## 3. Khách đặt món · 2 phút

1. Khách đăng nhập, chọn vị trí trong phạm vi quán và tìm **Bún chả nướng**. Nếu có sẵn nhiều món, có thể khai báo khẩu vị ở `/onboarding/taste`, trở về trang chủ và mở một món từ thẻ gợi ý để minh họa lý do đề xuất.
2. Chọn **Thêm vào giỏ** → **Giỏ hàng** → **Tiếp tục đặt hàng**. Nhập địa chỉ giao và xác nhận tọa độ. Khi cần, nhập thủ công hai tọa độ ở phần chuẩn bị rồi bấm **Dùng tọa độ này**.
3. Xác nhận địa chỉ, kiểm tra tổng tiền và bấm **Đặt đơn COD**. Ghi lại mã đơn trên màn hình **Đã ghi nhận đơn**. Dùng mã này để kiểm tra ở hai bước sau.

## 4. Chủ quán xử lý đơn · 1 phút

Mở `/vendor/orders`, chọn đúng mã đơn rồi lần lượt bấm **Nhận đơn** → **Bắt đầu chuẩn bị** → **Bắt đầu giao hàng** → **Xác nhận hoàn tất**. Mỗi lần chọn **Xác nhận thao tác**, chờ trang đọc lại đơn và kiểm tra trạng thái mới. Khách có thể xem tiến độ ở `/orders`.

![Đơn thứ hai đã hoàn tất, giá tại thời điểm mua và lịch sử xử lý](images/demo/don-hang.jpg)

## 5. Khách đánh giá món · 1 phút

Mở chi tiết đơn đã hoàn tất, chấm từ 1 đến 5 sao, nhập nhận xét rồi bấm **Gửi đánh giá**. Tải lại trang để xem nội dung đã lưu. Mở trang món khi chưa đăng nhập để xem điểm trung bình và nhận xét ẩn danh. Trong lần kiểm thử, cùng một khách đã mua hai lần và chấm 5 sao rồi 4 sao cho hai đơn riêng biệt.

![Trang món công khai hiển thị hai nhận xét và điểm trung bình 4,5 trên 5](images/demo/danh-gia.jpg)

## 6. Đối chiếu doanh thu và đánh giá · 2 phút

Quản trị viên mở `/admin/data-quality`. Đối chiếu với kết quả hai lệnh sau tại thư mục nhóm.

```powershell
docker compose exec backend python -m app.etl.run_etl
docker compose exec backend python -m app.etl.run_etl --include-simulated
```

Mở [Superset](http://127.0.0.1:8088/superset/dashboard/vi-viet/) theo cổng `SUPERSET_PORT`. Chọn mã quán rồi bấm **Apply filters**. Bộ lọc thời gian áp dụng cho hai thẻ giao dịch. Khoảng giá áp dụng cho biểu đồ và bảng thực đơn.

| Phép kiểm tra với dữ liệu trong ảnh | Kết quả mong đợi |
| --- | --- |
| Hai đơn mô phỏng đã hoàn tất, mỗi đơn 40.000 đồng | Nguồn giao dịch và view cùng ghi nhận 80.000 đồng |
| KPI khi bật tính cả mô phỏng | Giá trị đơn trung bình 40.000 đồng, điểm trung bình 4,5/5 |
| Hai thẻ giao dịch thực tế trên Superset | 0 đơn và 0 đồng vì cả hai đơn đều gắn cờ mô phỏng |
| Danh mục trên Superset | 1 quán và 1 món, có tính dữ liệu mô phỏng |

![Dashboard Superset với ba bộ lọc và sáu biểu đồ của Vị Việt](images/demo/superset.jpg)

Số liệu trên áp dụng cho bộ kiểm thử có tài khoản khách gắn cờ `is_simulated`. Đơn mang cờ mô phỏng nếu khách, quán hoặc một món trong đơn mang cờ này. Khi dùng tài khoản tự đăng ký và dữ liệu khác, hãy so sánh chênh lệch trước và sau khi đặt đơn.

## Khi trình diễn gặp vướng mắc

| Hiện tượng | Kiểm tra nhanh |
| --- | --- |
| Khách không thấy món | Kiểm tra quán đã duyệt, bật nhận đơn, còn trong giờ phục vụ, món đang bán và điểm giao nằm trong bán kính. |
| Chủ quán không thấy đơn | Kiểm tra đúng tài khoản liên kết với quán, mã đơn và cổng web. Dữ liệu SQLite cục bộ tách riêng với PostgreSQL trong Docker. |
| Mất phản hồi sau khi đặt | Dùng **Thử lại cùng đơn** để giữ khóa chống trùng. Kiểm tra lịch sử đơn trước khi tạo đơn khác. |
| Chưa thấy phần chấm sao | Kiểm tra người mua và trạng thái **Hoàn tất** rồi cập nhật lại đơn. |
| Số liệu báo cáo khác dự kiến | Xóa bộ lọc, kiểm tra cờ mô phỏng và đối chiếu doanh thu của các đơn đã hoàn tất. |

Kết thúc buổi trình diễn, có thể dừng dịch vụ bằng `docker compose --profile bi stop` để giữ dữ liệu cho lần sau.
