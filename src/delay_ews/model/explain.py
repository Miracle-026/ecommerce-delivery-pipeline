"""Split each risk score into one contribution per feature (SHAP values).

For a linear model, SHAP values have an exact formula: weight x (input - average input).
The pipeline already subtracts the average, so this is weight x prepared input. A test
checks it against the SHAP library, which the app then does not need to install.
"""

import numpy as np
import pandas as pd
from sklearn.pipeline import Pipeline

from delay_ews.model.data import CATEGORIES


def source_feature(prepared_name: str) -> str:
    """Name the original column: 'pipeline-3__customer_state_SP' is 'customer_state'."""
    name = prepared_name.split("__", 1)[1]
    return next((category for category in CATEGORIES if name.startswith(category)), name)


def explain(model: Pipeline, orders: pd.DataFrame) -> pd.DataFrame:
    """Return one row per order and one column per feature, in log-odds.

    Above 0 pushes the risk up, below 0 pushes it down. A row's sum plus the model's
    intercept is that order's score before it is turned into a probability.
    """
    prepare, logistic = model[0], model[-1]
    contributions = prepare.transform(orders) * logistic.coef_[0]
    features = [source_feature(name) for name in prepare.get_feature_names_out()]
    # The 0/1 columns of one category add up to a single contribution.
    table = pd.DataFrame(np.asarray(contributions).T, index=features)
    return table.groupby(level=0, sort=False).sum().T.set_index(orders.index)


def importance(contributions: pd.DataFrame) -> pd.Series:
    """The average size of each feature's contribution, largest first."""
    return contributions.abs().mean().sort_values(ascending=False)
