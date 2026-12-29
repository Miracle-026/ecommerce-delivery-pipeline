"""Compare ways to turn scores into probabilities, then work out when acting pays."""

import numpy as np
import pandas as pd
from scipy.special import logit
from sklearn.isotonic import IsotonicRegression
from sklearn.linear_model import LogisticRegression

from delay_ews.db import connect
from delay_ews.model.backtest import REPORTS_DIR
from delay_ews.model.candidates import chosen_logistic, chosen_xgboost
from delay_ews.model.costs import ACTIONS, LATE_COSTS
from delay_ews.model.data import load_orders, require_all_outcomes
from delay_ews.model.evaluate import calibration_curve, probability_metrics, ranking_metrics
from delay_ews.model.split import BACKTESTS, Period

METHODS = ["none", "sigmoid", "isotonic", "sigmoid, then refit"]
CHOSEN = "sigmoid, then refit"


def log_odds(model, orders: pd.DataFrame) -> np.ndarray:
    """The model's raw score: 0 means 50%, and it has no upper or lower limit."""
    return logit(model.predict_proba(orders)[:, [1]])


def fit_curve(model, recent: pd.DataFrame) -> LogisticRegression:
    """Learn an S-shaped correction: how recent outcomes compared with the scores."""
    return LogisticRegression(alpha=0).fit(log_odds(model, recent), recent["is_late"])


def fit_and_score(build, orders: pd.DataFrame, period: Period, method: str) -> np.ndarray:
    """Fit one model with one calibration method, and return the period's probabilities."""
    train, scored = period.training_rows(orders), period.scoring_rows(orders)
    if method == "none":
        return build().fit(train, train["is_late"]).predict_proba(scored)[:, 1]

    # The correction must come from orders that the model has not seen.
    older, recent = period.split_for_calibration(orders)
    model = build().fit(older, older["is_late"])
    if method == "isotonic":  # a staircase, so many orders end up with the same risk
        staircase = IsotonicRegression(out_of_bounds="clip")
        staircase.fit(log_odds(model, recent).ravel(), recent["is_late"])
        return staircase.predict(log_odds(model, scored).ravel())
    curve = fit_curve(model, recent)
    if method == "sigmoid, then refit":
        # Keep the correction, but let the model also learn from the last two months.
        model = build().fit(train, train["is_late"])
    return curve.predict_proba(log_odds(model, scored))[:, 1]


def break_even_table(is_late, probability) -> pd.DataFrame:
    """Value per 1,000 orders of each action, if used only where it is expected to pay."""
    rows = []
    for action in ACTIONS:
        for late_cost in LATE_COSTS:
            threshold = action.break_even(late_cost)
            flagged = probability > threshold
            everyone = probability >= 0
            per_thousand = 1000 / len(probability)
            rows.append(
                {
                    "action": action.name,
                    "late_cost": late_cost,
                    "threshold": threshold,
                    "flagged_share": flagged.mean(),
                    "recall": is_late[flagged].sum() / is_late.sum(),
                    "net_value": per_thousand * action.net_value(is_late, flagged, late_cost),
                    "net_value_if_everyone": per_thousand
                    * action.net_value(is_late, everyone, late_cost),
                }
            )
    return pd.DataFrame(rows)


def count_by_score(is_late, probability) -> pd.DataFrame:
    """How many orders got each score, and how many of them were late.

    The app's cost page needs only this to try any threshold, and it is a far smaller file
    than one row per order.
    """
    table = pd.DataFrame({"probability": np.round(probability, 4), "late": is_late})
    counts = table.groupby("probability")["late"].agg(orders="size", late="sum")
    return counts.reset_index()


def main() -> None:
    with connect() as conn:
        require_all_outcomes(conn)
        orders = load_orders(conn)

    methods, curves, money, scores = [], [], [], []
    for period in BACKTESTS:
        scored = period.scoring_rows(orders)
        is_late = scored["is_late"].to_numpy()
        for name, build in [
            ("logistic regression", chosen_logistic),
            ("xgboost", chosen_xgboost),
        ]:
            for method in METHODS:
                probability = fit_and_score(build, orders, period, method)
                key = {"period": period.name, "model": name, "calibration": method}
                pr_auc = ranking_metrics(is_late, probability)["pr_auc"]
                methods.append(
                    {**key, "pr_auc": pr_auc, **probability_metrics(is_late, probability)}
                )
                if name == "logistic regression":
                    curve = calibration_curve(is_late, probability).reset_index()
                    curves.append(curve.assign(period=period.name, calibration=method))
                    if method == CHOSEN:
                        table = break_even_table(is_late, probability)
                        money.append(table.assign(period=period.name))
                        counts = count_by_score(is_late, probability)
                        scores.append(counts.assign(period=period.name))

    REPORTS_DIR.mkdir(exist_ok=True)
    for name, rows in {
        "calibration": pd.DataFrame(methods),
        "calibration_curve": pd.concat(curves),
        "break_even": pd.concat(money),
        "backtest_scores": pd.concat(scores),
    }.items():
        rows.round(4).to_csv(REPORTS_DIR / f"{name}.csv", index=False)

    methods = pd.DataFrame(methods)
    print(methods.round(4).to_string(index=False))
    print(
        methods.groupby(["model", "calibration"])[["pr_auc", "brier", "log_loss"]].mean().round(4)
    )
    values = pd.concat(money).pivot_table(
        index=["action", "late_cost", "threshold"], columns="period", values="net_value", sort=False
    )
    print(values.round(1).to_string())


if __name__ == "__main__":
    main()
