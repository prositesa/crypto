"""R8 amended actor matrix, automatic boundaries, guard mirrors and reset floors (KS-01..13)."""

from dataclasses import replace
from decimal import Decimal
from fractions import Fraction

import pytest

from tests.unit.risk.state_support import NOW, guard, observation, outcome, state
from trader_domain.clock import NS_PER_S
from trader_domain.guard_wire import GuardCode, HumanResume, HumanResumeKind
from trader_domain.risk_book import RiskScope
from trader_domain.risk_codes import RiskCode
from trader_domain.risk_intent import IntentEffect, RiskBook
from trader_domain.risk_records import RecordKind, verify_chain
from trader_domain.risk_state import (
    DAY_NS,
    DayLedger,
    FaultKind,
    FaultReport,
    KillCommand,
    ResumeActor,
    ResumeFacts,
    ResumeRefusedError,
    RiskPolicy,
    StateError,
    TripKind,
    TripSource,
    WorkingLimits,
    evaluate_trips,
    mirror_guard,
    record_guard_refusal,
    release_daily_latch,
    resume,
    transition_records,
)
from trader_domain.venues import VenueId

D = Decimal
POLICY = RiskPolicy()


@pytest.mark.parametrize(
    "kind",
    [
        TripKind.DATA_OUTAGE,
        TripKind.AI_FAULT,
        TripKind.EXCHANGE_FAULT,
        TripKind.ENGINE_FAULT,
        TripKind.USER_STOP,
        TripKind.RECON_UNRESOLVED,
        TripKind.LIQUIDATION,
        TripKind.WITHDRAWALS_ENABLED,
        TripKind.KEY_OR_ACCOUNT_CHANGE,
    ],
)
def test_every_trip_blocks_increases_and_never_blocks_reductions(kind: TripKind) -> None:
    result = evaluate_trips(state(), observation(active_conditions=(kind,)), POLICY)
    assert result.state.blocks(IntentEffect.RISK_INCREASING)
    assert not result.state.blocks(IntentEffect.RISK_REDUCING)
    assert result.commands[0].kind is KillCommand.CANCEL_ENTRIES
    repeated = evaluate_trips(
        result.state, observation(now_ns=NOW + 1, active_conditions=(kind,)), POLICY
    )
    assert not repeated.commands
    assert result.state.trips[0].trip_id == repeated.state.trips[0].trip_id


@pytest.mark.parametrize("kind", [TripKind.DATA_OUTAGE, TripKind.AI_FAULT, TripKind.EXCHANGE_FAULT])
def test_transient_trip_resumes_only_after_900_continuously_clean_seconds(kind: TripKind) -> None:
    stopped = evaluate_trips(state(), observation(active_conditions=(kind,)), POLICY).state
    clean_at = NOW + NS_PER_S
    clean = evaluate_trips(stopped, observation(now_ns=clean_at), POLICY).state
    early = evaluate_trips(clean, observation(now_ns=clean_at + 900 * NS_PER_S - 1), POLICY).state
    assert early.trip(kind) is not None
    released = evaluate_trips(early, observation(now_ns=clean_at + 900 * NS_PER_S), POLICY)
    assert released.state.trip(kind) is None
    assert released.state.resume_remaining == 5
    assert released.state.resume_multiplier == D(".5")
    assert released.notices


def test_interruption_resets_clean_timer_and_brains_can_delay_but_not_force() -> None:
    stopped = evaluate_trips(state(), observation(no_brain=True), POLICY).state
    clean = evaluate_trips(stopped, observation(now_ns=NOW + NS_PER_S), POLICY).state
    dirty = evaluate_trips(
        clean, observation(now_ns=NOW + 800 * NS_PER_S, no_brain=True), POLICY
    ).state
    clean = evaluate_trips(dirty, observation(now_ns=NOW + 801 * NS_PER_S), POLICY).state
    delayed = evaluate_trips(
        clean, observation(now_ns=NOW + 1701 * NS_PER_S, brain_delay=True), POLICY
    ).state
    assert delayed.trip(TripKind.AI_FAULT) is not None
    released = evaluate_trips(delayed, observation(now_ns=NOW + 1701 * NS_PER_S + 1), POLICY).state
    assert released.trip(TripKind.AI_FAULT) is None


