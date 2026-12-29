# Credit card default and portfolio risk

An early review team needs to see where repayment difficulty concentrates and compare the volume and risk of different screening thresholds. The historical UCI Taiwan snapshot includes 30,000 accounts, with 7,500 held out for probability and cutoff evaluation.

1. **Recent delinquency differentiated historical default.** Accounts at least two months behind in September defaulted at 69.55% (2,177 of 3,130). Accounts without a positive September delay code defaulted at 13.83% (3,207 of 23,182). Test a recent-delinquency contact queue on a contemporary cohort and measure contact and repayment outcomes.
2. **Gradient boosting improved rank discrimination.** Holdout ROC-AUC was 0.7775 versus 0.7111 for logistic regression. The most informative individual feature by permutation was September repayment status. Retain the logistic baseline and test the challenger on a newer vintage before using its probabilities.
3. **The cutoff moved volume and modeled loss together.** A cutoff of 20% retained 5,113 accounts at NT$42.40m of modeled loss. At 25%, the policy retained 5,607 accounts at NT$49.95m. Assess those scenarios against current review capacity and appetite using realized loss inputs.

The UCI outcome is next-month default. The modeled loss proxy multiplies calibrated probability, recorded credit limit, and an assumed 45% loss severity. The Taiwan 2005 snapshot supports within-cohort comparisons, and contemporary validation is required for operational use. [UCI data and attribution](https://doi.org/10.24432/C55S3H)
