"""Native per-venue rate admission tests with synthetic counters only."""

import pickle
from dataclasses import replace
from typing import cast

import pytest

from trader.adapters.base.transport import ratelimit as native_ratelimit
from trader.adapters.binance import budget as native_budget
from trader.adapters.binance.budget import WeightBudget
from trader.execution.rate import CORE_REDUCE_WEIGHT_PER_MINUTE, RateGovernor, VenueRatePolicy
from trader_domain import rate_budget as shared
from trader_domain.clock import NS_PER_S, ManualClock
from trader_domain.rate_budget import (
    BudgetRefusal,
    Lane,
    RateLimitHeaders,
    RateLimitKind,
    RateLimitReading,
    RefusalReason,
)
from trader_domain.venues import VenueId


def make_governor(
    venues: tuple[VenueId, ...] = tuple(VenueId),
) -> tuple[RateGovernor, ManualClock]:
    clock = ManualClock(0, 0)
    policies = {venue: VenueRatePolicy(10, 0.5, 2, 0.5) for venue in venues}
    return RateGovernor(policies, clock, WeightBudget), clock


def headers(
    weight: int | None = None,
    orders: int | None = None,
    malformed: tuple[str, ...] = (),
) -> RateLimitHeaders:
    readings: list[RateLimitReading] = []
    if weight is not None:
        readings.append(
            RateLimitReading(
                kind=RateLimitKind.USED_WEIGHT,
                interval_number=1,
                interval_unit="M",
                window_s=60,
                value=weight,
            )
        )
    if orders is not None:
        readings.append(
            RateLimitReading(
                kind=RateLimitKind.ORDER_COUNT,
                interval_number=1,
                interval_unit="M",
                window_s=60,
                value=orders,
            )
        )
    return RateLimitHeaders(readings=tuple(readings), malformed=malformed)


def test_policy_validation_and_missing_venue_policy() -> None:
    with pytest.raises(ValueError, match="positive integer"):
        VenueRatePolicy(0, 0.5, 2, 0.5)
    with pytest.raises(ValueError, match="fraction"):
        VenueRatePolicy(10, 0, 2, 0.5)
    with pytest.raises(ValueError, match="fraction"):
        VenueRatePolicy(10, float("nan"), 2, 0.5)
    with pytest.raises(ValueError, match="explicit venue policy"):
        RateGovernor({}, ManualClock(0, 0), WeightBudget)
    governor, _ = make_governor((VenueId.BINANCE,))
    with pytest.raises(ValueError, match="no explicit rate policy"):
        governor.admit(VenueId.OKX, Lane.EXEC, 1, counts_as_order=False)


def test_venue_weight_pools_are_independent() -> None:
    governor, _ = make_governor()
    governor.admit(VenueId.BINANCE, Lane.EXEC, 5, counts_as_order=False)
    with pytest.raises(BudgetRefusal) as refused:
        governor.admit(VenueId.BINANCE, Lane.EXEC, 1, counts_as_order=False)
    assert refused.value.reason is RefusalReason.WEIGHT_CAP
    governor.admit(VenueId.BYBIT, Lane.EXEC, 1, counts_as_order=False)
    assert governor.snapshot(VenueId.BINANCE).weight.own_in_window == 5
    assert governor.snapshot(VenueId.BYBIT).weight.own_in_window == 1
    assert governor.snapshot(VenueId.BINANCE).open_tickets == 1
    assert governor.snapshot(VenueId.BYBIT).open_tickets == 1


def test_weight_refund_restores_capacity_once() -> None:
    governor, _ = make_governor((VenueId.BINANCE,))
    first = governor.admit(VenueId.BINANCE, Lane.EXEC, 5, counts_as_order=False)
    with pytest.raises(BudgetRefusal):
        governor.admit(VenueId.BINANCE, Lane.EXEC, 1, counts_as_order=False)
    governor.refund(first)
    second = governor.admit(VenueId.BINANCE, Lane.EXEC, 1, counts_as_order=False)
    governor.refund(second)
    with pytest.raises(ValueError, match="consumed"):
        governor.refund(second)
    assert governor.snapshot(VenueId.BINANCE).weight.own_in_window == 0
    assert governor.snapshot(VenueId.BINANCE).open_tickets == 0


