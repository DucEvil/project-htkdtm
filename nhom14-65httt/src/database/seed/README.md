# Dữ liệu Seed & Chuẩn hóa Danh mục Ẩm thực – Vị Việt

> **Người phụ trách:** Nguyễn Mạnh Đức (2351106511) – Nhóm 14, 65HTTT  
> **Thư mục:** `src/database/seed/`

---

## 1. Mục đích của thư mục seed

**Bộ local hiện tại:** 14 tài khoản chủ quán, 14 quán, 58 món chuẩn nội bộ và 116 món bán. Tên/địa chỉ lấy đúng cặp trong khảo sát; bỏ hồ sơ có địa chỉ mâu thuẫn. Tài khoản, tọa độ, giờ mở cả ngày, giá thay thế khi thiếu và biến thể phần lớn là dữ liệu thử nghiệm (`is_simulated=true`), chưa do quán thực tế xác nhận. Bộ cũ 20 quán `[Demo]`/200 món đã được xóa theo yêu cầu người dùng. Bộ 100 món chuẩn ViFoodRec và bộ giao dịch BI có lệnh nạp riêng.

Thư mục này chứa toàn bộ dữ liệu khởi tạo ban đầu (seed data) phục vụ cho:
1. **Danh mục món chuẩn**. Tệp mẫu của nhóm lưu 100 món theo mã `CANON_*`. Bộ nhập [ViFoodRec](../vifoodrec/README.md) chọn riêng 100 công thức có `food_id` thật và đối chiếu được 11 liên kết với tệp mẫu.
2. **Kế hoạch dữ liệu kiểm thử:** 30 người dùng thử nghiệm và 100 đơn hàng mẫu để kiểm thử luồng giao dịch, đối soát ETL và Power BI; chưa tạo trong bộ demo. Quán/thực đơn hiện nạp trực tiếp từ dữ liệu Python, chưa có các file sample JSON trong bảng dưới.

---

## 2. Quy định cờ mô phỏng (`is_simulated`)

Theo yêu cầu nghiêm ngặt trong đề cương và đạo đức học thuật:
- Mọi dữ liệu quán ăn, món bán của quán và đơn hàng sinh ra bởi script seed **bắt buộc** phải gán:
  ```json
  "is_simulated": true
  ```
- Dữ liệu `CanonicalDish` và từ điển nhãn/nguyên liệu không mang tính giao dịch nên dùng làm siêu dữ liệu (metadata) phân loại chung.

---

## 3. Danh sách các file trong thư mục

| Tên file | Mô tả | Trạng thái |
|:---|:---|:---:|
| `regions_and_labels.json` | Danh mục chuẩn vùng miền (Bắc, Trung, Nam), mức cay (0-3), chế độ ăn | Đã tạo |
| `ingredients.json` | Từ điển nguyên liệu chuẩn hóa và danh mục dị nguyên cần tránh | Đã tạo |
| `canonical_dishes.json` | 100 mẫu do nhóm biên soạn. `catalog_alias` là bí danh nội bộ | Có sẵn |
| `sample_restaurants.json` | 20 quán ăn mô phỏng khu vực quanh trường ĐH Thủy Lợi | Đang chuẩn bị |
| `sample_menu_items.json` | 200 mục món ăn thực tế bán tại 20 quán ăn | Đang chuẩn bị |
| `sample_users.json` | 30 hồ sơ người dùng thử nghiệm khai báo khẩu vị | Thay bằng `scripts/seed_bi_sample.py` (sinh trực tiếp vào DB) |
| `sample_orders.json` | 100 đơn hàng kiểm thử luồng trạng thái và ETL | Thay bằng `scripts/seed_bi_sample.py` (sinh trực tiếp vào DB) |

---

## 4. Cách nạp dữ liệu vào cơ sở dữ liệu

