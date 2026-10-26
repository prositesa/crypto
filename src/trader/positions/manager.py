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
from copy import deepcopy
from dataclasses import dataclass, replace
from decimal import ROUND_DOWN, Context, Decimal, Inexact, localcontext
from enum import StrEnum
from typing import Protocol

from pydantic import BaseModel, TypeAdapter
from pydantic_core import PydanticSerializationError

from trader_domain.contract_family import decimal_text
from trader_domain.exchange_models import DECIMAL_MAX_DIGITS
from trader_domain.manage_eval import (
    after_reduce,
    decide_manage,
    manage_merge,
    observe_mark,
    shorten_hold,
    start_state,
    tighten_state_stop,
    trail_placed,
)
from trader_domain.manage_vocab import (
    INTENT_ACTION_OF,
    ContinuousFundingFacts,
    ExitProfile,
    FundingFacts,
    FundingModel,
    ManageAction,
    ManageDecision,
    ManageFacts,
    ManageFilters,
    ManageState,
    ManageStep,
    ReviewDirective,
    TpSlice,
)
from trader_domain.risk_intent import (
    MAX_REF_CHARS,
    NO_TARGET,
    IntentAction,
    IntentEffect,
    IntentOrigin,
    OrderKind,
    ProtectionSpec,
    TargetRef,
    TradeIntent,
    TradeRef,
    WorkingType,
)
from trader_domain.risk_ports import GateAnswer, RiskGate
from trader_domain.risk_verdict import VerdictDecision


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


def _whole(value: int, name: str) -> None:
    if type(value) is not int or value < 0:
        raise ValueError(f"{name} must be a nonnegative native integer")


def _ref(value: str) -> None:
    if (
        type(value) is not str
        or not value
        or len(value) > MAX_REF_CHARS
        or any(not "!" <= c <= "~" for c in value)
    ):
        raise ValueError("event references must be nonempty printable ASCII")


def _quantity(value: Decimal) -> None:
    if type(value) is not Decimal or not value.is_finite() or value < 0:
        raise ValueError("filled quantity must be a finite nonnegative Decimal")


def _same_native(left: object, right: object) -> bool:
    """A public-validator round-trip may not repair a different native type.

    This compares shape only; all financial/schema validation remains in the
    existing public constructors. In particular str-enum equality and integral
    float/Decimal equality do not stand for identical native input types.
    """
    if type(left) is not type(right):
        return False
    if isinstance(left, BaseModel) and isinstance(right, BaseModel):
        return all(
            _same_native(getattr(left, name), getattr(right, name))
            for name in type(left).model_fields
        )
    if isinstance(left, tuple) and isinstance(right, tuple):
        return len(left) == len(right) and all(
            _same_native(a, b) for a, b in zip(left, right, strict=True)
        )
    if isinstance(left, dict) and isinstance(right, dict):
        return left.keys() == right.keys() and all(_same_native(left[k], right[k]) for k in left)
    return left == right


def _checked_intent(value: TradeIntent) -> TradeIntent:
    if type(value) is not TradeIntent:
        raise TypeError("native TradeIntent required")
    try:
        # JSON-mode is its official decimal-string representation. It is not
        # permission to normalise a corrupt native input into a valid one.
        document = value.model_dump(mode="json", warnings="error")
    except PydanticSerializationError as error:
        raise TypeError("native TradeIntent has corrupted field types") from error
    checked = TradeIntent.model_validate(document)
    if not _same_native(value, checked):
        raise TypeError("native TradeIntent has corrupted field types")
    return checked