def test_unclean_reconciliation_and_unusable_clock_block_automatic_resume() -> None:
    stopped = evaluate_trips(state(), observation(exchange_fault=True), POLICY).state
    clean = evaluate_trips(stopped, observation(now_ns=NOW + 1), POLICY).state
    trip = clean.trip(TripKind.EXCHANGE_FAULT)
    assert trip is not None
    for facts in (
        ResumeFacts(now_ns=NOW + DAY_NS, condition_holds=False, reconciled=False),
        ResumeFacts(
            now_ns=NOW + DAY_NS, condition_holds=False, reconciled=True, clock_usable=False
        ),
        ResumeFacts(now_ns=NOW + DAY_NS, condition_holds=True, reconciled=True),
    ):
        with pytest.raises(ResumeRefusedError):
            resume(clean, ResumeActor.SYSTEM, trip.trip_id, "check", facts)


def test_loss_streak_resumes_after_24_hours_and_breakeven_does_not_erase_it() -> None:
    rows = tuple(outcome(index, "-1") for index in range(1, 11))
    stopped = evaluate_trips(state(), observation(now_ns=NOW + 10, outcomes=rows), POLICY).state
    trip = stopped.trip(TripKind.CONSECUTIVE_LOSSES)
    assert trip is not None
    early = evaluate_trips(stopped, observation(now_ns=trip.started_ns + DAY_NS - 1), POLICY).state
    assert early.trip(TripKind.CONSECUTIVE_LOSSES) is not None
    boundary = evaluate_trips(early, observation(now_ns=trip.started_ns + DAY_NS), POLICY).state
    assert boundary.trip(TripKind.CONSECUTIVE_LOSSES) is None
    assert boundary.consecutive_losses == 0


def test_drawdown_blocks_then_flat_24_hour_resume_rebases_only_drawdown_high() -> None:
    stopped = evaluate_trips(state(), observation(equity=D(149), positions_open=True), POLICY)
    assert not any(command.kind is KillCommand.FLATTEN for command in stopped.commands)
    first_flat = NOW + 1
    flat = evaluate_trips(
        stopped.state, observation(now_ns=first_flat, equity=D(149)), POLICY
    ).state
    assert flat.trip(TripKind.DRAWDOWN) is not None
    early = evaluate_trips(
        flat,
        observation(now_ns=first_flat + DAY_NS - 1, equity=D(149), day_opening_equity=D(149)),
        POLICY,
    ).state
    assert early.trip(TripKind.DRAWDOWN) is not None
    resumed = evaluate_trips(
        early, observation(now_ns=first_flat + DAY_NS, equity=D(149)), POLICY
    ).state
    assert resumed.trip(TripKind.DRAWDOWN) is None
    assert resumed.ledger.drawdown == 0
    assert resumed.ledger.total_drawdown == Fraction(51, 200)
    assert resumed.ledger.reference_capital == D(200)
    assert resumed.working.risk_per_trade == D(".005")


