"""Complaints: what unhappy customers write about, and on which routes and sellers."""

import json
from datetime import timedelta

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from charts import BLUE, show
from database import read, simulated_today
from delay_ews.reviews.data import COMPLAINTS, LABEL_NAMES
from delay_ews.reviews.evaluate import CLASSIFIERS, TEST

GROUPS = {
    "Routes": "sellers.seller_state || ' to ' || customers.customer_state",
    "Sellers": "left(orders.main_seller_id, 8) || ', ' || sellers.seller_city "
    "|| ' ' || sellers.seller_state",
}


def by_group(name_sql: str, topics: list[str], start, end) -> pd.DataFrame:
    """Complaints per group, against what its number of reviews predicts.

    name_sql is always one of the fixed texts above, never something a visitor typed.
    """
    table = read(
        f"""
        SELECT {name_sql} AS name, count(*) AS reviews,
            count(*) FILTER (WHERE reviews.topic = ANY(%(topics)s)) AS complaints
        FROM marts.fct_reviews AS reviews
        JOIN marts.fct_orders AS orders USING (order_id)
        JOIN marts.dim_customers AS customers USING (customer_id)
        JOIN marts.dim_sellers AS sellers ON sellers.seller_id = orders.main_seller_id
        WHERE reviews.answered_at >= %(start)s AND reviews.answered_at < %(end)s
        GROUP BY 1
        """,
        topics=topics,
        start=start,
        end=end,
    )
    overall = table["complaints"].sum() / max(table["reviews"].sum(), 1)
    table["expected"] = table["reviews"] * overall
    table["above_expected"] = table["complaints"] - table["expected"]
    return table.sort_values("above_expected", ascending=False, ignore_index=True)


today = simulated_today()
end = today + timedelta(days=1)

st.title("What do unhappy customers write about?")
st.write(
    "Each review with 1 to 3 stars and a comment is sorted by its main topic. In the replay, "
    f"today is **{today:%d %B %Y}**."
)

weeks = st.segmented_control(
    "Reviews written in the last",
    [4, 12, 52],
    default=12,
    format_func=lambda number: f"{number} weeks",
    required=True,
)
start = end - timedelta(weeks=weeks)

topics = read(
    """
    SELECT reviews.topic, count(*) AS reviews,
        count(*) FILTER (WHERE orders.is_late) AS late_orders,
        count(orders.is_late) AS delivered
    FROM marts.fct_reviews AS reviews JOIN marts.fct_orders AS orders USING (order_id)
    WHERE reviews.topic IS NOT NULL
        AND reviews.answered_at >= %(start)s AND reviews.answered_at < %(end)s
    GROUP BY 1
    """,
    start=start,
    end=end,
).set_index("topic")
complaints = topics.reindex([topic for topic in COMPLAINTS if topic in topics.index])
if complaints.empty:
    st.info("No sorted complaints in this period yet.")
    st.stop()

complaints = complaints.sort_values("reviews", ascending=False)
total = complaints["reviews"].sum()
top = complaints.index[0]
columns = st.columns(3)
columns[0].metric(
    "Complaints", f"{total:,}", help="Reviews about praise or nothing clear are left out."
)
columns[1].metric("Most common", LABEL_NAMES[top])
columns[2].metric("Its share", f"{complaints['reviews'].iloc[0] / total:.0%}")

st.subheader("Complaints by type")
bars = complaints.iloc[::-1]  # the largest on top
figure = go.Figure(
    go.Bar(
        x=bars["reviews"],
        y=[LABEL_NAMES[topic] for topic in bars.index],
        orientation="h",
        text=[f"{count:,}" for count in bars["reviews"]],
        textposition="outside",
        cliponaxis=False,
        marker={"color": BLUE, "cornerradius": 4},
        hovertemplate="%{y}: %{x:,} reviews<extra></extra>",
    )
)
figure.update_xaxes(range=[0, 1.2 * bars["reviews"].max()])  # room for the numbers
show(figure, height=80 + 44 * len(bars), percent_axis="", left=170)
if "late" in complaints.index and complaints.at["late", "delivered"]:
    late = complaints.loc["late"]
    st.caption(
        f"{late['delivered']:,} orders with a complaint about lateness have been delivered, and "
        f"{late['late_orders'] / late['delivered']:.0%} of them came after the promised date."
    )

st.subheader("Where do the complaints come from?")
choice = st.selectbox(
    "Type of complaint",
    ["all", *complaints.index],
    format_func=lambda topic: "All types" if topic == "all" else LABEL_NAMES[topic],
)
chosen = list(COMPLAINTS) if choice == "all" else [choice]
st.write(
    "Ranked by complaints **above what the number of reviews predicts**, so that busy routes and "
    "sellers do not top the list only because they are busy."
)
for tab, (label, name_sql) in zip(st.tabs(list(GROUPS)), GROUPS.items(), strict=True):
    with tab:
        table = by_group(name_sql, chosen, start, end)
        st.dataframe(
            table[table["above_expected"] > 0].head(10),
            hide_index=True,
            column_order=["name", "above_expected", "complaints", "expected", "reviews"],
            column_config={
                "name": "Seller state to customer state"
                if label == "Routes"
                else "Seller (anonymous id, city)",
                "above_expected": st.column_config.NumberColumn("Above expected", format="%.1f"),
                "complaints": "Complaints",
                "expected": st.column_config.NumberColumn("Expected", format="%.1f"),
                "reviews": "All reviews",
            },
        )

if TEST.exists():
    result = json.loads(TEST.read_text())
    best = result["chosen"]
    st.caption(
        f"The topics come from a classifier and can be wrong ({CLASSIFIERS[best]}, macro-F1 "
        f"{result[best]['macro_f1']:.2f} on {result['reviews']} reviews labelled by hand). "
        "Few complaints mean little: check the counts before judging a route or seller."
    )
