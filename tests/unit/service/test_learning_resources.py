"""Required engineering-input controls; these UNITDATA values are not a native profile."""

from __future__ import annotations

import pytest

from trader.sys.service.learning_resources import (
    NativeLearningAdmissionOwner,
    NativeLearningResources,
    NativeLearningUnavailableError,
    require_native_learning_resources,
)
from trader.sys.service.paper_entry_recovery import EntryUsedAllocation
from trader_domain.clock import ManualClock


def entry_allocation() -> EntryUsedAllocation:
    return EntryUsedAllocation(
        max_source_bytes=262_144,
        max_audit_rows=4096,
        max_audit_bytes=8_388_608,
        max_page_rows=4,
        max_page_bytes=1_048_576,
    )


def test_absent_profile_is_explicit_unavailable_without_a_default() -> None:
    with pytest.raises(NativeLearningUnavailableError, match="RESOURCE_PROFILE_UNAVAILABLE"):
        require_native_learning_resources(None)


def test_explicit_profile_retains_original_entry_allocation() -> None:
    entry = entry_allocation()
    resources = NativeLearningResources(entry_used=entry, budget_ms=37, batch_limit=4)
    assert require_native_learning_resources(resources) == resources
    assert resources.entry_used == entry
    assert resources.budget_ms == 37
    assert resources.batch_limit == 4


@pytest.mark.parametrize("budget_ms", [0, -1, True])
def test_invalid_time_allocation_is_not_a_fallback(budget_ms: int) -> None:
    with pytest.raises(NativeLearningUnavailableError, match="TIME_ALLOCATION_REQUIRED"):
        NativeLearningResources(entry_used=entry_allocation(), budget_ms=budget_ms, batch_limit=1)


@pytest.mark.parametrize("batch_limit", [0, 1001, True])
def test_original_batch_wire_bounds_and_integer_kind_remain(batch_limit: int) -> None:
    with pytest.raises(NativeLearningUnavailableError, match="BATCH_ALLOCATION_REQUIRED"):
        NativeLearningResources(
            entry_used=entry_allocation(), budget_ms=37, batch_limit=batch_limit
        )


def test_native_admission_born_once_from_mono_and_unaffected_by_raw_utc_backstep() -> None:
    clock = ManualClock(1_000_000_000, start_monotonic_ns=50)
    resources = NativeLearningResources(entry_used=entry_allocation(), budget_ms=37, batch_limit=4)
    admit = NativeLearningAdmissionOwner(clock, resources)
    first = admit()
    assert first.deadline_ns == 37_000_050
    assert first.limit == 4
    clock.step_utc_ns(-900_000_000)
    assert admit() == first
    clock.advance_ns(11)
    second = admit()
    assert second.deadline_ns == 37_000_061
    assert first.deadline_ns == 37_000_050
