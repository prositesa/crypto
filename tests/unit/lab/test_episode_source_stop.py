"""Original processing stops at the actual episode-source boundary retain their class.

All observations/registration are declared synthetic DATA. Original risk and
native acceptance run unchanged; the observer delegates the original source
configuration and the stop predicate reads the actual public financial prefix.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from tests.unit.lab.management_case import management_entry_case
from tests.unit.lab.test_backtest_runner import PROCESSING_DEADLINE
from trader_domain.clock import ManualClock
from trader_domain.exchange_models import OrderStatus
from trader_domain.latency_model import Profile
from trader_lab.finance import ReferenceFinance
from trader_lab.runner import RunnerCancelledError, RunnerDeadlineError

if TYPE_CHECKING:
    from collections.abc import Callable

    from trader_lab.finance import ReferenceFinanceSnapshot
    from trader_lab.runner import KernelResult


def _assert_completed_native_prefix(
    result: KernelResult, original: ReferenceFinanceSnapshot
) -> None:
    assert result.answer.verdict == original.accepted[0].verdict
    assert result.answer.approval == original.accepted[0].approval
    assert result.execution_gap is not None
    assert result.financial is not None
    assert result.financial.engine.orders == original.engine.orders
    assert result.financial.engine.fills == ()
    assert result.financial.engine.quantity == 0
    assert result.financial.episode_entries == original.episode_entries
    assert original.accepted[0].dispatch is result.dispatch
    assert original.accepted[0].dispatch is not None
    assert original.accepted[0].dispatch.request.envelope is not None
    assert original.engine.orders[0].request.envelope is None
    assert original.engine.orders[0].status is OrderStatus.NEW


@pytest.mark.parametrize("stop", ["cancel", "deadline"])
@pytest.mark.parametrize("boundary", ["before-base", "after-base", "after-stress"])
def test_source_checkpoint_keeps_real_stop_current_kernel_and_native_prefix(
    stop: str, boundary: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    finance: ReferenceFinance | None = None
    processing = ManualClock(0)
    fired = False
    configure = ReferenceFinance.configure_episode_sources

    def observe(
        self: ReferenceFinance, max_source_bytes: int, checkpoint: Callable[[], None]
    ) -> None:
        nonlocal finance
        finance = self
        configure(self, max_source_bytes, checkpoint)

    def cancelled() -> bool:
        nonlocal fired
        if finance is None or fired:
            return False
        base, stress = finance.snapshots()
        target = stress if boundary == "after-stress" else base
        ready = (
            bool(target.episode_decisions) and not target.accepted and not target.engine.orders
            if boundary == "before-base"
            else bool(target.accepted) and bool(target.engine.orders)
        )
        if not ready:
            return False
        fired = True
        if stop == "cancel":
            return True
        processing.advance_ns(PROCESSING_DEADLINE - processing.monotonic_ns())
        return False

    monkeypatch.setattr(ReferenceFinance, "configure_episode_sources", observe)
    error_type = RunnerCancelledError if stop == "cancel" else RunnerDeadlineError
    with pytest.raises(error_type) as caught:
        management_entry_case(
            episode_source_bytes=16 * 1024 * 1024,
            processing_clock=processing,
            cancelled=cancelled,
        )
    assert isinstance(caught.value, RunnerCancelledError | RunnerDeadlineError)
    assert fired
    assert finance is not None
    snapshots = finance.snapshots()
    assert caught.value.finance == snapshots
    expected = (
        ()
        if boundary == "before-base"
        else ((Profile.BASE, Profile.STRESS) if boundary == "after-stress" else (Profile.BASE,))
    )
    assert tuple(result.profile for result in caught.value.completed) == expected
    for result in caught.value.completed:
        original = next(row for row in snapshots if row.profile is result.profile)
        _assert_completed_native_prefix(result, original)
    if boundary == "before-base":
        assert snapshots[0].accepted == ()
        assert snapshots[0].engine.orders == ()
        assert len(snapshots[0].episode_decisions) == 1
    target = snapshots[1] if boundary == "after-stress" else snapshots[0]
    assert target.episode_entries == ()
    assert all(not row.engine.fills and not row.engine.algos for row in snapshots)
    if boundary == "after-stress":
        assert len(snapshots[0].episode_entries) == 1
        assert snapshots[0].episode_entries[0].first_entry_fill_ns is None
    assert finance.clock.now_utc_ns() == snapshots[0].episode_decisions[0].fire_available_ns
