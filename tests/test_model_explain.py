"""Explanations must be exact, because people will act on them."""

import numpy as np
import pytest
import shap
from model_data import make_orders

from delay_ews.model.calibrate import CHOSEN, fit_and_score
from delay_ews.model.candidates import chosen_logistic
from delay_ews.model.data import CATEGORIES, NUMBERS
from delay_ews.model.explain import explain, importance, source_feature
from delay_ews.model.split import BACKTESTS
from delay_ews.model.train import fit_shipped_model


@pytest.fixture(scope="module")
def orders():
    return make_orders()


@pytest.fixture(scope="module")
def model(orders):
    return fit_shipped_model(orders, BACKTESTS[2])


def test_the_saved_pipeline_is_the_model_that_was_backtested(model, orders):
    scored = BACKTESTS[2].scoring_rows(orders)
    backtested = fit_and_score(chosen_logistic, orders, BACKTESTS[2], CHOSEN)
    assert np.allclose(model.predict_proba(scored)[:, 1], backtested)


def test_contributions_add_up_to_the_score(model, orders):
    contributions = explain(model, orders)
    assert sorted(contributions.columns) == sorted([*NUMBERS, "seller_open_orders", *CATEGORIES])
    total = contributions.sum(axis=1) + model[-1].intercept_[0]
    assert np.allclose(1 / (1 + np.exp(-total)), model.predict_proba(orders)[:, 1])


def test_contributions_match_the_shap_library(model, orders):
    # "Average" means the average training order.
    train = model[0].transform(BACKTESTS[2].training_rows(orders))
    everyone = shap.maskers.Independent(train, max_samples=len(train))
    prepared = model[0].transform(orders)
    values = shap.LinearExplainer(model[-1], everyone).shap_values(prepared)
    names = [source_feature(name) for name in model[0].get_feature_names_out()]
    ours = explain(model, orders)
    for feature in ours.columns:
        columns = [number for number, name in enumerate(names) if name == feature]
        assert np.allclose(ours[feature], values[:, columns].sum(axis=1))


def test_the_feature_that_causes_delays_is_ranked_first(model, orders):
    assert importance(explain(model, orders)).index[0] == "distance_km"
