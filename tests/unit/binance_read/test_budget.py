"""The weight budget (EXECUTION.md 12; research/binance.md BX-RL-01 to BX-RL-03, BX-CFG-14).

Document figures used, typed here independently of the code: the IP pool is 2400 weight per minute
(BX-RL-01), the non-PROTECT lanes together may use ``rate.ip_weight_fraction`` = 0.5 of it
(BX-CFG-14), PROTECT is never throttled locally (EXECUTION 12), 429 stops the non-essential lanes
and 418 stops everything (EX-43), a ban lasts from 2 minutes to 3 days (BX-RL-03).

The durations are typed here as literals (``WINDOW_S`` and the others below). They are NOT imported
from the module under test: a test that waits ``BAN_MINIMUM_S - 1`` seconds passes whatever that
constant is, so a shortened default ban would go unseen.
"""

import asyncio
from dataclasses import replace

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from tests.unit.binance_market.rest_support import raw_body, scripted_market
from tests.unit.binance_read.scripted import fault, response
from trader.adapters.base.transport import (
    FaultPhase,
    HttpResponse,
    RateLimitHeaders,
    extract_rate_limit_headers,
)
from trader.adapters.binance import budget as budget_module
from trader.adapters.binance.budget import (
    BudgetRefusal,
    Lane,
    RefusalReason,
    Ticket,
    WeightBudget,
    lane_cap,
)
from trader.adapters.binance.endpoints import HostKind
from trader_domain.clock import NS_PER_S, ManualClock
from trader_domain.contract_family import ContractVenue
from trader_domain.outcomes import ExchangeReadError

POOL = 2400
FRACTION = 0.5
CAP = 1200
WINDOW_S = 60  # BX-RL-01: REQUEST_WEIGHT is counted per MINUTE
BAN_MINIMUM_S = 120  # BX-RL-03: an IP ban "scaling from 2 minutes to 3 days"
BAN_MAXIMUM_S = 3 * 24 * 60 * 60  # BX-RL-03: 3 days
THROTTLE_DEFAULT_S = 60  # a 429 without Retry-After: one weight window (budget.py, engineering)
NON_PROTECT = (Lane.EXEC, Lane.RECON, Lane.DATA)


def new_budget(
    *, limit: int | None = POOL, fraction: float = FRACTION
) -> tuple[WeightBudget, ManualClock]:
    clock = ManualClock(start_utc_ns=10**18, start_monotonic_ns=10**12)
    return WeightBudget(clock, limit_per_minute=limit, non_protect_fraction=fraction), clock


def headers(**counters: int) -> RateLimitHeaders:
    """Headers as the transport reads them, built through the real extractor."""
    rows = tuple((name.replace("_", "-"), str(value)) for name, value in counters.items())
    response = HttpResponse(
        status=200, reason="OK", http_version="HTTP/1.1", headers=rows, body=b"", elapsed_ms=0
    )
    return extract_rate_limit_headers(response)


def test_the_durations_of_the_budget_are_the_documented_ones() -> None:
    assert budget_module.WEIGHT_WINDOW_S == WINDOW_S == 60
    assert budget_module.BAN_MINIMUM_S == BAN_MINIMUM_S == 120
    assert budget_module.BAN_MAXIMUM_S == BAN_MAXIMUM_S == 259_200
    assert budget_module.THROTTLE_DEFAULT_S == THROTTLE_DEFAULT_S == 60
    assert budget_module.DEFAULT_IP_WEIGHT_LIMIT_PER_MINUTE == POOL


def test_the_lane_cap_is_the_floor_of_limit_times_fraction() -> None:
    assert lane_cap(2400, 0.5) == 1200
    assert lane_cap(2400, 0.3) == 720
    assert lane_cap(7, 0.5) == 3
    assert lane_cap(10, 1) == 10


@pytest.mark.parametrize(
    ("limit", "fraction"), [(0, 0.5), (-1, 0.5), (2400, 0), (2400, 1.01), (2400, -0.1)]
)
def test_a_bad_pool_or_fraction_is_refused(limit: int, fraction: float) -> None:
    with pytest.raises(ValueError, match="fraction"):
        lane_cap(limit, fraction)
    clock = ManualClock(10**18, 10**12)
    with pytest.raises(ValueError, match="fraction"):
        WeightBudget(clock, limit_per_minute=limit, non_protect_fraction=fraction)


