"""OP17 review scheduling, durable call reservations and delivery outbox.

Only Core-provided value snapshots enter this queue. A content id indexes work;
it authenticates no position, provider or pack and grants no trading authority.
The producer must build the actual MANAGE pack and validate ReviewV1 through the
real brain boundary. No wire role/schema is invented here. Code exits run in
PositionManager independently of these optional review calls.

The injected store atomically persists snapshots/outboxes before external calls.
It is an adapter to the existing E4 journal, never another database implementation.
"""

from __future__ import annotations

import asyncio
from copy import deepcopy
from dataclasses import dataclass, replace
from enum import StrEnum
from fractions import Fraction
from typing import Annotated, Protocol

from pydantic import Field, TypeAdapter

from trader_domain.canonical_json import content_id
from trader_domain.clock import NS_PER_S
from trader_domain.manage_eval import hard_deadline, r_multiple
from trader_domain.manage_vocab import ExitProfile, ManageState, ReviewDirective
from trader_domain.management_horizon import ManagementOperationHorizonV1
from trader_domain.risk_intent import MAX_REF_CHARS, RiskBook, TradeRef
from trader_domain.risk_money import FundingModel
from trader_domain.venues import InstrumentKey


def _absent_horizon(value: object) -> bool:
    return value is None


def _batch_deadline(batch: ReviewBatch) -> None:
    if batch.operation_horizon is None:
        if type(batch.deadline_ns) is not int:
            raise ValueError("a legacy batch requires its exchange deadline")
        _whole(batch.deadline_ns, "batch deadline")
        if batch.deadline_ns <= batch.created_ns:
            raise ValueError("a legacy batch requires a future exchange deadline")
    elif (
        type(batch.operation_horizon) is not ManagementOperationHorizonV1
        or batch.deadline_ns is not None
    ):
        raise ValueError("V2 uses only its original native horizon, no exchange deadline")


SHA256_HEX_CHARS = 64
DAY_NS = 86_400 * NS_PER_S
EVENT_DEDUPE_NS = 1_800 * NS_PER_S
TIME_STOP_NOTICE_NS = 900 * NS_PER_S
MFE_WAKE_R = Fraction(1)
MAE_WAKE_R = -Fraction(1, 2)


class ReviewPurpose(StrEnum):
    """OP17 quota categories, not brain_wire.CallPurpose values."""

    FAST_REVIEW = "FAST_REVIEW"
    MANAGE = "MANAGE"


class ReviewWake(StrEnum):
    FIRST_FILL = "FIRST_FILL"
    MFE = "MFE"
    MAE = "MAE"
    REGIME_FLIP = "REGIME_FLIP"
    BTC_SHOCK = "BTC_SHOCK"
    FUNDING_ALERT = "FUNDING_ALERT"
    TIME_STOP_SOON = "TIME_STOP_SOON"
    CORRELATION_DRIFT = "CORRELATION_DRIFT"
    LIQUIDATION_BURST = "LIQUIDATION_BURST"
    PERIODIC = "PERIODIC"


def _whole(value: int, name: str) -> None:
    if type(value) is not int or value < 0:
        raise ValueError(f"native nonnegative {name} required")


def _reference(value: str) -> None:
    if (
        type(value) is not str
        or not value
        or len(value) > MAX_REF_CHARS
        or any(not "!" <= c <= "~" for c in value)
    ):
        raise ValueError("a native bounded printable reference is required")


def _digest(value: str) -> None:
    if (
        type(value) is not str
        or len(value) != SHA256_HEX_CHARS
        or any(c not in "0123456789abcdef" for c in value)
    ):
        raise ValueError("the actual pack SHA256 must be lowercase hex")


@dataclass(frozen=True, slots=True, kw_only=True)
class ReviewPosition:
    """Frozen profile and current Core state, not evidence of ownership by itself."""

    book: RiskBook
    trade_ref: str
    key: InstrumentKey
    profile: ExitProfile
    funding_model: FundingModel
    state: ManageState
    fast_entry: bool
    closed: bool

    def __post_init__(self) -> None:
        if type(self.book) is not RiskBook or self.book not in {RiskBook.PAPER, RiskBook.LIVE}:
            raise ValueError("brain reviews belong only to actual PAPER/LIVE books")
        TypeAdapter(TradeRef).validate_python(self.trade_ref)
        if self.trade_ref == "NEW":
            raise ValueError("a review names an actual trade")
        if (
            type(self.key) is not InstrumentKey
            or type(self.profile) is not ExitProfile
            or type(self.state) is not ManageState
        ):
            raise TypeError("native key/profile/state snapshots required")
        if type(self.funding_model) is not FundingModel:
            raise TypeError("native FundingModel required")
        for flag in (self.fast_entry, self.closed):
            if type(flag) is not bool:
                raise TypeError("native factual lifecycle flags required")
        object.__setattr__(self, "key", replace(self.key))
        object.__setattr__(self, "profile", deepcopy(replace(self.profile)))
        object.__setattr__(self, "state", replace(self.state))


