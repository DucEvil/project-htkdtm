# DAX measures

Tạo một bảng rỗng tên `_Measures` (Home → Enter data → để trống → Load) và đặt mọi measure vào đó. Mỗi measure dưới đây tương ứng với một khối trong `bi/kpi_queries.sql`; cột **Đối chiếu** là tên khối. Số trên dashboard phải khớp với kết quả `run_etl` hoặc trang `/admin/data-quality` khi bỏ hết slicer.

Tạo measure **theo đúng thứ tự trong file**, vì measure sau dùng measure trước.

## 1. Chế độ dữ liệu: thật hay gồm cả mô phỏng

Dữ liệu mẫu do `scripts.seed_bi_sample` sinh ra đều có `is_simulated = TRUE` (xem `docs/NGUON_DU_LIEU.md`, mục 5). Nếu chỉ tính dữ liệu thật, dashboard sẽ trống cho tới khi có người dùng thật. Vì vậy chế độ được chọn bằng một slicer.

1. **Home → Enter data**. Đặt tên bảng `Chế độ dữ liệu`, một cột `Dữ liệu`, hai dòng:

   | Dữ liệu |
   |---|
   | Chỉ dữ liệu thật |
   | Gồm dữ liệu mô phỏng |

2. **Không** nối bảng này với bảng nào (bảng tách rời).
3. Tạo measure đọc lựa chọn của slicer. Khi không chọn gì, mặc định là chỉ dữ liệu thật:

```DAX
Include Simulated =
SELECTEDVALUE('Chế độ dữ liệu'[Dữ liệu], "Chỉ dữ liệu thật") = "Gồm dữ liệu mô phỏng"
```

Mọi measure gốc bên dưới đọc `[Include Simulated]` vào biến `IncludeSim`. Điều kiện `is_simulated = FALSE() || IncludeSim` nghĩa là: chỉ lấy dữ liệu thật, trừ khi slicer chọn *Gồm dữ liệu mô phỏng*.

| Slicer chọn | So với lệnh |
|---|---|
| Chỉ dữ liệu thật | `make etl` (`python -m app.etl.run_etl`) |
| Gồm dữ liệu mô phỏng | `make etl-all` (`python -m app.etl.run_etl --include-simulated`) |

Trên trang báo cáo hay ảnh chụp dùng dữ liệu mô phỏng, luôn ghi rõ "dữ liệu mô phỏng". Đây không phải doanh thu thật.

## 2. Đơn hàng và doanh thu

| Measure | Đối chiếu |
|---|---|
| `Completed Revenue` | `completed_revenue` |
| `Average Order Value` | `average_order_value` |
| `Completion Rate` | `completion_rate` |
| `Overall Completion Rate` | `overall_completion_rate` |

```DAX
Completed Revenue =
VAR IncludeSim = [Include Simulated]
RETURN
    CALCULATE(
        SUM(fact_order_item[line_total]),
        fact_order_item[is_completed] = 1,
        fact_order_item[is_simulated] = FALSE() || IncludeSim
    )

Completed Orders =
VAR IncludeSim = [Include Simulated]
RETURN
    CALCULATE(
        DISTINCTCOUNT(fact_order_item[order_id]),
        fact_order_item[is_completed] = 1,
        fact_order_item[is_simulated] = FALSE() || IncludeSim
    )

Valid Orders =
VAR IncludeSim = [Include Simulated]
RETURN
    CALCULATE(
        DISTINCTCOUNT(fact_order_item[order_id]),
        fact_order_item[is_valid_order] = 1,
        fact_order_item[is_simulated] = FALSE() || IncludeSim
    )

Orders =
VAR IncludeSim = [Include Simulated]
RETURN
    CALCULATE(
        DISTINCTCOUNT(fact_order_item[order_id]),
        fact_order_item[is_simulated] = FALSE() || IncludeSim
    )

Average Order Value = DIVIDE([Completed Revenue], [Completed Orders])

Closed Orders =
VAR IncludeSim = [Include Simulated]
RETURN
    CALCULATE(
        DISTINCTCOUNT(fact_order_item[order_id]),
        fact_order_item[status] IN { "completed", "cancelled", "rejected" },
        fact_order_item[is_simulated] = FALSE() || IncludeSim
    )

Completion Rate = DIVIDE(COALESCE([Completed Orders], 0), [Closed Orders])

Overall Completion Rate =
VAR Eligible = CALCULATE([Orders], fact_order_item[is_completion_eligible] = 1)
RETURN DIVIDE(COALESCE([Completed Orders], 0), Eligible)

Units Sold =
VAR IncludeSim = [Include Simulated]
RETURN
    CALCULATE(
        SUM(fact_order_item[quantity]),
        fact_order_item[is_valid_order] = 1,
        fact_order_item[is_simulated] = FALSE() || IncludeSim
    )
```

