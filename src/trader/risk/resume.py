"""The automatic resume driver of the application layer (Phase 4 AMENDMENT 4, task P4-15).

"One press of GO LIVE, then the bot runs everything" (P4:1565-1572): a trip of the risk state
clears by itself, actor SYSTEM, when the L0 resume (risk_state.resume) allows it: a transient trip
once its condition has been false continuously for transient_cool_s and the reconciliation is
clean, a market-loss trip after loss_cool_s, a drawdown after drawdown_cool_s and its completed
flatten. ``ResumeDriver`` assembles the ResumeFacts of each trip of a book at one owned
exchange-corrected moment (the repository's clock, never host time; without one nothing resumes),
from the stored trip's clean timer, an injected ``ResumeConditionSource`` (reconciliation,
flatness and the conditions holding now, over every slot the trip's scope covers; unknown closes)
and an optional ``BrainDelaySource`` (the brains' discussion may delay a resume, never force one;
an unreadable answer delays), and calls the L0 resume. A reading that finds a trip's condition
holding, or unknown, restarts that trip's clean window at the next clear reading (the driver's
own memory, for the process lifetime like the memory store): the stored timer of the
observation path (risk_state.evaluate_trips) can only be made later, never earlier. The driver
decides nothing else itself: L0 refuses a HUMAN-only or GUARD-source trip (P4:1693, 1716), and
only a HUMAN_SAFEBOX act is given the safe box's records, so an automatic pass never holds them.

Every resume is audited before it takes effect: its KillSwitchReleased events and RiskStateRecords
are committed in one memory state unit (commit_state_events) under the book's admission lock, in
every state slot that holds the trip (a HUMAN-only stop is AGGREGATE-scoped, so one engagement in
two venue states has one id), and only then does one ``ResumeNotice`` go to the notice sink. The
memory sink is the Phase 4 outbox; delivery to him (e-mail) is P17's. A unit the audit could not
take publishes nothing: the trip stays, the failure is counted and journaled (INV-20, as in
RiskEngine), and the book's automatic resumes wait for his next safe-box act. The safe-box act
(actor HUMAN_SAFEBOX and a GuardFacts.human_resumes record from the injected guard source) is the
PAPER/test path; on LIVE its record comes from the sbox page (SI). The day-boundary release of the
daily latch needs a fresh equity mark and stays with the observation path.
Nothing here sends, dispatches or reads a host clock, id or random source.
"""

from contextlib import suppress
from dataclasses import dataclass
from typing import Final, Protocol, runtime_checkable

from trader.risk.inputs import RepositoryClock
from trader.risk.memory_store import (
    AuditTapRefused,
    BookSnapshot,
    InvalidCommit,
    NativeRiskRepository,
    PreparedStateEvents,
    StateEventsCommitted,
    is_native_repository,
)
from trader_domain.guard_wire import GuardFacts
from trader_domain.risk_book import RiskScope
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_ports import AuditWriteError, GuardFactsSource
from trader_domain.risk_records import (
    KillSwitchReleased,
    RecordKind,
    RiskEventRecord,
    RiskStateRecord,
)
from trader_domain.risk_state import (
    ResumeActor,
    ResumeFacts,
    ResumeRefusedError,
    RiskPolicy,
    RiskState,
    StateTransition,
    Trip,
    TripKind,
    resume,
    to_record,
)

AUTOMATIC_REASON: Final = "Automatic cooldown completed"
"""The audited reason of every SYSTEM resume (the words of risk_state._automatic_resumes)."""

NO_OWNED_TIME: Final = "no usable owned corrected time"
"""Why nothing resumes while the repository's owned clock has no corrected time (D3)."""

RACES_LOST: Final = "every publication race was lost; nothing was published"
"""Why a trip stays after _ATTEMPTS lost commits."""

AUDIT_FAILED: Final = "the audit write failed; nothing was published"
"""Why a trip stays when the audit tap did not take its unit: no resume takes effect unaudited
(risk_state: a failed append is never permission to resume)."""

