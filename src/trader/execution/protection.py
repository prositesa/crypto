"""P5 E12 protection: the stop after the first fill, its verification and every escalation.

EXECUTION 9 (EX-60..EX-62, 9.2 lifecycle, 9.3 checklist, 9.4 escalation) and RECONCILIATION
RC-FT06..RC-FT10. This module decides WHICH reduce-only request is needed and WHEN; every write
goes through the ExecEngine's system path (one stored row, one TX2 claim, one token-first write,
a key that already has a row is never sent again). The decisions come from the existing E2
machines, never from a second local table:

- the algo machine (A1-A13, ``apply_algo_evidence``) turns each stop answer, stream event, query
  and timer into its effects: re-place inside the original deadline, the C-22 quantity
  fallback, the emergency reduce-only close after the deadline or on -2021/-4142, REJECTED,
  EXPIRED while open or a TRIGGERING stall of ``protect.trigger_stall_ms``;
- the trade machine (``trade_step``) owns the trade state, and only its verified join moves a
  trade to OPEN_PROTECTED;
- ``protection_read`` is the three-way join (position, the normal store and the algo store
  against the fill ledger): a failed store read is UNKNOWN, never MISSING (RC-FT10);
- venue_protection's native form must be FORM_VALID before a non-Binance native row counts as
  cover (SI4.5 VALID_STOP).

Every operation on one trade runs under that trade's own lock and re-checks the in-flight state
once the lock is held, so two callers (a tick, a stream event, a Guard job) never send two
stops or two closes. One whole-position close of a trade is in flight at a time, whatever role
asked for it; a close that ended without flattening (refused locally, rejected, terminal and
unfilled) is followed by the NEXT attempt, bounded, and a categorical guard refusal is never
retried. Every safety close is a reduce-only MARKET (EXECUTION 9.2, 9.4): it cannot open or
flip a position, so it is sent even when the position cannot be read (the trade ledger's open
quantity, with an alarm).

The stop is the plan's own (``plan_protection``: STOP_MARKET, MARK_PRICE, priceProtect false,
WHOLE_POSITION first and QUANTITY after a refusal, C-22). ``protect.working_type`` and
``protect.price_protect`` are frozen mirrors of the safe-box pin, never settings here. No risk is
evaluated (AR-P-05-GUARD: protection never imports trader.risk); a loosening is refused under
``exec.stop.loosen_policy`` REFUSE, or needs the sealed ApprovedProtectionIntent the full Risk
chain produced. A move is place-verify-cancel when coexistence is proven; without it the move
needs gate.replace_stop (si-design E12), which core does not have yet, so nothing is changed: a
plain cancel of the only cover is RISK_INCREASING under the safe box's G14 (3). No foreign order
or position is touched, no bulk cancel is used and no margin is ever added.
"""

import asyncio
from dataclasses import dataclass, field, replace
from decimal import ROUND_FLOOR, Decimal
from enum import StrEnum
from typing import TYPE_CHECKING, Final, Protocol, runtime_checkable

from pydantic import TypeAdapter

from trader.config.keys import (
    EXEC_STOP_LOOSEN_POLICY,
    EXEC_TP_KIND,
    PROTECT_BACKSTOP_BREACH_HOLD_S,
    PROTECT_BACKSTOP_ENABLED,
    PROTECT_LIQ_REDUCE_FRACTION,
    PROTECT_REPLACE_MAX_GAP_MS,
    PROTECT_TRIGGER_STALL_MS,
    PROTECT_VERIFY_DEADLINE_MS,
    RECON_POLL_S_COINM_ALGO,
)
from trader.execution.dispatch import NativeResult
from trader.execution.system import (
    SendClass,
    SystemReport,
    SystemStatus,
    SystemWriter,
    send_class,
)
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.clock import NS_PER_MS, Clock
from trader_domain.exchange_models import AlgoStatus, OrderStatus, Side
from trader_domain.exec_ids import (
    BookLetter,
    ClientIdRole,
    DispatchKey,
    DispatchPurpose,
    Ownership,
    client_id,
)
from trader_domain.exec_machine import (
    AlgoEffect,
    AlgoEffectKind,
    AlgoEngineEvidence,
    AlgoEvidence,
    AlgoPositionEvidence,
    AlgoRecord,
    AlgoState,
    EvidenceSource,
    LocalAction,
    LocalEvidence,
    ProtectionEvidence,
    ProtectionReadState,
    ReadObservation,
    TimerEvidence,
    TradeAction,
    TradeCommandEvidence,
    TradeEffectKind,
    TradeFillEvidence,
    TradeReconcileEvidence,
    TradeRecord,
    TradeState,
    apply_algo_evidence,
    protection_read,
    trade_step,
)
from trader_domain.exec_plan import (
    ProtectionContext,
    Refusal,
    RemainderPolicy,
    plan_protection,
)
from trader_domain.guard_wire import GateEffect, GateEnvelope, GateOrigin, GuardCode
from trader_domain.outcomes import ClassifiedWriteOutcome, OutcomeClass
from trader_domain.risk_codes import RiskCode
from trader_domain.risk_inputs import InstrumentRiskSpec
from trader_domain.risk_intent import RiskBook, WorkingType
from trader_domain.risk_verdict import ApprovedProtectionIntent
from trader_domain.user_events import AlgoEvent
from trader_domain.venue_models import (
    AlgoRequest,
    AlgoType,
    CancelRequest,
    CapabilityStatus,
    OrderRequest,
    OrderStore,
    OrderType,
    RespType,
    StpMode,
    Tif,
    VenueAlgo,
    VenueCapabilities,
    VenueFill,
    VenueOrder,
    VenuePosition,
    VenueResult,
)
from trader_domain.venue_ports import VenueReads
from trader_domain.venue_protection import ProtectionEvidence as NativeProtection
from trader_domain.venue_protection import ProtectionForm
from trader_domain.venues import BINANCE_SEGMENTS

if TYPE_CHECKING:
    from trader.config.settings import Settings

PINNED_WORKING_TYPE: Final = WorkingType.MARK_PRICE
"""protect.working_type: a frozen mirror of the safe-box pin (si-design E12), not a setting."""
PINNED_PRICE_PROTECT: Final = False
"""protect.price_protect: a frozen mirror of the safe-box pin (si-design E12), not a setting."""
CALLBACK_RATE_MIN: Final = Decimal("0.1")
CALLBACK_RATE_MAX: Final = Decimal(10)
MAX_COVER_ATTEMPTS: Final = 99
NOT_FOUND_CODE: Final = -2013
"""Binance "Order does not exist": the only form E1 classifies as a not-found observation."""
CANCEL_GONE_CODES: Final = frozenset({-2011, -2013})
"""A cancel answered "unknown order": the target is already gone, the cancel is settled."""
_CANCEL_NEVER_RETRIED: Final = frozenset({GuardCode.WEIGHT, GuardCode.CANCEL_TERMINAL})
"""E11: a GUARD.WEIGHT or GUARD.CANCEL_TERMINAL refusal of a cancel is never retried as it."""
_BOOKS: Final = {
    RiskBook.LIVE: BookLetter.LIVE,
    RiskBook.PAPER: BookLetter.PAPER,
    RiskBook.SIMULATION: BookLetter.SIMULATION,
}
_IMMEDIATE_RETRIES: Final = 2
_NATIVE_ALGO_SELECTION_LENGTH: Final = 4
_REPLACING: Final = frozenset(
    {
        AlgoEffectKind.FALLBACK_QUANTITY_COVER,
        AlgoEffectKind.VERIFY_ENTRY_FILLS,
        AlgoEffectKind.REPLACE_PROTECTION,
    }
)
_READS: Final = frozenset(
    {
        AlgoEffectKind.QUERY_USDM_ALGO_BY_CLIENT_ID,
        AlgoEffectKind.QUERY_COINM_OPEN_ALGOS_POSITION_ALL_ORDERS,
        AlgoEffectKind.VERIFY_ALGO,
    }
)
_CANCELABLE: Final = frozenset(
    {AlgoState.SENT, AlgoState.ACKED, AlgoState.UNKNOWN, AlgoState.ACCEPTED_PENDING}
)
_ACCEPTED: Final = frozenset({AlgoState.ACKED, AlgoState.ACCEPTED_PENDING})
_TERMINAL_ORDERS: Final = frozenset(
    {OrderStatus.FILLED, OrderStatus.CANCELED, OrderStatus.EXPIRED, OrderStatus.REJECTED}
)


class ProtectionError(ValueError):
    """A composition or binding fault; never a venue outcome or a send authority."""


class LoosenPolicy(StrEnum):
    """exec.stop.loosen_policy (EX-50): REFUSE (default) or the full Risk chain decides."""

    REFUSE = "REFUSE"
    RISK_ENGINE_DECIDES = "RISK_ENGINE_DECIDES"


class TakeProfitKind(StrEnum):
    """exec.tp.kind (EXECUTION 5.1): a reduce-only LIMIT GTC or a TAKE_PROFIT_MARKET algo."""

    REDUCE_ONLY_LIMIT = "REDUCE_ONLY_LIMIT"
    TAKE_PROFIT_MARKET = "TAKE_PROFIT_MARKET"


class ProtectionStatus(StrEnum):
    """EXECUTION 9.3: VERIFIED, PENDING (inside the deadline), MISSING, UNKNOWN; then the close."""

    PENDING = "PENDING"
    VERIFIED = "VERIFIED"
    MISSING = "MISSING"
    UNKNOWN = "UNKNOWN"
    CLOSING = "CLOSING"
    FLAT = "FLAT"


class CloseRole(StrEnum):
    """Who asks for a reduce-only close: the purpose, client-id role and key slice of each."""

    EMERGENCY = "EMERGENCY"
    BACKSTOP = "BACKSTOP"
    BREACH = "BREACH"
    LIQ_REDUCE = "LIQ_REDUCE"
    KILL = "KILL"


_CLOSES: Final = {
    CloseRole.EMERGENCY: (DispatchPurpose.EMERGENCY, ClientIdRole.EMG, 0),
    CloseRole.BACKSTOP: (DispatchPurpose.EMERGENCY, ClientIdRole.BKP, 1),
    CloseRole.BREACH: (DispatchPurpose.EMERGENCY, ClientIdRole.BRC, 2),
    CloseRole.LIQ_REDUCE: (DispatchPurpose.LIQ_REDUCE, ClientIdRole.LQR, 0),
    CloseRole.KILL: (DispatchPurpose.KILL_FLATTEN, ClientIdRole.KFL, 0),
}


@dataclass(frozen=True, slots=True, kw_only=True)
class ProtectionKeys:
    """The class H keys of P5 E12 (AI reach NEVER), built from the settings by ``from_settings``.

    ``verify_deadline_ms`` protect.verify_deadline_ms (C-02: every trade's deadline is its first
    fill plus this), ``trigger_stall_ms``, ``backstop_enabled`` and ``breach_hold_s``
    protect.backstop.*, ``replace_max_gap_ms`` (the verification window of a move),
    ``loosen_policy``, ``tp_kind``, ``liq_reduce_fraction`` protect.liq.reduce_fraction,
    ``coinm_algo_poll_s`` recon.poll_s.coinm_algo, ``settle_window_ms`` exec.settle_window_ms
    (still deferred: handed in) and ``handoff_ms`` the longest a protective write may wait for
    its handoff (the engine's stored horizon starts there). Every safety close is a reduce-only
    MARKET (EXECUTION 9.2, 9.4), so exec.close.method_default and exec.close.limit_ttl_s are not
    read here: they shape a normal close only.
    """

    verify_deadline_ms: int
    trigger_stall_ms: int
    backstop_enabled: bool
    breach_hold_s: int
    replace_max_gap_ms: int
    loosen_policy: LoosenPolicy
    tp_kind: TakeProfitKind
    liq_reduce_fraction: Decimal
    coinm_algo_poll_s: int
    settle_window_ms: int
    handoff_ms: int

    def __post_init__(self) -> None:
        positive = (
            self.verify_deadline_ms,
            self.trigger_stall_ms,
            self.breach_hold_s,
            self.replace_max_gap_ms,
            self.coinm_algo_poll_s,
            self.handoff_ms,
        )
        if any(type(value) is not int or value <= 0 for value in positive):
            raise ProtectionError("PROTECTION_KEYS_REFUSED")
        if type(self.settle_window_ms) is not int or self.settle_window_ms < 0:
            raise ProtectionError("PROTECTION_KEYS_REFUSED")
        kinds = (type(self.backstop_enabled), type(self.loosen_policy), type(self.tp_kind))
        if kinds != (bool, LoosenPolicy, TakeProfitKind):
            raise ProtectionError("PROTECTION_KEYS_REFUSED")
        fraction = self.liq_reduce_fraction
        if type(fraction) is not Decimal or not fraction.is_finite() or not 0 < fraction <= 1:
            raise ProtectionError("PROTECTION_KEYS_REFUSED")

    @classmethod
    def from_settings(
        cls, settings: "Settings", *, settle_window_ms: int, handoff_ms: int
    ) -> "ProtectionKeys":
        """The registered E12 keys (PHASE_5_PROTECTION_KEYS) of one settings snapshot."""
        try:
            return cls(
                verify_deadline_ms=settings.get(PROTECT_VERIFY_DEADLINE_MS),
                trigger_stall_ms=settings.get(PROTECT_TRIGGER_STALL_MS),
                backstop_enabled=settings.get(PROTECT_BACKSTOP_ENABLED),
                breach_hold_s=settings.get(PROTECT_BACKSTOP_BREACH_HOLD_S),
                replace_max_gap_ms=settings.get(PROTECT_REPLACE_MAX_GAP_MS),
                loosen_policy=LoosenPolicy(settings.get(EXEC_STOP_LOOSEN_POLICY)),
                tp_kind=TakeProfitKind(settings.get(EXEC_TP_KIND)),
                liq_reduce_fraction=settings.get(PROTECT_LIQ_REDUCE_FRACTION),
                coinm_algo_poll_s=settings.get(RECON_POLL_S_COINM_ALGO),
                settle_window_ms=settle_window_ms,
                handoff_ms=handoff_ms,
            )
        except ValueError as error:
            raise ProtectionError("PROTECTION_KEYS_REFUSED") from error


class NativeForms(Protocol):
    """venue_protection evidence of one native protective row (Bybit, OKX, Kraken)."""

    def form(self, row: VenueAlgo) -> NativeProtection | None: ...


