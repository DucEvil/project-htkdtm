# Hôm nay nấu gì?

Từ trang chủ Vị Việt, chọn **Hôm nay nấu gì?** hoặc mở `/recipes`. Khách có thể tìm công thức trước khi đăng nhập và trước khi chọn vị trí.

1. Nhập `tôm, trứng, cà chua, thịt heo, đậu phụ` hoặc bấm từng nguyên liệu có sẵn.
2. Chọn thời gian nấu tối đa nếu cần rồi bấm **Gợi ý món ăn** hoặc nhấn Enter.
3. Mở **Xem công thức** để xem nguyên liệu đã khớp, nguyên liệu cần thêm, định lượng, khẩu phần và cách nấu.
4. Nếu khách đã chọn vị trí, ứng dụng tìm tối đa 3 món theo tên công thức trong phạm vi 5 km. **Tìm quán bán món này** mở trang tìm kiếm với từ khóa điền sẵn để khách đổi tên món hoặc bán kính. Kết quả phụ thuộc vào thực đơn của các quán tham gia.

![Gợi ý theo năm nguyên liệu, từ món trứng đủ hai loại đến món đậu hũ cần thêm nấm mèo](images/demo/hom-nay-nau-gi.png)

Trong lần chạy trên, món trứng chiên cà chua khớp 2/2 loại. Món đậu hũ nhồi thịt sốt cà chua khớp 3/4 loại và cần thêm nấm mèo. Món tôm chiên cốm khớp 3/6 loại.

Để thử luồng tìm quán với dữ liệu của nhóm, chọn vị trí gần Đại học Thủy Lợi (vĩ độ `21.008`, kinh độ `105.825`), nhập `cơm, thịt bò, trứng, tỏi` và mở **Cơm Rang Dưa Bò**. Ngày 15/12/2026, bản sao dữ liệu của nhóm trả về hai kết quả trong 5 km. Đây là thực đơn thử nghiệm, chưa được quán xác nhận.

## Nguồn và cách nạp dữ liệu

Dùng tệp `foods.csv` của [ViFoodRec, bản 126caa3](../src/database/vifoodrec/README.md). Tải tệp theo phần **Chạy trên máy cá nhân** trong liên kết đó. Giữ nguyên nội dung tệp tại `.runtime/local/vifoodrec-126caa3-foods.csv` ngoài Git. Chọn đúng cơ sở dữ liệu trước khi chạy.

- `scripts.load_recipes` nhập 4.000 công thức vào `cooking_recipes`. Có thể có nhiều công thức cùng tên.
- `scripts.load_vifoodrec` nhập 100 món chuẩn để quán liên kết với thực đơn. Hai lệnh độc lập. Việc nạp công thức không tạo quán, món bán, tài khoản, đơn hoặc đánh giá.

### Chạy trên máy cá nhân

Từ thư mục `nhom14-65httt` với môi trường Python của backend đã kích hoạt, chạy các lệnh sau.

```powershell
Set-Location src/backend
python -m alembic upgrade head
python -m scripts.load_recipes ../../.runtime/local/vifoodrec-126caa3-foods.csv --dry-run
python -m scripts.load_recipes ../../.runtime/local/vifoodrec-126caa3-foods.csv
```

### Chạy với Docker Compose

Từ thư mục nhóm khi dịch vụ backend và PostgreSQL đang chạy theo [hướng dẫn cài đặt](HUONG_DAN_CAI_DAT.md), dùng đường dẫn trong container.

```sh
docker compose exec -T backend python -m alembic upgrade head
docker compose cp .runtime/local/vifoodrec-126caa3-foods.csv backend:/tmp/foods.csv
docker compose exec -T backend python -m scripts.load_recipes /tmp/foods.csv --dry-run
docker compose exec -T backend python -m scripts.load_recipes /tmp/foods.csv
```

Migration `007` tạo hai bảng trống. [Bộ nhập](../src/backend/scripts/load_recipes.py) kiểm tra SHA-256 theo `mapping.json`, kiểm tra các trường bắt buộc và chỉ thêm mã `food_id` chưa có. `--dry-run` luôn trả `created = 0`. Sau lần nạp đầy đủ, chạy lại sẽ thấy `recipes = 4000`, `existing = 4000`, `new = 0`. Nếu kết quả trên web báo thư viện trống, kiểm tra backend và lệnh nhập có đang dùng chung cơ sở dữ liệu hay không.

## Xếp hạng và giới hạn

[Thuật toán](../src/backend/app/recipes/service.py) lọc theo thời gian nấu, ưu tiên khớp tên chính xác rồi xét một số tên gọi tương đương và nhóm nguyên liệu. Ví dụ, đậu hũ tương đương đậu phụ. Khi khách nhập trứng, hệ thống có thể ghép với trứng gà. Một tên chỉ được dùng một lần trong mỗi công thức. Nên nhập có dấu để giảm nhầm lẫn.

Với `m` loại khớp, `r` loại được liệt kê trong công thức và `p` loại khách có sau chuẩn hóa, hệ thống tính các chỉ số sau.

| Chỉ số | Công thức | Ý nghĩa |
| --- | --- | --- |
| Độ phủ | `m / r` | Tỷ lệ hiển thị trên thẻ món |
| Jaccard | `m / (p + r - m)` | Tỷ lệ giao trên hợp giữa hai danh sách |
| Điểm xếp hạng | `0,6 × độ phủ + 0,4 × Jaccard` | Ưu tiên món ít thiếu nguyên liệu, đồng thời xét mức tận dụng nguyên liệu đang có |

Bỏ món không khớp loại nào. Khi bằng điểm, ưu tiên nhiều loại khớp hơn, thời gian ngắn hơn rồi mã nhỏ hơn. Chỉ giữ biến thể tốt nhất của mỗi tên và trả tối đa 9 món. Trọng số là lựa chọn ban đầu của dự án, chưa được tối ưu qua khảo sát.

**Khớp 100%** chỉ cho biết mọi loại trong danh sách đã khớp tên. Dữ liệu có thể thiếu gia vị, có nguyên liệu chỉ nhắc trong cách chế biến hoặc có đơn vị chưa chính xác. Ứng dụng chưa so sánh số lượng đang có, chưa xét hồ sơ nguyên liệu cần tránh. Cần đọc các bước và kiểm tra thành phần trước khi nấu. Ảnh minh họa do AI tạo theo nhóm món và có thể lặp lại. Tên công thức không xác nhận thành phần của món tại quán.

## Thống kê và kiểm tra

Quản trị viên mở `/admin/data-quality` để xem số công thức và các lượt tìm trong 30 ngày gần nhất theo giờ Việt Nam. [API](API_CONTRACT.md#gợi-ý-món-tự-nấu) đếm từng lượt tìm hợp lệ, kể cả lượt thử. Một lượt có thể trả nhiều món nhưng chỉ tính một lần cho mỗi chỉ số. Bảng `recipe_search_daily` lưu số đếm theo ngày, không lưu nội dung tìm, vị trí hoặc tài khoản. Các chỉ số này độc lập với phễu đặt món và 8 view BI hiện tại.

- [Kiểm thử backend](../src/backend/tests/test_recipes.py) kiểm tra bộ nhập, tên đồng nghĩa, xếp hạng, giới hạn, vai trò và thống kê.
- [Kiểm thử trình duyệt](../src/frontend/e2e/recipes.spec.ts) kiểm tra nhập liệu trên màn hình 360 px, thử lại khi lỗi, kết quả rỗng, hộp thoại và liên kết đến món bán. Các ca tự động dùng phản hồi API kiểm soát để tái lập được kết quả.