@pytest.mark.parametrize(
    ("kind", "human_kind"),
    [
        (TripKind.USER_STOP, HumanResumeKind.STOP_LIVE),
        (TripKind.WITHDRAWALS_ENABLED, HumanResumeKind.WITHDRAWALS_ENABLED),
        (TripKind.KEY_OR_ACCOUNT_CHANGE, HumanResumeKind.KEY_OR_ACCOUNT_CHANGE),
    ],
)
def test_human_only_stops_require_the_matching_safe_box_act(
    kind: TripKind, human_kind: HumanResumeKind
) -> None:
    stopped = evaluate_trips(state(), observation(active_conditions=(kind,)), POLICY).state
    trip = stopped.trip(kind)
    assert trip is not None
    facts = ResumeFacts(now_ns=NOW + 1, condition_holds=False, reconciled=True)
    for actor in ResumeActor:
        with pytest.raises(ResumeRefusedError):
            resume(stopped, actor, trip.trip_id, "request", facts)
    record = HumanResume(resume_id="human_1", kind=human_kind, scope=tuple(VenueId), at_ns=NOW + 1)
    authorized = facts.model_copy(update={"guard": guard(human_resumes=(record,))})
    for actor in (ResumeActor.HUMAN, ResumeActor.SYSTEM):
        with pytest.raises(ResumeRefusedError):
            resume(stopped, actor, trip.trip_id, "matching evidence with wrong actor", authorized)
    result = resume(
        stopped, ResumeActor.HUMAN_SAFEBOX, trip.trip_id, "confirmed safe box act", authorized
    )
    assert result.state.trip(kind) is None
    assert result.state.consumed_resumes == ("human_1",)
    audit = transition_records(result, at_utc_ns=NOW + 1)
    assert [item.record_kind for item in audit] == [RecordKind.RISK_EVENT, RecordKind.RISK_STATE]
    assert audit[1].prev_hash == audit[0].record_hash
    verify_chain(audit)


def test_safe_box_act_wrong_kind_scope_date_or_replay_never_releases() -> None:
    stopped = evaluate_trips(
        state(), observation(active_conditions=(TripKind.USER_STOP,)), POLICY
    ).state
    trip = stopped.trip(TripKind.USER_STOP)
    assert trip is not None
    good = HumanResume(
        resume_id="hr", kind=HumanResumeKind.STOP_LIVE, scope=tuple(VenueId), at_ns=NOW + 1
    )
    for bad in (
        replace(good, kind=HumanResumeKind.TOTAL_LOSS),
        replace(good, scope=(VenueId.BINANCE,)),
        replace(good, at_ns=NOW - 1),
        replace(good, at_ns=NOW + 2),
    ):
        facts = ResumeFacts(
            now_ns=NOW + 1,
            condition_holds=False,
            reconciled=True,
            guard=guard(human_resumes=(bad,)),
        )
        with pytest.raises(ResumeRefusedError):
            resume(stopped, ResumeActor.HUMAN_SAFEBOX, trip.trip_id, "reason", facts)
    facts = ResumeFacts(
        now_ns=NOW + 1, condition_holds=False, reconciled=True, guard=guard(human_resumes=(good,))
    )
    cleared = resume(stopped, ResumeActor.HUMAN_SAFEBOX, trip.trip_id, "reason", facts).state
    future = evaluate_trips(
        cleared, observation(now_ns=NOW + 2, active_conditions=(TripKind.USER_STOP,)), POLICY
    ).state
    next_trip = future.trip(TripKind.USER_STOP)
    assert next_trip is not None
    with pytest.raises(ResumeRefusedError):
        resume(
            future,
            ResumeActor.HUMAN_SAFEBOX,
            next_trip.trip_id,
            "reason",
            facts.model_copy(update={"now_ns": NOW + 3}),
        )


@pytest.mark.parametrize(
    "code",
    [
        GuardCode.RISK_PER_TRADE_RACE,
        GuardCode.STOP_SIDE_RACE,
        GuardCode.AUTHORITY_EXPIRED,
        GuardCode.FUNDING_RESERVE,
        GuardCode.HEADROOM_GAP,
        GuardCode.CANCEL_TERMINAL,
        GuardCode.FEE_ABOVE_CEILING,
        GuardCode.AUTHORITY_REUSED,
    ],
)
def test_races_and_registration_refusals_do_not_count_as_disagreement(code: GuardCode) -> None:
    result = record_guard_refusal(state(), code, approved=True, event_id="refusal", now_ns=NOW)
    assert result.state.trip(TripKind.GUARD_DISAGREE) is None
    assert result.state.guard_disagreements == ()
    if code is GuardCode.HEADROOM_GAP:
        assert result.state.headroom_refusals == (NOW,)