@dataclass(frozen=True, slots=True, kw_only=True)
class ReviewBatch:
    batch_ref: str
    book: RiskBook
    positions: tuple[ReviewPosition, ...]
    wake_reasons: tuple[tuple[ReviewWake, ...], ...]
    purpose: ReviewPurpose
    created_ns: int
    deadline_ns: int | None
    operation_horizon: Annotated[
        ManagementOperationHorizonV1 | None, Field(exclude_if=_absent_horizon)
    ] = None

    def __post_init__(self) -> None:
        _reference(self.batch_ref)
        _whole(self.created_ns, "batch time")
        _batch_deadline(self)
        if not self.positions:
            raise ValueError("a batch needs positions and a future deadline")
        if type(self.purpose) is not ReviewPurpose or type(self.positions) is not tuple:
            raise TypeError("native review purpose and positions tuple required")
        ids = [p.trade_ref for p in self.positions]
        if len(set(ids)) != len(ids) or any(
            p.book is not self.book or p.closed for p in self.positions
        ):
            raise ValueError("a batch contains distinct open positions of one book")
        if type(self.wake_reasons) is not tuple or len(self.wake_reasons) != len(self.positions):
            raise ValueError("captured wake reasons align with the batch positions")
        for reasons in self.wake_reasons:
            if type(reasons) is not tuple or any(type(wake) is not ReviewWake for wake in reasons):
                raise TypeError("captured wake reasons are native ReviewWake tuples")
            if tuple(wake for wake in ReviewWake if wake in reasons) != reasons:
                raise ValueError("captured wake reasons occur once in declaration order")
        if not any(self.wake_reasons):
            raise ValueError("a review batch has an actual periodic or event wake")

    @property
    def external_review_required(self) -> bool:
        """FAST/event wakes use external brains; routine-only batches go local first."""
        return any(
            wake is not ReviewWake.PERIODIC for reasons in self.wake_reasons for wake in reasons
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class PreparedReview:
    """Actual identities from the real producer, persisted before call()."""

    batch_ref: str
    request_ref: str
    pack_ref: str
    pack_sha256: str
    deadline_ns: int | None

    def __post_init__(self) -> None:
        for value in (self.batch_ref, self.request_ref, self.pack_ref):
            _reference(value)
        _digest(self.pack_sha256)
        if self.deadline_ns is not None:
            _whole(self.deadline_ns, "prepared deadline")


@dataclass(frozen=True, slots=True, kw_only=True)
class ReviewedPosition:
    trade_ref: str
    state_ver: int
    directive: ReviewDirective

    def __post_init__(self) -> None:
        TypeAdapter(TradeRef).validate_python(self.trade_ref)
        _whole(self.state_ver, "review state version")
        if type(self.directive) is not ReviewDirective:
            raise TypeError("native validated ReviewDirective required")
        object.__setattr__(self, "directive", replace(self.directive))
        if self.directive.state_ver != self.state_ver:
            raise ValueError("review envelope and directive versions differ")


@dataclass(frozen=True, slots=True, kw_only=True)
class ReviewReply:
    prepared: PreparedReview
    answers: tuple[ReviewedPosition, ...]

    def __post_init__(self) -> None:
        if type(self.prepared) is not PreparedReview or type(self.answers) is not tuple:
            raise TypeError("native reply identity and answers tuple required")
        object.__setattr__(self, "prepared", replace(self.prepared))
        if any(type(a) is not ReviewedPosition for a in self.answers):
            raise TypeError("native ReviewedPosition values required")
        object.__setattr__(self, "answers", tuple(replace(a) for a in self.answers))
        if len({a.trade_ref for a in self.answers}) != len(self.answers):
            raise ValueError("a reply cannot repeat a trade")


@dataclass(frozen=True, slots=True, kw_only=True)
class ReviewDelivery:
    delivery_ref: str
    book: RiskBook
    prepared: PreparedReview
    answer: ReviewedPosition


@dataclass(frozen=True, slots=True, kw_only=True)
class ReviewAlert:
    """The first missed review cycle of a book (REQ-11-12), latched per book until a delivery.

    ``reason`` names how the cycle of ``batch_ref`` was missed:

    * ``REVIEW_QUOTA``: the day's units open to the batch's purpose are spent. For a MANAGE batch
      that counts the units held for FIRST_FILL entries waiting behind their own book's call in
      flight (FAST_REVIEW is served before MANAGE), so this alert can come while reserved_today is
      still below max_per_day. Every due book a run refuses gets its own alert.
    * ``NO_REVIEW_REPLY``: a reserved call got no answer by its deadline (none, lost or late).
    * ``REVIEW_UNAVAILABLE``: the producer refused the batch with ``ReviewUnavailableError``.
    * ``REVIEW_PREPARE_FAILED``: preparing the batch raised another ``Exception``, or its result
      failed the producer contract checks of ``ReviewDue.run_once``; no call was sent.
    * ``NO_CURRENT_REVIEW``: the reply named no position still open at its captured version.
    """

    alert_ref: str
    book: RiskBook
    batch_ref: str
    reason: str


@dataclass(frozen=True, slots=True, kw_only=True)
class _Slot:
    """One open position in the queue.

    A reservation that is never prepared gives back the wakes it took from this position
    (``ReviewDue._abandon``), each kind at most once per position:

    * ``first_fill_given_back``: its FIRST_FILL wake was given back once;
    * ``event_wakes_given_back``: its event wakes were given back once. They are every other kind
      it can hold: MFE, MAE, REGIME_FLIP, BTC_SHOCK, FUNDING_ALERT, TIME_STOP_SOON,
      CORRELATION_DRIFT and LIQUIDATION_BURST (PERIODIC is never queued).

    Neither flag is ever reset, so neither kind comes back a second time for this position, even
    when new events queue new wakes later. The cadence (``last_review_ns``) the reservation
    restarted and the time-stop notice it spent (``noticed_deadline_ns``) stay as the reservation
    left them; a given-back wake keeps ``last_event_ns``, so it opens no new 30-minute dedupe.
    """

    position: ReviewPosition
    last_review_ns: int
    wakes: tuple[ReviewWake, ...] = ()
    last_event_ns: int | None = None
    noticed_deadline_ns: int | None = None
    first_fill_given_back: bool = False
    event_wakes_given_back: bool = False


@dataclass(frozen=True, slots=True, kw_only=True)
class _Pending:
    batch: ReviewBatch
    prepared: PreparedReview | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class ReviewQueueState:
    revision: int
    last_clock_ns: int
    source_sequence: int
    day_index: int
    reserved_today: int = 0
    slots: tuple[_Slot, ...] = ()
    pending: tuple[_Pending, ...] = ()
    deliveries: tuple[ReviewDelivery, ...] = ()
    alerts: tuple[ReviewAlert, ...] = ()
    missed_books: tuple[RiskBook, ...] = ()


class ReviewClock(Protocol):
    def corrected_utc_ns(self) -> int:
        """Exchange-corrected time; unavailable time raises rather than using host UTC."""
        ...


class ReviewQueueStore(Protocol):
    def load(self) -> ReviewQueueState | None:
        """Load an isolated complete snapshot from the existing journal adapter."""
        ...

    def commit(self, expected_revision: int | None, state: ReviewQueueState) -> None:
        """Atomic compare-and-swap plus durable journal/outbox; raise on any failure."""
        ...


class ReviewUnavailableError(RuntimeError):
    """The actual strict ReviewV1/pack/role capability is unavailable; no call was sent."""


class ReviewProducer(Protocol):
    def prepare(self, batch: ReviewBatch) -> PreparedReview:
        """Build the real MANAGE request/pack; refuse while actual ReviewV1 is unavailable.

        This stage sends no provider call. Only the owning brain implementation
        chooses its actual role chain/schema and checks all M22 pack inputs.
        """
        ...

    async def call(self, batch: ReviewBatch, prepared: PreparedReview) -> ReviewReply | None:
        """Return a real validated bound reply or no answer; no debate or guessed schema."""
        ...


class ReviewSink(Protocol):
    async def deliver(self, delivery: ReviewDelivery) -> None:
        """Idempotent by delivery_ref; recheck deadline/current owned trade/version.

        Apply through PositionManager.handle(REVIEW), whose existing L0
        manage_merge and fresh Risk/Execution decide the effect.
        Returning acknowledges journalled intake, not venue execution/protection.
        """
        ...


class ReviewDue:
    """One queue; code management never awaits this object to make its own exits.

    interval_ns/max_per_day come from manage.review settings; timeout_ns from the
    real caller's response budget. The fixed 30m dedupe and 15m notice are OP17.
    A reserved uncertain call consumes quota and is never automatically repeated.
    FAST_REVIEW is served before MANAGE: a MANAGE batch never takes the last daily units
    while FIRST_FILL entries wait behind their own book's call in flight.

    A reservation that is never prepared keeps its unit but is journalled as a missed cycle and
    gives back the wakes it took before the error is re-raised (``_abandon``): the FIRST_FILL
    wake, and the event wakes (MFE, MAE, REGIME_FLIP, BTC_SHOCK, FUNDING_ALERT, TIME_STOP_SOON,
    CORRELATION_DRIFT, LIQUIDATION_BURST; TIME_STOP_SOON when the reservation's own run noticed
    the deadline). Each kind comes back at most once per position (``_Slot``). The two bounds:

    * a persistent preparation failure spends at most one extra unit per position on its
      FIRST_FILL wake (two units on a FAST entry's FIRST_FILL wake, then one per cadence like any
      position);
    * it spends at most one extra unit per position on its event wakes.

    A retry that takes both kinds back at once spends one unit for both. A given-back event wake
    never outranks a FIRST_FILL wake, so the FAST entries of the other books are still served
    first. The cadence the reservation restarted is not given back (``last_review_ns`` keeps the
    reservation time), and the time-stop notice is spent (only its wake comes back).

    Accepted trade-off: the bound has no time spacing. When a second preparation fails right
    after the first (a run straight after a transient error), the one retry is spent at once:
    the FAST review then waits for the cadence and is served as MANAGE. Only the book's first
    REVIEW_PREPARE_FAILED alert signals this, because ``_miss`` latches the book until a delivery.

    A ``ReviewUnavailableError`` refusal gives nothing back (``run_once``).
    """

    def __init__(
        self,
        *,
        clock: ReviewClock,
        store: ReviewQueueStore,
        interval_ns: int,
        max_per_day: int,
        timeout_ns: int | None,
    ) -> None:
        for value in (interval_ns, max_per_day):
            _whole(value, "review configuration")
            if value == 0:
                raise ValueError("review configuration must be positive")
        if timeout_ns is not None:
            _whole(timeout_ns, "legacy response budget")
            if timeout_ns == 0:
                raise ValueError("legacy response budget must be positive")
        self._clock = clock
        self._store = store
        self._interval_ns = interval_ns
        self._max_per_day = max_per_day
        self._timeout_ns = timeout_ns
        self._lock = asyncio.Lock()

    def _load(self) -> tuple[ReviewQueueState, int | None, int]:
        now = self._clock.corrected_utc_ns()
        _whole(now, "review clock")
        stored = self._store.load()
        if stored is None:
            return (
                ReviewQueueState(
                    revision=0, last_clock_ns=now, source_sequence=-1, day_index=now // DAY_NS
                ),
                None,
                now,
            )
        if type(stored) is not ReviewQueueState:
            raise TypeError("native ReviewQueueState required")
        state = deepcopy(stored)
        for value in (state.revision, state.last_clock_ns, state.day_index, state.reserved_today):
            _whole(value, "review journal counter")
        if type(state.source_sequence) is not int or state.source_sequence < -1:
            raise ValueError("native ordered source cursor required")
        if now < state.last_clock_ns:
            raise ValueError("review exchange clock regressed")
        if state.day_index != now // DAY_NS:
            state = replace(state, day_index=now // DAY_NS, reserved_today=0)
        return state, stored.revision, now

    def _save(self, state: ReviewQueueState, expected: int | None, now: int) -> ReviewQueueState:
        value = replace(state, revision=0 if expected is None else expected + 1, last_clock_ns=now)
        self._store.commit(expected, deepcopy(value))
        return value

    @staticmethod
    def _key(position: ReviewPosition) -> tuple[str, str]:
        return position.book.value, position.trade_ref

    @staticmethod
    def _wake(slot: _Slot, reason: ReviewWake, now: int) -> _Slot:
        wakes = tuple(w for w in ReviewWake if w in {*slot.wakes, reason})
        if slot.last_event_ns is not None and now - slot.last_event_ns < EVENT_DEDUPE_NS:
            return replace(slot, wakes=wakes) if slot.wakes else slot
        return replace(slot, wakes=wakes, last_event_ns=now)

    async def observe(self, position: ReviewPosition, *, sequence: int) -> None:
        """Ordered Core outbox snapshot; closing removes active data, not journal history."""
        position = deepcopy(replace(position))
        _whole(sequence, "source sequence")
        async with self._lock:
            state, expected, now = self._load()
            updated = self._observed(state, position, sequence, now)
            if updated is not state:
                self._save(updated, expected, now)

    def _observed(
        self, state: ReviewQueueState, position: ReviewPosition, sequence: int, now: int
    ) -> ReviewQueueState:
        """The SAME transition, callable inside an original DB-only Writer callback."""
        if sequence <= state.source_sequence:
            return state
        if position.state.fill_ns > now:
            raise ValueError("a review position has a future fill")
        key = self._key(position)
        old = next((s for s in state.slots if self._key(s.position) == key), None)
        if old is not None and (
            position.key != old.position.key
            or position.profile != old.position.profile
            or position.funding_model is not old.position.funding_model
        ):
            raise ValueError("review observes the same frozen entry profile and model")
        if old is not None and (
            position.state.fill_ns != old.position.state.fill_ns
            or position.state.hard_deadline_ns > old.position.state.hard_deadline_ns
        ):
            raise ValueError("review cannot change entry time or extend the hard deadline")
        if old is not None and position.state.state_ver < old.position.state.state_ver:
            raise ValueError("position state version regressed")
        slots = [s for s in state.slots if self._key(s.position) != key]
        if not position.closed:
            slot = (
                replace(old, position=position)
                if old is not None
                else _Slot(position=position, last_review_ns=position.state.fill_ns)
            )
            if old is None and position.fast_entry:
                slot = replace(slot, wakes=(ReviewWake.FIRST_FILL,), last_event_ns=now)
            for price, reason, threshold in (
                (position.state.best_mark, ReviewWake.MFE, MFE_WAKE_R),
                (position.state.worst_mark, ReviewWake.MAE, MAE_WAKE_R),
            ):
                value = r_multiple(position.profile, price)
                crossed = value >= threshold if reason is ReviewWake.MFE else value <= threshold
                before_price = (
                    (
                        old.position.state.best_mark
                        if reason is ReviewWake.MFE
                        else old.position.state.worst_mark
                    )
                    if old is not None
                    else None
                )
                before = (
                    r_multiple(position.profile, before_price) if before_price is not None else None
                )
                first_cross = before is None or (
                    before < threshold if reason is ReviewWake.MFE else before > threshold
                )
                if crossed and first_cross:
                    slot = self._wake(slot, reason, now)
            slots.append(slot)
        return replace(
            state,
            slots=tuple(sorted(slots, key=lambda s: self._key(s.position))),
            source_sequence=sequence,
        )

    def _expire_management(
        self, state: ReviewQueueState, *, monotonic_ns: int, boot_id: str, time_namespace: str
    ) -> ReviewQueueState:
        """Only actual native-domain facts retire V2, never either UTC clock."""
        pending: list[_Pending] = []
        for item in state.pending:
            horizon = item.batch.operation_horizon
            if horizon is not None and (
                (boot_id, time_namespace) == (horizon.boot_id, horizon.time_namespace)
                and monotonic_ns >= horizon.deadline_mono_ns
            ):
                state = self._miss(state, item.batch, "NO_REVIEW_REPLY")
            else:
                pending.append(item)
        return replace(state, pending=tuple(pending))

    def _complete_management(
        self, state: ReviewQueueState, batch: ReviewBatch, prepared: PreparedReview
    ) -> ReviewQueueState:
        """Pure reservation transition; native composition verifies its real receipt.

        This grants no financial action and never synthesizes a legacy reply.
        Only the original Core Writer may persist a V2 completion after checking
        normalized P9 delivery and its actual same-FULL intake/effect record.
        """
        self._bound(batch, prepared)
        if batch.operation_horizon is None:
            raise ReviewUnavailableError("native completion requires its original horizon")
        return replace(
            state,
            pending=tuple(row for row in state.pending if row.batch.batch_ref != batch.batch_ref),
            missed_books=tuple(book for book in state.missed_books if book is not batch.book),
        )

    async def notice(
        self, book: RiskBook, trade_ref: str, reason: ReviewWake, *, sequence: int
    ) -> None:
        """A regime/portfolio/funding/event wake; never creates an unknown position."""
        _whole(sequence, "source sequence")
        if type(book) is not RiskBook:
            raise TypeError("native RiskBook required")
        TypeAdapter(TradeRef).validate_python(trade_ref)
        if type(reason) is not ReviewWake or reason in {ReviewWake.FIRST_FILL, ReviewWake.PERIODIC}:
            raise ValueError("an event notice needs an actual event reason")
        async with self._lock:
            state, expected, now = self._load()
            if sequence <= state.source_sequence:
                return
            slots = tuple(
                self._wake(s, reason, now)
                if s.position.book is book and s.position.trade_ref == trade_ref
                else s
                for s in state.slots
            )
            self._save(replace(state, slots=slots, source_sequence=sequence), expected, now)

    @staticmethod
    def _miss(state: ReviewQueueState, batch: ReviewBatch, reason: str) -> ReviewQueueState:
        if batch.book in state.missed_books:
            return state
        alert = ReviewAlert(
            alert_ref=content_id("rva_", {"batch": batch.batch_ref, "reason": reason}),
            book=batch.book,
            batch_ref=batch.batch_ref,
            reason=reason,
        )
        return replace(
            state, alerts=(*state.alerts, alert), missed_books=(*state.missed_books, batch.book)
        )

    def _book_batch(
        self,
        state: ReviewQueueState,
        book: RiskBook,
        now: int,
        operation_horizon: ManagementOperationHorizonV1 | None = None,
    ) -> ReviewBatch:
        """One batch of every open position of ``book``, its FIRST_FILL entries at the HEAD."""
        book_slots = sorted(
            (s for s in state.slots if s.position.book is book),
            key=lambda s: (ReviewWake.FIRST_FILL not in s.wakes, s.position.trade_ref),
        )
        causes = tuple(
            slot.wakes
            or ((ReviewWake.PERIODIC,) if now - slot.last_review_ns >= self._interval_ns else ())
            for slot in book_slots
        )
        ref = content_id(
            "rvb_",
            {
                "book": book.value,
                "created_ns": now,
                "revision": state.revision,
                "positions": [
                    [
                        slot.position.trade_ref,
                        slot.position.state.state_ver,
                        [wake.value for wake in wakes],
                    ]
                    for slot, wakes in zip(book_slots, causes, strict=True)
                ],
            },
        )
        if operation_horizon is None and self._timeout_ns is None:
            raise ReviewUnavailableError("original response horizon is unavailable")
        deadline = None
        if operation_horizon is None:
            if self._timeout_ns is None:
                raise ReviewUnavailableError("original response horizon is unavailable")
            deadline = now + self._timeout_ns
        return ReviewBatch(
            batch_ref=ref,
            book=book,
            positions=tuple(s.position for s in book_slots),
            wake_reasons=causes,
            purpose=ReviewPurpose.FAST_REVIEW
            if any(ReviewWake.FIRST_FILL in s.wakes for s in book_slots)
            else ReviewPurpose.MANAGE,
            created_ns=now,
            deadline_ns=deadline,
            operation_horizon=operation_horizon,
        )

    def _begin(
        self, state: ReviewQueueState, now: int
    ) -> tuple[ReviewQueueState, ReviewBatch | None]:
        """Retain the original legacy override contract unchanged."""
        return self._begin_management(state, now, None)

    def _begin_management(
        self,
        state: ReviewQueueState,
        now: int,
        operation_horizon: ManagementOperationHorizonV1 | None,
    ) -> tuple[ReviewQueueState, ReviewBatch | None]:
        pending: list[_Pending] = []
        for item in state.pending:
            if item.batch.operation_horizon is not None or operation_horizon is not None:
                # Only an actual same-domain native measurement may retire V2.
                # A legacy original without H stays UNKNOWN in the native path.
                pending.append(item)
                continue
            deadline = (
                item.prepared.deadline_ns if item.prepared is not None else item.batch.deadline_ns
            )
            if deadline is None:
                raise ValueError("legacy reservation deadline missing")
            if now >= deadline:
                state = self._miss(state, item.batch, "NO_REVIEW_REPLY")
            else:
                pending.append(item)
        state = replace(state, pending=tuple(pending))
        slots: list[_Slot] = []
        for old in state.slots:
            slot = old
            deadline = hard_deadline(slot.position.profile, slot.position.state)
            if (
                deadline - TIME_STOP_NOTICE_NS <= now < deadline
                and slot.noticed_deadline_ns != deadline
            ):
                slot = replace(
                    self._wake(slot, ReviewWake.TIME_STOP_SOON, now), noticed_deadline_ns=deadline
                )
            slots.append(slot)
        state = replace(state, slots=tuple(slots))
        occupied = {p.batch.book for p in pending}
        due = [
            s
            for s in slots
            if s.position.book not in occupied
            and (s.wakes or now - s.last_review_ns >= self._interval_ns)
        ]
        if not due:
            return state, None
        chosen = min(
            due,
            key=lambda s: (
                ReviewWake.FIRST_FILL not in s.wakes,
                s.position.book.value,
                s.position.trade_ref,
            ),
        )
        book = chosen.position.book
        batch = self._book_batch(state, book, now, operation_horizon)
        # FAST_REVIEW before MANAGE (OP17, CallBudget order): a MANAGE batch never takes the
        # units still needed by FIRST_FILL entries waiting behind their own book's call in flight.
        held = (
            0
            if batch.purpose is ReviewPurpose.FAST_REVIEW
            else len(
                {
                    s.position.book
                    for s in slots
                    if s.position.book in occupied and ReviewWake.FIRST_FILL in s.wakes
                }
            )
        )
        if state.reserved_today + held >= self._max_per_day:
            # REQ-11-12 for every book: each due book this run refuses misses its cycle, and the
            # first missed cycle of each one gets its own alert (_miss latches it per book).
            state = self._miss(state, batch, "REVIEW_QUOTA")
            for other in sorted({s.position.book for s in due} - {book}, key=lambda b: b.value):
                state = self._miss(
                    state, self._book_batch(state, other, now, operation_horizon), "REVIEW_QUOTA"
                )
            return state, None
        state = replace(
            state,
            pending=(*state.pending, _Pending(batch=batch)),
            reserved_today=state.reserved_today + 1,
            slots=tuple(
                replace(s, last_review_ns=now, wakes=()) if s.position.book is book else s
                for s in slots
            ),
        )
        return state, batch

    async def run_once(self, producer: ReviewProducer, sink: ReviewSink) -> ReviewBatch | None:
        """Drain the intake outbox, reserve one book batch, call outside the lock, then deliver.

        The outbox is drained before the reservation: a stuck intake stops the run before any
        quota is spent or wake cleared, so every reservation is prepared in its own run.

        ``ReviewUnavailableError`` from ``producer.prepare`` journals REVIEW_UNAVAILABLE and gives
        no wake back: until OP10's real producer exists it is the steady state (every batch is
        refused while the actual ReviewV1 capability is missing), so the reservation keeps the
        wakes it cleared and the book waits for its cadence or a new event, instead of coming
        back for a call that is certainly refused again.

        Any other ``Exception`` of ``producer.prepare``, and a result that fails the producer
        contract checks (``_bound``), is journalled by ``_abandon``, which gives back the wakes
        the reservation took (``_taken``), before it is re-raised unchanged. A ``BaseException``
        that is not an ``Exception`` propagates unjournalled: the reservation stays pending until
        its deadline, and the next run after it records NO_REVIEW_REPLY.
        """
        await self.drain(sink)
        async with self._lock:
            state, expected, now = self._load()
            before = state
            state, batch = self._begin(state, now)
            self._save(state, expected, now)
        if batch is None:
            return None
        taken = self._taken(before, state, batch, now)
        try:
            prepared = self._bound(batch, producer.prepare(deepcopy(batch)))
        except ReviewUnavailableError:
            async with self._lock:
                state, expected, now = self._load()
                state = self._miss(state, batch, "REVIEW_UNAVAILABLE")
                self._save(
                    replace(
                        state,
                        pending=tuple(
                            p for p in state.pending if p.batch.batch_ref != batch.batch_ref
                        ),
                    ),
                    expected,
                    now,
                )
            return deepcopy(batch)
        except Exception:
            await self._abandon(batch, taken)
            raise
        async with self._lock:
            state, expected, now = self._load()
            if prepared.deadline_ns is None:
                raise ReviewUnavailableError("V2 completion requires its native owner")
            if now >= prepared.deadline_ns:
                state = self._miss(state, batch, "NO_REVIEW_REPLY")
                self._save(
                    replace(
                        state,
                        pending=tuple(
                            p for p in state.pending if p.batch.batch_ref != batch.batch_ref
                        ),
                    ),
                    expected,
                    now,
                )
                return batch
            captured = {p.trade_ref: p.state.state_ver for p in batch.positions}
            if not any(
                s.position.book is batch.book
                and captured.get(s.position.trade_ref) == s.position.state.state_ver
                for s in state.slots
            ):
                self._save(
                    replace(
                        state,
                        pending=tuple(
                            p for p in state.pending if p.batch.batch_ref != batch.batch_ref
                        ),
                    ),
                    expected,
                    now,
                )
                return deepcopy(batch)
            pending = tuple(
                replace(p, prepared=prepared) if p.batch.batch_ref == batch.batch_ref else p
                for p in state.pending
            )
            self._save(replace(state, pending=pending), expected, now)
        reply = await producer.call(deepcopy(batch), deepcopy(prepared))
        async with self._lock:
            state, expected, now = self._load()
            state = self._finish(state, batch, prepared, reply, now)
            self._save(state, expected, now)
        await self.drain(sink)
        return deepcopy(batch)

    def _taken(
        self, before: ReviewQueueState, after: ReviewQueueState, batch: ReviewBatch, now: int
    ) -> dict[tuple[str, str], frozenset[ReviewWake]]:
        """The wakes the reservation of ``batch`` cleared, per position of its book.

        ``before`` is the state ``_begin`` started from and ``after`` the state it reserved. The
        wakes queued in ``before`` are taken (FIRST_FILL included). So is TIME_STOP_SOON when
        ``_begin`` noticed the position's deadline in this run, which changed the slot's
        ``noticed_deadline_ns``, and its ``_wake`` queued the wake rather than drop it under the
        30-minute dedupe. That notice is never repeated for the same deadline.
        """
        noticed = {
            self._key(s.position): s.noticed_deadline_ns
            for s in after.slots
            if s.position.book is batch.book
        }
        taken: dict[tuple[str, str], frozenset[ReviewWake]] = {}
        for slot in before.slots:
            key = self._key(slot.position)
            if key not in noticed:
                continue
            wakes = set(slot.wakes)
            if (
                noticed[key] != slot.noticed_deadline_ns
                and ReviewWake.TIME_STOP_SOON
                in self._wake(slot, ReviewWake.TIME_STOP_SOON, now).wakes
            ):
                wakes.add(ReviewWake.TIME_STOP_SOON)
            if wakes:
                taken[key] = frozenset(wakes)
        return taken

    @staticmethod
    def _bound(batch: ReviewBatch, prepared: PreparedReview) -> PreparedReview:
        """The producer contract: a native PreparedReview binding this batch and its deadline."""
        if type(prepared) is not PreparedReview:
            raise TypeError("native PreparedReview required")
        prepared = replace(prepared)
        if prepared.batch_ref != batch.batch_ref:
            raise ValueError("prepared review belongs to another batch")
        if batch.operation_horizon is not None:
            if prepared.deadline_ns is not None:
                raise ValueError("V2 prepared metadata has no exchange expiry")
            return prepared
        if (
            prepared.deadline_ns is None
            or batch.deadline_ns is None
            or not batch.created_ns < prepared.deadline_ns <= batch.deadline_ns
        ):
            raise ValueError("prepared review does not bind this batch and deadline")
        return prepared

    @staticmethod
    def _requeued(slot: _Slot, wakes: frozenset[ReviewWake]) -> _Slot:
        """``slot`` with ``wakes`` queued again, kept in ReviewWake order. ``last_event_ns`` is
        unchanged, so a given-back wake starts no new 30-minute dedupe window."""
        queued = {*slot.wakes, *wakes}
        return replace(slot, wakes=tuple(w for w in ReviewWake if w in queued))

    async def _abandon(
        self, batch: ReviewBatch, taken: dict[tuple[str, str], frozenset[ReviewWake]]
    ) -> None:
        """Journal a reservation that was never prepared; the caller then re-raises its error.

        As on the REVIEW_UNAVAILABLE path, the batch leaves pending, so its book is free again.
        It keeps its quota unit (a reserved unit is spent) and records the book's first missed
        cycle with its alert (REQ-11-12, REVIEW_PREPARE_FAILED). Unlike that path, it gives back
        the wakes the reservation took from each position (``taken``, see ``_taken``), each kind
        at most once per position:

        * the FIRST_FILL wake, while ``first_fill_given_back`` is unset, so the FAST review stays
          at the HEAD of the queue for one retry instead of waiting for the next cadence;
        * the event wakes (every other kind: MFE, MAE, REGIME_FLIP, BTC_SHOCK, FUNDING_ALERT,
          TIME_STOP_SOON, CORRELATION_DRIFT, LIQUIDATION_BURST), while ``event_wakes_given_back``
          is unset. An MFE/MAE crossing or a time-stop notice is never observed again, and a
          notice is not repeated, so without this the review those wakes asked for would be lost.

        The flags are set here and never reset. A position whose kind was already given back
        keeps it cleared and waits for its cadence like any position. A persistent failure (a
        producer defect, or a result that keeps failing the contract checks of ``_bound``)
        therefore spends at most one extra unit per position on its FIRST_FILL wake (two units on
        a FAST entry's FIRST_FILL wake) and at most one extra unit per position on its event
        wakes. It cannot keep the FAST entries of the other books from being served, because a
        FIRST_FILL wake outranks every event wake. The cadence (``last_review_ns``) and the spent
        time-stop notice (``noticed_deadline_ns``) stay as the reservation set them.

        There is no time spacing (accepted trade-off): a second failure right after the first
        spends the one retry at once, the FAST review then waits for the cadence as MANAGE, and
        only the book's first REVIEW_PREPARE_FAILED alert signals it.

        No provider call was sent. If this commit fails, its journal error propagates with the
        original error as its ``__context__``: nothing is given back, and the reservation stays
        pending until its deadline, when the next run records NO_REVIEW_REPLY.
        """
        async with self._lock:
            state, expected, now = self._load()
            state = self._miss(state, batch, "REVIEW_PREPARE_FAILED")
            slots: list[_Slot] = []
            for old in state.slots:
                slot = old
                took = taken.get(self._key(slot.position), frozenset())
                first_fill = took & {ReviewWake.FIRST_FILL}
                events = took - first_fill
                if first_fill and not slot.first_fill_given_back:
                    slot = replace(self._requeued(slot, first_fill), first_fill_given_back=True)
                if events and not slot.event_wakes_given_back:
                    slot = replace(self._requeued(slot, events), event_wakes_given_back=True)
                slots.append(slot)
            pending = tuple(p for p in state.pending if p.batch.batch_ref != batch.batch_ref)
            self._save(replace(state, slots=tuple(slots), pending=pending), expected, now)

    def _finish(
        self,
        state: ReviewQueueState,
        batch: ReviewBatch,
        prepared: PreparedReview,
        reply: ReviewReply | None,
        now: int,
    ) -> ReviewQueueState:
        live = next((p for p in state.pending if p.batch.batch_ref == batch.batch_ref), None)
        if live is None:
            return state
        if reply is not None:
            if type(reply) is not ReviewReply:
                raise TypeError("native ReviewReply required")
            reply = deepcopy(replace(reply))
            if reply.prepared != prepared:
                raise ValueError("review reply belongs to another request or pack")
        state = replace(
            state, pending=tuple(p for p in state.pending if p.batch.batch_ref != batch.batch_ref)
        )
        if prepared.deadline_ns is None:
            raise ReviewUnavailableError("V2 completion requires its native owner")
        if reply is None or now >= prepared.deadline_ns:
            return self._miss(state, batch, "NO_REVIEW_REPLY")
        captured = {p.trade_ref: p for p in batch.positions}
        active = {
            s.position.trade_ref: s.position for s in state.slots if s.position.book is batch.book
        }
        deliveries: list[ReviewDelivery] = []
        for answer in reply.answers:
            was, current = captured.get(answer.trade_ref), active.get(answer.trade_ref)
            if was is None:
                raise ValueError("reply names a position outside the captured book batch")
            if answer.state_ver != was.state.state_ver:
                raise ValueError("reply version does not bind the captured position")
            if current is None or current.state.state_ver != answer.state_ver:
                continue
            deliveries.append(
                ReviewDelivery(
                    delivery_ref=content_id(
                        "rvd_",
                        {
                            "batch": batch.batch_ref,
                            "trade": answer.trade_ref,
                            "state_ver": answer.state_ver,
                        },
                    ),
                    book=batch.book,
                    prepared=prepared,
                    answer=answer,
                )
            )
        if not deliveries:
            return self._miss(state, batch, "NO_CURRENT_REVIEW") if active else state
        return replace(
            state,
            deliveries=(*state.deliveries, *deliveries),
            missed_books=tuple(b for b in state.missed_books if b is not batch.book),
        )

    async def drain(self, sink: ReviewSink) -> None:
        """Retry journalled intake deliveries only, never a provider call."""
        async with self._lock:
            state, _, _ = self._load()
            deliveries = tuple(state.deliveries)
        for delivery in deliveries:
            async with self._lock:
                state, _, now = self._load()
                current = next(
                    (
                        s.position
                        for s in state.slots
                        if s.position.book is delivery.book
                        and s.position.trade_ref == delivery.answer.trade_ref
                    ),
                    None,
                )
                eligible = (
                    current is not None
                    and current.state.state_ver == delivery.answer.state_ver
                    and delivery.prepared.deadline_ns is not None
                    and now < delivery.prepared.deadline_ns
                )
            if eligible:
                await sink.deliver(deepcopy(delivery))
            async with self._lock:
                state, expected, now = self._load()
                self._save(
                    replace(
                        state,
                        deliveries=tuple(
                            d for d in state.deliveries if d.delivery_ref != delivery.delivery_ref
                        ),
                    ),
                    expected,
                    now,
                )

    async def acknowledge_alert(self, alert_ref: str) -> None:
        """Acknowledge the Core notification outbox without sending a message here."""
        _reference(alert_ref)
        async with self._lock:
            state, expected, now = self._load()
            self._save(
                replace(state, alerts=tuple(a for a in state.alerts if a.alert_ref != alert_ref)),
                expected,
                now,
            )

    def snapshot(self) -> ReviewQueueState:
        """An isolated queue view, including missed-cycle alerts and uncertain calls."""
        state, _, _ = self._load()
        return deepcopy(state)
