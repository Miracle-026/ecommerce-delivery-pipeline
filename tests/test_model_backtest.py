"""Which orders a model may learn from, how it is scored, and the baselines."""

from datetime import date

import numpy as np
import pandas as pd
import pytest
from model_data import make_orders

from delay_ews.ingest.replay import replay
from delay_ews.model.backtest import backtest, helps
from delay_ews.model.candidates import logistic_regression, xgboost
from delay_ews.model.data import load_orders, require_all_outcomes
from delay_ews.model.evaluate import ranking_metrics
from delay_ews.model.split import BACKTESTS, FINAL_TEST
from delay_ews.warehouse import run_dbt


def test_training_uses_only_orders_delivered_before_the_cutoff():
    orders = pd.DataFrame(
        {
            "order_id": ["arrived", "on_its_way", "at_the_cutoff", "too_old", "new"],
            "purchased_at": pd.to_datetime(
                ["2017-10-01", "2017-10-31", "2017-10-05", "2016-10-01", "2017-11-01"]
            ),
            "delivered_at": pd.to_datetime(
                ["2017-10-31", "2017-11-10", "2017-11-01", "2016-10-20", "2017-11-20"]
            ),
        }
    )
    period = BACKTESTS[0]
    assert period.training_rows(orders)["order_id"].tolist() == ["arrived"]
    assert period.scoring_rows(orders)["order_id"].tolist() == ["new"]


def test_periods_follow_each_other_without_overlap():
    periods = [*BACKTESTS, FINAL_TEST]
    for earlier, later in zip(periods, periods[1:], strict=False):
        assert earlier.end == later.cutoff


def test_metrics_worked_out_by_hand():
    # 20 orders, 4 late. The riskiest 10% are two orders, and one of them is late.
    is_late = np.zeros(20)
    is_late[[0, 5, 6, 7]] = 1
    risk = np.linspace(0.9, 0.1, 20)
    metrics = ranking_metrics(is_late, risk)
    assert metrics["late_rate"] == 0.2
    assert metrics["top10_precision"] == 0.5
    assert metrics["top10_recall"] == 0.25
    assert metrics["top10_lift"] == 2.5
    # The late orders are found at positions 1, 6, 7 and 8.
    assert metrics["pr_auc"] == pytest.approx((1 / 1 + 2 / 6 + 3 / 7 + 4 / 8) / 4)


def test_models_learn_and_the_noise_baseline_does_not():
    orders = make_orders()
    assert backtest(orders, logistic_regression)["roc_auc"].mean() > 0.7
    assert backtest(orders, xgboost)["roc_auc"].mean() > 0.7
    assert backtest(orders, None)["roc_auc"].mean() < 0.6  # the seller rate is random here


def test_a_change_is_kept_only_if_it_helps_in_two_periods():
    old = pd.DataFrame({"pr_auc": [0.10, 0.10, 0.10]})
    assert helps(pd.DataFrame({"pr_auc": [0.12, 0.11, 0.09]}), old)
    assert not helps(pd.DataFrame({"pr_auc": [0.20, 0.09, 0.09]}), old)  # one lucky period
    assert not helps(pd.DataFrame({"pr_auc": [0.11, 0.11, 0.05]}), old)  # worse on average


@pytest.mark.parametrize("build", [logistic_regression, xgboost])
def test_model_accepts_a_missing_distance_and_a_new_category(build):
    orders = make_orders()
    model = build().fit(orders, orders["is_late"])
    odd = orders.head(1).assign(distance_km=np.nan, product_category="never seen")
    assert 0 < model.predict_proba(odd)[0, 1] < 1


@pytest.mark.integration
def test_load_orders_hides_the_final_test_period(database, data_dir):
    replay(as_of=date(2018, 6, 30), data_dir=data_dir)
    assert run_dbt("build") == 0

    # "stuck" never arrived and "canceled" has no items. "new" was bought on 1 June.
    assert load_orders(database)["order_id"].tolist() == ["on_time", "late"]
    everything = load_orders(database, bought_before=FINAL_TEST.end)
    assert everything["order_id"].tolist() == ["on_time", "late", "new"]
    assert everything["is_late"].tolist() == [0, 1, 0]
    assert everything["same_state"].tolist() == [1.0, 1.0, 1.0]

    # Some May orders could still be on their way, so evaluation must refuse to start.
    with pytest.raises(SystemExit):
        require_all_outcomes(database)
