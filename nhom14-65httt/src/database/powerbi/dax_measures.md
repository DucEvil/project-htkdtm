# DAX measures mẫu

```DAX
Recommendation CTR =
DIVIDE(
    CALCULATE(COUNTROWS(fact_rec_impression), fact_rec_impression[was_clicked] = 1),
    CALCULATE(COUNTROWS(fact_rec_impression), fact_rec_impression[displayed_at] <> BLANK())
)
```

```DAX
Valid Orders =
CALCULATE(
    DISTINCTCOUNT(fact_order_item[order_id]),
    fact_order_item[status] IN { "completed", "confirmed", "preparing", "delivering", "pending" }
)
```

```DAX
Completion Rate =
DIVIDE(
    CALCULATE(DISTINCTCOUNT(fact_order_item[order_id]), fact_order_item[status] = "completed"),
    DISTINCTCOUNT(fact_order_item[order_id])
)
```
