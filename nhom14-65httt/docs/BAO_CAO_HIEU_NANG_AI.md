# Hiệu năng API gợi ý món ăn

Ngày 15/12/2026 · Vị Việt · Nhóm 14, lớp 65HTTT

**Đạt mục tiêu p95 dưới 2 giây.** Trong 100 yêu cầu đo với 10 khách đồng thời, p95 là **972,22 ms**. Cả 100 phản hồi đều hợp lệ và 97 phản hồi về trong dưới một giây.

## Kết quả

| Chỉ số | Giá trị |
| --- | ---: |
| Phản hồi HTTP 200 có đủ 5 món hợp lệ | 100/100 |
| Yêu cầu lỗi hoặc quá thời gian | 0 |
| Thời gian ngắn nhất | 600,16 ms |
| Trung bình | 832,42 ms |
| Trung vị | 855,39 ms |
| Phân vị 95 (p95) | 972,22 ms |
| Thời gian dài nhất | 1.035,04 ms |
| Mã yêu cầu khác nhau | 100 |
| Vị trí gợi ý khớp dữ liệu PostgreSQL | 500/500 |

## Cách đo

1. Tạo cơ sở dữ liệu PostgreSQL 16 tạm và chạy Alembic đến `006`. Dùng [bộ dữ liệu mô phỏng của nhóm](../src/database/seed/) gồm 20 quán, 200 món bán và 10 hồ sơ khẩu vị. Các quán mở cả ngày để lặp lại được thử nghiệm. Có 10 món ngừng bán. Mỗi yêu cầu có 190 ứng viên sau lọc.
2. Khởi động FastAPI trên máy cục bộ. Mỗi khách đăng nhập bằng tài khoản riêng, giữ mã phiên riêng và gửi một yêu cầu làm nóng. Loại thời gian chuẩn bị, đăng nhập và 10 yêu cầu làm nóng khỏi kết quả.
3. Gửi 10 đợt tới `POST /api/v1/recommendations/`. Mỗi đợt phát đồng thời 10 yêu cầu, mỗi khách một yêu cầu. Chờ cả đợt hoàn tất rồi mới bắt đầu đợt tiếp theo. Vị trí mô phỏng quanh Đại học Thủy Lợi, bán kính 5 km, mỗi lần lấy 5 món.
4. Đo bằng đồng hồ đơn điệu từ lúc ứng dụng khách bắt đầu gửi đến khi nhận hết nội dung HTTP. Phép đo bao gồm xác thực JWT, truy vấn PostgreSQL, lọc, xếp hạng, giải thích và lưu gợi ý. Không gọi API bản đồ bên ngoài. Không tự gửi lại yêu cầu lỗi.
5. Kiểm tra từng phản hồi dùng `content_v1`, có cá nhân hóa, có 5 món khác nhau và thứ hạng liên tục từ 1 đến 5. Đối chiếu mã yêu cầu, khách, phiên, thứ hạng và món với hai bảng `recommendation_requests` và `recommendation_impressions`. Các hàng này ghi nhận vị trí trả về từ API. Việc khách đã nhìn thấy món trên màn hình cần dữ liệu sự kiện riêng.
6. Sắp xếp 100 thời gian tăng dần và lấy giá trị thứ 95 làm p95. Chương trình chỉ báo đạt khi p95 nhỏ hơn 2.000 ms, đủ 100 phản hồi hợp lệ với mã yêu cầu khác nhau và khớp đủ 500 vị trí.

## Môi trường và giới hạn

| Thành phần | Cấu hình |
| --- | --- |
| Máy chạy API và công cụ đo | Windows build 26200, Intel Core i5-12450H, 12 luồng logic, RAM khả dụng cho hệ điều hành 15,68 GiB |
| Backend | Python 3.11.18, FastAPI 0.165.0, Uvicorn 0.54.0, 1 tiến trình phục vụ |
| Cơ sở dữ liệu | PostgreSQL 16.15 trong Docker Desktop, máy ảo Docker có 12 CPU logic và 7,59 GiB RAM |
| Công cụ | HTTPX 0.28.1, kết nối HTTP cục bộ, thời gian chờ 15 giây |

Đây là một lần đo trên máy phát triển, với khách đã khai báo khẩu vị và chưa có lịch sử tương tác trước bài thử. Kết quả chỉ áp dụng cho quy mô và cấu hình trên. Cần đo riêng khi triển khai qua Internet, tăng số món hoặc tăng tải kéo dài. [Bài kiểm tra độ khớp với hồ sơ mô phỏng](KE_HOACH_THUC_HIEN.md#3-so-sánh-trên-dữ-liệu-mô-phỏng) được chạy riêng với bài đo tốc độ API.

Đã xác nhận không còn cơ sở dữ liệu thử `viviet_test_*` và đã dọn dự án Docker riêng của lần đo. Xem [cách chạy lại](../src/backend/README.md#kiểm-thử-hiệu-năng-api-gợi-ý) và [tiêu chí trong kế hoạch](KE_HOACH_THUC_HIEN.md#2-tiêu-chí-đánh-giá-dự-kiến).

<details>
<summary>100 thời gian phản hồi gốc theo đợt và khách (ms)</summary>

Dữ liệu CSV dùng dấu chấm thập phân. Các cột khách có thứ tự cố định giữa các đợt.

```csv
dot,khach_01,khach_02,khach_03,khach_04,khach_05,khach_06,khach_07,khach_08,khach_09,khach_10
1,870.0710,942.0623,941.5109,932.4987,860.5975,931.9681,916.2165,942.1160,899.9676,824.4935
2,855.8702,807.8646,818.4186,865.2307,759.8882,856.6461,736.8557,845.9104,740.6936,775.1864
3,773.2368,881.2834,770.3545,641.6095,737.4729,748.9618,656.1816,739.0531,872.4319,867.2578
4,600.1553,656.2240,757.1105,731.1741,706.4076,723.1929,670.6870,744.2845,632.8433,671.5297
5,787.7857,886.1609,891.9858,901.1716,926.6092,898.8814,924.3087,904.9461,881.0674,930.8609
6,646.7092,780.3697,840.3202,730.0153,696.1774,772.0216,805.1902,790.1523,816.2501,797.3139
7,729.4046,1007.2094,1035.0444,917.2428,875.0611,948.2445,963.7776,972.2248,895.0789,978.0914
8,826.2046,768.3382,1033.2357,861.6145,893.5319,998.9601,892.8089,816.4424,890.3298,875.5387
9,719.0992,858.7833,749.7765,856.1395,857.6265,828.2251,856.1089,804.1408,840.3663,820.9069
10,830.9021,904.5939,882.3439,810.5910,879.7294,757.3523,879.1011,872.0079,887.0286,854.9060
```

</details>
