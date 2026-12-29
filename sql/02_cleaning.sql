CREATE OR REPLACE TABLE `{{project}}.credit_risk.applications`
CLUSTER BY repayment_band, limit_band AS
SELECT
  id,
  defaulted,
  limit_bal,
  CASE
    WHEN pay_0 >= 2 THEN '2+ months late'
    WHEN pay_0 = 1 THEN '1 month late'
    ELSE 'No recorded delay'
  END AS repayment_band,
  CASE
    WHEN limit_bal >= 300000 THEN '300k and above'
    WHEN limit_bal >= 100000 THEN '100k to under 300k'
    ELSE 'Under 100k'
  END AS limit_band
FROM `{{project}}.credit_risk_raw.applications`;
