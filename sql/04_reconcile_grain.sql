SELECT
  (SELECT COUNT(*) FROM `{{project}}.credit_risk_raw.applications`) AS raw_rows,
  (SELECT COUNT(DISTINCT id) FROM `{{project}}.credit_risk_raw.applications`) AS raw_ids,
  (SELECT COUNT(*) FROM `{{project}}.credit_risk.applications`) AS clean_rows,
  (SELECT COUNT(*) FROM `{{project}}.credit_risk_raw.holdout_probabilities`) AS holdout_rows,
  (SELECT COUNT(DISTINCT id) FROM `{{project}}.credit_risk_raw.holdout_probabilities`) AS holdout_ids,
  (
    SELECT COUNT(*)
    FROM `{{project}}.credit_risk_raw.holdout_probabilities` AS p
    LEFT JOIN `{{project}}.credit_risk.applications` AS u USING (id)
    WHERE u.id IS NULL OR p.pd IS NULL OR p.pd NOT BETWEEN 0 AND 1
  ) AS invalid_holdout_rows;
