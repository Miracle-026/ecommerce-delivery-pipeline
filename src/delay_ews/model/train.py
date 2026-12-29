"""Fit the model that ships and save it with a small file that describes it."""

import json
from pathlib import Path

import joblib
import pandas as pd
import sklearn
from sklearn.pipeline import Pipeline

from delay_ews.db import connect
from delay_ews.ingest.replay import FIRST_AS_OF, current_date
from delay_ews.model.backtest import REPORTS_DIR
from delay_ews.model.calibrate import fit_curve
from delay_ews.model.candidates import chosen_logistic
from delay_ews.model.costs import FLAG_THRESHOLD
from delay_ews.model.data import load_orders
from delay_ews.model.explain import explain, importance
from delay_ews.model.split import FINAL_TEST, TRAINING_START, Period

MODEL_DIR = Path(__file__).parents[3] / "models"
VERSION = "logistic-2018-06-01"  # the method and the training cut-off


def fit_shipped_model(orders: pd.DataFrame, period: Period) -> Pipeline:
    """The "sigmoid, then refit" method from calibrate.py, as one ordinary pipeline."""
    older, recent = period.split_for_calibration(orders)
    curve = fit_curve(chosen_logistic().fit(older, older["is_late"]), recent)

    train = period.training_rows(orders)
    model = chosen_logistic().fit(train, train["is_late"])
    # The correction is slope x score + shift, and the score is a weighted sum. So it can be
    # built into the weights, which keeps the model linear and its explanations exact.
    slope, shift = curve.coef_[0, 0], curve.intercept_[0]
    logistic = model[-1]
    logistic.coef_ = logistic.coef_ * slope
    logistic.intercept_ = logistic.intercept_ * slope + shift
    return model


def main() -> None:
    with connect() as conn:
        reached = current_date(conn)
        if reached is None or reached < FIRST_AS_OF:
            raise SystemExit("Load the data first: make load transform")
        orders = load_orders(conn)
    # The same rows whether the replay is at 31 May 2018 or at the end.
    train = FINAL_TEST.training_rows(orders)
    model = fit_shipped_model(orders, FINAL_TEST)
    size = importance(explain(model, train))

    MODEL_DIR.mkdir(exist_ok=True)
    joblib.dump(model, MODEL_DIR / "risk_model.joblib")
    description = {
        "version": VERSION,
        "trained_on_purchases_from": str(TRAINING_START.date()),
        "delivered_before": str(FINAL_TEST.cutoff.date()),
        "training_orders": len(train),
        "training_late_rate": round(float(train["is_late"].mean()), 4),
        "flag_threshold": round(FLAG_THRESHOLD, 4),
        "features": sorted(size.index),
        "scikit_learn": sklearn.__version__,  # load the file with this version
    }
    (MODEL_DIR / "risk_model.json").write_text(json.dumps(description, indent=2) + "\n")

    size.round(4).rename_axis("feature").rename("mean_contribution").to_csv(
        REPORTS_DIR / "feature_importance.csv"
    )
    print(json.dumps(description, indent=2))
    print(size.round(3).to_string())


if __name__ == "__main__":
    main()