UNIT_REFUSED: Final = "the store refused the resume unit as inconsistent; nothing was published"
"""Why a trip stays when the store's own checks refused its unit (before the tap ran)."""

AUDIT_LATCHED: Final = (
    "an earlier resume of this book was not audited; waiting for his safe-box act"
)
"""Why a SYSTEM resume waits after a resume unit of its book was refused, until his next
committed HUMAN_SAFEBOX act on the book (AMENDMENT 4 lists an audit failure with the HUMAN-only
stops; P4-15 decision question (c))."""

_ATTEMPTS: Final = 4
"""Engineering work bound on lost publication races of one resume (a moved book revision, audit
head or root between its read and its commit): not a risk limit or a time (precedent
engine._ATTEMPTS). Exhaustion keeps the trip and publishes nothing."""

type _Key = tuple[RiskBook, RiskScope, str]
"""A stored trip: its book, its state slot and its id."""


@dataclass(frozen=True, slots=True, kw_only=True)
class ResumeConditions:
    """What one stopped scope shows now: a clean reconciliation, flat positions after a FLATTEN,
    and the trip kinds whose condition still holds. Phase 4 has no producer of these facts (the
    reconciliation is Phase 5's, H5-03); a test or the lab supplies them."""

    reconciled: bool
    positions_flat: bool
    holding: frozenset[TripKind] = frozenset()
    engine_restart_checked: bool = False
    reconciliation_corrected: bool = False
    liquidation_reviewed: bool = False

    def __post_init__(self) -> None:
        """Refuse anything but exact booleans and a frozenset of exact trip kinds."""
        if any(
            type(value) is not bool
            for value in (
                self.reconciled,
                self.positions_flat,
                self.engine_restart_checked,
                self.reconciliation_corrected,
                self.liquidation_reviewed,
            )
        ):
            raise TypeError("reconciliation and flatness are exact booleans")
        if type(self.holding) is not frozenset or any(
            type(kind) is not TripKind for kind in self.holding
        ):
            raise TypeError("the holding conditions are a frozenset of exact trip kinds")


@runtime_checkable
class ResumeConditionSource(Protocol):
    """The conditions of a stopped scope now (Phase 5 reconciliation and account reads)."""

    def resume_conditions(self, book: RiskBook, scope: RiskScope) -> ResumeConditions | None:
        """The conditions of ``scope`` of ``book`` now, or None when they are unknown."""
        ...


@runtime_checkable
class BrainDelaySource(Protocol):
    """The brains' discussion of a pending resume (AMENDMENT 4): it may delay, never force."""

    def delays(self, book: RiskBook, trip: Trip) -> bool:
        """True while the discussion holds the resume of ``trip``."""
        ...


@dataclass(frozen=True, slots=True, kw_only=True)
class ResumeNotice:
    """The notice of one audited resume, for him (AMENDMENT 4: every resume sends a notice).

    ``scope`` is the trip's scope; ``record_hash`` names the committed release event (the first,
    when the trip stood in several state slots).
    """

    book: RiskBook
    scope: RiskScope
    trip_id: str
    kind: TripKind
    actor: ResumeActor
    at_utc_ns: int
    record_hash: str
    text: str


@runtime_checkable
class ResumeNoticeSink(Protocol):
    """Where the notice of each committed resume goes; delivery to him is P17's (e-mail)."""

    def append(self, notice: ResumeNotice) -> None:
        """Keep ``notice``; may raise, and the committed resume stands."""
        ...


class MemoryNoticeSink:
    """Phase 4 memory outbox of resume notices, kept in order for the process lifetime."""

    def __init__(self) -> None:
        self._notices: list[ResumeNotice] = []

    def append(self, notice: ResumeNotice) -> None:
        """Keep ``notice``."""
        if type(notice) is not ResumeNotice:
            raise TypeError("the outbox keeps exact ResumeNotice values")
        self._notices.append(notice)

    @property
    def notices(self) -> tuple[ResumeNotice, ...]:
        """Every notice kept, oldest first."""
        return tuple(self._notices)


