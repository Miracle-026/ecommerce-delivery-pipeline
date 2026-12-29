"""Measure how well a list of risk scores ranks orders."""

import math

import numpy as np
from sklearn.metrics import average_precision_score, roc_auc_score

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
