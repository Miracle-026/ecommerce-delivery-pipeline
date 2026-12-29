"""Draw the charts in EVALUATION.md from the saved results. Nothing is scored here."""

import json
from pathlib import Path

import matplotlib.pyplot as plt
import pandas as pd
from matplotlib.ticker import PercentFormatter

from delay_ews.model.backtest import REPORTS_DIR, ROOT
from delay_ews.model.calibrate import CHOSEN

IMAGES_DIR = ROOT / "docs" / "images"
FINAL = "Jun-Aug 2018\n(final test)"
COLORS = {
    "logistic regression (shipped)": "#257de0",
    "xgboost": "#f47230",
    "seller late rate": "#00b894",
}
INK, GREY, GRID = "#191919", "#666666", "#e7e7e7"


def style(axis) -> None:
    axis.spines[:].set_visible(False)
    axis.tick_params(colors=GREY, length=0)
    axis.grid(axis="y", color=GRID, linewidth=1)
    axis.set_axisbelow(True)


def lift_chart(backtests: pd.DataFrame, final: dict) -> plt.Figure:
    chosen = backtests[backtests["change"].str.startswith("chosen")]
    lifts = chosen.pivot_table(index="period", columns="model", values="top10_lift", sort=False)
    lifts = lifts.rename(columns={"logistic regression": "logistic regression (shipped)"})
    lifts.loc[FINAL] = {name: row["top10_lift"] for name, row in final["ranking"].items()}

    figure, axis = plt.subplots(figsize=(8, 4.2), layout="constrained")
    style(axis)
    for number, (name, color) in enumerate(COLORS.items()):
        places = [place + (number - 1) * 0.24 for place in range(len(lifts))]
        bars = axis.bar(places, lifts[name], width=0.22, color=color, label=name)
        axis.bar_label(bars, fmt="%.1f", color=INK, padding=2, fontsize=9)
    axis.axhline(1, color=GREY, linewidth=1.5, linestyle=(0, (6, 4)))
    axis.text(3.42, 1.04, "no skill: 1.0", color=GREY, fontsize=9)
    axis.set_xlim(-0.5, 4.05)
    axis.set_ylim(0, 3.5)
    axis.set_xticks(range(len(lifts)), lifts.index)
    axis.set_title(
        "Late rate in the riskiest 10% of orders, divided by the overall late rate",
        loc="left",
        color=INK,
        fontsize=11,
    )
    figure.legend(loc="outside lower center", ncols=3, frameon=False, labelcolor=GREY)
    return figure


def calibration_chart(curves: pd.DataFrame, final: pd.DataFrame) -> plt.Figure:
    chosen = curves[curves["calibration"] == CHOSEN]
    panels = {name: curve for name, curve in chosen.groupby("period", sort=False)}
    panels[FINAL] = final

    figure, axes = plt.subplots(1, 4, figsize=(11, 3.4), sharex=True, sharey=True)
    figure.set_layout_engine("constrained")
    for axis, (name, curve) in zip(axes, panels.items(), strict=True):
        style(axis)
        axis.plot([0, 0.5], [0, 0.5], color=GREY, linewidth=1.5, linestyle=(0, (6, 4)))
        axis.plot(curve["predicted"], curve["actual"], color="#257de0", linewidth=2, marker="o")
        axis.set_title(name.replace("\n", " "), color=INK, fontsize=10)
        axis.set_xticks([0, 0.2, 0.4])
        axis.xaxis.set_major_formatter(PercentFormatter(1))
        axis.yaxis.set_major_formatter(PercentFormatter(1))
        axis.set_xlabel("Predicted", color=GREY)
    axes[0].set_ylabel("Actually late", color=GREY)
    axes[0].text(0.36, 0.4, "perfect", color=GREY, fontsize=9, ha="right")
    return figure


def main(reports: Path = REPORTS_DIR) -> None:
    final = json.loads((reports / "final_test.json").read_text())
    charts = {
        "lift": lift_chart(pd.read_csv(reports / "backtests.csv"), final),
        "calibration": calibration_chart(
            pd.read_csv(reports / "calibration_curve.csv"),
            pd.read_csv(reports / "final_test_calibration_curve.csv"),
        ),
    }
    IMAGES_DIR.mkdir(parents=True, exist_ok=True)
    for name, figure in charts.items():
        figure.savefig(IMAGES_DIR / f"{name}.png", dpi=160, metadata={"Software": None})


if __name__ == "__main__":
    main()
