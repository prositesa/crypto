"""The automatic resume driver of the application layer (Phase 4 AMENDMENT 4, task P4-15).

"One press of GO LIVE, then the bot runs everything" (P4:1565-1572): a trip of the risk state
clears by itself, actor SYSTEM, when the L0 resume (risk_state.resume) allows it: a transient trip
once its condition has been false for transient_cool_s and the reconciliation is clean, a
market-loss trip after loss_cool_s, a drawdown after drawdown_cool_s and its completed flatten.
``ResumeDriver`` assembles the ResumeFacts of each trip of a book at one owned exchange-corrected
moment (the repository's clock, never host time; without one nothing resumes), from the stored
trip's clean timer, an injected ``ResumeConditionSource`` (reconciliation, flatness and the
conditions holding now; unknown closes) and an optional ``BrainDelaySource`` (the brains'
discussion may delay a resume, never force one; an unreadable answer delays), and calls the L0
resume. It decides nothing itself: L0 refuses a HUMAN-only or GUARD-source trip (P4:1693, 1716).

Every resume is audited before it takes effect: its KillSwitchReleased event and its
RiskStateRecord are committed in one memory state unit (commit_state_events) under the book's
admission lock, and only then does one ``ResumeNotice`` go to the notice sink. The memory sink is
the Phase 4 outbox; delivery to him (e-mail) is P17's. The safe-box act (actor HUMAN_SAFEBOX and a
GuardFacts.human_resumes record from the injected guard source) is the PAPER/test path; on LIVE
its record comes from the sbox page (SI). The day-boundary release of the daily latch needs a
fresh equity mark and stays with the observation path (risk_state.evaluate_trips).
Nothing here sends, dispatches or reads a host clock, id or random source.
"""

from dataclasses import dataclass
from typing import Final, Protocol, runtime_checkable

from trader.risk.inputs import RepositoryClock
from trader.risk.memory_store import (
    BookSnapshot,
    InvalidCommit,
    MemoryRiskRepository,
    PreparedStateEvents,
    StateEventsCommitted,
)
from trader_domain.guard_wire import GuardFacts
from trader_domain.risk_book import RiskScope
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_ports import AuditWriteError, GuardFactsSource
from trader_domain.risk_records import KillSwitchReleased, RiskEventRecord
from trader_domain.risk_state import (
    ResumeActor,
    ResumeFacts,
    ResumeRefusedError,
    RiskPolicy,
    RiskState,
    Trip,
    TripKind,
    resume,
    transition_records,
)

AUTOMATIC_REASON: Final = "Automatic cooldown completed"
"""The audited reason of every SYSTEM resume (the words of risk_state._automatic_resumes)."""

NO_OWNED_TIME: Final = "no usable owned corrected time"
"""Why nothing resumes while the repository's owned clock has no corrected time (D3)."""

RACES_LOST: Final = "every publication race was lost; nothing was published"
"""Why a trip stays after _ATTEMPTS lost commits."""

AUDIT_FAILED: Final = "the audit write failed; nothing was published"
"""Why a trip stays when the audit tap refused its unit: no resume takes effect unaudited
(risk_state: a failed append is never permission to resume)."""

_ATTEMPTS: Final = 4
"""Engineering work bound on lost publication races of one resume (a moved book revision, audit
head or root between its read and its commit): not a risk limit or a time (precedent
engine._ATTEMPTS). Exhaustion keeps the trip and publishes nothing."""


@dataclass(frozen=True, slots=True, kw_only=True)
class ResumeConditions:
    """What one stopped scope shows now: a clean reconciliation, flat positions after a FLATTEN,
    and the trip kinds whose condition still holds. Phase 4 has no producer of these facts (the
    reconciliation is Phase 5's, H5-03); a test or the lab supplies them."""

    reconciled: bool
    positions_flat: bool
    holding: frozenset[TripKind] = frozenset()

    def __post_init__(self) -> None:
        """Refuse anything but exact booleans and a frozenset of exact trip kinds."""
        if any(type(value) is not bool for value in (self.reconciled, self.positions_flat)):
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

    ``scope`` is the trip's scope; ``record_hash`` names the committed release event.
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
    """A trip left in place: L0's refusal, or the driver's own reason (time, races)."""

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
    """One resume attempt: the stored trip (found again in its state slot at each read), the
    actor and the audited reason."""

    book: RiskBook
    slot: RiskScope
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


