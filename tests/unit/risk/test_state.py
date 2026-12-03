"""R8 exact NAV, scope isolation, corrected-day ledger and durable-state integrity."""

from decimal import Decimal, localcontext
from fractions import Fraction

import pytest
from pydantic import ValidationError

from tests.unit.risk.state_support import NOW, observation, outcome, state
from trader_domain.clock import NS_PER_S
from trader_domain.contract_family import ContractVenue
from trader_domain.risk_book import RiskScope
from trader_domain.risk_codes import RiskCode
from trader_domain.risk_inputs import RealizedResult
from trader_domain.risk_intent import IntentEffect, RiskBook
from trader_domain.risk_records import RecordIntegrityError, RiskStateRecord, verify_chain
from trader_domain.risk_state import (
    DAY_NS,
    DayLedger,
    FaultKind,
    FaultReport,
    NavLedger,
    Rational,
    RiskPolicy,
    StateError,
    StateStatus,
    TripKind,
    WorkingLimits,
    establish_restored,
    evaluate_trips,
    from_record,
    restore_state,
    to_record,
)
from trader_domain.venues import VenueId

D = Decimal
POLICY = RiskPolicy()


def test_nav_flows_preserve_exact_nav_drawdown_and_reference_loss() -> None:
    ledger = NavLedger.start(D(600)).mark(D(570))
    before_loss = Fraction(ledger.reference_capital) - Fraction(ledger.equity)
    with localcontext() as context:
        context.prec = 2
        funded = ledger.flow(D(200))
        withdrawn = funded.flow(D(-80))
    assert funded.nav.fraction == Fraction(19, 20)
    assert funded.drawdown == Fraction(1, 20)
    assert Fraction(funded.reference_capital) - Fraction(funded.equity) == before_loss
    assert withdrawn.nav == ledger.nav
    assert withdrawn.drawdown == ledger.drawdown
    assert withdrawn.reference_capital == D(720)
    assert withdrawn.equity == D(690)


def test_rebase_never_changes_total_loss_reference_or_units() -> None:
    ledger = NavLedger.start(D(200)).mark(D(150))
    rebased = ledger.rebase()
    assert rebased.drawdown == 0
    assert rebased.reference_capital == D(200)
    assert rebased.units == ledger.units
    assert rebased.hwm_closed_nav == ledger.hwm_closed_nav


def test_zero_equity_cannot_be_rebased_or_unitised() -> None:
    ledger = NavLedger.start(D(200)).mark(D(0))
    with pytest.raises(StateError):
        ledger.rebase()
    with pytest.raises(StateError):
        ledger.flow(D(10))


def test_durable_books_fail_closed_until_a_verified_restore() -> None:
    durable = state(durable=True)
    assert durable.status is StateStatus.UNRESTORED
    assert durable.blocks(IntentEffect.RISK_INCREASING)
    assert not durable.blocks(IntentEffect.RISK_REDUCING)
    restored = from_record(to_record(durable, at_utc_ns=NOW))
    assert restored.status is StateStatus.UNRESTORED
    assert restored.blocks(IntentEffect.RISK_INCREASING)
    known = establish_restored(
        restored, ledger=durable.ledger, day=durable.day, now_ns=NOW, reconciled=True
    ).state
    assert known.status is StateStatus.RESTORED
    assert not known.blocks(IntentEffect.RISK_INCREASING)
    with pytest.raises(ValidationError):
        durable.model_validate({**durable.model_dump(), "status": StateStatus.FRESH})


def test_state_record_round_trip_keeps_every_counter_and_scope() -> None:
    original = state()
    original = evaluate_trips(
        original, observation(now_ns=NOW + 1, outcomes=(outcome(1, "-1"),)), POLICY
    ).state
    original = original.model_copy(update={"served_intent_ids": ("ti_seen",)})
    record = to_record(original, at_utc_ns=NOW)
    read = RiskStateRecord.from_json(record.to_json())
    restored = from_record(read)
    assert restored.model_dump(exclude={"status"}) == original.model_dump(exclude={"status"})
    assert restored.consecutive_losses == 1
    assert restored.last_losses[0].key.segment is ContractVenue.USD_M
    next_record = to_record(restored, at_utc_ns=NOW + 1, prev_hash=record.record_hash)
    verify_chain((record, next_record))


def test_tampering_and_foreign_scope_cannot_restore() -> None:
    original = state(durable=True)
    record = to_record(original, at_utc_ns=NOW)
    tampered = record.model_copy(update={"state": {**record.state, "consecutive_losses": 0}})
    # Change an actual byte even when the original counter is zero.
    tampered = tampered.model_copy(update={"state": {**tampered.state, "served_intent_ids": ["x"]}})
    with pytest.raises(RecordIntegrityError):
        from_record(tampered)
    blocked = restore_state(tampered, fallback=original, now_ns=NOW).state
    assert blocked.trip(TripKind.ENGINE_FAULT) is not None
    assert blocked.blocks(IntentEffect.RISK_INCREASING)
    foreign = state(scope=RiskScope.of_venue(VenueId.BYBIT), durable=True)
    rejected = restore_state(record, fallback=foreign, now_ns=NOW).state
    assert rejected.trip(TripKind.ENGINE_FAULT) is not None


