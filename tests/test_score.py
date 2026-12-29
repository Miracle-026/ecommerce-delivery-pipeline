"""Daily scoring against a real Postgres, using invented orders and a small model."""

import subprocess
import sys
from datetime import date

import pytest
from model_data import make_orders

from delay_ews.ingest.replay import replay
from delay_ews.model import score
from delay_ews.model.costs import FLAG_THRESHOLD
from delay_ews.model.split import BACKTESTS
from delay_ews.model.train import fit_shipped_model
from delay_ews.warehouse import run_dbt

ABOUT = {"version": "test-1", "delivered_before": "2018-06-01"}


@pytest.fixture(scope="module")
def model():
    return fit_shipped_model(make_orders(), BACKTESTS[2])


def saved(conn):
    return conn.execute(
        "SELECT order_id, model_version, probability, is_flagged, scored_as_of, scored_at "
        "FROM marts.order_risk_predictions ORDER BY model_version, order_id"
    ).fetchall()


def test_scoring_does_not_need_the_development_packages():
    """The daily job installs neither XGBoost nor MLflow, so importing them would break it."""
    code = (
        "import sys, delay_ews.model.score, delay_ews.model.explain; "
        "sys.exit(bool({'xgboost', 'mlflow', 'shap'} & set(sys.modules)))"
    )
    assert subprocess.run([sys.executable, "-c", code]).returncode == 0


@pytest.mark.integration
def test_new_orders_are_scored_once(database, data_dir, model):
    replay(as_of=date(2018, 6, 1), data_dir=data_dir)
    assert run_dbt("build") == 0
    # Only "new" was bought after training ended.
    assert score.score_new_orders(database, model, ABOUT) == 1
    first = saved(database)
    order_id, version, probability, is_flagged, scored_as_of, _ = first[0]
    assert (order_id, version, scored_as_of) == ("new", "test-1", date(2018, 6, 1))
    assert is_flagged == (probability > FLAG_THRESHOLD)

    # A rerun, and a later day on which the order is delivered, leave the score alone.
    assert score.score_new_orders(database, model, ABOUT) == 0
    replay(as_of=date(2018, 6, 6), data_dir=data_dir)
    assert run_dbt("build") == 0
    assert score.score_new_orders(database, model, ABOUT) == 0
    assert saved(database) == first

    # A new model version adds its own scores next to the old ones.
    assert score.score_new_orders(database, model, ABOUT | {"version": "test-2"}) == 1
    assert [row[1] for row in saved(database)] == ["test-1", "test-2"]


@pytest.mark.integration
def test_the_saved_model_can_score(database, data_dir):
    replay(as_of=date(2018, 6, 1), data_dir=data_dir)
    assert run_dbt("build") == 0
    model, about = score.load_model()
    assert score.score_new_orders(database, model, about) == 1
