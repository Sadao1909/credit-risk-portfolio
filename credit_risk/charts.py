"""Render publication-ready charts from checked-in aggregate evidence."""

from pathlib import Path

import matplotlib.pyplot as plt
from matplotlib.ticker import PercentFormatter
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
SUMMARY = ROOT / "data" / "summary"
IMAGES = ROOT / "images"
NAVY, BLUE, AMBER, SLATE = "#172B4D", "#2563EB", "#B45309", "#64748B"


def main() -> None:
    IMAGES.mkdir(exist_ok=True)
    plt.rcParams.update({
        "font.family": "DejaVu Sans", "text.color": NAVY, "axes.labelcolor": NAVY,
        "xtick.color": SLATE, "ytick.color": SLATE, "axes.spines.top": False,
        "axes.spines.right": False, "axes.spines.left": False,
        "axes.edgecolor": "#DDE4ED", "axes.titleweight": "bold",
    })
    portfolio = pd.read_csv(SUMMARY / "portfolio.csv").groupby("repayment_band").sum(numeric_only=True)
    portfolio = portfolio.loc[["No recorded delay", "1 month late", "2+ months late"]]
    reliability = pd.read_csv(SUMMARY / "calibration.csv")
    risk = pd.read_csv(SUMMARY / "risk.csv").groupby("risk_band").sum(numeric_only=True)
    risk = risk.loc[["Below 10%", "10% to under 25%", "25% and above"]]
    cutoffs = pd.read_csv(SUMMARY / "cutoffs.csv").query("repayment_band == 'All'")

    fig, axes = plt.subplots(2, 2, figsize=(13, 8), layout="constrained")
    fig.suptitle("Credit card default in Taiwan", fontsize=22, fontweight="bold", x=0.02, ha="left")
    account, calibration, bands, policy = axes.flatten()
    rates = portfolio["defaults"] / portfolio["accounts"]
    marks = account.barh(portfolio.index, rates, color=[SLATE, BLUE, AMBER], height=0.5)
    account.bar_label(marks, labels=[
        f"{rate:.1%}  (n={count:,})" for rate, count in zip(rates, portfolio["accounts"], strict=True)
    ], padding=5, color=NAVY, fontsize=9)
    account.invert_yaxis()
    account.set(xlim=(0, 1), xlabel="Next-month default rate")
    account.xaxis.set_major_formatter(PercentFormatter(1))
    account.set_title("How did defaults vary by September status?", loc="left")

    for name, color in (("LogisticRegression", SLATE), ("HistGradientBoosting", BLUE)):
        points = reliability.loc[(reliability["model"] == name) & (reliability["probability"] == "Calibrated")]
        label = "Logistic regression" if name == "LogisticRegression" else "Gradient boosting"
        calibration.plot(points["mean_pd"], points["default_rate"], marker="o", color=color, label=label)
    calibration.plot([0, 0.8], [0, 0.8], linestyle="--", color="#ABB7C8", label="Perfect calibration")
    calibration.set(xlabel="Mean calibrated PD", ylabel="Observed rate", xlim=(0, 0.8), ylim=(0, 0.8))
    calibration.xaxis.set_major_formatter(PercentFormatter(1))
    calibration.yaxis.set_major_formatter(PercentFormatter(1))
    calibration.legend(frameon=False, loc="upper left", fontsize=8)
    calibration.set_title("How closely did PD track observed default?", loc="left")

    loss = risk["expected_loss_ntd"] / 1_000_000
    marks = bands.barh(risk.index, loss, color=[SLATE, BLUE, AMBER], height=0.5)
    bands.bar_label(marks, labels=[
        f"{value:.1f}  (n={count:,})" for value, count in zip(loss, risk["accounts"], strict=True)
    ], padding=5, color=NAVY, fontsize=9)
    bands.invert_yaxis()
    bands.set(xlim=(0, 60), xlabel="Modeled loss proxy (NT$ millions)")
    bands.set_title("Where was modeled loss concentrated?", loc="left")

    policy.plot(cutoffs["approval_rate"], cutoffs["approved_expected_loss"] / 1_000_000,
                color=BLUE, marker="o")
    for threshold in (0.20, 0.25):
        row = cutoffs.loc[cutoffs["cutoff"] == threshold].iloc[0]
        policy.annotate(f"{threshold:.0%} PD cutoff",
                        (row["approval_rate"], row["approved_expected_loss"] / 1_000_000),
                        xytext=(-80, 8 if threshold == 0.25 else -18), textcoords="offset points",
                        fontsize=9, color=AMBER)
    policy.set(xlabel="Approval share", ylabel="Approved loss proxy (NT$ millions)")
    policy.xaxis.set_major_formatter(PercentFormatter(1))
    policy.set_title("What was the cutoff trade-off?", loc="left")
    fig.savefig(IMAGES / "findings.png", dpi=160, facecolor="white")
    plt.close(fig)


if __name__ == "__main__":
    main()
