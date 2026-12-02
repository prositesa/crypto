"""Real hot-priority/lease state transitions; no stream attachment or financial admission claim."""

from typing import Any

import pytest

from trader.marketdata.watch import (
    WatchControl,
    WatchLease,
    WatchPriority,
    WatchRefusalReason,
    WatchRefused,
)


class AdditionBudget:
    """An explicit caller coordinator; policy neither reads a clock nor invents/refunds tokens."""

    def __init__(self, permits: int) -> None:
        self.remaining = permits
        self.calls: list[str] = []

    def admit(self, symbol: str) -> bool:
        self.calls.append(symbol)
        if self.remaining == 0:
            return False
        self.remaining -= 1
        return True


def acquire(
    control: WatchControl,
    symbol: str,
    priority: WatchPriority = WatchPriority.HOT_RANK,
    *,
    owner: str = "scout",
    reason: str = "ranked",
) -> WatchLease:
    result = control.watch(symbol, priority, reason, owner=owner)
    assert isinstance(result, WatchLease)
    return result


def test_watch_original_priority_order_controls_membership_and_diff_book_candidates() -> None:
    budget = AdditionBudget(6)
    control = WatchControl(max_symbols=6, admit_add=budget.admit)
    for symbol, priority in (
        ("RANK", WatchPriority.HOT_RANK),
        ("ALARM", WatchPriority.HOT_ALARM),
        ("REF", WatchPriority.REFERENCE),
        ("USER", WatchPriority.PIN_USER),
        ("PLAN", WatchPriority.PIN_PLAN),
        ("HELD", WatchPriority.PIN_HELD),
    ):
        acquire(control, symbol, priority)
    assert control.hot_symbols == ("HELD", "PLAN", "USER", "REF", "ALARM", "RANK")
    assert control.diff_book_symbols == ("HELD", "PLAN")
    # This is a requested candidate set, not a change to original LocalBook's allocation cap.
    assert sum(member.leases for member in control.members) == 6


@pytest.mark.parametrize("capacity", [1, 40, 50, 100])
def test_watch_uses_the_explicit_original_setting_range_without_a_production_default(
    capacity: int,
) -> None:
    budget = AdditionBudget(capacity + 1)
    control = WatchControl(max_symbols=capacity, admit_add=budget.admit)
    leases = [acquire(control, f"S{i}") for i in range(capacity)]
    refused = control.watch("S_NEW", WatchPriority.HOT_RANK, "same tier", owner="scout")
    assert refused == WatchRefused("S_NEW", WatchRefusalReason.CAPACITY)
    assert all(lease.active for lease in leases)
    assert len(control.hot_symbols) == capacity
    assert len(budget.calls) == capacity  # Invalid capacity decision never spends churn budget.


def test_watch_capacity_ejects_only_a_strictly_lower_unpinned_tier_and_keeps_pins() -> None:
    control = WatchControl(max_symbols=4, admit_add=AdditionBudget(6).admit)
    held = acquire(control, "HELD", WatchPriority.PIN_HELD)
    plan = acquire(control, "PLAN", WatchPriority.PIN_PLAN)
    user = acquire(control, "USER", WatchPriority.PIN_USER)
    rank = acquire(control, "RANK")
    reference = acquire(control, "REF", WatchPriority.REFERENCE)
    assert reference.evicted == ("RANK",)
    assert not rank.active
    assert held.active
    assert plan.active
    assert user.active
    alarm = control.watch("ALARM", WatchPriority.HOT_ALARM, "alarm", owner="surge")
    assert alarm == WatchRefused("ALARM", WatchRefusalReason.CAPACITY)
    assert control.hot_symbols == ("HELD", "PLAN", "USER", "REF")


def test_watch_full_pin_capacity_is_explicit_failure_without_shedding_or_budget_consumption() -> (
    None
):
    budget = AdditionBudget(3)
    control = WatchControl(max_symbols=2, admit_add=budget.admit)
    first = acquire(control, "HELD", WatchPriority.PIN_HELD)
    second = acquire(control, "PLAN", WatchPriority.PIN_PLAN)
    refused = control.watch("NEW_HELD", WatchPriority.PIN_HELD, "new position", owner="positions")
    assert refused == WatchRefused("NEW_HELD", WatchRefusalReason.CAPACITY)
    assert first.active
    assert second.active
    assert budget.calls == ["HELD", "PLAN"]


def test_watch_multiple_real_owners_share_a_symbol_and_release_only_their_own_reference() -> None:
    budget = AdditionBudget(1)
    control = WatchControl(max_symbols=1, admit_add=budget.admit)
    first = acquire(control, "BTCUSDT", owner="scout")
    second = acquire(control, "BTCUSDT", WatchPriority.REFERENCE, owner="btc", reason="reference")
    assert control.members[0].leases == 2
    assert budget.calls == ["BTCUSDT"]
    assert control.unwatch(second)
    assert not control.unwatch(second)
    assert first.active
    assert control.members[0].priority is WatchPriority.HOT_RANK
    assert control.unwatch(first)
    assert control.hot_symbols == ()


