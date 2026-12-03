"""Run OP15 management through durable prepare/dispatch/progress boundaries.

The caller supplies exchange-corrected time and observed market/position events.
The journal must atomically compare revisions and persist the complete snapshot
before returning. No database is opened here. The execution port owns P5's actual
idempotency, reconciliation, protective replacement and venue-specific writes;
this module never treats an ACK as a fill or as verified protective cover.

SYSTEM is journal provenance. The existing TradeIntent schema has AI/MANUAL only,
so management retains the original AI decision identity without minting authority.
The explicit execution request carries the observed state version and exact OP15
step; the port must check both against its current reconciled position. Raw events
and these value objects do not authenticate their producer or grant LIVE access.
"""

import asyncio
from collections.abc import Sequence
from copy import deepcopy
from dataclasses import dataclass, replace
from decimal import Context, Decimal, Inexact, localcontext
from enum import StrEnum
from hashlib import sha256
from typing import Final, Protocol, TypedDict, runtime_checkable

from pydantic import TypeAdapter

from trader_domain.canonical_json import canonical_bytes
from trader_domain.exchange_models import DECIMAL_MAX_DIGITS, PositionDirection
from trader_domain.manage_eval import (
    after_reduce,
    decide_manage,
    initial_tp_allocation,
    manage_merge,
    management_intent,
    observe_mark,
    observe_take_profit_fills,
    planned_tp_ladder,
    reallocate_take_profits,
    rebased_exit,
    release_take_profit,
    reserve_take_profits,
    shorten_hold,
    start_state,
    tighten_state_stop,
    tp_price_vector,
    trail_placed,
)
from trader_domain.manage_vocab import (
    ContinuousFundingFacts,
    ExitProfile,
    FundingFacts,
    ManageAction,
    ManageDecision,
    ManageFacts,
    ManageFilters,
    ManagementFill,
    ManagementFillKind,
    ManageState,
    ManageStep,
    ReviewDirective,
    TakeProfitKind,
    TpKind,
    TpSlice,
    validate_management_fill_identity,
)
from trader_domain.management_command import ManagementCommand, TakeProfitRequest
from trader_domain.management_command import ManagementRequest as _ManagementRequest
from trader_domain.management_command import validate_management_reference as _ref
from trader_domain.management_command import validate_management_whole as _whole
from trader_domain.management_horizon import ManagementOperationHorizonV1
from trader_domain.risk_intent import (
    NO_TARGET,
    IntentAction,
    IntentEffect,
    IntentOrigin,
    TargetRef,
    TradeIntent,
    TradeRef,
)
from trader_domain.risk_money import FundingModel
from trader_domain.risk_ports import GateAnswer, RiskGate
from trader_domain.risk_verdict import VerdictDecision

ManagementRequest = _ManagementRequest
_REQUEST_HASH_HEX_CHARACTERS: Final = 64


class EventKind(StrEnum):
    """Triggers delivered by the composition root, not a second market feed."""

    MARK = "MARK"
    CLOSED_BAR = "CLOSED_BAR"
    FILL = "FILL"
    DEADLINE = "DEADLINE"
    FUNDING = "FUNDING"
    POSITION_UPDATED = "POSITION_UPDATED"
    REVIEW = "REVIEW"
    PROTECTION_MISSING = "PROTECTION_MISSING"
    STOP_TRIGGERED = "STOP_TRIGGERED"
    LIVE_STOPPED = "LIVE_STOPPED"


class ExecutionAvailability(StrEnum):
    """P5 symbol/Guard ownership, explicitly provided with each event."""

    ACTIVE = "ACTIVE"
    EMERGENCY = "EMERGENCY"
    FROZEN = "FROZEN"
    QUARANTINED = "QUARANTINED"
    UNPROTECTED = "UNPROTECTED"


class DispatchState(StrEnum):
    """Transport progress is separate from observed venue effects."""

    PREPARED = "PREPARED"
    UNKNOWN = "UNKNOWN"
    ACKNOWLEDGED = "ACKNOWLEDGED"
    COMPLETED = "COMPLETED"
    REJECTED = "REJECTED"
    NOT_SENT = "NOT_SENT"


class ExchangeClock(Protocol):
    """ClockOffsetEstimator's corrected-time method (or a replay implementation)."""

    def corrected_utc_ns(self) -> int:
        """Raise while corrected time is unavailable; never fall back to host UTC."""
        ...


def _quantity(value: Decimal) -> None:
    if type(value) is not Decimal or not value.is_finite() or value < 0:
        raise ValueError("filled quantity must be a finite nonnegative Decimal")


def _fresh_profile(value: ExitProfile) -> ExitProfile:
    if type(value) is not ExitProfile:
        raise TypeError("native ExitProfile required")
    value = replace(value)
    return replace(
        value,
        take_profits=tuple(replace(target) for target in value.take_profits),
        break_even=replace(value.break_even),
        trail=replace(value.trail),
        time_stop=replace(value.time_stop),
        funding=replace(value.funding),
        session=replace(value.session) if value.session is not None else None,
    )