class ResumeDriver:
    """The automatic SYSTEM resume of AMENDMENT 4 over the memory repository (task P4-15).

    ``conditions`` is required: no Phase 4 component knows whether a scope is reconciled.
    ``brain_delay`` None means no discussion holds a resume. ``guard`` is read for the
    GuardFacts.human_resumes records an L0 HUMAN_SAFEBOX resume needs; None: no record.
    ``policy`` carries the cool-offs (risk_state.RiskPolicy defaults).
    """

    def __init__(
        self,
        repository: MemoryRiskRepository,
        conditions: ResumeConditionSource,
        *,
        brain_delay: BrainDelaySource | None = None,
        guard: GuardFactsSource | None = None,
        notices: ResumeNoticeSink | None = None,
        policy: RiskPolicy | None = None,
    ) -> None:
        if type(repository) is not MemoryRiskRepository:
            raise TypeError("the memory repository is required")
        if not isinstance(conditions, ResumeConditionSource):
            raise TypeError("the conditions are a ResumeConditionSource")
        if brain_delay is not None and not isinstance(brain_delay, BrainDelaySource):
            raise TypeError("the brain delay is a BrainDelaySource")
        if guard is not None and not isinstance(guard, GuardFactsSource):
            raise TypeError("the guard is a GuardFactsSource")
        if notices is not None and not isinstance(notices, ResumeNoticeSink):
            raise TypeError("the notices go to a ResumeNoticeSink")
        if policy is not None and type(policy) is not RiskPolicy:
            raise TypeError("the cool-offs are an exact RiskPolicy")
        self._repository = repository
        self._clock = RepositoryClock(repository)
        self._conditions = conditions
        self._brain_delay = brain_delay
        self._guard = guard
        self._notices: ResumeNoticeSink = MemoryNoticeSink() if notices is None else notices
        self._policy = RiskPolicy() if policy is None else policy
        self._undelivered: list[ResumeNotice] = []

    @property
    def notices(self) -> ResumeNoticeSink:
        """The sink every committed resume's notice goes to."""
        return self._notices

    @property
    def undelivered(self) -> tuple[ResumeNotice, ...]:
        """The notices of committed resumes the sink refused, oldest first."""
        return tuple(self._undelivered)

    async def run(self, book: RiskBook) -> ResumeRun:
        """Try the SYSTEM resume of every trip of ``book`` at one owned corrected moment.

        Holds the book's admission lock, so no risk increase is decided across a resume.
        """
        _require_book(book)
        async with self._repository.admission(book):
            acts = tuple(
                _Act(book, state.scope, trip, ResumeActor.SYSTEM, AUTOMATIC_REASON)
                for state in self._snapshot(book).states
                for trip in state.trips
            )
            now = self._clock.now_utc_ns()
            if now is None:
                return ResumeRun(
                    book=book,
                    at_utc_ns=None,
                    resumed=(),
                    held=tuple(act.held(NO_OWNED_TIME) for act in acts),
                )
            guard = self._guard_facts()
            outcomes = tuple(self._attempt(act, now, guard) for act in acts)
        return ResumeRun(
            book=book,
            at_utc_ns=now,
            resumed=tuple(item for item in outcomes if isinstance(item, Resumed)),
            held=tuple(item for item in outcomes if isinstance(item, ResumeHeld)),
        )

    async def resume(
        self, book: RiskBook, trip_id: str, *, actor: ResumeActor, reason: str
    ) -> Resumed:
        """One explicit resume act of ``actor`` on one trip, judged by the same L0 resume.

        Raises ResumeRefusedError with the reason when the trip stays (HUMAN on a HUMAN-only
        trip; HUMAN_SAFEBOX without a matching unconsumed safe-box record; any L0 refusal).
        """
        _require_book(book)
        if type(trip_id) is not str or type(actor) is not ResumeActor or type(reason) is not str:
            raise TypeError("a resume names an exact trip id, actor and reason")
        async with self._repository.admission(book):
            act = next(
                (
                    _Act(book, state.scope, trip, actor, reason)
                    for state in self._snapshot(book).states
                    for trip in state.trips
                    if trip.trip_id == trip_id
                ),
                None,
            )
            if act is None:
                raise ResumeRefusedError("unknown trip")
            now = self._clock.now_utc_ns()
            if now is None:
                raise ResumeRefusedError(NO_OWNED_TIME)
            outcome = self._attempt(act, now, self._guard_facts())
        if isinstance(outcome, ResumeHeld):
            raise ResumeRefusedError(outcome.reason)
        return outcome

    def _snapshot(self, book: RiskBook) -> BookSnapshot:
        snapshot = self._repository.read(book)
        if snapshot is None:
            raise InvalidCommit("book is not configured")
        return snapshot

    def _attempt(self, act: _Act, now: int, guard: GuardFacts | None) -> Resumed | ResumeHeld:
        """Judge and commit one resume against the latest stored state, at most _ATTEMPTS
        times; audit first, then the notice."""
        for _ in range(_ATTEMPTS):
            snapshot = self._snapshot(act.book)
            state = next((item for item in snapshot.states if item.scope == act.slot), None)
            trip = (
                None
                if state is None
                else next((item for item in state.trips if item.trip_id == act.trip.trip_id), None)
            )
            if state is None or trip is None:
                return act.held("unknown trip")
            facts = self._facts(act.book, state, trip, now, guard)
            try:
                transition = resume(
                    state, act.actor, trip.trip_id, act.reason, facts, policy=self._policy
                )
            except ResumeRefusedError as exc:
                return act.held(str(exc))
            records = transition_records(
                transition, at_utc_ns=now, prev_hash=snapshot.stamp.audit_head
            )
            try:
                result = self._repository.commit_state_events(
                    PreparedStateEvents(snapshot.stamp, (transition.state,), records)
                )
            except AuditWriteError:
                return act.held(AUDIT_FAILED)
            if isinstance(result, StateEventsCommitted):
                return self._notify(act, now, " ".join(transition.notices), result)
        return act.held(RACES_LOST)

    def _facts(
        self, book: RiskBook, state: RiskState, trip: Trip, now: int, guard: GuardFacts | None
    ) -> ResumeFacts:
        """The facts of ``trip`` at ``now``: its stored clean timer or a condition holding now
        (or unknown) holds it; an unknown scope is neither reconciled nor flat."""
        conditions = self._scope_conditions(book, state.scope)
        return ResumeFacts(
            now_ns=now,
            condition_holds=trip.condition_holds
            or conditions is None
            or trip.kind in conditions.holding,
            reconciled=conditions is not None and conditions.reconciled,
            positions_flat=conditions is not None and conditions.positions_flat,
            brain_delay=self._delayed(book, trip),
            guard=guard,
            clock_usable=True,  # ``now`` is the owned corrected time; without one nothing runs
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

    def _notify(self, act: _Act, now: int, text: str, committed: StateEventsCommitted) -> Resumed:
        """The one notice of a committed resume, citing its audited release event."""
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