def test_only_approved_categorical_writes_count_and_three_trips_escalate() -> None:
    current = state()
    rejected = record_guard_refusal(
        current, GuardCode.FORM, approved=False, event_id="not-approved", now_ns=NOW
    )
    assert not rejected.state.trips
    for index in range(3):
        at = NOW + index * 1000 * NS_PER_S
        result = record_guard_refusal(
            current,
            GuardCode.ENVELOPE_MISMATCH,
            approved=True,
            event_id=f"refusal_{index}",
            now_ns=at,
        )
        assert result.state.trip(TripKind.GUARD_DISAGREE) is not None
        current = evaluate_trips(result.state, observation(now_ns=at + 1), POLICY).state
        current = evaluate_trips(current, observation(now_ns=at + 900 * NS_PER_S + 1), POLICY).state
    assert len(current.guard_disagreements) == 3
    assert current.trip(TripKind.ENGINE_FAULT) is not None


def test_repeated_refusal_event_is_idempotent_and_one_active_trip_is_one_trip() -> None:
    first = record_guard_refusal(state(), GuardCode.FORM, approved=True, event_id="r", now_ns=NOW)
    duplicate = record_guard_refusal(
        first.state, GuardCode.FORM, approved=True, event_id="r", now_ns=NOW
    )
    other = record_guard_refusal(
        duplicate.state, GuardCode.FORM, approved=True, event_id="r2", now_ns=NOW + 1
    )
    assert duplicate.state == first.state
    assert other.state.guard_disagreements == (NOW,)


def test_guard_mirrors_cannot_be_resumed_through_core_and_clear_only_with_new_facts() -> None:
    live = state(book=RiskBook.LIVE)
    facts = guard()
    venue = replace(
        facts.venues[VenueId.BINANCE], daily_latch=True, drawdown_rest_until_ns=NOW + NS_PER_S
    )
    active = replace(facts, venues={**facts.venues, VenueId.BINANCE: venue})
    mirrored = mirror_guard(live, active, now_ns=NOW).state
    for trip in mirrored.trips:
        with pytest.raises(ResumeRefusedError):
            resume(
                mirrored,
                ResumeActor.HUMAN_SAFEBOX,
                trip.trip_id,
                "request",
                ResumeFacts(
                    now_ns=NOW + DAY_NS, condition_holds=False, reconciled=True, positions_flat=True
                ),
            )
    # Even after rest-until, an explicitly uncleared guard fact remains authoritative.
    unchanged = mirror_guard(
        mirrored,
        replace(active, facts_seq=2, as_of_ns=NOW + 2 * NS_PER_S),
        now_ns=NOW + 2 * NS_PER_S,
    ).state
    assert unchanged.trip(TripKind.DRAWDOWN, TripSource.GUARD) is not None
    cleared = mirror_guard(
        unchanged,
        replace(facts, facts_seq=3, as_of_ns=NOW + 3 * NS_PER_S),
        now_ns=NOW + 3 * NS_PER_S,
    ).state
    assert not cleared.trips
    with pytest.raises(StateError):
        mirror_guard(cleared, active, now_ns=NOW + 4 * NS_PER_S)
    with pytest.raises(StateError):
        mirror_guard(
            cleared,
            replace(active, facts_seq=3, as_of_ns=NOW + 3 * NS_PER_S),
            now_ns=NOW + 4 * NS_PER_S,
        )
    with pytest.raises(StateError):
        mirror_guard(state(), facts, now_ns=NOW)


def test_total_guard_latch_needs_human_evidence_even_when_facts_turn_false() -> None:
    live = state(book=RiskBook.LIVE)
    active = guard(total_latch=True)
    active = replace(
        active,
        venues={
            **active.venues,
            VenueId.BINANCE: replace(active.venues[VenueId.BINANCE], total_latch=True),
        },
    )
    mirrored = mirror_guard(live, active, now_ns=NOW).state
    cleared_fact = guard(facts_seq=2, as_of_ns=NOW + 1)
    held = mirror_guard(mirrored, cleared_fact, now_ns=NOW + 1).state
    assert held.trip(TripKind.TOTAL_LOSS, TripSource.GUARD) is not None
    record = HumanResume(
        resume_id="total", kind=HumanResumeKind.TOTAL_LOSS, scope=tuple(VenueId), at_ns=NOW + 2
    )
    result = mirror_guard(
        held, guard(facts_seq=3, as_of_ns=NOW + 2, human_resumes=(record,)), now_ns=NOW + 2
    )
    assert result.state.trip(TripKind.TOTAL_LOSS, TripSource.GUARD) is None