Số đơn luôn dùng `DISTINCTCOUNT(order_id)`, vì grain của `fact_order_item` là **dòng món**: một đơn 3 món chiếm 3 dòng. `COUNTROWS` sẽ đếm thành 3 đơn. `Orders` dùng cho biểu đồ số đơn theo trạng thái; `Units Sold` dùng cho Top món theo số phần bán.

## 3. Hiệu quả gợi ý

| Measure | Đối chiếu |
|---|---|
| `Recommendation CTR` | `rec_ctr` |
| `Add To Cart Rate` | `rec_add_to_cart_rate` |
| `Rec Session Conversion` | `rec_session_conversion` |
| `Attributed Revenue Share` | `attributed_revenue_share` |

```DAX
Displayed Impressions =
VAR IncludeSim = [Include Simulated]
RETURN
    CALCULATE(
        COUNTROWS(fact_rec_impression),
        NOT ISBLANK(fact_rec_impression[displayed_at]),
        fact_rec_impression[is_simulated] = FALSE() || IncludeSim
    )

Clicked Impressions =
CALCULATE([Displayed Impressions], fact_rec_impression[was_clicked] = 1)

Carted Impressions =
CALCULATE([Displayed Impressions], fact_rec_impression[was_added_to_cart] = 1)

Recommendation CTR = DIVIDE(COALESCE([Clicked Impressions], 0), [Displayed Impressions])

Add To Cart Rate = DIVIDE(COALESCE([Carted Impressions], 0), [Displayed Impressions])

Sessions With Rec =
VAR IncludeSim = [Include Simulated]
RETURN
    CALCULATE(
        COUNTROWS(fact_session),
        fact_session[has_rec_impression] = 1,
        fact_session[is_observation_complete] = 1,
        fact_session[is_simulated] = 0 || IncludeSim
    )

Rec Session Conversion =
DIVIDE(
    COALESCE(CALCULATE([Sessions With Rec], fact_session[has_attributed_order] = 1), 0),
    [Sessions With Rec]
)

Attributed Revenue =
VAR IncludeSim = [Include Simulated]
RETURN
    CALCULATE(
        [Completed Revenue],
        fact_order_item[is_rec_attributed] = 1,
        fact_order_item[is_attribution_simulated] = 0 || IncludeSim
    )

Attributed Revenue Share = DIVIDE(COALESCE([Attributed Revenue], 0), [Completed Revenue])
```

CTR chỉ lấy mẫu số là lượt **đã thực sự hiển thị** (`displayed_at` khác rỗng). Món được gợi ý nhưng khách chưa cuộn tới không tính vào mẫu số. `fact_session[is_simulated]` là số 0/1 nên so sánh với `0`; các fact khác là kiểu True/False nên so sánh với `FALSE()`.

## 4. Đánh giá

| Measure | Đối chiếu |
|---|---|
| `Average Rating` | `average_rating` |

```DAX
Average Rating =
VAR IncludeSim = [Include Simulated]
RETURN
    CALCULATE(
        AVERAGE(fact_review[rating]),
        fact_review[is_simulated] = FALSE() || IncludeSim
    )

Review Count =
VAR IncludeSim = [Include Simulated]
RETURN
    CALCULATE(
        COUNTROWS(fact_review),
        fact_review[is_simulated] = FALSE() || IncludeSim
    )
```

## 5. So sánh theo thời gian

Cần đánh dấu `dim_date` là bảng ngày (Table tools → Mark as date table → cột `full_date`).

```DAX
Revenue Previous Period =
VAR Days = COUNTROWS(dim_date)
RETURN CALCULATE([Completed Revenue], DATEADD(dim_date[full_date], -Days, DAY))

Revenue Growth = DIVIDE([Completed Revenue] - [Revenue Previous Period], [Revenue Previous Period])
```

## 6. Số dòng của từng fact (trang Chất lượng dữ liệu)

Các measure này đếm **mọi** dòng, không lọc dữ liệu mô phỏng. Mỗi measure khớp một dòng `fact=` trong phần "Đối soát" của `run_etl`, khi đã bỏ hết slicer:

```DAX
Rows Order Item = COUNTROWS(fact_order_item)

Rows Displayed Impression =
CALCULATE(COUNTROWS(fact_rec_impression), NOT ISBLANK(fact_rec_impression[displayed_at]))

Rows Session = COUNTROWS(fact_session)

Rows Review = COUNTROWS(fact_review)

All Completed Revenue =
CALCULATE(SUM(fact_order_item[line_total]), fact_order_item[is_completed] = 1)

All Valid Orders =
CALCULATE(DISTINCTCOUNT(fact_order_item[order_id]), fact_order_item[is_valid_order] = 1)
```

| Measure | Dòng `run_etl` |
|---|---|
| `Rows Order Item` | `order_items` |
| `Rows Displayed Impression` | `displayed_impressions` |
| `Rows Session` | `sessions` |
| `Rows Review` | `reviews` |
| `All Completed Revenue` | `completed_revenue` |
| `All Valid Orders` | `valid_orders` |
