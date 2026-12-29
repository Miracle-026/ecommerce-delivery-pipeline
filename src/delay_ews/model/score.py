"""Give every new order a risk score. Runs each day after dbt has built the features."""

import json
import logging

import joblib
import pandas as pd
import psycopg
from sklearn.pipeline import Pipeline

from delay_ews.db import connect
from delay_ews.ingest.replay import current_date
from delay_ews.model.costs import FLAG_THRESHOLD
from delay_ews.model.data import to_model_input
from delay_ews.model.train import MODEL_DIR

logger = logging.getLogger(__name__)


def load_model() -> tuple[Pipeline, dict]:
    """Return the saved model and the file that describes it."""
    model = joblib.load(MODEL_DIR / "risk_model.joblib")
    return model, json.loads((MODEL_DIR / "risk_model.json").read_text())


def unscored_orders(conn: psycopg.Connection, about: dict) -> pd.DataFrame:
    """Orders with items that this model has neither scored nor been trained on."""
    cursor = conn.execute(
        """
        SELECT features.*
        FROM marts.ml_features AS features
        JOIN marts.fct_orders AS orders USING (order_id)
        WHERE orders.purchased_at >= %(delivered_before)s::date
            AND NOT EXISTS (
                SELECT 1 FROM marts.order_risk_predictions AS done
                WHERE done.order_id = features.order_id AND done.model_version = %(version)s
            )
        ORDER BY orders.purchased_at, order_id
        """,
        about,
    )
    return to_model_input(cursor)


def score_new_orders(conn: psycopg.Connection, model: Pipeline, about: dict) -> int:
    """Score and save every waiting order. Return how many there were."""
    orders = unscored_orders(conn, about)
    if orders.empty:  # the model cannot take an empty table
        return 0
    as_of = current_date(conn)
    # float() and bool() because psycopg does not accept numpy's own types.
    rows = [
        (order_id, about["version"], float(risk), bool(risk > FLAG_THRESHOLD), as_of)
        for order_id, risk in zip(
            orders["order_id"], model.predict_proba(orders)[:, 1], strict=True
        )
    ]
    with conn.transaction(), conn.cursor() as cursor:
        # If two runs overlap, the first score stays.
        cursor.executemany(
            """
            INSERT INTO marts.order_risk_predictions
                (order_id, model_version, probability, is_flagged, scored_as_of)
            VALUES (%s, %s, %s, %s, %s)
            ON CONFLICT DO NOTHING
            """,
            rows,
        )
    return len(rows)


def main() -> None:
    model, about = load_model()
    with connect() as conn:
        count = score_new_orders(conn, model, about)
    logger.info("scored orders=%d model=%s", count, about["version"])


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    main()