def test_one_safe_box_act_clears_both_total_sources_but_never_a_future_trip() -> None:
    live = state(book=RiskBook.LIVE)
    engine = evaluate_trips(live, observation(equity=D(119)), POLICY).state
    active = guard(total_latch=True)
    active = replace(
        active,
        venues={
            **active.venues,
            VenueId.BINANCE: replace(active.venues[VenueId.BINANCE], total_latch=True),
        },
    )
    both = mirror_guard(engine, active, now_ns=NOW).state
    record = HumanResume(
        resume_id="total_both", kind=HumanResumeKind.TOTAL_LOSS, scope=tuple(VenueId), at_ns=NOW + 1
    )
    facts = guard(facts_seq=2, as_of_ns=NOW + 1, human_resumes=(record,))
    engine_trip = both.trip(TripKind.TOTAL_LOSS)
    assert engine_trip is not None
    cleared_engine = resume(
        both,
        ResumeActor.HUMAN_SAFEBOX,
        engine_trip.trip_id,
        "safe-box confirmation",
        ResumeFacts(now_ns=NOW + 1, condition_holds=False, reconciled=True, guard=facts),
    ).state
    cleared_both = mirror_guard(cleared_engine, facts, now_ns=NOW + 1).state
    assert cleared_both.trip(TripKind.TOTAL_LOSS) is None
    assert cleared_both.trip(TripKind.TOTAL_LOSS, TripSource.GUARD) is None
    assert cleared_both.ledger.total_drawdown == 0
    assert cleared_both.ledger.drawdown > 0
    future = evaluate_trips(cleared_both, observation(now_ns=NOW + 2, equity=D(70)), POLICY).state
    future_trip = future.trip(TripKind.TOTAL_LOSS)
    assert future_trip is not None
    with pytest.raises(ResumeRefusedError):
        resume(
            future,
            ResumeActor.HUMAN_SAFEBOX,
            future_trip.trip_id,
            "old act",
            ResumeFacts(now_ns=NOW + 3, condition_holds=False, reconciled=True, guard=facts),
        )


@pytest.mark.parametrize(("equity", "expected"), [("160", ".25"), ("168", ".25"), ("152", ".25")])
def test_reset_floor_keeps_headroom_instead_of_resetting_to_start(
    equity: str, expected: str
) -> None:
    current = state().model_copy(
        update={"working": WorkingLimits(daily_loss=D(".20"), drawdown=D(".25"))}
    )
    result = evaluate_trips(
        current, observation(equity=D(equity), active_conditions=(TripKind.EXCHANGE_FAULT,)), POLICY
    )
    assert result.state.working.drawdown == D(expected)
    assert result.state.trip(TripKind.DRAWDOWN) is None
    assert not any(command.kind is KillCommand.FLATTEN for command in result.commands)
    recovered = evaluate_trips(
        result.state, observation(now_ns=NOW + 1, equity=D("175.2")), POLICY
    ).state
    assert recovered.working.drawdown == D(".25")
    fell_again = evaluate_trips(recovered, observation(now_ns=NOW + 2, equity=D(160)), POLICY).state
    assert fell_again.working.drawdown <= recovered.working.drawdown


def test_technical_invalid_counter_and_valid_response_reset_only_malformed_streak() -> None:
    reports = tuple(
        FaultReport(
            event_id=f"bad{index}", kind=FaultKind.INVALID_INTENT, at_ns=NOW, code=RiskCode.NO_STOP
        )
        for index in range(5)
    )
    stopped = evaluate_trips(state(), observation(faults=reports), POLICY).state
    assert stopped.trip(TripKind.AI_FAULT) is not None
    malformed = tuple(
        FaultReport(event_id=f"mal{index}", kind=FaultKind.MALFORMED_RESPONSE, at_ns=NOW)
        for index in range(2)
    )
    current = evaluate_trips(state(), observation(faults=malformed), POLICY).state
    assert current.malformed_streak == 2
    valid = FaultReport(event_id="good", kind=FaultKind.VALID_RESPONSE, at_ns=NOW + 1)
    assert (
        evaluate_trips(
            current, observation(now_ns=NOW + 1, faults=(valid,)), POLICY
        ).state.malformed_streak
        == 0
    )