def test_a_fraction_out_of_range_is_refused_even_without_a_known_pool() -> None:
    clock = ManualClock(10**18, 10**12)
    with pytest.raises(ValueError, match="fraction"):
        WeightBudget(clock, limit_per_minute=None, non_protect_fraction=0)


@pytest.mark.parametrize("lane", NON_PROTECT)
def test_a_non_protect_lane_may_fill_the_cap_exactly_and_not_one_more(lane: Lane) -> None:
    budget, _ = new_budget()
    for _ in range(CAP // 40):
        budget.admit(lane, 40)
    assert budget.snapshot().used_estimate == CAP
    with pytest.raises(BudgetRefusal) as refused:
        budget.admit(lane, 1)
    assert refused.value.reason is RefusalReason.WEIGHT_CAP
    assert refused.value.retry_after_ns > 0


def test_the_other_half_of_the_pool_is_reserved_for_protect() -> None:
    """EXECUTION 12: the other lanes share the fraction; PROTECT is never throttled."""
    budget, _ = new_budget()
    for _ in range(CAP):
        budget.admit(Lane.RECON, 1)
    with pytest.raises(BudgetRefusal):
        budget.admit(Lane.DATA, 1)
    for _ in range(POOL - CAP):
        budget.admit(Lane.PROTECT, 1)
    assert budget.snapshot().used_estimate == POOL
    # PROTECT is still admitted past the pool (it is counted, never throttled locally) ...
    budget.admit(Lane.PROTECT, 5)
    # ... while the other lanes stay refused.
    for lane in NON_PROTECT:
        with pytest.raises(BudgetRefusal):
            budget.admit(lane, 1)


def test_the_three_non_protect_lanes_share_one_cap() -> None:
    budget, _ = new_budget()
    budget.admit(Lane.EXEC, 400)
    budget.admit(Lane.RECON, 400)
    budget.admit(Lane.DATA, 400)
    for lane in NON_PROTECT:
        with pytest.raises(BudgetRefusal):
            budget.admit(lane, 1)


def test_weight_leaves_the_window_after_sixty_seconds() -> None:
    budget, clock = new_budget()
    budget.admit(Lane.RECON, CAP)
    clock.advance_ns((WINDOW_S - 1) * NS_PER_S)
    with pytest.raises(BudgetRefusal) as refused:
        budget.admit(Lane.RECON, 1)
    assert refused.value.retry_after_ns == NS_PER_S  # exactly the time until the charge ages out
    clock.advance_ns(NS_PER_S)
    budget.admit(Lane.RECON, 1)
    assert budget.snapshot().used_estimate == 1


def test_a_weight_of_zero_or_less_is_refused() -> None:
    budget, _ = new_budget()
    for weight in (0, -1):
        with pytest.raises(ValueError, match="weighs"):
            budget.admit(Lane.RECON, weight)


def test_a_refund_gives_the_weight_back_and_only_once() -> None:
    budget, _ = new_budget()
    kept = budget.admit(Lane.RECON, 10)
    gone = budget.admit(Lane.RECON, 30)
    budget.refund(gone)
    budget.refund(gone)
    snapshot = budget.snapshot()
    assert snapshot.own_in_window == 10
    budget.refund(kept)
    assert budget.snapshot().own_in_window == 0


# --- the exchange's own counter -----------------------------------------------------------------


def test_the_exchange_counter_replaces_the_guess_when_it_is_higher() -> None:
    budget, _ = new_budget()
    ticket = budget.admit(Lane.RECON, 5)
    budget.record_response(ticket, headers(x_mbx_used_weight_1m=900))  # other clients on this IP
    snapshot = budget.snapshot()
    assert snapshot.observed_used == 900
    assert snapshot.used_estimate == 900
    budget.admit(Lane.RECON, 5)  # charged after the reading: added on top of it
    assert budget.snapshot().used_estimate == 905


def test_the_estimate_never_falls_below_what_this_process_charged() -> None:
    budget, _ = new_budget()
    ticket = budget.admit(Lane.RECON, 50)
    budget.record_response(ticket, headers(x_mbx_used_weight_1m=3))  # a rolled server window
    assert budget.snapshot().used_estimate == 50


def test_the_cap_uses_the_larger_of_the_two_estimates() -> None:
    budget, _ = new_budget()
    ticket = budget.admit(Lane.RECON, 1)
    budget.record_response(ticket, headers(x_mbx_used_weight_1m=1195))
    with pytest.raises(BudgetRefusal):
        budget.admit(Lane.RECON, 6)
    budget.admit(Lane.RECON, 5)


def test_an_answer_that_arrives_late_does_not_replace_a_newer_reading() -> None:
    """Two requests in flight: the answer of the older one may arrive last."""
    budget, _ = new_budget()
    older = budget.admit(Lane.RECON, 5)
    newer = budget.admit(Lane.RECON, 5)
    budget.record_response(newer, headers(x_mbx_used_weight_1m=110))
    budget.record_response(older, headers(x_mbx_used_weight_1m=105))
    assert budget.snapshot().observed_used == 110


def test_a_late_answer_does_replace_a_reading_that_has_aged_out() -> None:
    budget, clock = new_budget()
    older = budget.admit(Lane.RECON, 5)
    newer = budget.admit(Lane.RECON, 5)
    budget.record_response(newer, headers(x_mbx_used_weight_1m=110))
    clock.advance_ns(WINDOW_S * NS_PER_S)
    budget.record_response(older, headers(x_mbx_used_weight_1m=7))
    assert budget.snapshot().observed_used == 7


def test_an_old_exchange_counter_is_forgotten() -> None:
    budget, clock = new_budget()
    ticket = budget.admit(Lane.RECON, 1)
    budget.record_response(ticket, headers(x_mbx_used_weight_1m=2000))
    clock.advance_ns(WINDOW_S * NS_PER_S)
    snapshot = budget.snapshot()
    assert snapshot.observed_used is None
    assert snapshot.used_estimate == 0


def test_missing_and_unreadable_weight_headers_are_counted_not_guessed() -> None:
    budget, _ = new_budget()
    ticket = budget.admit(Lane.RECON, 1)
    budget.record_response(ticket, headers())
    budget.record_response(ticket, headers(x_mbx_used_weight_1m=0).model_copy(update={}))
    bad = headers()
    bad = RateLimitHeaders(readings=(), malformed=("X-MBX-USED-WEIGHT-1M",))
    budget.record_response(ticket, bad)
    snapshot = budget.snapshot()
    assert snapshot.missing_weight_headers == 1
    assert snapshot.unreadable_weight_headers == 1


def test_order_counters_are_recorded_by_window() -> None:
    budget, _ = new_budget()
    ticket = budget.admit(Lane.RECON, 1)
    budget.record_response(
        ticket, headers(x_mbx_used_weight_1m=1, x_mbx_order_count_10s=3, x_mbx_order_count_1m=8)
    )
    assert budget.snapshot().order_counts == ((10, 3), (60, 8))


def test_adopting_the_live_pool_changes_the_cap() -> None:
    budget, _ = new_budget()
    budget.adopt_limit(1000)
    assert budget.snapshot().cap_non_protect == 500
    budget.admit(Lane.RECON, 500)
    with pytest.raises(BudgetRefusal):
        budget.admit(Lane.RECON, 1)
    with pytest.raises(ValueError, match="positive"):
        budget.adopt_limit(0)


@pytest.mark.parametrize(("limit", "fraction"), [(True, 0.5), (1000, True)])
def test_adopting_a_policy_refuses_boolean_inputs_without_changing_the_pool(
    limit: int, fraction: float
) -> None:
    budget, _ = new_budget()
    before = budget.snapshot()
    with pytest.raises((TypeError, ValueError)):
        budget.adopt_policy(limit_per_minute=limit, non_protect_fraction=fraction)
    assert budget.snapshot() == before


def test_an_unknown_pool_enforces_no_cap_but_still_counts() -> None:
    budget, _ = new_budget(limit=None)
    budget.admit(Lane.RECON, 10_000)
    snapshot = budget.snapshot()
    assert snapshot.cap_non_protect is None
    assert snapshot.used_estimate == 10_000


# --- 429 and 418 --------------------------------------------------------------------------------


@pytest.mark.parametrize("lane", NON_PROTECT)
def test_a_429_stops_the_non_essential_lanes_but_not_protect(lane: Lane) -> None:
    budget, _ = new_budget()
    budget.record_throttle(429, 10)
    with pytest.raises(BudgetRefusal) as refused:
        budget.admit(lane, 1)
    assert refused.value.reason is RefusalReason.THROTTLE_ACTIVE
    assert refused.value.retry_after_ns == 10 * NS_PER_S
    budget.admit(Lane.PROTECT, 1)


@pytest.mark.parametrize("lane", list(Lane))
def test_a_418_stops_every_lane_including_protect(lane: Lane) -> None:
    budget, _ = new_budget()
    budget.record_throttle(418, 300)
    with pytest.raises(BudgetRefusal) as refused:
        budget.admit(lane, 1)
    assert refused.value.reason is RefusalReason.BAN_ACTIVE
    assert refused.value.retry_after_ns == 300 * NS_PER_S


def test_defaults_without_a_retry_after_header() -> None:
    budget, clock = new_budget()
    budget.record_throttle(429, None)
    clock.advance_ns((THROTTLE_DEFAULT_S - 1) * NS_PER_S)
    with pytest.raises(BudgetRefusal):
        budget.admit(Lane.RECON, 1)
    clock.advance_ns(NS_PER_S)
    budget.admit(Lane.RECON, 1)
    budget.record_throttle(418, None)
    clock.advance_ns((BAN_MINIMUM_S - 1) * NS_PER_S)
    with pytest.raises(BudgetRefusal):
        budget.admit(Lane.PROTECT, 1)
    clock.advance_ns(NS_PER_S)
    budget.admit(Lane.PROTECT, 1)


@pytest.mark.parametrize(
    ("given", "expected_s"), [(0, 1), (-5, 1), (1, 1), (90, 90), (10**9, BAN_MAXIMUM_S)]
)
def test_retry_after_is_bounded(given: int, expected_s: int) -> None:
    budget, _ = new_budget()
    budget.record_throttle(418, given)
    with pytest.raises(BudgetRefusal) as refused:
        budget.admit(Lane.PROTECT, 1)
    assert refused.value.retry_after_ns == expected_s * NS_PER_S


def test_a_ban_is_never_shortened_by_a_later_smaller_one() -> None:
    budget, _ = new_budget()
    budget.record_throttle(418, 600)
    budget.record_throttle(418, 5)
    with pytest.raises(BudgetRefusal) as refused:
        budget.admit(Lane.PROTECT, 1)
    assert refused.value.retry_after_ns == 600 * NS_PER_S


def test_a_throttle_is_never_shortened_by_a_later_smaller_one() -> None:
    budget, _ = new_budget()
    budget.record_throttle(429, 600)
    budget.record_throttle(429, 5)
    with pytest.raises(BudgetRefusal) as refused:
        budget.admit(Lane.RECON, 1)
    assert refused.value.retry_after_ns == 600 * NS_PER_S


def test_a_ban_announced_elsewhere_applies_here() -> None:
    budget, _ = new_budget()
    budget.ban(120)
    with pytest.raises(BudgetRefusal) as refused:
        budget.admit(Lane.PROTECT, 1)
    assert refused.value.reason is RefusalReason.BAN_ACTIVE


def test_the_ban_wins_over_the_throttle_in_the_reason() -> None:
    budget, _ = new_budget()
    budget.record_throttle(429, 60)
    budget.record_throttle(418, 60)
    with pytest.raises(BudgetRefusal) as refused:
        budget.admit(Lane.RECON, 1)
    assert refused.value.reason is RefusalReason.BAN_ACTIVE


# --- properties ---------------------------------------------------------------------------------

STEPS = st.lists(
    st.tuples(
        st.sampled_from(list(Lane)),
        st.integers(min_value=1, max_value=60),
        st.integers(min_value=0, max_value=20),
    ),
    min_size=1,
    max_size=120,
)


@settings(max_examples=150)
@given(STEPS)
def test_a_non_protect_admission_never_pushes_the_window_past_the_cap(
    steps: list[tuple[Lane, int, int]],
) -> None:
    budget, clock = new_budget()
    for lane, weight, wait_s in steps:
        clock.advance_ns(wait_s * NS_PER_S)
        try:
            budget.admit(lane, weight)
        except BudgetRefusal:
            continue
        snapshot = budget.snapshot()
        assert snapshot.used_estimate >= snapshot.own_in_window  # never under-counts
        if lane is not Lane.PROTECT:
            assert snapshot.used_estimate <= CAP


@settings(max_examples=100)
@given(STEPS)
def test_a_refusal_for_the_cap_names_a_wait_after_which_it_fits(
    steps: list[tuple[Lane, int, int]],
) -> None:
    budget, clock = new_budget()
    for lane, weight, wait_s in steps:
        clock.advance_ns(wait_s * NS_PER_S)
        refusal: BudgetRefusal | None = None
        try:
            budget.admit(lane, weight)
        except BudgetRefusal as caught:
            refusal = caught
        if refusal is None:
            continue
        assert refusal.retry_after_ns >= 0
        if refusal.reason is RefusalReason.WEIGHT_CAP and lane is not Lane.PROTECT:
            # waiting a full window always makes room for any single request within the cap
            clock.advance_ns(WINDOW_S * NS_PER_S)
            budget.admit(lane, min(weight, CAP))


# Lifetime telemetry observes the existing native admissions/refunds; it never sets a quota.
def test_lifetime_weight_survives_window_expiry_and_refunds_expired_tickets_once(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    budget, clock = new_budget()
    kept = budget.admit(Lane.DATA, 10)
    never_sent = budget.admit(Lane.DATA, 30)
    clock.advance_ns(120 * NS_PER_S)
    assert budget.snapshot().own_in_window == 0
    assert budget.lifetime_charged_weight == 40
    budget.refund(never_sent)
    budget.refund(never_sent)
    assert budget.lifetime_charged_weight == 10
    budget.refund(kept)
    assert budget.lifetime_charged_weight == 0

    def forbid_clock(_clock: ManualClock) -> int:
        pytest.fail("lifetime telemetry must not read the source clock")

    monkeypatch.setattr(ManualClock, "monotonic_ns", forbid_clock)
    assert budget.lifetime_charged_weight == 0


def test_lifetime_weight_does_not_count_refusals_or_adopt_the_ip_header() -> None:
    budget, _ = new_budget()
    admitted = budget.admit(Lane.DATA, CAP)
    with pytest.raises(BudgetRefusal):
        budget.admit(Lane.DATA, 1)
    with pytest.raises(ValueError, match="weighs"):
        budget.admit(Lane.DATA, 0)
    budget.record_response(admitted, headers(x_mbx_used_weight_1m=9000))
    budget.adopt_limit(20_000)
    assert budget.snapshot().used_estimate == 9000
    assert budget.lifetime_charged_weight == 1200


def test_lifetime_refunds_ignore_foreign_rebuilt_and_altered_receipts() -> None:
    own, _ = new_budget()
    foreign, _ = new_budget()
    original = own.admit(Lane.DATA, 10)
    other = foreign.admit(Lane.DATA, 30)
    own.refund(other)
    own.refund(Ticket(original.number, original.lane, original.weight, original.admitted_mono_ns))
    own.refund(replace(original, number=original.number + 1))
    own.refund(replace(original, weight=original.weight + 1))
    assert own.lifetime_charged_weight == 10
    assert foreign.lifetime_charged_weight == 30
    own.refund(original)
    own.refund(original)
    assert own.lifetime_charged_weight == 0


def test_native_ticket_keeps_its_four_argument_repr_equality_and_hash() -> None:
    budget, _ = new_budget()
    ticket = budget.admit(Lane.DATA, 5)
    old_shape = Ticket(ticket.number, ticket.lane, ticket.weight, ticket.admitted_mono_ns)
    assert Ticket.__match_args__ == ("number", "lane", "weight", "admitted_mono_ns")
    assert ticket == old_shape
    assert repr(ticket) == repr(old_shape)
    assert hash(ticket) == hash(old_shape)


@pytest.mark.parametrize(
    ("phase", "charged"),
    [(FaultPhase.CONNECT, 0), (FaultPhase.WRITE, 1), (FaultPhase.READ, 1)],
)
def test_native_client_lifetime_weight_refunds_only_a_proved_never_sent_request(
    phase: FaultPhase,
    charged: int,
) -> None:
    rig = scripted_market()
    pool = rig.budgets[HostKind.FUTURES]
    rig.scripted.on("/fapi/v1/time", fault(phase))
    with pytest.raises(ExchangeReadError):
        asyncio.run(rig.adapter.server_time_ms())
    assert pool.lifetime_charged_weight == charged
    rig.clock.advance_ns(120 * NS_PER_S)
    assert pool.snapshot().own_in_window == 0
    assert pool.lifetime_charged_weight == charged


def test_the_shared_futures_pool_lifetime_counts_both_native_read_owners() -> None:
    rig = scripted_market()
    pool = rig.budgets[HostKind.FUTURES]
    assert rig.budgets[HostKind.COIN_M] is pool
    rig.scripted.on("/fapi/v1/ticker/bookTicker", response(raw_body("book_tickers_fapi.json")))
    asyncio.run(rig.adapter.book_tickers())
    rig.clock.advance_ns(120 * NS_PER_S)
    rig.scripted.on("/dapi/v1/ticker/bookTicker", response(raw_body("book_tickers_dapi.json")))
    asyncio.run(rig.client.fetch_book_tickers(ContractVenue.COIN_M))
    assert pool.snapshot().own_in_window == 5
    assert pool.lifetime_charged_weight == 10