def _checked_answer(value: GateAnswer) -> GateAnswer:
    if type(value) is not GateAnswer:
        raise TypeError("native GateAnswer required")
    try:
        checked = GateAnswer.model_validate(value.model_dump(warnings="error"))
    except PydanticSerializationError as error:
        raise TypeError("native GateAnswer has corrupted field types") from error
    if not _same_native(value, checked):
        raise TypeError("native GateAnswer has corrupted field types")
    return checked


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
        cluster=replace(value.cluster),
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
        entry = _checked_intent(self.entry)
        object.__setattr__(self, "profile", _fresh_profile(self.profile))
        object.__setattr__(self, "filters", replace(self.filters))
        object.__setattr__(self, "entry", entry)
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
class ManagementRequest:
    """One SYSTEM code decision, to be checked again by P5 before dispatch.

    step.quantity is exact. The finite decimal REDUCE fraction rounds down if its
    rational is repeating; the execution port must never exceed step.quantity and
    must derive the actual step-aligned size using its existing P5 sizing path.
    """

    intent: TradeIntent
    state_ver: int
    step: ManageStep
    event_ref: str
    created_ns: int
    parent_decision_id: str
    source: str = "SYSTEM"

    def __post_init__(self) -> None:
        _whole(self.state_ver, "request state version")
        _whole(self.created_ns, "request time")
        _ref(self.event_ref)
        _ref(self.parent_decision_id)
        object.__setattr__(self, "intent", _checked_intent(self.intent))
        object.__setattr__(self, "step", replace(self.step))
        if self.source != "SYSTEM" or self.intent.action is not INTENT_ACTION_OF[self.step.action]:
            raise ValueError("a management request carries its SYSTEM action")
        if self.parent_decision_id != self.intent.decision_id:
            raise ValueError("management must retain its parent decision provenance")
        if self.intent.trigger_ref != self.event_ref:
            raise ValueError("request and intent trigger differ")
        if self.intent.created_utc_ns != self.created_ns:
            raise ValueError("request and intent time differ")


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

    command: ManagementRequest
    state: DispatchState = DispatchState.PREPARED
    cumulative_filled: Decimal = Decimal(0)
    progress_sequence: int = -1

    def __post_init__(self) -> None:
        if type(self.command) is not ManagementRequest or type(self.state) is not DispatchState:
            raise TypeError("native pending command and dispatch state required")
        _quantity(self.cumulative_filled)
        if type(self.progress_sequence) is not int or self.progress_sequence < -1:
            raise ValueError("native pending progress sequence required")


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


class ManagementExecutionPort(Protocol):
    """P5 adapter owns idempotent dispatch, state recheck and venue reconciliation.

    submit with an existing intent_id must not create another venue write. A
    request is risk-reducing only: state_ver, trade/key/book, original stop floor,
    quantity and GateAnswer must be checked by the actual P5 intake, not trusted.
    status is a read/reconcile operation; UNKNOWN is not evidence of NOT_SENT.
    """

    async def submit(self, command: ManagementRequest, answer: GateAnswer) -> ExecutionProgress:
        """Submit the journalled intent once through the existing P5 path."""
        ...

    async def status(self, intent_id: str) -> ExecutionProgress:
        """Resolve a lost response before any idempotent same-id retry."""
        ...


def _fraction(quantity: Decimal, held: Decimal) -> Decimal:
    with localcontext(Context(prec=DECIMAL_MAX_DIGITS, rounding=ROUND_DOWN)):
        return quantity / held


def _intent(
    trade: ManagedTrade, state: ManageState, step: ManageStep, ref: str, now: int
) -> TradeIntent:
    """Translate OP15's bounded action set through the real TradeIntent validator."""
    action = INTENT_ACTION_OF[step.action]
    target = trade.entry_client_id if action is IntentAction.CANCEL_ENTRY else NO_TARGET
    if target is None:
        raise ValueError("a cancel needs the actual owned entry client id")
    protection = None
    if action is IntentAction.MOVE_PROTECTION:
        protection = ProtectionSpec.model_validate(
            {
                "stop": {
                    "trigger_price": decimal_text(
                        step.stop if step.stop is not None else state.stop
                    ),
                    "working_type": WorkingType.MARK_PRICE.value,
                },
                "take_profits": [],
                "trailing": {
                    "activation_price": decimal_text(step.activate_price)
                    if step.activate_price is not None
                    else None,
                    "callback_rate": decimal_text(step.callback_rate),
                }
                if step.callback_rate is not None
                else None,
            }
        )
    fraction = None
    if action is IntentAction.REDUCE:
        if step.quantity is None:
            raise ValueError("a reduction needs its OP15 quantity")
        fraction = _fraction(step.quantity, state.quantity)
    return TradeIntent.model_validate(
        trade.entry.model_dump(mode="json")
        | {
            "action": action,
            "trade_ref": trade.trade_ref,
            "target_ref": target,
            "trigger_ref": ref,
            # Both stop tightening and the additional trail map to MOVE_PROTECTION.
            # Their existing IntentKey legs must remain distinct in this version.
            "leg": state.state_ver * len(ManageAction) + tuple(ManageAction).index(step.action),
            "order_kind": OrderKind.MARKET
            if action in {IntentAction.CLOSE, IntentAction.REDUCE}
            else None,
            "entry_price": None,
            "time_in_force": None,
            "sizing": None,
            "reduce_fraction": decimal_text(fraction) if fraction is not None else None,
            "leverage_request": None,
            "margin_type_pref": None,
            "protection": protection,
            "invalidation_price": None,
            "timeframe": trade.entry.timeframe if protection is not None else None,
            "authority_ref": None,
            "authority_kind": None,
            "authority_valid_until_utc_ns": None,
            "authority_scope": None,
            "created_utc_ns": now,
        }
    )