@dataclass(frozen=True, slots=True, kw_only=True)
class TradeBinding:
    """What the desk needs of one trade: the trade record, the entry's intent id (every
    protective row of the trade shares it), the instrument filters, the venue capabilities and
    the entry's declared envelope (RISK_REDUCING with its declared stop)."""

    trade: TradeRecord
    intent_id: str
    spec: InstrumentRiskSpec
    capabilities: VenueCapabilities
    envelope: GateEnvelope
    remainder_policy: RemainderPolicy = RemainderPolicy.CANCEL_AFTER_FIRST_FILL

    def __post_init__(self) -> None:
        if (
            type(self.trade) is not TradeRecord
            or type(self.spec) is not InstrumentRiskSpec
            or type(self.capabilities) is not VenueCapabilities
            or type(self.envelope) is not GateEnvelope
            or self.envelope.effect is not GateEffect.RISK_REDUCING
            or self.capabilities.scope != self.trade.scope
            or (self.spec.key, self.spec.family) != (self.trade.key, self.trade.family)
        ):
            raise ProtectionError("PROTECTION_BINDING_REFUSED")
        DispatchKey(self.intent_id, DispatchPurpose.PROTECT_STOP, 0, 0)


@dataclass(frozen=True, slots=True)
class CloseFlight:
    """The one whole-position close of a trade that may be in flight."""

    role: CloseRole
    attempt: int
    client_id: str
    sent_mono_ns: int


@dataclass(slots=True)
class Cover:
    """The desk's view of one trade's protection; the machines' records are authoritative."""

    binding: TradeBinding
    trade: TradeRecord
    fills: tuple[VenueFill, ...]
    deadline_mono_ns: int
    status: ProtectionStatus = ProtectionStatus.PENDING
    algo: AlgoRecord | None = None
    attempt: int = -1
    retired: tuple[AlgoRecord, ...] = ()
    extras: tuple[tuple[OrderStore, str], ...] = ()
    closes: dict[CloseRole, int] = field(default_factory=dict)
    closing: CloseFlight | None = None
    close_owed: CloseRole | None = None
    close_owed_after_ns: int = 0
    close_refused: bool = False
    cancel_attempts: dict[int, int] = field(default_factory=dict)
    cancels_owed: dict[str, OrderStore] = field(default_factory=dict)
    breach_since_mono_ns: int | None = None
    last_algo_progress_mono_ns: int | None = None
    whole_refused: bool = False
    depth: int = 0
    retry_pending: bool = False
    alarms: list[RiskCode] = field(default_factory=list)
    incidents: list[str] = field(default_factory=list)

    @property
    def long(self) -> bool:
        return self.trade.entry_side is Side.BUY


@dataclass(frozen=True, slots=True)
class MoveOutcome:
    """A move of protection: applied, or the code/reason that refused it (no cover lost)."""

    applied: bool
    code: RiskCode | None = None
    reason: str | None = None


def book_letter(book: RiskBook) -> BookLetter:
    letter = _BOOKS.get(book)
    if letter is None:
        raise ProtectionError("PROTECTION_BOOK_REFUSED")
    return letter


def system_envelope(envelope: GateEnvelope) -> GateEnvelope:
    """The envelope of a SYSTEM safety write: reducing, no authority, no declared entry."""
    return replace(
        envelope,
        origin=GateOrigin.SYSTEM,
        effect=GateEffect.RISK_REDUCING,
        authority_ref=None,
        authority_kind=None,
        worst_entry_price=None,
        target_leverage=None,
        margin_type=None,
    )


def stop_breached(*, long: bool, trigger: Decimal, mark: Decimal) -> bool:
    """The mark is at or beyond the stop's trigger on the loss side (EXECUTION 9.4 backstop)."""
    return mark <= trigger if long else mark >= trigger


def loosens(*, long: bool, current: Decimal, proposed: Decimal) -> bool:
    """EX-50: a LONG stop only rises, a SHORT stop only falls."""
    return proposed < current if long else proposed > current


def close_request(
    binding: TradeBinding,
    role: CloseRole,
    quantity: Decimal,
    *,
    long: bool,
    attempt: int,
) -> OrderRequest:
    """A reduce-only MARKET close (EXECUTION 5.1: exempt from -1008 and min notional)."""
    purpose, cid_role, slice_ = _CLOSES[role]
    trade = binding.trade
    key = DispatchKey(binding.intent_id, purpose, attempt, slice_)
    return OrderRequest(
        scope=trade.scope,
        key=trade.key,
        dispatch_key=key,
        envelope=system_envelope(binding.envelope),
        client_id=client_id(
            key, cid_role, book_letter(trade.scope.book), trade.scope.segment, attempt
        ),
        side=Side.SELL if long else Side.BUY,
        stp=StpMode.EXPIRE_MAKER,
        resp_type=RespType.RESULT,
        order_type=OrderType.MARKET,
        quantity=quantity,
        price=None,
        tif=None,
        good_till_date_ms=None,
        reduce_only=True,
    )


def take_profit_request(
    binding: TradeBinding,
    kind: TakeProfitKind,
    *,
    price: Decimal,
    quantity: Decimal,
    long: bool,
    attempt: int,
) -> OrderRequest | AlgoRequest:
    """exec.tp.kind: a reduce-only LIMIT GTC, or a reduce-only TAKE_PROFIT_MARKET algo."""
    trade = binding.trade
    key = DispatchKey(binding.intent_id, DispatchPurpose.PROTECT_TP, attempt, 0)
    cid = client_id(
        key, ClientIdRole.TKP, book_letter(trade.scope.book), trade.scope.segment, attempt
    )
    side = Side.SELL if long else Side.BUY
    if kind is TakeProfitKind.REDUCE_ONLY_LIMIT:
        return OrderRequest(
            scope=trade.scope,
            key=trade.key,
            dispatch_key=key,
            envelope=binding.envelope,
            client_id=cid,
            side=side,
            stp=StpMode.EXPIRE_MAKER,
            resp_type=RespType.ACK,
            order_type=OrderType.LIMIT,
            quantity=quantity,
            price=price,
            tif=Tif.GTC,
            good_till_date_ms=None,
            reduce_only=True,
        )
    return AlgoRequest(
        scope=trade.scope,
        key=trade.key,
        dispatch_key=key,
        envelope=binding.envelope,
        client_id=cid,
        side=side,
        stp=StpMode.EXPIRE_MAKER,
        resp_type=RespType.ACK,
        algo_type=AlgoType.TAKE_PROFIT_MARKET,
        quantity=quantity,
        trigger_price=price,
        limit_price=None,
        tif=None,
        good_till_date_ms=None,
        working_type=PINNED_WORKING_TYPE,
        reduce_only=True,
        close_position=False,
        price_protect=PINNED_PRICE_PROTECT,
        callback_rate=None,
        activation_price=None,
    )


def trailing_request(
    binding: TradeBinding,
    *,
    activation_price: Decimal,
    callback_rate: Decimal,
    quantity: Decimal,
    long: bool,
    attempt: int,
) -> AlgoRequest:
    """TRAILING_STOP_MARKET (activatePrice, callbackRate 0.1-10, reduceOnly; DOC algo page).

    Additive: it never replaces the fixed stop (EXECUTION 5.1)."""
    if (
        type(callback_rate) is not Decimal
        or not callback_rate.is_finite()
        or not CALLBACK_RATE_MIN <= callback_rate <= CALLBACK_RATE_MAX
    ):
        raise ProtectionError("PROTECTION_CALLBACK_RATE_REFUSED")
    trade = binding.trade
    key = DispatchKey(binding.intent_id, DispatchPurpose.PROTECT_TRAIL, attempt, 0)
    return AlgoRequest(
        scope=trade.scope,
        key=trade.key,
        dispatch_key=key,
        envelope=binding.envelope,
        client_id=client_id(
            key, ClientIdRole.TRL, book_letter(trade.scope.book), trade.scope.segment, attempt
        ),
        side=Side.SELL if long else Side.BUY,
        stp=StpMode.EXPIRE_MAKER,
        resp_type=RespType.ACK,
        algo_type=AlgoType.TRAILING_STOP_MARKET,
        quantity=quantity,
        trigger_price=None,
        limit_price=None,
        tif=None,
        good_till_date_ms=None,
        working_type=PINNED_WORKING_TYPE,
        reduce_only=True,
        close_position=False,
        price_protect=PINNED_PRICE_PROTECT,
        callback_rate=callback_rate,
        activation_price=activation_price,
    )


def cancel_request(
    binding: TradeBinding,
    target: str,
    store: OrderStore,
    *,
    purpose: DispatchPurpose,
    slot: int,
    attempt: int = 0,
) -> CancelRequest:
    """A cancel by our own client id only (C-23), never a bulk cancel."""
    return CancelRequest(
        scope=binding.trade.scope,
        key=binding.trade.key,
        dispatch_key=DispatchKey(binding.intent_id, purpose, attempt, slot),
        client_id=target,
        venue_order_id=None,
        store=store,
    )


def cancel_settled(report: SystemReport) -> bool | None:
    """True: the cancel is done or may be in flight (never sent again); False: it never left or
    was definitively refused and may go again under the NEXT attempt; None: a categorical guard
    refusal, never retried as the same cancel (E11: GUARD.WEIGHT, GUARD.CANCEL_TERMINAL)."""
    kind = send_class(report)
    if kind in {SendClass.ACCEPTED, SendClass.IN_FLIGHT}:
        return True
    if kind is SendClass.REFUSED:
        return None
    result = report.result
    if result is not None and result.outcome.exchange_code in CANCEL_GONE_CODES:
        # "Unknown order": the target is already gone, nothing is left to cancel.
        return True
    if (
        result is not None
        and isinstance(result.outcome, ClassifiedWriteOutcome)
        and result.outcome.guard_code in _CANCEL_NEVER_RETRIED
    ):
        return None
    return False


def _floor(value: Decimal, step: Decimal) -> Decimal:
    return (value / step).to_integral_value(rounding=ROUND_FLOOR) * step


def _retry_after_ns(report: SystemReport) -> int:
    result = report.result
    if result is None or not isinstance(result.outcome, ClassifiedWriteOutcome):
        return 0
    delay = result.outcome.retry_after_ms
    return 0 if delay is None else delay * NS_PER_MS


class ProtectionCheckpointOwner(Protocol):
    """Internal persistence act; it returns no approval or restored/healthy flag.

    The production service binds its actual native reconciliation owner. A
    simulation implementation of this port is DATA and proves no Store custody.
    """

    async def checkpoint_protection(self, desk: "ProtectionDesk", trade_id: str) -> None: ...


@runtime_checkable
class _AdjustmentCheckpointOwner(Protocol):
    """Native command lineage, before any changed cover or new venue effect."""

    async def checkpoint_adjustment(
        self,
        desk: "ProtectionDesk",
        before: TradeRecord,
        evidence: TradeCommandEvidence,
        moved: TradeRecord,
        *,
        deadline_ns: int,
    ) -> None: ...


@runtime_checkable
class _NativeReconCoverRestoreOwner(Protocol):
    def _validate_native_cover_restore(
        self, desk: "ProtectionDesk", cover: Cover, receipt: object
    ) -> None: ...


@runtime_checkable
class _NativeReconAlgoCheckpointOwner(Protocol):
    def _validate_native_algo_commit(
        self,
        desk: "ProtectionDesk",
        prepared: (
            "_NativeReconAlgoPreparation | "
            "_NativeReconAlgoGroupPreparation | "
            "_NativeReconAlgoChainPreparation"
        ),
        receipt: object,
    ) -> None: ...


@runtime_checkable
class _NativeReconPositionAbsenceOwner(Protocol):
    def _validate_native_absence_commit(
        self, desk: "ProtectionDesk", prepared: "_NativeReconAbsencePreparation", receipt: object
    ) -> None: ...


@dataclass(frozen=True, slots=True, eq=False)
class _NativeReconAbsencePreparation:
    """One real unchanged Cover lock, never an absence or COMMIT capability."""

    desk: "ProtectionDesk"
    owner: ProtectionCheckpointOwner
    task: asyncio.Task[object]
    lock: asyncio.Lock
    cover: Cover
    before_image: bytes


@dataclass(frozen=True, slots=True, eq=False)
class _NativeReconAlgoPreparation:
    """Private staged DATA; only its actual Source can authenticate a COMMIT."""

    desk: "ProtectionDesk"
    owner: ProtectionCheckpointOwner
    task: asyncio.Task[object]
    lock: asyncio.Lock
    cover: Cover
    selected: tuple[AlgoRecord, AlgoRecord, AlgoEvidence, tuple[AlgoEffect, ...]]
    before: AlgoRecord
    after: AlgoRecord
    evidence: AlgoEvidence
    effects: tuple[AlgoEffect, ...]
    before_image: bytes
    after_image: bytes
    staged: Cover
    retired_index: int | None = None

    @property
    def selections(
        self,
    ) -> tuple[tuple[AlgoRecord, AlgoRecord, AlgoEvidence, tuple[AlgoEffect, ...]], ...]:
        return (self.selected,)

    @property
    def effect_steps(
        self,
    ) -> tuple[tuple[AlgoRecord, AlgoRecord, AlgoEvidence, tuple[AlgoEffect, ...]], ...]:
        return self.selections


@dataclass(frozen=True, slots=True, eq=False)
class _NativeReconAlgoGroupPreparation:
    """All original sidecars of one real Cover, under one actual physical lock."""

    desk: "ProtectionDesk"
    owner: ProtectionCheckpointOwner
    task: asyncio.Task[object]
    lock: asyncio.Lock
    cover: Cover
    selections: tuple[tuple[AlgoRecord, AlgoRecord, AlgoEvidence, tuple[AlgoEffect, ...]], ...]
    slots: tuple[int | None, ...]
    before_image: bytes
    after_image: bytes
    staged: Cover

    @property
    def effect_steps(
        self,
    ) -> tuple[tuple[AlgoRecord, AlgoRecord, AlgoEvidence, tuple[AlgoEffect, ...]], ...]:
        return self.selections


type _NativeAlgoParentStep = tuple[AlgoRecord, AlgoRecord, AlgoEvidence, tuple[AlgoEffect, ...]]
type _NativeAlgoEngineStep = tuple[
    AlgoRecord, AlgoRecord, AlgoEngineEvidence, tuple[AlgoEffect, ...]
]
type _NativeAlgoTargetSteps = tuple[_NativeAlgoParentStep, tuple[_NativeAlgoEngineStep, ...]]


