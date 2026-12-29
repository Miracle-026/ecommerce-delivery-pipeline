"""Score every candidate on the three backtests and save the results."""

from collections.abc import Callable
from pathlib import Path

import pandas as pd

from delay_ews.db import connect
from delay_ews.model.candidates import logistic_regression
from delay_ews.model.data import load_orders, require_all_outcomes
from delay_ews.model.evaluate import ranking_metrics
from delay_ews.model.split import BACKTESTS

REPORTS_DIR = Path(__file__).parents[3] / "reports"


def backtest(orders: pd.DataFrame, build: Callable | None) -> pd.DataFrame:
    """Return one row of metrics per period. Without a model, rank by seller late rate."""
    rows = []
    for period in BACKTESTS:
        scored = period.scoring_rows(orders)
        if build is None:
            risk = scored["seller_prior_late_rate"].to_numpy()
        else:
            train = period.training_rows(orders)
            model = build().fit(train, train["is_late"])
            risk = model.predict_proba(scored)[:, 1]
        rows.append({"period": period.name, **ranking_metrics(scored["is_late"], risk)})
    return pd.DataFrame(rows)


def main() -> None:
    with connect() as conn:
        require_all_outcomes(conn)
        orders = load_orders(conn)
    candidates = {"seller late rate": None, "logistic regression": logistic_regression}
    results = pd.concat(
        [backtest(orders, build).assign(model=name) for name, build in candidates.items()]
    ).set_index(["model", "period"])
    REPORTS_DIR.mkdir(exist_ok=True)
    results.round(4).to_csv(REPORTS_DIR / "backtests.csv")
    print(results.round(3).to_string())


if __name__ == "__main__":
    main()