Sau khi cấu hình DATABASE_URL đúng cơ sở dữ liệu phát triển và chạy migration, từ `src/backend/`:
```bash
python -m scripts.seed
```
CLI mặc định chuyển sang `scripts.seed_hanoi.run`, đọc tên/địa chỉ/món từ `manual_restaurants_thuy_loi.json`. Một quán có địa chỉ null được bỏ qua. Mỗi món có bản cơ sở và biến thể phần lớn tự tạo (+15.000 VNĐ); giá thiếu dùng 60.000 VNĐ để thử. Không khai báo nguyên liệu thực tế và không tự xác nhận nguyên liệu. Tọa độ mô phỏng quanh tâm tìm kiếm, chưa dùng để chỉ đường thật. Quán/món có thông báo thử nghiệm trên giao diện; việc nhận đơn chỉ phục vụ thử local.

Chạy tuần tự trong một transaction; chạy lại giữ nguyên tài khoản, mật khẩu, ảnh, giá và món đã sửa. Không tạo đơn/admin mới. Va chạm namespace tài khoản với người dùng thật sẽ rollback. Mật khẩu ngẫu nhiên riêng từng tài khoản, lưu trong báo cáo có timestamp tại `.runtime/local/hanoi-accounts-*.json`; không đưa mật khẩu vào Git.

Tìm kiếm tại **vĩ độ 21.0100, kinh độ 105.8255**, bán kính **5 km**. Tên không còn tiền tố `[Demo]` nhưng có thông báo thử nghiệm; không coi tài khoản do script tạo là chủ sở hữu thật của thương hiệu/quán.

Tài khoản: `hanoi.vendor001@viviet.local` đến `hanoi.vendor015@viviet.local`, bỏ số 013 vì địa chỉ mâu thuẫn. Xem tệp credential local của lần tạo đầu; lượt chạy lại không reset mật khẩu và báo cáo mới không chứa lại mật khẩu cũ. Script này chỉ chạy trên SQLite local. Không dùng cho môi trường thật.

Để thay bộ cũ theo yêu cầu xóa rõ ràng của người dùng, đã chạy một lần:

```bash
python -m scripts.seed_hanoi --replace-legacy
```

Lệnh tạo bản sao SQLite trước khi xóa. Xóa quán `[Demo]` cũ, các món, đơn thuộc quán đó (kể cả đơn do tài khoản khách thật tạo để thử), lịch sử/review/tracking liên quan và vendor namespace `demo.vendor...`; giữ admin và người dùng/quán ngoài bộ cũ. FK còn tham chiếu ngoài phạm vi sẽ chặn và rollback. ID mới cao hơn mức trước xóa để token/giỏ cũ không trỏ sang chủ quán hoặc món mới. Helper `seed_demo`/`demo_data` cũ chỉ giữ cho kiểm thử hồi quy, CLI không gọi lại.

Món mới của bộ local dùng ảnh minh họa AI theo nhóm cơm/bún/ăn vặt/chả cá/lẩu/món Hàn/nước ép/bánh tráng, đóng gói tại `src/frontend/public/images/dishes/`. Metadata nguồn nằm trong `illustrations.json`; giao diện hiện nhãn **Ảnh minh họa · AI**, không nhận là ảnh thực tế từ quán. Các ảnh chỉ minh họa nhóm món, không xác nhận thành phần hay khẩu phần thực tế. Chủ quán vẫn có thể thay bằng URL HTTPS của mình.

Để bổ sung ảnh vào món local đã tạo nhưng còn thiếu, chạy `python -m scripts.assign_menu_images` trong `src/backend/`. Lệnh sao lưu SQLite rồi chỉ cập nhật món mô phỏng thuộc namespace `local:hanoi:v1:` đang có image_url null/rỗng; giữ ảnh đã thêm và bản ghi ngoài bộ local. Chạy lại không tạo món/tài khoản hoặc ghi đè ảnh. Chưa tạo dữ liệu khẩu vị, đơn, review, sự kiện hay kết quả đánh giá AI; không sử dụng bộ này làm kết quả đánh giá thực tế.

