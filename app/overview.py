"""Overview: how punctual deliveries are, and where the delays come from."""

from datetime import timedelta

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from charts import BLUE, show
from database import read, simulated_today

MIN_ORDERS = 30  # below this, a late rate is mostly luck

# Grouped by delivery date, not purchase date. Of last week's purchases only the fast ones
# have arrived, so they would always look punctual.
DELIVERED = """
    FROM marts.fct_orders AS orders
    JOIN marts.dim_customers AS customers USING (customer_id)
    LEFT JOIN marts.dim_sellers AS sellers ON sellers.seller_id = orders.main_seller_id
    WHERE orders.is_late IS NOT NULL
        AND orders.delivered_at >= %(start)s AND orders.delivered_at < %(end)s
"""


def by_group(name_sql: str, start, end) -> pd.DataFrame:
    """Late orders per group, against what its volume predicts at the overall late rate.

    name_sql is always one of the fixed texts in this file, never something a visitor typed.
    """
    table = read(
        f"SELECT {name_sql} AS name, count(*) AS orders, "
        f"count(*) FILTER (WHERE orders.is_late) AS late {DELIVERED} GROUP BY 1",
        start=start,
        end=end,
    )
    overall = table["late"].sum() / max(table["orders"].sum(), 1)
    table["late_rate"] = table["late"] / table["orders"]
    table["late_percent"] = 100 * table["late_rate"]
    table["expected"] = table["orders"] * overall
    table["above_expected"] = table["late"] - table["expected"]
    return table.sort_values("above_expected", ascending=False, ignore_index=True)


def show_bottlenecks(table: pd.DataFrame, label: str) -> None:
    st.dataframe(
        table[table["above_expected"] > 0].head(10),
        hide_index=True,
        column_order=["name", "above_expected", "late", "expected", "orders", "late_percent"],
        column_config={
            "name": label,
            "above_expected": st.column_config.NumberColumn("Above expected", format="%.0f"),
            "late": "Late",
            "expected": st.column_config.NumberColumn("Expected late", format="%.0f"),
            "orders": "Delivered",
            "late_percent": st.column_config.NumberColumn("Late rate", format="%.1f%%"),
        },
    )


today = simulated_today()
end = today + timedelta(days=1)

st.title("Are orders arriving on time?")
st.write(
    "This app replays real orders from Olist, a Brazilian marketplace, one day at a time. "
    f"In the replay, today is **{today:%d %B %Y}**."
)

weeks = st.segmented_control(
    "Orders delivered in the last",
    [4, 12, 52],
    default=12,
    format_func=lambda number: f"{number} weeks",
    required=True,
)
start = end - timedelta(weeks=weeks)

states = by_group("customers.customer_state", start, end)
before = by_group("customers.customer_state", start - timedelta(weeks=weeks), start)
if states.empty:
    st.info("No orders were delivered in this period.")
    st.stop()

on_time = 1 - states["late"].sum() / states["orders"].sum()
change = None
if not before.empty:
    points = 100 * (on_time - 1 + before["late"].sum() / before["orders"].sum())
    change = f"{points:+.1f} points on the {weeks} weeks before"
overdue = read(
    """
    SELECT count(*) AS orders FROM marts.fct_orders
    WHERE delivered_at IS NULL AND estimated_date < %(today)s
        AND estimated_date >= %(today)s::date - 60
        AND order_status NOT IN ('canceled', 'unavailable', 'delivered')
    """,
    today=today,
)

columns = st.columns(3)
columns[0].metric("On time", f"{on_time:.1%}", change)
columns[1].metric("Delivered late", f"{states['late'].sum():,} of {states['orders'].sum():,}")
columns[2].metric(
    "Overdue now",
    f"{overdue['orders'][0]:,}",
    help="Promised in the last 60 days, past that date, and not delivered. Not in the rate.",
)

st.subheader("On-time rate by week")
trend = read(
    f"""
    SELECT date_trunc('week', orders.delivered_at)::date AS week, count(*) AS orders,
        avg((NOT orders.is_late)::int)::float AS on_time
    {DELIVERED} GROUP BY 1 ORDER BY 1
    """,
    start=start,
    end=end,
)
figure = go.Figure(
    go.Scatter(
        x=trend["week"],
        y=trend["on_time"],
        customdata=trend["orders"],
        mode="lines+markers",
        line={"color": BLUE, "width": 2},
        marker={"size": 8},
        hovertemplate="Week of %{x|%d %b %Y}<br>%{y:.1%} on time<br>%{customdata:,} orders"
        "<extra></extra>",
    )
)
figure.update_yaxes(range=[min(0.7, trend["on_time"].min() - 0.02), 1.005])
show(figure, height=300)
st.caption("By week of delivery. The first and last weeks can be incomplete.")

st.subheader("On-time rate by customer state")
enough = states[states["orders"] >= MIN_ORDERS].sort_values("late_rate")  # worst on top
figure = go.Figure(
    go.Bar(
        x=1 - enough["late_rate"],
        y=enough["name"],
        orientation="h",
        customdata=enough[["late", "orders"]],
        marker={"color": BLUE, "cornerradius": 4},
        hovertemplate="%{y}: %{x:.1%} on time<br>%{customdata[0]:,} late of %{customdata[1]:,}"
        "<extra></extra>",
    )
)
figure.add_vline(x=on_time, line={"color": "#666666", "width": 1.5, "dash": "dash"})
figure.update_yaxes(dtick=1)
show(figure, height=80 + 20 * len(enough), percent_axis="x")
hidden = len(states) - len(enough)
st.caption(
    f"The dashed line is all of Brazil, {on_time:.1%}."
    + (f" {hidden} states with under {MIN_ORDERS} deliveries are left out." if hidden else "")
)

st.subheader("Where do the extra delays come from?")
st.write(
    "Busy routes always have the most late orders. This list ranks them by late orders **above "
    f"what their volume predicts** at the overall late rate of {1 - on_time:.1%}."
)
routes, sellers = st.tabs(["Routes", "Sellers"])
with routes:
    show_bottlenecks(
        by_group("sellers.seller_state || ' to ' || customers.customer_state", start, end),
        "Seller state to customer state",
    )
with sellers:
    show_bottlenecks(
        by_group(
            "left(orders.main_seller_id, 8) || ', ' || sellers.seller_city "
            "|| ' ' || sellers.seller_state",
            start,
            end,
        ),
        "Seller (anonymous id, city)",
    )
    st.caption("A seller can rank high because of where its customers live. This is no verdict.")