def test_six_outage_episodes_trip_even_when_current_feed_has_recovered() -> None:
    reports = tuple(
        FaultReport(event_id=f"outage_{index}", kind=FaultKind.OUTAGE_EPISODE, at_ns=NOW)
        for index in range(6)
    )
    result = evaluate_trips(state(), observation(data_bad=False, faults=reports), POLICY)
    assert result.state.outage_started_ns is None
    assert result.state.trip(TripKind.DATA_OUTAGE) is not None


def test_stale_mark_cannot_reset_floor_or_establish_a_flattening_hwm() -> None:
    ledger = state().ledger.mark(D(160))
    current = state().model_copy(
        update={
            "working": WorkingLimits(daily_loss=D(".20"), drawdown=D(".25")),
            "ledger": ledger,
            "day": DayLedger.start(now_ns=NOW, nav=ledger.nav, equity=ledger.equity),
            "equity_points": (),
        }
    )
    stale = evaluate_trips(
        current,
        observation(
            now_ns=NOW + 1,
            equity=D(240),
            estimated=True,
            active_conditions=(TripKind.EXCHANGE_FAULT,),
        ),
        POLICY,
    ).state
    assert stale.working.drawdown == D(".25")
    assert stale.working_reset_pending
    assert stale.ledger.hwm_nav.fraction == 1
    fresh = evaluate_trips(stale, observation(now_ns=NOW + 2, equity=D(160)), POLICY)
    assert fresh.state.working.drawdown == D(".25")
    assert not any(command.kind is KillCommand.FLATTEN for command in fresh.commands)
    assert fresh.state.trip(TripKind.DRAWDOWN) is None


def test_direct_resume_cannot_precede_latest_state_or_allow_later_time_rollback() -> None:
    stopped = evaluate_trips(state(), observation(exchange_fault=True), POLICY).state
    clean = evaluate_trips(stopped, observation(now_ns=NOW + NS_PER_S), POLICY).state
    trip = clean.trip(TripKind.EXCHANGE_FAULT)
    assert trip is not None
    with pytest.raises(ResumeRefusedError, match="latest"):
        resume(
            clean,
            ResumeActor.HUMAN,
            trip.trip_id,
            "stale",
            ResumeFacts(
                now_ns=NOW,
                condition_holds=False,
                reconciled=True,
            ),
        )
    resumed = resume(
        clean,
        ResumeActor.HUMAN,
        trip.trip_id,
        "current",
        ResumeFacts(
            now_ns=NOW + 2 * NS_PER_S,
            condition_holds=False,
            reconciled=True,
        ),
    ).state
    with pytest.raises(StateError):
        evaluate_trips(resumed, observation(now_ns=NOW + NS_PER_S), POLICY)


def test_automatic_resume_with_estimated_equity_defers_the_reset_floor_until_fresh() -> None:
    ledger = state().ledger.mark(D(160))
    current = state().model_copy(
        update={
            "working": WorkingLimits(daily_loss=D(".20"), drawdown=D(".25"), fast=D(".10")),
            "ledger": ledger,
            "day": DayLedger.start(now_ns=NOW, nav=ledger.nav, equity=ledger.equity),
            "equity_points": (),
        }
    )
    stopped = evaluate_trips(
        current,
        observation(
            equity=D(160),
            estimated=True,
            exchange_fault=True,
        ),
        POLICY,
    ).state
    clean = evaluate_trips(
        stopped,
        observation(
            now_ns=NOW + 1,
            equity=D(200),
            estimated=True,
        ),
        POLICY,
    ).state
    resumed_at = NOW + 1 + POLICY.transient_cool_s * NS_PER_S
    resumed = evaluate_trips(
        clean,
        observation(
            now_ns=resumed_at,
            equity=D(200),
            estimated=True,
        ),
        POLICY,
    ).state
    assert resumed.trip(TripKind.EXCHANGE_FAULT) is None
    assert resumed.working.drawdown == D(".25")
    assert resumed.working.daily_loss == D(".20")
    assert resumed.working.fast == D(".10")
    assert resumed.working_reset_pending
    fresh = evaluate_trips(resumed, observation(now_ns=resumed_at + 1, equity=D(160)), POLICY)
    assert fresh.state.working.drawdown == D(".25")
    assert not fresh.state.working_reset_pending
    assert fresh.state.trip(TripKind.DRAWDOWN) is None
    assert not any(command.kind is KillCommand.FLATTEN for command in fresh.commands)


