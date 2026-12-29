"""The models that compete in the backtests.

Each one is built from a list of columns and has fit() and predict_proba().
"""

import numpy as np
from sklearn.compose import make_column_transformer
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline, make_pipeline
from sklearn.preprocessing import FunctionTransformer, OneHotEncoder, StandardScaler
from xgboost import XGBClassifier

from delay_ews.model.data import CATEGORIES, NUMBERS

# Mostly small values with a few huge ones. A log stops the huge ones from dominating.
SKEWED = [
    "promised_days",
    "distance_km",
    "item_count",
    "seller_count",
    "total_price",
    "total_freight",
    "freight_ratio",
    "total_weight_g",
    "total_volume_cm3",
    "seller_prior_orders",
    "seller_open_orders",
]


def one_hot() -> OneHotEncoder:
    """One 0/1 column per category. Rare and never-seen values share one column."""
    return OneHotEncoder(
        min_frequency=50, handle_unknown="infrequent_if_exist", sparse_output=False
    )


def logistic_regression(numbers: list[str] = NUMBERS, **settings) -> Pipeline:
    skewed = [name for name in numbers if name in SKEWED]
    other = [name for name in numbers if name not in SKEWED]
    log = FunctionTransformer(np.log1p, feature_names_out="one-to-one")
    prepare = make_column_transformer(
        # A missing distance becomes the training median. Scaling puts every number on
        # the same footing, so the penalty on large weights treats them alike.
        (make_pipeline(SimpleImputer(strategy="median"), log, StandardScaler()), skewed),
        (make_pipeline(SimpleImputer(strategy="median"), StandardScaler()), other),
        # Subtracting the mean changes no prediction. It makes every input 0 for an average
        # order, which makes the weights easier to explain.
        (make_pipeline(one_hot(), StandardScaler(with_std=False)), CATEGORIES),
    )
    return make_pipeline(prepare, LogisticRegression(max_iter=2000, **settings))


def xgboost(numbers: list[str] = NUMBERS, **settings) -> Pipeline:
    # Trees need no logs or scaling, and they send missing values down their own branch.
    prepare = make_column_transformer(("passthrough", numbers), (one_hot(), CATEGORIES))
    return make_pipeline(prepare, XGBClassifier(random_state=0, **settings))


def chosen_logistic() -> Pipeline:
    """The best logistic regression from the backtests. This is the model that ships."""
    return logistic_regression(numbers=[*NUMBERS, "seller_open_orders"], alpha=100)


def chosen_xgboost() -> Pipeline:
    """The best XGBoost from the backtests, kept for comparison."""
    return xgboost(
        numbers=[*NUMBERS, "state_late_30d"],
        max_depth=3,
        min_child_weight=50,
        n_estimators=150,
        learning_rate=0.05,
        subsample=0.8,
        colsample_bytree=0.8,
    )