def _fresh_facts(value: ManageFacts) -> ManageFacts:
    value = replace(value)
    return replace(
        value,
        invalidation=tuple(replace(reading) for reading in value.invalidation),
        funding=replace(value.funding) if value.funding is not None else None,
        liquidation=replace(value.liquidation) if value.liquidation is not None else None,
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class ManagedTrade:
    """Frozen entry profile and actual trade identity supplied after a first fill.

    entry is the validated original intent, not proof of ownership or execution.
    The E2 producer must bind trade_ref, entry_client_id and the actual first fill.
    """

    trade_ref: str
    entry: TradeIntent
    profile: ExitProfile
    funding_model: FundingModel
    filters: ManageFilters
    fill_ns: int
    entry_client_id: str | None = None

    def __post_init__(self) -> None:
        if type(self.funding_model) is not FundingModel:
            raise TypeError("native observed FundingModel required")
        entry = self.entry
        object.__setattr__(self, "profile", _fresh_profile(self.profile))
        object.__setattr__(self, "filters", replace(self.filters))
        if entry.origin is IntentOrigin.MANUAL:
            raise ValueError("RISK.SYMBOL_LOCKED_MANUAL: management never adopts manual trades")
        if entry.action not in {IntentAction.ENTER_LONG, IntentAction.ENTER_SHORT}:
            raise ValueError("management starts from the original entry intent")
        if self.profile.side is not entry.entry_direction:
            raise ValueError("entry and frozen profile directions differ")
        if entry.timeframe is None or entry.protection is None or entry.protection.stop is None:
            raise ValueError("entry lacks its timeframe or original protective stop")
        if entry.protection.stop.trigger_price != self.profile.stop:
            raise ValueError("the frozen risk stop differs from the original entry")
        _whole(self.fill_ns, "first fill")
        if self.fill_ns < entry.created_utc_ns:
            raise ValueError("a first fill cannot precede the entry")
        TypeAdapter(TradeRef).validate_python(self.trade_ref)
        if self.entry_client_id is not None:
            TypeAdapter(TargetRef).validate_python(self.entry_client_id)
            if self.entry_client_id == NO_TARGET:
                raise ValueError("an entry client id cannot be NONE")
        if self.trade_ref == "NEW":
            raise ValueError("management requires an actual trade id")


@dataclass(frozen=True, slots=True, kw_only=True)
class ManagementEvent:
    """Per-trade monotone source cursor; old deliveries have no second effect.

    Facts' timestamp is observation time. Evaluation time comes from ExchangeClock.
    Only CLOSED_BAR admits bar-dependent moves; other triggers clear bar_closed.
    Freshness/closed-bar authenticity remain responsibilities of the market producer.
    """

    trade_ref: str
    sequence: int
    event_ref: str
    kind: EventKind
    expected_state_ver: int
    facts: ManageFacts
    availability: ExecutionAvailability
    review: ReviewDirective | None = None

    def __post_init__(self) -> None:
        _whole(self.sequence, "event sequence")
        _whole(self.expected_state_ver, "state version")
        _ref(self.event_ref)
        if type(self.kind) is not EventKind or type(self.availability) is not ExecutionAvailability:
            raise TypeError("native trigger and execution availability enums required")
        if type(self.facts) is not ManageFacts:
            raise TypeError("native ManageFacts required")
        object.__setattr__(self, "facts", _fresh_facts(self.facts))
        if self.review is not None and type(self.review) is not ReviewDirective:
            raise TypeError("native validated ReviewDirective required")
        if self.review is not None:
            object.__setattr__(self, "review", replace(self.review))
        if (self.review is not None) != (self.kind is EventKind.REVIEW):
            raise ValueError("a review directive belongs exactly to a REVIEW event")


@dataclass(frozen=True, slots=True, kw_only=True)
class ExecutionProgress:
    """Bound P5 report: cumulative fills and confirmed effects, never inferred from ACK.

    E2 supplies these after reconciliation. This object does not authenticate E2.
    A completed stop/trail request requires an explicit confirmed native effect.
    """

    intent_id: str
    sequence: int
    state: DispatchState
    cumulative_filled: Decimal = Decimal(0)
    confirmed_stop: Decimal | None = None
    confirmed_trail: bool = False

    def __post_init__(self) -> None:
        _ref(self.intent_id)
        _whole(self.sequence, "execution sequence")
        _quantity(self.cumulative_filled)
        if type(self.state) is not DispatchState or type(self.confirmed_trail) is not bool:
            raise TypeError("native execution state and trail flag required")
        if self.state is DispatchState.NOT_SENT and (
            self.cumulative_filled or self.confirmed_stop is not None or self.confirmed_trail
        ):
            raise ValueError("NOT_SENT cannot carry observed venue effects")
        if self.confirmed_stop is not None:
            _quantity(self.confirmed_stop)
            if self.confirmed_stop == 0:
                raise ValueError("a confirmed stop must be positive")


@dataclass(frozen=True, slots=True, kw_only=True)
class PendingAction:
    """Durable idempotency record saved before the first external submit."""

    command: ManagementCommand
    state: DispatchState = DispatchState.PREPARED
    cumulative_filled: Decimal = Decimal(0)
    progress_sequence: int = -1

    def __post_init__(self) -> None:
        if (
            type(self.command) not in {ManagementRequest, TakeProfitRequest}
            or type(self.state) is not DispatchState
        ):
            raise TypeError("native pending command and dispatch state required")
        _quantity(self.cumulative_filled)
        if type(self.progress_sequence) is not int or self.progress_sequence < -1:
            raise ValueError("native pending progress sequence required")


@dataclass(frozen=True, slots=True, kw_only=True)
class ExternalFillCursor:
    """Cumulative non-management OWN fills at one actual PAPER publication.

    This is snapshot metadata in the existing state, not a second fill ledger.
    A caller must obtain zero from the actual complete publication, never from
    absence of history. Management CLOSE/REDUCE remain on ExecutionProgress.
    """

    source_ref: str
    saved_sequence: int
    audit_sequence: int
    cumulative_quantity: Decimal
    unresolved_take_profits: tuple[str, ...] = ()
    owned_entry_quantity: Decimal | None = None
    allocation_fill_id: tuple[str, str] | None = None

    def __post_init__(self) -> None:
        _ref(self.source_ref)
        _whole(self.saved_sequence, "PAPER saved sequence")
        _whole(self.audit_sequence, "PAPER audit sequence")
        if self.saved_sequence == 0 or self.audit_sequence == 0:
            raise ValueError("actual positive PAPER publication cursors required")
        _quantity(self.cumulative_quantity)
        if self.allocation_fill_id is not None:
            validate_management_fill_identity(self.allocation_fill_id)
        if self.owned_entry_quantity is not None:
            _quantity(self.owned_entry_quantity)
            if self.owned_entry_quantity == 0:
                raise ValueError("known cumulative OWN PRIMARY quantity must be positive")
        if type(self.unresolved_take_profits) is not tuple or (
            len(set(self.unresolved_take_profits)) != len(self.unresolved_take_profits)
        ):
            raise ValueError("distinct original unresolved TP request hashes required")
        for digest in self.unresolved_take_profits:
            if (
                type(digest) is not str
                or len(digest) != _REQUEST_HASH_HEX_CHARACTERS
                or any(character not in "0123456789abcdef" for character in digest)
            ):
                raise ValueError("original unresolved TP request SHA256 required")


@dataclass(frozen=True, slots=True, kw_only=True)
class ManagementOpeningFillCut:
    """Actual current TradeRecord quantities alongside its external fill baseline."""

    cursor: ExternalFillCursor
    filled_quantity: Decimal
    open_quantity: Decimal
    fills: tuple[ManagementFill, ...] | None = None
    take_profit_kind: TakeProfitKind | None = None
    take_profit_progress: tuple[ExecutionProgress, ...] = ()

    def __post_init__(self) -> None:
        if type(self.cursor) is not ExternalFillCursor:
            raise TypeError("actual external fill cursor required")
        _quantity(self.filled_quantity)
        _quantity(self.open_quantity)
        if type(self.take_profit_progress) is not tuple or any(
            type(progress) is not ExecutionProgress for progress in self.take_profit_progress
        ):
            raise TypeError("actual original TP status observations are required")
        if self.fills is not None:
            if type(self.fills) is not tuple or any(
                type(fill) is not ManagementFill for fill in self.fills
            ):
                raise TypeError("the complete original native fill tuple is required")
            identities = tuple(fill.identity for fill in self.fills)
            if len(set(identities)) != len(identities):
                raise ValueError("the native allocation fill identities must be distinct")
        if self.take_profit_kind is not None and (
            type(self.take_profit_kind) is not TakeProfitKind
            or self.fills is None
            or self.cursor.allocation_fill_id not in tuple(fill.identity for fill in self.fills)
        ):
            raise ValueError("the original TP kind requires its actual native fill cut")
        if self.filled_quantity == 0 or self.open_quantity > self.filled_quantity:
            raise ValueError("actual owned entry/open quantity required")
        with localcontext(Context(prec=4 * DECIMAL_MAX_DIGITS, traps=[Inexact])):
            reduced = self.filled_quantity - self.open_quantity
        if self.cursor.cumulative_quantity > reduced:
            raise ValueError("external fills exceed all owned reducing fills")
        if self.cursor.owned_entry_quantity is not None and (
            self.cursor.owned_entry_quantity != self.filled_quantity
        ):
            raise ValueError("current OWN PRIMARY counter differs from the actual fill cut")
        # Only a NEW factual cut has this required actual entry cumulative.
        # Decoding an existing legacy record never backfills a missing counter.
        object.__setattr__(
            self, "cursor", replace(self.cursor, owned_entry_quantity=self.filled_quantity)
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class ManagementRecord:
    """Journal snapshot; completed trades retain their last nonzero OP15 state."""

    trade: ManagedTrade
    state: ManageState
    revision: int = 0
    event_sequence: int = -1
    event_ref: str = "FIRST_FILL"
    decision: ManageDecision | None = None
    pending: tuple[PendingAction, ...] = ()
    completed_ids: tuple[str, ...] = ()
    closed: bool = False
    wind_down: bool = False
    availability: ExecutionAvailability = ExecutionAvailability.ACTIVE
    last_stop_move_ns: int | None = None
    last_clock_ns: int = 0
    external_fills: ExternalFillCursor | None = None
    original_tp_kind: TakeProfitKind | None = None

    @property
    def remaining_quantity(self) -> Decimal:
        """Actual remaining quantity; a closed record keeps OP15's last open state."""
        return Decimal(0) if self.closed else self.state.quantity


class ManagementJournal(Protocol):
    """Port implemented by the existing P5 store, not an alternative database.

    commit is atomic compare-and-swap plus journal/outbox persistence, or raises.
    expected_revision=None only creates a previously absent trade. A load returns
    a complete snapshot. Persistence failures must never report a successful commit.
    """

    def load(self, trade_ref: str) -> ManagementRecord | None:
        """Read the latest committed snapshot, with isolated value ownership."""
        ...

    def commit(self, expected_revision: int | None, record: ManagementRecord) -> None:
        """Persist before return; reject a conflicting revision without partial effects."""
        ...


@runtime_checkable
class AsyncManagementJournal(Protocol):
    """The same durable CAS boundary, observed without blocking the Core loop.

    deadline_ns bounds this original DB call/collection only. It is not the
    management execution horizon, which the actual P6 execution owner must bind
    separately before venue I/O. No journal method may renew either horizon.
    """

    async def load_async(self, trade_ref: str, *, deadline_ns: int) -> ManagementRecord | None:
        """Observe the complete committed snapshot through the retained physical owner."""
        ...

    async def commit_async(
        self, expected_revision: int | None, record: ManagementRecord, *, deadline_ns: int
    ) -> None:
        """Observe actual FULL/CAS; cancellation retains physical work and completed results."""
        ...


class _JournalOptions(TypedDict, total=False):
    journal_deadline_ns: int


def _journal_options(journal_deadline_ns: int | None) -> _JournalOptions:
    # Omit absent optional keywords for the existing synchronous test/mutant API.
    return {} if journal_deadline_ns is None else {"journal_deadline_ns": journal_deadline_ns}


def _journal_deadline(journal_deadline_ns: int | None) -> int:
    if type(journal_deadline_ns) is not int or journal_deadline_ns <= 0:
        raise ValueError("async management journal requires original journal_deadline_ns")
    return journal_deadline_ns


class ManagementExecutionPort(Protocol):
    """P5 adapter owns idempotent dispatch, state recheck and venue reconciliation.

    submit with an existing intent_id must not create another venue write. A
    request is risk-reducing only: state_ver, trade/key/book, original stop floor,
    quantity and GateAnswer must be checked by the actual P5 intake, not trusted.
    status receives the retained command, including its original Core horizon;
    a second intent-to-trade registry must not replace that durable identity.
    The actual execution owner must bind the original horizon before I/O; legacy
    None and a DB wait bound grant no execution authority. UNKNOWN is not NOT_SENT.
    """

    async def submit(self, command: ManagementRequest, answer: GateAnswer) -> ExecutionProgress:
        """Submit the journalled intent once through the existing P5 path."""
        ...

    async def status(self, command: ManagementRequest) -> ExecutionProgress:
        """Resolve a lost response before any idempotent same-id retry."""
        ...


@runtime_checkable
class TakeProfitExecutionPort(Protocol):
    """The SAME P5 adapter's explicit ordinary TP branch, with no substitute grant."""

    async def submit_take_profit(
        self, command: TakeProfitRequest, answer: GateAnswer
    ) -> ExecutionProgress: ...

    async def status_take_profit(self, command: TakeProfitRequest) -> ExecutionProgress: ...


_EXIT_ACTIONS: Final = frozenset({ManageAction.REDUCE, ManageAction.CLOSE})
"""The decided exits PP-8 never drops: a recovery re-prepares a stale one (``recover``)."""

_COVERED_BY_CLOSE: Final = frozenset({ManageAction.REDUCE, ManageAction.ADD_TRAIL})
"""What a pending CLOSE already covers: a lost close is never multiplied into a reduction or the
trail by a later delivery or a re-prepare (the fallback stop of a CLOSE is not covered)."""


def _covered(action: ManageAction, pending: set[ManageAction]) -> bool:
    """Whether a pending request of one of the ``pending`` actions already covers a request of
    ``action`` (``_prepare`` and ``_successors``): one request of each action, and a CLOSE covers
    every reduction and the trail."""
    return action in pending or (ManageAction.CLOSE in pending and action in _COVERED_BY_CLOSE)


class _UnsentFate(StrEnum):
    """What ``recover`` does with a pending request proven NOT_SENT (``_unsent_fate``)."""

    SEND = "SEND"
    """Current state version: the same id is retried (only while ACTIVE)."""
    REPREPARE = "REPREPARE"
    """Old state version: ended, and its equivalent at the current version journalled."""
    END = "END"
    """Ended NOT_SENT; the next evaluation decides again."""


type _Unsent = tuple[PendingAction, ExecutionProgress]
"""A pending request and the status that proved it NOT_SENT."""


def _check_never_sent(old: PendingAction, progress: ExecutionProgress) -> None:
    """Refuse a fresh NOT_SENT observation that an observed effect contradicts."""
    if (
        old.state is DispatchState.ACKNOWLEDGED
        or old.cumulative_filled
        or progress.cumulative_filled
        or progress.confirmed_stop is not None
        or progress.confirmed_trail
    ):
        raise ValueError("NOT_SENT contradicts observed effects")


def _by_decision(items: Sequence[_Unsent]) -> list[list[_Unsent]]:
    """Stale exits and protection of one recovery, grouped by the deciding evaluation.

    Cancels are held until the exits were sent. ``command.event_ref`` identifies each group;
    groups follow their first member's journal order, and each group is one commit.
    """
    groups: dict[str, list[_Unsent]] = {}
    for item in items:
        groups.setdefault(item[0].command.event_ref, []).append(item)
    return list(groups.values())


class PositionManager:
    """Stateful OP16 coordinator with durable recovery, no exchange write capability.

    stop_interval_ns is the existing manage.trail.min_interval_s supplied by the
    composition root (converted to ns). No new product default is invented here.
    Journal compare-and-swap owns mutations; synchronous journals do not suspend. Actual Task
    ownership bounds each external intent attempt; no lock is held across journal or venue I/O.
    """

    def __init__(
        self,
        *,
        clock: ExchangeClock,
        risk: RiskGate,
        execution: ManagementExecutionPort,
        journal: ManagementJournal | AsyncManagementJournal,
        stop_interval_ns: int,
    ) -> None:
        _whole(stop_interval_ns, "stop move interval")
        self._clock = clock
        self._risk = risk
        self._execution = execution
        self._journal = journal
        self._stop_interval_ns = stop_interval_ns
        self._attempts: dict[str, tuple[asyncio.Task[object], ManagementCommand]] = {}

    def _active_predecessor(self, command: ManagementCommand) -> bool:
        """Same-decision order follows immutable slots, including re-prepared intent ids.

        A cancel also waits for this trade's actual active exits from other decisions (PM-8).
        This only defers dependent work; independent observations and decisions never wait.
        """
        return any(
            active.intent.trade_ref == command.intent.trade_ref
            and (
                (
                    active.event_ref == command.event_ref
                    and active.decision_step < command.decision_step
                )
                or (
                    isinstance(command, ManagementRequest)
                    and command.step.action is ManageAction.CANCEL_ENTRY
                    and (
                        isinstance(active, TakeProfitRequest) or active.step.action in _EXIT_ACTIONS
                    )
                )
            )
            for _, active in self._attempts.values()
        )

    def _deferred(self, command: ManagementCommand) -> bool:
        return command.intent.intent_id in self._attempts or self._active_predecessor(command)

    def _claim(self, pending: PendingAction) -> asyncio.Task[object] | None:
        """Own one actual external attempt; journal CAS owns every durable mutation.

        There is no await between checking and publishing the owner on the runtime's loop.
        Another invocation leaves the request pending instead of waiting on an I/O-held lock.
        Progress/fill/ownership observations can therefore commit while the attempt runs.
        """
        owner = asyncio.current_task()
        if owner is None:
            raise RuntimeError("a management attempt requires its actual Task")
        command = pending.command
        if self._deferred(command):
            return None
        self._attempts[command.intent.intent_id] = (owner, command)
        return owner

    def _release(self, intent_id: str, owner: asyncio.Task[object]) -> None:
        attempt = self._attempts.get(intent_id)
        if attempt is None or attempt[0] is not owner:
            raise RuntimeError("a management attempt lost its actual owner")
        del self._attempts[intent_id]

    @staticmethod
    def _pending(record: ManagementRecord, intent_id: str) -> PendingAction | None:
        """A current pending request, or its retained completion; absence is never fabricated."""
        found = next(
            (item for item in record.pending if item.command.intent.intent_id == intent_id), None
        )
        if found is None and intent_id not in record.completed_ids:
            raise ValueError("management request has no journalled lifetime")
        return found

    def _load(self, trade_ref: str) -> ManagementRecord:
        if isinstance(self._journal, AsyncManagementJournal):
            raise TypeError("async management journal requires snapshot_async")
        return self._checked_record(self._journal.load(trade_ref), trade_ref)

    @staticmethod
    def _checked_record(record: ManagementRecord | None, trade_ref: str) -> ManagementRecord:
        if record is None:
            raise KeyError(trade_ref)
        record = deepcopy(record)
        if type(record) is not ManagementRecord:
            raise TypeError("native journal ManagementRecord required")
        if type(record.pending) is not tuple:
            raise TypeError("native journal pending tuple required")
        _whole(record.revision, "journal revision")
        _whole(record.last_clock_ns, "journal clock")
        if type(record.closed) is not bool:
            raise TypeError("native journal closed flag required")
        if type(record.wind_down) is not bool:
            raise TypeError("native journal wind-down flag required")
        if type(record.availability) is not ExecutionAvailability:
            raise TypeError("native journal execution availability required")
        if record.external_fills is not None:
            if type(record.external_fills) is not ExternalFillCursor:
                raise TypeError("native external fill cursor required")
            record = replace(record, external_fills=replace(record.external_fills))
        pending = tuple(
            replace(
                item,
                command=replace(item.command, step=replace(item.command.step))
                if isinstance(item.command, ManagementRequest)
                else replace(item.command, plan=replace(item.command.plan)),
            )
            for item in record.pending
        )
        return replace(
            record, trade=replace(record.trade), state=replace(record.state), pending=pending
        )

    def _save(self, previous: ManagementRecord, updated: ManagementRecord) -> ManagementRecord:
        if isinstance(self._journal, AsyncManagementJournal):
            raise TypeError("async management journal requires async persistence")
        record = replace(updated, revision=previous.revision + 1)
        self._journal.commit(previous.revision, deepcopy(record))
        return record

    async def _journal_load(
        self, trade_ref: str, *, journal_deadline_ns: int | None
    ) -> ManagementRecord | None:
        if isinstance(self._journal, AsyncManagementJournal):
            return await self._journal.load_async(
                trade_ref, deadline_ns=_journal_deadline(journal_deadline_ns)
            )
        return self._journal.load(trade_ref)

    async def _load_async(
        self, trade_ref: str, *, journal_deadline_ns: int | None
    ) -> ManagementRecord:
        if not isinstance(self._journal, AsyncManagementJournal):
            return self._load(trade_ref)
        record = await self._journal_load(trade_ref, journal_deadline_ns=journal_deadline_ns)
        return self._checked_record(record, trade_ref)

    async def _commit_async(
        self,
        expected_revision: int | None,
        record: ManagementRecord,
        *,
        journal_deadline_ns: int | None,
    ) -> None:
        if isinstance(self._journal, AsyncManagementJournal):
            await self._journal.commit_async(
                expected_revision,
                deepcopy(record),
                deadline_ns=_journal_deadline(journal_deadline_ns),
            )
        else:
            self._journal.commit(expected_revision, deepcopy(record))

    async def _save_async(
        self,
        previous: ManagementRecord,
        updated: ManagementRecord,
        *,
        journal_deadline_ns: int | None,
    ) -> ManagementRecord:
        if not isinstance(self._journal, AsyncManagementJournal):
            return self._save(previous, updated)
        record = replace(updated, revision=previous.revision + 1)
        await self._commit_async(previous.revision, record, journal_deadline_ns=journal_deadline_ns)
        return record

    def snapshot(self, trade_ref: str) -> ManagementRecord:
        """An isolated snapshot; no pending transport state is treated as a venue effect."""
        return self._load(trade_ref)

    async def snapshot_async(
        self, trade_ref: str, *, journal_deadline_ns: int | None = None
    ) -> ManagementRecord:
        """Read the actual durable snapshot; no memory mirror stands in for native I/O."""
        return await self._load_async(trade_ref, journal_deadline_ns=journal_deadline_ns)

    async def open(
        self,
        trade: ManagedTrade,
        *,
        journal_deadline_ns: int | None = None,
        opening_fills: ManagementOpeningFillCut | None = None,
        take_profit: TpSlice | None = None,
    ) -> ManagementRecord:
        """Journal the actual first fill and freeze its profile exactly once."""
        trade = deepcopy(replace(trade))
        old = await self._journal_load(trade.trade_ref, journal_deadline_ns=journal_deadline_ns)
        if old is not None:
            if old.trade != trade:
                raise ValueError("a trade id cannot adopt a different frozen entry profile")
            return deepcopy(old)
        now = self._clock.corrected_utc_ns()
        _whole(now, "exchange time")
        if trade.fill_ns > now:
            raise ValueError("a first fill cannot be in the future")
        state = start_state(trade.profile, fill_ns=trade.fill_ns)
        if opening_fills is not None:
            if type(opening_fills) is not ManagementOpeningFillCut:
                raise TypeError("actual opening fill cut required")
            opening_fills = deepcopy(replace(opening_fills))
            if opening_fills.filled_quantity < trade.profile.quantity:
                raise ValueError("current owned entries precede the frozen first fill")
            if opening_fills.open_quantity > 0:
                state = replace(state, quantity=opening_fills.open_quantity)
            state = self._external_tp(state, trade.profile, take_profit)
        elif take_profit is not None:
            raise ValueError("TP completion requires the actual opening fill cut")
        record = ManagementRecord(
            trade=trade,
            state=state,
            closed=opening_fills is not None and opening_fills.open_quantity == 0,
            external_fills=None if opening_fills is None else opening_fills.cursor,
            original_tp_kind=None if opening_fills is None else opening_fills.take_profit_kind,
            last_clock_ns=now,
        )
        await self._commit_async(None, record, journal_deadline_ns=journal_deadline_ns)
        return deepcopy(record)

    def prepared_event(
        self,
        record: ManagementRecord,
        event: ManagementEvent,
        *,
        now_ns: int,
        operation_horizon: ManagementOperationHorizonV1 | None = None,
    ) -> tuple[ManagementRecord, tuple[str, ...]]:
        """The SAME pure pre-save rules, without journal, Risk, clock or venue I/O.

        The native caller must resolve current source/evidence/owner and perform
        its actual version/governing CAS before committing. A captured event may
        be overtaken by an ordinary mark without changing those governing facts.
        Its real exchange time still drives facts/rules/created_ns; last_clock_ns
        only retains the greatest exchange cursor already audited by this owner.
        """
        event = deepcopy(replace(event))
        if operation_horizon is not None and not isinstance(
            operation_horizon, ManagementOperationHorizonV1
        ):
            raise TypeError("native original management operation horizon required")
        if event.trade_ref != record.trade.trade_ref:
            raise ValueError("a management event belongs to another trade")
        if event.sequence <= record.event_sequence or record.closed:
            return deepcopy(record), ()
        now = now_ns
        _whole(now, "captured exchange time")
        if event.facts.now_ns > now:
            raise ValueError("future market facts relative to actual captured exchange time")
        if event.expected_state_ver != record.state.state_ver:
            raise ValueError("a management event belongs to an old position version")
        funding = event.facts.funding
        model = record.trade.funding_model
        expected = FundingFacts if model is FundingModel.DISCRETE else ContinuousFundingFacts
        if funding is not None and type(funding) is not expected:
            raise ValueError("continuous hourly/discrete facts mismatch observed funding model")
        if model is FundingModel.CONTINUOUS_HOURLY:
            if event.kind is not EventKind.FUNDING:
                funding = None
            elif funding is None:
                funding = ContinuousFundingFacts(
                    paid_since_entry_usd=None,
                    unrealised_usd=None,
                    hourly=None,
                    caps=None,
                    published_ns=None,
                    next_publication_ns=None,
                )
        facts = replace(
            event.facts,
            now_ns=now,
            bar_closed=event.kind is EventKind.CLOSED_BAR,
            funding=funding,
        )
        with localcontext(Context(prec=4 * DECIMAL_MAX_DIGITS, traps=[Inexact])):
            state = observe_mark(record.state, record.trade.profile, mark=facts.mark, at_ns=now)
            availability = event.availability
            if event.kind in {EventKind.PROTECTION_MISSING, EventKind.STOP_TRIGGERED}:
                availability = ExecutionAvailability.EMERGENCY
            decision = None
            commands: list[PendingAction] = []
            if availability is ExecutionAvailability.ACTIVE:
                decision = manage_merge(
                    decide_manage(record.trade.profile, state, facts, record.trade.filters),
                    event.review,
                    profile=record.trade.profile,
                    state=state,
                    facts=facts,
                    filters=record.trade.filters,
                )
                commands = (
                    self._prepare(record, state, event, decision, now)
                    if operation_horizon is None
                    else self._prepare(
                        record, state, event, decision, now, operation_horizon=operation_horizon
                    )
                )
                state, targets = self._prepare_take_profits(
                    replace(record, pending=(*record.pending, *commands)),
                    state,
                    event,
                    now,
                    operation_horizon,
                    first_step=len(decision.steps),
                )
                commands.extend(targets)
        # The audit cursor is not a clock sample for facts, commands or H.
        cursor = max(record.last_clock_ns, now)
        return (
            replace(
                record,
                state=state,
                event_sequence=event.sequence,
                event_ref=event.event_ref,
                decision=decision,
                pending=(*record.pending, *commands),
                availability=availability,
                wind_down=record.wind_down or event.kind is EventKind.LIVE_STOPPED,
                last_clock_ns=cursor,
            ),
            tuple(pending.command.intent.intent_id for pending in commands),
        )

    async def handle(
        self,
        event: ManagementEvent,
        *,
        journal_deadline_ns: int | None = None,
        operation_horizon: ManagementOperationHorizonV1 | None = None,
    ) -> ManagementRecord:
        """Evaluate code plus an optional review, persist, then dispatch through P5."""
        event = deepcopy(replace(event))
        if operation_horizon is not None and not isinstance(
            operation_horizon, ManagementOperationHorizonV1
        ):
            raise TypeError("native original management operation horizon required")
        record = await self._load_async(event.trade_ref, journal_deadline_ns=journal_deadline_ns)
        if event.sequence <= record.event_sequence or record.closed:
            return deepcopy(record)
        now = self._clock.corrected_utc_ns()
        _whole(now, "exchange time")
        if now < record.last_clock_ns or event.facts.now_ns > now:
            raise ValueError("regressed exchange clock or future market facts")
        updated, intent_ids = self.prepared_event(
            record, event, now_ns=now, operation_horizon=operation_horizon
        )
        record = await self._save_async(record, updated, journal_deadline_ns=journal_deadline_ns)
        for intent_id in intent_ids:
            record = await self._send_decided(
                record, intent_id, **_journal_options(journal_deadline_ns)
            )
        return deepcopy(record)

    async def _send_decided(
        self,
        record: ManagementRecord,
        intent_id: str,
        *,
        journal_deadline_ns: int | None = None,
    ) -> ManagementRecord:
        """Submit one request ``handle`` just journalled, in its decision's order (PM-8: the stop
        move first, then the reduction, then the trail; with a CLOSE, the CLOSE first, then the
        cancel of a working entry, then the fallback stop).

        No step of the decision is ever sent under a state version an earlier step of the same
        handle moved: P5 refuses a stale ``state_ver`` (OP16), and the decided step would be lost
        until a later evaluation decides it again (PP-8). Three replies move the version inside a
        handle: a confirmed stop (``tighten_state_stop``), a reduction's or a close's fill
        (``after_reduce``, or the close of the record: ``_observed_state``) and a confirmed trail
        (``trail_placed``). A step journalled at an older version was journalled by this handle
        and never submitted, so it is NOT_SENT, and ONE commit (``_requeued``) ends it and
        journals PREPARED its equivalent at the version in force, which is then submitted:

        - a REDUCE or CLOSE re-based on the quantity held (``rebased_exit``);
        - useful TIGHTEN_STOP or ADD_TRAIL for the quantity still held;
        - a CANCEL_ENTRY unchanged, also when the CLOSE's fill closed the record: the closed trade
          is never evaluated again, so an ended cancel would leave the entry order working with
          nothing managing it.

        On a closed record an exit or a protective step only ends, so nothing is written after
        flat; nothing is re-prepared that a pending request already covers (``_covered``). A
        submit that raises leaves the later steps PREPARED for ``recover``, so a failing exit
        submit delays the cancel and the fallback stop by design (PM-8: the CLOSE first).
        ``recover`` also retains useful stale protection through ``_unsent_fate``.
        """
        record = await self._load_async(
            record.trade.trade_ref, journal_deadline_ns=journal_deadline_ns
        )
        pending = self._pending(record, intent_id)
        if (
            pending is None
            or self._deferred(pending.command)
            or record.availability is not ExecutionAvailability.ACTIVE
        ):
            return record
        if pending.command.state_ver == record.state.state_ver and (
            not record.closed
            or (
                isinstance(pending.command, ManagementRequest)
                and pending.command.step.action is ManageAction.CANCEL_ENTRY
            )
        ):
            return await self._submit(record, intent_id, **_journal_options(journal_deadline_ns))
        never_sent = ExecutionProgress(
            intent_id=intent_id,
            sequence=pending.progress_sequence + 1,
            state=DispatchState.NOT_SENT,
        )
        record, again = await self._requeued_async(
            record, [(pending, never_sent)], journal_deadline_ns=journal_deadline_ns
        )
        for again_id in again:
            record = await self._submit(record, again_id, **_journal_options(journal_deadline_ns))
        return record

    def _prepare(
        self,
        record: ManagementRecord,
        state: ManageState,
        event: ManagementEvent,
        decision: ManageDecision,
        now: int,
        *,
        operation_horizon: ManagementOperationHorizonV1 | None = None,
    ) -> list[PendingAction]:
        actions = {
            p.command.step.action
            for p in record.pending
            if isinstance(p.command, ManagementRequest)
        }
        prepared: list[PendingAction] = []
        for decision_step, step in enumerate(decision.steps):
            # A lost close cannot be multiplied by later timer deliveries.
            if _covered(step.action, actions):
                continue
            if (
                step.action is ManageAction.TIGHTEN_STOP
                and record.last_stop_move_ns is not None
                and now - record.last_stop_move_ns < self._stop_interval_ns
            ):
                continue
            intent = management_intent(
                record.trade.entry,
                trade_ref=record.trade.trade_ref,
                entry_client_id=record.trade.entry_client_id,
                state=state,
                step=step,
                trigger_ref=event.event_ref,
                now_ns=now,
            )
            parent = record.trade.entry.decision_id
            if parent is None:
                raise ValueError("management lacks its original parent decision provenance")
            command = ManagementRequest(
                intent=intent,
                parent_decision_id=parent,
                state_ver=state.state_ver,
                step=step,
                event_ref=event.event_ref,
                created_ns=now,
                decision_step=decision_step,
                operation_horizon=operation_horizon,
            )
            prepared.append(PendingAction(command=command))
            actions.add(step.action)
        return prepared

    @staticmethod
    def _prepare_take_profits(
        record: ManagementRecord,
        state: ManageState,
        event: ManagementEvent,
        now: int,
        horizon: ManagementOperationHorizonV1 | None,
        *,
        first_step: int,
    ) -> tuple[ManageState, list[PendingAction]]:
        """Reserve only uncommitted TP parts in this SAME pending/FULL record.

        The actual Core caller supplies the original operation horizon. Missing
        allocation/semantic binding holds only TP; decided exits still run.
        """
        if horizon is None:
            return state, []
        allocation = state.tp_allocation
        if allocation is None:
            state = PositionManager._initial_take_profit_allocation(record, state, event)
            allocation = state.tp_allocation
        if (
            allocation is None
            or record.closed
            or (record.external_fills is not None and record.external_fills.unresolved_take_profits)
            or any(
                isinstance(item.command, ManagementRequest)
                and item.command.step.action in _EXIT_ACTIONS
                for item in record.pending
            )
        ):
            return state, []
        allocation, plans = planned_tp_ladder(
            record.trade.profile,
            record.trade.filters,
            quantity=state.quantity,
            filled=state.tp_filled,
            allocation=allocation,
        )
        if not plans:
            return state, []
        parent = record.trade.entry.decision_id
        if parent is None:
            raise ValueError("TP management lacks its original parent decision provenance")
        event_ref = (
            "tp:"
            + sha256(
                canonical_bytes(
                    {
                        "event_ref": event.event_ref,
                        "trade_ref": record.trade.trade_ref,
                        "state_ver": state.state_ver,
                    }
                )
            ).hexdigest()
        )
        commands: list[PendingAction] = []
        for index, plan in enumerate(plans, start=first_step):
            intent = management_intent(
                record.trade.entry,
                trade_ref=record.trade.trade_ref,
                entry_client_id=record.trade.entry_client_id,
                state=state,
                step=plan,
                trigger_ref=event_ref,
                now_ns=now,
                take_profit_kind=allocation.kind,
            )
            commands.append(
                PendingAction(
                    command=TakeProfitRequest(
                        intent=intent,
                        plan=plan,
                        kind=allocation.kind,
                        original_prices=allocation.prices,
                        held_quantity=state.quantity,
                        state_ver=state.state_ver,
                        event_ref=event_ref,
                        source_event_ref=event.event_ref,
                        created_ns=now,
                        parent_decision_id=parent,
                        decision_step=index,
                        operation_horizon=horizon,
                    )
                )
            )
        return replace(state, tp_allocation=reserve_take_profits(allocation, plans)), commands

    @staticmethod
    def _initial_take_profit_allocation(
        record: ManagementRecord, state: ManageState, event: ManagementEvent
    ) -> ManageState:
        """Initialize fresh captured policy only after actual no-TP history proof.

        Legacy absence of the kind/cursor grants no initialization. Original
        LEVEL prices need this actual event's ATR; later growth never rereads it.
        """
        cursor, kind, profile = record.external_fills, record.original_tp_kind, record.trade.profile
        if (
            kind is None
            or not profile.take_profits
            or cursor is None
            or cursor.allocation_fill_id is None
            or cursor.owned_entry_quantity is None
            or cursor.unresolved_take_profits
            or state.tp_filled
            or (
                event.facts.atr is None
                and any(target.kind is TpKind.LEVEL for target in profile.take_profits)
            )
        ):
            return state
        actual_empty = tuple(Decimal(0) for _ in profile.take_profits)
        allocation = initial_tp_allocation(
            profile,
            record.trade.filters,
            prices=tp_price_vector(profile, atr=event.facts.atr, tick=record.trade.filters.tick),
            kind=kind,
            committed_quantities=actual_empty,
            filled_quantities=actual_empty,
        )
        with localcontext(Context(prec=4 * DECIMAL_MAX_DIGITS, traps=[Inexact])):
            delta = cursor.owned_entry_quantity - profile.quantity
        allocation = reallocate_take_profits(
            profile,
            allocation,
            entry_delta=delta,
            completed_through=0,
            step=record.trade.filters.step,
        )
        return replace(state, tp_allocation=allocation)

    async def _submit(
        self,
        record: ManagementRecord,
        intent_id: str,
        *,
        journal_deadline_ns: int | None = None,
    ) -> ManagementRecord:
        """One owned external attempt, with current journal facts on both sides of every await.

        A state/ownership observation during Risk is durable and prevents the old request from
        being sent. Recovery can resolve it later; this invocation never spins or renews it.
        A completed observation during submit remains complete when the late reply arrives.
        """
        trade_ref = record.trade.trade_ref
        record = await self._load_async(trade_ref, journal_deadline_ns=journal_deadline_ns)
        pending = self._pending(record, intent_id)
        owner = (
            self._claim(pending)
            if pending is not None and record.availability is ExecutionAvailability.ACTIVE
            else None
        )
        if owner is None or pending is None:
            return record
        try:
            answer = await self._risk.evaluate(deepcopy(pending.command.intent))
            self._bind_risk_answer(pending.command.intent, answer)
            record = await self._load_async(trade_ref, journal_deadline_ns=journal_deadline_ns)
            current = self._pending(record, intent_id)
            if current is None or current != pending:
                return record
            if record.closed and (
                isinstance(current.command, TakeProfitRequest)
                or current.command.step.action is not ManageAction.CANCEL_ENTRY
            ):
                return await self._retire_unsent_async(
                    record, current, journal_deadline_ns=journal_deadline_ns
                )
            if (
                record.availability is not ExecutionAvailability.ACTIVE
                or current.command.state_ver != record.state.state_ver
                or self._active_predecessor(current.command)
            ):
                return record
            if answer.verdict.decision is VerdictDecision.REJECTED:
                return await self._apply_async(
                    record,
                    ExecutionProgress(
                        intent_id=intent_id,
                        sequence=current.progress_sequence + 1,
                        state=DispatchState.REJECTED,
                    ),
                    journal_deadline_ns=journal_deadline_ns,
                )
            # An exception retains the pending lifetime. Only a later status proof permits a
            # retry; the port owns its original immutable deadline and physical cleanup.
            if isinstance(current.command, TakeProfitRequest):
                if not isinstance(self._execution, TakeProfitExecutionPort):
                    raise TypeError("MANAGEMENT_ACTUAL_TP_EXECUTION_PORT_REQUIRED")
                progress = await self._execution.submit_take_profit(
                    deepcopy(current.command), deepcopy(answer)
                )
            else:
                progress = await self._execution.submit(deepcopy(current.command), deepcopy(answer))
            record = await self._load_async(trade_ref, journal_deadline_ns=journal_deadline_ns)
            return await self._apply_async(
                record,
                progress,
                expected_intent_id=intent_id,
                journal_deadline_ns=journal_deadline_ns,
            )
        finally:
            self._release(intent_id, owner)

    @staticmethod
    def _bind_risk_answer(intent: TradeIntent, answer: GateAnswer) -> None:
        verdict = answer.verdict
        if (
            verdict.intent_id != intent.intent_id
            or verdict.book is not intent.book
            or verdict.venue is not intent.venue
            or verdict.dry_run
            or verdict.effect is not IntentEffect.RISK_REDUCING
        ):
            raise ValueError("a management risk answer must bind this reducing intent")

    def _retire_unsent(self, record: ManagementRecord, pending: PendingAction) -> ManagementRecord:
        return self._apply(
            record,
            ExecutionProgress(
                intent_id=pending.command.intent.intent_id,
                sequence=pending.progress_sequence + 1,
                state=DispatchState.NOT_SENT,
            ),
            retire_not_sent=True,
        )

    async def _retire_unsent_async(
        self,
        record: ManagementRecord,
        pending: PendingAction,
        *,
        journal_deadline_ns: int | None,
    ) -> ManagementRecord:
        if not isinstance(self._journal, AsyncManagementJournal):
            return self._retire_unsent(record, pending)
        return await self._apply_async(
            record,
            ExecutionProgress(
                intent_id=pending.command.intent.intent_id,
                sequence=pending.progress_sequence + 1,
                state=DispatchState.NOT_SENT,
            ),
            retire_not_sent=True,
            journal_deadline_ns=journal_deadline_ns,
        )

    async def progress(
        self,
        trade_ref: str,
        progress: ExecutionProgress,
        *,
        journal_deadline_ns: int | None = None,
    ) -> ManagementRecord:
        """Commit a reconciled execution observation atomically with its cumulative cursor."""
        progress = deepcopy(replace(progress))
        record = await self._load_async(trade_ref, journal_deadline_ns=journal_deadline_ns)
        return deepcopy(
            await self._apply_async(record, progress, journal_deadline_ns=journal_deadline_ns)
        )

    def _apply(
        self,
        record: ManagementRecord,
        progress: ExecutionProgress,
        *,
        expected_intent_id: str | None = None,
        retire_not_sent: bool = False,
    ) -> ManagementRecord:
        updated = self._applied(
            record,
            progress,
            expected_intent_id=expected_intent_id,
            retire_not_sent=retire_not_sent,
        )
        return record if updated is record else self._save(record, updated)

    async def _apply_async(
        self,
        record: ManagementRecord,
        progress: ExecutionProgress,
        *,
        journal_deadline_ns: int | None,
        expected_intent_id: str | None = None,
        retire_not_sent: bool = False,
    ) -> ManagementRecord:
        if not isinstance(self._journal, AsyncManagementJournal):
            return self._apply(
                record,
                progress,
                expected_intent_id=expected_intent_id,
                retire_not_sent=retire_not_sent,
            )
        record = await self._load_async(
            record.trade.trade_ref, journal_deadline_ns=journal_deadline_ns
        )
        updated = self._applied(
            record,
            progress,
            expected_intent_id=expected_intent_id,
            retire_not_sent=retire_not_sent,
        )
        if updated is record:
            return record
        return await self._save_async(record, updated, journal_deadline_ns=journal_deadline_ns)

    def _applied(
        self,
        record: ManagementRecord,
        progress: ExecutionProgress,
        *,
        expected_intent_id: str | None = None,
        retire_not_sent: bool = False,
    ) -> ManagementRecord:
        """The record after one execution observation, not yet journalled; ``record`` itself when
        the observation changes nothing (a completed id or an old sequence).

        External NOT_SENT stays pending: a one-off decided action has not completed. Only the
        explicit recovery retirement/re-prepare paths set ``retire_not_sent``. No observation
        itself retries, renews a command or guesses that an uncertain send was never sent.
        """
        progress = replace(progress)
        if expected_intent_id is not None and progress.intent_id != expected_intent_id:
            raise ValueError("execution answered a different intent")
        matches = [p for p in record.pending if p.command.intent.intent_id == progress.intent_id]
        if not matches and progress.intent_id in record.completed_ids:
            return record
        if not matches:
            raise ValueError("execution progress has no journalled management intent")
        pending = matches[0]
        if progress.sequence <= pending.progress_sequence:
            return record
        if progress.state is DispatchState.NOT_SENT:
            _check_never_sent(pending, progress)
        if progress.cumulative_filled < pending.cumulative_filled:
            raise ValueError("cumulative fill cannot regress")
        state, closed = self._observed_state(record, pending, progress)
        terminal = progress.state in {
            DispatchState.COMPLETED,
            DispatchState.REJECTED,
        } or (retire_not_sent and progress.state is DispatchState.NOT_SENT)
        updated = replace(
            pending,
            state=progress.state,
            cumulative_filled=progress.cumulative_filled,
            progress_sequence=progress.sequence,
        )
        rest = tuple(
            p if p.command.intent.intent_id != progress.intent_id else updated
            for p in record.pending
        )
        if terminal:
            rest = tuple(p for p in rest if p.command.intent.intent_id != progress.intent_id)
        if (
            terminal
            and isinstance(pending.command, TakeProfitRequest)
            and state.tp_allocation is not None
        ):
            state = replace(
                state,
                tp_allocation=release_take_profit(
                    state.tp_allocation,
                    pending.command.plan,
                    cumulative_filled=progress.cumulative_filled,
                ),
            )
        moved = (
            isinstance(pending.command, ManagementRequest)
            and pending.command.step.action is ManageAction.TIGHTEN_STOP
            and progress.confirmed_stop is not None
        )
        return replace(
            record,
            state=state,
            closed=closed,
            completed_ids=(*record.completed_ids, progress.intent_id)
            if terminal
            else record.completed_ids,
            pending=rest,
            last_stop_move_ns=record.last_clock_ns if moved else record.last_stop_move_ns,
        )

    @staticmethod
    def _observed_state(
        record: ManagementRecord, pending: PendingAction, progress: ExecutionProgress
    ) -> tuple[ManageState, bool]:
        state = record.state
        if isinstance(pending.command, TakeProfitRequest):
            if (
                progress.cumulative_filled > pending.command.plan.target.quantity
                or progress.confirmed_stop is not None
                or progress.confirmed_trail
            ):
                raise ValueError("TP status differs from its original actual order")
            # Quantity/completion come once from the ordered external native
            # fill cut. Transport status never applies those fills twice.
            return state, record.closed
        step = pending.command.step
        with localcontext(Context(prec=4 * DECIMAL_MAX_DIGITS, traps=[Inexact])):
            delta = progress.cumulative_filled - pending.cumulative_filled
        if step.action not in {ManageAction.CLOSE, ManageAction.REDUCE} and delta:
            raise ValueError("a non-exit request cannot report fills")
        if step.quantity is not None and progress.cumulative_filled > step.quantity:
            raise ValueError("a fill exceeds the journalled request")
        if delta > state.quantity:
            raise ValueError("a fill exceeds the actual remaining position")
        closed = record.closed or (delta > 0 and delta == state.quantity)
        if delta and closed:
            state = replace(state, state_ver=state.state_ver + 1)
        if delta and not closed:
            with localcontext(Context(prec=4 * DECIMAL_MAX_DIGITS, traps=[Inexact])):
                state = after_reduce(state, quantity=delta, take_profit=None)
        state = PositionManager._confirmed_protection(record, step, progress, state)
        if progress.state is DispatchState.COMPLETED:
            if step.action is ManageAction.TIGHTEN_STOP and progress.confirmed_stop is None:
                raise ValueError("completed protection needs a confirmed stop, ACK is insufficient")
            if step.action is ManageAction.ADD_TRAIL and not progress.confirmed_trail:
                raise ValueError("completed trail needs a confirmed native effect")
        return state, closed

    @staticmethod
    def _confirmed_protection(
        record: ManagementRecord, step: ManageStep, progress: ExecutionProgress, state: ManageState
    ) -> ManageState:
        if progress.confirmed_stop is not None:
            if step.action is not ManageAction.TIGHTEN_STOP or progress.confirmed_stop != step.stop:
                raise ValueError("confirmed stop differs from the journalled protective request")
            if progress.confirmed_stop != state.stop:
                state = tighten_state_stop(state, record.trade.profile, progress.confirmed_stop)
        if progress.confirmed_trail:
            if step.action is not ManageAction.ADD_TRAIL:
                raise ValueError("only a trail request may confirm a trail")
            if not state.exchange_trail_placed:
                state = trail_placed(state)
        return state

    async def recover(
        self, trade_ref: str, *, journal_deadline_ns: int | None = None
    ) -> ManagementRecord:
        """Read status first; only proven NOT_SENT permits same-id idempotent retry.

        Every pending request is read in journal order. One proven NOT_SENT of the current state
        version, other than a cancel of a working entry (below), is retried under its own id
        where it is read (protection first on recovery); one of an old version ends NOT_SENT (P5
        refuses a stale ``state_ver``), except a decided REDUCE or CLOSE while the position is
        open (PP-8: a decided exit is never silently dropped). Such a stale exit waits until
        every pending request was read and resent; then, one deciding evaluation at a time
        (``_by_decision``), it ends NOT_SENT and its equivalent at the current state version
        (``rebased_exit``) is journalled PREPARED in the same commit, under the new intent id of
        its leg, and only then submitted, while ACTIVE (``_reprepared``).

        Every cancel of a working entry proven NOT_SENT, of the current version or not and
        whichever evaluation decided it, waits until all of that is done: it is never submitted,
        ended or re-prepared before every pending request was read and every exit was resent or
        re-prepared and submitted. A cancel submit that keeps raising (a 429, a lost 503)
        therefore never holds back any exit, wherever the cancel sits in the journal (PP-8:
        reduce and close are never blocked). Conversely, an exit submit that keeps raising
        delays every cancel of the recovery by design (PM-8: the CLOSE first): the entry order
        keeps working until the exit went out. Each cancel's fate is then read at the version the
        exits left (``_unsent_fate``): one still current is retried under its own id, and one
        whose version an exit's fill moved, or that was stale already, is ended and re-prepared
        at the version in force in one commit (PM-8: a moved version or a closed record never
        ends it), so it never goes out stale (OP16). An old id proven never sent is never sent
        again, and no id is submitted twice in one recovery, so no venue write repeats. Useful
        stale protection also receives a current-version successor for the remaining quantity.
        A superseded stop, a trail already placed, or protection after flat ends without a write.
        A submit returning NOT_SENT remains pending for a later explicit recovery; it never
        loops inside this invocation. A dependent member of an actually active decision is
        deferred without a wait, including when its predecessor has a successor intent id.
        """
        record = await self._load_async(trade_ref, journal_deadline_ns=journal_deadline_ns)
        stale: list[_Unsent] = []
        cancels: list[_Unsent] = []
        for old in tuple(record.pending):
            intent_id = old.command.intent.intent_id
            record = await self._load_async(trade_ref, journal_deadline_ns=journal_deadline_ns)
            current = self._pending(record, intent_id)
            if current is None:
                continue
            owner = self._claim(current)
            if owner is None:
                continue
            try:
                progress = await self._status(current.command)
            finally:
                self._release(intent_id, owner)
            if progress.intent_id != intent_id:
                raise ValueError("status answered a different intent")
            record = await self._load_async(trade_ref, journal_deadline_ns=journal_deadline_ns)
            current = self._pending(record, intent_id)
            if current is None:
                continue
            if progress.state is not DispatchState.NOT_SENT:
                record = await self._apply_async(
                    record,
                    progress,
                    expected_intent_id=intent_id,
                    journal_deadline_ns=journal_deadline_ns,
                )
                continue
            _check_never_sent(current, progress)
            if (
                isinstance(current.command, ManagementRequest)
                and current.command.step.action is ManageAction.CANCEL_ENTRY
            ):
                cancels.append((current, progress))
            elif self._unsent_fate(record, current) is _UnsentFate.REPREPARE:
                stale.append((current, progress))
            else:
                record = await self._resolved(
                    record, (current, progress), **_journal_options(journal_deadline_ns)
                )
        for group in _by_decision(stale):
            record = await self._reprepared(record, group, **_journal_options(journal_deadline_ns))
        for item in cancels:
            record = await self._resolved(record, item, **_journal_options(journal_deadline_ns))
        # All required async work was collected; an extra read can hide a completed FULL.
        return deepcopy(
            record if isinstance(self._journal, AsyncManagementJournal) else self._load(trade_ref)
        )

    async def _resolved(
        self,
        record: ManagementRecord,
        item: _Unsent,
        *,
        journal_deadline_ns: int | None = None,
    ) -> ManagementRecord:
        """``item``, proven NOT_SENT, by its fate in ``record`` as ``recover`` has it now
        (``_unsent_fate``): retried under its own id (SEND, only while ACTIVE), ended (END), or
        ended and re-prepared in one commit and its successor submitted (REPREPARE)."""
        old, progress = item
        record = await self._load_async(
            record.trade.trade_ref, journal_deadline_ns=journal_deadline_ns
        )
        current = self._pending(record, old.command.intent.intent_id)
        if current is None or self._deferred(current.command):
            return record
        _check_never_sent(current, progress)
        old = current
        fate = self._unsent_fate(record, old)
        if fate is _UnsentFate.REPREPARE:
            return await self._reprepared(record, [item], **_journal_options(journal_deadline_ns))
        if fate is _UnsentFate.END:
            return await self._apply_async(
                record,
                progress,
                retire_not_sent=True,
                journal_deadline_ns=journal_deadline_ns,
            )
        if record.availability is ExecutionAvailability.ACTIVE:
            return await self._submit(
                record, old.command.intent.intent_id, **_journal_options(journal_deadline_ns)
            )
        return record

    async def _status(self, command: ManagementCommand) -> ExecutionProgress:
        if isinstance(command, TakeProfitRequest):
            if not isinstance(self._execution, TakeProfitExecutionPort):
                raise TypeError("MANAGEMENT_ACTUAL_TP_EXECUTION_PORT_REQUIRED")
            return await self._execution.status_take_profit(command)
        return await self._execution.status(command)

    async def _reprepared(
        self,
        record: ManagementRecord,
        group: Sequence[_Unsent],
        *,
        journal_deadline_ns: int | None = None,
    ) -> ManagementRecord:
        """One journal step of ``recover``: ``group`` ended and re-prepared in ONE commit
        (``_requeued``), then each new id submitted, only while ACTIVE (Guard owns the symbol
        otherwise: the successor stays journalled PREPARED for the next recovery)."""
        record = await self._load_async(
            record.trade.trade_ref, journal_deadline_ns=journal_deadline_ns
        )
        record, again = await self._requeued_async(
            record, group, journal_deadline_ns=journal_deadline_ns
        )
        for intent_id in again:
            if record.availability is ExecutionAvailability.ACTIVE:
                record = await self._send_decided(
                    record, intent_id, **_journal_options(journal_deadline_ns)
                )
        return record

    @staticmethod
    def _unsent_fate(record: ManagementRecord, old: PendingAction) -> _UnsentFate:
        """The fate of ``old``, proven NOT_SENT, in ``record`` as recover has it now (for a
        cancel of a working entry: after every exit of the recovery was sent).

        A request of the current state version is retried under its own id; one of an old version
        never is (P5 refuses a stale ``state_ver``). A stale REDUCE or CLOSE is re-prepared while
        the position is open and ends once it is closed (PP-8). A CANCEL_ENTRY of the current
        version is retried even when the record is closed (the exchange stop or a fill closed
        the trade under the working entry), and a stale one is re-prepared: the CLOSE it was
        decided with bumps the version by its own fill (``_observed_state``) and the manager then
        never evaluates the closed trade again, so ending it would leave the entry order working
        with nothing managing it. Useful stale protection is re-prepared for the quantity still
        held; a superseded protective action or a protective action after flat ends.
        """
        stale = old.command.state_ver != record.state.state_ver
        if isinstance(old.command, TakeProfitRequest):
            return _UnsentFate.END if stale or record.closed else _UnsentFate.SEND
        action = old.command.step.action
        if action is ManageAction.CANCEL_ENTRY:
            return _UnsentFate.REPREPARE if stale else _UnsentFate.SEND
        if not stale and not record.closed:
            return _UnsentFate.SEND
        if action in _EXIT_ACTIONS and not record.closed:
            return _UnsentFate.REPREPARE
        if (
            not record.closed
            and PositionManager._protective_successor(record, old.command.step) is not None
        ):
            return _UnsentFate.REPREPARE
        return _UnsentFate.END

    @staticmethod
    def _protective_successor(record: ManagementRecord, step: ManageStep) -> ManageStep | None:
        """The still-useful protection, with cover bounded to the actual remaining position."""
        if step.action is ManageAction.TIGHTEN_STOP:
            if step.stop is None:
                raise ValueError("a protective stop requires its decided trigger")
            tighter = (
                step.stop > record.state.stop
                if record.trade.profile.side is PositionDirection.LONG
                else step.stop < record.state.stop
            )
            if not tighter:
                return None
        elif step.action is ManageAction.ADD_TRAIL:
            if record.state.exchange_trail_placed:
                return None
        else:
            return None
        return replace(step, quantity=record.state.quantity)

    def _requeued(
        self, record: ManagementRecord, group: Sequence[_Unsent]
    ) -> tuple[ManagementRecord, tuple[str, ...]]:
        """The existing synchronous one-CAS re-prepare boundary."""
        updated, again = self._requeue(record, group)
        return (record if updated is record else self._save(record, updated)), again

    async def _requeued_async(
        self,
        record: ManagementRecord,
        group: Sequence[_Unsent],
        *,
        journal_deadline_ns: int | None,
    ) -> tuple[ManagementRecord, tuple[str, ...]]:
        if not isinstance(self._journal, AsyncManagementJournal):
            return self._requeued(record, group)
        record = await self._load_async(
            record.trade.trade_ref, journal_deadline_ns=journal_deadline_ns
        )
        updated, again = self._requeue(record, group)
        if updated is record:
            return record, again
        return (
            await self._save_async(record, updated, journal_deadline_ns=journal_deadline_ns),
            again,
        )

    def _requeue(
        self, record: ManagementRecord, group: Sequence[_Unsent]
    ) -> tuple[ManagementRecord, tuple[str, ...]]:
        """End the stale NOT_SENT requests of one journal step and journal their re-prepared
        equivalents in ONE commit.

        ``group`` is stale exits/protection of one evaluation (``_by_decision`` in ``recover``),
        one cancel of a working entry (``recover``, after every exit was sent), or one stale step
        of the decision ``handle`` is sending (``_send_decided``: an exit, a protective step or a
        cancel); never an exit and a cancel together. Returns the journalled record and the new
        intent ids (``_successors``), each at the state version in force at this commit. Nothing
        is re-prepared for a request whose observation is old (it stays pending as it was), for an
        exit or a protective step of a closed position (it ends as before) or for a request a
        pending one already covers (``_covered``, the rule of ``_prepare``: one request of each
        action, and a CLOSE covers every reduction and the trail).
        """
        retired = record
        ended: list[PendingAction] = []
        for old, progress in group:
            if self._deferred(old.command):
                continue
            after = self._applied(retired, progress, retire_not_sent=True)
            if after is not retired:
                ended.append(old)
            retired = after
        if retired is record:
            return record, ()
        successors = self._successors(retired, ended)
        if not successors:
            return retired, ()
        now = self._clock.corrected_utc_ns()
        _whole(now, "exchange time")
        if now < record.last_clock_ns:
            raise ValueError("regressed exchange clock")
        commands: list[ManagementRequest] = []
        # The same decimal context as ``handle`` prepares its requests in.
        with localcontext(Context(prec=4 * DECIMAL_MAX_DIGITS, traps=[Inexact])):
            for old, step in successors:
                intent = management_intent(
                    record.trade.entry,
                    trade_ref=record.trade.trade_ref,
                    entry_client_id=record.trade.entry_client_id,
                    state=retired.state,
                    step=step,
                    trigger_ref=old.command.event_ref,
                    now_ns=now,
                )
                commands.append(
                    ManagementRequest(
                        intent=intent,
                        parent_decision_id=old.command.parent_decision_id,
                        state_ver=retired.state.state_ver,
                        step=step,
                        event_ref=old.command.event_ref,
                        created_ns=now,
                        decision_step=old.command.decision_step,
                        operation_horizon=old.command.operation_horizon,
                    )
                )
        journalled = replace(
            retired,
            pending=(*retired.pending, *(PendingAction(command=c) for c in commands)),
            last_clock_ns=now,
        )
        return journalled, tuple(c.intent.intent_id for c in commands)

    @staticmethod
    def _successors(
        retired: ManagementRecord, ended: Sequence[PendingAction]
    ) -> list[tuple[PendingAction, ManageStep]]:
        """The step each ended request is re-prepared as (an exit or a protective step before a
        cancel, PM-8, should a group ever hold both). A REDUCE or CLOSE is re-based with the
        trade's filters (``rebased_exit``: no dust below the minimum quantity, PP-4); a
        useful TIGHTEN_STOP or ADD_TRAIL keeps its decided trigger and the remaining quantity;
        a CANCEL_ENTRY keeps its decided step. A closed record re-prepares only a cancel. One
        request per action, and a CLOSE covers every reduction and the trail (``_covered``).
        """
        actions = {
            p.command.step.action
            for p in retired.pending
            if isinstance(p.command, ManagementRequest)
        }
        cancels: list[tuple[PendingAction, ManageStep]] = []
        others: list[tuple[PendingAction, ManageStep]] = []
        for old in ended:
            if isinstance(old.command, TakeProfitRequest):
                continue
            action = old.command.step.action
            if action is ManageAction.CANCEL_ENTRY:
                if ManageAction.CANCEL_ENTRY not in actions:
                    cancels.append((old, replace(old.command.step)))
                    actions.add(ManageAction.CANCEL_ENTRY)
                continue
            if retired.closed:
                continue
            step = (
                rebased_exit(old.command.step, retired.state, retired.trade.filters)
                if action in _EXIT_ACTIONS
                else PositionManager._protective_successor(retired, old.command.step)
            )
            if step is not None and not _covered(step.action, actions):
                others.append((old, step))
                actions.add(step.action)
        return [*others, *cancels]

    @staticmethod
    def _external_tp(
        state: ManageState, profile: ExitProfile, take_profit: TpSlice | None
    ) -> ManageState:
        if take_profit is None:
            return state
        if type(take_profit) is not TpSlice:
            raise TypeError("original native TP slice required")
        take_profit = replace(take_profit)
        if take_profit.through > len(profile.take_profits):
            raise ValueError("TP completion exceeds the original frozen target profile")
        if take_profit.through <= state.tp_filled:
            return state
        return replace(state, tp_filled=take_profit.through, state_ver=state.state_ver + 1)

    @staticmethod
    def _new_external_cursor(previous: ExternalFillCursor, cursor: ExternalFillCursor) -> bool:
        if cursor.audit_sequence < previous.audit_sequence:
            if cursor.cumulative_quantity > previous.cumulative_quantity or (
                cursor.owned_entry_quantity is not None
                and previous.owned_entry_quantity is not None
                and cursor.owned_entry_quantity > previous.owned_entry_quantity
            ):
                raise ValueError("older PAPER publication has newer cumulative fills")
            return False
        if cursor.audit_sequence == previous.audit_sequence:
            if (
                replace(cursor, unresolved_take_profits=previous.unresolved_take_profits)
                != previous
            ):
                raise ValueError("one PAPER publication cannot change its fill facts")
            return True
        if (
            cursor.saved_sequence <= previous.saved_sequence
            or cursor.cumulative_quantity < previous.cumulative_quantity
        ):
            raise ValueError("PAPER cumulative fill publication regressed")
        return True

    async def observe_external_fills(
        self,
        trade_ref: str,
        cut: ManagementOpeningFillCut,
        *,
        take_profit: TpSlice | None = None,
        journal_deadline_ns: int | None = None,
    ) -> ManagementRecord:
        """Apply a complete non-MGT fill publication once in the same Core FULL.

        The actual producer first reconciles original MGT command progress. The
        current quantity must agree with that progress plus this external delta;
        a later own ENTRY is a distinct fact and is never inferred from NET size.
        Bar/Guard cursors cannot suppress a physical fill from an earlier event.
        """
        if type(cut) is not ManagementOpeningFillCut:
            raise TypeError("actual PAPER fill cut required")
        cut = deepcopy(replace(cut))
        record = await self._load_async(trade_ref, journal_deadline_ns=journal_deadline_ns)
        previous, cursor = record.external_fills, cut.cursor
        if previous is None:
            raise ValueError("MANAGEMENT_EXTERNAL_FILL_BASELINE_UNAVAILABLE")
        # This is Core allocation progress, not a mutable Paper financial fact.
        cursor = replace(cursor, allocation_fill_id=previous.allocation_fill_id)
        prior_entry, current_entry = previous.owned_entry_quantity, cursor.owned_entry_quantity
        if prior_entry is None or current_entry is None:
            raise ValueError("MANAGEMENT_OWNED_ENTRY_BASELINE_UNAVAILABLE")
        if not self._new_external_cursor(previous, cursor):
            return deepcopy(record)
        state, anchor = self._external_allocation(record, cut, take_profit)
        cursor = replace(cursor, allocation_fill_id=anchor)
        if cursor == previous and state == record.state:
            return deepcopy(record)
        with localcontext(Context(prec=4 * DECIMAL_MAX_DIGITS, traps=[Inexact])):
            delta = cursor.cumulative_quantity - previous.cumulative_quantity
            entry_delta = current_entry - prior_entry
            expected = record.remaining_quantity + entry_delta - delta
        if entry_delta < 0:
            raise ValueError("cumulative OWN PRIMARY fill quantity regressed")
        if cursor.audit_sequence != previous.audit_sequence and (
            expected < 0 or expected != cut.open_quantity
        ):
            raise ValueError("MANAGEMENT_CURRENT_OWNED_QUANTITY_UNRECONCILED")
        if record.closed and (delta or entry_delta):
            raise ValueError("a closed managed trade cannot acquire another fill")
        # Current quantity is factual; the first-fill policy Q/Pe/R/TP sizes
        # never change. ENTRY is an independent actual cumulative, not NET math.
        closed = record.closed or expected == 0
        if delta or entry_delta:
            state = replace(
                state,
                quantity=record.state.quantity if closed else expected,
                state_ver=record.state.state_ver + 1,
            )
        updated = self._completed_tp_fills(
            replace(record, state=state, closed=closed, external_fills=cursor), cut.fills
        )
        updated = self._applied_tp_observations(updated, cut.take_profit_progress)
        if (
            not delta
            and not entry_delta
            and updated.state == record.state
            and updated.pending == record.pending
            and updated.completed_ids == record.completed_ids
            and cursor.unresolved_take_profits == previous.unresolved_take_profits
            and cursor.allocation_fill_id == previous.allocation_fill_id
        ):
            return deepcopy(record)
        return deepcopy(
            await self._save_async(
                record,
                updated,
                journal_deadline_ns=journal_deadline_ns,
            )
        )

    @staticmethod
    def _completed_tp_fills(
        record: ManagementRecord, fills: tuple[ManagementFill, ...] | None
    ) -> ManagementRecord:
        """Retire original TP commands only with their actual full native fills.

        This shares the external quantity/semantic CAS, not a separate ACK or
        progress write. A partial/unknown order remains with its real owner.
        """
        if fills is None:
            return record
        for fill in fills:
            if (
                fill.kind is not ManagementFillKind.TAKE_PROFIT
                or fill.plan is None
                or fill.intent_id is None
                or fill.cumulative_filled != fill.plan.target.quantity
            ):
                continue
            pending = next(
                (
                    item
                    for item in record.pending
                    if item.command.intent.intent_id == fill.intent_id
                ),
                None,
            )
            if pending is None:
                continue
            if (
                not isinstance(pending.command, TakeProfitRequest)
                or pending.command.plan != fill.plan
            ):
                raise ValueError("the full native TP fill differs from its actual original command")
            record = replace(
                record,
                pending=tuple(item for item in record.pending if item is not pending),
                completed_ids=(*record.completed_ids, fill.intent_id),
            )
        return record

    def _applied_tp_observations(
        self, record: ManagementRecord, observations: tuple[ExecutionProgress, ...]
    ) -> ManagementRecord:
        for progress in observations:
            pending = next(
                (
                    item
                    for item in record.pending
                    if item.command.intent.intent_id == progress.intent_id
                ),
                None,
            )
            if pending is None:
                continue
            if not isinstance(pending.command, TakeProfitRequest):
                raise TypeError("TP status belongs to another actual command family")
            if (
                pending.state != progress.state
                or pending.cumulative_filled != progress.cumulative_filled
            ):
                record = self._applied(record, progress)
        return record

    @staticmethod
    def _external_allocation(
        record: ManagementRecord, cut: ManagementOpeningFillCut, target: TpSlice | None
    ) -> tuple[ManageState, tuple[str, str] | None]:
        previous = record.external_fills
        if previous is None:
            raise ValueError("MANAGEMENT_EXTERNAL_FILL_BASELINE_UNAVAILABLE")
        if record.state.tp_allocation is None:
            return (
                PositionManager._external_tp(record.state, record.trade.profile, target),
                cut.fills[-1].identity
                if record.original_tp_kind is not None and cut.fills
                else previous.allocation_fill_id,
            )
        if cut.fills is None:
            return record.state, previous.allocation_fill_id
        return observe_take_profit_fills(
            record.trade.profile,
            record.state,
            record.trade.filters,
            cut.fills,
            after=previous.allocation_fill_id,
        )

    async def filled(
        self,
        trade_ref: str,
        *,
        sequence: int,
        event_ref: str,
        quantity: Decimal,
        take_profit: TpSlice | None = None,
        journal_deadline_ns: int | None = None,
    ) -> ManagementRecord:
        """External owned fill/TP event, using the same monotone source cursor as handle."""
        _whole(sequence, "fill sequence")
        _ref(event_ref)
        _quantity(quantity)
        if quantity == 0:
            raise ValueError("a fill must reduce positive quantity")
        record = await self._load_async(trade_ref, journal_deadline_ns=journal_deadline_ns)
        if record.external_fills is not None:
            raise ValueError("MANAGEMENT_EXTERNAL_FILL_CURSOR_REQUIRED")
        if sequence <= record.event_sequence or record.closed:
            return deepcopy(record)
        if quantity > record.state.quantity:
            raise ValueError("a fill exceeds the remaining position")
        closed = quantity == record.state.quantity
        with localcontext(Context(prec=4 * DECIMAL_MAX_DIGITS, traps=[Inexact])):
            state = (
                record.state
                if closed
                else after_reduce(record.state, quantity=quantity, take_profit=take_profit)
            )
        return deepcopy(
            await self._save_async(
                record,
                replace(
                    record,
                    state=state,
                    closed=closed,
                    event_sequence=sequence,
                    event_ref=event_ref,
                ),
                journal_deadline_ns=journal_deadline_ns,
            )
        )

    async def shorten(
        self,
        trade_ref: str,
        *,
        deadline_ns: int,
        journal_deadline_ns: int | None = None,
    ) -> ManagementRecord:
        """Downward runtime change; frozen ExitProfile is never rewritten."""
        _whole(deadline_ns, "hard deadline")
        record = await self._load_async(trade_ref, journal_deadline_ns=journal_deadline_ns)
        state = shorten_hold(record.state, deadline_ns=deadline_ns)
        return deepcopy(
            await self._save_async(
                record, replace(record, state=state), journal_deadline_ns=journal_deadline_ns
            )
        )