def test_order_cap_rolls_back_weight_admission() -> None:
    governor, _ = make_governor((VenueId.BINANCE,))
    first = governor.admit(VenueId.BINANCE, Lane.EXEC, 1, counts_as_order=True)
    with pytest.raises(BudgetRefusal) as refused:
        governor.admit(VenueId.BINANCE, Lane.EXEC, 1, counts_as_order=True)
    assert refused.value.reason is RefusalReason.WEIGHT_CAP
    snapshot = governor.snapshot(VenueId.BINANCE)
    assert snapshot.weight.own_in_window == 1
    assert snapshot.orders_used_estimate == 1
    assert snapshot.open_tickets == 1
    governor.refund(first)
    governor.admit(VenueId.BINANCE, Lane.EXEC, 1, counts_as_order=True)
    snapshot = governor.snapshot(VenueId.BINANCE)
    assert snapshot.weight.own_in_window == 1
    assert snapshot.orders_used_estimate == 1
    assert snapshot.open_tickets == 1


def test_429_protects_only_and_418_stops_everything() -> None:
    governor, clock = make_governor((VenueId.BINANCE,))
    governor.record_throttle(VenueId.BINANCE, 429, 30)
    with pytest.raises(BudgetRefusal) as refused:
        governor.admit(VenueId.BINANCE, Lane.EXEC, 1, counts_as_order=False)
    assert refused.value.reason is RefusalReason.THROTTLE_ACTIVE
    governor.admit(VenueId.BINANCE, Lane.PROTECT, 1, counts_as_order=True)
    governor.admit(VenueId.BINANCE, Lane.PROTECT, 0, counts_as_order=True)
    snapshot = governor.snapshot(VenueId.BINANCE)
    assert snapshot.weight.own_in_window == 1
    assert snapshot.orders_used_estimate == 2
    assert snapshot.open_tickets == 2
    governor.record_throttle(VenueId.BINANCE, 418, 120)
    with pytest.raises(BudgetRefusal) as refused:
        governor.admit(VenueId.BINANCE, Lane.PROTECT, 0, counts_as_order=True)
    assert refused.value.reason is RefusalReason.BAN_ACTIVE
    with pytest.raises(BudgetRefusal):
        governor.admit(VenueId.BINANCE, Lane.EXEC, 1, counts_as_order=False)
    clock.advance_ns(120 * NS_PER_S)
    governor.admit(VenueId.BINANCE, Lane.PROTECT, 0, counts_as_order=True)
    assert governor.snapshot(VenueId.BINANCE).weight.own_in_window == 0
    assert governor.snapshot(VenueId.BINANCE).open_tickets == 3


def test_copied_and_replayed_tickets_are_refused_without_mutation() -> None:
    governor, _ = make_governor((VenueId.BINANCE,))
    ticket = governor.admit(VenueId.BINANCE, Lane.EXEC, 1, counts_as_order=False)
    with pytest.raises(ValueError, match="copied"):
        governor.refund(replace(ticket))
    assert governor.snapshot(VenueId.BINANCE).open_tickets == 1
    governor.refund(ticket)
    with pytest.raises(ValueError, match="consumed"):
        governor.refund(ticket)
    with pytest.raises(ValueError, match="consumed"):
        governor.record_response(ticket, headers())
    snapshot = governor.snapshot(VenueId.BINANCE)
    assert snapshot.open_tickets == 0
    assert snapshot.weight.own_in_window == 0


def test_response_adopts_native_headers_and_closes_ticket() -> None:
    governor, _ = make_governor((VenueId.BINANCE,))
    ticket = governor.admit(VenueId.BINANCE, Lane.EXEC, 2, counts_as_order=True)
    governor.record_response(ticket, headers(weight=4, orders=1))
    snapshot = governor.snapshot(VenueId.BINANCE)
    assert snapshot.weight.observed_used == 4
    assert snapshot.orders_observed_used == 1
    assert snapshot.open_tickets == 0
    with pytest.raises(ValueError, match="consumed"):
        governor.record_response(ticket, headers())


def test_exchange_order_counter_is_bounded_and_expires() -> None:
    governor, clock = make_governor((VenueId.BINANCE,))
    ticket = governor.admit(VenueId.BINANCE, Lane.EXEC, 1, counts_as_order=True)
    governor.record_response(ticket, headers(orders=3))
    snapshot = governor.snapshot(VenueId.BINANCE)
    assert snapshot.orders_used_estimate == 3
    assert snapshot.orders_observed_used == 3
    with pytest.raises(BudgetRefusal):
        governor.admit(VenueId.BINANCE, Lane.EXEC, 1, counts_as_order=True)
    clock.advance_ns(60 * NS_PER_S)
    governor.admit(VenueId.BINANCE, Lane.EXEC, 1, counts_as_order=True)
    snapshot = governor.snapshot(VenueId.BINANCE)
    assert snapshot.orders_observed_used is None
    assert snapshot.orders_used_estimate == 1
    assert snapshot.open_tickets == 1


