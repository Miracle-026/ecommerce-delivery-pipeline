"""Monitoring: did the pipeline run, and is the model still any good?"""

import json

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from charts import BLUE, GREY, ORANGE, show
from database import read, simulated_today
from delay_ews.config import MODEL_DIR
from delay_ews.model.score import load_model

LIFT_GOAL = 2.0  # goal G1 in the PRD
MISSED_A_RUN = 26  # hours, the same limit as `make freshness`

today = simulated_today()
about = load_model()[1]
version = about["version"]

st.title("Is the system still working?")

st.subheader("The daily pipeline")
health = read(
    """
    SELECT
        (SELECT max(finished_at) FROM ops.pipeline_runs WHERE status = 'success') AS last_success,
        (SELECT count(*) FROM marts.order_risk_predictions
            WHERE model_version = %(version)s) AS scored,
        (SELECT count(*) FROM marts.ml_features JOIN marts.fct_orders AS orders USING (order_id)
            WHERE orders.purchased_at >= %(delivered_before)s::date AND NOT EXISTS (
                SELECT 1 FROM marts.order_risk_predictions AS done
                WHERE done.order_id = orders.order_id AND done.model_version = %(version)s
            )) AS waiting
    """,
    version=version,
    delivered_before=about["delivered_before"],
).iloc[0]
hours = (pd.Timestamp.now(tz="UTC") - health["last_success"]).total_seconds() / 3600
if hours > MISSED_A_RUN:
    st.warning(f"No run has succeeded for {hours / 24:.0f} days, so a daily run was missed.")
if health["waiting"]:
    st.warning(f"{health['waiting']:,} new orders have no score yet.")

columns = st.columns(3)
columns[0].metric("Last successful run", f"{health['last_success']:%d %b, %H:%M} UTC")
columns[1].metric("Date reached in the replay", f"{today:%d %b %Y}")
columns[2].metric("Orders scored", f"{health['scored']:,}")

st.subheader("Predicted against actual")
weeks = read(
    "SELECT * FROM marts.risk_by_week WHERE model_version = %(version)s ORDER BY week_start",
    version=version,
)
settled = weeks[weeks["is_settled"].astype(bool)]
final = json.loads((MODEL_DIR.parent / "reports" / "final_test.json").read_text())

if settled.empty:
    st.info(
        "No week can be judged yet. On-time orders arrive first, so a week counts only once at "
        "most 2% of its orders are still open. That takes about a month."
    )
else:
    delivered = settled["delivered_orders"].sum()
    late = settled["late_orders"].sum()
    actual = late / delivered
    predicted = (settled["predicted_late_rate"] * settled["delivered_orders"]).sum() / delivered

    columns = st.columns(3)
    columns[0].metric("Predicted late", f"{predicted:.1%}")
    columns[1].metric(
        "Actually late", f"{actual:.1%}", f"{late:,} orders", "off", delta_arrow="off"
    )
    if late:
        lift = settled["top10_late"].sum() / settled["top10_orders"].sum() / actual
        columns[2].metric(
            "Lift in the riskiest 10%",
            f"{lift:.1f}",
            f"goal: at least {LIFT_GOAL}",
            "off",
            delta_arrow="off",
            help="How much more often the riskiest 10% of each week were late than average.",
        )
    if late and predicted > 1.5 * actual:
        st.warning(
            f"**The percentages are too high**, by about {predicted / actual:.0f} times. The final "
            f"test found the same: {final['probability']['mean_predicted']:.1%} predicted and "
            f"{final['probability']['actual']:.1%} late. Use the ranking only."
        )
    elif predicted < actual / 1.5:
        st.warning(f"**The percentages are too low**, by about {actual / predicted:.0f} times.")

    figure = go.Figure()
    for name, column, color in [
        ("Predicted", "predicted_late_rate", ORANGE),
        ("Actual", "actual_late_rate", BLUE),
    ]:
        figure.add_scatter(
            x=settled["week_start"],
            y=settled[column],
            name=name,
            mode="lines+markers",
            line={"color": color, "width": 2},
            marker={"size": 8},
            hovertemplate="Week of %{x|%d %b}: %{y:.1%}",
        )
    figure.update_layout(hovermode="x unified")
    figure.update_yaxes(rangemode="tozero")
    st.markdown("**Late rate by week of purchase**")
    show(figure, height=300)

    st.markdown("**Lift in the riskiest 10%, by week of purchase**")
    figure = go.Figure(
        go.Bar(
            x=settled["week_start"],
            y=settled["top10_lift"].astype(float),
            customdata=settled["late_orders"],
            marker={"color": BLUE, "cornerradius": 4},
            hovertemplate="Week of %{x|%d %b}: %{y:.1f}<br>%{customdata} late orders in total"
            "<extra></extra>",
        )
    )
    figure.add_hline(y=1, line={"color": GREY, "width": 1.5, "dash": "dash"})
    show(figure, height=260, percent_axis="")
    st.caption(
        "At the dashed line, 1.0, the ranking is no better than chance. One week has few late "
        "orders, so its lift jumps around. A model that has got worse shows a low lift for several "
        "weeks. These weeks only watch the model. They are never used to choose or tune it."
    )

if len(weeks):
    with st.expander("Every week, including those still open"):
        st.dataframe(
            weeks.assign(
                predicted=100 * weeks["predicted_late_rate"].astype(float),
                actual=100 * weeks["actual_late_rate"].astype(float),
            ),
            hide_index=True,
            column_order=["week_start", "is_settled", "orders", "open_orders", "overdue_orders"]
            + ["delivered_orders", "predicted", "actual", "top10_lift"],
            column_config={
                "week_start": st.column_config.DateColumn("Week of", format="D MMM YYYY"),
                "is_settled": "Counts",
                "orders": "Orders",
                "open_orders": "Still open",
                "overdue_orders": "Overdue",
                "delivered_orders": "Delivered",
                "predicted": st.column_config.NumberColumn("Predicted late", format="%.1f%%"),
                "actual": st.column_config.NumberColumn("Late so far", format="%.1f%%"),
                "top10_lift": st.column_config.NumberColumn("Lift", format="%.1f"),
            },
        )
        st.caption(
            "Both rates cover delivered orders only. Overdue orders are past their promised date "
            "and not here yet, so the final late rate will be a little higher."
        )

st.subheader("Run history")
# The error text is left out on purpose: this page is public and an error can name a server.
runs = read(
    """
    SELECT as_of_date, status, rows_inserted, rows_updated, started_at,
        extract(epoch FROM finished_at - started_at)::float AS seconds
    FROM ops.pipeline_runs ORDER BY run_id DESC LIMIT 30
    """
)
st.dataframe(
    runs,
    hide_index=True,
    column_config={
        "as_of_date": st.column_config.DateColumn("Replayed up to", format="D MMM YYYY"),
        "status": "Result",
        "rows_inserted": "New rows",
        "rows_updated": "Changed rows",
        "started_at": st.column_config.DatetimeColumn("Started", format="D MMM YYYY, HH:mm"),
        "seconds": st.column_config.NumberColumn("Seconds", format="%.0f"),
    },
)
st.caption("The last 30 runs. A failed day is repaired by the next run.")