def test_watch_pin_and_unpin_are_idempotent_and_restore_the_actual_original_priority() -> None:
    control = WatchControl(max_symbols=1, admit_add=AdditionBudget(1).admit)
    lease = acquire(control, "BTCUSDT", WatchPriority.HOT_ALARM)
    assert control.pin(lease, WatchPriority.PIN_PLAN)
    assert not control.pin(lease, WatchPriority.PIN_PLAN)
    assert control.pin(lease, WatchPriority.PIN_HELD)
    assert control.members[0].leases == 1
    assert control.diff_book_symbols == ("BTCUSDT",)
    with pytest.raises(ValueError, match="demote"):
        control.pin(lease, WatchPriority.PIN_USER)
    with pytest.raises(ValueError, match="explicit unpin"):
        control.unwatch(lease)
    assert control.unpin(lease)
    assert not control.unpin(lease)
    assert lease.active
    assert lease.priority is WatchPriority.HOT_ALARM
    assert not control.diff_book_symbols


def test_watch_releasing_an_original_pin_does_not_release_another_owners_interest() -> None:
    control = WatchControl(max_symbols=1, admit_add=AdditionBudget(1).admit)
    pin = acquire(control, "BTCUSDT", WatchPriority.PIN_PLAN, owner="plan", reason="admitted plan")
    rank = acquire(control, "BTCUSDT")
    assert control.unpin(pin)
    assert not control.unpin(pin)
    assert not pin.active
    assert rank.active
    assert control.hot_symbols == ("BTCUSDT",)
    assert control.members[0].leases == 1


def test_watch_rate_refusal_has_no_partial_eviction_and_shared_symbol_needs_no_new_token() -> None:
    budget = AdditionBudget(1)
    control = WatchControl(max_symbols=1, admit_add=budget.admit)
    old = acquire(control, "OLD")
    refused = control.watch("NEW", WatchPriority.REFERENCE, "reference", owner="btc")
    assert refused == WatchRefused("NEW", WatchRefusalReason.RATE_LIMIT)
    assert old.active
    assert control.hot_symbols == ("OLD",)
    stronger_same = acquire(
        control, "OLD", WatchPriority.PIN_HELD, owner="positions", reason="held"
    )
    assert stronger_same.active
    assert budget.calls == ["OLD", "NEW"]
    assert control.members[0].leases == 2


def test_watch_evicted_old_handle_cannot_release_a_later_real_membership_of_the_same_symbol() -> (
    None
):
    control = WatchControl(max_symbols=1, admit_add=AdditionBudget(3).admit)
    old = acquire(control, "BTCUSDT")
    replacement = acquire(control, "ETHUSDT", WatchPriority.REFERENCE)
    assert not old.active
    assert control.unwatch(replacement)
    new = acquire(control, "BTCUSDT")
    assert not control.unwatch(old)
    assert new.active
    assert control.members[0].leases == 1


def test_watch_callback_reentry_cannot_publish_a_stale_eviction_or_drop_the_old_reference() -> None:
    control: WatchControl
    old: WatchLease

    def admit(symbol: str) -> bool:
        if symbol == "NEW":
            with pytest.raises(RuntimeError, match="already in progress"):
                control.unwatch(old)
            with pytest.raises(RuntimeError, match="already in progress"):
                control.watch("OTHER", WatchPriority.PIN_HELD, "reentrant", owner="positions")
            assert control.hot_symbols == ("OLD",)
        return True

    control = WatchControl(max_symbols=1, admit_add=admit)
    old = acquire(control, "OLD")
    new = acquire(control, "NEW", WatchPriority.REFERENCE)
    assert new.evicted == ("OLD",)
    assert not old.active
    assert control.hot_symbols == ("NEW",)


def test_watch_callback_error_preserves_state_and_releases_the_mutation_scope() -> None:
    def admit(symbol: str) -> bool:
        if symbol == "FAIL":
            raise RuntimeError("coordinator failed")
        return True

    control = WatchControl(max_symbols=1, admit_add=admit)
    old = acquire(control, "OLD")
    with pytest.raises(RuntimeError, match="coordinator failed"):
        control.watch("FAIL", WatchPriority.PIN_HELD, "failure", owner="positions")
    assert old.active
    assert control.hot_symbols == ("OLD",)
    new = acquire(control, "NEW", WatchPriority.REFERENCE)
    assert new.active


def test_watch_handle_is_bound_to_the_actual_control_lifetime() -> None:
    first = WatchControl(max_symbols=1, admit_add=AdditionBudget(1).admit)
    second = WatchControl(max_symbols=1, admit_add=AdditionBudget(1).admit)
    lease = acquire(first, "BTCUSDT")
    other = acquire(second, "BTCUSDT")
    with pytest.raises(ValueError, match="another watch control"):
        first.unwatch(other)
    assert lease.active
    assert other.active
    assert first.unwatch(lease)
    assert other.active


@pytest.mark.parametrize("capacity", [0, -1, 101, True, 1.5])
def test_watch_invalid_capacity_is_refused(capacity: Any) -> None:
    with pytest.raises(ValueError, match=r"1\.\.100"):
        WatchControl(max_symbols=capacity, admit_add=AdditionBudget(1).admit)


@pytest.mark.parametrize(
    ("symbol", "reason", "owner"),
    [("", "ranked", "scout"), ("BTCUSDT", "", "scout"), ("BTCUSDT", "ranked", "")],
)
def test_watch_requires_explicit_actual_symbol_reason_and_owner(
    symbol: str, reason: str, owner: str
) -> None:
    budget = AdditionBudget(1)
    control = WatchControl(max_symbols=1, admit_add=budget.admit)
    with pytest.raises(ValueError, match="nonempty"):
        control.watch(symbol, WatchPriority.HOT_RANK, reason, owner=owner)
    assert not budget.calls
    assert control.members == ()
