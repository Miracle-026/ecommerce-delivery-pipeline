"""The final test may run once, and its code must work the first time."""

import json

import pytest
from model_data import make_orders

from delay_ews.model.final_test import main, score_period
from delay_ews.model.split import BACKTESTS
from delay_ews.model.train import fit_shipped_model


def test_the_final_test_refuses_to_run_twice(tmp_path):
    (tmp_path / "final_test.json").write_text("{}")
    with pytest.raises(SystemExit, match="already been run"):
        main(reports=tmp_path)


def test_the_scoring_code_works_on_a_backtest_period():
    orders = make_orders()
    period = BACKTESTS[2]
    summary, money, curve = score_period(orders, fit_shipped_model(orders, period), period)
    assert summary["ranking"]["logistic regression (shipped)"]["roc_auc"] > 0.7
    assert 0 < summary["flagged"]["recall"] <= 1
    assert len(curve) == 10
    json.dumps(summary, default=float)  # can be saved
    assert money["net_value"].notna().all()
