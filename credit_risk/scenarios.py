"""Held-out probability and exposure summaries for portfolio policy scenarios."""

from collections.abc import Iterable
from dataclasses import dataclass
from math import fsum, isfinite


@dataclass(frozen=True)
class ScoredLoan:
    observed_event: int
    probability: float
    exposure_proxy: float

    def __post_init__(self) -> None:
        if self.observed_event not in (0, 1):
            raise ValueError("The observed outcome must be binary.")
        if not 0 <= self.probability <= 1:
            raise ValueError("The predicted probability must be in [0, 1].")
        if not isfinite(self.exposure_proxy) or self.exposure_proxy < 0:
            raise ValueError("The exposure proxy must be finite and nonnegative.")


@dataclass(frozen=True)
class ApprovalScenario:
    cutoff: float
    portfolio_count: int
    approved_count: int
    approved_event_count: int
    approved_exposure_proxy: float
    approved_expected_loss: float

    @property
    def approval_rate(self) -> float:
        return self.approved_count / self.portfolio_count

    @property
    def approved_event_rate(self) -> float | None:
        if self.approved_count == 0:
            return None
        return self.approved_event_count / self.approved_count


def approval_scenarios(
    scored: Iterable[ScoredLoan],
    cutoffs: Iterable[float],
    loss_given_default: float,
) -> tuple[ApprovalScenario, ...]:
    """Summarize a strict probability < cutoff policy on a fixed holdout."""
    if not 0 <= loss_given_default <= 1:
        raise ValueError("Loss given default must be in [0, 1].")
    portfolio = tuple(scored)
    if not portfolio:
        raise ValueError("Approval rates require a nonempty holdout.")

    results: list[ApprovalScenario] = []
    for cutoff in cutoffs:
        if not 0 <= cutoff <= 1:
            raise ValueError("The cutoff must be in [0, 1].")
        approved = [loan for loan in portfolio if loan.probability < cutoff]
        results.append(
            ApprovalScenario(
                cutoff=cutoff,
                portfolio_count=len(portfolio),
                approved_count=len(approved),
                approved_event_count=sum(loan.observed_event for loan in approved),
                approved_exposure_proxy=fsum(loan.exposure_proxy for loan in approved),
                approved_expected_loss=fsum(
                    loan.probability * loss_given_default * loan.exposure_proxy
                    for loan in approved
                ),
            )
        )
    return tuple(results)
