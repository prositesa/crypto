"""ResumeDriver: the automatic SYSTEM resume of AMENDMENT 4 in the application layer (task P4-15).

P4:1565-1572 ("One press of GO LIVE, then the bot runs everything"), 1693 (M4) and 1716 (KS-12).
Every test builds its own memory repository on a ManualClock whose owned Binance offset is probed
once (sample_count 1, no drift, an age bound longer than the longest cool-off), so the driver's
owned exchange-corrected time moves nanosecond for nanosecond with the ManualClock and each
cool-off is checked one nanosecond before and exactly at its boundary. The trips are engaged and
observed by the real L0 R8 (evaluate_trips); the driver calls the real L0 resume and commits
through the real memory state unit (commit_state_events) and its audit tap. The cool-offs are the
plan's (900 s transient, 24 h market loss, 24 h drawdown after AMENDMENT 7), written here as
literals so that a changed L0 default fails these tests.
"""

import asyncio
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from decimal import Decimal
from typing import Any, cast

import pytest

from tests.unit.risk.fakes import StaticGuard, TapSpy
from tests.unit.risk.state_support import guard as quiet_guard
from tests.unit.risk.test_memory_store import _case, _repo, _unit
from trader.risk import memory_store
from trader.risk.clock_source import OwnedClockConfig
from trader.risk.inputs import RepositoryClock
from trader.risk.memory_store import (
    AdmissionStamp,
    AuditTapRefused,
    Committed,
    EvaluationRequest,
    InvalidCommit,
    MemoryRiskRepository,
    PreparedStateEvents,
    Stale,
    StateEventsCommitted,
)
from trader.risk.resume import (
    AUDIT_FAILED,
    AUDIT_LATCHED,
    AUTOMATIC_REASON,
    NO_OWNED_TIME,
    RACES_LOST,
    UNIT_REFUSED,
    BrainDelaySource,
    MemoryNoticeSink,
    MemoryResumeJournal,
    ResumeAuditFailure,
    ResumeConditions,
    ResumeConditionSource,
    Resumed,
    ResumeDriver,
    ResumeJournalSink,
    ResumeNotice,
    ResumeNoticeSink,
    ResumeRun,
)
from trader_domain.clock import NS_PER_S, ClockOffsetPolicy, ManualClock
from trader_domain.guard_wire import GuardFacts, HumanResume, HumanResumeKind
from trader_domain.risk_book import RiskScope
from trader_domain.risk_codes import RiskCode
from trader_domain.risk_intent import IntentEffect, RiskBook
from trader_domain.risk_ports import AuditWriteError
from trader_domain.risk_records import (
    GENESIS_HASH,
    ChainedRecord,
    EventKind,
    KillSwitchEngaged,
    KillSwitchReleased,
    LimitBreached,
    RecordKind,
    ReleaseCause,
    RiskEventRecord,
    RiskStateRecord,
    verify_chain,
)
from trader_domain.risk_reservations import empty_ledger
from trader_domain.risk_state import (
    ResumeActor,
    ResumeFacts,
    ResumeRefusedError,
    RiskObservation,
    RiskPolicy,
    RiskState,
    StateTransition,
    Trip,
    TripKind,
    TripSource,
    evaluate_trips,
    mirror_guard,
    resume,
    to_record,
    transition_records,
)
from trader_domain.venues import VenueId

D = Decimal
PAPER = RiskBook.PAPER
START = 1_700_000_000_000_000_000
"""The ManualClock's first host reading; every trip is engaged at this L0 time."""
SECOND = NS_PER_S
EQUITY = D(200)
"""Every book starts with, and is observed at, 200 USD (except the drawdown fall)."""
TRANSIENT_COOL = 900 * SECOND
DAY = 86_400 * SECOND
BINANCE = RiskScope.of_venue(VenueId.BINANCE)
BYBIT = RiskScope.of_venue(VenueId.BYBIT)
L0 = RiskPolicy()
CLOCK_POLICY = ClockOffsetPolicy(
    sample_count=1, resync_interval_s=4 * 86_400, max_sample_age_s=4 * 86_400, drift_bound_ppm=0
)
TRANSIENT = (
    TripKind.DATA_OUTAGE,
    TripKind.AI_FAULT,
    TripKind.EXCHANGE_FAULT,
    TripKind.GUARD_DISAGREE,
)
HUMAN_ONLY = (
    (TripKind.ENGINE_FAULT, HumanResumeKind.ENGINE_FAULT),
    (TripKind.USER_STOP, HumanResumeKind.STOP_LIVE),
    (TripKind.RECON_UNRESOLVED, HumanResumeKind.RECON_UNRESOLVED),
    (TripKind.LIQUIDATION, HumanResumeKind.LIQUIDATION),
    (TripKind.WITHDRAWALS_ENABLED, HumanResumeKind.WITHDRAWALS_ENABLED),
    (TripKind.KEY_OR_ACCOUNT_CHANGE, HumanResumeKind.KEY_OR_ACCOUNT_CHANGE),
    (TripKind.TOTAL_LOSS, HumanResumeKind.TOTAL_LOSS),
)
COOLDOWN = "the full cooldown has not elapsed"
UNCLEAN = "the transient trip must be continuously clean"
VELOCITY = "the loss-velocity condition still holds"
CLOSED = "resume needs corrected time, clean reconciliation and no brain delay"
ONLY_SAFEBOX = "only HUMAN_SAFEBOX may release a human-only stop"
CLEAR = ResumeConditions(reconciled=True, positions_flat=True)


@dataclass
class Following:
    """The exchange time source of the owned clock: the ManualClock's own millisecond."""

    clock: ManualClock

    async def server_time_ms(self) -> int:
        return self.clock.now_utc_ns() // 1_000_000


@dataclass
class Conditions:
    """``ResumeConditionSource`` answering ``answer`` (or the scope's own row of ``scopes``);
    each read is counted, and ``before`` runs first (a competing publication)."""

    answer: ResumeConditions | None = CLEAR
    scopes: dict[RiskScope, ResumeConditions | None] = field(default_factory=dict)
    failing: bool = False
    before: Callable[[], None] | None = None
    reads: list[tuple[RiskBook, RiskScope]] = field(default_factory=list)

    def resume_conditions(self, book: RiskBook, scope: RiskScope) -> ResumeConditions | None:
        self.reads.append((book, scope))
        if self.before is not None:
            self.before()
        if self.failing:
            raise RuntimeError("the reconciliation is unreadable")
        return self.scopes.get(scope, self.answer)


@dataclass
class Delay:
    """``BrainDelaySource`` answering ``answer`` (any object) or raising; records each trip."""

    answer: object = False
    failing: bool = False
    seen: list[tuple[RiskBook, str]] = field(default_factory=list)

    def delays(self, book: RiskBook, trip: Trip) -> bool:
        self.seen.append((book, trip.trip_id))
        if self.failing:
            raise RuntimeError("the discussion is unreadable")
        return cast("bool", self.answer)


@dataclass
class RefusingSink:
    """``ResumeNoticeSink`` that records each notice offered, then raises."""

    offered: list[ResumeNotice] = field(default_factory=list)

    def append(self, notice: ResumeNotice) -> None:
        self.offered.append(notice)
        raise RuntimeError("the outbox refused the notice")


