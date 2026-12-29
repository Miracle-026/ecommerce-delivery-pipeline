"""Costs: when is acting on a risky order worth its price?"""

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from charts import BLUE, INK, ORANGE, show
from database import read, simulated_today
from delay_ews.config import MODEL_DIR
from delay_ews.model.costs import MESSAGE, Action
from delay_ews.model.score import load_model

LIVE = "Live, since June 2018"


@st.cache_data
def backtest_scores() -> pd.DataFrame:
    """How often each score was given in the three backtests, and how many were late."""
    return pd.read_csv(MODEL_DIR.parent / "reports" / "backtest_scores.csv")


def result(scores: pd.DataFrame, action: Action, late_cost: float) -> dict:
    """What acting above the break-even line would have done in one period."""
    orders, late = scores["orders"].sum(), scores["late"].sum()
    flagged = scores[scores["probability"] > action.break_even(late_cost)]
    count, caught = flagged["orders"].sum(), flagged["late"].sum()
    per_thousand = 1000 / orders
    return {
        "late_rate": 100 * late / orders,
        "flagged": 100 * count / orders,
        "precision": 100 * caught / count if count else None,
        "recall": 100 * caught / late if late else None,
        "net": per_thousand * action.value(caught, count, late_cost),
        "everyone": per_thousand * action.value(late, orders, late_cost),
    }


simulated_today()  # stops here with a message if the database is still empty

st.title("When is acting on a risky order worth it?")
st.warning(
    "**Every cost here is an assumption.** Olist publishes none. The results show what these "
    "costs would have meant for past orders. They are not real savings."
)

left, middle, right = st.columns(3)
late_cost = left.slider("Cost of a late order", 5, 100, 25)
cost = middle.slider("Cost of acting on one order", 0.1, 20.0, MESSAGE.cost, step=0.1)
works = right.slider(
    "Share of the late cost that acting avoids",
    5,
    100,
    round(100 * MESSAGE.effectiveness),
    step=5,
    format="%d%%",
)
action = Action("chosen on the page", cost, works / 100)
line = action.break_even(late_cost)

if line >= 1:
    st.info(
        f"Acting can never pay here: it costs {cost:g} and avoids at most "
        f"{action.effectiveness * late_cost:g}. No order is flagged."
    )
else:
    st.write(
        f"Acting is expected to pay when the chance of being late is above **{line:.1%}**: "
        f"{cost:g} / ({works}% x {late_cost})."
    )

periods = dict(list(backtest_scores().groupby("period", sort=False)))
# Only weeks whose outcomes are nearly all known. Late orders arrive last, so newer weeks would
# look as if acting never helped.
live = read(
    """
    SELECT predictions.probability, 1 AS orders, orders.is_late::int AS late
    FROM marts.order_risk_predictions AS predictions
    JOIN marts.fct_orders AS orders USING (order_id)
    JOIN marts.risk_by_week AS weeks
        ON weeks.week_start = date_trunc('week', orders.purchased_at)
        AND weeks.model_version = predictions.model_version
    WHERE predictions.model_version = %(version)s
        AND weeks.is_settled
        AND orders.is_late IS NOT NULL
        AND orders.order_status NOT IN ('canceled', 'unavailable')
    """,
    version=load_model()[1]["version"],
)
if len(live):
    periods[LIVE] = live
table = pd.DataFrame({name: result(rows, action, late_cost) for name, rows in periods.items()}).T

st.subheader("Net value per 1,000 orders")
figure = go.Figure(
    go.Bar(
        x=table.index,
        y=table["net"],
        marker={"color": [ORANGE if net < 0 else BLUE for net in table["net"]], "cornerradius": 4},
        text=[f"{net:+,.0f}" if round(net) else "0" for net in table["net"]],
        textposition="outside",
        textfont={"color": INK},
        cliponaxis=False,
        hovertemplate="%{x}<br>%{y:,.0f} per 1,000 orders<extra></extra>",
    )
)
figure.add_hline(y=0, line={"color": INK, "width": 1})
show(figure, height=300, percent_axis="")
losses = [name for name, net in table["net"].items() if round(net) < 0]
if losses:
    st.write(f"With these costs, acting would have **lost money** in: {', '.join(losses)}.")

st.dataframe(
    table.rename_axis("period").reset_index(),
    hide_index=True,
    column_config={
        "period": "Orders bought",
        "late_rate": st.column_config.NumberColumn("Late", format="%.1f%%"),
        "flagged": st.column_config.NumberColumn("Flagged", format="%.1f%%"),
        "precision": st.column_config.NumberColumn("Late among flagged", format="%.1f%%"),
        "recall": st.column_config.NumberColumn("Late orders found (recall)", format="%.1f%%"),
        "net": st.column_config.NumberColumn("Net value", format="%.0f"),
        "everyone": st.column_config.NumberColumn("If acting on everyone", format="%.0f"),
    },
)

final = pd.read_csv(MODEL_DIR.parent / "reports" / "final_test_break_even.csv")
known = final[(final["action"] == MESSAGE.name) & (final["late_cost"] == 25)].iloc[0]
st.write(
    f"The final test on June to August 2018 was run once. With a cheap message (cost "
    f"{MESSAGE.cost}, avoids {MESSAGE.effectiveness:.0%} of a late cost of 25) acting **lost "
    f"{abs(known['net_value']):.0f} per 1,000 orders**, because the predicted percentages were "
    "about four times too high."
)
st.caption(
    "Net value = share avoided x late cost x late orders flagged - action cost x all orders "
    "flagged. The first three periods are backtests: the model was trained only on orders "
    "delivered before each one. The live period appears once a week's outcomes are known."
)
