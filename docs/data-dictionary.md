# Data dictionary

| Table or file | Grain and key | Fields |
| --- | --- | --- |
| `credit_risk_raw.applications` | One UCI client, unique `id` | Integer `limit_bal` in NT$, `sex`, `education`, `marriage`, `age` in years, `pay_0/pay_2…pay_6` repayment codes (September to April), `bill_amt1…6` and `pay_amt1…6` in NT$, and binary `defaulted`. |
| `credit_risk_raw.holdout_probabilities` | One held-out client, unique `id` | Integer `id` and calibrated `pd` (FLOAT64, 0–1). |
| `credit_risk.applications` | One UCI client, unique `id` | Integer `id`, `defaulted`, `limit_bal` in NT$, and text `repayment_band`, `limit_band`. |
| `portfolio.csv` | One repayment and credit limit band pairing | Counts of accounts and defaults, plus sum of credit limits in NT$. |
| `risk.csv` | One repayment, credit limit and PD band combination in the holdout | Counts of accounts and defaults, total credit limit, modeled loss in NT$, and sum of calibrated PD. |
| `cutoffs.csv` | One threshold and band pairing, plus fixed overall rows | Total holdout and approved counts, approved defaults, approval and approved-default fractions, approved exposure proxy and modeled loss in NT$. |
| `model_metrics.csv` | One model and calibration stage | ROC-AUC, KS, Brier, average precision, mean PD, observed default rate, precision and recall at 20%, and total modeled loss proxy. |
| `calibration.csv` | One model, stage and holdout probability bin | Bin-average PD and default fraction. |
| `feature_importance.csv` | One model feature | Mean and standard deviation of the drop in ROC-AUC over five permutation repeats. |
| `subgroup_audit.csv` | One holdout sex or age band with at least 100 records | Group size, event rate, mean PD, flag rate, recall and false-positive rate. |

Power BI connects the three aggregate facts to shared repayment and credit limit dimensions using single-direction filters. The cutoff table is disconnected. DAX applies the selected cutoff to the card calculations and uses the cutoff on each row of the comparison table. Power BI excludes the pre-aggregated “All” policy rows to prevent duplication.
