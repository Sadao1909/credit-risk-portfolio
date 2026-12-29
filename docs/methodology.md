# Methodology

## Scope and grain

Each UCI workbook row represents a distinct anonymized credit card client. The analysis has 30,000 clients and 25 columns, including the ID and target. The one-to-one holdout score join uses that ID. The loan application fields in the original guide have no equivalent in this source. Recent repayment status and credit limit replace contract and income segments. The snapshot has one outcome period, so the fact has no partitioning date. The analytical BigQuery table clusters by the two reporting segments.

## Cleaning and policy definitions

| Check | Rule and observed effect |
| --- | --- |
| Header | Read the second workbook row as the header. Normalize 25 names and rename the target to `defaulted`. |
| IDs | 30,000 unique IDs. Preserve 35 rows with identical non-ID values because the source assigns different IDs. |
| Nulls and types | Each column has zero missing values in the pinned workbook. Validate integer inputs, positive credit limits, nonnegative payment amounts, binary outcome and observed repayment status range. |
| Category codes | 345 education codes and 54 marital codes fall outside the UCI definitions. Retain the source codes in the raw layer and omit both fields from model features. Keep negative statement balances and profile them by month. |
| Repayment | Map September statuses 1 and 2–9 to one month late and two or more months late. Values −2 through 0 fall into “No recorded delay,” meaning no positive delay code. The published codebook does not fully explain distinctions within that group. The model retains raw codes. |
| Limit band | Group recorded limits below NT$100k, at least NT$100k and below NT$300k, and NT$300k or more. |
| Risk band | Calibrated PD below 10%, at least 10% and below 25%, or 25% and above. Bands are fixed before evaluation. |
| Cutoff | The historical scenario retains a held-out account when its calibrated PD is strictly below the specified threshold. Approved default rate is undefined if no accounts qualify. |
| Loss proxy | Sum PD × 45% × recorded credit limit. The limit measures available credit and may materially differ from balance at default. Recovery observations and regulatory definitions are unavailable. |

## Model development and evaluation

The seeded, stratified split uses 18,000 training accounts, 4,500 for sigmoid calibration, and 7,500 for reporting. These splits contain different IDs from one snapshot. The model excludes ID, age, sex, marital status and education. Features include the credit limit, six raw repayment status codes, six statement-balance ratios and six payment ratios, all using the credit limit as denominator. Logistic scaling fits solely on the training split. No imputation is needed for this snapshot.

Both models use the same feature set and splits. Model selection for the cutoff exhibit was declared in advance as calibrated gradient boosting. The evaluation reports ROC-AUC, average precision, one-sided KS, Brier score and precision and recall at 20% PD. Quantile reliability curves compare average predicted and observed rates by holdout bin. Sigmoid recalibration improved gradient boosting Brier from 0.1358 to 0.1357, while the logistic Brier changed from 0.1459 to 0.1470. Recalibration changes probability levels and can move approvals while preserving rank.

Permutation importance evaluates single features across five shuffles. As the six payment histories share information, the result describes this model on this sample. The aggregate subgroup audit reports base rates, mean PD, flag rates, recall and false-positive rates for groups with at least 100 held-out records. The 60+ age bin had 94 holdout observations and was suppressed by this reporting rule. This diagnostic cannot establish model fairness.

The random holdout measures performance on unseen clients from the same vintage. A temporal holdout, model monitoring, newer product vintages, policy cost inputs, drawn exposure and recoveries would be required before drawing deployment conclusions.
