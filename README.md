# Credit card default and portfolio risk

Credit risk teams need to identify existing accounts that warrant review and understand the trade-off between the accounts a screening policy retains and the exposure it leaves on the books. This project compares a logistic baseline with gradient boosting and evaluates probability cutoffs on a fixed holdout.

## Findings

| Evidence | Decision to test |
| --- | --- |
| **6,636 of 30,000 accounts defaulted the next month (22.12%).** Default was 69.55% for accounts at least two months late in September (n = 3,130), versus 13.83% for accounts with no positive delay code (n = 23,182). | Test whether a recent-delinquency queue improves early contact rates using a current cohort with comparable reporting. |
| **Gradient boosting ranked risk better on 7,500 held-out accounts.** ROC-AUC was 0.7775 versus 0.7111, and KS was 0.4218 versus 0.3632. Permuting September repayment status reduced gradient boosting AUC by 0.0824 on average. | Carry the model forward as a challenger in a time-based validation. Verify the recent repayment field is available as of scoring and quantify the effect of correlated repayment history. |
| **The highest risk band held 47.4% of modeled loss and 25.2% of held-out accounts.** Its observed default rate was 49.8%. | Test a review queue for this band and estimate staffing from current volumes. The loss share depends on a 45% severity and use of credit limits for exposure. |
| **Moving from a 20% to a 25% cutoff increased the holdout approval share from 68.17% to 74.76%.** The approved group’s observed default rate rose from 11.54% to 12.79% and its modeled loss proxy moved from NT$42.40m to NT$49.95m. | Compare candidate cutoffs against a documented review capacity and loss tolerance using a newer labeled cohort. The historical scenario describes selection within this cohort. |

## Source and scope

The project uses I-Cheng Yeh’s *Default of Credit Card Clients* dataset, covering Taiwan with payment records from April through September 2005. The UCI license is CC BY 4.0. This source was approved as a substitute for the guide’s competition-restricted Home Credit data. The published data tables are derived aggregates. The pipeline downloads the exact source archive, verifies its SHA-256, and validates the workbook contract. [UCI dataset](https://doi.org/10.24432/C55S3H) · [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)

The target is the source’s next-month binary outcome. The model uses credit limits as an exposure proxy and assumes 45% loss given default. The age of the data, one outcome window, the lack of balances at default and recoveries, and the retrospective selection design limit transfer to current lending decisions. See [methodology](docs/methodology.md) and [data dictionary](docs/data-dictionary.md).

## Reproduce

From the repository root with Python 3.14:

```powershell
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe -m unittest discover -s tests -v
.venv\Scripts\python.exe -m credit_risk --download
.venv\Scripts\python.exe -m credit_risk.charts
.venv\Scripts\python.exe dashboard/build.py
```

Use a Google Cloud project with permission to create BigQuery datasets, submit jobs, and load the snapshot. Authenticate through Application Default Credentials, then run the warehouse verification. Queries use a per-job bytes cap and bypass the query cache for the projection benchmark. [Google Cloud authentication](https://docs.cloud.google.com/bigquery/docs/authentication/getting-started)

```powershell
.venv\Scripts\python.exe -m credit_risk.warehouse --project YOUR_PROJECT_ID --location YOUR_BIGQUERY_LOCATION
```

Open [CreditRisk.pbip](dashboard/CreditRisk.pbip) in current Power BI Desktop and refresh when prompted. The editable project imports the embedded aggregate snapshot and supports offline refresh. Regenerate the snapshot by rerunning Python and the dashboard builder.

[PBIX snapshot](dashboard/CreditRisk.pbix) · [Two-page Desktop export](dashboard/CreditRisk_Dashboard.pdf) · [Risk and cutoffs page](images/02_risk_and_cutoffs.png)

![Portfolio page from the Power BI Desktop export](images/01_portfolio.png)

![Observed delinquency, model calibration, modeled loss bands and cutoff trade-off](images/findings.png)

## Model and evidence

BigQuery reconciled 9 portfolio segments, 22 risk cells and 90 cutoff cells against Python. Power BI Desktop independently matched 17 DAX results. The four-column reporting projection reduced bytes scanned from 6,000,000 to 960,000 (84%). Both jobs reported the same billed bytes at this dataset size. [BigQuery receipt](data/summary/bigquery-evidence.json) · [Benchmark capture](images/03_bigquery_benchmark.png)

```mermaid
flowchart LR
    Raw[UCI workbook] --> Python[Python profiles and holdout scoring]
    Raw --> BQ[BigQuery source snapshot]
    Python --> Scores[Held-out probabilities]
    Scores --> BQ
    BQ --> SQL[SQL segment, band and cutoff reconciliation]
    Python --> Aggregates[Aggregate CSVs]
    Aggregates --> PBI[Power BI Import]
    Repayment[Repayment and limit dimensions] --> PBI
```

[Data profile](data/summary/profile.json) · [Model metrics](data/summary/model_metrics.csv) · [Cutoff table](data/summary/cutoffs.csv) · [Subgroup audit](data/summary/subgroup_audit.csv) · [Executive brief](docs/executive-brief.md) · [Validation status](docs/validation.md)