class PositionManager:
    """Stateful OP16 coordinator with durable recovery, no exchange write capability.

    stop_interval_ns is the existing manage.trail.min_interval_s supplied by the
    composition root (converted to ns). No new product default is invented here.
    """

    def __init__(
        self,
        *,
        clock: ExchangeClock,
        risk: RiskGate,
        execution: ManagementExecutionPort,
        journal: ManagementJournal,
        stop_interval_ns: int,
    ) -> None:
        _whole(stop_interval_ns, "stop move interval")
        self._clock = clock
        self._risk = risk
        self._execution = execution
        self._journal = journal
        self._stop_interval_ns = stop_interval_ns
        self._locks: dict[str, asyncio.Lock] = {}

    def _lock(self, trade_ref: str) -> asyncio.Lock:
        return self._locks.setdefault(trade_ref, asyncio.Lock())

    def _load(self, trade_ref: str) -> ManagementRecord:
        record = self._journal.load(trade_ref)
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
        pending = tuple(
            replace(
                item,
                command=replace(
                    item.command,
                    intent=_checked_intent(item.command.intent),
                    step=replace(item.command.step),
                ),
            )
            for item in record.pending
        )
        return replace(
            record, trade=replace(record.trade), state=replace(record.state), pending=pending
        )

    def _save(self, previous: ManagementRecord, updated: ManagementRecord) -> ManagementRecord:
        record = replace(updated, revision=previous.revision + 1)
        self._journal.commit(previous.revision, deepcopy(record))
        return record

    def snapshot(self, trade_ref: str) -> ManagementRecord:
        """An isolated snapshot; no pending transport state is treated as a venue effect."""
        return self._load(trade_ref)

    async def open(self, trade: ManagedTrade) -> ManagementRecord:
        """Journal the actual first fill and freeze its profile exactly once."""
        trade = deepcopy(replace(trade))
        async with self._lock(trade.trade_ref):
            old = self._journal.load(trade.trade_ref)
            if old is not None:
                if old.trade != trade:
                    raise ValueError("a trade id cannot adopt a different frozen entry profile")
                return deepcopy(old)
            now = self._clock.corrected_utc_ns()
            _whole(now, "exchange time")
            if trade.fill_ns > now:
                raise ValueError("a first fill cannot be in the future")
            record = ManagementRecord(
                trade=trade,
                state=start_state(trade.profile, fill_ns=trade.fill_ns),
                last_clock_ns=now,
            )
            self._journal.commit(None, deepcopy(record))
            return deepcopy(record)

    async def handle(self, event: ManagementEvent) -> ManagementRecord:
        """Evaluate code plus an optional review, persist, then dispatch through P5."""
        event = deepcopy(replace(event))
        async with self._lock(event.trade_ref):
            record = self._load(event.trade_ref)
            if event.sequence <= record.event_sequence or record.closed:
                return deepcopy(record)
            now = self._clock.corrected_utc_ns()
            _whole(now, "exchange time")
            if now < record.last_clock_ns or event.facts.now_ns > now:
                raise ValueError("regressed exchange clock or future market facts")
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
                        adverse_paid_since_entry_usd=None,
                        adverse_unrealised_usd=None,
                        relative_rate=None,
                        relative_rate_prediction=None,
                        min_relative_rate=None,
                        max_relative_rate=None,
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
                    commands = self._prepare(record, state, event, decision, now)
            record = self._save(
                record,
                replace(
                    record,
                    state=state,
                    event_sequence=event.sequence,
                    event_ref=event.event_ref,
                    decision=decision,
                    pending=(*record.pending, *commands),
                    availability=availability,
                    wind_down=record.wind_down or event.kind is EventKind.LIVE_STOPPED,
                    last_clock_ns=now,
                ),
            )
            for pending in commands:
                record = await self._submit(record, pending.command.intent.intent_id)
            return deepcopy(record)

    def _prepare(
        self,
        record: ManagementRecord,
        state: ManageState,
        event: ManagementEvent,
        decision: ManageDecision,
        now: int,
    ) -> list[PendingAction]:
        actions = {p.command.step.action for p in record.pending}
        prepared: list[PendingAction] = []
        for step in decision.steps:
            # A lost close cannot be multiplied by later timer deliveries.
            if step.action in actions or (
                ManageAction.CLOSE in actions
                and step.action in {ManageAction.REDUCE, ManageAction.ADD_TRAIL}
            ):
                continue
            if (
                step.action is ManageAction.TIGHTEN_STOP
                and record.last_stop_move_ns is not None
                and now - record.last_stop_move_ns < self._stop_interval_ns
            ):
                continue
            intent = _intent(record.trade, state, step, event.event_ref, now)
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
            )
            prepared.append(PendingAction(command=command))
            actions.add(step.action)
        return prepared

    async def _submit(self, record: ManagementRecord, intent_id: str) -> ManagementRecord:
        pending = next(p for p in record.pending if p.command.intent.intent_id == intent_id)
        answer = await self._risk.evaluate(deepcopy(pending.command.intent))
        answer = _checked_answer(answer)
        verdict = answer.verdict
        intent = pending.command.intent
        if (
            verdict.intent_id != intent_id
            or verdict.book is not intent.book
            or verdict.venue is not intent.venue
            or verdict.dry_run
            or verdict.effect is not IntentEffect.RISK_REDUCING
        ):
            raise ValueError("a management risk answer must bind this reducing intent")
        if verdict.decision is VerdictDecision.REJECTED:
            return self._apply(
                record,
                ExecutionProgress(
                    intent_id=intent_id,
                    sequence=pending.progress_sequence + 1,
                    state=DispatchState.REJECTED,
                ),
            )
        # The journal already owns PREPARED. An exception leaves an uncertain send,
        # resolved by status() after restart, never inferred to be NOT_SENT.
        progress = await self._execution.submit(deepcopy(pending.command), deepcopy(answer))
        return self._apply(record, progress, expected_intent_id=intent_id)

    async def progress(self, trade_ref: str, progress: ExecutionProgress) -> ManagementRecord:
        """Commit a reconciled execution observation atomically with its cumulative cursor."""
        progress = deepcopy(replace(progress))
        async with self._lock(trade_ref):
            return deepcopy(self._apply(self._load(trade_ref), progress))

    def _apply(
        self,
        record: ManagementRecord,
        progress: ExecutionProgress,
        *,
        expected_intent_id: str | None = None,
    ) -> ManagementRecord:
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
        if progress.cumulative_filled < pending.cumulative_filled:
            raise ValueError("cumulative fill cannot regress")
        step = pending.command.step
        state, closed = self._observed_state(record, pending, progress)
        terminal = progress.state in {
            DispatchState.COMPLETED,
            DispatchState.REJECTED,
            DispatchState.NOT_SENT,
        }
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
        moved = step.action is ManageAction.TIGHTEN_STOP and progress.confirmed_stop is not None
        return self._save(
            record,
            replace(
                record,
                state=state,
                closed=closed,
                completed_ids=(*record.completed_ids, progress.intent_id)
                if terminal
                else record.completed_ids,
                pending=rest,
                last_stop_move_ns=record.last_clock_ns if moved else record.last_stop_move_ns,
            ),
        )

    @staticmethod
    def _observed_state(
        record: ManagementRecord, pending: PendingAction, progress: ExecutionProgress
    ) -> tuple[ManageState, bool]:
        state = record.state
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

    async def recover(self, trade_ref: str) -> ManagementRecord:
        """Read status first; only proven NOT_SENT permits same-id idempotent retry."""
        async with self._lock(trade_ref):
            record = self._load(trade_ref)
            for old in tuple(record.pending):
                intent_id = old.command.intent.intent_id
                progress = await self._execution.status(intent_id)
                if progress.intent_id != intent_id:
                    raise ValueError("status answered a different intent")
                if progress.state is DispatchState.NOT_SENT:
                    if (
                        old.state is DispatchState.ACKNOWLEDGED
                        or old.cumulative_filled
                        or progress.cumulative_filled
                        or progress.confirmed_stop is not None
                        or progress.confirmed_trail
                    ):
                        raise ValueError("NOT_SENT contradicts observed effects")
                    if old.command.state_ver != record.state.state_ver or record.closed:
                        record = self._apply(record, progress)
                    elif record.availability is ExecutionAvailability.ACTIVE:
                        record = await self._submit(record, intent_id)
                else:
                    record = self._apply(record, progress, expected_intent_id=intent_id)
            return deepcopy(record)

    async def filled(
        self,
        trade_ref: str,
        *,
        sequence: int,
        event_ref: str,
        quantity: Decimal,
        take_profit: TpSlice | None = None,
    ) -> ManagementRecord:
        """External owned fill/TP event, using the same monotone source cursor as handle."""
        _whole(sequence, "fill sequence")
        _ref(event_ref)
        _quantity(quantity)
        if quantity == 0:
            raise ValueError("a fill must reduce positive quantity")
        async with self._lock(trade_ref):
            record = self._load(trade_ref)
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
                self._save(
                    record,
                    replace(
                        record,
                        state=state,
                        closed=closed,
                        event_sequence=sequence,
                        event_ref=event_ref,
                    ),
                )
            )

    async def shorten(self, trade_ref: str, *, deadline_ns: int) -> ManagementRecord:
        """Downward runtime change; frozen ExitProfile is never rewritten."""
        _whole(deadline_ns, "hard deadline")
        async with self._lock(trade_ref):
            record = self._load(trade_ref)
            state = shorten_hold(record.state, deadline_ns=deadline_ns)
            return deepcopy(self._save(record, replace(record, state=state)))
