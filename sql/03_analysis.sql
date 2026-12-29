SELECT
  repayment_band,
  limit_band,
  COUNT(*) AS accounts,
  COUNTIF(defaulted = 1) AS defaults,
  SUM(limit_bal) AS credit_limit_ntd
FROM `{{project}}.credit_risk.applications`
GROUP BY repayment_band, limit_band;