Đã bỏ ảnh thử lấy từ web, file ảnh/metadata và script thử tương ứng. 8 món bún chả local đã khôi phục ảnh AI. Seed tiếp tục dùng 8 nhóm ảnh AI ở trên; chủ quán có thể chọn file từ máy và tải lên Cloudinary qua biểu mẫu thêm/sửa món. Không tự tải lại toàn bộ ảnh seed lên Cloudinary. Cấu hình và thao tác xem [hướng dẫn cài đặt](../../../docs/HUONG_DAN_CAI_DAT.md#cấu-hình-ảnh-món-với-cloudinary).

### 4.1. Dữ liệu mẫu cho ETL và Power BI

```bash
python -m scripts.seed_bi_sample            # trong src/backend; hoặc make seed-bi (Docker)
python -m scripts.seed_bi_sample --reset    # xóa bộ mẫu BI cũ rồi sinh lại
```

Lệnh chạy được trên cả PostgreSQL và SQLite, trong một transaction. Các bước:
1. Gọi `seed_hanoi` để bảo đảm có 14 quán, 116 món; phần đã có được giữ nguyên.
2. Trên PostgreSQL, đẩy sequence ID lên mức lớn nhất hiện có.
3. Sinh 30 khách `bi.khach01…30@viviet.local`, hồ sơ khẩu vị, 300 phiên trong 60 ngày gần nhất, lần gợi ý (`content_v1`, rồi A/B với `content_v2_ab`), sự kiện hiển thị, click, thêm giỏ, 100 đơn kèm lịch sử trạng thái, và đánh giá.

Mọi bản ghi đều có `is_simulated = TRUE`. Có 62 đơn đặt trong 30 phút sau khi click gợi ý (được quy thuộc), 8 đơn đặt sau 35–55 phút (không quy thuộc) và 30 đơn đặt trực tiếp. 4 đơn mới nhất còn đang xử lý.

Chạy lần hai mà không có `--reset` sẽ bị từ chối. `--reset` chỉ xóa namespace `bi.khach*` và dữ liệu phát sinh từ các tài khoản đó. Mật khẩu ngẫu nhiên lưu ở `.runtime/local/bi-sample-accounts-*.json`.

KPI mặc định loại dữ liệu mô phỏng. Muốn xem số trên bộ mẫu thì dùng một trong các cách sau:
- `python -m app.etl.run_etl --include-simulated` (`make etl-all`);
- ô *Tính KPI cả dữ liệu mô phỏng* ở `/admin/data-quality`;
- slicer *Gồm dữ liệu mô phỏng* trong Power BI.

## 5. Khảo sát thủ công quán quanh Đại học Thủy Lợi

[manual_restaurants_thuy_loi.json](manual_restaurants_thuy_loi.json) ghi nhận đợt khảo sát nguồn web ngày **30/11/2026**: **15 quán, 59 mục thực đơn**, trong đó **48 mục có giá tham khảo**. Đây là tên quán/địa chỉ/món quan sát từ nguồn công khai, khác bộ demo ở trên. Chưa xác nhận trực tiếp với chủ quán hoặc khảo sát tại địa điểm. Các món quốc tế được ghi chú để nhóm duyệt phạm vi món Việt riêng.

| Quán | Địa chỉ theo nguồn | Mục thực đơn | Nguồn đối chiếu |
| :--- | :--- | ---: | :--- |
| Chả Cá Hàng Sơn | 175 Tây Sơn | 3 | [Website quán](https://175tayson.chacahangson.vn/) |
| Cơm Ngon Nguyễn Oanh | Kiot 11, ngõ 165 Chùa Bộc | 5 | [beFood](https://food.be.com.vn/ha-noi/com-ngon-nguyen-oanh-chua-boc-56069) |
| Bánh Bao, Bánh Gối & Bánh Quẩy Trang Bé | Kiot 44, cổng sau Thủy Lợi, ngõ 165 Chùa Bộc | 5 | [beFood](https://food.be.com.vn/ha-noi/banh-bao-banh-goi-banh-quay-trang-be-chua-boc-130256) |
| Quán Xiên Hiền Anh | 4 ngách 59, ngõ 43 Chùa Bộc | 5 | [beFood](https://food.be.com.vn/ha-noi/quan-xien-hien-anh-nem-chua-ran-do-vien-chien-chua-boc-149713) |
| NaBi Bún Chả Quạt | 55C ngách 25, ngõ 167 Tây Sơn | 5 | [beFood](https://food.be.com.vn/ha-noi/nabi-bun-cha-quat-com-tam-com-van-phong-tay-son-97742) |
| Chè Tâm Dung | Kiot 02, cổng sau Thủy Lợi, ngõ 165 Chùa Bộc | 4 | [beFood](https://food.be.com.vn/ha-noi/che-tam-dung-thuy-loi-23204) |
| CityFood Food & Drink | 378 Thái Hà; cần đối chiếu địa bàn/giờ | 5 | [Website quán](https://khuamthuc.cityfood.com.vn/) |
| Tiệm Ăn Hạnh Phúc | 294 Thái Hà | 4 | [beFood](https://food.be.com.vn/ha-noi/tiem-an-hanh-phuc-com-van-phong-thai-ha-74584) |
| Bánh Tráng Thu Hương | 14 Nguyễn Văn Tuyết | 4 | [beFood](https://food.be.com.vn/ha-noi/banh-trang-thu-huong-banh-trang-sai-gon-tra-trai-cay-nguyen-van-tuyet-107734) |
| Bánh Tôm, Bánh Gối và Bánh Gà | 59 ngách 15, ngõ 167 Tây Sơn | 5 | [beFood](https://food.be.com.vn/ha-noi/banh-tom-banh-goi-va-banh-ga-tay-son-28496) |
| Lẩu Đức Trọc - Đống Đa | 61 Nguyễn Văn Tuyết, cách ghi hiện tại của website | 3 | [Website quán](https://lauductroc.com/) |
| Đinh Gia Quán | Ki Ốt 9 Đại Học Thủy Lợi; cần xác minh hoạt động | 4 | [Bài giới thiệu](https://mytour.vn/vi/blog/bai-viet/top-3-quan-am-thuc-tuyet-voi-gan-dai-hoc-thuy-loi.html) |
| Cơm Tấm Sài Gòn | Nguồn mâu thuẫn 34 Chùa Bộc / 34 Trung Liệt; chưa chốt | 1 | [Bài giới thiệu](https://toplist.vn/top-list/quan-an-ngon-nhat-gan-dai-hoc-thuy-loi-15491.htm) |
| Cơm Bò Hãy Mang Tôi Đi | 22B ngõ 2 Tây Sơn; món Nhật | 3 | [beFood](https://food.be.com.vn/ha-noi/com-bo-hay-mang-toi-di-tay-son-105941) |
| Chic Bông | 79 Nguyễn Văn Tuyết; món Hàn/quốc tế | 3 | [beFood](https://food.be.com.vn/ha-noi/chic-bong-tiem-do-an-han-quoc-nguyen-van-tuyet-138226) |

Mỗi bản ghi có nguồn, kiểu nguồn, mức truy cập (`page_text` hoặc `search_index`), câu tra cứu và link tìm trên Google Maps, thực đơn chọn lọc, ghi chú trường thiếu/mâu thuẫn. **5 quán có nội dung trang đọc trực tiếp; 10 quán hiện dựa trên chỉ mục nguồn**, cần mở lại trang hoặc hỏi quán trước khi dùng giao dịch. Giá ứng dụng có thể khác giá tại quán, chưa xác minh phí/thuế.

Chưa mở được Maps trực tiếp trong lượt này: công cụ web không truy cập được trang Maps và công cụ trình duyệt không kết nối được. Các link Maps là link tìm theo tên/địa chỉ, **không phải** Place ID, ghim vị trí đã kiểm chứng hoặc chứng cứ đã đọc Google Maps. Không ghi tọa độ hay tính khoảng cách đoán theo địa chỉ.

JSON khảo sát giữ thông tin gốc, chưa có tọa độ/phạm vi giao/nguyên liệu/quyền dùng ảnh hoặc sự tham gia của quán được xác minh. Không sao chép/hotlink ảnh nguồn. Bộ local ở mục 4 chỉ lấy tên/địa chỉ/món làm tham chiếu rồi tạo các trường mô phỏng riêng; không phải nạp dữ liệu khảo sát thành hồ sơ đối tác thật. Thông tin địa bàn giữ theo nguồn.

Để đưa vào sản phẩm thật: đối chiếu đúng địa điểm/chi nhánh, cập nhật nguồn/thời điểm xác nhận và duyệt phạm vi ẩm thực. Chỉ mở nhận đơn thực tế sau khi chủ quán tham gia, xác nhận thực đơn/giá/nguyên liệu/phạm vi giao và được duyệt. Không đổi cờ của bộ local để coi là dữ liệu thật.
