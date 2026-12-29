"""Score the final test period once, with the saved model.

Every choice was made on the backtests before this ran. If the results file exists, this
refuses to run again: looking twice would turn the test into one more thing to tune on.
"""

import json
from datetime import date
from pathlib import Path

import joblib
import pandas as pd
from sklearn.pipeline import Pipeline

from delay_ews.db import connect
from delay_ews.model.backtest import REPORTS_DIR
from delay_ews.model.calibrate import break_even_table
from delay_ews.model.candidates import chosen_xgboost
from delay_ews.model.costs import FLAG_THRESHOLD
from delay_ews.model.data import load_orders, require_all_outcomes
from delay_ews.model.evaluate import calibration_curve, probability_metrics, ranking_metrics
from delay_ews.model.split import FINAL_TEST, Period
from delay_ews.model.train import MODEL_DIR


def score_period(
    orders: pd.DataFrame, model: Pipeline, period: Period
) -> tuple[dict, pd.DataFrame, pd.DataFrame]:
    """Return the headline numbers, the break-even table and the calibration curve."""
    scored = period.scoring_rows(orders)
    is_late = scored["is_late"].to_numpy()
    probability = model.predict_proba(scored)[:, 1]
    flagged = probability > FLAG_THRESHOLD

    # For comparison only. The choice between the models is already made.
    train = period.training_rows(orders)
    boosted = chosen_xgboost().fit(train, train["is_late"]).predict_proba(scored)[:, 1]
    risks = {
        "logistic regression (shipped)": probability,
        "xgboost": boosted,
        "seller late rate": scored["seller_prior_late_rate"].to_numpy(),
    }
    summary = {
        "ranking": {name: ranking_metrics(is_late, risk) for name, risk in risks.items()},
        "probability": probability_metrics(is_late, probability),
        "flagged": {
            "threshold": FLAG_THRESHOLD,
            "share": flagged.mean(),
            "precision": is_late[flagged].mean(),
            "recall": is_late[flagged].sum() / is_late.sum(),
        },
    }
    return summary, break_even_table(is_late, probability), calibration_curve(is_late, probability)


def main(reports: Path = REPORTS_DIR) -> None:
    results = reports / "final_test.json"
    if results.exists():
        raise SystemExit(f"The final test has already been run. See {results}")
    with connect() as conn:
        require_all_outcomes(conn)
        orders = load_orders(conn, bought_before=FINAL_TEST.end)
    model = joblib.load(MODEL_DIR / "risk_model.joblib")
    version = json.loads((MODEL_DIR / "risk_model.json").read_text())["version"]

    summary, money, curve = score_period(orders, model, FINAL_TEST)
    summary = {"model": version, "run_on": str(date.today()), **summary}
    # float() because JSON cannot store numpy's own number types.
    results.write_text(json.dumps(summary, indent=2, default=float) + "\n")
    money.round(4).to_csv(reports / "final_test_break_even.csv", index=False)
    curve.round(4).to_csv(reports / "final_test_calibration_curve.csv")
    print(results.read_text())


if __name__ == "__main__":
    main()
