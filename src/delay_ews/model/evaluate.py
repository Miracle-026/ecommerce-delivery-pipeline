"""Measure how well risk scores rank orders, and whether the probabilities can be trusted."""

import math

import numpy as np
import pandas as pd
from sklearn.metrics import (
    average_precision_score,
    brier_score_loss,
    log_loss,
    roc_auc_score,
)

TOP_SHARE = 0.10  # "the riskiest 10%"


def riskiest(risk: np.ndarray, share: float = TOP_SHARE) -> np.ndarray:
    """Mark the riskiest share of orders. The older order wins a tie."""
    chosen = np.zeros(len(risk), dtype=bool)
    chosen[np.argsort(-risk, kind="stable")[: math.ceil(len(risk) * share)]] = True
    return chosen


def ranking_metrics(is_late: np.ndarray, risk: np.ndarray) -> dict[str, float]:
    is_late, risk = np.asarray(is_late), np.asarray(risk)
    top = riskiest(risk)
    late_rate = is_late.mean()
    precision = is_late[top].mean()
    return {
        "orders": len(is_late),
        "late_rate": late_rate,  # also the PR-AUC of giving every order the same risk
        "pr_auc": average_precision_score(is_late, risk),
        "roc_auc": roc_auc_score(is_late, risk),
        "top10_precision": precision,
        "top10_recall": is_late[top].sum() / is_late.sum(),
        "top10_lift": precision / late_rate,
    }


def probability_metrics(is_late: np.ndarray, probability: np.ndarray) -> dict[str, float]:
    """Lower is better for both scores. The Brier score is the mean squared error."""
    return {
        "brier": brier_score_loss(is_late, probability),
        "log_loss": log_loss(is_late, probability),
        "mean_predicted": np.mean(probability),
        "actual": np.mean(is_late),
    }


def calibration_curve(is_late: np.ndarray, probability: np.ndarray, groups: int = 10):
    """Sort orders into equal groups by risk, and compare predicted with actual in each."""
    table = pd.DataFrame({"predicted": probability, "actual": np.asarray(is_late)})
    order = table["predicted"].rank(method="first")
    group = pd.qcut(order, groups, labels=range(1, groups + 1)).rename("group")
    return table.groupby(group, observed=True).mean()