@dataclass
class RefusingJournal:
    """``ResumeJournalSink`` that records each failure offered, then raises."""

    offered: list[ResumeAuditFailure] = field(default_factory=list)

    def append(self, failure: ResumeAuditFailure) -> None:
        self.offered.append(failure)
        raise RuntimeError("the journal refused the failure")


@dataclass
class Rig:
    clock: ManualClock
    repository: MemoryRiskRepository
    driver: ResumeDriver
    conditions: Conditions
    tap: TapSpy
    sink: MemoryNoticeSink


def _rig(
    *states: RiskState,
    conditions: Conditions | None = None,
    brain_delay: BrainDelaySource | None = None,
    guard: StaticGuard | None = None,
    notices: ResumeNoticeSink | None = None,
    journal: ResumeJournalSink | None = None,
    policy: RiskPolicy | None = None,
    probe: bool = True,
) -> Rig:
    """A repository of ``states`` on a fresh ManualClock (probed once unless ``probe`` is off)
    with its audit tap, and the driver over it; the memory sink unless ``notices`` is given."""
    clock = ManualClock(START)
    tap = TapSpy()
    repository = MemoryRiskRepository(
        states=states,
        ledgers=tuple(empty_ledger(book) for book in dict.fromkeys(item.book for item in states)),
        clock_config=OwnedClockConfig(
            source=VenueId.BINANCE, policy=CLOCK_POLICY, clock=clock, time_source=Following(clock)
        ),
        audit_tap=tap,
    )
    if probe:
        asyncio.run(repository.clock_source().probe_once())
    sink = MemoryNoticeSink()
    chosen = Conditions() if conditions is None else conditions
    driver = ResumeDriver(
        repository,
        chosen,
        brain_delay=brain_delay,
        guard=guard,
        notices=sink if notices is None else notices,
        journal=journal,
        policy=policy,
    )
    return Rig(clock, repository, driver, chosen, tap, sink)


def _owned(rig: Rig) -> int:
    value = RepositoryClock(rig.repository).now_utc_ns()
    assert value is not None
    return value


def _at(rig: Rig, target: int) -> None:
    """Move the ManualClock so that the owned corrected time is exactly ``target``."""
    rig.clock.advance_ns(target - _owned(rig))
    assert _owned(rig) == target


def _run(rig: Rig, book: RiskBook = PAPER) -> ResumeRun:
    return asyncio.run(rig.driver.run(book))


def _act(
    rig: Rig, trip_id: str, actor: ResumeActor, reason: str = "his act", book: RiskBook = PAPER
) -> Resumed:
    return asyncio.run(rig.driver.resume(book, trip_id, actor=actor, reason=reason))


def _stamp(rig: Rig, book: RiskBook = PAPER) -> AdmissionStamp:
    snapshot = rig.repository.read(book)
    assert snapshot is not None
    return snapshot.stamp


def _stored(rig: Rig, scope: RiskScope = BINANCE, book: RiskBook = PAPER) -> RiskState:
    snapshot = rig.repository.read(book)
    assert snapshot is not None
    return next(state for state in snapshot.states if state.scope == scope)


def _held(run: ResumeRun) -> list[tuple[TripKind, str]]:
    return [(item.kind, item.reason) for item in run.held]


def _start(book: RiskBook = PAPER, scope: RiskScope = BINANCE) -> RiskState:
    return RiskState.start(book=book, scope=scope, equity=EQUITY, durable=False, now_ns=START)


def _observe(state: RiskState, at: int, *, equity: Decimal = EQUITY, **changes: Any) -> RiskState:
    return evaluate_trips(state, RiskObservation(now_ns=at, equity=equity, **changes), L0).state


def _stopped(kind: TripKind, *, clean: bool = True, scope: RiskScope = BINANCE) -> RiskState:
    """``kind`` engaged by its condition at START; with ``clean`` an observation one second
    later finds the condition gone (the trip's clean timer starts there)."""
    stopped = _observe(_start(scope=scope), START, active_conditions=(kind,))
    return _observe(stopped, START + SECOND, active_conditions=() if clean else (kind,))


def _trip(state: RiskState, kind: TripKind, source: TripSource = TripSource.ENGINE) -> Trip:
    trip = state.trip(kind, source)
    assert trip is not None
    return trip


def _commit_observation(rig: Rig, at: int, **changes: Any) -> StateEventsCommitted:
    """Commit one observation of the stored BINANCE state at ``at`` (a state unit, no event):
    the observation path that moves the stored clean timer."""
    snapshot = rig.repository.read(PAPER)
    assert snapshot is not None
    state = next(item for item in snapshot.states if item.scope == BINANCE)
    observed = evaluate_trips(state, RiskObservation(now_ns=at, equity=EQUITY, **changes), L0)
    assert observed.events == ()
    records = transition_records(observed, at_utc_ns=at, prev_hash=snapshot.stamp.audit_head)
    unit = PreparedStateEvents(snapshot.stamp, (observed.state,), records)
    committed = rig.repository.commit_state_events(unit)
    assert isinstance(committed, StateEventsCommitted)
    return committed


def _assert_audited(
    rig: Rig, resumed: Resumed, trip: Trip, actor: ResumeActor, cause: ReleaseCause, reason: str
) -> None:
    """The resume's release event, then its state record, chained from the previous head; the
    stored state, the stamp and the notice all name exactly these records."""
    event, state_record = rig.tap.records[-2:]
    assert isinstance(event, RiskEventRecord)
    assert isinstance(state_record, RiskStateRecord)
    released = event.event
    assert isinstance(released, KillSwitchReleased)
    assert (released.book, released.trip_id, released.cause, released.actor, released.reason) == (
        PAPER,
        trip.trip_id,
        cause,
        actor.value,
        reason,
    )
    assert state_record.prev_hash == event.record_hash
    assert resumed.committed.records == (event, state_record)
    assert resumed.committed.after == _stamp(rig)
    assert _stamp(rig).audit_head == state_record.record_hash
    assert resumed.notice.record_hash == event.record_hash
    assert to_record(
        _stored(rig), at_utc_ns=state_record.at_utc_ns, prev_hash=event.record_hash
    ) == (state_record)
    verify_chain(rig.tap.records, start=GENESIS_HASH)


# --- the automatic resumes at their cool-off boundaries ---------------------------------------


COOL_OFFS = [
    *((kind, "clean", TRANSIENT_COOL) for kind in TRANSIENT),
    (TripKind.CONSECUTIVE_LOSSES, "started", DAY),
    (TripKind.LOSS_VELOCITY, "started", DAY),
    (TripKind.DRAWDOWN, "started", DAY),
]


