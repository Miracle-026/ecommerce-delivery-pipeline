"""Compare models on the three backtests. Every run is saved in MLflow and in reports/.

To browse the runs: uv run mlflow ui --backend-store-uri sqlite:///mlflow.db
"""

import os
from collections.abc import Callable
from pathlib import Path

import mlflow
import pandas as pd

from delay_ews.db import connect
from delay_ews.model.candidates import logistic_regression, xgboost
from delay_ews.model.data import EXPERIMENTAL, NUMBERS, load_orders, require_all_outcomes
from delay_ews.model.evaluate import ranking_metrics
from delay_ews.model.split import BACKTESTS

ROOT = Path(__file__).parents[3]
REPORTS_DIR = ROOT / "reports"

# Both models get a search, so that neither loses only for lack of tuning.
# A larger alpha is a stronger pull of every weight towards zero.
LOGISTIC_SETTINGS = [{"alpha": alpha} for alpha in (1, 10, 30, 100, 300)]
XGBOOST_SETTINGS = [
    {"max_depth": depth, "min_child_weight": weight, **rest}
    for depth in (3, 4, 6)
    for weight, rest in [
        (1, {"n_estimators": 300, "learning_rate": 0.05}),
        # Larger leaves and random subsets of rows and columns: less memorising.
        (
            50,
            {
                "n_estimators": 150,
                "learning_rate": 0.05,
                "subsample": 0.8,
                "colsample_bytree": 0.8,
            },
        ),
    ]
]
# On about 5% late orders, this counts each late order roughly 19 times.
LOGISTIC_WEIGHTS = {"class_weight": "balanced"}
XGBOOST_WEIGHTS = {"scale_pos_weight": 19}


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


def run_experiment(
    orders: pd.DataFrame, model: str, change: str, build: Callable | None, params: dict
) -> pd.DataFrame:
    """Backtest one candidate and save it as one MLflow run."""
    results = backtest(orders, build)
    with mlflow.start_run(run_name=f"{model}, {change}"):
        mlflow.log_params({"model": model, "change": change, **params})
        for number, row in results.iterrows():
            for metric in ("pr_auc", "roc_auc", "top10_lift"):
                mlflow.log_metric(f"{metric}_{number + 1}", row[metric])
        mlflow.log_metric("mean_pr_auc", results["pr_auc"].mean())
        mlflow.log_metric("mean_top10_lift", results["top10_lift"].mean())
    return results.assign(model=model, change=change)


def helps(new: pd.DataFrame, old: pd.DataFrame) -> bool:
    """The rule for keeping a change: a better mean PR-AUC, and better in 2 of 3 periods."""
    gain = new["pr_auc"].to_numpy() - old["pr_auc"].to_numpy()
    return gain.mean() > 0 and (gain > 0).sum() >= 2


def search(
    orders: pd.DataFrame, model: str, build: Callable, settings: list[dict], weights: dict
) -> list[pd.DataFrame]:
    """Find the best settings, then try one change at a time on top of them.

    Returns every result. The chosen version is last, marked "chosen".
    """
    results = []
    for number, params in enumerate(settings, start=1):
        change = f"settings {number}"
        results.append(run_experiment(orders, model, change, lambda p=params: build(**p), params))
    scores = [result["pr_auc"].mean() for result in results]
    best_params = settings[scores.index(max(scores))]
    best = results[scores.index(max(scores))]

    changes = {"class weights": {**best_params, **weights}}
    for feature in EXPERIMENTAL:
        changes[f"+ {feature}"] = {**best_params, "numbers": [*NUMBERS, feature]}
    chosen = best
    for change, params in changes.items():
        result = run_experiment(orders, model, change, lambda p=params: build(**p), params)
        results.append(result)
        if helps(result, best) and result["pr_auc"].mean() > chosen["pr_auc"].mean():
            chosen = result
    print(f"{model}: chose '{chosen['change'].iloc[0]}' on top of {best_params}")
    return [*results, chosen.assign(change="chosen: " + chosen["change"])]


def main() -> None:
    os.environ["MLFLOW_DISABLE_TELEMETRY"] = "true"
    mlflow.set_tracking_uri(f"sqlite:///{ROOT / 'mlflow.db'}")
    mlflow.set_experiment("risk-model")
    with connect() as conn:
        require_all_outcomes(conn)
        orders = load_orders(conn)

    seller = run_experiment(orders, "seller late rate", "chosen: baseline", None, {})
    logistic = search(
        orders, "logistic regression", logistic_regression, LOGISTIC_SETTINGS, LOGISTIC_WEIGHTS
    )
    boosted = search(orders, "xgboost", xgboost, XGBOOST_SETTINGS, XGBOOST_WEIGHTS)

    results = pd.concat([seller, *logistic, *boosted])
    REPORTS_DIR.mkdir(exist_ok=True)
    columns = ["model", "change", *results.columns.drop(["model", "change"])]
    results[columns].round(4).to_csv(REPORTS_DIR / "backtests.csv", index=False)

    summary = results.pivot_table(
        index=["model", "change"], columns="period", values="pr_auc", sort=False
    )
    summary["mean PR-AUC"] = summary.mean(axis=1)
    lift = results.groupby(["model", "change"])["top10_lift"].mean()
    print(summary.assign(**{"mean lift": lift}).round(3).to_string())

    wins = (
        boosted[-1]["pr_auc"].to_numpy()
        > pd.concat([seller["pr_auc"], logistic[-1]["pr_auc"]], axis=1).max(axis=1).to_numpy()
    ).sum()
    print(f"G2: XGBoost beats both baselines in {wins} of 3 periods")


if __name__ == "__main__":
    main()
