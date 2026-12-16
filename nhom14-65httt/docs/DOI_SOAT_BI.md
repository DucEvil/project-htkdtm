# Đối soát dữ liệu và báo cáo BI ngày 16/12/2026

**11/11 phép đối soát đạt trên PostgreSQL.** [Dashboard 100 đơn mô phỏng](http://127.0.0.1:8088/superset/dashboard/vi-viet-bi/) hiển thị 9 KPI và 4 biểu đồ chi tiết. Cả 13 truy vấn đều trả HTTP 200 trước và sau khi đổi bộ lọc thời gian. [Bản Power BI ngày 05/12](../src/database/powerbi/Vi_Viet_Dashboard.pbix) cho phép tính lại 8 KPI. Chỉ tiêu thứ 9 cần lịch sử xác nhận đơn từ PostgreSQL.

## 1. Dữ liệu của nhóm

Kiểm tra PostgreSQL 16.15 ở chế độ chỉ đọc, cùng một giao dịch `REPEATABLE READ`. Cơ sở dữ liệu ứng dụng trong Docker ở revision `009`, có 19 bảng nghiệp vụ và 8 view BI. Có 17 tài khoản, 15 quán và 116 món trên thực đơn.

| Chỉ tiêu | Nguồn nghiệp vụ | View BI |
|---|---:|---:|
| Đơn ở mọi trạng thái | 1 | 1 |
| Đơn có trạng thái khớp trên mọi dòng món | 1 | 1 |
| Dòng món trong đơn | 1 | 1 |
| Vị trí gợi ý khớp mã yêu cầu, món, hạng và thời gian | 0 | 0 |
| Lượt hiển thị có nhấp | 0 | 0 |
| Lượt hiển thị có thêm giỏ | 0 | 0 |
| Lượt gợi ý đã hiển thị | 0 | 0 |
| Phiên | 1 | 1 |
| Đánh giá | 0 | 0 |
| Đơn hợp lệ | 1 | 1 |
| Doanh thu hoàn tất | 0 đ | 0 đ |

Đơn duy nhất là đơn mô phỏng 84.000 đ đang chờ xác nhận. Đơn này được tính vào số đơn hợp lệ nhưng chưa tạo doanh thu. Chưa có yêu cầu gợi ý hoặc sự kiện tương tác. Ở chế độ chỉ dữ liệu thật, doanh thu bằng 0 và 8 KPI còn lại chưa có mẫu số. Khi tính thêm mô phỏng, tỷ lệ hoàn tất chung bằng 0/1.

Trong 14 kiểm tra chất lượng, 12 đạt và 2 có cảnh báo. Một quán đã duyệt chưa có món đang bán. Cả 116 món đang bán đều chưa xác minh nguyên liệu. Cần chủ quán xác nhận trước khi dùng các thông tin này để tư vấn thành phần món. Đợt kiểm tra giữ nguyên dữ liệu nguồn.

## 2. Đối chiếu Power BI trên bộ mẫu 100 đơn

Các số dưới đây **đều là dữ liệu mô phỏng**. Bộ mẫu được tạo lại trên PostgreSQL riêng với 14 quán, 116 món, 30 khách, 300 phiên, 257 yêu cầu gợi ý và 2.162 sự kiện. Cả 100 mã đơn đều khớp trạng thái trên mọi dòng món. Có 139 dòng món, 89 đơn hợp lệ, 64 đánh giá và 10.603.000 đ doanh thu hoàn tất. Tất cả 1.285 vị trí gợi ý đều khớp mã yêu cầu, mã món, thứ hạng và thời điểm hiển thị. Có 1.128 lượt đã hiển thị, 276 lượt có nhấp và 162 lượt có thêm giỏ.

Bộ BI có 26 hồ sơ khẩu vị và 4 khách bỏ qua khai báo. Bộ 30 hồ sơ đánh giá mô hình được tạo riêng. Dữ liệu giao dịch BI dùng kịch bản cố định và các nhãn phiên bản lịch sử của bộ Power BI. Không dùng tỷ lệ nhấp mô phỏng để kết luận hiệu quả của `content_v2`.

Trong 14 kiểm tra chất lượng của database mẫu, 13 đạt. Một cảnh báo ghi nhận 116 món chưa có xác nhận thành phần từ quán. Đây là bộ mẫu riêng, độc lập với 428 món trong SQLite của website local.

| KPI | Phép tính trên bộ mẫu | Kết quả | Đối chiếu với PBIX |
|---|---:|---:|---|
| Tỷ lệ nhấp gợi ý | 276 / 1.128 | 24,47% | Khớp |
| Tỷ lệ thêm giỏ từ gợi ý | 162 / 1.128 | 14,36% | Khớp |
| Tỷ lệ phiên có đơn từ gợi ý | 53 / 257 | 20,62% | Khớp |
| Tỷ trọng doanh thu từ gợi ý | 4.621.000 / 10.603.000 | 43,58% | Khớp |
| Tỷ lệ hoàn tất trên đơn đã kết thúc | 84 / (84 + 6 + 5) | 88,42% | Khớp |
| Tỷ lệ hoàn tất chung | 84 / (100 − 5) | 88,42% | Chưa có trong PBIX |
| Doanh thu hoàn tất | Tổng tiền của 84 đơn | 10.603.000 đ | Khớp |
| Giá trị trung bình đơn hoàn tất | 10.603.000 / 84 | 126.226,19 đ | Khớp |
| Điểm đánh giá trung bình | 255 / 64 | 3,98 / 5 | Khớp |

Hai tỷ lệ hoàn tất trùng nhau trên bộ mẫu này. Có 84 đơn hoàn tất, 6 đơn bị từ chối, 5 đơn hủy trước xác nhận và 5 đơn đang xử lý. Tỷ lệ trên đơn đã kết thúc loại 5 đơn đang xử lý. Tỷ lệ chung giữ các đơn đang xử lý và loại 5 đơn hủy trước xác nhận.

Hệ thống trả về 1.285 vị trí gợi ý, trong đó 1.128 vị trí có thời điểm hiển thị. Thẻ cũ `Rows Rec Impression` đếm cả 157 vị trí chưa hiển thị. Có 228 sự kiện thêm giỏ trên toàn hệ thống, còn tử số của KPI chỉ gồm 162 lượt hiển thị có thêm giỏ từ gợi ý.

### Phạm vi kiểm tra Power BI

Đã đọc mô hình và dữ liệu lưu trong PBIX bằng PBIXRay. Tệp có 4 trang, 23 measure và 11 quan hệ giữa các bảng phân tích. Để so sánh dữ liệu, nhóm sắp xếp các dòng của từng bảng fact rồi đối chiếu mã băm trên các cột đã chọn. Các trường đối chiếu gồm khóa định danh, giá trị đơn, trạng thái, cờ tương tác, cờ quy thuộc và điểm đánh giá. Cả 4 tập đều khớp với PostgreSQL. Các mốc thời gian và tên món không nằm trong phép so sánh mã băm.

Máy kiểm tra chưa có Power BI Desktop. Kết quả trên dựa vào dữ liệu lưu và công thức trong tệp. Chưa chạy [truy vấn DAX mới](../src/database/powerbi/kiem_tra_kpi.dax) bằng Desktop hay cập nhật tệp PBIX. Bản lưu thiếu bộ lọc mô phỏng và quy tắc chờ đủ 30 phút cho phiên. Mọi phiên có gợi ý trong bộ mẫu đã qua khoảng chờ khi đối soát. Cần [cập nhật và kiểm tra lại các thẻ](../src/database/powerbi/README.md) trước khi dùng với nguồn có cả giao dịch thật và mô phỏng.

## 3. Dashboard Superset

### Báo cáo 100 đơn

![Dashboard Superset gồm chín KPI, trạng thái, lý do từ chối, hành vi theo khẩu vị và doanh thu theo quán](images/demo/superset-100-don.png)

- Chín thẻ số dùng cùng định nghĩa KPI với ETL. Hai biểu đồ tròn cho biết trạng thái của 100 đơn và nguyên nhân từ chối. Trong 6 đơn bị từ chối, 3 đơn do hết món và 3 đơn do quá tải.
- Bảng khẩu vị đối chiếu lượt hiển thị, nhấp, thêm giỏ và đặt hàng theo vùng miền và mức cay của món. Có 56 dòng món từ gợi ý thuộc 53 đơn. Bảng đếm mã đơn duy nhất trong từng nhóm. Một đơn có thể xuất hiện ở nhiều nhóm nên không cộng các nhóm để tính tổng đơn.
- Bảng theo quán cho biết số đơn, đơn hoàn tất và doanh thu của 14 quán. Bộ lọc thời gian dùng mốc tạo đơn, hiển thị, bắt đầu phiên hoặc đánh giá tùy biểu đồ. Bộ dữ liệu chốt ngày 05/12/2026. Khi chọn tuần từ 09/12 đến trước 16/12, các biểu đồ truy vấn lại và không có giao dịch trong khoảng đó.
- Báo cáo đọc 8 view BI cùng view `sample_rejections` đã phân nhóm lý do. Tài khoản `vv_reader` không có quyền đọc trực tiếp bảng nghiệp vụ. Chạy lại tác vụ vẫn giữ 100 đơn và 13 biểu đồ. Dashboard ứng dụng có 6 biểu đồ riêng.

### Dashboard tổng quan ứng dụng đã kiểm tra ngày 15/12/2026

Kiểm tra qua trình duyệt trên Docker Compose riêng. Bộ mẫu Superset dùng mốc 23 giờ ngày 05/12/2026, khác mốc của PBIX. Tất cả đơn đều là mô phỏng. Cả 6 truy vấn biểu đồ trả HTTP 200.

![Superset hiển thị danh mục mẫu, đơn hợp lệ và doanh thu thực tế bằng 0](images/demo/superset-bi.png)

| Thao tác | Kết quả |
|---|---|
| Mở dashboard | 14 quán, 116 món. Hai thẻ chỉ tính giao dịch thật hiển thị 0 đơn và 0 đ. Cả biểu đồ 5 khoảng giá và bảng 14 quán đều cộng được 116 món. |
| Chọn quán có mã 1 | Cả 6 biểu đồ cập nhật. Danh mục còn 1 quán với 6 món. |
| Lọc thêm khoảng giá | Chỉ biểu đồ khoảng giá và bảng thực đơn cập nhật. Tổ hợp không có món trả về trạng thái trống. |
| Chọn 7 ngày trước | Chỉ hai thẻ đơn hợp lệ và doanh thu thực tế truy vấn lại theo thời gian. |

Đã dọn các dự án Docker, mạng và volume tạm sau kiểm tra. Dữ liệu mô phỏng dùng cho hai báo cáo được giữ tách biệt với cơ sở dữ liệu nhóm.

## 4. Chạy lại

Từ `nhom14-65httt`, thực hiện [thiết lập Docker và Superset](HUONG_DAN_CAI_DAT.md#docker-và-apache-superset) trước. Dùng `make bi-sample` hoặc chạy hai lệnh này sau khi các dịch vụ đã sẵn sàng và image Superset đã được build từ mã mới.

```powershell
docker compose exec -T backend python -m scripts.prepare_bi_sample
docker compose --profile bi run --rm --no-deps superset-init python /app/viviet/bootstrap.py --sample
```

Lệnh đầu tạo database `viviet_bi_sample` trên cùng máy chủ PostgreSQL, chạy migration, sinh dữ liệu với seed 2026 và mốc 05/12/2026 lúc 13 giờ 42 phút 52 giây theo giờ Việt Nam, rồi đối soát. Nếu có database trùng tên thiếu dấu nhận diện của bộ mẫu thì lệnh dừng. Lệnh sau đăng ký kết nối chỉ đọc, các tập dữ liệu và dashboard riêng. Đăng nhập bằng tài khoản Superset `admin` với mật khẩu đã thiết lập. Mở [dashboard](http://127.0.0.1:8088/superset/dashboard/vi-viet-bi/) và chọn `No filter` để xem toàn bộ dữ liệu.

Từ `src/backend` trong môi trường Python của dự án, lệnh dưới đây kiểm tra trên cơ sở dữ liệu tạm, gồm đối chiếu 9 công thức trên thẻ Superset với ETL.

```powershell
python -m pytest tests/test_seed_bi_sample.py tests/test_etl.py tests/test_admin_insights.py -q
```

Để dựng lại bộ mẫu PBIX, chỉ chạy các lệnh sau khi kết nối tới **cơ sở dữ liệu thử trống**. Dùng danh mục quán của cùng phiên bản mã nguồn. Lệnh tạo mẫu ghi các tài khoản thử vào cơ sở dữ liệu được cấu hình.

```powershell
python -m alembic upgrade head
python -m scripts.seed_bi_sample --seed 2026 --end-at 2026-12-05T13:42:52+07:00
python -m app.etl.run_etl
python -m app.etl.run_etl --include-simulated
```

Tham số `--end-at` nhận mốc có múi giờ. Tham số `--end-date` chốt lúc 23 giờ Việt Nam hoặc thời điểm chạy nếu sớm hơn. Chỉ chọn một trong hai. Tệp tài khoản trong `.runtime/local/` ghi lại seed và mốc UTC để tái lập. Tệp chứa mật khẩu thử nên cần giữ ngoài Git.