@dataclass(frozen=True, slots=True, eq=False)
class _NativeReconAlgoChainPreparation:
    """One actual Cover/lock, distinct original targets and sequential causal steps."""

    desk: "ProtectionDesk"
    owner: ProtectionCheckpointOwner
    task: asyncio.Task[object]
    lock: asyncio.Lock
    cover: Cover
    target_steps: tuple[_NativeAlgoTargetSteps, ...]
    slots: tuple[int | None, ...]
    before_image: bytes
    after_image: bytes
    staged: Cover

    @property
    def selections(self) -> tuple[_NativeAlgoParentStep, ...]:
        return tuple(parent for parent, _children in self.target_steps)

    @property
    def effect_steps(
        self,
    ) -> tuple[
        tuple[AlgoRecord, AlgoRecord, AlgoEvidence | AlgoEngineEvidence, tuple[AlgoEffect, ...]],
        ...,
    ]:
        steps: list[
            tuple[AlgoRecord, AlgoRecord, AlgoEvidence | AlgoEngineEvidence, tuple[AlgoEffect, ...]]
        ] = []
        for parent, children in self.target_steps:
            steps.append(parent)
            steps.extend(children)
        return tuple(steps)


type _NativeReconHeldCover = (
    _NativeReconAbsencePreparation
    | _NativeReconAlgoPreparation
    | _NativeReconAlgoGroupPreparation
    | _NativeReconAlgoChainPreparation
)


@runtime_checkable
class _NativeReconCloseOwner(Protocol):
    """Restrictive checks by the bound Source; this shape grants no custody."""

    def _validate_native_close_context(
        self,
        desk: "ProtectionDesk",
        parent: _NativeReconHeldCover,
        context: object,
        fills: TradeFillEvidence | None,
        evidence: TradeReconcileEvidence,
    ) -> None: ...

    def _validate_native_close_commit(
        self, desk: "ProtectionDesk", prepared: "_NativeReconClosePreparation", receipt: object
    ) -> None: ...


@dataclass(frozen=True, slots=True, eq=False)
class _NativeReconClosePreparation:
    """Original trade reductions over one already-owned Cover, never flat authority."""

    desk: "ProtectionDesk"
    owner: ProtectionCheckpointOwner
    task: asyncio.Task[object]
    lock: asyncio.Lock
    cover: Cover
    parent: _NativeReconHeldCover
    context: object
    before: TradeRecord
    after: TradeRecord
    fills: TradeFillEvidence | None
    evidence: TradeReconcileEvidence
    effects: tuple[TradeEffectKind, ...]
    before_image: bytes
    parent_after_image: bytes
    after_image: bytes
    staged: Cover


def _native_recon_cover_image(cover: Cover) -> bytes:
    """Complete canonical DATA only, never an adoption or publication capability."""
    return canonical_bytes(loads_strict(TypeAdapter(Cover).dump_json(cover, warnings="error")))