def test_unknown_or_malformed_saved_fields_fail_closed_even_with_recomputed_hash() -> None:
    record = to_record(state(durable=True), at_utc_ns=NOW)
    malformed = record.model_copy(update={"state": {**record.state, "unknown": True}}).sealed()
    assert restore_state(malformed, fallback=state(durable=True), now_ns=NOW).state.trip(
        TripKind.ENGINE_FAULT
    )


def test_day_latch_releases_at_exact_corrected_midnight() -> None:
    before = state(now_ns=DAY_NS - NS_PER_S)
    closed = RealizedResult(
        event_id="closed",
        book=RiskBook.PAPER,
        venue=VenueId.BINANCE,
        at_ns=DAY_NS - 1,
        pnl_net=D(-40),
    )
    latched = evaluate_trips(
        before, observation(now_ns=DAY_NS - 1, equity=D(179), realized_results=(closed,)), POLICY
    ).state
    assert latched.day.latched
    released = evaluate_trips(
        latched, observation(now_ns=DAY_NS, equity=D(179), day_opening_equity=D(179)), POLICY
    )
    assert not released.state.day.latched
    assert released.state.day.day_key == 1
    assert released.state.resume_remaining == 5
    assert any(event.event_kind.value == "KILL_SWITCH_RELEASED" for event in released.events)


def test_midnight_baseline_uses_current_flow_adjusted_mark() -> None:
    before = state(now_ns=DAY_NS - 1)
    current = evaluate_trips(
        before,
        observation(
            now_ns=DAY_NS,
            equity=D(380),
            flow=D(200),
            flow_id="deposit",
            day_opening_equity=D(380),
        ),
        POLICY,
    ).state
    assert current.day.start_nav.fraction == Fraction(19, 20)
    assert current.day.loss(current.ledger.nav) == 0
    assert current.ledger.reference_capital == D(400)
    assert not current.day.latched


def test_unusable_clock_never_releases_midnight_or_backwards_time() -> None:
    original = state(now_ns=DAY_NS - 1)
    unchanged = evaluate_trips(original, observation(now_ns=2 * DAY_NS, clock_usable=False), POLICY)
    assert unchanged.state == original
    with pytest.raises(StateError):
        evaluate_trips(state(), observation(now_ns=NOW - 1), POLICY)


def test_loss_counters_are_per_venue_idempotent_and_breakeven_keeps_the_streak() -> None:
    original = state()
    rows = (outcome(1, "-1"), outcome(2, "0"), outcome(3, "-1", venue=ContractVenue.BYBIT_LINEAR))
    observed = evaluate_trips(original, observation(now_ns=NOW + 10, outcomes=rows), POLICY).state
    assert observed.consecutive_losses == 1
    assert (
        evaluate_trips(
            observed, observation(now_ns=NOW + 11, outcomes=rows), POLICY
        ).state.consecutive_losses
        == 1
    )
    won = evaluate_trips(
        observed, observation(now_ns=NOW + 12, outcomes=(outcome(4, "1"),)), POLICY
    ).state
    assert won.consecutive_losses == 0


def test_limit_rejections_never_count_as_technical_ai_faults() -> None:
    reports = tuple(
        FaultReport(
            event_id=str(index),
            kind=FaultKind.INVALID_INTENT,
            at_ns=NOW,
            code=RiskCode.LIMIT_DAILY_LOSS,
        )
        for index in range(10)
    )
    result = evaluate_trips(state(), observation(faults=reports), POLICY)
    assert result.state.trip(TripKind.AI_FAULT) is None
    assert result.state.faults == ()


def test_total_loss_is_exact_per_venue_and_uses_final_40_percent_threshold() -> None:
    venue = state(equity=D(101))
    with localcontext() as context:
        context.prec = 2
        above = evaluate_trips(venue, observation(equity=D("60.7")), POLICY)
        exact = evaluate_trips(venue, observation(equity=D("60.6")), POLICY)
    assert above.state.trip(TripKind.TOTAL_LOSS) is None
    assert exact.state.trip(TripKind.TOTAL_LOSS) is not None
    assert not any(command.kind.value == "FLATTEN" for command in exact.commands)
    assert exact.state.trip(TripKind.TOTAL_LOSS).scope == venue.scope  # type: ignore[union-attr]
    aggregate = state(scope=RiskScope.aggregate(), equity=D(101))
    assert evaluate_trips(aggregate, observation(equity=D(0)), POLICY).state.trips == ()