def test_missing_and_malformed_headers_keep_local_accounting() -> None:
    governor, _ = make_governor((VenueId.BINANCE,))
    first = governor.admit(VenueId.BINANCE, Lane.EXEC, 1, counts_as_order=True)
    governor.record_response(first, headers(malformed=("x-mbx-used-weight-1m",)))
    snapshot = governor.snapshot(VenueId.BINANCE)
    assert snapshot.weight.unreadable_weight_headers == 1
    assert snapshot.weight.missing_weight_headers == 0
    assert snapshot.weight.own_in_window == 1
    second = governor.admit(VenueId.BINANCE, Lane.EXEC, 1, counts_as_order=False)
    governor.record_response(second, headers())
    snapshot = governor.snapshot(VenueId.BINANCE)
    assert snapshot.weight.unreadable_weight_headers == 1
    assert snapshot.weight.missing_weight_headers == 1
    assert snapshot.weight.own_in_window == 2
    assert snapshot.open_tickets == 0


def test_foreign_governor_cannot_consume_ticket() -> None:
    owner, _ = make_governor((VenueId.BINANCE,))
    foreign, _ = make_governor((VenueId.BINANCE,))
    ticket = owner.admit(VenueId.BINANCE, Lane.EXEC, 1, counts_as_order=False)
    with pytest.raises(ValueError, match="foreign"):
        foreign.refund(ticket)
    with pytest.raises(ValueError, match="consumed"):
        foreign.record_response(ticket, headers())
    assert owner.snapshot(VenueId.BINANCE).open_tickets == 1
    owner.record_response(ticket, headers())
    assert owner.snapshot(VenueId.BINANCE).open_tickets == 0
    assert foreign.snapshot(VenueId.BINANCE).weight.own_in_window == 0


def test_invalid_admission_does_not_create_ticket() -> None:
    governor, _ = make_governor((VenueId.BINANCE,))
    for venue, lane, weight, counts_as_order in (
        (VenueId.BINANCE, Lane.EXEC, 0, False),
        (VenueId.BINANCE, Lane.PROTECT, -1, True),
        (VenueId.BINANCE, Lane.EXEC, bool(1), False),
        (VenueId.BINANCE, Lane.EXEC, 1, cast("bool", 1)),
        (VenueId.BINANCE, cast("Lane", "EXEC"), 1, False),
    ):
        with pytest.raises(ValueError, match=r"weight|order accounting|native Lane"):
            governor.admit(venue, lane, weight, counts_as_order=counts_as_order)
    snapshot = governor.snapshot(VenueId.BINANCE)
    assert snapshot.open_tickets == 0
    assert snapshot.weight.own_in_window == 0


def test_response_and_throttle_inputs_are_native() -> None:
    governor, _ = make_governor((VenueId.BINANCE,))
    ticket = governor.admit(VenueId.BINANCE, Lane.EXEC, 1, counts_as_order=False)
    with pytest.raises(ValueError, match="native rate headers"):
        governor.record_response(ticket, cast("RateLimitHeaders", object()))
    with pytest.raises(ValueError, match="native rate headers"):
        governor.record_response(ticket, headers(), weight_header_reliable=cast("bool", 1))
    with pytest.raises(ValueError, match="only native 418 and 429"):
        governor.record_throttle(VenueId.BINANCE, 200, None)
    with pytest.raises(ValueError, match="Retry-After"):
        governor.record_throttle(VenueId.BINANCE, 429, bool(1))
    governor.refund(ticket)
    assert governor.snapshot(VenueId.BINANCE).open_tickets == 0


