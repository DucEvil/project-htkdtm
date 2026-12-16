# Nguồn dữ liệu và kế hoạch chuẩn bị

> **Người phụ trách:** Nguyễn Mạnh Đức (2351106511) – Nhóm 14, 65HTTT  
> **Dự án:** Vị Việt – Website đặt món trực tuyến tích hợp trí tuệ nhân tạo gợi ý ẩm thực Việt Nam  
> **Học phần:** Hệ thống kinh doanh thông minh (TS. Đỗ Oanh Cường)

Tài liệu này mô tả nguồn dữ liệu và cách chuẩn bị danh mục Vị Việt. Xem [báo cáo đối chiếu ngày 14/12/2026](../src/database/vifoodrec/README.md) để tái lập bước nhập 100 món chuẩn.

---

## 1. Nguồn chính ViFoodRec

- **Repository:** [A New Dataset and Empirical Evaluation for Vietnamese Food Recommendation System](https://github.com/QuocAn55/A-New-Dataset-and-Empirical-Evaluation-for-Vietnamese-Food-Recommendation-System).
- **Bài báo:** [ACL Anthology](https://aclanthology.org/2024.paclic-1.4/).
- **Phiên bản nguồn đã đối chiếu cấu trúc:** commit `126caa3a8b58708a09b2b2e119ff4923b6f06d82`, ngày 11/11/2026.

Bộ nhập chỉ đọc `foods.csv`. Những tệp còn lại là nguồn tham khảo cho nghiên cứu.

| Tệp trong nguồn | Vai trò dự kiến |
| :--- | :--- |
| `Data/Clean Dataset/foods.csv` | Nạp 4.000 công thức cho [gợi ý tự nấu](GOI_Y_TU_NAU.md), chọn 100 mã để tạo món chuẩn cho thực đơn |
| `Data/Clean Dataset/ratings.csv` | Tham khảo thử nghiệm gợi ý; cần kiểm tra cách xử lý/điền thiếu trước khi dùng làm nhãn đánh giá |
| `Data/Raw Dataset/food_dataset_cookyweb.csv` | Đối chiếu dữ liệu món gốc khi cần |
| `Data/Raw Dataset/food_dataset_mnmnweb.csv` | Đối chiếu dữ liệu món gốc khi cần |

Ưu tiên dùng đặc trưng món kết hợp khẩu vị tự khai báo. Không tự coi mọi đánh giá trong tệp đã xử lý là phản hồi người thật độc lập; không dùng đánh giá đã suy diễn làm nhãn kiểm tra mà chưa xác định nguồn gốc. Người dùng trong dataset không phải tài khoản hoặc lịch sử đặt món của khách trên website.

Bản CSV gốc đặt ngoài Git. Tệp [mapping.json](../src/database/vifoodrec/mapping.json) ghi commit, SHA-256, ID công thức và nhãn đã chọn. Kiểm tra điều kiện sử dụng trước khi phân phối lại CSV hoặc ảnh.

---

## 2. Nguồn bổ sung khi cần

[vietnamese_recipe_dataset của PTIT-KLTN](https://github.com/PTIT-KLTN/vietnamese_recipe_dataset) chỉ được xem xét nếu ViFoodRec chưa đủ thông tin cho một chức năng cụ thể, ví dụ chuẩn hóa nguyên liệu hoặc hướng dẫn tự nấu ở giai đoạn mở rộng.

Không hợp nhất hai nguồn ngay từ đầu. Khi bổ sung, lập bảng ánh xạ theo tên, nguyên liệu và cách chế biến; giữ mã gốc của mỗi nguồn, kiểm tra thủ công các trường hợp nghi trùng. Không nối dữ liệu chỉ vì tên món giống nhau.

---

## 3. Nguồn dữ liệu cho các kịch bản kiểm thử

| Nhóm dữ liệu | Nguồn và giới hạn |
| :--- | :--- |
| Hồ sơ quán, tọa độ, giờ mở và phạm vi phục vụ | Quán mô phỏng với các điểm giao mẫu trong, ngoài và trên ranh giới phục vụ |
| Thực đơn, nguyên liệu, giá và trạng thái món | Mỗi mục thực đơn mô phỏng có giá, trạng thái và thành phần riêng. Công thức chuẩn chỉ dùng để tham chiếu |
| Khẩu vị và tương tác | Chương trình tạo hồ sơ khẩu vị. Kịch bản BI tạo các lượt hiển thị, nhấp, thêm giỏ và đặt món |
| Đơn kiểm thử | Dữ liệu mô phỏng có đánh dấu, chỉ kiểm tra nghiệp vụ và đối soát BI |
| Vị trí | Dùng tọa độ mẫu để kiểm tra bán kính tìm kiếm và phạm vi phục vụ. Dashboard chỉ cần thông tin khu vực |

Google Maps hỗ trợ vị trí, hiển thị quán và chỉ đường. Nếu bổ sung tìm địa điểm qua Places API, một quán được tìm thấy chưa trở thành quán nhận đơn trên Vị Việt. Không mặc định dữ liệu bản đồ có thực đơn và nguyên liệu đầy đủ.

Đợt khảo sát web thủ công 30/11/2026 có [15 quán và 59 mục thực đơn quanh Thủy Lợi](../src/database/seed/manual_restaurants_thuy_loi.json), trong đó 48 mục có giá tham khảo. Nguồn theo từng quán nằm trong JSON; [bảng đối chiếu và các giới hạn](../src/database/seed/README.md#5-khảo-sát-thủ-công-quán-quanh-đại-học-thủy-lợi) phân biệt nội dung trang trực tiếp với chỉ mục tìm kiếm. Chưa kiểm chứng Maps trực tiếp, tọa độ, hoạt động tại chỗ, nguyên liệu hoặc quyền dùng ảnh. Theo yêu cầu tiếp theo, bộ thử local lấy tên/địa chỉ của 14 hồ sơ làm tham chiếu rồi tạo tài khoản, tọa độ, giờ và biến thể riêng có cờ mô phỏng và thông báo public; việc đặt/nhận đơn chỉ là thử ứng dụng, không phải mở nhận đơn thực tế cho các quán trong khảo sát.

---

## 4. Quy trình làm sạch dự kiến

1. Tải bản nguồn cố định và lập bản ghi nguồn; giữ nguyên bản gốc để đối chiếu.
2. Kiểm tra cấu trúc cột, mã định danh, kiểu dữ liệu, dữ liệu thiếu và ký tự tiếng Việt; lập từ điển dữ liệu theo tệp thực tế.
3. Tuyển chọn ban đầu khoảng 100 món thuộc phạm vi ẩm thực Việt Nam; đây là mục tiêu của nhóm, không phải số bản ghi của toàn bộ dataset.
4. Chuẩn hóa tên và đơn vị khi có đủ căn cứ; đối chiếu trùng bằng nhiều đặc trưng, giữ các biến thể món khi có khác biệt đáng kể.
5. Chuẩn hóa nguyên liệu và bổ sung nhãn vùng miền (`region`), mức cay (`spiciness_level`), cách chế biến khi kiểm tra được; trường chưa rõ để thiếu, không gán nhãn đoán.
6. Tách `CanonicalDish` là món chuẩn khỏi `MenuItem` là món thực bán tại một quán; ánh xạ món thực đơn về món chuẩn để dùng đặc trưng chung.
7. Kiểm tra trạng thái, tọa độ và thành phần của món trong bộ dữ liệu. Khi hồ sơ yêu cầu tránh nguyên liệu, loại món thiếu thông tin thành phần.
8. Lưu báo cáo chất lượng: số đầu vào/đầu ra, bản ghi trùng/thiếu/loại, lý do và nguồn nhãn bổ sung.
9. Tách dữ liệu phát triển khỏi tập đánh giá; không dùng phản hồi tương lai để tạo hồ sơ hoặc chọn tham số trước đánh giá.

---

### Thành phần món trong môi trường local

[Bộ công thức tham khảo](../src/backend/scripts/hanoi_recipes.py) cung cấp nguyên liệu, cách chế biến, vùng miền và độ cay cho 58 món chuẩn ở 14 quán mô phỏng. Hai cỡ phần cùng dùng một công thức. Khi tạo mới, `seed_hanoi` gắn nguyên liệu cho 116 mục thực đơn và giữ `ingredients_verified=false`. Chạy lại lệnh giữ nguyên các sửa đổi của chủ quán.

Lần cập nhật SQLite local ngày 16/12/2026 giữ nguyên 939 liên kết của 312 món và bổ sung 574 liên kết cho 116 món. Cờ xác nhận được bật trên 428 món để thử bộ lọc theo yêu cầu của nhóm. Đây là thao tác riêng trên bản dữ liệu local. Chủ quán ngoài hệ thống chưa xác nhận các công thức này. Cần kiểm tra lại thành phần trực tiếp nếu có yêu cầu về dị ứng.

## 5. Mục tiêu quy mô theo đề cương & Cờ mô phỏng (`is_simulated`)

| Hạng mục | Mục tiêu dự kiến | Mục đích |
| :--- | :--- | :--- |
| Món chuẩn (`CanonicalDish`) | Khoảng 100 | Làm sạch và thử gợi ý theo nội dung (nguồn ViFoodRec) |
| Hồ sơ quán (`Restaurant`) | 20 | Thử luồng quản lý quán và phạm vi phục vụ (`is_simulated = true`) |
| Mục thực đơn (`MenuItem`) | 200 | Ánh xạ món chuẩn và kiểm tra khả dụng (`is_simulated = true`) |
| Hồ sơ khẩu vị mô phỏng | 30 | So sánh độ khớp của hai cách xếp hạng bằng [bộ kiểm thử gợi ý](KE_HOACH_THUC_HIEN.md#3-so-sánh-trên-dữ-liệu-mô-phỏng) |
| Đơn kiểm thử (`Order`) | 100 | Kiểm thử nghiệp vụ và đối soát BI (`is_simulated = true`) |

**Đã thực hiện (05/12/2026):** `python -m scripts.seed_bi_sample` (hoặc `make seed-bi`) sinh dữ liệu kiểm thử cho ETL/BI trên PostgreSQL và SQLite:
- quán và thực đơn lấy từ bộ local `seed_hanoi` (14 quán, 116 món);
- 30 khách thử `bi.khach01…30@viviet.local`, 26 hồ sơ khẩu vị;
- 300 phiên trong 60 ngày;
- khoảng 250 lần gợi ý (1.270 món được gợi ý, 2 phiên bản thuật toán) và các sự kiện hiển thị, click, thêm giỏ;
- 100 đơn kèm lịch sử trạng thái, khoảng 65 đánh giá.

Mọi bản ghi của bộ giao dịch BI đều có `is_simulated = TRUE`. Kết quả cố định theo `--seed`; `--reset` chỉ xóa namespace `bi.khach*`. Mật khẩu ghi vào `.runtime/local/`, không vào Git. Hành vi click và đặt món sinh theo xác suất giả định nên **không dùng làm kết quả đánh giá mô hình**. Chạy `scripts.load_vifoodrec` riêng để nạp món chuẩn.

> [!IMPORTANT]
> **Quy định cờ mô phỏng:** Mọi bản ghi quán ăn, thực đơn, đơn hàng tạo ra bằng seed script bắt buộc phải đánh dấu `is_simulated = TRUE` để đảm bảo tính minh bạch học thuật, tuyệt đối không bịa đặt đối tác thương mại hoặc doanh thu thực tế.

---

## 6. Cấu trúc thư mục lưu trữ dữ liệu (`src/database/`)

```
src/database/
├── seed/
│   ├── README.md                 # Hướng dẫn nạp và định dạng dữ liệu seed
│   ├── canonical_dishes.json     # 100 món mẫu nội bộ, 11 liên kết đối chiếu với CSV
│   ├── ingredients.json          # Từ điển nguyên liệu và dị nguyên
│   ├── regions_and_labels.json   # Danh mục nhãn vùng miền, mức cay
│   ├── sample_restaurants.json   # 20 quán ăn thử nghiệm (is_simulated = true)
│   ├── sample_menu_items.json    # 200 món bán tại các quán
│   ├── sample_users.json         # Danh sách tài khoản thử nghiệm
│   └── sample_orders.json        # 100 đơn hàng mẫu phục vụ test ETL/BI
└── vifoodrec/
    ├── README.md                 # Quy trình trích xuất từ ViFoodRec
    └── mapping.json              # 100 food_id gốc, nhãn bổ sung và liên kết với mẫu khi có
```