@pytest.mark.parametrize(("kind", "anchor", "cool"), COOL_OFFS)
def test_each_automatic_resume_happens_exactly_at_its_cool_off_boundary(
    kind: TripKind, anchor: str, cool: int
) -> None:
    rig = _rig(_stopped(kind))
    trip = _trip(_stored(rig), kind)
    since = trip.clean_since_ns if anchor == "clean" else trip.started_ns
    assert since is not None
    _at(rig, since + cool - 1)
    early = _run(rig)
    assert early.at_utc_ns == since + cool - 1
    assert (early.resumed, _held(early)) == ((), [(kind, COOLDOWN)])
    assert (rig.tap.records, rig.sink.notices) == ([], ())
    _at(rig, since + cool)
    run = _run(rig)
    assert run.held == ()
    (resumed,) = run.resumed
    assert resumed.delivered
    assert resumed.notice == ResumeNotice(
        book=PAPER,
        scope=BINANCE,
        trip_id=trip.trip_id,
        kind=kind,
        actor=ResumeActor.SYSTEM,
        at_utc_ns=since + cool,
        record_hash=rig.tap.records[0].record_hash,
        text=f"Resumed {kind.value}: BINANCE",
    )
    after = _stored(rig)
    assert after.trips == ()
    assert not after.blocks(IntentEffect.RISK_INCREASING)
    assert (after.resume_remaining, after.resume_multiplier) == (5, D("0.5"))
    _assert_audited(
        rig, resumed, trip, ResumeActor.SYSTEM, ReleaseCause.SYSTEM_COOLDOWN, AUTOMATIC_REASON
    )
    assert rig.sink.notices == (resumed.notice,)
    assert rig.driver.undelivered == ()
    assert rig.driver.audit_failures == 0


@pytest.mark.parametrize(
    ("kind", "since", "cool"),
    [
        (TripKind.DATA_OUTAGE, START + SECOND, 60 * SECOND),
        (TripKind.CONSECUTIVE_LOSSES, START, 7_200 * SECOND),
    ],
    ids=["transient", "market-loss"],
)
def test_the_injected_policy_sets_the_cool_offs(kind: TripKind, since: int, cool: int) -> None:
    rig = _rig(_stopped(kind), policy=RiskPolicy(transient_cool_s=60, loss_cool_s=7_200))
    _at(rig, since + cool - 1)
    assert _held(_run(rig)) == [(kind, COOLDOWN)]
    _at(rig, since + cool)
    (resumed,) = _run(rig).resumed
    assert resumed.notice.at_utc_ns == since + cool
    assert _stored(rig).trips == ()


def test_two_trips_of_one_scope_resume_in_one_run_each_audited_with_one_notice() -> None:
    engaged = _observe(_start(), START, active_conditions=(TripKind.DATA_OUTAGE, TripKind.AI_FAULT))
    rig = _rig(_observe(engaged, START + SECOND))
    _at(rig, START + SECOND + TRANSIENT_COOL)
    run = _run(rig)
    assert [item.notice.kind for item in run.resumed] == [trip.kind for trip in engaged.trips]
    assert [record.record_kind for record in rig.tap.records] == [
        RecordKind.RISK_EVENT,
        RecordKind.RISK_STATE,
    ] * 2
    verify_chain(rig.tap.records, start=GENESIS_HASH)
    assert rig.sink.notices == tuple(item.notice for item in run.resumed)
    assert [notice.record_hash for notice in rig.sink.notices] == [
        rig.tap.records[0].record_hash,
        rig.tap.records[2].record_hash,
    ]
    assert _stored(rig).trips == ()


def test_each_venue_resumes_on_its_own_conditions() -> None:
    conditions = Conditions(scopes={BYBIT: ResumeConditions(reconciled=False, positions_flat=True)})
    rig = _rig(
        _stopped(TripKind.DATA_OUTAGE),
        _stopped(TripKind.DATA_OUTAGE, scope=BYBIT),
        conditions=conditions,
    )
    _at(rig, START + SECOND + TRANSIENT_COOL)
    run = _run(rig)
    assert [item.notice.scope for item in run.resumed] == [BINANCE]
    assert [(item.scope, item.reason) for item in run.held] == [(BYBIT, CLOSED)]
    assert _stored(rig).trips == ()
    assert _stored(rig, BYBIT).trip(TripKind.DATA_OUTAGE) is not None
    assert set(conditions.reads) == {(PAPER, BINANCE), (PAPER, BYBIT)}


def test_a_drawdown_resume_needs_the_completed_flatten_and_rebases_only_the_high_water_mark() -> (
    None
):
    stopped = _observe(_start(), START, equity=D(169), positions_open=True)
    trip = _trip(stopped, TripKind.DRAWDOWN)
    assert trip.flatten
    assert stopped.ledger.drawdown > 0
    rig = _rig(stopped, conditions=Conditions(answer=replace(CLEAR, positions_flat=False)))
    _at(rig, START + DAY)
    # The same 15.5% fall also tripped the daily latch and the loss velocity, which stay.
    others = [
        (TripKind.DAILY_LOSS, "the daily latch waits for the next UTC day"),
        (TripKind.LOSS_VELOCITY, VELOCITY),
    ]
    assert sorted(_held(_run(rig))) == sorted(
        [(TripKind.DRAWDOWN, "drawdown resume needs the completed flatten"), *others]
    )
    rig.conditions.answer = CLEAR
    run = _run(rig)
    assert [item.notice.kind for item in run.resumed] == [TripKind.DRAWDOWN]
    assert sorted(_held(run)) == others
    after = _stored(rig)
    assert after.ledger.drawdown == 0
    assert after.ledger.equity == D(169)
    assert after.ledger.reference_capital == D(200)  # the total-loss reference is never rebased


# --- a condition that holds, an unknown scope, the brains, the clock ------------------------


@pytest.mark.parametrize(
    ("kind", "clean", "holding", "reason"),
    [
        (TripKind.DATA_OUTAGE, False, frozenset(), UNCLEAN),
        (TripKind.LOSS_VELOCITY, False, frozenset(), VELOCITY),
        (TripKind.DATA_OUTAGE, True, frozenset({TripKind.DATA_OUTAGE}), UNCLEAN),
        (TripKind.LOSS_VELOCITY, True, frozenset({TripKind.LOSS_VELOCITY}), VELOCITY),
    ],
    ids=["transient-stored", "velocity-stored", "transient-now", "velocity-now"],
)
def test_a_resume_is_refused_while_its_condition_holds(
    kind: TripKind, clean: bool, holding: frozenset[TripKind], reason: str
) -> None:
    rig = _rig(
        _stopped(kind, clean=clean),
        conditions=Conditions(answer=replace(CLEAR, holding=holding)),
    )
    _at(rig, START + DAY + SECOND)  # past every cool-off
    assert _held(_run(rig)) == [(kind, reason)]
    assert (rig.tap.records, rig.sink.notices) == ([], ())
    if clean:  # the condition clears at the same moment
        rig.conditions.answer = CLEAR
        run = _run(rig)
        if kind is TripKind.LOSS_VELOCITY:  # a market-loss trip waits from its start only
            assert [item.notice.kind for item in run.resumed] == [kind]
        else:  # the reading that found it holding restarted the clean window
            assert _held(run) == [(kind, COOLDOWN)]