@dataclass(frozen=True, slots=True, kw_only=True)
class ResumeAuditFailure:
    """One resume whose unit the audit or the store refused (INV-20): nothing was published and
    the trip stays. ``error`` names the refusal (its type and short message)."""

    book: RiskBook
    scope: RiskScope
    trip_id: str
    kind: TripKind
    actor: ResumeActor
    at_utc_ns: int
    error: str


@runtime_checkable
class ResumeJournalSink(Protocol):
    """Where an unaudited resume goes: the EmergencyJournal's port (Phase 5 component, AR-P-05;
    RiskEngine's EmergencyJournalSink carries trade verdicts)."""

    def append(self, failure: ResumeAuditFailure) -> None:
        """Keep ``failure``; may raise, and the trip still stays."""
        ...


class MemoryResumeJournal:
    """Phase 4 memory sink of unaudited resumes, kept in order for the process lifetime."""

    def __init__(self) -> None:
        self._failures: list[ResumeAuditFailure] = []

    def append(self, failure: ResumeAuditFailure) -> None:
        """Keep ``failure``."""
        if type(failure) is not ResumeAuditFailure:
            raise TypeError("the journal keeps exact ResumeAuditFailure values")
        self._failures.append(failure)

    @property
    def failures(self) -> tuple[ResumeAuditFailure, ...]:
        """Every failure kept, oldest first."""
        return tuple(self._failures)


@dataclass(frozen=True, slots=True, kw_only=True)
class Resumed:
    """One audited resume: the committed state unit and the notice that followed it.

    ``delivered`` is False when the sink raised; the notice is then kept by the driver
    (``ResumeDriver.undelivered``), never lost.
    """

    notice: ResumeNotice
    committed: StateEventsCommitted
    delivered: bool


@dataclass(frozen=True, slots=True, kw_only=True)
class ResumeHeld:
    """A trip left in place: L0's refusal, or the driver's own reason (time, races, audit)."""

    book: RiskBook
    scope: RiskScope
    trip_id: str
    kind: TripKind
    reason: str


@dataclass(frozen=True, slots=True, kw_only=True)
class ResumeRun:
    """One automatic pass over a book at one owned moment (None: no corrected time)."""

    book: RiskBook
    at_utc_ns: int | None
    resumed: tuple[Resumed, ...]
    held: tuple[ResumeHeld, ...]


@dataclass(frozen=True, slots=True)
class _Act:
    """One resume attempt on one trip id (found again in every state slot at each read), the
    actor and the audited reason; ``trip`` is the first stored copy, naming the outcome."""

    book: RiskBook
    trip: Trip
    actor: ResumeActor
    reason: str

    def held(self, reason: str) -> ResumeHeld:
        return ResumeHeld(
            book=self.book,
            scope=self.trip.scope,
            trip_id=self.trip.trip_id,
            kind=self.trip.kind,
            reason=reason,
        )


def _require_book(book: RiskBook) -> None:
    if type(book) is not RiskBook:
        raise TypeError("an exact RiskBook is required")


def _distinct_trips(snapshot: BookSnapshot) -> tuple[Trip, ...]:
    """The first stored copy of each trip id of the book, in slot order."""
    first: dict[str, Trip] = {}
    for state in snapshot.states:
        for trip in state.trips:
            first.setdefault(trip.trip_id, trip)
    return tuple(first.values())


def _stored(snapshot: BookSnapshot, trip_id: str) -> tuple[tuple[RiskState, Trip], ...]:
    """Every state slot of the book that holds ``trip_id``, with its stored copy."""
    return tuple(
        (state, trip)
        for state in snapshot.states
        for trip in state.trips
        if trip.trip_id == trip_id
    )


def _with_trip(state: RiskState, trip: Trip) -> RiskState:
    """``state`` with its trip of ``trip``'s id replaced by ``trip`` (the judged copy only; the L0
    resume removes exactly that trip, so the copy is never published)."""
    if trip in state.trips:
        return state
    trips = tuple(trip if item.trip_id == trip.trip_id else item for item in state.trips)
    return state.model_copy(update={"trips": trips})


