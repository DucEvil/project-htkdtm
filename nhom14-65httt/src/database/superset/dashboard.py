"""Bố cục và chỉ tiêu của dashboard Vị Việt."""

import json

SLUG = "vi-viet"
TITLE = "Vị Việt · Tổng quan quán và đơn hàng"
CATALOG = "viviet_catalog"
CATALOG_SQL = """
SELECT r.restaurant_id, r.restaurant_name AS "Quán", d.menu_item_id, d.current_price,
       CASE WHEN d.current_price < 30000 THEN 'Dưới 30.000 đ'
            WHEN d.current_price < 50000 THEN '30.000 – dưới 50.000 đ'
            WHEN d.current_price < 70000 THEN '50.000 – dưới 70.000 đ'
            WHEN d.current_price < 100000 THEN '70.000 – dưới 100.000 đ'
            ELSE 'Từ 100.000 đ' END AS price_band
FROM public.dim_dish d JOIN public.dim_restaurant r USING (restaurant_id)
"""


def metric(label, expression):
    return {
        "expressionType": "SQL",
        "sqlExpression": expression,
        "label": label,
        "hasCustomLabel": True,
        "optionName": f"metric_{label}",
    }


def charts(datasets):
    """Hàng đầu có bốn thẻ số. Hàng sau chia danh mục theo giá và theo quán."""
    orders = "fact_order_item"
    cards = [
        ("Quán · Gồm mô phỏng", "dim_restaurant", "COUNT(*)"),
        ("Món bán · Gồm mô phỏng", "dim_dish", "COUNT(*)"),
        (
            "Đơn hợp lệ · Thực tế",
            orders,
            "COUNT(DISTINCT CASE WHEN NOT is_simulated AND is_valid_order = 1 THEN order_id END)",
        ),
        (
            "Doanh thu (đ) · Thực tế",
            orders,
            "COALESCE(SUM(line_total) FILTER (WHERE NOT is_simulated AND is_completed = 1), 0)",
        ),
    ]
    for label, view, expression in cards:
        yield (
            label,
            datasets[view],
            "big_number_total",
            {
                "metric": metric(label, expression),
                "y_axis_format": ",.0f",
            },
        )
    yield (
        "Khoảng giá · Gồm mô phỏng",
        datasets[CATALOG],
        "pie",
        {
            "groupby": ["price_band"],
            "metric": metric("Số món", "COUNT(*)"),
            "donut": True,
            "show_labels": True,
            "show_legend": True,
            "label_type": "key_percent",
            "legendOrientation": "bottom",
        },
    )
    yield (
        "Thực đơn theo quán · Gồm mô phỏng",
        datasets[CATALOG],
        "table",
        {
            "groupby": ["Quán"],
            "metrics": [
                metric("Số món", "COUNT(*)"),
                metric("Giá TB (đ)", "ROUND(AVG(current_price))"),
            ],
            "query_mode": "aggregate",
            "order_desc": True,
            "show_cell_bars": True,
            "page_length": 10,
        },
    )


def populate(session, board, datasets, admin):
    from superset.models.slice import Slice

    board.dashboard_title = TITLE
    board.json_metadata = json.dumps(
        {"color_scheme": "supersetColors", "native_filter_configuration": []}
    )
    layout = {
        "DASHBOARD_VERSION_KEY": "v2",
        "ROOT_ID": {"id": "ROOT_ID", "type": "ROOT", "children": ["GRID_ID"]},
        "GRID_ID": {"id": "GRID_ID", "type": "GRID", "parents": ["ROOT_ID"], "children": []},
    }
    for index, (title, dataset, kind, params) in enumerate(charts(datasets)):
        params.update(
            datasource=f"{dataset.id}__table",
            viz_type=kind,
            row_limit=100,
            time_range="No filter",
            adhoc_filters=[],
        )
        chart = Slice(
            slice_name=title,
            datasource_id=dataset.id,
            datasource_type="table",
            viz_type=kind,
            owners=[admin],
            params=json.dumps(params),
            created_by=admin,
            changed_by=admin,
        )
        board.slices.append(chart)
        session.flush()
        card = kind == "big_number_total"
        row_id = "ROW-KPI" if card else "ROW-CATALOG"
        if row_id not in layout:
            layout["GRID_ID"]["children"].append(row_id)
            layout[row_id] = {
                "id": row_id,
                "type": "ROW",
                "parents": ["ROOT_ID", "GRID_ID"],
                "children": [],
                "meta": {"background": "BACKGROUND_TRANSPARENT"},
            }
        chart_id = f"CHART-{chart.id}"
        layout[row_id]["children"].append(chart_id)
        layout[chart_id] = {
            "id": chart_id,
            "type": "CHART",
            "parents": ["ROOT_ID", "GRID_ID", row_id],
            "children": [],
            "meta": {
                "width": 3 if card else 6,
                "height": 20 if card else 62,
                "chartId": chart.id,
                "sliceName": title,
                "uuid": str(chart.uuid),
            },
        }
    board.position_json = json.dumps(layout)


def create_dashboard(session, datasets, admin):
    from superset.models.dashboard import Dashboard

    if session.query(Dashboard).filter_by(slug=SLUG).first():
        return
    board = Dashboard(slug=SLUG, published=True, owners=[admin], created_by=admin, changed_by=admin)
    session.add(board)
    populate(session, board, datasets, admin)
