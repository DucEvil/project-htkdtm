# Hiệu năng API gợi ý món ăn

Ngày 16/12/2026 · Vị Việt · Nhóm 14, lớp 65HTTT

**Phiên bản `content_v2` đạt mục tiêu p95 dưới 2 giây.** Với 10 khách đồng thời, p95 là **881,52 ms**. Cả 100 phản hồi đều hợp lệ và về trong dưới một giây.

## Kết quả

| Chỉ số | Giá trị |
| --- | ---: |
| Phản hồi HTTP 200 có đủ 5 món hợp lệ | 100/100 |
| Yêu cầu lỗi hoặc quá thời gian | 0 |
| Thời gian ngắn nhất | 571,50 ms |
| Trung bình | 780,89 ms |
| Trung vị | 780,82 ms |
| Phân vị 95 (p95) | 881,52 ms |
| Thời gian dài nhất | 901,93 ms |
| Mã yêu cầu khác nhau | 100 |
| Vị trí gợi ý khớp dữ liệu PostgreSQL | 500/500 |

## Cách đo

1. Tạo cơ sở dữ liệu PostgreSQL 16 tạm và chạy Alembic đến `009`. Dùng [bộ dữ liệu mô phỏng của nhóm](../src/database/seed/) gồm 20 quán, 200 món bán và 10 hồ sơ khẩu vị. Các quán mở cả ngày để lặp lại được thử nghiệm. Có 10 món ngừng bán. Sau khi áp dụng bộ lọc vị trí và nguyên liệu cần tránh, mỗi yêu cầu còn từ 79 đến 190 ứng viên.
2. Khởi động FastAPI trên máy cục bộ. Mỗi khách đăng nhập bằng tài khoản riêng, giữ mã phiên riêng và gửi một yêu cầu làm nóng. Loại thời gian chuẩn bị, đăng nhập và 10 yêu cầu làm nóng khỏi kết quả.
3. Gửi 10 đợt tới `POST /api/v1/recommendations/`. Mỗi đợt phát đồng thời 10 yêu cầu, mỗi khách một yêu cầu. Chờ cả đợt hoàn tất rồi mới bắt đầu đợt tiếp theo. Vị trí mô phỏng quanh Đại học Thủy Lợi, bán kính 5 km, mỗi lần lấy 5 món.
4. Đo bằng đồng hồ đơn điệu từ lúc ứng dụng khách bắt đầu gửi đến khi nhận hết nội dung HTTP. Phép đo bao gồm xác thực JWT, truy vấn PostgreSQL, lọc, xếp hạng, giải thích và lưu gợi ý. Không gọi API bản đồ bên ngoài. Không tự gửi lại yêu cầu lỗi.
5. Kiểm tra từng phản hồi dùng `content_v2`, có cá nhân hóa, có 5 món khác nhau và thứ hạng liên tục từ 1 đến 5. Đối chiếu mã yêu cầu, khách, phiên, thứ hạng và món với hai bảng `recommendation_requests` và `recommendation_impressions`. Các hàng này ghi nhận vị trí trả về từ API. Việc khách đã nhìn thấy món trên màn hình cần dữ liệu sự kiện riêng.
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
1,901.9345,776.4952,823.6612,852.5640,799.1860,864.4409,897.1843,864.5116,734.3038,821.8479
2,787.0646,848.3487,753.9986,852.1578,683.0141,831.1398,752.0352,828.5412,677.8107,795.5901
3,824.5325,704.0477,765.1113,796.2034,763.2447,855.6240,844.6693,765.2532,687.2773,811.6893
4,836.1646,780.9197,737.7098,835.2956,671.8482,869.1220,843.7054,780.4488,707.7420,846.6970
5,854.6548,865.9411,734.3400,860.8071,774.9016,874.1839,896.2476,882.7751,743.1088,881.5169
6,747.3816,770.9166,784.8099,851.8639,704.1978,853.5918,844.0330,793.5606,647.2882,848.8532
7,669.7491,769.3564,668.4161,776.1914,668.6361,780.7263,726.3428,753.0715,679.3094,714.2159
8,821.5155,757.2743,783.0843,856.5442,709.0468,850.6897,886.8081,863.3300,712.2235,854.3202
9,761.4919,636.8412,602.2889,748.4360,571.5017,749.7700,682.5245,747.5308,639.3323,746.8637
10,854.4860,772.9743,714.3677,860.5405,694.4786,845.7858,837.6148,803.1137,668.2140,761.6143
```

</details>
