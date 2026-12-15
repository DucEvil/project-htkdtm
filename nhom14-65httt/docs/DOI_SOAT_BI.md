# Đối soát dữ liệu và báo cáo BI ngày 15/12/2026

**PostgreSQL khớp cả 6 chỉ tiêu đối soát.** Dữ liệu trong báo cáo [Power BI ngày 05/12](../src/database/powerbi/Vi_Viet_Dashboard.pbix) cho phép tính lại 8 KPI. Chỉ tiêu thứ 9 cần lịch sử xác nhận đơn từ PostgreSQL. Cả 6 biểu đồ Superset đã tải và phản hồi đúng phạm vi bộ lọc.

## 1. Dữ liệu của nhóm

Kiểm tra PostgreSQL 16.15 ở chế độ chỉ đọc, cùng một giao dịch `REPEATABLE READ`. Cơ sở dữ liệu ở revision `006`, có 16 bảng nghiệp vụ và 8 view BI. Có 17 tài khoản, 15 quán và 116 món trên thực đơn.

| Chỉ tiêu | Nguồn nghiệp vụ | View BI |
|---|---:|---:|
| Dòng món trong đơn | 1 | 1 |
| Lượt gợi ý đã hiển thị | 0 | 0 |
| Phiên | 1 | 1 |
| Đánh giá | 0 | 0 |
| Đơn hợp lệ | 1 | 1 |
| Doanh thu hoàn tất | 0 đ | 0 đ |

Đơn duy nhất là đơn mô phỏng 84.000 đ đang chờ xác nhận. Đơn này được tính vào số đơn hợp lệ nhưng chưa tạo doanh thu. Chưa có yêu cầu gợi ý hoặc sự kiện tương tác. Ở chế độ chỉ dữ liệu thật, doanh thu bằng 0 và 8 KPI còn lại chưa có mẫu số. Khi tính thêm mô phỏng, tỷ lệ hoàn tất chung bằng 0/1.

Trong 14 kiểm tra chất lượng, 12 đạt và 2 có cảnh báo. Một quán đã duyệt chưa có món đang bán. Cả 116 món đang bán đều chưa xác minh nguyên liệu. Cần chủ quán xác nhận trước khi dùng các thông tin này để tư vấn thành phần món. Đợt kiểm tra giữ nguyên dữ liệu nguồn.

## 2. Đối chiếu Power BI trên bộ mẫu 100 đơn

Các số dưới đây **đều là dữ liệu mô phỏng**. Bộ mẫu được tạo lại trên PostgreSQL riêng với 14 quán, 116 món, 30 khách, 300 phiên, 257 yêu cầu gợi ý và 2.162 sự kiện. Sáu cặp số liệu nguồn và BI đều khớp, gồm 139 dòng món, 1.128 lượt hiển thị, 300 phiên, 64 đánh giá, 89 đơn hợp lệ và 10.603.000 đ doanh thu hoàn tất.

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

Từ `src/backend` trong môi trường Python của dự án, lệnh dưới đây tạo cơ sở dữ liệu kiểm thử tạm và kiểm tra 9 KPI ở cả hai chế độ.

```powershell
python -m pytest tests/test_seed_bi_sample.py tests/test_etl.py -q
```

Để dựng lại bộ mẫu PBIX, chỉ chạy các lệnh sau khi kết nối tới **cơ sở dữ liệu thử trống**. Dùng danh mục quán của cùng phiên bản mã nguồn. Lệnh tạo mẫu ghi các tài khoản thử vào cơ sở dữ liệu được cấu hình.

```powershell
python -m alembic upgrade head
python -m scripts.seed_bi_sample --seed 2026 --end-at 2026-12-05T13:42:52+07:00
python -m app.etl.run_etl
python -m app.etl.run_etl --include-simulated
```

Tham số `--end-at` nhận mốc có múi giờ. Tham số `--end-date` chốt lúc 23 giờ Việt Nam hoặc thời điểm chạy nếu sớm hơn. Chỉ chọn một trong hai. Tệp tài khoản trong `.runtime/local/` ghi lại seed và mốc UTC để tái lập. Tệp chứa mật khẩu thử nên cần giữ ngoài Git.
