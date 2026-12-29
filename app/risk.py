"""Risk: which new orders to look at first, why, and what would change the score."""

import json
import math
from datetime import timedelta

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from charts import BLUE, INK, show
from database import read, simulated_today
from delay_ews.config import MODEL_DIR
from delay_ews.model.data import CATEGORIES, EXPERIMENTAL, NUMBERS
from delay_ews.model.explain import explain
from delay_ews.model.score import load_model

RED = "#ec4647"
DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]

# How each model input is written on the page.
LABELS = {
    "promised_days": ("Promised window", "{:.0f} days"),
    "distance_km": ("Distance", "{:,.0f} km"),
    "customer_state": ("Customer state", "{}"),
    "seller_state": ("Seller state", "{}"),
    "same_state": ("Seller in same state", "{}"),
    "item_count": ("Items", "{:.0f}"),
    "seller_count": ("Sellers", "{:.0f}"),
    "total_price": ("Price", "R$ {:,.0f}"),
    "total_freight": ("Freight", "R$ {:,.2f}"),
    "freight_ratio": ("Freight / price", "{:.0%}"),
    "total_weight_g": ("Weight", "{:,.0f} g"),
    "total_volume_cm3": ("Volume", "{:,.0f} cm³"),
    "product_category": ("Category", "{}"),
    "purchase_weekday": ("Weekday", "{}"),
    "purchase_hour": ("Hour of purchase", "{:.0f}:00"),
    "seller_prior_orders": ("Seller's past orders", "{:,.0f}"),
    "seller_prior_late_rate": ("Seller's past late rate", "{:.1%}"),
    "seller_open_orders": ("Seller's open orders", "{:,.0f}"),
}


@st.cache_resource  # loaded once and shared by every visitor
def model_and_description():
    return load_model()


def in_words(feature: str, value) -> str:
    name, layout = LABELS[feature]
    if pd.isna(value):
        return f"{name}: unknown"
    if feature == "same_state":
        value = "yes" if value else "no"
    elif feature == "purchase_weekday":
        value = DAYS[int(value) - 1]
    return f"{name}: {layout.format(value)}"


def known_states(model, column: str) -> list[str]:
    """The states the model saw in training."""
    prepare = model[0]
    one_hot = next(step[0] for _, step, used in prepare.transformers_ if used == CATEGORIES)
    return list(one_hot.categories_[CATEGORIES.index(column)])


today = simulated_today()
model, about = model_and_description()

st.title("Which new orders should we check first?")

final = json.loads((MODEL_DIR.parent / "reports" / "final_test.json").read_text())
lift = final["ranking"]["logistic regression (shipped)"]["top10_lift"]
st.warning(
    f"**Trust the order of this list, not the percentages.** In the final test the riskiest 10% "
    f"of orders were late {lift:.1f} times as often as average. But the model predicted that "
    f"{final['probability']['mean_predicted']:.1%} of orders would be late, and only "
    f"{final['probability']['actual']:.1%} were. Paying to act on every flagged order would have "
    f"lost money."
)

left, right = st.columns(2)
days = left.segmented_control(
    "Orders bought in the last",
    [1, 7, 28],
    default=7,
    format_func=lambda number: "day" if number == 1 else f"{number} days",
    required=True,
)
only_open = right.toggle("Only orders still on their way", value=True)

orders = read(
    """
    SELECT features.*, orders.purchased_at, orders.estimated_date, predictions.probability,
        predictions.is_flagged,
        orders.delivered_at IS NULL
            AND orders.order_status NOT IN ('canceled', 'unavailable') AS is_open
    FROM marts.order_risk_predictions AS predictions
    JOIN marts.fct_orders AS orders USING (order_id)
    JOIN marts.ml_features AS features USING (order_id)
    WHERE predictions.model_version = %(version)s AND orders.purchased_at >= %(start)s
    ORDER BY predictions.probability DESC, orders.purchased_at, order_id
    """,
    version=about["version"],
    start=today - timedelta(days=days - 1),
)
if only_open:
    orders = orders[orders["is_open"].astype(bool)].reset_index(drop=True)
if orders.empty:
    st.info("No scored orders match. The model scores orders bought from 1 June 2018.")
    st.stop()

# Postgres decimals and true/false become the plain numbers that the model expects.
numbers = [name for name in NUMBERS + EXPERIMENTAL if name in orders]
orders[numbers] = orders[numbers].astype(float)
orders["place"] = range(1, len(orders) + 1)