def test_legacy_budget_contract_identity_and_pickle() -> None:
    assert native_budget.Lane is shared.Lane
    assert native_budget.RefusalReason is shared.RefusalReason
    assert native_budget.BudgetRefusal is shared.BudgetRefusal
    assert native_budget.Ticket is shared.Ticket
    assert native_budget.BudgetSnapshot is shared.BudgetSnapshot
    assert native_ratelimit.RateLimitKind is shared.RateLimitKind
    assert native_ratelimit.RateLimitReading is shared.RateLimitReading
    assert native_ratelimit.RateLimitHeaders is shared.RateLimitHeaders
    assert shared.Ticket.__module__ == "trader.adapters.binance.budget"
    assert shared.RateLimitHeaders.__module__ == "trader.adapters.base.transport.ratelimit"
    native = shared.Ticket(1, shared.Lane.EXEC, 1, 0)
    assert pickle.loads(pickle.dumps(native)) == native  # noqa: S301 - local enum ticket only
    original = headers(weight=3, orders=1)
    restored = pickle.loads(pickle.dumps(original))  # noqa: S301 - local fixture only
    assert restored == original
    assert restored.value(shared.RateLimitKind.USED_WEIGHT, 60) == 3
    schema = shared.RateLimitHeaders.model_json_schema()
    assert schema["$defs"]["RateLimitKind"]["enum"] == ["USED_WEIGHT", "ORDER_COUNT"]


# --- CORE_REDUCE (si-design G18, P5 AMENDMENT 5 E11) --------------------------------------------


def test_core_reduce_refuses_locally_above_its_frozen_cap_and_is_retryable() -> None:
    governor, clock = make_governor((VenueId.BINANCE,))
    assert CORE_REDUCE_WEIGHT_PER_MINUTE == 300
    first = governor.admit(
        VenueId.BINANCE, Lane.PROTECT, 100, counts_as_order=False, core_reduce=True
    )
    assert first.core_reduce
    clock.advance_ns(NS_PER_S)
    governor.admit(VenueId.BINANCE, Lane.PROTECT, 150, counts_as_order=False, core_reduce=True)
    sent = governor.admit(
        VenueId.BINANCE, Lane.PROTECT, 50, counts_as_order=False, core_reduce=True
    )
    governor.record_response(sent, headers())
    snapshot = governor.snapshot(VenueId.BINANCE)
    assert snapshot.core_reduce_used == 300
    with pytest.raises(BudgetRefusal) as refused:
        governor.admit(VenueId.BINANCE, Lane.PROTECT, 1, counts_as_order=False, core_reduce=True)
    assert refused.value.reason is RefusalReason.WEIGHT_CAP
    assert refused.value.retry_after_ns == 59 * NS_PER_S
    after = governor.snapshot(VenueId.BINANCE)
    assert after.weight.own_in_window == snapshot.weight.own_in_window
    assert after.open_tickets == snapshot.open_tickets
    # Other protective writes are never held by CORE_REDUCE.
    governor.admit(VenueId.BINANCE, Lane.PROTECT, 1, counts_as_order=True)
    governor.admit(VenueId.BINANCE, Lane.PROTECT, 0, counts_as_order=True)
    # A never-sent admission gives its CORE_REDUCE weight back once.
    governor.refund(first)
    assert governor.snapshot(VenueId.BINANCE).core_reduce_used == 200
    governor.admit(VenueId.BINANCE, Lane.PROTECT, 100, counts_as_order=False, core_reduce=True)
    with pytest.raises(BudgetRefusal):
        governor.admit(VenueId.BINANCE, Lane.PROTECT, 1, counts_as_order=False, core_reduce=True)
    clock.advance_ns(60 * NS_PER_S)
    assert governor.snapshot(VenueId.BINANCE).core_reduce_used == 0
    governor.admit(VenueId.BINANCE, Lane.PROTECT, 300, counts_as_order=False, core_reduce=True)


def test_core_reduce_pools_are_per_venue_and_need_weight_bearing_protect() -> None:
    governor, _ = make_governor((VenueId.BINANCE, VenueId.BYBIT))
    governor.admit(VenueId.BINANCE, Lane.PROTECT, 300, counts_as_order=False, core_reduce=True)
    governor.admit(VenueId.BYBIT, Lane.PROTECT, 300, counts_as_order=False, core_reduce=True)
    for lane, weight, flag in (
        (Lane.EXEC, 1, True),
        (Lane.PROTECT, 0, True),
        (Lane.PROTECT, 1, cast("bool", 1)),
    ):
        with pytest.raises(ValueError, match=r"CORE_REDUCE|order accounting"):
            governor.admit(VenueId.BYBIT, lane, weight, counts_as_order=False, core_reduce=flag)
    assert governor.snapshot(VenueId.BYBIT).open_tickets == 1