class ProtectionDesk:
    """Protection of every own trade: place, verify, escalate, move and close (EXECUTION 9)."""

    def __init__(
        self,
        *,
        clock: Clock,
        writer: SystemWriter,
        reads: VenueReads,
        keys: ProtectionKeys,
        forms: NativeForms | None = None,
    ) -> None:
        if type(keys) is not ProtectionKeys:
            raise ProtectionError("PROTECTION_KEYS_REFUSED")
        self._clock = clock
        self._writer = writer
        self._reads = reads
        self._keys = keys
        self._forms = forms
        self._covers: dict[str, Cover] = {}
        self._locks: dict[str, asyncio.Lock] = {}
        self._checkpoint_owner: ProtectionCheckpointOwner | None = None
        self._checkpoint_failed = False
        self._native_recon_prepared: dict[
            str,
            _NativeReconAlgoPreparation
            | _NativeReconAlgoGroupPreparation
            | _NativeReconAlgoChainPreparation
            | _NativeReconAbsencePreparation,
        ] = {}
        self._native_recon_closes: dict[str, _NativeReconClosePreparation] = {}

    def _native_close_parent(self, parent: _NativeReconHeldCover) -> Cover:
        """Check the original registered preparation without acquiring another lock."""
        if type(parent) is _NativeReconAbsencePreparation:
            self._check_native_recon_absence(parent)
            return parent.cover
        if type(parent) is _NativeReconAlgoPreparation:
            self._check_native_recon_algo(parent)
        elif type(parent) is _NativeReconAlgoGroupPreparation:
            self._check_native_recon_algo_group(parent)
        elif type(parent) is _NativeReconAlgoChainPreparation:
            self._check_native_recon_algo_chain(parent)
        else:
            raise ProtectionError("PROTECTION_NATIVE_CLOSE_HELD_COVER_REQUIRED")
        return parent.staged

    def _prepare_native_recon_close(
        self,
        held: _NativeReconHeldCover,
        context: object,
        fills: TradeFillEvidence | None,
        evidence: TradeReconcileEvidence,
    ) -> _NativeReconClosePreparation:
        """Stage the original FSM on a real explicit-flat read, with no I/O or send.

        The Source owns the selected QUERY/fill provenance and the complete
        sorted Cover-lock union. An absent row never becomes a reported zero.
        The original parent remains registered until one final retirement.
        """
        base = self._native_close_parent(held)
        identity = held.cover.trade.trade_id
        owner = held.owner
        if (
            owner is not self._checkpoint_owner
            or not isinstance(owner, _NativeReconCloseOwner)
            or identity in self._native_recon_closes
            or self._checkpoint_failed
            or (fills is not None and type(fills) is not TradeFillEvidence)
            or type(evidence) is not TradeReconcileEvidence
        ):
            raise ProtectionError("PROTECTION_NATIVE_CLOSE_CONTEXT_REQUIRED")
        owner._validate_native_close_context(self, held, context, fills, evidence)  # noqa: SLF001 -- The bound Source authenticates its issued capture, never a shape or caller flag.
        before = base.trade
        moved, fill_effects = (before, ()) if fills is None else trade_step(before, fills)
        # Preserve the original _join's ledger-to-this-trade binding. The
        # reducer alone does not authenticate a caller's ledger_quantity.
        if evidence.protection.ledger_quantity != _signed(moved.open_quantity, long=base.long):
            raise ProtectionError("PROTECTION_NATIVE_CLOSE_LEDGER_CHANGED")
        after, close_effects = trade_step(moved, evidence)
        if (
            after.state is not TradeState.CLOSED
            or TradeEffectKind.TRADE_COMPLETED not in close_effects
        ):
            raise ProtectionError("PROTECTION_NATIVE_CLOSE_NOT_VERIFIED")
        staged = replace(
            base,
            trade=after,
            fills=base.fills
            if fills is None
            else _merge(base.fills, tuple(f for f in fills.fills if f.side is before.entry_side)),
            status=ProtectionStatus.FLAT,
            closing=None,
            close_owed=None,
            closes=dict(base.closes),
            cancel_attempts=dict(base.cancel_attempts),
            cancels_owed=dict(base.cancels_owed),
            alarms=list(base.alarms),
            incidents=list(base.incidents),
        )
        prepared = _NativeReconClosePreparation(
            self,
            owner,
            held.task,
            held.lock,
            held.cover,
            held,
            context,
            before,
            after,
            fills,
            evidence,
            fill_effects + close_effects,
            held.before_image,
            _native_recon_cover_image(base),
            _native_recon_cover_image(staged),
            staged,
        )
        # A rejected preparation never replaces or releases the original parent.
        self._native_close_parent(held)
        self._native_recon_closes[identity] = prepared
        return prepared

    def _native_close_owned(self, prepared: _NativeReconClosePreparation) -> None:
        """The issued wrapper and original physical owner remain inseparable."""
        if type(prepared) is not _NativeReconClosePreparation:
            raise ProtectionError("PROTECTION_NATIVE_CLOSE_PREPARATION_CHANGED")
        identity = prepared.cover.trade.trade_id
        parent = prepared.parent
        if (
            type(parent)
            not in {
                _NativeReconAbsencePreparation,
                _NativeReconAlgoPreparation,
                _NativeReconAlgoGroupPreparation,
                _NativeReconAlgoChainPreparation,
            }
            or prepared.desk is not self
            or prepared.owner is not self._checkpoint_owner
            or prepared.task is not asyncio.current_task()
            or self._native_recon_closes.get(identity) is not prepared
            or self._native_recon_prepared.get(identity) is not parent
            or self._covers.get(identity) is not prepared.cover
            or self._locks.get(identity) is not prepared.lock
            or not prepared.lock.locked()
            or parent.desk is not self
            or parent.owner is not prepared.owner
            or parent.task is not prepared.task
            or parent.lock is not prepared.lock
            or parent.cover is not prepared.cover
            or parent.before_image != prepared.before_image
            or prepared.staged.trade is not prepared.after
            or _native_recon_cover_image(prepared.staged) != prepared.after_image
        ):
            raise ProtectionError("PROTECTION_NATIVE_CLOSE_PREPARATION_CHANGED")
        if type(parent) is _NativeReconAbsencePreparation:
            if prepared.parent_after_image != parent.before_image:
                raise ProtectionError("PROTECTION_NATIVE_CLOSE_PARENT_CHANGED")
        else:
            if not isinstance(
                parent,
                (
                    _NativeReconAlgoPreparation,
                    _NativeReconAlgoGroupPreparation,
                    _NativeReconAlgoChainPreparation,
                ),
            ):
                raise ProtectionError("PROTECTION_NATIVE_CLOSE_HELD_COVER_REQUIRED")
            if (
                parent.after_image != prepared.parent_after_image
                or _native_recon_cover_image(parent.staged) != prepared.parent_after_image
                or parent.staged.trade is not prepared.before
            ):
                raise ProtectionError("PROTECTION_NATIVE_CLOSE_PARENT_CHANGED")

    def _check_native_recon_close(self, prepared: _NativeReconClosePreparation) -> None:
        """Complete unchanged predecessor check before physical work or installation."""
        self._native_close_owned(prepared)
        base = self._native_close_parent(prepared.parent)
        if (
            base.trade is not prepared.before
            or _native_recon_cover_image(base) != prepared.parent_after_image
        ):
            raise ProtectionError("PROTECTION_NATIVE_CLOSE_PARENT_CHANGED")

    def _install_native_recon_close(
        self, prepared: _NativeReconClosePreparation, receipt: object
    ) -> None:
        """Install composed final B once; keep the real lock until retirement.

        Source validates both the original ALGO checkpoint A (when present) and
        the distinct original trade-close B in the same actual FULL marker.
        No parent installer, retirement or venue effect is invoked here.
        """
        self._check_native_recon_close(prepared)
        owner = prepared.owner
        if not isinstance(owner, _NativeReconCloseOwner):
            raise ProtectionError("PROTECTION_NATIVE_CLOSE_COMMIT_OWNER_REQUIRED")
        owner._validate_native_close_commit(self, prepared, receipt)  # noqa: SLF001 -- Actual Source verifies A and B under the same physical FULL receipt.
        self._check_native_recon_close(prepared)
        cover, staged = prepared.cover, prepared.staged
        cover.algo = staged.algo
        cover.retired = staged.retired
        cover.trade = staged.trade
        cover.fills = staged.fills
        cover.status = staged.status
        cover.closing = staged.closing
        cover.close_owed = staged.close_owed

    def _abort_native_recon_close(self, prepared: _NativeReconClosePreparation) -> None:
        """Retire only the same original pre-FULL parent, exactly once."""
        self._check_native_recon_close(prepared)
        parent = prepared.parent
        if type(parent) is _NativeReconAbsencePreparation:
            self._abort_native_recon_absence(parent)
        elif type(parent) is _NativeReconAlgoPreparation:
            self._abort_native_recon_algo(parent)
        elif type(parent) is _NativeReconAlgoGroupPreparation:
            self._abort_native_recon_algo_group(parent)
        elif type(parent) is _NativeReconAlgoChainPreparation:
            self._abort_native_recon_algo_chain(parent)
        else:
            raise ProtectionError("PROTECTION_NATIVE_CLOSE_HELD_COVER_REQUIRED")
        del self._native_recon_closes[prepared.cover.trade.trade_id]

    def _retire_native_recon_close(
        self, prepared: _NativeReconClosePreparation, receipt: object
    ) -> None:
        """Physical Source proof, not observer permission, retires the one lock.

        A partial or foreign RAM successor stays held. A neutral parent is only
        lock DATA: its absence-COMMIT validator is deliberately never invoked.
        """
        self._native_close_owned(prepared)
        owner = prepared.owner
        if not isinstance(owner, _NativeReconCloseOwner):
            raise ProtectionError("PROTECTION_NATIVE_CLOSE_COMMIT_OWNER_REQUIRED")
        owner._validate_native_close_commit(self, prepared, receipt)  # noqa: SLF001 -- Original physical proof remains required after observer withdrawal.
        self._native_close_owned(prepared)
        if _native_recon_cover_image(prepared.cover) != prepared.after_image:
            raise ProtectionError("PROTECTION_NATIVE_CLOSE_RETIREMENT_IMAGE_CHANGED")
        identity = prepared.cover.trade.trade_id
        del self._native_recon_prepared[identity]
        del self._native_recon_closes[identity]
        prepared.lock.release()

    async def _prepare_native_recon_absence(
        self, owner: ProtectionCheckpointOwner, cover: Cover
    ) -> _NativeReconAbsencePreparation:
        """Hold the actual complete Cover through Source's physical FULL task.

        Source validates the genuine read and closed native obligations. This
        method retains only the same original lock/image and creates no effect.
        """
        task = asyncio.current_task()
        identity = cover.trade.trade_id
        if (
            task is None
            or owner is not self._checkpoint_owner
            or not isinstance(owner, _NativeReconPositionAbsenceOwner)
            or self._covers.get(identity) is not cover
            or identity in self._native_recon_prepared
            or self._checkpoint_failed
        ):
            raise ProtectionError("PROTECTION_NATIVE_ABSENCE_PREPARE_OWNER_REQUIRED")
        lock = self._lock(identity)
        await lock.acquire()
        prepared_issued = False
        try:
            if (
                owner is not self._checkpoint_owner
                or self._covers.get(identity) is not cover
                or identity in self._native_recon_prepared
                or self._checkpoint_failed
            ):
                raise ProtectionError("PROTECTION_NATIVE_ABSENCE_PREPARE_CHANGED")  # noqa: TRY301 -- Retire the actual acquired lock on failed preparation.
            prepared = _NativeReconAbsencePreparation(
                self, owner, task, lock, cover, _native_recon_cover_image(cover)
            )
            self._native_recon_prepared[identity] = prepared
            prepared_issued = True
        finally:
            if not prepared_issued:
                lock.release()
        return prepared

    def _check_native_recon_absence(self, prepared: _NativeReconAbsencePreparation) -> None:
        if type(prepared) is not _NativeReconAbsencePreparation:
            raise ProtectionError("PROTECTION_NATIVE_ABSENCE_PREPARATION_CHANGED")
        identity = prepared.cover.trade.trade_id
        if (
            prepared.desk is not self
            or prepared.owner is not self._checkpoint_owner
            or prepared.task is not asyncio.current_task()
            or self._native_recon_prepared.get(identity) is not prepared
            or self._covers.get(identity) is not prepared.cover
            or self._locks.get(identity) is not prepared.lock
            or not prepared.lock.locked()
            or _native_recon_cover_image(prepared.cover) != prepared.before_image
        ):
            raise ProtectionError("PROTECTION_NATIVE_ABSENCE_PREPARATION_CHANGED")

    def _abort_native_recon_absence(self, prepared: _NativeReconAbsencePreparation) -> None:
        """Original completion task releases only its uncommitted preparation."""
        self._check_native_recon_absence(prepared)
        del self._native_recon_prepared[prepared.cover.trade.trade_id]
        prepared.lock.release()

    def _retire_native_recon_absence(
        self, prepared: _NativeReconAbsencePreparation, receipt: object
    ) -> None:
        """Only the genuine Source authenticates actual post-COMMIT retirement."""
        if (
            type(prepared) is not _NativeReconAbsencePreparation
            or prepared.desk is not self
            or prepared.owner is not self._checkpoint_owner
            or prepared.task is not asyncio.current_task()
            or self._native_recon_prepared.get(prepared.cover.trade.trade_id) is not prepared
            or self._covers.get(prepared.cover.trade.trade_id) is not prepared.cover
            or self._locks.get(prepared.cover.trade.trade_id) is not prepared.lock
            or not prepared.lock.locked()
        ):
            raise ProtectionError("PROTECTION_NATIVE_ABSENCE_RETIREMENT_OWNER_REQUIRED")
        owner = prepared.owner
        if not isinstance(owner, _NativeReconPositionAbsenceOwner):
            raise ProtectionError("PROTECTION_NATIVE_ABSENCE_COMMIT_OWNER_REQUIRED")
        owner._validate_native_absence_commit(self, prepared, receipt)  # noqa: SLF001 -- Actual Source owns the same FULL/physical completion receipt.
        del self._native_recon_prepared[prepared.cover.trade.trade_id]
        prepared.lock.release()

    def _restore_native_recon_cover(
        self, owner: ProtectionCheckpointOwner, cover: Cover, receipt: object
    ) -> None:
        """Install only under the actual Source's issued census and held trade lock.

        No read, checkpoint, dispatch, timing renewal or readiness grant occurs
        here. The Source validates the complete batch before its first install.
        """
        identity = cover.trade.trade_id
        lock = self._locks.get(identity)
        if (
            owner is not self._checkpoint_owner
            or not isinstance(owner, _NativeReconCoverRestoreOwner)
            or self._checkpoint_failed
            or identity in self._covers
            or lock is None
            or not lock.locked()
        ):
            raise ProtectionError("PROTECTION_NATIVE_RESTORE_OWNER_REQUIRED")
        owner._validate_native_cover_restore(self, cover, receipt)  # noqa: SLF001 -- Actual bound Source authenticates its own issued census, not caller DATA.
        self._covers[identity] = cover

    async def _prepare_native_recon_algo(
        self,
        owner: ProtectionCheckpointOwner,
        cover: Cover,
        selected: tuple[AlgoRecord, AlgoRecord, AlgoEvidence, tuple[AlgoEffect, ...]],
    ) -> _NativeReconAlgoPreparation:
        """Stage one original reducer result while its physical task owns the lock.

        The Source acquires trades in sorted scope/identity order. No reducer,
        live effect or cover mutation occurs here. The actual same task must
        retain this lock until real completion, independently of its observer.
        """
        if type(selected) is not tuple or len(selected) != _NATIVE_ALGO_SELECTION_LENGTH:
            raise ProtectionError("PROTECTION_NATIVE_ALGO_SELECTION_REQUIRED")
        before, after, evidence, effects = selected
        task = asyncio.current_task()
        identity = cover.trade.trade_id
        if (
            task is None
            or owner is not self._checkpoint_owner
            or self._covers.get(identity) is not cover
            or identity in self._native_recon_prepared
            or self._checkpoint_failed
        ):
            raise ProtectionError("PROTECTION_NATIVE_ALGO_PREPARE_OWNER_REQUIRED")
        lock = self._lock(identity)
        await lock.acquire()
        prepared_issued = False
        try:
            retired_index = self._native_recon_algo_slot(cover, before)
            if (
                owner is not self._checkpoint_owner
                or self._covers.get(identity) is not cover
                or identity in self._native_recon_prepared
                or type(before) is not AlgoRecord
                or type(after) is not AlgoRecord
                or type(evidence) is not AlgoEvidence
                or type(effects) is not tuple
                or any(type(effect) is not AlgoEffect for effect in effects)
                or (before.scope, before.key, before.family, before.client_id)
                != (after.scope, after.key, after.family, after.client_id)
                or (evidence.scope, evidence.key, evidence.family, evidence.client_id)
                != (before.scope, before.key, before.family, before.client_id)
            ):
                raise ProtectionError("PROTECTION_NATIVE_ALGO_PREPARE_CHANGED")  # noqa: TRY301 -- Always release this actual acquired lock on preparation failure.
            # Copy every mutable DATA collection, keeping the original actor,
            # binding, trade and timing. Existing original algorithms stay put.
            staged = replace(
                cover,
                algo=after if retired_index is None else cover.algo,
                retired=(
                    cover.retired
                    if retired_index is None
                    else tuple(
                        after if index == retired_index else record
                        for index, record in enumerate(cover.retired)
                    )
                ),
                closes=dict(cover.closes),
                cancel_attempts=dict(cover.cancel_attempts),
                cancels_owed=dict(cover.cancels_owed),
                alarms=list(cover.alarms),
                incidents=list(cover.incidents),
            )
            prepared = _NativeReconAlgoPreparation(
                self,
                owner,
                task,
                lock,
                cover,
                selected,
                before,
                after,
                evidence,
                effects,
                _native_recon_cover_image(cover),
                _native_recon_cover_image(staged),
                staged,
                retired_index,
            )
            self._native_recon_prepared[identity] = prepared
            prepared_issued = True
        finally:
            if not prepared_issued:
                lock.release()
        return prepared

    def _native_recon_algo_slot(self, cover: Cover, before: AlgoRecord) -> int | None:
        """Find one original complete record, with no donated positional authority."""
        if type(before) is not AlgoRecord:
            raise ProtectionError("PROTECTION_NATIVE_ALGO_PREPARE_CHANGED")
        identity = before.scope, before.key, before.family, before.client_id
        slots: list[tuple[int | None, AlgoRecord]] = [
            (index, record)
            for index, record in enumerate(cover.retired)
            if (record.scope, record.key, record.family, record.client_id) == identity
        ]
        current = cover.algo
        if (
            current is not None
            and (current.scope, current.key, current.family, current.client_id) == identity
        ):
            slots.append((None, current))
        if len(slots) != 1 or slots[0][1] != before:
            raise ProtectionError("PROTECTION_NATIVE_ALGO_ORIGINAL_SLOT_REQUIRED")
        return slots[0][0]

    async def _prepare_native_recon_algo_group(
        self,
        owner: ProtectionCheckpointOwner,
        cover: Cover,
        selections: tuple[tuple[AlgoRecord, AlgoRecord, AlgoEvidence, tuple[AlgoEffect, ...]], ...],
    ) -> _NativeReconAlgoGroupPreparation:
        task = asyncio.current_task()
        identity = cover.trade.trade_id
        if (
            task is None
            or type(selections) is not tuple
            or len(selections) <= 1
            or owner is not self._checkpoint_owner
            or self._covers.get(identity) is not cover
            or identity in self._native_recon_prepared
            or self._checkpoint_failed
        ):
            raise ProtectionError("PROTECTION_NATIVE_ALGO_GROUP_OWNER_REQUIRED")
        lock = self._lock(identity)
        await lock.acquire()
        prepared_issued = False
        try:
            if (
                owner is not self._checkpoint_owner
                or self._covers.get(identity) is not cover
                or identity in self._native_recon_prepared
            ):
                raise ProtectionError("PROTECTION_NATIVE_ALGO_GROUP_OWNER_CHANGED")  # noqa: TRY301 -- Retire only this actual acquired lock on every preparation failure.
            staged = replace(
                cover,
                closes=dict(cover.closes),
                cancel_attempts=dict(cover.cancel_attempts),
                cancels_owed=dict(cover.cancels_owed),
                alarms=list(cover.alarms),
                incidents=list(cover.incidents),
            )
            slots: list[int | None] = []
            for selected in selections:
                if type(selected) is not tuple or len(selected) != _NATIVE_ALGO_SELECTION_LENGTH:
                    raise ProtectionError("PROTECTION_NATIVE_ALGO_SELECTION_REQUIRED")  # noqa: TRY301 -- Complete validation precedes any original Cover mutation.
                before, after, evidence, effects = selected
                slot = self._native_recon_algo_slot(cover, before)
                if (
                    slot in slots
                    or type(after) is not AlgoRecord
                    or type(evidence) is not AlgoEvidence
                    or type(effects) is not tuple
                    or any(type(effect) is not AlgoEffect for effect in effects)
                    or (before.scope, before.key, before.family, before.client_id)
                    != (after.scope, after.key, after.family, after.client_id)
                    or (evidence.scope, evidence.key, evidence.family, evidence.client_id)
                    != (before.scope, before.key, before.family, before.client_id)
                ):
                    raise ProtectionError("PROTECTION_NATIVE_ALGO_GROUP_SELECTION_CHANGED")  # noqa: TRY301 -- Repeated slots or changed original bindings cannot choose one tuple.
                slots.append(slot)
                if slot is None:
                    staged.algo = after
                else:
                    staged.retired = tuple(
                        after if index == slot else record
                        for index, record in enumerate(staged.retired)
                    )
            prepared = _NativeReconAlgoGroupPreparation(
                self,
                owner,
                task,
                lock,
                cover,
                selections,
                tuple(slots),
                _native_recon_cover_image(cover),
                _native_recon_cover_image(staged),
                staged,
            )
            self._native_recon_prepared[identity] = prepared
            prepared_issued = True
        finally:
            if not prepared_issued:
                lock.release()
        return prepared

    def _check_native_recon_algo_group(self, prepared: _NativeReconAlgoGroupPreparation) -> None:
        if type(prepared) is not _NativeReconAlgoGroupPreparation:
            raise ProtectionError("PROTECTION_NATIVE_ALGO_GROUP_CHANGED")
        identity = prepared.cover.trade.trade_id
        if (
            prepared.desk is not self
            or prepared.owner is not self._checkpoint_owner
            or prepared.task is not asyncio.current_task()
            or self._native_recon_prepared.get(identity) is not prepared
            or self._covers.get(identity) is not prepared.cover
            or self._locks.get(identity) is not prepared.lock
            or not prepared.lock.locked()
            or _native_recon_cover_image(prepared.cover) != prepared.before_image
            or _native_recon_cover_image(prepared.staged) != prepared.after_image
            or len(prepared.slots) != len(prepared.selections)
            or len(set(prepared.slots)) != len(prepared.slots)
        ):
            raise ProtectionError("PROTECTION_NATIVE_ALGO_GROUP_CHANGED")
        for slot, selected in zip(prepared.slots, prepared.selections, strict=True):
            if (
                slot is not None
                and (type(slot) is not int or not 0 <= slot < len(prepared.cover.retired))
            ) or self._native_recon_algo_slot(prepared.cover, selected[0]) != slot:
                raise ProtectionError("PROTECTION_NATIVE_ALGO_GROUP_SLOT_CHANGED")

    def _abort_native_recon_algo_group(self, prepared: _NativeReconAlgoGroupPreparation) -> None:
        self._check_native_recon_algo_group(prepared)
        del self._native_recon_prepared[prepared.cover.trade.trade_id]
        prepared.lock.release()

    def _install_native_recon_algo_group(
        self, prepared: _NativeReconAlgoGroupPreparation, receipt: object
    ) -> None:
        """Install one complete grouped successor after the original physical COMMIT."""
        self._check_native_recon_algo_group(prepared)
        owner = prepared.owner
        if not isinstance(owner, _NativeReconAlgoCheckpointOwner):
            raise ProtectionError("PROTECTION_NATIVE_ALGO_COMMIT_OWNER_REQUIRED")
        owner._validate_native_algo_commit(self, prepared, receipt)  # noqa: SLF001 -- Original bound Source receipt, never a group/index-shaped caller claim.
        self._check_native_recon_algo_group(prepared)
        prepared.cover.algo = prepared.staged.algo
        prepared.cover.retired = prepared.staged.retired

    def _retire_native_recon_algo_group(
        self, prepared: _NativeReconAlgoGroupPreparation, receipt: object
    ) -> None:
        if (
            type(prepared) is not _NativeReconAlgoGroupPreparation
            or prepared.desk is not self
            or prepared.task is not asyncio.current_task()
            or prepared.owner is not self._checkpoint_owner
            or self._native_recon_prepared.get(prepared.cover.trade.trade_id) is not prepared
            or self._covers.get(prepared.cover.trade.trade_id) is not prepared.cover
            or self._locks.get(prepared.cover.trade.trade_id) is not prepared.lock
            or not prepared.lock.locked()
        ):
            raise ProtectionError("PROTECTION_NATIVE_ALGO_GROUP_RETIREMENT_REQUIRED")
        owner = prepared.owner
        if not isinstance(owner, _NativeReconAlgoCheckpointOwner):
            raise ProtectionError("PROTECTION_NATIVE_ALGO_COMMIT_OWNER_REQUIRED")
        owner._validate_native_algo_commit(self, prepared, receipt)  # noqa: SLF001 -- Same actual physical task authenticates retirement independently of its observer.
        del self._native_recon_prepared[prepared.cover.trade.trade_id]
        prepared.lock.release()

    async def _prepare_native_recon_algo_chain(
        self,
        owner: ProtectionCheckpointOwner,
        cover: Cover,
        target_steps: tuple[_NativeAlgoTargetSteps, ...],
    ) -> _NativeReconAlgoChainPreparation:
        task = asyncio.current_task()
        identity = cover.trade.trade_id
        if (
            task is None
            or type(target_steps) is not tuple
            or not target_steps
            or not any(children for _parent, children in target_steps)
            or owner is not self._checkpoint_owner
            or self._covers.get(identity) is not cover
            or identity in self._native_recon_prepared
            or self._checkpoint_failed
        ):
            raise ProtectionError("PROTECTION_NATIVE_CHAIN_OWNER_REQUIRED")
        lock = self._lock(identity)
        await lock.acquire()
        prepared_issued = False
        try:
            if owner is not self._checkpoint_owner or self._covers.get(identity) is not cover:
                raise ProtectionError("PROTECTION_NATIVE_CHAIN_OWNER_CHANGED")  # noqa: TRY301 -- The original task retires this acquired lock on every failed stage.
            staged = replace(
                cover,
                closes=dict(cover.closes),
                cancel_attempts=dict(cover.cancel_attempts),
                cancels_owed=dict(cover.cancels_owed),
                alarms=list(cover.alarms),
                incidents=list(cover.incidents),
            )
            slots: list[int | None] = []
            for parent, children in target_steps:
                slot = self._native_recon_algo_slot(cover, parent[0])
                if slot in slots or type(children) is not tuple:
                    raise ProtectionError("PROTECTION_NATIVE_CHAIN_TARGET_CHANGED")  # noqa: TRY301 -- Same-target sequential steps are not duplicate original targets.
                slots.append(slot)
                current = parent[0]
                steps: tuple[
                    tuple[
                        AlgoRecord,
                        AlgoRecord,
                        AlgoEvidence | AlgoEngineEvidence,
                        tuple[AlgoEffect, ...],
                    ],
                    ...,
                ] = (parent, *children)
                for index, selected in enumerate(steps):
                    before, after, evidence, effects = selected
                    if (
                        before is not current
                        or type(after) is not AlgoRecord
                        or (index == 0 and type(evidence) is not AlgoEvidence)
                        or (index > 0 and type(evidence) is not AlgoEngineEvidence)
                        or type(effects) is not tuple
                        or any(type(effect) is not AlgoEffect for effect in effects)
                        or (before.scope, before.key, before.family, before.client_id)
                        != (after.scope, after.key, after.family, after.client_id)
                        or (evidence.scope, evidence.key, evidence.family, evidence.client_id)
                        != (before.scope, before.key, before.family, before.client_id)
                    ):
                        raise ProtectionError("PROTECTION_NATIVE_CHAIN_AFTER_PARENT_CHANGED")  # noqa: TRY301 -- Never recompute or choose a child from a copied/different predecessor.
                    current = after
                if slot is None:
                    staged.algo = current
                else:
                    staged.retired = tuple(
                        current if index == slot else record
                        for index, record in enumerate(staged.retired)
                    )
            prepared = _NativeReconAlgoChainPreparation(
                self,
                owner,
                task,
                lock,
                cover,
                target_steps,
                tuple(slots),
                _native_recon_cover_image(cover),
                _native_recon_cover_image(staged),
                staged,
            )
            self._native_recon_prepared[identity] = prepared
            prepared_issued = True
        finally:
            if not prepared_issued:
                lock.release()
        return prepared

    def _check_native_recon_algo_chain(self, prepared: _NativeReconAlgoChainPreparation) -> None:
        if type(prepared) is not _NativeReconAlgoChainPreparation:
            raise ProtectionError("PROTECTION_NATIVE_CHAIN_CHANGED")
        identity = prepared.cover.trade.trade_id
        if (
            prepared.desk is not self
            or prepared.owner is not self._checkpoint_owner
            or prepared.task is not asyncio.current_task()
            or self._native_recon_prepared.get(identity) is not prepared
            or self._covers.get(identity) is not prepared.cover
            or self._locks.get(identity) is not prepared.lock
            or not prepared.lock.locked()
            or _native_recon_cover_image(prepared.cover) != prepared.before_image
            or _native_recon_cover_image(prepared.staged) != prepared.after_image
            or len(prepared.slots) != len(prepared.target_steps)
            or len(set(prepared.slots)) != len(prepared.slots)
        ):
            raise ProtectionError("PROTECTION_NATIVE_CHAIN_CHANGED")
        for slot, (parent, children) in zip(prepared.slots, prepared.target_steps, strict=True):
            if (
                slot is not None
                and (type(slot) is not int or not 0 <= slot < len(prepared.cover.retired))
            ) or self._native_recon_algo_slot(prepared.cover, parent[0]) != slot:
                raise ProtectionError("PROTECTION_NATIVE_CHAIN_SLOT_CHANGED")
            current = parent[1]
            for child in children:
                if child[0] is not current:
                    raise ProtectionError("PROTECTION_NATIVE_CHAIN_AFTER_PARENT_CHANGED")
                current = child[1]

    def _abort_native_recon_algo_chain(self, prepared: _NativeReconAlgoChainPreparation) -> None:
        self._check_native_recon_algo_chain(prepared)
        del self._native_recon_prepared[prepared.cover.trade.trade_id]
        prepared.lock.release()

    def _install_native_recon_algo_chain(
        self, prepared: _NativeReconAlgoChainPreparation, receipt: object
    ) -> None:
        self._check_native_recon_algo_chain(prepared)
        owner = prepared.owner
        if not isinstance(owner, _NativeReconAlgoCheckpointOwner):
            raise ProtectionError("PROTECTION_NATIVE_ALGO_COMMIT_OWNER_REQUIRED")
        owner._validate_native_algo_commit(self, prepared, receipt)  # noqa: SLF001 -- Actual bound Source authenticates its real committed chain and read origin.
        self._check_native_recon_algo_chain(prepared)
        prepared.cover.algo = prepared.staged.algo
        prepared.cover.retired = prepared.staged.retired

    def _retire_native_recon_algo_chain(
        self, prepared: _NativeReconAlgoChainPreparation, receipt: object
    ) -> None:
        if (
            type(prepared) is not _NativeReconAlgoChainPreparation
            or prepared.desk is not self
            or prepared.task is not asyncio.current_task()
            or prepared.owner is not self._checkpoint_owner
            or self._native_recon_prepared.get(prepared.cover.trade.trade_id) is not prepared
            or self._covers.get(prepared.cover.trade.trade_id) is not prepared.cover
            or self._locks.get(prepared.cover.trade.trade_id) is not prepared.lock
            or not prepared.lock.locked()
        ):
            raise ProtectionError("PROTECTION_NATIVE_CHAIN_RETIREMENT_REQUIRED")
        owner = prepared.owner
        if not isinstance(owner, _NativeReconAlgoCheckpointOwner):
            raise ProtectionError("PROTECTION_NATIVE_ALGO_COMMIT_OWNER_REQUIRED")
        owner._validate_native_algo_commit(self, prepared, receipt)  # noqa: SLF001 -- PostCOMMIT original physical task retires resources even when observation ended.
        del self._native_recon_prepared[prepared.cover.trade.trade_id]
        prepared.lock.release()

    def _check_native_recon_algo(self, prepared: _NativeReconAlgoPreparation) -> None:
        if type(prepared) is not _NativeReconAlgoPreparation:
            raise ProtectionError("PROTECTION_NATIVE_ALGO_PREPARATION_CHANGED")
        identity = prepared.cover.trade.trade_id
        if (
            prepared.desk is not self
            or prepared.owner is not self._checkpoint_owner
            or prepared.task is not asyncio.current_task()
            or self._native_recon_prepared.get(identity) is not prepared
            or self._covers.get(identity) is not prepared.cover
            or self._locks.get(identity) is not prepared.lock
            or not prepared.lock.locked()
            or _native_recon_cover_image(prepared.cover) != prepared.before_image
            or _native_recon_cover_image(prepared.staged) != prepared.after_image
            or (
                prepared.retired_index is not None
                and (
                    type(prepared.retired_index) is not int
                    or not 0 <= prepared.retired_index < len(prepared.cover.retired)
                )
            )
            or self._native_recon_algo_slot(prepared.cover, prepared.before)
            != prepared.retired_index
        ):
            raise ProtectionError("PROTECTION_NATIVE_ALGO_PREPARATION_CHANGED")

    def _abort_native_recon_algo(self, prepared: _NativeReconAlgoPreparation) -> None:
        """Only the original physical task can retire its pre-COMMIT preparation."""
        self._check_native_recon_algo(prepared)
        del self._native_recon_prepared[prepared.cover.trade.trade_id]
        prepared.lock.release()

    def _install_native_recon_algo(
        self, prepared: _NativeReconAlgoPreparation, receipt: object
    ) -> None:
        """Require the bound Source's actual post-COMMIT receipt before installation.

        This does not dispatch any effect or release the owned lock. Pending
        effects and physical retirement remain the Source completion task's debt.
        """
        self._check_native_recon_algo(prepared)
        owner = prepared.owner
        if not isinstance(owner, _NativeReconAlgoCheckpointOwner):
            raise ProtectionError("PROTECTION_NATIVE_ALGO_COMMIT_OWNER_REQUIRED")
        owner._validate_native_algo_commit(self, prepared, receipt)  # noqa: SLF001 -- The actual bound native Source must authenticate its own physical COMMIT.
        self._check_native_recon_algo(prepared)
        if prepared.retired_index is None:
            prepared.cover.algo = prepared.after
        else:
            prepared.cover.retired = tuple(
                prepared.after if index == prepared.retired_index else record
                for index, record in enumerate(prepared.cover.retired)
            )

    def _retire_native_recon_algo(
        self, prepared: _NativeReconAlgoPreparation, receipt: object
    ) -> None:
        """Release only after the real physical owner authenticates completion.

        Current data may already be the installed successor. A failure remains
        held at Source; it cannot strand an otherwise retired physical lock.
        """
        if (
            type(prepared) is not _NativeReconAlgoPreparation
            or prepared.desk is not self
            or prepared.task is not asyncio.current_task()
            or prepared.owner is not self._checkpoint_owner
            or self._native_recon_prepared.get(prepared.cover.trade.trade_id) is not prepared
            or self._covers.get(prepared.cover.trade.trade_id) is not prepared.cover
            or self._locks.get(prepared.cover.trade.trade_id) is not prepared.lock
            or not prepared.lock.locked()
        ):
            raise ProtectionError("PROTECTION_NATIVE_ALGO_RETIREMENT_OWNER_REQUIRED")
        owner = prepared.owner
        if not isinstance(owner, _NativeReconAlgoCheckpointOwner):
            raise ProtectionError("PROTECTION_NATIVE_ALGO_COMMIT_OWNER_REQUIRED")
        owner._validate_native_algo_commit(self, prepared, receipt)  # noqa: SLF001 -- Actual post-COMMIT Source custody, independent of observer or mutable successor data.
        del self._native_recon_prepared[prepared.cover.trade.trade_id]
        prepared.lock.release()

    def _bind_native_checkpoint(self, owner: ProtectionCheckpointOwner) -> None:
        """Bind once; the actual service independently checks this same owner."""
        if self._checkpoint_owner is not None or self._covers:
            raise ProtectionError("PROTECTION_CHECKPOINT_BINDING_REFUSED")
        self._checkpoint_owner = owner

    async def _checkpoint(self, cover: Cover) -> None:
        owner = self._checkpoint_owner
        if owner is None:
            return  # Preserve the original memory/simulation path.
        if self._checkpoint_failed:
            raise ProtectionError("PROTECTION_CHECKPOINT_UNCONFIRMED")
        checkpoint_complete = False
        try:
            await owner.checkpoint_protection(self, cover.trade.trade_id)
            checkpoint_complete = True
        finally:
            if not checkpoint_complete:
                # A cancelled/failed observer cannot turn uncertain work into a
                # durable restoration. Keep the debt; never auto-clear or retry it.
                self._checkpoint_failed = True

    async def _checkpoint_adjustment(
        self,
        before: TradeRecord,
        evidence: TradeCommandEvidence,
        moved: TradeRecord,
        *,
        deadline_ns: int,
    ) -> None:
        owner = self._checkpoint_owner
        if owner is None:
            return  # Preserve the original memory/simulation path.
        if self._checkpoint_failed:
            raise ProtectionError("PROTECTION_CHECKPOINT_UNCONFIRMED")
        checkpoint_complete = False
        try:
            if not isinstance(owner, _AdjustmentCheckpointOwner):
                raise ProtectionError("PROTECTION_ADJUSTMENT_CHECKPOINT_REQUIRED")  # noqa: TRY301 -- Retain the same failed native owner debt.
            await owner.checkpoint_adjustment(
                self, before, evidence, moved, deadline_ns=deadline_ns
            )
            checkpoint_complete = True
        finally:
            if not checkpoint_complete:
                # A persisted preparation is not a placed or verified replacement.
                self._checkpoint_failed = True

    # --- views -----------------------------------------------------------------------------
    def cover(self, trade_id: str) -> Cover:
        cover = self._covers.get(trade_id)
        if cover is None:
            raise ProtectionError("PROTECTION_TRADE_UNKNOWN")
        return cover

    def covers(self) -> tuple[Cover, ...]:
        return tuple(self._covers.values())

    def _lock(self, trade_id: str) -> asyncio.Lock:
        """The one lock of a trade: every desk operation on it is serialized (no two stops,
        no two closes from interleaved callers)."""
        return self._locks.setdefault(trade_id, asyncio.Lock())

    def _now(self) -> int:
        value = self._clock.monotonic_ns()
        if type(value) is not int or value < 0:
            raise ProtectionError("PROTECTION_CLOCK_REFUSED")
        return value

    def _deadline(self) -> int:
        return self._now() + self._keys.handoff_ms * NS_PER_MS

    # --- the first fill ---------------------------------------------------------------------
    async def protect(
        self, binding: TradeBinding, fills: tuple[VenueFill, ...]
    ) -> ProtectionStatus:
        """EX-60: plan the stop from the actual position at the first fill and place it.

        The deadline is the trade's own: its first fill plus protect.verify_deadline_ms (C-02);
        an acknowledgement or a fallback never moves it. A second call for a covered trade only
        verifies again: it never sends a second blind stop.
        """
        if type(binding) is not TradeBinding:
            raise ProtectionError("PROTECTION_BINDING_REFUSED")
        async with self._lock(binding.trade.trade_id):
            return await self._protect(binding, fills)

    async def _protect(
        self, binding: TradeBinding, fills: tuple[VenueFill, ...]
    ) -> ProtectionStatus:
        trade_id = binding.trade.trade_id
        existing = self._covers.get(trade_id)
        if existing is not None:
            existing.fills = _merge(existing.fills, fills)
            return await self._verify(existing)
        trade, note = self._bounded(binding.trade)
        cover = Cover(
            binding=binding,
            trade=trade,
            fills=_merge((), fills),
            deadline_mono_ns=trade.protection_deadline_mono_ns,
        )
        if note is not None:
            cover.incidents.append(note)
        self._covers[trade_id] = cover
        await self._checkpoint(cover)
        await self._place_stop(cover)
        await self._checkpoint(cover)
        return cover.status

    def _bounded(self, trade: TradeRecord) -> tuple[TradeRecord, str | None]:
        """C-02: the deadline is the first fill plus protect.verify_deadline_ms. A record that
        carries a later deadline (or no first fill) is pulled back to it, never extended."""
        window = self._keys.verify_deadline_ms * NS_PER_MS
        first = trade.first_fill_mono_ns
        bound = (self._now() if first is None else first) + window
        if first is not None and trade.protection_deadline_mono_ns == bound:
            return trade, None
        deadline = min(trade.protection_deadline_mono_ns, bound)
        return replace(trade, protection_deadline_mono_ns=deadline), "PROTECTION_DEADLINE_BOUND"

    async def _position(
        self, cover: Cover
    ) -> tuple[VenuePosition | None, ReadObservation[VenuePosition]]:
        trade = cover.trade
        result = await self._reads.positions(trade.key, deadline_ns=self._deadline())
        observed = self._now()
        position: VenuePosition | None = None
        if result.outcome.data_trustworthy and result.snapshot is not None:
            rows = [row for row in result.snapshot if row.key == trade.key]
            position = rows[0] if len(rows) == 1 else None
        native: VenueResult[VenuePosition] = VenueResult(result.outcome, position)
        return position, ReadObservation(
            trade.scope, trade.key, trade.family, trade.entry_client_id, observed, native
        )

    def _capabilities(self, cover: Cover) -> VenueCapabilities:
        caps = cover.binding.capabilities
        if cover.whole_refused:
            # C-22: after a definitive whole-position refusal the cover is QUANTITY.
            return caps.model_copy(update={"close_position_stop": CapabilityStatus.REFUSED})
        return caps

    async def _place_stop(self, cover: Cover) -> None:
        cover.depth += 1
        try:
            await self._place_stop_once(cover)
        finally:
            cover.depth -= 1

    async def _replace_soon(self, cover: Cover) -> None:
        """Re-place at once inside one decision (one immediate retry), else at the next tick:
        a refused or unsent stop is never a tight resend loop inside one call."""
        if cover.depth >= _IMMEDIATE_RETRIES:
            cover.retry_pending = True
            return
        await self._place_stop(cover)

    async def _place_stop_once(self, cover: Cover) -> None:
        if cover.closing is not None or cover.status is ProtectionStatus.FLAT:
            return  # A whole close is in flight or the trade is flat: no stop is placed.
        now = self._now()
        if now >= cover.deadline_mono_ns:
            await self._emergency(cover, CloseRole.EMERGENCY)
            return
        if cover.attempt + 1 > MAX_COVER_ATTEMPTS:
            await self._emergency(cover, CloseRole.EMERGENCY)
            return
        position, observation = await self._position(cover)
        if position is None or position.signed_quantity == 0:
            # No trustworthy position: verify again; the deadline closes (RC-FT07).
            cover.status = ProtectionStatus.UNKNOWN
            return
        attempt = cover.attempt + 1
        binding = cover.binding
        trade = cover.trade
        context = ProtectionContext(
            trade=trade,
            revision=attempt,
            position=position,
            spec=binding.spec,
            dispatch_key=DispatchKey(binding.intent_id, DispatchPurpose.PROTECT_STOP, attempt, 0),
            envelope=binding.envelope,
            now_mono_ns=self._now(),
            position_observed_mono_ns=observation.observed_mono_ns,
            max_position_age_ns=self._keys.handoff_ms * NS_PER_MS,
            remainder_policy=binding.remainder_policy,
        )
        planned = plan_protection(context, cover.fills, self._capabilities(cover))
        if isinstance(planned, Refusal):
            # 9.2 C: the trigger is not on the loss side of the mark or not before the
            # liquidation price (or nothing verifiable to protect): emergency close.
            cover.alarms.append(RiskCode.MISSING_PROTECTION)
            await self._emergency(cover, CloseRole.EMERGENCY)
            return
        cover.attempt = attempt
        record = AlgoRecord(
            request=planned.stop,
            family=trade.family,
            protection_deadline_mono_ns=cover.deadline_mono_ns,
            trigger_stall_ns=self._keys.trigger_stall_ms * NS_PER_MS,
            settle_window_ns=self._keys.settle_window_ms * NS_PER_MS,
            entry_client_id=trade.entry_client_id,
        )
        if cover.algo is not None:
            cover.retired = (*cover.retired, cover.algo)
        cover.algo, _ = apply_algo_evidence(
            record, LocalEvidence(LocalAction.TX1_COMMITTED, self._now())
        )
        cover.status = ProtectionStatus.PENDING
        await self._checkpoint(cover)
        report = await self._writer.submit_system(
            planned.stop,
            family=trade.family,
            envelope=planned.stop.envelope,
            origin=binding.envelope.origin,
            trade_id=trade.trade_id,
            safety_exit=False,
            deadline_ns=self._deadline(),
        )
        await self._stop_report(cover, report)

    async def _stop_report(self, cover: Cover, report: SystemReport) -> None:
        algo = cover.algo
        if algo is None:
            raise ProtectionError("PROTECTION_ALGO_MISSING")
        now = self._now()
        if report.status in {SystemStatus.NOT_SENT, SystemStatus.REFUSED} or (
            report.status is SystemStatus.DUPLICATE and report.row_state == "NOT_SENT"
        ):
            # No byte left: the cover is missing just as after a rejection (RC-P01).
            cover.algo, effects = apply_algo_evidence(
                algo, LocalEvidence(LocalAction.NOT_SENT, now)
            )
            await self._act(cover, effects)
            await self._checkpoint(cover)
            return
        if report.status is SystemStatus.DUPLICATE:
            # The row exists (a restart or a racing caller): never a second blind stop.
            cover.algo, _ = apply_algo_evidence(algo, LocalEvidence(LocalAction.TX2_COMMITTED, now))
            cover.algo, effects = apply_algo_evidence(
                cover.algo, LocalEvidence(LocalAction.RESTART_UNRESOLVED, self._now())
            )
            await self._act(cover, effects)
            await self._checkpoint(cover)
            return
        cover.algo, _ = apply_algo_evidence(algo, LocalEvidence(LocalAction.TX2_COMMITTED, now))
        result = report.result
        if report.status is SystemStatus.UNKNOWN_OUTCOME or result is None:
            cover.algo, effects = apply_algo_evidence(
                cover.algo, LocalEvidence(LocalAction.RESTART_UNRESOLVED, self._now())
            )
            await self._act(cover, effects)
            await self._checkpoint(cover)
            return
        await self._algo_result(cover, result, EvidenceSource.REST)

    async def _algo_result(
        self, cover: Cover, result: NativeResult, source: EvidenceSource
    ) -> None:
        algo = cover.algo
        if algo is None:
            raise ProtectionError("PROTECTION_ALGO_MISSING")
        snapshot = result.snapshot
        if snapshot is not None and type(snapshot) is not VenueAlgo:
            cover.incidents.append("PROTECTION_ALGO_SNAPSHOT_REFUSED")
            return
        evidence = AlgoEvidence(
            source=source,
            scope=algo.scope,
            key=algo.key,
            family=algo.family,
            client_id=algo.client_id,
            observed_mono_ns=self._now(),
            result=VenueResult(result.outcome, snapshot),
            ack_semantics=cover.binding.capabilities.ack_semantics,
        )
        if snapshot is not None:
            cover.last_algo_progress_mono_ns = evidence.observed_mono_ns
        try:
            cover.algo, effects = apply_algo_evidence(algo, evidence)
        except ValueError as error:
            cover.incidents.append(str(error))
            return
        await self._act(cover, effects)
        await self._checkpoint(cover)

    async def _query(self, cover: Cover) -> None:
        """The machine asked for a read of the stop by its client algo id (never a resend)."""
        algo = cover.algo
        if algo is None:
            return
        result = await self._reads.algo_by_client_id(
            algo.key, algo.client_id, deadline_ns=self._deadline()
        )
        await self._algo_result(cover, result, EvidenceSource.QUERY)

    async def _expiry_position(self, cover: Cover) -> None:
        """EXPIRED while open (A7): the machine needs a fresh position read after the expiry
        before it decides; an unreadable position is UNKNOWN until the next tick."""
        algo = cover.algo
        if algo is None:
            return
        position, observation = await self._position(cover)
        if position is None:
            cover.status = ProtectionStatus.UNKNOWN
            return
        try:
            cover.algo, effects = apply_algo_evidence(
                algo, AlgoPositionEvidence(observation, self._now())
            )
        except ValueError as error:
            cover.incidents.append(str(error))
            return
        if AlgoEffectKind.VERIFY_POSITION in {effect.kind for effect in effects}:
            return  # Still not decidable: the next tick reads again, never a tight loop.
        await self._act(cover, effects)
        await self._checkpoint(cover)

    async def _act(self, cover: Cover, effects: tuple[AlgoEffect, ...]) -> None:
        kinds = {effect.kind for effect in effects}
        if AlgoEffectKind.PROTECTION_MISSING in kinds:
            cover.status = ProtectionStatus.MISSING
            cover.alarms.append(RiskCode.MISSING_PROTECTION)
        if AlgoEffectKind.ENGINE_FAULT in kinds:
            cover.incidents.append("PROTECTION_ENGINE_FAULT")
        if AlgoEffectKind.PERSIST_WHOLE_POSITION_REFUSAL in kinds:
            cover.whole_refused = True
        if AlgoEffectKind.EMERGENCY_REDUCE_ONLY_MARKET in kinds:
            await self._emergency(cover, CloseRole.EMERGENCY)
            return
        if kinds & _REPLACING:
            await self._replace_soon(cover)
            return
        if AlgoEffectKind.START_PROTECTION_CHECK in kinds:
            await self._verify(cover)
            return
        if AlgoEffectKind.VERIFY_POSITION in kinds:
            await self._expiry_position(cover)
            return
        if (
            kinds & _READS
            and not any(effect.due_mono_ns is not None for effect in effects)
            and cover.algo is not None
            and cover.algo.state is not AlgoState.REJECTED
        ):
            await self._verify(cover)

    # --- the three-way join -----------------------------------------------------------------
    def _native_cover(self, cover: Cover, rows: tuple[VenueAlgo, ...]) -> tuple[VenueAlgo, ...]:
        """Non-Binance native rows count as cover only when their native form is FORM_VALID."""
        if cover.trade.scope.segment in BINANCE_SEGMENTS:
            return rows
        kept = []
        for row in rows:
            native = None if self._forms is None else self._forms.form(row)
            if native is not None and native.form is ProtectionForm.FORM_VALID:
                kept.append(row)
        return tuple(kept)

    async def join(self, trade_id: str) -> tuple[ProtectionReadState, ProtectionEvidence]:
        """EXECUTION 9.3: positionRisk, openOrders and openAlgoOrders against the ledger."""
        cover = self.cover(trade_id)
        async with self._lock(trade_id):
            return await self._join(cover)

    async def _join(self, cover: Cover) -> tuple[ProtectionReadState, ProtectionEvidence]:
        trade = cover.trade
        started = self._now()
        _, position = await self._position(cover)
        orders = await self._reads.working_orders(trade.key, deadline_ns=self._deadline())
        orders_at = self._now()
        algos = await self._reads.working_algos(trade.key, deadline_ns=self._deadline())
        algos_at = self._now()
        own_algos: VenueResult[tuple[VenueAlgo, ...]] = algos
        if algos.outcome.data_trustworthy and algos.snapshot is not None:
            own_algos = VenueResult(algos.outcome, self._native_cover(cover, algos.snapshot))
        evidence = ProtectionEvidence(
            position=position,
            orders=ReadObservation(
                trade.scope, trade.key, trade.family, trade.entry_client_id, orders_at, orders
            ),
            algos=ReadObservation(
                trade.scope, trade.key, trade.family, trade.entry_client_id, algos_at, own_algos
            ),
            ledger_quantity=_signed(trade.open_quantity, long=cover.long),
            verification_started_mono_ns=started,
            observed_mono_ns=self._now(),
        )
        state, _ = protection_read(
            evidence,
            trade.scope,
            trade.key,
            trade.family,
            trade.entry_client_id,
            trade.stop,
            0,
        )
        return state, evidence

    async def verify(self, trade_id: str) -> ProtectionStatus:
        """Run the join and let the trade machine judge it; act on its effects."""
        cover = self.cover(trade_id)
        async with self._lock(trade_id):
            return await self._verify(cover)

    async def _verify(self, cover: Cover) -> ProtectionStatus:  # noqa: PLR0911 - one per state
        if cover.status in {ProtectionStatus.CLOSING, ProtectionStatus.FLAT}:
            return await self._verify_close(cover)
        state, evidence = await self._join(cover)
        try:
            cover.trade, effects = trade_step(
                cover.trade, TradeReconcileEvidence(evidence, None, None)
            )
        except ValueError as error:
            cover.incidents.append(str(error))
            cover.status = ProtectionStatus.UNKNOWN
            await self._checkpoint(cover)
            return cover.status
        if state is ProtectionReadState.PROTECTED:
            cover.status = ProtectionStatus.VERIFIED
            await self._retire(cover)
            await self._checkpoint(cover)
            return cover.status
        if state is ProtectionReadState.FLAT:
            cover.status = ProtectionStatus.FLAT
            await self._cleanup(cover)
            await self._checkpoint(cover)
            return cover.status
        if state is ProtectionReadState.UNKNOWN:
            # RC-FT10: a failed store read is UNKNOWN, never MISSING, and no second stop.
            cover.status = ProtectionStatus.UNKNOWN
            if TradeEffectKind.EMERGENCY_CLOSE in effects:
                await self._emergency(cover, CloseRole.EMERGENCY)
            await self._checkpoint(cover)
            return cover.status
        if TradeEffectKind.EMERGENCY_CLOSE in effects:
            cover.status = ProtectionStatus.MISSING
            cover.alarms.append(RiskCode.MISSING_PROTECTION)
            await self._emergency(cover, CloseRole.EMERGENCY)
            await self._checkpoint(cover)
            return cover.status
        if await self._lagging(cover, evidence):
            # Our accepted stop is working but the store read does not show it yet: verify
            # again inside the deadline, never a second stop (no duplicate order).
            cover.status = ProtectionStatus.PENDING
            await self._checkpoint(cover)
            return cover.status
        cover.status = ProtectionStatus.MISSING
        cover.alarms.append(RiskCode.MISSING_PROTECTION)
        # Inside the deadline: re-place a vanished stop (RC-FT08) or resize a short one
        # (RC-FT06). A working stop of ours that covers less stays until the new one verifies.
        await self._replace_soon(cover)
        await self._checkpoint(cover)
        return cover.status

    async def _lagging(self, cover: Cover, evidence: ProtectionEvidence) -> bool:
        """The accepted stop is absent from the algo store read, but its own query by client id
        shows it working or triggering (and FORM_VALID off Binance): the store lags or the stop
        is mid-trigger (the stall rule decides that), so a second stop would be a duplicate."""
        algo = cover.algo
        rows = evidence.algos.result.snapshot
        if (
            algo is None
            or algo.state not in _ACCEPTED
            or not evidence.algos.result.outcome.data_trustworthy
            or rows is None
            or any(row.client_id == algo.client_id for row in rows)
        ):
            return False
        result = await self._reads.algo_by_client_id(
            algo.key, algo.client_id, deadline_ns=self._deadline()
        )
        row = result.snapshot
        return (
            result.outcome.data_trustworthy
            and type(row) is VenueAlgo
            and row.client_id == algo.client_id
            and row.status in {AlgoStatus.NEW, AlgoStatus.TRIGGERING}
            and bool(self._native_cover(cover, (row,)))
        )

    async def _retire(self, cover: Cover) -> None:
        """After a verified cover, cancel the stops it replaced (by our own client id). A stop
        whose cancel is still owed stays retired, so its own id and key slot stay known."""
        cover.retired = tuple(
            [
                record
                for record in cover.retired
                if record.state in _CANCELABLE
                and not await self._cancel(cover, record.client_id, OrderStore.ALGO)
            ]
        )

    async def _cancel(self, cover: Cover, target: str, store: OrderStore) -> bool:
        """A CLEANUP cancel by our own client id. A cancel that never left (a NOT_SENT row, a
        local or race refusal) goes again under its NEXT attempt, one immediate retry, then it
        is owed at the next tick; one that may be in flight is never sent again."""
        slot = _slot_of(cover, target)
        if slot is None:
            # Not one of this trade's own protective orders: never touched.
            cover.incidents.append("PROTECTION_CANCEL_TARGET_REFUSED")
            cover.cancels_owed.pop(target, None)
            return True
        for _ in range(_IMMEDIATE_RETRIES):
            attempt = cover.cancel_attempts.get(slot, 0)
            if attempt > MAX_COVER_ATTEMPTS:
                cover.incidents.append("PROTECTION_CANCEL_ATTEMPTS_EXHAUSTED")
                cover.cancels_owed.pop(target, None)
                return False
            request = cancel_request(
                cover.binding,
                target,
                store,
                purpose=DispatchPurpose.CLEANUP,
                slot=slot,
                attempt=attempt,
            )
            await self._checkpoint(cover)
            report = await self._writer.submit_system(
                request,
                family=cover.trade.family,
                envelope=None,
                origin=GateOrigin.SYSTEM,
                trade_id=cover.trade.trade_id,
                safety_exit=False,
                deadline_ns=self._deadline(),
            )
            settled = cancel_settled(report)
            if settled is True:
                cover.cancels_owed.pop(target, None)
                return True
            cover.incidents.append(f"PROTECTION_CANCEL_{send_class(report).value}")
            if settled is None:
                cover.cancels_owed.pop(target, None)
                return False
            cover.cancel_attempts[slot] = attempt + 1
        cover.cancels_owed[target] = store
        return False

    # --- the closes ---------------------------------------------------------------------------
    async def emergency(
        self, trade_id: str, role: CloseRole, *, fraction: Decimal | None = None
    ) -> ProtectionStatus:
        """A reduce-only MARKET close of the actual position (9.4), journaled as a safety exit.

        EMERGENCY, BACKSTOP (bkp), BREACH (brc) and KILL (kfl) close the whole position;
        LIQ_REDUCE (lqr) reduces it by protect.liq.reduce_fraction rounded down to the step.
        One whole-position close of the trade is in flight at a time, whatever role asked for
        it: every other whole-close request only verifies it, and a reduction is refused.
        """
        cover = self.cover(trade_id)
        async with self._lock(trade_id):
            return await self._emergency(cover, role, fraction=fraction)

    async def _emergency(
        self, cover: Cover, role: CloseRole, *, fraction: Decimal | None = None
    ) -> ProtectionStatus:
        whole = fraction is None
        if cover.status is ProtectionStatus.FLAT or cover.closing is not None:
            if not whole and cover.closing is not None:
                cover.incidents.append("PROTECTION_REDUCE_WHILE_CLOSING")
                await self._checkpoint(cover)
                return cover.status
            return await self._verify_close(cover)
        return await self._send_close(cover, role, fraction)

    async def _close_quantity(  # noqa: PLR0911 - each refusal returns at its own step
        self, cover: Cover, *, whole: bool, fraction: Decimal | None
    ) -> Decimal | None:
        """The quantity of one close, or None after setting the status (flat, mismatch...)."""
        position, _ = await self._position(cover)
        if position is None:
            if not whole:
                cover.incidents.append("PROTECTION_CLOSE_POSITION_UNKNOWN")
                return None
            # The position cannot be read: a reduce-only MARKET of the ledger's open quantity
            # still closes this trade (reduce-only cannot open or flip a position).
            ledger = cover.trade.open_quantity
            if ledger <= 0:
                cover.status = ProtectionStatus.UNKNOWN
                cover.incidents.append("PROTECTION_CLOSE_POSITION_UNKNOWN")
                return None
            cover.alarms.append(RiskCode.UNKNOWN_POSITION_STATE)
            cover.incidents.append("PROTECTION_CLOSE_LEDGER_QUANTITY")
            return ledger
        held = position.signed_quantity
        if held == 0:
            cover.status = ProtectionStatus.FLAT
            await self._cleanup(cover)
            return None
        if (held > 0) != cover.long:
            # Never a close that could open or flip: the position is not this trade's side.
            cover.incidents.append("PROTECTION_CLOSE_SIDE_MISMATCH")
            cover.status = ProtectionStatus.UNKNOWN
            return None
        quantity = abs(held)
        if fraction is not None:
            quantity = _floor(quantity * fraction, cover.binding.spec.step)
            if quantity <= 0:
                cover.incidents.append("PROTECTION_REDUCE_BELOW_STEP")
                return None
        return quantity

    async def _send_close(  # noqa: PLR0911 - each close outcome returns at its own step
        self, cover: Cover, role: CloseRole, fraction: Decimal | None
    ) -> ProtectionStatus:
        whole = fraction is None
        if whole and cover.close_refused:
            # A categorical guard refusal is never retried as the same write (E11).
            cover.incidents.append("PROTECTION_CLOSE_REFUSED_HELD")
            await self._checkpoint(cover)
            return cover.status
        for immediate in range(_IMMEDIATE_RETRIES):
            quantity = await self._close_quantity(cover, whole=whole, fraction=fraction)
            if quantity is None:
                await self._checkpoint(cover)
                return cover.status
            attempt = cover.closes.get(role, -1) + 1
            if attempt > MAX_COVER_ATTEMPTS:
                cover.incidents.append("PROTECTION_CLOSE_ATTEMPTS_EXHAUSTED")
                cover.alarms.append(RiskCode.MISSING_PROTECTION)
                cover.close_owed = None
                await self._checkpoint(cover)
                return cover.status
            cover.closes[role] = attempt
            request = close_request(cover.binding, role, quantity, long=cover.long, attempt=attempt)
            await self._checkpoint(cover)
            report = await self._writer.submit_system(
                request,
                family=cover.trade.family,
                envelope=request.envelope,
                origin=GateOrigin.SYSTEM,
                trade_id=cover.trade.trade_id,
                safety_exit=True,
                deadline_ns=self._deadline(),
            )
            kind = send_class(report)
            if kind in {SendClass.ACCEPTED, SendClass.IN_FLIGHT}:
                if not whole:
                    # A partial reduction (LIQ_REDUCE) is not a close: its own reducing fill
                    # reaches the trade machine through on_fills, and the stop stays.
                    await self._checkpoint(cover)
                    return cover.status
                cover.status = ProtectionStatus.CLOSING
                cover.closing = CloseFlight(role, attempt, request.client_id, self._now())
                cover.close_owed = None
                cover.alarms.append(RiskCode.MISSING_PROTECTION)
                self._record_close(cover, request)
                return await self._verify_close(cover, resend=False)
            cover.incidents.append(f"PROTECTION_CLOSE_{kind.value}")
            if kind is SendClass.REFUSED:
                cover.alarms.append(RiskCode.GATE_REFUSED)
                if whole:
                    cover.close_refused = True
                    cover.close_owed = None
                await self._checkpoint(cover)
                return cover.status
            if not whole:
                return cover.status  # A reduction is one Guard decision, never re-sent here.
            if immediate + 1 < _IMMEDIATE_RETRIES:
                continue  # One immediate retry (GUARD.RATE once; NOT_READY; never sent).
            cover.close_owed = role
            cover.close_owed_after_ns = self._now() + _retry_after_ns(report)
        await self._checkpoint(cover)
        return cover.status

    def _record_close(self, cover: Cover, request: OrderRequest) -> None:
        try:
            cover.trade, _ = trade_step(
                cover.trade,
                TradeCommandEvidence(TradeAction.EMERGENCY_CLOSE, request, self._now(), None),
            )
        except ValueError:
            # The bookkeeping machine never delays a safety close (EX-T01); the trade is
            # marked uncertain and reconciliation settles it.
            cover.trade, _ = trade_step(
                cover.trade, TradeCommandEvidence(TradeAction.UNCERTAIN, None, self._now(), None)
            )

    async def _verify_close(self, cover: Cover, *, resend: bool = True) -> ProtectionStatus:
        """Flat ends it. A close that is known terminal (or definitively absent after the
        settle window) while the position stays open is followed by the NEXT attempt."""
        flight = cover.closing
        order: VenueResult[VenueOrder] | None = None
        if flight is not None:
            # The close is read FIRST, the position after it: a terminal close and a later
            # open position mean the position really stayed open.
            order = await self._reads.order_by_client_id(
                cover.trade.key, flight.client_id, deadline_ns=self._deadline()
            )
        position, _ = await self._position(cover)
        if position is not None and position.signed_quantity == 0:
            cover.status = ProtectionStatus.FLAT
            cover.closing = None
            cover.close_owed = None
            await self._cleanup(cover)
            await self._checkpoint(cover)
            return cover.status
        if flight is None or position is None or not self._close_ended(flight, order):
            await self._checkpoint(cover)
            return cover.status
        cover.incidents.append("PROTECTION_CLOSE_ENDED_OPEN")
        cover.closing = None
        cover.status = ProtectionStatus.MISSING
        if not resend:
            cover.close_owed = flight.role
            cover.close_owed_after_ns = self._now()
            await self._checkpoint(cover)
            return cover.status
        return await self._send_close(cover, flight.role, None)

    def _close_ended(self, flight: CloseFlight, order: VenueResult[VenueOrder] | None) -> bool:
        if order is None:
            return False
        row = order.snapshot
        if order.outcome.data_trustworthy and type(row) is VenueOrder:
            return row.status in _TERMINAL_ORDERS
        absent = (
            row is None
            and order.outcome.outcome_class is OutcomeClass.STATE_CONFLICT
            and order.outcome.exchange_code == NOT_FOUND_CODE
        )
        settle = self._keys.settle_window_ms * NS_PER_MS
        return absent and self._now() - flight.sent_mono_ns >= settle

    async def _cleanup(self, cover: Cover) -> None:
        """At flat: cancel the trade's leftover protective orders by our own client id."""
        result = await self._reads.working_algos(cover.trade.key, deadline_ns=self._deadline())
        orders = await self._reads.working_orders(cover.trade.key, deadline_ns=self._deadline())
        mine = _own_ids(cover)
        if result.outcome.data_trustworthy and result.snapshot is not None:
            for row in result.snapshot:
                if (
                    row.ownership is Ownership.OWN
                    and row.client_id in mine
                    and row.status is AlgoStatus.NEW
                ):
                    await self._cancel(cover, row.client_id, OrderStore.ALGO)
        if orders.outcome.data_trustworthy and orders.snapshot is not None:
            for order in orders.snapshot:
                if (
                    order.ownership is Ownership.OWN
                    and order.client_id in mine
                    and order.status not in _TERMINAL_ORDERS
                ):
                    await self._cancel(cover, order.client_id, OrderStore.ORDER)

    # --- events and timers --------------------------------------------------------------------
    async def on_fills(self, trade_id: str, fills: tuple[VenueFill, ...]) -> ProtectionStatus:
        """Entry, add and own reducing fills of the trade: the trade machine updates the ledger;
        a new entry fill (PROTECT_FILL) is verified at once and a short cover resized."""
        cover = self.cover(trade_id)
        async with self._lock(trade_id):
            try:
                cover.trade, effects = trade_step(
                    cover.trade, TradeFillEvidence(_merge((), fills), self._now())
                )
            except ValueError as error:
                cover.incidents.append(str(error))
                await self._checkpoint(cover)
                return cover.status
            cover.fills = _merge(
                cover.fills, tuple(f for f in fills if f.side is cover.trade.entry_side)
            )
            if TradeEffectKind.PROTECT_FILL in effects and cover.status not in {
                ProtectionStatus.CLOSING,
                ProtectionStatus.FLAT,
            }:
                cover.status = ProtectionStatus.PENDING
                return await self._verify(cover)
            await self._checkpoint(cover)
            return cover.status

    async def on_algo_event(self, trade_id: str, event: AlgoEvent) -> None:
        """ALGO_UPDATE of our stop: the machine decides (REJECTED, EXPIRED, TRIGGERING stall)."""
        cover = self.cover(trade_id)
        async with self._lock(trade_id):
            algo = cover.algo
            if algo is None or type(event) is not AlgoEvent:
                return
            if event.client_algo_id != algo.client_id:
                return
            evidence = AlgoEvidence(
                source=EvidenceSource.STREAM,
                scope=algo.scope,
                key=algo.key,
                family=algo.family,
                client_id=algo.client_id,
                observed_mono_ns=self._now(),
                event=event,
            )
            cover.last_algo_progress_mono_ns = evidence.observed_mono_ns
            try:
                cover.algo, effects = apply_algo_evidence(algo, evidence)
            except ValueError as error:
                cover.incidents.append(str(error))
                return
            await self._act(cover, effects)
            await self._checkpoint(cover)

    async def tick(self) -> None:
        """Timers: the original deadline, the trigger stall, owed closes, cancels and stops.

        Each trade runs under its own lock and in its own fault boundary: one trade's fault is
        recorded as its incident and never stops another trade's protection."""
        for trade_id, cover in tuple(self._covers.items()):
            try:
                async with self._lock(trade_id):
                    await self._tick_one(cover)
                    await self._checkpoint(cover)
            except Exception as error:  # noqa: BLE001 - one trade's fault never stops the rest
                cover.incidents.append(f"PROTECTION_TICK_FAULT:{type(error).__name__}")

    async def _tick_one(self, cover: Cover) -> None:
        now = self._now()
        for target, store in tuple(cover.cancels_owed.items()):
            await self._cancel(cover, target, store)
        if cover.status is ProtectionStatus.FLAT:
            return
        if cover.close_owed is not None and cover.closing is None:
            if now >= cover.close_owed_after_ns:
                role = cover.close_owed
                cover.close_owed = None
                await self._send_close(cover, role, None)
            return
        if cover.status is ProtectionStatus.CLOSING:
            await self._verify_close(cover)
            return
        if cover.retry_pending:
            cover.retry_pending = False
            await self._place_stop(cover)
            return
        algo = cover.algo
        if algo is not None:
            cover.algo, effects = apply_algo_evidence(algo, TimerEvidence(now))
            if effects:
                await self._act(cover, effects)
                await self._checkpoint(cover)
                return
            if algo.state is AlgoState.TRIGGERED or (algo.triggering_since_mono_ns is not None):
                await self._query(cover)
                return
        cover.trade, trade_effects = trade_step(cover.trade, TimerEvidence(now))
        if TradeEffectKind.EMERGENCY_CLOSE in trade_effects:
            await self._emergency(cover, CloseRole.EMERGENCY)
        elif cover.status is not ProtectionStatus.VERIFIED:
            await self._verify(cover)

    async def observe_mark(self, trade_id: str, mark: Decimal) -> ProtectionStatus:
        """The backstop (9.4): the mark at or beyond the trigger for protect.backstop.breach_hold_s
        with no ALGO_UPDATE progress since the breach began gives a reduce-only close (bkp).

        It supplements the exchange-side stop, never replaces it."""
        cover = self.cover(trade_id)
        async with self._lock(trade_id):
            if not self._keys.backstop_enabled or cover.status in {
                ProtectionStatus.CLOSING,
                ProtectionStatus.FLAT,
            }:
                await self._checkpoint(cover)
                return cover.status
            if type(mark) is not Decimal or not mark.is_finite() or mark <= 0:
                raise ProtectionError("PROTECTION_MARK_REFUSED")
            now = self._now()
            trigger = cover.trade.stop.trigger_price
            if not stop_breached(long=cover.long, trigger=trigger, mark=mark):
                cover.breach_since_mono_ns = None
                await self._checkpoint(cover)
                return cover.status
            if cover.breach_since_mono_ns is None:
                cover.breach_since_mono_ns = now
                await self._checkpoint(cover)
                return cover.status
            held = now - cover.breach_since_mono_ns
            progress = cover.last_algo_progress_mono_ns
            if held >= self._keys.breach_hold_s * 1_000_000_000 and (
                progress is None or progress <= cover.breach_since_mono_ns
            ):
                return await self._emergency(cover, CloseRole.BACKSTOP)
            await self._checkpoint(cover)
            return cover.status

    # --- moves, take-profit, trailing -----------------------------------------------------------
    async def move_stop(
        self,
        trade_id: str,
        trigger: Decimal,
        *,
        mark: Decimal,
        approval: ApprovedProtectionIntent | None = None,
        coexistence: bool = False,
    ) -> MoveOutcome:
        """EX-50 / 9.4 / si-design E12: a tighter stop through the reduce-only path; a looser one
        is refused under REFUSE, or needs the sealed approval of the full Risk chain.

        Coexistence proven: place the new stop, verify it inside protect.replace.max_gap_ms
        (the trade machine's deadline is re-armed to that window), then cancel the old by id; if
        the new stop is not verified, the old one stays the cover. Without coexistence a move
        needs gate.replace_stop (sbox's zero-gap bridge), which core does not have: nothing is
        canceled or placed, because a plain cancel of the only cover is RISK_INCREASING (G14).
        """
        cover = self.cover(trade_id)
        for value in (trigger, mark):
            if type(value) is not Decimal or not value.is_finite() or value <= 0:
                raise ProtectionError("PROTECTION_TRIGGER_REFUSED")
        async with self._lock(trade_id):
            return await self._move_stop(cover, trigger, mark, approval, coexistence=coexistence)

    async def _move_stop(  # noqa: C901, PLR0911 - each EX-50/9.4 step returns
        self,
        cover: Cover,
        trigger: Decimal,
        mark: Decimal,
        approval: ApprovedProtectionIntent | None,
        *,
        coexistence: bool,
    ) -> MoveOutcome:
        if cover.status is not ProtectionStatus.VERIFIED or cover.algo is None:
            return MoveOutcome(applied=False, code=RiskCode.MISSING_PROTECTION)
        if stop_breached(long=cover.long, trigger=trigger, mark=mark):
            return MoveOutcome(applied=False, code=RiskCode.STOP_ALREADY_CROSSED)
        current = cover.trade.stop.trigger_price
        widening = loosens(long=cover.long, current=current, proposed=trigger)
        if widening and (self._keys.loosen_policy is LoosenPolicy.REFUSE or approval is None):
            return MoveOutcome(applied=False, code=RiskCode.STOP_LOOSENING_REFUSED)
        if not coexistence:
            return MoveOutcome(applied=False, reason="PROTECTION_MOVE_NEEDS_REPLACE_STOP")
        old, before, binding = cover.algo, cover.trade, cover.binding
        try:
            # The trade machine re-checks the loosening approval's binding itself.
            evidence = TradeCommandEvidence(
                TradeAction.ADJUST, _stop_probe(old.request, trigger), self._now(), approval
            )
            moved, _ = trade_step(before, evidence)
        except ValueError:
            return MoveOutcome(applied=False, code=RiskCode.STOP_LOOSENING_REFUSED)
        window = self._now() + self._keys.replace_max_gap_ms * NS_PER_MS
        await self._checkpoint_adjustment(before, evidence, moved, deadline_ns=window)
        # Re-armed on ADJUST: a lagging read of the new stop is verified again inside the
        # window instead of meeting the first fill's long-past deadline.
        cover.trade = replace(moved, protection_deadline_mono_ns=window)
        cover.deadline_mono_ns = window
        if widening:
            cover.binding = replace(
                binding, envelope=replace(binding.envelope, declared_stop=trigger)
            )
        await self._place_stop(cover)
        for _ in range(_IMMEDIATE_RETRIES):
            if _status(cover) is not ProtectionStatus.PENDING:
                break
            await self._verify(cover)
        if _status(cover) is ProtectionStatus.VERIFIED:
            return MoveOutcome(applied=True)
        if _status(cover) in {ProtectionStatus.CLOSING, ProtectionStatus.FLAT}:
            return MoveOutcome(applied=False, code=RiskCode.MISSING_PROTECTION)
        if _status(cover) is ProtectionStatus.PENDING:
            # The new stop is working (its own query shows it) but the store has not shown it
            # yet: both stops stand; the tick verifies it inside the re-armed window.
            return MoveOutcome(applied=False, reason="PROTECTION_MOVE_VERIFY_PENDING")
        # The new stop is not verified: the old one, still working beside it, stays the cover.
        failed = _algo(cover)
        cover.retry_pending = False
        cover.retired = tuple(record for record in cover.retired if record is not old)
        if failed is not None and failed is not old:
            cover.retired = (*cover.retired, failed)
        cover.algo = old
        cover.binding = binding
        cover.trade = replace(cover.trade, stop=before.stop)
        cover.status = ProtectionStatus.PENDING
        await self._verify(cover)
        code = None if _status(cover) is ProtectionStatus.VERIFIED else RiskCode.MISSING_PROTECTION
        return MoveOutcome(applied=False, code=code, reason="PROTECTION_MOVE_NOT_APPLIED")

    async def add_take_profit(
        self, trade_id: str, *, price: Decimal, quantity: Decimal
    ) -> SystemReport:
        """exec.tp.kind take-profit; it may move either way and is canceled at flat."""
        cover = self.cover(trade_id)
        async with self._lock(trade_id):
            request = take_profit_request(
                cover.binding,
                self._keys.tp_kind,
                price=price,
                quantity=quantity,
                long=cover.long,
                attempt=len(cover.extras),
            )
            return await self._extra(cover, request)

    async def add_trailing(
        self,
        trade_id: str,
        *,
        activation_price: Decimal,
        callback_rate: Decimal,
        quantity: Decimal,
    ) -> SystemReport:
        """An additive trailing stop; the fixed stop always stays."""
        cover = self.cover(trade_id)
        async with self._lock(trade_id):
            request = trailing_request(
                cover.binding,
                activation_price=activation_price,
                callback_rate=callback_rate,
                quantity=quantity,
                long=cover.long,
                attempt=len(cover.extras),
            )
            return await self._extra(cover, request)

    async def _extra(self, cover: Cover, request: OrderRequest | AlgoRequest) -> SystemReport:
        store = OrderStore.ORDER if isinstance(request, OrderRequest) else OrderStore.ALGO
        cover.extras = (*cover.extras, (store, request.client_id))
        await self._checkpoint(cover)
        return await self._writer.submit_system(
            request,
            family=cover.trade.family,
            envelope=request.envelope,
            origin=cover.binding.envelope.origin,
            trade_id=cover.trade.trade_id,
            safety_exit=False,
            deadline_ns=self._deadline(),
        )