@pytest.mark.parametrize(
    "policy", [POLICY, RiskPolicy(resume_multiplier=D(".25"), resume_trades=7)]
)
def test_guard_release_applies_the_configured_resume_brake(policy: RiskPolicy) -> None:
    live = state(book=RiskBook.LIVE)
    facts = guard()
    active = replace(
        facts,
        venues={
            **facts.venues,
            VenueId.BINANCE: replace(facts.venues[VenueId.BINANCE], daily_latch=True),
        },
    )
    stopped = mirror_guard(live, active, now_ns=NOW).state
    released = mirror_guard(
        stopped, replace(facts, facts_seq=2, as_of_ns=NOW + 1), now_ns=NOW + 1, policy=policy
    )
    assert released.state.resume_remaining == policy.resume_trades
    assert released.state.resume_multiplier == policy.resume_multiplier
    assert released.events


def test_fast_guard_latch_resets_fast_working_limit() -> None:
    live = state(book=RiskBook.LIVE).model_copy(update={"working": WorkingLimits(fast=D(".10"))})
    facts = guard()
    active = replace(
        facts,
        venues={
            **facts.venues,
            VenueId.BINANCE: replace(facts.venues[VenueId.BINANCE], fast_latch=True),
        },
    )
    stopped = mirror_guard(live, active, now_ns=NOW)
    assert stopped.state.working.fast == D(".02")
    assert stopped.step_resets == (RiskScope.of_venue(VenueId.BINANCE),)
    assert stopped.fast_step_reset


def test_drawdown_resume_waits_for_a_new_full_flat_window_after_estimated_equity() -> None:
    stopped = evaluate_trips(state(), observation(equity=D(149)), POLICY).state
    assert stopped.trip(TripKind.DRAWDOWN) is not None
    after_cooldown = NOW + (POLICY.drawdown_cool_s + 1) * NS_PER_S
    stale = evaluate_trips(
        stopped, observation(now_ns=after_cooldown, equity=D(400), estimated=True), POLICY
    ).state
    assert stale.trip(TripKind.DRAWDOWN) is not None
    assert stale.ledger.hwm_nav.fraction == 1
    first_fresh = after_cooldown + 1
    fresh = evaluate_trips(stale, observation(now_ns=first_fresh, equity=D(149)), POLICY).state
    assert fresh.trip(TripKind.DRAWDOWN) is not None
    resumed = evaluate_trips(
        fresh,
        observation(now_ns=first_fresh + DAY_NS, equity=D(149), day_opening_equity=D(149)),
        POLICY,
    )
    assert resumed.state.trip(TripKind.DRAWDOWN) is None
    assert not any(command.kind is KillCommand.FLATTEN for command in resumed.commands)


def test_daily_release_refuses_time_before_the_latest_guard_observation() -> None:
    live = evaluate_trips(state(book=RiskBook.LIVE), observation(equity=D(179)), POLICY).state
    later = 2 * DAY_NS + 1
    current = mirror_guard(live, guard(), now_ns=later).state
    with pytest.raises(StateError, match="latest corrected observation"):
        release_daily_latch(current, now_ns=DAY_NS, nav=current.ledger.nav, policy=POLICY)
    assert current.day.day_key == 0


