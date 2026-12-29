WITH scored AS (
  SELECT u.repayment_band, u.limit_band, u.defaulted, u.limit_bal, p.pd
  FROM `{{project}}.credit_risk.applications` AS u
  INNER JOIN `{{project}}.credit_risk_raw.holdout_probabilities` AS p USING (id)
),
policies AS (
  SELECT
    IF(GROUPING(scored.repayment_band) = 1, 'All', scored.repayment_band) AS repayment_band,
    IF(GROUPING(scored.limit_band) = 1, 'All', scored.limit_band) AS limit_band,
    cutoff,
    COUNT(*) AS portfolio_count,
    COUNTIF(pd < cutoff) AS approved_count,
    COUNTIF(pd < cutoff AND defaulted = 1) AS approved_event_count,
    SUM(IF(pd < cutoff, limit_bal, 0)) AS approved_exposure_proxy,
    SUM(IF(pd < cutoff, pd * limit_bal * @lgd, 0.0)) AS approved_expected_loss
  FROM scored
  CROSS JOIN UNNEST(@cutoffs) AS cutoff
  GROUP BY GROUPING SETS ((cutoff, scored.repayment_band, scored.limit_band), (cutoff))
)
SELECT
  repayment_band,
  limit_band,
  cutoff,
  portfolio_count,
  approved_count,
  approved_event_count,
  approved_exposure_proxy,
  approved_expected_loss,
  SAFE_DIVIDE(approved_count, portfolio_count) AS approval_rate,
  SAFE_DIVIDE(approved_event_count, approved_count) AS approved_event_rate
FROM policies;