def _status(cover: Cover) -> ProtectionStatus:
    """The cover's current status, read after an await may have changed it."""
    return cover.status


def _algo(cover: Cover) -> AlgoRecord | None:
    """The cover's current stop record, read after an await may have changed it."""
    return cover.algo


def _slot_of(cover: Cover, target: str) -> int | None:
    """The CLEANUP key slot of one own protective order: a stop's own attempt (+1), an extra's
    index (+200). The key's attempt advances only after a definitive non-send, so a cancel that
    may be in flight is a DUPLICATE, never resent."""
    records = (*cover.retired, *(() if cover.algo is None else (cover.algo,)))
    for record in records:
        if record.client_id == target:
            return int(record.request.dispatch_key.attempt) + 1
    for index, (_, client) in enumerate(cover.extras):
        if client == target:
            return 200 + index
    return None


def _stop_probe(request: AlgoRequest, trigger: Decimal) -> AlgoRequest:
    return AlgoRequest.model_validate(
        request.model_copy(update={"trigger_price": trigger}), strict=True
    )


def _merge(old: tuple[VenueFill, ...], new: tuple[VenueFill, ...]) -> tuple[VenueFill, ...]:
    seen = {(fill.order_id, fill.trade_id) for fill in old}
    merged = list(old)
    for fill in new:
        if type(fill) is not VenueFill:
            raise ProtectionError("PROTECTION_FILL_REFUSED")
        identity = (fill.order_id, fill.trade_id)
        if identity not in seen:
            seen.add(identity)
            merged.append(fill)
    return tuple(merged)