@pytest.mark.parametrize(
    ("kind", "check"),
    [
        (TripKind.ENGINE_FAULT, "engine_restart_checked"),
        (TripKind.RECON_UNRESOLVED, "reconciliation_corrected"),
        (TripKind.LIQUIDATION, "liquidation_reviewed"),
    ],
)
def test_recoverable_faults_need_their_own_completed_checks_and_resume_automatically(
    kind: TripKind, check: str
) -> None:
    stopped = evaluate_trips(state(), observation(active_conditions=(kind,)), POLICY).state
    held = evaluate_trips(stopped, observation(now_ns=NOW + 1), POLICY).state
    assert held.trip(kind) is not None
    resumed = evaluate_trips(held, observation(now_ns=NOW + 2, **{check: True}), POLICY)
    assert resumed.state.trip(kind) is None
    assert resumed.state.resume_remaining == 5
    assert resumed.state.resume_multiplier == D(".5")
    assert resumed.events
    assert not resumed.state.consumed_resumes


def test_open_book_drawdown_recovers_under_25_percent_without_rebasing_total_high() -> None:
    stopped = evaluate_trips(state(), observation(equity=D(149), positions_open=True), POLICY).state
    assert stopped.trip(TripKind.DRAWDOWN) is not None
    still = evaluate_trips(
        stopped, observation(now_ns=NOW + 1, equity=D(150), positions_open=True), POLICY
    ).state
    assert still.trip(TripKind.DRAWDOWN) is not None
    resumed = evaluate_trips(
        still, observation(now_ns=NOW + 2, equity=D(151), positions_open=True), POLICY
    ).state
    assert resumed.trip(TripKind.DRAWDOWN) is None
    assert resumed.ledger.hwm_nav.fraction == 1
    assert resumed.ledger.total_hwm_nav is not None
    assert resumed.ledger.total_hwm_nav.fraction == 1


def test_drawdown_flat_cooldown_starts_at_first_proved_flat_after_a_long_open_period() -> None:
    stopped = evaluate_trips(state(), observation(equity=D(149), positions_open=True), POLICY).state
    first_flat = NOW + DAY_NS
    flat = evaluate_trips(
        stopped, observation(now_ns=first_flat, equity=D(149), day_opening_equity=D(149)), POLICY
    ).state
    trip = flat.trip(TripKind.DRAWDOWN)
    assert trip is not None
    assert trip.flat_since_ns == first_flat
    early = evaluate_trips(
        flat, observation(now_ns=first_flat + DAY_NS - 1, equity=D(149)), POLICY
    ).state
    assert early.trip(TripKind.DRAWDOWN) is not None
    resumed = evaluate_trips(
        early,
        observation(now_ns=first_flat + DAY_NS, equity=D(149), day_opening_equity=D(149)),
        POLICY,
    ).state
    assert resumed.trip(TripKind.DRAWDOWN) is None
    assert resumed.ledger.drawdown == 0
    assert resumed.ledger.total_drawdown == Fraction(51, 200)


def test_a_fast_summary_from_another_venue_never_creates_an_aggregate_trip() -> None:
    facts = guard(fast_latch_total=True)
    facts = replace(
        facts,
        venues={
            **facts.venues,
            VenueId.BINANCE: replace(facts.venues[VenueId.BINANCE], fast_latch=True),
        },
    )
    bybit = state(book=RiskBook.LIVE, scope=RiskScope.of_venue(VenueId.BYBIT))
    mirrored = mirror_guard(bybit, facts, now_ns=NOW).state
    assert mirrored.trip(TripKind.FAST_TOTAL_LOSS, TripSource.GUARD) is None
    assert mirrored.trip(TripKind.FAST_LOSS, TripSource.GUARD) is None


def test_kill_switch_trip_values_and_utc_day_length() -> None:
    assert HumanResumeKind.STOP_LIVE.value == "STOP_LIVE"
    assert TripKind.ENGINE_FAULT.value == "ENGINE_FAULT"
    assert TripKind.RECON_UNRESOLVED.value == "RECON_UNRESOLVED"
    assert TripKind.LIQUIDATION.value == "LIQUIDATION"
    assert DAY_NS == 86_400_000_000_000