@pytest.mark.parametrize(
    ("reading", "refusal"),
    [(replace(CLEAR, holding=frozenset({TripKind.DATA_OUTAGE})), UNCLEAN), (None, CLOSED)],
    ids=["holding", "unknown"],
)
def test_a_condition_seen_holding_or_unknown_restarts_the_clean_window(
    reading: ResumeConditions | None, refusal: str
) -> None:
    """AMENDMENT 4: false continuously for transient_cool_s. The stored timer (clean since
    START + 1 s) is long elapsed; the driver's own reading restarts the window at its next clear
    reading, one nanosecond later, so the trip resumes exactly 900 s after that."""
    rig = _rig(_stopped(TripKind.DATA_OUTAGE))
    seen = START + DAY
    _at(rig, seen)
    rig.conditions.answer = reading
    assert _held(_run(rig)) == [(TripKind.DATA_OUTAGE, refusal)]
    rig.conditions.answer = CLEAR
    for moment in (seen + 1, seen + 1 + TRANSIENT_COOL - 1):
        _at(rig, moment)
        assert _held(_run(rig)) == [(TripKind.DATA_OUTAGE, COOLDOWN)]
    _at(rig, seen + 1 + TRANSIENT_COOL)
    (resumed,) = _run(rig).resumed
    assert resumed.notice.at_utc_ns == seen + 1 + TRANSIENT_COOL
    assert (rig.tap.records[-1].record_kind, len(rig.tap.records)) == (RecordKind.RISK_STATE, 2)


def test_the_driver_window_never_starts_before_the_stored_clean_timer() -> None:
    """The driver restarts its window at seen + 1 ns; the observation path then sees the
    condition again and stores a later clean timer (seen + 5 s), which governs."""
    rig = _rig(_stopped(TripKind.DATA_OUTAGE))
    seen = START + 10 * SECOND
    _at(rig, seen)
    rig.conditions.answer = replace(CLEAR, holding=frozenset({TripKind.DATA_OUTAGE}))
    assert _held(_run(rig)) == [(TripKind.DATA_OUTAGE, UNCLEAN)]
    rig.conditions.answer = CLEAR
    _at(rig, seen + 1)
    assert _held(_run(rig)) == [(TripKind.DATA_OUTAGE, COOLDOWN)]
    _commit_observation(rig, seen + 2, active_conditions=(TripKind.DATA_OUTAGE,))
    _commit_observation(rig, seen + 5 * SECOND)
    assert _trip(_stored(rig), TripKind.DATA_OUTAGE).clean_since_ns == seen + 5 * SECOND
    _at(rig, seen + 1 + TRANSIENT_COOL)
    assert _held(_run(rig)) == [(TripKind.DATA_OUTAGE, COOLDOWN)]
    _at(rig, seen + 5 * SECOND + TRANSIENT_COOL)
    (resumed,) = _run(rig).resumed
    assert resumed.notice.at_utc_ns == seen + 5 * SECOND + TRANSIENT_COOL


@pytest.mark.parametrize(
    "conditions",
    [
        Conditions(answer=None),
        Conditions(failing=True),
        Conditions(answer=cast("ResumeConditions", {"reconciled": True, "positions_flat": True})),
        Conditions(answer=replace(CLEAR, reconciled=False)),
    ],
    ids=["unknown", "unreadable", "malformed", "unreconciled"],
)
def test_an_unknown_or_unreconciled_scope_holds_every_resume(conditions: Conditions) -> None:
    rig = _rig(_stopped(TripKind.DATA_OUTAGE), conditions=conditions)
    _at(rig, START + DAY)
    assert _held(_run(rig)) == [(TripKind.DATA_OUTAGE, CLOSED)]
    assert conditions.reads == [(PAPER, BINANCE)]
    assert (rig.tap.records, rig.sink.notices) == ([], ())


def test_the_brains_can_delay_a_resume_but_never_force_one() -> None:
    delay = Delay()
    rig = _rig(_stopped(TripKind.DATA_OUTAGE), brain_delay=delay)
    trip = _trip(_stored(rig), TripKind.DATA_OUTAGE)
    assert trip.clean_since_ns is not None
    boundary = trip.clean_since_ns + TRANSIENT_COOL
    _at(rig, boundary - 1)
    assert _held(_run(rig)) == [(TripKind.DATA_OUTAGE, COOLDOWN)]  # no delay forces nothing
    _at(rig, boundary)
    for answer in (True, 0, "resume", None):
        delay.answer = answer
        assert _held(_run(rig)) == [(TripKind.DATA_OUTAGE, CLOSED)]
    delay.answer, delay.failing = False, True
    assert _held(_run(rig)) == [(TripKind.DATA_OUTAGE, CLOSED)]
    assert (rig.tap.records, rig.sink.notices) == ([], ())
    delay.failing = False
    _at(rig, boundary + SECOND)
    (resumed,) = _run(rig).resumed
    assert resumed.notice.at_utc_ns == boundary + SECOND
    assert set(delay.seen) == {(PAPER, trip.trip_id)}
    assert len(delay.seen) == 7


def test_without_an_owned_corrected_time_nothing_resumes() -> None:
    rig = _rig(_stopped(TripKind.DATA_OUTAGE), probe=False)
    trip = _trip(_stored(rig), TripKind.DATA_OUTAGE)
    before = _stamp(rig)
    rig.clock.advance_ns(DAY)
    run = _run(rig)
    assert run.at_utc_ns is None
    assert [(item.trip_id, item.reason) for item in run.held] == [(trip.trip_id, NO_OWNED_TIME)]
    with pytest.raises(ResumeRefusedError, match=NO_OWNED_TIME):
        _act(rig, trip.trip_id, ResumeActor.SYSTEM)
    asyncio.run(rig.repository.clock_source().probe_once())
    rig.repository.clock_source().invalidate()
    assert _run(rig).at_utc_ns is None
    assert rig.conditions.reads == []
    assert (_stamp(rig), rig.tap.records, rig.sink.notices) == (before, [], ())


# --- the HUMAN-only and GUARD-source trips ---------------------------------------------------


def _safe_box(human_kind: HumanResumeKind) -> StaticGuard:
    """A safe box holding his one resume record of ``human_kind`` over every venue."""
    record = HumanResume(
        resume_id="hr_1", kind=human_kind, scope=tuple(VenueId), at_ns=START + 2 * SECOND
    )
    return StaticGuard(snapshot=quiet_guard(human_resumes=(record,)))