def _signed(quantity: Decimal, *, long: bool) -> Decimal:
    return quantity if long else -quantity


def _own_ids(cover: Cover) -> set[str]:
    ids = {record.client_id for record in cover.retired}
    if cover.algo is not None:
        ids.add(cover.algo.client_id)
    ids.update(target for _, target in cover.extras)
    return ids


def own_rows(
    rows: tuple[VenueOrder, ...] | tuple[VenueAlgo, ...],
) -> tuple[VenueOrder | VenueAlgo, ...]:
    """Only our own rows; a foreign order is never touched (P5 E12 Must not)."""
    return tuple(row for row in rows if row.ownership is Ownership.OWN)


__all__ = (
    "CALLBACK_RATE_MAX",
    "CALLBACK_RATE_MIN",
    "PINNED_PRICE_PROTECT",
    "PINNED_WORKING_TYPE",
    "CloseFlight",
    "CloseRole",
    "Cover",
    "LoosenPolicy",
    "MoveOutcome",
    "NativeForms",
    "ProtectionDesk",
    "ProtectionError",
    "ProtectionKeys",
    "ProtectionStatus",
    "SystemWriter",
    "TakeProfitKind",
    "TradeBinding",
    "book_letter",
    "cancel_request",
    "cancel_settled",
    "close_request",
    "loosens",
    "own_rows",
    "stop_breached",
    "system_envelope",
    "take_profit_request",
    "trailing_request",
)


