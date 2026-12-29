"""Build the local analysis, warehouse inputs, and aggregate dashboard data."""

import argparse
from dataclasses import asdict
import json
from pathlib import Path

import pandas as pd

from credit_risk.model import CUTOFFS, LGD, REFERENCE_CUTOFF, train_and_score
from credit_risk.scenarios import ScoredLoan, approval_scenarios
from credit_risk.source import load_source, profile, segment_labels

SEGMENTS = ["repayment_band", "limit_band"]


def policy_table(scored: pd.DataFrame) -> pd.DataFrame:
    results: list[dict[str, object]] = []
    groups = [("All", "All", scored)]
    groups.extend(
        (repayment, limit, group)
        for (repayment, limit), group in scored.groupby(SEGMENTS, sort=True)
    )
    for repayment, limit, group in groups:
        loans = (
            ScoredLoan(int(outcome), float(probability), float(exposure))
            for outcome, probability, exposure in group[["defaulted", "pd", "limit_bal"]]
            .itertuples(index=False, name=None)
        )
        for policy in approval_scenarios(loans, CUTOFFS, LGD):
            results.append({
                "repayment_band": repayment, "limit_band": limit,
                **asdict(policy), "approval_rate": policy.approval_rate,
                "approved_event_rate": policy.approved_event_rate,
            })
    return pd.DataFrame(results)


def subgroup_table(scored: pd.DataFrame) -> pd.DataFrame:
    audit = scored.assign(
        sex_label=scored["sex"].map({1: "Male", 2: "Female"}).fillna("Unclassified"),
        age_band=pd.cut(
            scored["age"], [0, 30, 45, 60, float("inf")], right=False,
            labels=["Under 30", "30 to 44", "45 to 59", "60 and above"],
        ),
        flagged=scored["pd"] >= REFERENCE_CUTOFF,
    )
    rows = []
    for dimension in ("sex_label", "age_band"):
        for label, group in audit.groupby(dimension, observed=True):
            if len(group) < 100:
                continue
            cases = group.loc[group["defaulted"] == 1]
            controls = group.loc[group["defaulted"] == 0]
            rows.append({
                "dimension": dimension, "group": label, "n": len(group),
                "observed_event_rate": group["defaulted"].mean(), "mean_pd": group["pd"].mean(),
                "flag_rate": group["flagged"].mean(), "recall": cases["flagged"].mean(),
                "false_positive_rate": controls["flagged"].mean(),
            })
    return pd.DataFrame(rows)


def run(source: Path, output: Path, summaries: Path, *, download: bool) -> None:
    raw = load_source(source, download=download)
    output.mkdir(parents=True, exist_ok=True)
    summaries.mkdir(parents=True, exist_ok=True)
    data = segment_labels(raw)
    result = train_and_score(data)
    raw.to_csv(output / "applications.csv", index=False)
    result.scored[["id", "pd"]].sort_values("id").to_csv(
        output / "holdout_probabilities.csv", index=False, float_format="%.17g",
    )
    portfolio = (
        data.groupby(SEGMENTS, as_index=False)
        .agg(accounts=("id", "size"), defaults=("defaulted", "sum"), credit_limit_ntd=("limit_bal", "sum"))
    )
    risk = (
        result.scored.groupby([*SEGMENTS, "risk_band"], as_index=False)
        .agg(
            accounts=("id", "size"), defaults=("defaulted", "sum"),
            credit_limit_ntd=("limit_bal", "sum"), expected_loss_ntd=("expected_loss_ntd", "sum"),
            pd_sum=("pd", "sum"),
        )
    )
    tables = {
        "portfolio": portfolio, "risk": risk, "cutoffs": policy_table(result.scored),
        "model_metrics": result.metrics, "calibration": result.calibration,
        "feature_importance": result.importance, "subgroup_audit": subgroup_table(result.scored),
    }
    for name, table in tables.items():
        table.to_csv(summaries / f"{name}.csv", index=False)
    (summaries / "profile.json").write_text(
        json.dumps({"profile": profile(raw), "splits": result.splits}, indent=2) + "\n",
        encoding="utf-8",
    )
    print(f"Validated {len(raw):,} UCI rows and evaluated {len(result.scored):,} held-out accounts.")
    print(result.metrics.round(4).to_string(index=False))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=Path("data/raw/uci-credit-card-default.zip"))
    parser.add_argument("--local-output", type=Path, default=Path("data/local"))
    parser.add_argument("--summary-output", type=Path, default=Path("data/summary"))
    parser.add_argument("--download", action="store_true", help="Fetch the pinned official ZIP if missing.")
    arguments = parser.parse_args()
    run(arguments.source, arguments.local_output, arguments.summary_output, download=arguments.download)


if __name__ == "__main__":
    main()
