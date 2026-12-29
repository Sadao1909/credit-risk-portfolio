WITH scored AS (
  SELECT
    u.repayment_band,
    u.limit_band,
    u.defaulted,
    u.limit_bal,
    p.pd,
    CASE
      WHEN p.pd >= 0.25 THEN '25% and above'
      WHEN p.pd >= 0.10 THEN '10% to under 25%'
      ELSE 'Below 10%'
    END AS risk_band
  FROM `{{project}}.credit_risk.applications` AS u
  INNER JOIN `{{project}}.credit_risk_raw.holdout_probabilities` AS p USING (id)
)
SELECT
  repayment_band,
  limit_band,
  risk_band,
  COUNT(*) AS accounts,
  COUNTIF(defaulted = 1) AS defaults,
  SUM(limit_bal) AS credit_limit_ntd,
  SUM(pd * limit_bal * @lgd) AS expected_loss_ntd,
  SUM(pd) AS pd_sum
FROM scored
GROUP BY repayment_band, limit_band, risk_band;
