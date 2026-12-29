"""Load labelled orders with their features."""

from datetime import date

import pandas as pd
import psycopg

from delay_ews.ingest.replay import current_date
from delay_ews.model.split import FINAL_TEST

CATEGORIES = ["customer_state", "seller_state", "product_category"]
NUMBERS = [
    "promised_days",
    "distance_km",
    "same_state",
    "item_count",
    "seller_count",
    "total_price",
    "total_freight",
    "freight_ratio",
    "total_weight_g",
    "total_volume_cm3",
    "purchase_weekday",
    "purchase_hour",
    "seller_prior_orders",
    "seller_prior_late_rate",
]
# Tried in the backtests. Only seller_open_orders helped the model that ships.
EXPERIMENTAL = ["platform_late_14d", "state_late_30d", "seller_open_orders"]

# By now every order has arrived or passed its estimated date.
ALL_OUTCOMES_KNOWN = date(2018, 10, 31)


def load_orders(
    conn: psycopg.Connection, bought_before: pd.Timestamp = FINAL_TEST.cutoff
) -> pd.DataFrame:
    """Return one row per delivered order with items, oldest first.

    The default leaves out the final test period, so a backtest cannot see it by accident.
    """
    query = """
        SELECT features.*, orders.purchased_at, orders.delivered_at, orders.is_late,
            recent.platform_late_14d, recent.state_late_30d
        FROM marts.ml_features AS features
        JOIN marts.fct_orders AS orders USING (order_id)
        JOIN staging.int_recent_history AS recent USING (order_id)
        WHERE orders.is_late IS NOT NULL
            AND orders.outcome_known_at IS NOT NULL
            AND orders.purchased_at < %s
        ORDER BY orders.purchased_at, order_id
    """
    cursor = conn.execute(query, (bought_before.to_pydatetime(),))
    return to_model_input(cursor).astype({"is_late": int})


def to_model_input(cursor: psycopg.Cursor) -> pd.DataFrame:
    """Turn query results into the types that the model was trained on.

    Postgres integers, decimals and true/false all become plain numbers. Empty becomes NaN.
    Training and daily scoring both use this, so they cannot drift apart.
    """
    columns = [column.name for column in cursor.description]
    types = {name: float for name in columns if name in NUMBERS + EXPERIMENTAL}
    return pd.DataFrame(cursor.fetchall(), columns=columns).astype(types)


def require_all_outcomes(conn: psycopg.Connection) -> None:
    """Stop if the database is still part-way through the replay.

    On 31 May 2018 an order bought in May is only labelled if it arrived quickly, so
    scores for May would look at the easy orders only.
    """
    reached = current_date(conn)
    if reached is None or reached < ALL_OUTCOMES_KNOWN:
        raise SystemExit(
            f"The database has reached {reached}, but evaluation needs all outcomes. On a LOCAL "
            f"database run: make history"
        )
