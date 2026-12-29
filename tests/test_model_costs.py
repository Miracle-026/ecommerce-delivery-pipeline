"""Probabilities, and when acting on them pays."""

import numpy as np
import pandas as pd
import pytest
from model_data import make_orders

from delay_ews.model.calibrate import METHODS, break_even_table, fit_and_score
from delay_ews.model.candidates import chosen_logistic
from delay_ews.model.costs import FLAG_THRESHOLD, Action
from delay_ews.model.evaluate import calibration_curve
from delay_ews.model.split import BACKTESTS


def test_break_even_matches_the_prd_table():
    assert Action("upgrade", 6, 1.0).break_even(25) == pytest.approx(0.24)
    assert Action("upgrade", 6, 0.5).break_even(25) == pytest.approx(0.48)
    assert FLAG_THRESHOLD == pytest.approx(0.1333, abs=1e-4)


def test_net_value_worked_out_by_hand():
    is_late = np.array([1, 0, 1, 0])
    flagged = np.array([True, True, False, False])
    # One late order caught saves 0.5 x 25 = 12.5. Two upgrades cost 12.
    assert Action("upgrade", 6, 0.5).net_value(is_late, flagged, late_cost=25) == 0.5


def test_an_action_that_can_never_pay_is_never_used():
    table = break_even_table(np.array([1, 0]), np.array([0.99, 0.5]))
    never = table[table["threshold"] > 1]
    assert len(never) > 0
    assert (never["net_value"] == 0).all()


def test_calibration_uses_the_last_two_months_of_deliveries():
    orders = make_orders()
    period = BACKTESTS[2]  # cut-off 1 April 2018
    older, recent = period.split_for_calibration(orders)
    assert older["delivered_at"].max() < pd.Timestamp("2018-02-01")
    assert recent["delivered_at"].min() >= pd.Timestamp("2018-02-01")
    assert len(older) + len(recent) == len(period.training_rows(orders))


@pytest.mark.parametrize("method", METHODS)
def test_every_method_gives_probabilities_near_the_true_rate(method):
    orders = make_orders()
    scored = BACKTESTS[2].scoring_rows(orders)
    probability = fit_and_score(chosen_logistic, orders, BACKTESTS[2], method)
    assert probability.mean() == pytest.approx(scored["is_late"].mean(), abs=0.06)


def test_calibration_curve_compares_equal_groups():
    curve = calibration_curve(np.array([0, 0, 0, 1]), np.array([0.1, 0.3, 0.6, 0.8]), groups=2)
    assert curve["predicted"].tolist() == pytest.approx([0.2, 0.7])
    assert curve["actual"].tolist() == [0.0, 0.5]
