"""Check policy boundaries independently of any source data."""

import unittest

from credit_risk.scenarios import ScoredLoan, approval_scenarios


class ApprovalScenarioTests(unittest.TestCase):
    def test_exact_cutoff_is_excluded_and_empty_outcome_rate_is_undefined(self) -> None:
        scores = [ScoredLoan(0, 0.05, 100.0), ScoredLoan(1, 0.12, 200.0)]
        empty, partial, full = approval_scenarios(scores, [0.05, 0.12, 0.15], 0.45)

        self.assertEqual(empty.approval_rate, 0.0)
        self.assertIsNone(empty.approved_event_rate)
        self.assertEqual(empty.approved_expected_loss, 0.0)
        self.assertEqual(partial.approval_rate, 0.5)
        self.assertEqual(partial.approved_event_rate, 0.0)
        self.assertAlmostEqual(partial.approved_expected_loss, 2.25)
        self.assertEqual(full.approved_event_rate, 0.5)
        self.assertAlmostEqual(full.approved_expected_loss, 13.05)

    def test_missing_probability_or_exposure_fails_before_aggregation(self) -> None:
        with self.assertRaises(ValueError):
            ScoredLoan(0, float("nan"), 100.0)
        with self.assertRaises(ValueError):
            ScoredLoan(1, 0.05, float("inf"))
        with self.assertRaises(ValueError):
            approval_scenarios([], [0.05], 0.45)