@pytest.mark.parametrize(("kind", "human_kind"), HUMAN_ONLY)
def test_a_human_only_trip_refuses_system_and_human_and_clears_only_with_the_safe_box_record(
    kind: TripKind, human_kind: HumanResumeKind
) -> None:
    safe_box = _safe_box(human_kind)
    assert safe_box.snapshot is not None
    stopped = _stopped(kind)
    trip = _trip(stopped, kind)
    assert (trip.scope, trip.condition_holds) == (RiskScope.aggregate(), False)
    rig = _rig(stopped, guard=safe_box)
    _at(rig, START + DAY)
    before = _stamp(rig)
    assert _held(_run(rig)) == [(kind, ONLY_SAFEBOX)]
    for actor in (ResumeActor.SYSTEM, ResumeActor.HUMAN):
        with pytest.raises(ResumeRefusedError, match=ONLY_SAFEBOX):
            _act(rig, trip.trip_id, actor)
    assert safe_box.facts_reads == 0  # only a safe-box act is given his records
    assert (_stamp(rig), rig.tap.records, rig.sink.notices) == (before, [], ())
    for source, refusal in (
        (None, "a human-only trip requires the safe-box record"),
        (StaticGuard(snapshot=None), "a human-only trip requires the safe-box record"),
        (
            StaticGuard(snapshot=cast("GuardFacts", {"human_resumes": safe_box.snapshot})),
            "a human-only trip requires the safe-box record",
        ),
        (StaticGuard(), "no matching unconsumed safe-box resume in this scope"),
    ):
        other = _rig(stopped, guard=source)
        _at(other, START + DAY)
        with pytest.raises(ResumeRefusedError, match=refusal):
            _act(other, trip.trip_id, ResumeActor.HUMAN_SAFEBOX)
        assert (other.tap.records, other.sink.notices) == ([], ())
    act = "confirmed on the safe-box page"
    resumed = _act(rig, trip.trip_id, ResumeActor.HUMAN_SAFEBOX, act)
    assert safe_box.facts_reads == 1
    after = _stored(rig)
    assert after.trip(kind) is None
    assert after.consumed_resumes == ("hr_1",)
    _assert_audited(rig, resumed, trip, ResumeActor.HUMAN_SAFEBOX, ReleaseCause.USER_RESUME, act)
    assert (resumed.notice.actor, resumed.notice.scope) == (
        ResumeActor.HUMAN_SAFEBOX,
        RiskScope.aggregate(),
    )
    assert rig.sink.notices == (resumed.notice,)


def test_a_stop_standing_in_two_venue_states_clears_in_both_by_one_audited_act() -> None:
    """STOP LIVE engaged in two venue states at one moment has one AGGREGATE id in both (AMENDMENT
    5); his act releases both slots in one unit (two release events, two state records) with one
    notice, and each state consumes his record."""
    stopped = (_stopped(TripKind.USER_STOP), _stopped(TripKind.USER_STOP, scope=BYBIT))
    trip = _trip(stopped[0], TripKind.USER_STOP)
    assert _trip(stopped[1], TripKind.USER_STOP) == trip
    rig = _rig(*stopped, guard=_safe_box(HumanResumeKind.STOP_LIVE))
    _at(rig, START + DAY)
    assert _held(_run(rig)) == [(TripKind.USER_STOP, ONLY_SAFEBOX)]  # one stop, one entry
    resumed = _act(rig, trip.trip_id, ResumeActor.HUMAN_SAFEBOX, "confirmed")
    for scope in (BINANCE, BYBIT):
        state = _stored(rig, scope)
        assert (state.trips, state.consumed_resumes) == ((), ("hr_1",))
    records = tuple(rig.tap.records)
    assert [record.record_kind for record in records] == [RecordKind.RISK_EVENT] * 2 + [
        RecordKind.RISK_STATE
    ] * 2
    events = [record.event for record in records[:2] if isinstance(record, RiskEventRecord)]
    assert [
        (event.trip_id, event.scope) for event in events if isinstance(event, KillSwitchReleased)
    ] == [(trip.trip_id, "AGGREGATE")] * 2
    verify_chain(records, start=GENESIS_HASH)
    assert resumed.committed.records == records
    assert resumed.notice.record_hash == records[0].record_hash
    assert resumed.notice.text == "Resumed USER_STOP: AGGREGATE"
    assert rig.sink.notices == (resumed.notice,)
    assert set(rig.conditions.reads) == {(PAPER, BINANCE), (PAPER, BYBIT)}


def test_an_aggregate_stop_needs_every_venue_reconciled() -> None:
    conditions = Conditions(scopes={BYBIT: ResumeConditions(reconciled=False, positions_flat=True)})
    rig = _rig(
        _stopped(TripKind.USER_STOP),
        _start(scope=BYBIT),
        conditions=conditions,
        guard=_safe_box(HumanResumeKind.STOP_LIVE),
    )
    trip = _trip(_stored(rig), TripKind.USER_STOP)
    _at(rig, START + DAY)
    for bybit in (replace(CLEAR, reconciled=False), None):
        conditions.scopes[BYBIT] = bybit
        with pytest.raises(ResumeRefusedError, match=CLOSED):
            _act(rig, trip.trip_id, ResumeActor.HUMAN_SAFEBOX)
    assert (PAPER, BYBIT) in conditions.reads
    assert rig.tap.records == []
    del conditions.scopes[BYBIT]
    assert _act(rig, trip.trip_id, ResumeActor.HUMAN_SAFEBOX).notice.kind is TripKind.USER_STOP
    assert _stored(rig).trips == ()


def test_a_guard_source_trip_is_never_cleared_by_the_driver() -> None:
    facts = quiet_guard(as_of_ns=START)
    latched = replace(facts.venues[VenueId.BINANCE], daily_latch=True)
    mirrored = mirror_guard(
        _start(RiskBook.LIVE),
        replace(facts, venues={**facts.venues, VenueId.BINANCE: latched}),
        now_ns=START,
    ).state
    trip = _trip(mirrored, TripKind.DAILY_LOSS, TripSource.GUARD)
    rig = _rig(mirrored)
    _at(rig, START + 2 * DAY)
    refusal = "core cannot clear a GUARD-source trip"
    assert _held(_run(rig, RiskBook.LIVE)) == [(TripKind.DAILY_LOSS, refusal)]
    with pytest.raises(ResumeRefusedError, match=refusal):
        _act(rig, trip.trip_id, ResumeActor.HUMAN_SAFEBOX, book=RiskBook.LIVE)
    assert (rig.tap.records, rig.sink.notices) == ([], ())


# --- audit first, the notice, the admission lock and lost races ------------------------------


def test_an_unaudited_resume_is_journaled_and_waits_for_his_safe_box_act() -> None:
    """The tap refuses the first unit: nothing is published, the failure is counted and
    journaled, and SYSTEM resumes of the book wait (AMENDMENT 4: an audit failure is with the
    HUMAN-only stops). His HUMAN act does not end the wait; his safe-box act does, and the clean
    window of a trip unread while it waited restarts at its next reading."""
    engaged = _observe(_start(), START, active_conditions=(TripKind.DATA_OUTAGE, TripKind.AI_FAULT))
    rig = _rig(_observe(engaged, START + SECOND), _stopped(TripKind.DATA_OUTAGE, scope=BYBIT))
    ai_fault = _trip(_stored(rig), TripKind.AI_FAULT)
    outage = _trip(_stored(rig), TripKind.DATA_OUTAGE)
    other = _trip(_stored(rig, BYBIT), TripKind.DATA_OUTAGE)
    seen = START + DAY
    _at(rig, seen)
    before = _stamp(rig)
    rig.tap.failing = True
    run = _run(rig)
    assert [(item.trip_id, item.reason) for item in run.held] == [
        (ai_fault.trip_id, AUDIT_FAILED),
        (outage.trip_id, AUDIT_LATCHED),
        (other.trip_id, AUDIT_LATCHED),
    ]
    assert rig.driver.audit_failures == 1
    journal = rig.driver.journal
    assert isinstance(journal, MemoryResumeJournal)
    assert journal.failures == (
        ResumeAuditFailure(
            book=PAPER,
            scope=BINANCE,
            trip_id=ai_fault.trip_id,
            kind=TripKind.AI_FAULT,
            actor=ResumeActor.SYSTEM,
            at_utc_ns=seen,
            error="AuditTapRefused: the audit tap could not write the unit",
        ),
    )
    assert (_stamp(rig), rig.tap.records, rig.sink.notices) == (before, [], ())
    rig.tap.failing = False
    assert {item.reason for item in _run(rig).held} == {AUDIT_LATCHED}
    with pytest.raises(ResumeRefusedError, match=AUDIT_LATCHED):
        _act(rig, other.trip_id, ResumeActor.SYSTEM)
    assert _act(rig, ai_fault.trip_id, ResumeActor.HUMAN).notice.actor is ResumeActor.HUMAN
    assert {item.reason for item in _run(rig).held} == {AUDIT_LATCHED}
    _act(rig, outage.trip_id, ResumeActor.HUMAN_SAFEBOX)
    assert _held(_run(rig)) == [(TripKind.DATA_OUTAGE, COOLDOWN)]  # unread while it waited
    _at(rig, seen + TRANSIENT_COOL)
    (resumed,) = _run(rig).resumed
    assert (resumed.notice.trip_id, resumed.notice.at_utc_ns) == (
        other.trip_id,
        seen + TRANSIENT_COOL,
    )
    assert (rig.driver.audit_failures, len(journal.failures)) == (1, 1)