_NATIVE_RECON_CLOSE_ORIGINAL_METHODS = (
    ProtectionDesk._prepare_native_recon_algo,  # noqa: SLF001 -- Freeze defining-module originals.
    ProtectionDesk._check_native_recon_algo,  # noqa: SLF001 -- Freeze defining-module originals.
    ProtectionDesk._abort_native_recon_algo,  # noqa: SLF001 -- Freeze defining-module originals.
    ProtectionDesk._install_native_recon_algo,  # noqa: SLF001 -- Freeze defining-module originals.
    ProtectionDesk._retire_native_recon_algo,  # noqa: SLF001 -- Freeze defining-module originals.
    ProtectionDesk._native_close_parent,  # noqa: SLF001 -- Freeze defining-module originals.
    ProtectionDesk._prepare_native_recon_close,  # noqa: SLF001 -- Freeze defining-module originals.
    ProtectionDesk._native_close_owned,  # noqa: SLF001 -- Freeze defining-module originals.
    ProtectionDesk._check_native_recon_close,  # noqa: SLF001 -- Freeze defining-module originals.
    ProtectionDesk._install_native_recon_close,  # noqa: SLF001 -- Freeze defining-module originals.
    ProtectionDesk._abort_native_recon_close,  # noqa: SLF001 -- Freeze defining-module originals.
    ProtectionDesk._retire_native_recon_close,  # noqa: SLF001 -- Freeze defining-module originals.
)
