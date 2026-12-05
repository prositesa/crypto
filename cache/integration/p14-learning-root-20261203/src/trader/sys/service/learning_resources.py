"""Required native learning engineering inputs, never defaults or trading policy.

The original ENTRY allocation remains the one P10 DATA type. Its concrete
Core constructors validate its five resources at binding. This profile is an
explicit caller input; its existence is no calibration, HUMAN row or readiness
proof. A missing profile keeps the learning component unavailable.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from trader.learn.service import LearningAdmission
from trader.store.repos.events import MAX_EVENT_BATCH
from trader_domain.clock import NS_PER_MS

if TYPE_CHECKING:
    from trader.sys.service.paper_entry_recovery import EntryUsedAllocation
    from trader_domain.clock import Clock


class NativeLearningUnavailableError(RuntimeError):
    """An actual required resource or native borrower lifetime is unavailable."""


@dataclass(frozen=True, slots=True, kw_only=True)
class NativeLearningResources:
    entry_used: EntryUsedAllocation
    budget_ms: int
    batch_limit: int

    def __post_init__(self) -> None:
        if type(self.budget_ms) is not int or self.budget_ms < 1:
            raise NativeLearningUnavailableError("NATIVE_LEARNING_TIME_ALLOCATION_REQUIRED")
        if type(self.batch_limit) is not int or not 1 <= self.batch_limit <= MAX_EVENT_BATCH:
            raise NativeLearningUnavailableError("NATIVE_LEARNING_BATCH_ALLOCATION_REQUIRED")


def require_native_learning_resources(
    resources: NativeLearningResources | None,
) -> NativeLearningResources:
    """The real root input boundary: no fallback profile or inferred allowance."""
    if resources is None:
        raise NativeLearningUnavailableError("NATIVE_LEARNING_RESOURCE_PROFILE_UNAVAILABLE")
    return resources


class NativeLearningAdmissionOwner:
    """One Clock-bound admission for each NEW drain, not each continuation."""

    def __init__(self, clock: Clock, resources: NativeLearningResources) -> None:
        self.clock, self.resources = clock, resources

    def __call__(self) -> LearningAdmission:
        now = self.clock.monotonic_ns()
        if type(now) is not int or now < 0:
            raise NativeLearningUnavailableError("NATIVE_LEARNING_MONOTONIC_CAPTURE_REQUIRED")
        return LearningAdmission(
            deadline_ns=now + self.resources.budget_ms * NS_PER_MS,
            limit=self.resources.batch_limit,
        )