def test_a_refusing_journal_still_holds_the_trip_and_counts_it() -> None:
    journal = RefusingJournal()
    rig = _rig(_stopped(TripKind.DATA_OUTAGE), journal=journal)
    rig.tap.failing = True
    _at(rig, START + DAY)
    assert _held(_run(rig)) == [(TripKind.DATA_OUTAGE, AUDIT_FAILED)]
    assert [failure.trip_id for failure in journal.offered] == [
        _trip(_stored(rig), TripKind.DATA_OUTAGE).trip_id
    ]
    assert rig.driver.journal is journal
    assert rig.driver.audit_failures == 1


def test_a_store_refusal_is_reported_as_such_and_not_as_an_audit_failure(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def refuse(*_args: object) -> None:
        raise AuditWriteError("the store's own check refused the unit")

    rig = _rig(_stopped(TripKind.DATA_OUTAGE))
    _at(rig, START + DAY)
    before = _stamp(rig)
    monkeypatch.setattr(memory_store, "_trip_events", refuse)
    assert _held(_run(rig)) == [(TripKind.DATA_OUTAGE, UNIT_REFUSED)]
    journal = rig.driver.journal
    assert isinstance(journal, MemoryResumeJournal)
    assert [failure.error for failure in journal.failures] == [
        "AuditWriteError: the store's own check refused the unit"
    ]
    assert (_stamp(rig), rig.tap.records, rig.sink.notices) == (before, [], ())


def test_a_partly_written_audit_unit_publishes_nothing_and_never_forks_the_chain() -> None:
    """The tap keeps the release event, then refuses the state record: nothing is published and
    the tap no longer stands at the store's head, so no later unit is tapped onto that fork."""

    def refuse_state(record: ChainedRecord) -> None:
        if isinstance(record, RiskStateRecord):
            raise AuditWriteError("the sink refused the state record")

    stopped = _stopped(TripKind.DATA_OUTAGE)
    rig = _rig(stopped)
    _at(rig, START + DAY)
    before = _stamp(rig)
    rig.tap.probe = refuse_state
    assert _held(_run(rig)) == [(TripKind.DATA_OUTAGE, AUDIT_FAILED)]
    assert [record.record_kind for record in rig.tap.records] == [RecordKind.RISK_EVENT]
    assert (_stamp(rig), rig.sink.notices) == (before, ())
    rig.tap.probe = None
    released = _released(stopped, START + DAY)
    records = transition_records(released, at_utc_ns=START + DAY, prev_hash=before.audit_head)
    with pytest.raises(AuditTapRefused, match="does not stand at the store's head"):
        rig.repository.commit_state_events(PreparedStateEvents(before, (released.state,), records))
    trip = _trip(stopped, TripKind.DATA_OUTAGE)
    with pytest.raises(ResumeRefusedError, match=AUDIT_FAILED):
        _act(rig, trip.trip_id, ResumeActor.HUMAN_SAFEBOX)
    assert len(rig.tap.records) == 1
    assert (_stamp(rig), _stored(rig)) == (before, stopped)
    assert rig.driver.audit_failures == 2


def test_a_refused_notice_keeps_the_committed_resume_and_its_notice() -> None:
    sink = RefusingSink()
    rig = _rig(_stopped(TripKind.DATA_OUTAGE), notices=sink)
    _at(rig, START + DAY)
    (resumed,) = _run(rig).resumed
    assert not resumed.delivered
    assert sink.offered == [resumed.notice]
    assert rig.driver.undelivered == (resumed.notice,)
    assert _stored(rig).trips == ()
    assert len(rig.tap.records) == 2


@pytest.mark.parametrize("path", ["run", "act"])
def test_a_resume_waits_for_the_book_admission_lock(path: str) -> None:
    rig = _rig(_stopped(TripKind.DATA_OUTAGE))
    trip = _trip(_stored(rig), TripKind.DATA_OUTAGE)
    _at(rig, START + DAY)

    async def act() -> ResumeRun | Resumed:
        if path == "run":
            return await rig.driver.run(PAPER)
        return await rig.driver.resume(PAPER, trip.trip_id, actor=ResumeActor.SYSTEM, reason="act")

    async def scenario() -> tuple[bool, ResumeRun | Resumed]:
        async with rig.repository.admission(PAPER):
            task = asyncio.create_task(act())
            await asyncio.sleep(0)
            await asyncio.sleep(0)
            waiting = not task.done()
        return waiting, await task

    waiting, outcome = asyncio.run(scenario())
    assert waiting
    assert isinstance(outcome, Resumed) or len(outcome.resumed) == 1
    assert _stored(rig).trips == ()


def _competitor(rig: Rig, races: int) -> Callable[[], None]:
    """A publication racing the driver ``races`` times: each commits one more observation of the
    stored state (a state unit with no event, one second after the last), moving the stamp."""
    lost: list[int] = []

    def compete() -> None:
        if len(lost) >= races:
            return
        lost.append(1)
        _commit_observation(rig, _stored(rig).last_observed_ns + SECOND)

    return compete


def _releases(rig: Rig) -> list[RiskEventRecord]:
    return [
        record
        for record in rig.tap.records
        if isinstance(record, RiskEventRecord) and isinstance(record.event, KillSwitchReleased)
    ]


@pytest.mark.parametrize("races", [1, 3])
def test_a_lost_publication_race_is_judged_again_on_the_latest_state(races: int) -> None:
    rig = _rig(_stopped(TripKind.DATA_OUTAGE))
    _at(rig, START + DAY)
    rig.conditions.before = _competitor(rig, races)
    (resumed,) = _run(rig).resumed
    assert len(rig.conditions.reads) == races + 1
    assert resumed.committed.before.revision == races
    assert resumed.notice.at_utc_ns == START + DAY
    assert [record.record_hash for record in _releases(rig)] == [resumed.notice.record_hash]
    assert _stored(rig).trips == ()
    verify_chain(rig.tap.records, start=GENESIS_HASH)


def test_every_lost_race_holds_the_trip_and_publishes_nothing() -> None:
    rig = _rig(_stopped(TripKind.DATA_OUTAGE))
    _at(rig, START + DAY)
    rig.conditions.before = _competitor(rig, 10)
    assert _held(_run(rig)) == [(TripKind.DATA_OUTAGE, RACES_LOST)]
    assert len(rig.conditions.reads) == 4
    assert _stamp(rig).revision == 4  # the competitor's four observations, nothing of the driver
    assert (_releases(rig), rig.sink.notices) == ([], ())
    assert _stored(rig).trip(TripKind.DATA_OUTAGE) is not None


def test_a_trip_released_by_a_competitor_is_held_as_unknown() -> None:
    rig = _rig(_stopped(TripKind.DATA_OUTAGE))
    _at(rig, START + DAY)
    released: list[StateEventsCommitted] = []

    def release_once() -> None:
        if released:
            return
        snapshot = rig.repository.read(PAPER)
        assert snapshot is not None
        transition = _released(_stored(rig), START + DAY)
        records = transition_records(
            transition, at_utc_ns=START + DAY, prev_hash=snapshot.stamp.audit_head
        )
        unit = PreparedStateEvents(snapshot.stamp, (transition.state,), records)
        committed = rig.repository.commit_state_events(unit)
        assert isinstance(committed, StateEventsCommitted)
        released.append(committed)

    rig.conditions.before = release_once
    assert _held(_run(rig)) == [(TripKind.DATA_OUTAGE, "unknown trip")]
    assert len(rig.conditions.reads) == 1
    assert [record.record_hash for record in _releases(rig)] == [released[0].records[0].record_hash]
    assert rig.sink.notices == ()


# --- the memory state unit -------------------------------------------------------------------


def _released(state: RiskState, at: int) -> StateTransition:
    trip = _trip(state, TripKind.DATA_OUTAGE)
    facts = ResumeFacts(now_ns=at, condition_holds=False, reconciled=True, positions_flat=True)
    return resume(state, ResumeActor.SYSTEM, trip.trip_id, AUTOMATIC_REASON, facts, policy=L0)


def _engaged(state: RiskState, kind: TripKind, at: int) -> StateTransition:
    """``kind`` engaged on ``state`` by its condition at ``at``, with its one engage event."""
    transition = evaluate_trips(
        state, RiskObservation(now_ns=at, equity=EQUITY, active_conditions=(kind,)), L0
    )
    assert [type(event) for event in transition.events] == [KillSwitchEngaged]
    return transition


def _forged(forgery: str, stopped: RiskState, stamp: AdmissionStamp) -> PreparedStateEvents:
    """A unit that is not one audited transition of the stored state, by ``forgery``."""
    at, head = START + DAY, stamp.audit_head
    released = _released(stopped, at)
    (release,) = released.events
    updates: tuple[RiskState, ...] = (released.state,)
    if forgery == "state before event":
        state_record = to_record(released.state, at_utc_ns=at, prev_hash=head)
        event_record = RiskEventRecord(
            record_kind=RecordKind.RISK_EVENT,
            prev_hash=state_record.record_hash,
            at_utc_ns=at,
            event=release,
        ).sealed()
        return PreparedStateEvents(stamp, updates, (state_record, event_record))
    transition = released
    if forgery == "silent release":
        transition = released.model_copy(update={"events": ()})
    elif forgery == "kept trip":
        transition = released.model_copy(update={"state": stopped})
        updates = (stopped,)
    elif forgery == "silent engagement":
        engaged = _engaged(stopped, TripKind.AI_FAULT, START + 2 * SECOND)
        transition = engaged.model_copy(update={"events": ()})
        updates = (engaged.state,)
    elif forgery == "foreign event":
        foreign = release.model_copy(update={"book": RiskBook.LIVE})
        transition = released.model_copy(update={"events": (foreign,)})
    elif forgery == "foreign kind":
        breach = LimitBreached(
            event_kind=EventKind.LIMIT_BREACHED,
            book=PAPER,
            code=RiskCode.LIMIT_LEVERAGE,
            used=D(1),
            limit=D(1),
        )
        transition = released.model_copy(update={"events": (release, breach)})
    elif forgery == "phantom release":
        phantom = release.model_copy(update={"trip_id": "trip_phantom"})
        transition = released.model_copy(update={"state": stopped, "events": (phantom,)})
        updates = (stopped,)
    elif forgery == "double release":
        transition = released.model_copy(update={"events": (release, release)})
    elif forgery in {"engage standing", "engage absent"}:
        engage = (
            _engaged(_start(), TripKind.DATA_OUTAGE, START)  # the stored trip's own engagement
            if forgery == "engage standing"
            else _engaged(stopped, TripKind.AI_FAULT, START + 2 * SECOND)
        ).events[0]
        transition = StateTransition(state=stopped, events=(engage,))
        updates = (stopped,)
    elif forgery == "undeclared update":
        updates = ()
    elif forgery == "broken chain":
        head = "1" * 64
    return PreparedStateEvents(
        stamp, updates, transition_records(transition, at_utc_ns=at, prev_hash=head)
    )


@pytest.mark.parametrize(
    "forgery",
    [
        "silent release",
        "kept trip",
        "silent engagement",
        "foreign event",
        "foreign kind",
        "phantom release",
        "double release",
        "engage standing",
        "engage absent",
        "undeclared update",
        "broken chain",
        "state before event",
    ],
)
def test_the_state_unit_refuses_an_unaudited_or_inconsistent_transition(forgery: str) -> None:
    stopped = _stopped(TripKind.DATA_OUTAGE)
    rig = _rig(stopped)
    stamp = _stamp(rig)
    with pytest.raises(AuditWriteError) as raised:
        rig.repository.commit_state_events(_forged(forgery, stopped, stamp))
    assert type(raised.value) is AuditWriteError  # the store's own refusal, not the tap's
    assert (_stamp(rig), rig.tap.records) == (stamp, [])
    assert _stored(rig) == stopped


def test_the_state_unit_publishes_one_audited_transition_once() -> None:
    stopped = _stopped(TripKind.DATA_OUTAGE)
    rig = _rig(stopped)
    stamp = _stamp(rig)
    released = _released(stopped, START + DAY)
    records = transition_records(released, at_utc_ns=START + DAY, prev_hash=stamp.audit_head)
    unit = PreparedStateEvents(stamp, (released.state,), records)
    committed = rig.repository.commit_state_events(unit)
    assert isinstance(committed, StateEventsCommitted)
    assert committed.before == stamp
    assert committed.after == AdmissionStamp(PAPER, 1, records[-1].record_hash) == _stamp(rig)
    assert committed.records == records
    pairs = zip(committed.records, records, strict=True)
    assert all(copy is not original for copy, original in pairs)  # detached copies
    assert committed.states_after == (released.state,)
    assert tuple(rig.tap.records) == records
    snapshot = rig.repository.read(PAPER)
    assert snapshot is not None
    assert snapshot.ledger == empty_ledger(PAPER)
    assert isinstance(rig.repository.commit_state_events(unit), Stale)  # a replay is stale
    assert _stamp(rig) == committed.after
    with pytest.raises(InvalidCommit):
        rig.repository.commit_state_events(cast("PreparedStateEvents", (stamp, (), records)))


@pytest.mark.parametrize("mixed", [False, True], ids=["engage", "engage-and-release"])
def test_the_state_unit_publishes_an_audited_engagement(mixed: bool) -> None:
    stopped = _stopped(TripKind.DATA_OUTAGE)
    rig = _rig(stopped)
    stamp = _stamp(rig)
    transition = _engaged(stopped, TripKind.AI_FAULT, START + 2 * SECOND)
    if mixed:  # one transition releases DATA_OUTAGE and engages AI_FAULT
        released = _released(transition.state, START + DAY)
        transition = StateTransition(
            state=released.state, events=(*transition.events, *released.events)
        )
    records = transition_records(transition, at_utc_ns=START + DAY, prev_hash=stamp.audit_head)
    committed = rig.repository.commit_state_events(
        PreparedStateEvents(stamp, (transition.state,), records)
    )
    assert isinstance(committed, StateEventsCommitted)
    assert tuple(rig.tap.records) == records
    assert [type(record.event) for record in records if isinstance(record, RiskEventRecord)] == [
        KillSwitchEngaged,
        *([KillSwitchReleased] if mixed else []),
    ]
    kinds = {trip.kind for trip in _stored(rig).trips}
    assert kinds == ({TripKind.AI_FAULT} if mixed else {TripKind.AI_FAULT, TripKind.DATA_OUTAGE})
    assert _stored(rig) == transition.state


def test_a_state_unit_keeps_the_ledger_cash_holds_and_receipts_of_committed_decisions() -> None:
    case = _case()
    repo = _repo(case)
    decision = _unit(repo, case)
    committed = repo.commit(decision)
    assert isinstance(committed, Committed)
    before = repo.read(case[0].book)
    assert before is not None
    assert len(before.ledger.items) == len(before.cash_holds) == 1  # the entry and its cash
    anchor = repo.load_context(decision.records[-1].record_hash)
    assert anchor is not None
    (state,) = before.states
    records = transition_records(
        StateTransition(state=state),
        at_utc_ns=case[1].now_utc_ns,
        prev_hash=before.stamp.audit_head,
    )
    observed = repo.commit_state_events(PreparedStateEvents(before.stamp, (state,), records))
    assert isinstance(observed, StateEventsCommitted)
    after = repo.read(case[0].book)
    assert after is not None
    assert after.stamp == observed.after != before.stamp
    assert (after.ledger, after.cash_holds, after.states) == (
        before.ledger,
        before.cash_holds,
        before.states,
    )
    assert repo.lookup(EvaluationRequest(case[0])) == committed.receipt
    assert repo.load_context(decision.records[-1].record_hash) == anchor
    retried = repo.commit(decision)
    assert isinstance(retried, Committed)
    assert retried.duplicate
    assert retried.receipt == committed.receipt


def test_a_state_unit_loses_a_race_after_its_validation(monkeypatch: pytest.MonkeyPatch) -> None:
    """A competitor publishes between the unit's off-lock validation and its swap: the unit
    answers Stale under the publication lock and the competitor's root stands."""
    stopped = _stopped(TripKind.DATA_OUTAGE)
    rig = _rig(stopped)
    stamp = _stamp(rig)
    validate = memory_store._trip_events  # the off-lock validation step the race follows
    armed = [True]
    competing: list[StateEventsCommitted] = []

    def racing(*args: Any) -> None:
        if armed.pop() if armed else False:
            competing.append(_commit_observation(rig, START + 2 * SECOND))
        validate(*args)

    monkeypatch.setattr(memory_store, "_trip_events", racing)
    released = _released(stopped, START + DAY)
    records = transition_records(released, at_utc_ns=START + DAY, prev_hash=stamp.audit_head)
    answer = rig.repository.commit_state_events(
        PreparedStateEvents(stamp, (released.state,), records)
    )
    (competitor,) = competing
    assert answer == Stale(competitor.after)
    assert _stamp(rig) == competitor.after
    assert tuple(rig.tap.records) == competitor.records
    assert _stored(rig).trip(TripKind.DATA_OUTAGE) is not None


# --- the collaborators ----------------------------------------------------------------------


def test_the_driver_takes_exact_collaborators_and_ports() -> None:
    conditions: ResumeConditionSource = Conditions()
    delay: BrainDelaySource = Delay()
    sink: ResumeNoticeSink = MemoryNoticeSink()
    refusing: ResumeNoticeSink = RefusingSink()
    journal: ResumeJournalSink = MemoryResumeJournal()
    for port, value in (
        (ResumeConditionSource, conditions),
        (BrainDelaySource, delay),
        (ResumeNoticeSink, sink),
        (ResumeNoticeSink, refusing),
        (ResumeJournalSink, journal),
        (ResumeJournalSink, RefusingJournal()),
    ):
        assert isinstance(value, port)
    repository = _rig(_start()).repository
    for wrong in (
        {"brain_delay": object()},
        {"guard": object()},
        {"notices": object()},
        {"journal": object()},
    ):
        with pytest.raises(TypeError):
            ResumeDriver(repository, conditions, **cast("dict[str, Any]", wrong))
    with pytest.raises(TypeError):
        ResumeDriver(repository, conditions, policy=cast("RiskPolicy", object()))
    with pytest.raises(TypeError):
        ResumeDriver(cast("MemoryRiskRepository", object()), conditions)
    with pytest.raises(TypeError):
        ResumeDriver(repository, cast("ResumeConditionSource", object()))
    driver = ResumeDriver(repository, conditions)
    assert isinstance(driver.journal, MemoryResumeJournal)
    assert isinstance(driver.notices, MemoryNoticeSink)
    with pytest.raises(TypeError):
        asyncio.run(driver.run(cast("RiskBook", "PAPER")))
    with pytest.raises(TypeError):
        asyncio.run(driver.resume(PAPER, "trip", actor=cast("ResumeActor", "SYSTEM"), reason="act"))
    with pytest.raises(ResumeRefusedError, match="unknown trip"):
        asyncio.run(driver.resume(PAPER, "trip_none", actor=ResumeActor.SYSTEM, reason="act"))
    with pytest.raises(TypeError):
        MemoryNoticeSink().append(cast("ResumeNotice", "notice"))
    with pytest.raises(TypeError):
        MemoryResumeJournal().append(cast("ResumeAuditFailure", "failure"))


@pytest.mark.parametrize(
    "fields",
    [
        {"reconciled": 1, "positions_flat": True},
        {"reconciled": True, "positions_flat": "yes"},
        {"reconciled": True, "positions_flat": True, "holding": {TripKind.DATA_OUTAGE}},
        {"reconciled": True, "positions_flat": True, "holding": frozenset({"DATA_OUTAGE"})},
    ],
)
def test_resume_conditions_take_exact_values(fields: dict[str, object]) -> None:
    with pytest.raises(TypeError):
        ResumeConditions(**cast("dict[str, Any]", fields))