def test_estimated_equity_never_becomes_realized_daily_loss_or_total_stop() -> None:
    venue = evaluate_trips(state(), observation(equity=D(100), estimated=True), POLICY)
    assert not venue.state.day.latched
    assert venue.state.trip(TripKind.DRAWDOWN) is None
    assert not any(command.kind.value == "FLATTEN" for command in venue.commands)
    aggregate = state(scope=RiskScope.aggregate())
    total = evaluate_trips(aggregate, observation(equity=D(100), estimated=True), POLICY)
    assert total.state.trip(TripKind.TOTAL_LOSS) is None


def test_rational_validation_and_nav_consistency_refuse_tampered_components() -> None:
    with pytest.raises(ValidationError):
        Rational(numerator=2, denominator=4)
    ledger = NavLedger.start(D(200))
    with pytest.raises(ValidationError):
        NavLedger.model_validate({**ledger.model_dump(), "equity": D(300)})
    day = DayLedger.start(now_ns=NOW, nav=ledger.nav)
    assert day.day_key == 0


def test_flow_requires_id_and_is_not_applied_twice() -> None:
    with pytest.raises(StateError):
        evaluate_trips(state(), observation(equity=D(210), flow=D(10)), POLICY)
    first = evaluate_trips(
        state(), observation(equity=D(210), flow=D(10), flow_id="f1"), POLICY
    ).state
    second = evaluate_trips(
        first, observation(now_ns=NOW + 1, equity=D(210), flow=D(10), flow_id="f1"), POLICY
    ).state
    assert second.ledger.reference_capital == D(210)
    assert second.ledger.nav == first.ledger.nav


def test_no_aggregate_market_loss_trip_and_no_other_venue_reset() -> None:
    aggregate = state(scope=RiskScope.aggregate())
    result = evaluate_trips(aggregate, observation(equity=D(130)), POLICY)
    assert result.state.trips == ()
    other = state(scope=RiskScope.of_venue(VenueId.BYBIT))
    first = state().model_copy(
        update={"working": WorkingLimits(daily_loss=D(".20"), drawdown=D(".25"))}
    )
    stopped = evaluate_trips(first, observation(equity=D(149)), POLICY)
    assert stopped.step_resets == (RiskScope.of_venue(VenueId.BINANCE),)
    assert other.working == WorkingLimits()
    assert not other.blocks(IntentEffect.RISK_INCREASING)


def test_future_outcomes_and_state_snapshots_are_refused() -> None:
    with pytest.raises(StateError, match="future"):
        evaluate_trips(state(), observation(outcomes=(outcome(1, "1"),)), POLICY)
    future = state(now_ns=NOW + NS_PER_S)
    record = to_record(future, at_utc_ns=NOW + NS_PER_S)
    blocked = restore_state(record, fallback=state(), now_ns=NOW).state
    assert blocked.trip(TripKind.ENGINE_FAULT) is not None


def test_unlatched_learned_daily_step_survives_midnight() -> None:
    previous = state(now_ns=DAY_NS - 1).model_copy(
        update={
            "working": WorkingLimits(daily_loss=D(".20")),
        }
    )
    current = evaluate_trips(previous, observation(now_ns=DAY_NS), POLICY).state
    assert current.working.daily_loss == D(".20")


@pytest.mark.parametrize("withdrawal", [D(-200), D(-250)])
def test_withdrawn_profits_may_make_reference_capital_nonpositive(withdrawal: Decimal) -> None:
    ledger = NavLedger.start(D(200)).mark(D(300))
    flowed = ledger.flow(withdrawal)
    assert flowed.nav == ledger.nav
    assert flowed.drawdown == ledger.drawdown
    assert flowed.reference_capital == D(200) + withdrawal
    assert flowed.equity == D(300) + withdrawal
    assert flowed.reference_capital - flowed.equity == D(-100)
    assert NavLedger.model_validate(flowed.model_dump()) == flowed


def test_zero_equity_at_midnight_remains_blocked_without_dividing_by_zero() -> None:
    exhausted = evaluate_trips(state(), observation(now_ns=DAY_NS - 1, equity=D(0)), POLICY).state
    midnight = evaluate_trips(exhausted, observation(now_ns=DAY_NS, equity=D(0)), POLICY)
    assert midnight.state.day.day_key == 1
    assert midnight.state.day.latched
    assert midnight.state.blocks(IntentEffect.RISK_INCREASING)
    assert not midnight.state.blocks(IntentEffect.RISK_REDUCING)