def _unit_records(
    transitions: tuple[StateTransition, ...], at_utc_ns: int, head: str
) -> tuple[RiskEventRecord | RiskStateRecord, ...]:
    """The audit-first chain of one state unit from ``head`` (KS-03), sealed as
    risk_state.transition_records seals one transition: every event, then every state record."""
    records: list[RiskEventRecord | RiskStateRecord] = []
    previous = head
    for transition in transitions:
        for event in transition.events:
            event_record = RiskEventRecord(
                record_kind=RecordKind.RISK_EVENT,
                prev_hash=previous,
                at_utc_ns=at_utc_ns,
                event=event,
            ).sealed()
            records.append(event_record)
            previous = event_record.record_hash
    for transition in transitions:
        state_record = to_record(transition.state, at_utc_ns=at_utc_ns, prev_hash=previous)
        records.append(state_record)
        previous = state_record.record_hash
    return tuple(records)


class ResumeDriver:
    """The automatic SYSTEM resume of AMENDMENT 4 over the memory repository (task P4-15).

    ``conditions`` is required: no Phase 4 component knows whether a scope is reconciled.
    ``brain_delay`` None means no discussion holds a resume. ``guard`` is read, for a
    HUMAN_SAFEBOX act only, for the GuardFacts.human_resumes records an L0 safe-box resume
    needs; None: no record. ``journal`` keeps every unaudited resume (a memory journal when
    None). ``policy`` carries the cool-offs (risk_state.RiskPolicy defaults).
    """

    def __init__(
        self,
        repository: NativeRiskRepository,
        conditions: ResumeConditionSource,
        *,
        brain_delay: BrainDelaySource | None = None,
        guard: GuardFactsSource | None = None,
        notices: ResumeNoticeSink | None = None,
        journal: ResumeJournalSink | None = None,
        policy: RiskPolicy | None = None,
    ) -> None:
        if not is_native_repository(repository):
            raise TypeError("the memory repository is required")
        if not isinstance(conditions, ResumeConditionSource):
            raise TypeError("the conditions are a ResumeConditionSource")
        if brain_delay is not None and not isinstance(brain_delay, BrainDelaySource):
            raise TypeError("the brain delay is a BrainDelaySource")
        if guard is not None and not isinstance(guard, GuardFactsSource):
            raise TypeError("the guard is a GuardFactsSource")
        if notices is not None and not isinstance(notices, ResumeNoticeSink):
            raise TypeError("the notices go to a ResumeNoticeSink")
        if journal is not None and not isinstance(journal, ResumeJournalSink):
            raise TypeError("the journal is a ResumeJournalSink")
        if policy is not None and type(policy) is not RiskPolicy:
            raise TypeError("the cool-offs are an exact RiskPolicy")
        self._repository = repository
        self._clock = RepositoryClock(repository)
        self._conditions = conditions
        self._brain_delay = brain_delay
        self._guard = guard
        self._notices: ResumeNoticeSink = MemoryNoticeSink() if notices is None else notices
        self._journal: ResumeJournalSink = MemoryResumeJournal() if journal is None else journal
        self._policy = RiskPolicy() if policy is None else policy
        self._undelivered: list[ResumeNotice] = []
        self._restarts: dict[_Key, int | None] = {}
        self._flat_since: dict[_Key, int] = {}
        self._audit_failures = 0
        self._latched: set[RiskBook] = set()

    @property
    def notices(self) -> ResumeNoticeSink:
        """The sink every committed resume's notice goes to."""
        return self._notices

    @property
    def journal(self) -> ResumeJournalSink:
        """The sink every unaudited resume goes to."""
        return self._journal

    @property
    def undelivered(self) -> tuple[ResumeNotice, ...]:
        """The notices of committed resumes the sink refused, oldest first."""
        return tuple(self._undelivered)

    @property
    def audit_failures(self) -> int:
        """How many resume units the audit or the store refused (INV-20)."""
        return self._audit_failures

    async def run(self, book: RiskBook) -> ResumeRun:
        """Try the SYSTEM resume of every trip of ``book`` at one owned corrected moment.

        Holds the book's admission lock, so no risk increase is decided across a resume.
        """
        _require_book(book)
        async with self._repository.admission(book):
            snapshot = self._snapshot(book)
            standing = {
                (book, state.scope, trip.trip_id)
                for state in snapshot.states
                for trip in state.trips
            }
            for key in tuple(self._restarts):
                if key[0] is book and key not in standing:
                    del self._restarts[key]
                    self._flat_since.pop(key, None)
            acts = tuple(
                _Act(book, trip, ResumeActor.SYSTEM, AUTOMATIC_REASON)
                for trip in _distinct_trips(snapshot)
            )
            now = self._clock.now_utc_ns()
            if now is None:
                return ResumeRun(
                    book=book,
                    at_utc_ns=None,
                    resumed=(),
                    held=tuple(act.held(NO_OWNED_TIME) for act in acts),
                )
            outcomes = tuple(self._attempt(act, now) for act in acts)
        return ResumeRun(
            book=book,
            at_utc_ns=now,
            resumed=tuple(item for item in outcomes if isinstance(item, Resumed)),
            held=tuple(item for item in outcomes if isinstance(item, ResumeHeld)),
        )

    async def resume(
        self, book: RiskBook, trip_id: str, *, actor: ResumeActor, reason: str
    ) -> Resumed:
        """One explicit resume act of ``actor`` on one trip, judged by the same L0 resume in
        every state slot that holds it, and committed in one unit.

        Raises ResumeRefusedError with the reason when the trip stays (HUMAN on a HUMAN-only
        trip; HUMAN_SAFEBOX without a matching unconsumed safe-box record; any L0 refusal).
        """
        _require_book(book)
        if type(trip_id) is not str or type(actor) is not ResumeActor or type(reason) is not str:
            raise TypeError("a resume names an exact trip id, actor and reason")
        async with self._repository.admission(book):
            trip = next(
                (item for item in _distinct_trips(self._snapshot(book)) if item.trip_id == trip_id),
                None,
            )
            if trip is None:
                raise ResumeRefusedError("unknown trip")
            now = self._clock.now_utc_ns()
            if now is None:
                raise ResumeRefusedError(NO_OWNED_TIME)
            outcome = self._attempt(_Act(book, trip, actor, reason), now)
        if isinstance(outcome, ResumeHeld):
            raise ResumeRefusedError(outcome.reason)
        return outcome

    def _snapshot(self, book: RiskBook) -> BookSnapshot:
        snapshot = self._repository.read(book)
        if snapshot is None:
            raise InvalidCommit("book is not configured")
        return snapshot

    def _attempt(self, act: _Act, now: int) -> Resumed | ResumeHeld:
        """Judge and commit one resume against the latest stored states, at most _ATTEMPTS
        times; audit first, then the notice."""
        # A prior audit refusal is retained in the failure journal. Each new attempt still
        # needs a successful atomic audited commit; no human act is needed to retry a repaired
        # store (HUMAN-WAITS-ONLY-20261127).
        guard = self._guard_facts() if act.actor is ResumeActor.HUMAN_SAFEBOX else None
        for _ in range(_ATTEMPTS):
            snapshot = self._snapshot(act.book)
            stored = _stored(snapshot, act.trip.trip_id)
            if not stored:
                return act.held("unknown trip")
            judged = self._judge(act, snapshot, stored, now, guard)
            if isinstance(judged, ResumeHeld):
                return judged
            outcome = self._publish(act, now, snapshot, stored, judged)
            if outcome is not None:
                return outcome
        return act.held(RACES_LOST)

    def _judge(
        self,
        act: _Act,
        snapshot: BookSnapshot,
        stored: tuple[tuple[RiskState, Trip], ...],
        now: int,
        guard: GuardFacts | None,
    ) -> tuple[StateTransition, ...] | ResumeHeld:
        """The L0 resume of the trip in each slot that holds it; the first refusal holds it."""
        readings: dict[RiskScope, ResumeConditions | None] = {}
        transitions: list[StateTransition] = []
        for state, trip in stored:
            conditions = self._trip_conditions(act.book, snapshot, state.scope, trip, readings)
            judged = self._observed((act.book, state.scope, trip.trip_id), trip, conditions, now)
            facts = self._facts(act.book, trip, conditions, now, guard)
            try:
                transitions.append(
                    resume(
                        _with_trip(state, judged),
                        act.actor,
                        trip.trip_id,
                        act.reason,
                        facts,
                        policy=self._policy,
                    )
                )
            except ResumeRefusedError as exc:
                return act.held(str(exc))
        return tuple(transitions)

    def _publish(
        self,
        act: _Act,
        now: int,
        snapshot: BookSnapshot,
        stored: tuple[tuple[RiskState, Trip], ...],
        transitions: tuple[StateTransition, ...],
    ) -> Resumed | ResumeHeld | None:
        """Commit the judged transitions in one audited unit, then send the notice; None: a lost
        race (the latest states are judged again)."""
        unit = PreparedStateEvents(
            snapshot.stamp,
            tuple(transition.state for transition in transitions),
            _unit_records(transitions, now, snapshot.stamp.audit_head),
        )
        try:
            result = self._repository.commit_state_events(unit)
        except AuditTapRefused as exc:
            return self._unaudited(act, now, AUDIT_FAILED, exc)
        except AuditWriteError as exc:
            return self._unaudited(act, now, UNIT_REFUSED, exc)
        if not isinstance(result, StateEventsCommitted):
            return None
        if act.actor is ResumeActor.HUMAN_SAFEBOX:
            self._latched.discard(act.book)
        for state, trip in stored:
            self._restarts.pop((act.book, state.scope, trip.trip_id), None)
        text = " ".join(dict.fromkeys(notice for item in transitions for notice in item.notices))
        return self._notify(act, now, text, result)

    def _facts(
        self,
        book: RiskBook,
        trip: Trip,
        conditions: ResumeConditions | None,
        now: int,
        guard: GuardFacts | None,
    ) -> ResumeFacts:
        """The facts of ``trip`` at ``now``: its stored condition or one holding now (or
        unknown) holds it; unknown conditions are neither reconciled nor flat."""
        return ResumeFacts(
            now_ns=now,
            condition_holds=conditions is None or trip.kind in conditions.holding,
            reconciled=conditions is not None and conditions.reconciled,
            positions_flat=conditions is not None and conditions.positions_flat,
            brain_delay=self._delayed(book, trip),
            guard=guard,
            clock_usable=True,  # ``now`` is the owned corrected time; without one nothing runs
            engine_restart_checked=conditions is not None and conditions.engine_restart_checked,
            reconciliation_corrected=conditions is not None and conditions.reconciliation_corrected,
            liquidation_reviewed=conditions is not None and conditions.liquidation_reviewed,
        )

    def _observed(
        self, key: _Key, trip: Trip, conditions: ResumeConditions | None, now: int
    ) -> Trip:
        """``trip`` as the driver's readings see it (AMENDMENT 4: false continuously for
        transient_cool_s). A reading that finds its condition holding, or unknown, restarts its
        clean window at the next clear reading; the window starts no earlier than the stored
        timer, and the L0 resume measures from it only for a trip it times by its clean window."""
        if trip.kind is TripKind.DRAWDOWN:
            flat_since = None
            if conditions is not None and conditions.positions_flat and conditions.reconciled:
                since = self._flat_since.get(key, trip.flat_since_ns)
                flat_since = now if since is None else since
                self._flat_since[key] = flat_since
            else:
                self._flat_since.pop(key, None)
            trip = trip.model_copy(update={"flat_since_ns": flat_since})
        if conditions is None or trip.kind in conditions.holding:
            self._restarts[key] = None
            return trip
        if key in self._restarts and self._restarts[key] is None:
            self._restarts[key] = now
        restart = self._restarts.get(key)
        stored = trip.clean_since_ns
        since = now if stored is None else stored
        if restart is not None:
            since = max(since, restart)
        return trip.model_copy(update={"clean_since_ns": since, "condition_holds": False})

    def _trip_conditions(
        self,
        book: RiskBook,
        snapshot: BookSnapshot,
        slot: RiskScope,
        trip: Trip,
        readings: dict[RiskScope, ResumeConditions | None],
    ) -> ResumeConditions | None:
        """The conditions of ``trip`` now, over its own slot and every configured slot its scope
        covers (an AGGREGATE stop: every venue of the book), each read once per attempt: all
        reconciled, all flat, any condition holding; one unknown slot makes them unknown."""
        covered = set(trip.scope.venues)
        scopes = dict.fromkeys(
            (
                slot,
                *(state.scope for state in snapshot.states if set(state.scope.venues) <= covered),
            )
        )
        answers: list[ResumeConditions] = []
        for scope in scopes:
            if scope not in readings:
                readings[scope] = self._scope_conditions(book, scope)
            answer = readings[scope]
            if answer is None:
                return None
            answers.append(answer)
        return ResumeConditions(
            reconciled=all(answer.reconciled for answer in answers),
            positions_flat=all(answer.positions_flat for answer in answers),
            holding=frozenset(kind for answer in answers for kind in answer.holding),
            engine_restart_checked=all(answer.engine_restart_checked for answer in answers),
            reconciliation_corrected=all(answer.reconciliation_corrected for answer in answers),
            liquidation_reviewed=all(answer.liquidation_reviewed for answer in answers),
        )

    def _scope_conditions(self, book: RiskBook, scope: RiskScope) -> ResumeConditions | None:
        try:
            answer = self._conditions.resume_conditions(book, scope)
        except Exception:  # noqa: BLE001 - an unreadable scope is unknown, never permission
            return None
        return answer if type(answer) is ResumeConditions else None

    def _delayed(self, book: RiskBook, trip: Trip) -> bool:
        source = self._brain_delay
        if source is None:
            return False
        try:
            answer = source.delays(book, trip)
        except Exception:  # noqa: BLE001 - an unreadable discussion delays, never forces
            return True
        return answer is not False

    def _guard_facts(self) -> GuardFacts | None:
        source = self._guard
        if source is None:
            return None
        try:
            facts = source.facts()
        except Exception:  # noqa: BLE001 - an unreadable safe box holds no resume record
            return None
        return facts if type(facts) is GuardFacts else None

    def _unaudited(self, act: _Act, now: int, reason: str, exc: AuditWriteError) -> ResumeHeld:
        """INV-20 for a resume: nothing was published and the trip stays; the refusal is
        counted and journaled, and the book's SYSTEM resumes wait for his safe-box act."""
        self._audit_failures += 1
        self._latched.add(act.book)
        failure = ResumeAuditFailure(
            book=act.book,
            scope=act.trip.scope,
            trip_id=act.trip.trip_id,
            kind=act.trip.kind,
            actor=act.actor,
            at_utc_ns=now,
            error=f"{type(exc).__name__}: {exc}",
        )
        with suppress(Exception):  # a failing journal never releases a trip
            self._journal.append(failure)
        return act.held(reason)

    def _notify(self, act: _Act, now: int, text: str, committed: StateEventsCommitted) -> Resumed:
        """The one notice of a committed resume, citing its (first) audited release event."""
        record_hash = next(
            record.record_hash
            for record in committed.records
            if isinstance(record, RiskEventRecord)
            and isinstance(record.event, KillSwitchReleased)
            and record.event.trip_id == act.trip.trip_id
        )
        notice = ResumeNotice(
            book=act.book,
            scope=act.trip.scope,
            trip_id=act.trip.trip_id,
            kind=act.trip.kind,
            actor=act.actor,
            at_utc_ns=now,
            record_hash=record_hash,
            text=text,
        )
        try:
            self._notices.append(notice)
        except Exception:  # noqa: BLE001 - the resume is committed; its notice is kept, not lost
            self._undelivered.append(notice)
            return Resumed(notice=notice, committed=committed, delivered=False)
        return Resumed(notice=notice, committed=committed, delivered=True)
