# Checklist hồ sơ và bàn giao

Đối chiếu với [README của học phần](https://github.com/oanhcuongdo/project-htkdtm/blob/main/README.md). Việc có thư mục hoặc tài liệu khung không đồng nghĩa đã triển khai xong ứng dụng hoặc hoàn thành mọi yêu cầu nghiệm thu.

## 1. Hồ sơ ở giai đoạn đề cương

- [x] Thư mục nhóm `nhom14-65httt/` và nhánh làm việc cùng tên.
- [x] Đề cương nằm tại `docs/De_cuong_Vi_Viet.docx`.
- [x] Có `danhsachnhom.md` trực tiếp trong thư mục nhóm, theo các mục của mẫu.
- [x] [Danh sách nhóm](../danhsachnhom.md) đã ghi đủ 4 mã sinh viên, mỗi mã 10 chữ số.
- [ ] Xác nhận lớp sinh hoạt từng người, mã lớp học phần, nhóm trưởng, email, phân công và tỷ lệ đóng góp.
- [x] Có README của nhóm và tài liệu nguồn dữ liệu, kế hoạch thực hiện.
- [x] Có vị trí `src/backend/`, `src/frontend/`, `src/database/` với README định hướng.

## 2. Nội dung đề cương TH4 cần nhóm rà soát

- [ ] Mục 1 xác định vấn đề, đối tượng, phạm vi, mục tiêu và câu hỏi nghiên cứu.
- [ ] Mục 2 có nguyên nhân, hậu quả, yếu tố ảnh hưởng và cách kiểm chứng.
- [ ] Mục 3 đánh giá các giải pháp, ưu điểm, hạn chế và cơ sở lựa chọn.
- [ ] Mục 4–6 nêu giải pháp, nghiệp vụ, dữ liệu, cơ chế AI và BI với luận cứ phù hợp.
- [ ] Mục 7–8 có cách đo, ngưỡng mục tiêu, mốc thời gian và sản phẩm bàn giao.

Các ô trên để nhóm xác nhận sau khi duyệt bản Word; không phải kết luận rằng nội dung tương ứng đang thiếu.

## 3. Các mục hoàn thiện khi có mã nguồn

- [x] Đã chạy giao diện, API, PostgreSQL 16 và Superset bằng Docker Compose trong môi trường kiểm thử tách riêng.
- [x] Có [hướng dẫn cài đặt](HUONG_DAN_CAI_DAT.md), [cấu hình mẫu](../.env.example) và hướng dẫn phụ thuộc trong [README](../README.md).
- [x] Đã chạy Alembic đến `008`, kiểm tra 19 bảng nghiệp vụ, 8 view BI và dữ liệu thử. Có [mô tả nguồn dữ liệu](NGUON_DU_LIEU.md).
- [x] [Gợi ý món theo nguyên liệu sẵn có](GOI_Y_TU_NAU.md) đã chạy với 4.000 công thức trên SQLite và PostgreSQL.
- [x] [Nhận diện ảnh và phân tích mô tả](GOI_Y_TU_NAU.md#trợ-lý-gemini) đã kiểm tra với Gemini. Khóa nằm ở backend, có giới hạn theo tài khoản và cách nhập thủ công khi hết lượt.
- [x] Có mô hình gợi ý, phương án đối chứng và [quy tắc so sánh trên dữ liệu mô phỏng](KE_HOACH_THUC_HIEN.md#3-so-sánh-trên-dữ-liệu-mô-phỏng).
- [x] Đã chạy `python -m scripts.benchmark_recommendation` với 30 hồ sơ khẩu vị mô phỏng, 20 quán và 200 món bán.
- [ ] Tổng hợp kết quả so sánh với đối chứng, các trường hợp thiếu món và giới hạn của bộ mô phỏng vào báo cáo cuối kỳ.
- [x] Có [ghi sự kiện](EVENT_CATALOG.md), dashboard Superset và [kết quả đối soát trên PostgreSQL](DOI_SOAT_BI.md).
- [ ] [Cập nhật báo cáo Power BI](../src/database/powerbi/README.md) và xác nhận 9 thẻ KPI trên Desktop ở cả hai chế độ dữ liệu.
- [x] Có [kiến trúc](KIEN_TRUC.md), [kết quả và giới hạn kiểm thử](TIEN_DO_TRIEN_KHAI.md), hướng dẫn cài đặt và [demo ba vai trò](HUONG_DAN_DEMO.md).

## 4. Kiểm tra thay đổi trước commit và PR

- [ ] Thay đổi chỉ nằm trong `nhom14-65httt/`; không sửa README, `.gitignore`, mẫu của kho hoặc thư mục nhóm khác.
- [ ] Không đưa `.env`, khóa API, thư viện cài đặt, tệp biên dịch hoặc tệp nén lớn vào commit.
- [ ] Kiểm tra `git status` và phần thay đổi đã stage; chỉ dùng `git add nhom14-65httt/`.
- [ ] Push lên `origin/nhom14-65httt`.
- [ ] Khi nộp PR, kiểm tra base là `oanhcuongdo/project-htkdtm:main`, head là `DucEvil/project-htkdtm:nhom14-65httt` và mọi đường dẫn thay đổi thuộc thư mục nhóm.
- [ ] Chờ giảng viên kiểm duyệt theo quy định; nhóm không tự bỏ qua yêu cầu review để gộp vào nhánh chung.