capacity = st.number_input(
    "How many orders can the team check?",
    min_value=1,
    max_value=len(orders),
    value=math.ceil(len(orders) / 10),
    help="Starts at the riskiest 10%. Choosing by capacity does not depend on the percentages.",
    key=f"capacity_{days}_{only_open}",
)
chosen = orders.head(capacity)
st.write(
    f"The riskiest **{len(chosen):,}** of {len(orders):,} orders. The model card's "
    f"{about['flag_threshold']:.1%} line would flag {orders['is_flagged'].sum():,} of them."
)
st.dataframe(
    chosen.assign(
        route=chosen["seller_state"] + " to " + chosen["customer_state"],
        percent=100 * chosen["probability"],
        order=chosen["order_id"].str[:8],
    ),
    hide_index=True,
    height=320,
    column_order=["place", "order", "route", "percent", "promised_days", "distance_km"]
    + ["purchased_at", "estimated_date"],
    column_config={
        "place": st.column_config.NumberColumn("Rank", width="small"),
        "order": "Order",
        "route": "Route",
        "percent": st.column_config.NumberColumn("Score", format="%.1f%%"),
        "promised_days": st.column_config.NumberColumn("Promised days", format="%.0f"),
        "distance_km": st.column_config.NumberColumn("Distance (km)", format="%.0f"),
        "purchased_at": st.column_config.DatetimeColumn("Bought", format="D MMM, HH:mm"),
        "estimated_date": st.column_config.DateColumn("Promised for", format="D MMM"),
    },
)

st.subheader("Why is an order risky?")
position = st.selectbox(
    "Order",
    range(len(chosen)),
    format_func=lambda row: (
        f"#{row + 1}: {chosen['order_id'][row][:8]}, "
        f"{chosen['seller_state'][row]} to {chosen['customer_state'][row]}"
    ),
)
order = chosen.iloc[[position]]  # double brackets keep it a table with one row
pushes = explain(model, order).iloc[0]
top = pushes[pushes.abs().sort_values(ascending=False).index[:8]][::-1]  # largest on top
figure = go.Figure(
    go.Bar(
        x=top,
        y=[in_words(feature, order[feature].iloc[0]) for feature in top.index],
        orientation="h",
        marker={"color": [RED if push > 0 else BLUE for push in top], "cornerradius": 4},
        text=[f"{push:+.2f}" for push in top],
        textposition="outside",
        textfont={"color": INK},
        cliponaxis=False,
        hovertemplate="%{y}<br>%{x:+.2f}<extra></extra>",
    )
)
room = 1.3 * top.abs().max()
figure.update_xaxes(range=[-room, room], showticklabels=False)
show(figure, height=340, percent_axis="", left=200)
st.caption(
    "Red bars push the risk up and blue bars push it down, compared with an average order. The "
    "eight largest are shown, in log-odds (SHAP values). They describe patterns, not causes."
)

st.subheader("What if the order were different?")
with st.form(f"what_if_{order['order_id'].iloc[0]}"):
    now = order.iloc[0]
    states = {name: known_states(model, name) for name in ["customer_state", "seller_state"]}
    left, right = st.columns(2)
    changed = {
        "promised_days": left.number_input(
            "Promised window (days)", 0, 200, int(now["promised_days"])
        ),
        "distance_km": right.number_input(
            "Distance (km)",
            0.0,
            4500.0,
            None if pd.isna(now["distance_km"]) else round(now["distance_km"], 0),
            step=50.0,
        ),
    }
    for column, (name, choices) in zip([left, right], states.items(), strict=True):
        choices = sorted({*choices, now[name]})
        changed[name] = column.selectbox(LABELS[name][0], choices, choices.index(now[name]))
    changed["total_price"] = left.number_input(
        "Price (R$)", 0.01, 20000.0, max(now["total_price"], 0.01)
    )
    changed["total_freight"] = right.number_input("Freight (R$)", 0.0, 2000.0, now["total_freight"])
    changed["seller_open_orders"] = left.number_input(
        "Seller's open orders", 0, 10000, int(now["seller_open_orders"])
    )
    submitted = st.form_submit_button("Score it")

if submitted:
    if changed["distance_km"] is None:
        changed["distance_km"] = float("nan")
    # These two follow from the others, so they are never asked for.
    changed["same_state"] = float(changed["customer_state"] == changed["seller_state"])
    changed["freight_ratio"] = changed["total_freight"] / changed["total_price"]
    before = now["probability"]
    after = model.predict_proba(order.assign(**changed))[0, 1]
    st.metric("New score", f"{after:.1%}", f"{100 * (after - before):+.1f} points", "inverse")
    st.caption(
        "This shows how the model reacts, not what would really happen. Promising a later date "
        "lowers the score mostly because it makes the promise easier to keep. The distance does "
        "not follow the states by itself."
    )