def test_late_earlier_win_cannot_erase_a_more_recent_loss() -> None:
    loss = outcome(2, "-1")
    earlier_win = outcome(1, "1")
    current = evaluate_trips(state(), observation(now_ns=NOW + 2, outcomes=(loss,)), POLICY).state
    assert current.consecutive_losses == 1
    with pytest.raises(StateError, match="chronological"):
        evaluate_trips(current, observation(now_ns=NOW + 3, outcomes=(earlier_win,)), POLICY)
    assert current.consecutive_losses == 1
    assert len(current.last_losses) == 1


def test_realized_partial_exits_are_per_venue_durable_and_never_repeated_by_trade_outcomes() -> (
    None
):
    closed = RealizedResult(
        event_id="partial-exit",
        book=RiskBook.PAPER,
        venue=VenueId.BINANCE,
        at_ns=NOW + 1,
        pnl_net=D(-40),
    )
    other = closed.model_copy(update={"event_id": "other", "venue": VenueId.BYBIT})
    observed = evaluate_trips(
        state(),
        observation(now_ns=NOW + 1, equity=D(199), realized_results=(closed, other)),
        POLICY,
    ).state
    assert observed.day.loss(observed.ledger.nav) == Fraction(1, 5)
    assert observed.day.latched
    assert observed.realized_seen == ("partial-exit",)
    restored = from_record(to_record(observed, at_utc_ns=NOW + 1))
    repeated = evaluate_trips(
        restored,
        observation(
            now_ns=NOW + 2, equity=D(199), realized_results=(closed,), outcomes=(outcome(1, "-1"),)
        ),
        POLICY,
    ).state
    assert repeated.day.realized_net.fraction == -40
    assert repeated.consecutive_losses == 1


def test_unrealized_move_and_deposit_do_not_change_realized_daily_result() -> None:
    closed = RealizedResult(
        event_id="partial",
        book=RiskBook.PAPER,
        venue=VenueId.BINANCE,
        at_ns=NOW,
        pnl_net=D(-20),
    )
    current = evaluate_trips(state(), observation(realized_results=(closed,)), POLICY).state
    moved = evaluate_trips(current, observation(now_ns=NOW + 1, equity=D(130)), POLICY).state
    funded = evaluate_trips(
        moved, observation(now_ns=NOW + 2, equity=D(330), flow=D(200), flow_id="capital"), POLICY
    ).state
    assert funded.day.loss(funded.ledger.nav) == Fraction(1, 20)
    assert not funded.day.latched


def test_total_loss_high_survives_drawdown_rebase_and_capital_flows() -> None:
    ledger = NavLedger.start(D(200)).mark(D(300)).mark(D(225))
    rebased = ledger.rebase()
    assert rebased.drawdown == 0
    assert rebased.total_drawdown == Fraction(1, 4)
    assert rebased.flow(D(75)).total_drawdown == Fraction(1, 4)


def test_legacy_record_without_realized_baseline_or_total_high_stays_unrestored() -> None:
    original = state(durable=True)
    fields = original.model_dump(mode="json")
    del fields["ledger"]["total_hwm_nav"]
    del fields["day"]["start_equity"]
    record = to_record(original, at_utc_ns=NOW).model_copy(update={"state": fields}).sealed()
    restored = from_record(record)
    assert restored.status is StateStatus.UNRESTORED
    assert restored.blocks(IntentEffect.RISK_INCREASING)
    assert not restored.blocks(IntentEffect.RISK_REDUCING)


def test_midnight_gap_without_verified_opening_never_uses_a_late_unrealized_gain() -> None:
    original = state(now_ns=DAY_NS - 1)
    late = evaluate_trips(
        original, observation(now_ns=DAY_NS + NS_PER_S, equity=D(400)), POLICY
    ).state
    assert late.status is StateStatus.UNRESTORED
    assert late.day.start_equity is None
    assert late.blocks(IntentEffect.RISK_INCREASING)
    assert not late.blocks(IntentEffect.RISK_REDUCING)


def test_a_tighter_actual_daily_ceiling_latches_until_midnight_even_after_recovery() -> None:
    first = RealizedResult(
        event_id="closed-loss",
        book=RiskBook.PAPER,
        venue=VenueId.BINANCE,
        at_ns=NOW,
        pnl_net=D(-20),
    )
    current_policy = RiskPolicy(daily_loss_fraction=D(".10"))
    stopped = evaluate_trips(state(), observation(realized_results=(first,)), current_policy).state
    assert stopped.day.latched
    recovered = RealizedResult(
        event_id="closed-gain",
        book=RiskBook.PAPER,
        venue=VenueId.BINANCE,
        at_ns=NOW + 1,
        pnl_net=D(2),
    )
    current = evaluate_trips(
        stopped, observation(now_ns=NOW + 1, realized_results=(recovered,)), current_policy
    ).state
    assert current.day.loss(current.ledger.nav) == Fraction(9, 100)
    assert current.day.latched
    assert current.blocks(IntentEffect.RISK_INCREASING)
