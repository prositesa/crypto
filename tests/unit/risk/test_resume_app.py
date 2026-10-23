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
from trader.risk.clock_source import OwnedClockConfig
from trader.risk.inputs import RepositoryClock
from trader.risk.memory_store import (
    AdmissionStamp,
    InvalidCommit,
    MemoryRiskRepository,
    PreparedStateEvents,
    Stale,
    StateEventsCommitted,
)
from trader.risk.resume import (
    AUDIT_FAILED,
    AUTOMATIC_REASON,
    NO_OWNED_TIME,
    RACES_LOST,
    BrainDelaySource,
    MemoryNoticeSink,
    ResumeConditions,
    ResumeConditionSource,
    Resumed,
    ResumeDriver,
    ResumeNotice,
    ResumeNoticeSink,
    ResumeRun,
)
from trader_domain.clock import NS_PER_S, ClockOffsetPolicy, ManualClock
from trader_domain.guard_wire import GuardFacts, HumanResume, HumanResumeKind
from trader_domain.risk_book import RiskScope
from trader_domain.risk_intent import IntentEffect, RiskBook
from trader_domain.risk_ports import AuditWriteError
from trader_domain.risk_records import (
    GENESIS_HASH,
    KillSwitchReleased,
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
    if clean:  # the condition clears now: the same moment's resume goes through
        rig.conditions.answer = CLEAR
        assert [item.notice.kind for item in _run(rig).resumed] == [kind]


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


@pytest.mark.parametrize(("kind", "human_kind"), HUMAN_ONLY)
def test_a_human_only_trip_refuses_system_and_human_and_clears_only_with_the_safe_box_record(
    kind: TripKind, human_kind: HumanResumeKind
) -> None:
    record = HumanResume(
        resume_id="hr_1", kind=human_kind, scope=tuple(VenueId), at_ns=START + 2 * SECOND
    )
    stopped = _stopped(kind)
    trip = _trip(stopped, kind)
    assert (trip.scope, trip.condition_holds) == (RiskScope.aggregate(), False)
    rig = _rig(stopped, guard=StaticGuard(snapshot=quiet_guard(human_resumes=(record,))))
    _at(rig, START + DAY)
    before = _stamp(rig)
    only = "only HUMAN_SAFEBOX may release a human-only stop"
    assert _held(_run(rig)) == [(kind, only)]  # SYSTEM, with his record in the facts
    for actor in (ResumeActor.SYSTEM, ResumeActor.HUMAN):
        with pytest.raises(ResumeRefusedError, match=only):
            _act(rig, trip.trip_id, actor)
    assert (_stamp(rig), rig.tap.records, rig.sink.notices) == (before, [], ())
    for source, refusal in (
        (None, "a human-only trip requires the safe-box record"),
        (StaticGuard(snapshot=None), "a human-only trip requires the safe-box record"),
        (
            StaticGuard(snapshot=cast("GuardFacts", {"human_resumes": (record,)})),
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
    after = _stored(rig)
    assert after.trip(kind) is None
    assert after.consumed_resumes == ("hr_1",)
    _assert_audited(rig, resumed, trip, ResumeActor.HUMAN_SAFEBOX, ReleaseCause.USER_RESUME, act)
    assert (resumed.notice.actor, resumed.notice.scope) == (
        ResumeActor.HUMAN_SAFEBOX,
        RiskScope.aggregate(),
    )
    assert rig.sink.notices == (resumed.notice,)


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


def test_a_failed_audit_publishes_nothing_and_sends_no_notice() -> None:
    rig = _rig(_stopped(TripKind.DATA_OUTAGE))
    rig.tap.failing = True
    _at(rig, START + DAY)
    before = _stamp(rig)
    assert _held(_run(rig)) == [(TripKind.DATA_OUTAGE, AUDIT_FAILED)]
    assert _stamp(rig) == before
    assert _stored(rig).trip(TripKind.DATA_OUTAGE) is not None
    assert rig.sink.notices == ()
    rig.tap.failing = False
    assert len(_run(rig).resumed) == 1
    assert [record.record_kind for record in rig.tap.records] == [
        RecordKind.RISK_EVENT,
        RecordKind.RISK_STATE,
    ]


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


def test_a_run_waits_for_the_book_admission_lock() -> None:
    rig = _rig(_stopped(TripKind.DATA_OUTAGE))
    _at(rig, START + DAY)

    async def scenario() -> tuple[bool, ResumeRun]:
        async with rig.repository.admission(PAPER):
            task = asyncio.create_task(rig.driver.run(PAPER))
            await asyncio.sleep(0)
            await asyncio.sleep(0)
            waiting = not task.done()
        return waiting, await task

    waiting, run = asyncio.run(scenario())
    assert waiting
    assert len(run.resumed) == 1


def _competitor(rig: Rig, races: int) -> Callable[[], None]:
    """A publication racing the driver ``races`` times: each commits one more observation of the
    stored state (a state unit with no event, one second after the last), moving the stamp."""
    lost: list[int] = []

    def compete() -> None:
        if len(lost) >= races:
            return
        lost.append(1)
        snapshot = rig.repository.read(PAPER)
        assert snapshot is not None
        (state,) = snapshot.states
        at = state.last_observed_ns + SECOND
        observed = evaluate_trips(state, RiskObservation(now_ns=at, equity=EQUITY), L0)
        assert observed.events == ()
        records = transition_records(observed, at_utc_ns=at, prev_hash=snapshot.stamp.audit_head)
        unit = PreparedStateEvents(snapshot.stamp, (observed.state,), records)
        assert isinstance(rig.repository.commit_state_events(unit), StateEventsCommitted)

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


# --- the memory state unit -------------------------------------------------------------------


def _released(state: RiskState, at: int) -> StateTransition:
    trip = _trip(state, TripKind.DATA_OUTAGE)
    facts = ResumeFacts(now_ns=at, condition_holds=False, reconciled=True, positions_flat=True)
    return resume(state, ResumeActor.SYSTEM, trip.trip_id, AUTOMATIC_REASON, facts, policy=L0)


def _forged(forgery: str, stopped: RiskState, stamp: AdmissionStamp) -> PreparedStateEvents:
    """A unit that is not one audited transition of the stored state, by ``forgery``."""
    at, head = START + DAY, stamp.audit_head
    released = _released(stopped, at)
    updates: tuple[RiskState, ...] = (released.state,)
    if forgery == "state before event":
        state_record = to_record(released.state, at_utc_ns=at, prev_hash=head)
        event_record = RiskEventRecord(
            record_kind=RecordKind.RISK_EVENT,
            prev_hash=state_record.record_hash,
            at_utc_ns=at,
            event=released.events[0],
        ).sealed()
        return PreparedStateEvents(stamp, updates, (state_record, event_record))
    transition = released
    if forgery == "silent release":
        transition = released.model_copy(update={"events": ()})
    elif forgery == "kept trip":
        transition = released.model_copy(update={"state": stopped})
        updates = (stopped,)
    elif forgery == "silent engagement":
        engaged = evaluate_trips(
            stopped,
            RiskObservation(
                now_ns=START + 2 * SECOND, equity=EQUITY, active_conditions=(TripKind.AI_FAULT,)
            ),
            L0,
        )
        transition = engaged.model_copy(update={"events": ()})
        updates = (engaged.state,)
    elif forgery == "foreign event":
        foreign = released.events[0].model_copy(update={"book": RiskBook.LIVE})
        transition = released.model_copy(update={"events": (foreign,)})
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
        "undeclared update",
        "broken chain",
        "state before event",
    ],
)
def test_the_state_unit_refuses_an_unaudited_or_inconsistent_transition(forgery: str) -> None:
    stopped = _stopped(TripKind.DATA_OUTAGE)
    rig = _rig(stopped)
    stamp = _stamp(rig)
    with pytest.raises(AuditWriteError):
        rig.repository.commit_state_events(_forged(forgery, stopped, stamp))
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


# --- the collaborators ----------------------------------------------------------------------


def test_the_driver_takes_exact_collaborators_and_ports() -> None:
    conditions: ResumeConditionSource = Conditions()
    delay: BrainDelaySource = Delay()
    sink: ResumeNoticeSink = MemoryNoticeSink()
    refusing: ResumeNoticeSink = RefusingSink()
    for port, value in (
        (ResumeConditionSource, conditions),
        (BrainDelaySource, delay),
        (ResumeNoticeSink, sink),
        (ResumeNoticeSink, refusing),
    ):
        assert isinstance(value, port)
    repository = _rig(_start()).repository
    for wrong in ({"brain_delay": object()}, {"guard": object()}, {"notices": object()}):
        with pytest.raises(TypeError):
            ResumeDriver(repository, conditions, **cast("dict[str, Any]", wrong))
    with pytest.raises(TypeError):
        ResumeDriver(repository, conditions, policy=cast("RiskPolicy", object()))
    with pytest.raises(TypeError):
        ResumeDriver(cast("MemoryRiskRepository", object()), conditions)
    with pytest.raises(TypeError):
        ResumeDriver(repository, cast("ResumeConditionSource", object()))
    driver = ResumeDriver(repository, conditions)
    with pytest.raises(TypeError):
        asyncio.run(driver.run(cast("RiskBook", "PAPER")))
    with pytest.raises(TypeError):
        asyncio.run(driver.resume(PAPER, "trip", actor=cast("ResumeActor", "SYSTEM"), reason="act"))
    with pytest.raises(ResumeRefusedError, match="unknown trip"):
        asyncio.run(driver.resume(PAPER, "trip_none", actor=ResumeActor.SYSTEM, reason="act"))
    with pytest.raises(TypeError):
        MemoryNoticeSink().append(cast("ResumeNotice", "notice"))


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
