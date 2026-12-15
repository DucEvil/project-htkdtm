# Danh mục ViFoodRec cho Vị Việt

> **Người phụ trách** Nguyễn Mạnh Đức (2351106511) – Nhóm 14, 65HTTT

## Nguồn và kết quả đối chiếu ngày 14/12/2026

Dùng [foods.csv ở commit 126caa3](https://github.com/QuocAn55/A-New-Dataset-and-Empirical-Evaluation-for-Vietnamese-Food-Recommendation-System/blob/126caa3a8b58708a09b2b2e119ff4923b6f06d82/Data/Clean%20Dataset/foods.csv) từ bộ dữ liệu được giới thiệu trong [bài báo PACLIC 2024](https://aclanthology.org/2024.paclic-1.4/). Tệp gốc nằm ngoài Git. Lệnh `load_vifoodrec` chọn 100 món chuẩn. Lệnh [load_recipes](../../../docs/GOI_Y_TU_NAU.md) nạp riêng 4.000 công thức kèm hướng dẫn nấu. Cả hai đều bỏ qua ảnh, tài khoản và đánh giá của bộ dữ liệu.

| Chỉ tiêu | Kết quả |
| --- | ---: |
| Số dòng dữ liệu và số `food_id` duy nhất | 4.000 |
| Dòng thiếu mã, tên, nguyên liệu hoặc cách chế biến | 0 |
| Tên riêng biệt sau chuẩn hóa Unicode NFC, khoảng trắng và chữ hoa/thường | 3.843 |
| Nhóm tên có nhiều công thức | 137 |
| Công thức được chọn theo mã | 100 |
| Dòng ngoài danh sách chọn | 3.900 |
| Tên được liên kết thêm với danh mục mẫu của nhóm | 11 |
| Nhãn vùng Bắc / Trung / Nam / chưa xác minh | 17 / 30 / 19 / 34 |

Mã SHA-256 của CSV gốc là `79a8135e108a6ff1b66338737b816aa1021522b44ae902c98b439398194fcadb`. Khi chuyển phiên bản, cần rà soát lại các ID và nhãn trong [mapping.json](mapping.json). Chuyển đổi xuống dòng hoặc lưu lại CSV bằng Excel cũng có thể làm thay đổi mã băm.

## Chạy trên máy cá nhân

Từ thư mục `nhom14-65httt`, sau khi cài phụ thuộc backend và chọn đúng cơ sở dữ liệu phát triển, dùng PowerShell để tải CSV một lần.

```powershell
New-Item -ItemType Directory -Force .runtime/local | Out-Null
curl.exe --fail --location --output .runtime/local/vifoodrec-126caa3-foods.csv "https://raw.githubusercontent.com/QuocAn55/A-New-Dataset-and-Empirical-Evaluation-for-Vietnamese-Food-Recommendation-System/126caa3a8b58708a09b2b2e119ff4923b6f06d82/Data/Clean%20Dataset/foods.csv"
Set-Location src/backend
python -m alembic upgrade head
python -m scripts.load_vifoodrec ../../.runtime/local/vifoodrec-126caa3-foods.csv --dry-run
```

Kiểm tra `new`, `unchanged` và `unknown_region` trước khi nhập. Chạy lại lệnh cuối và bỏ `--dry-run` để ghi. Mỗi lần chạy in báo cáo JSON ra đầu ra chuẩn. Bản xem trước trả `created = 0` và ID trống cho các món dự kiến thêm.

Với Docker Compose, đứng tại thư mục nhóm và dùng đường dẫn **trong container**.

```bash
docker compose cp .runtime/local/vifoodrec-126caa3-foods.csv backend:/tmp/foods.csv
docker compose exec backend python -m scripts.load_vifoodrec /tmp/foods.csv --dry-run
make load-vifoodrec input="/tmp/foods.csv"
```

## Mã nguồn và nguyên tắc chọn món

- `food_id` là số nguyên trong CSV. Mỗi dòng được chọn có `CanonicalDish.source_id` dạng `vifoodrec:<food_id>`. Khóa chính do từng cơ sở dữ liệu cấp. Báo cáo `canonical_ids` nối mã nguồn với khóa chính thật mà không ghi đè tệp ánh xạ.
- `canonical_dish_id` trong tệp ánh xạ chỉ liên kết đến mã `CANON_*` của [danh mục mẫu](../seed/canonical_dishes.json) khi có đối chiếu. Các mã `VFR_*` cũ là bí danh nội bộ nay lưu ở `catalog_alias`. 89 công thức còn lại có liên kết mẫu trống nhưng đều có mã gốc.
- Mỗi tên chuẩn hóa chỉ được chọn một công thức. Trong 11 tên khớp danh mục mẫu, ba tên có nhiều công thức. Mã 639 chọn phiên bản dùng cá lóc, 1444 chọn bản có tôm đồng và khoai lang, 3009 chọn bản có ghi rõ cá lóc, tôm và bún tươi. Các biến thể cùng tên không tự động gộp nguyên liệu.
- `method` và `ingredients` là các từ khóa đã chọn, được kiểm tra trong hai cột `cooking_method` và `ingredients` của đúng dòng. Đây là một công đoạn và một số nguyên liệu tiêu biểu cho gợi ý. Không dùng chúng để xác nhận thành phần tại quán hay kết luận về dị ứng.
- Vùng miền lấy từ thông tin địa danh trong tên hoặc danh mục mẫu đã đối chiếu. Giá trị trống được lưu là “Chưa xác minh” và AI không kích hoạt chiều vùng nào. Nhãn bữa ăn và mức cay của 11 liên kết lấy từ danh mục mẫu.
- Với các dòng còn lại, mức cay là quy ước tham khảo do dự án bổ sung. Mức 0 khi danh sách nguyên liệu không nêu ớt, tiêu hoặc sa tế, mức 1 khi có tiêu hoặc ớt thông thường, mức 2 khi có sa tế, ớt hiểm hoặc ớt bột. Mã 1397 có lượng ớt hiểm nổi bật nên gán mức 3. Mức này có thể khác khẩu vị thực tế, nhất là khi gia vị chỉ dùng kèm.

## Khi nhập lại

Chỉ tạo `CanonicalDish` từ công thức được chọn với `is_simulated = false`. Mã không đổi và dữ liệu giống nhau sẽ được giữ nguyên. Nếu trùng tên khác nguồn, đã chỉnh sửa thủ công, trùng ID, thiếu dòng hoặc nhãn không khớp, lệnh dừng và trả mã lỗi 1. Mọi thay đổi trong lần nhập lỗi đều được hoàn tác.

Chủ quán chọn món chuẩn khi tạo hoặc sửa món bán. Lệnh không đổi thực đơn, giá, trạng thái bán, nguyên liệu thực tế, đơn hay sự kiện. Kiểm thử độc lập với dữ liệu bên ngoài bằng `python -m pytest tests/test_load_vifoodrec.py -q` từ thư mục backend.
