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

The stop is the plan's own (``plan_protection``: STOP_MARKET, MARK_PRICE, priceProtect false,
WHOLE_POSITION first and QUANTITY after a refusal, C-22). ``protect.working_type`` and
``protect.price_protect`` are frozen mirrors of the safe-box pin, never settings here. No risk is
evaluated (AR-P-05-GUARD: protection never imports trader.risk); a loosening is refused under
``exec.stop.loosen_policy`` REFUSE, or needs the sealed ApprovedProtectionIntent the full Risk
chain produced. No foreign order or position is touched, no bulk cancel is used and no margin is
ever added.
"""

from dataclasses import dataclass, field, replace
from decimal import ROUND_FLOOR, Decimal
from enum import StrEnum
from typing import Final, Protocol

from trader.execution.dispatch import NativeResult
from trader.execution.system import SystemReport, SystemStatus, SystemWriter
from trader_domain.clock import NS_PER_MS, Clock
from trader_domain.contract_family import ContractVenue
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
    AlgoEvidence,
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
from trader_domain.guard_wire import GateEffect, GateEnvelope, GateOrigin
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

PINNED_WORKING_TYPE: Final = WorkingType.MARK_PRICE
"""protect.working_type: a frozen mirror of the safe-box pin (si-design E12), not a setting."""
PINNED_PRICE_PROTECT: Final = False
"""protect.price_protect: a frozen mirror of the safe-box pin (si-design E12), not a setting."""
CALLBACK_RATE_MIN: Final = Decimal("0.1")
CALLBACK_RATE_MAX: Final = Decimal(10)
MAX_COVER_ATTEMPTS: Final = 99
_BOOKS: Final = {
    RiskBook.LIVE: BookLetter.LIVE,
    RiskBook.PAPER: BookLetter.PAPER,
    RiskBook.SIMULATION: BookLetter.SIMULATION,
}
_IMMEDIATE_RETRIES: Final = 2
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


class CloseMethod(StrEnum):
    """exec.close.method_default: MARKET, or LIMIT with the MARKET fallback after the TTL."""

    MARKET = "MARKET"
    LIMIT = "LIMIT"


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
    """The class H keys of P5 E12 (AI reach NEVER), handed in by the service.

    ``verify_deadline_ms`` protect.verify_deadline_ms (C-02), ``trigger_stall_ms``,
    ``backstop_enabled`` and ``breach_hold_s`` protect.backstop.*, ``replace_max_gap_ms``,
    ``loosen_policy``, ``tp_kind``, ``close_method`` and ``close_limit_ttl_s``,
    ``liq_reduce_fraction`` protect.liq.reduce_fraction, ``coinm_algo_poll_s``
    recon.poll_s.coinm_algo, ``settle_window_ms`` exec.settle_window_ms and ``handoff_ms`` the
    longest a protective write may wait for its handoff (the engine's stored horizon starts
    there).
    """

    verify_deadline_ms: int
    trigger_stall_ms: int
    backstop_enabled: bool
    breach_hold_s: int
    replace_max_gap_ms: int
    loosen_policy: LoosenPolicy
    tp_kind: TakeProfitKind
    close_method: CloseMethod
    close_limit_ttl_s: int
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
            self.close_limit_ttl_s,
            self.coinm_algo_poll_s,
            self.handoff_ms,
        )
        if any(type(value) is not int or value <= 0 for value in positive):
            raise ProtectionError("PROTECTION_KEYS_REFUSED")
        if type(self.settle_window_ms) is not int or self.settle_window_ms < 0:
            raise ProtectionError("PROTECTION_KEYS_REFUSED")
        kinds = (
            type(self.backstop_enabled),
            type(self.loosen_policy),
            type(self.tp_kind),
            type(self.close_method),
        )
        if kinds != (bool, LoosenPolicy, TakeProfitKind, CloseMethod):
            raise ProtectionError("PROTECTION_KEYS_REFUSED")
        fraction = self.liq_reduce_fraction
        if type(fraction) is not Decimal or not fraction.is_finite() or not 0 < fraction <= 1:
            raise ProtectionError("PROTECTION_KEYS_REFUSED")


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
    breach_since_mono_ns: int | None = None
    last_algo_progress_mono_ns: int | None = None
    whole_refused: bool = False
    depth: int = 0
    retry_pending: bool = False
    alarms: list[RiskCode] = field(default_factory=list)
    incidents: list[str] = field(default_factory=list)
    gaps_ns: list[int] = field(default_factory=list)

    @property
    def long(self) -> bool:
        return self.trade.entry_side is Side.BUY


@dataclass(frozen=True, slots=True)
class MoveOutcome:
    """A move of protection: applied, or the code that refused it (nothing changed then)."""

    applied: bool
    code: RiskCode | None = None
    gap_ns: int | None = None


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
    binding: TradeBinding, target: str, store: OrderStore, *, purpose: DispatchPurpose, slot: int
) -> CancelRequest:
    """A cancel by our own client id only (C-23), never a bulk cancel."""
    return CancelRequest(
        scope=binding.trade.scope,
        key=binding.trade.key,
        dispatch_key=DispatchKey(binding.intent_id, purpose, 0, slot),
        client_id=target,
        venue_order_id=None,
        store=store,
    )


def _floor(value: Decimal, step: Decimal) -> Decimal:
    return (value / step).to_integral_value(rounding=ROUND_FLOOR) * step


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

    # --- views -----------------------------------------------------------------------------
    def cover(self, trade_id: str) -> Cover:
        cover = self._covers.get(trade_id)
        if cover is None:
            raise ProtectionError("PROTECTION_TRADE_UNKNOWN")
        return cover

    def covers(self) -> tuple[Cover, ...]:
        return tuple(self._covers.values())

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

        The deadline is the trade's own (first fill + protect.verify_deadline_ms); an
        acknowledgement or a fallback never moves it. A second call for a covered trade only
        verifies again: it never sends a second blind stop.
        """
        if type(binding) is not TradeBinding:
            raise ProtectionError("PROTECTION_BINDING_REFUSED")
        trade_id = binding.trade.trade_id
        existing = self._covers.get(trade_id)
        if existing is not None:
            existing.fills = _merge(existing.fills, fills)
            return await self.verify(trade_id)
        cover = Cover(
            binding=binding,
            trade=binding.trade,
            fills=_merge((), fills),
            deadline_mono_ns=binding.trade.protection_deadline_mono_ns,
        )
        self._covers[trade_id] = cover
        await self._place_stop(cover)
        return cover.status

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
        now = self._now()
        if now >= cover.deadline_mono_ns:
            await self.emergency(cover.trade.trade_id, CloseRole.EMERGENCY)
            return
        if cover.attempt + 1 > MAX_COVER_ATTEMPTS:
            await self.emergency(cover.trade.trade_id, CloseRole.EMERGENCY)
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
            await self.emergency(cover.trade.trade_id, CloseRole.EMERGENCY)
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
        if report.status in {SystemStatus.NOT_SENT, SystemStatus.REFUSED}:
            # No byte left: the cover is missing just as after a rejection (RC-P01).
            cover.algo, effects = apply_algo_evidence(
                algo, LocalEvidence(LocalAction.NOT_SENT, now)
            )
            await self._act(cover, effects)
            return
        if report.status is SystemStatus.DUPLICATE:
            # The row exists (a restart or a racing caller): never a second blind stop.
            cover.algo, _ = apply_algo_evidence(algo, LocalEvidence(LocalAction.TX2_COMMITTED, now))
            cover.algo, effects = apply_algo_evidence(
                cover.algo, LocalEvidence(LocalAction.RESTART_UNRESOLVED, self._now())
            )
            await self._act(cover, effects)
            return
        cover.algo, _ = apply_algo_evidence(algo, LocalEvidence(LocalAction.TX2_COMMITTED, now))
        result = report.result
        if report.status is SystemStatus.UNKNOWN_OUTCOME or result is None:
            cover.algo, effects = apply_algo_evidence(
                cover.algo, LocalEvidence(LocalAction.RESTART_UNRESOLVED, self._now())
            )
            await self._act(cover, effects)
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

    async def _query(self, cover: Cover) -> None:
        """The machine asked for a read of the stop by its client algo id (never a resend)."""
        algo = cover.algo
        if algo is None:
            return
        result = await self._reads.algo_by_client_id(
            algo.key, algo.client_id, deadline_ns=self._deadline()
        )
        await self._algo_result(cover, result, EvidenceSource.QUERY)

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
            await self.emergency(cover.trade.trade_id, CloseRole.EMERGENCY)
            return
        if kinds & _REPLACING:
            await self._replace_soon(cover)
            return
        if AlgoEffectKind.START_PROTECTION_CHECK in kinds:
            await self.verify(cover.trade.trade_id)
            return
        if (
            kinds & _READS
            and not any(effect.due_mono_ns is not None for effect in effects)
            and cover.algo is not None
            and cover.algo.state is not AlgoState.REJECTED
        ):
            await self.verify(cover.trade.trade_id)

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

    async def verify(self, trade_id: str) -> ProtectionStatus:  # noqa: PLR0911
        """Run the join and let the trade machine judge it; act on its effects."""
        cover = self.cover(trade_id)
        if cover.status in {ProtectionStatus.CLOSING, ProtectionStatus.FLAT}:
            return await self._verify_close(cover)
        state, evidence = await self.join(trade_id)
        try:
            cover.trade, effects = trade_step(
                cover.trade, TradeReconcileEvidence(evidence, None, None)
            )
        except ValueError as error:
            cover.incidents.append(str(error))
            cover.status = ProtectionStatus.UNKNOWN
            return cover.status
        if state is ProtectionReadState.PROTECTED:
            cover.status = ProtectionStatus.VERIFIED
            await self._retire(cover)
            return cover.status
        if state is ProtectionReadState.FLAT:
            cover.status = ProtectionStatus.FLAT
            await self._cleanup(cover)
            return cover.status
        if state is ProtectionReadState.UNKNOWN:
            # RC-FT10: a failed store read is UNKNOWN, never MISSING, and no second stop.
            cover.status = ProtectionStatus.UNKNOWN
            if TradeEffectKind.EMERGENCY_CLOSE in effects:
                await self.emergency(trade_id, CloseRole.EMERGENCY)
            return cover.status
        cover.status = ProtectionStatus.MISSING
        cover.alarms.append(RiskCode.MISSING_PROTECTION)
        if TradeEffectKind.EMERGENCY_CLOSE in effects:
            await self.emergency(trade_id, CloseRole.EMERGENCY)
            return cover.status
        # Inside the deadline: re-place a vanished stop (RC-FT08) or resize a short one
        # (RC-FT06). A working stop of ours that covers less stays until the new one verifies.
        await self._replace_soon(cover)
        return cover.status

    async def _retire(self, cover: Cover) -> None:
        """After a verified cover, cancel the stops it replaced (by our own client id)."""
        retired = cover.retired
        for record in retired:
            if record.state in _CANCELABLE:
                await self._cancel(cover, record.client_id, OrderStore.ALGO)
        cover.retired = ()

    async def _cancel(self, cover: Cover, target: str, store: OrderStore) -> None:
        slot = _slot_of(cover, target)
        if slot is None:
            # Not one of this trade's own protective orders: never touched.
            cover.incidents.append("PROTECTION_CANCEL_TARGET_REFUSED")
            return
        request = cancel_request(
            cover.binding, target, store, purpose=DispatchPurpose.CLEANUP, slot=slot
        )
        report = await self._writer.submit_system(
            request,
            family=cover.trade.family,
            envelope=None,
            origin=GateOrigin.SYSTEM,
            trade_id=cover.trade.trade_id,
            safety_exit=False,
            deadline_ns=self._deadline(),
        )
        if report.status is not SystemStatus.RECORDED:
            cover.incidents.append(f"PROTECTION_CANCEL_{report.status.value}")

    # --- the closes ---------------------------------------------------------------------------
    async def emergency(  # noqa: PLR0911 - each close precondition returns at its own step
        self, trade_id: str, role: CloseRole, *, fraction: Decimal | None = None
    ) -> ProtectionStatus:
        """A reduce-only MARKET close of the actual position (9.4), journaled as a safety exit.

        EMERGENCY, BACKSTOP (bkp), BREACH (brc) and KILL (kfl) close the whole position;
        LIQ_REDUCE (lqr) reduces it by protect.liq.reduce_fraction rounded down to the step.
        One close per role and trade is in flight at a time: a repeat verifies instead.
        """
        cover = self.cover(trade_id)
        if role in cover.closes and cover.status in {
            ProtectionStatus.CLOSING,
            ProtectionStatus.FLAT,
        }:
            return await self._verify_close(cover)
        position, _ = await self._position(cover)
        if position is None:
            cover.status = ProtectionStatus.UNKNOWN
            cover.incidents.append("PROTECTION_CLOSE_POSITION_UNKNOWN")
            return cover.status
        held = position.signed_quantity
        if held == 0:
            cover.status = ProtectionStatus.FLAT
            await self._cleanup(cover)
            return cover.status
        if (held > 0) != cover.long:
            # Never a close that could open or flip: the position is not this trade's side.
            cover.incidents.append("PROTECTION_CLOSE_SIDE_MISMATCH")
            cover.status = ProtectionStatus.UNKNOWN
            return cover.status
        quantity = abs(held)
        if fraction is not None:
            quantity = _floor(quantity * fraction, cover.binding.spec.step)
            if quantity <= 0:
                cover.incidents.append("PROTECTION_REDUCE_BELOW_STEP")
                return cover.status
        attempt = cover.closes.get(role, -1) + 1
        if attempt > MAX_COVER_ATTEMPTS:
            cover.incidents.append("PROTECTION_CLOSE_ATTEMPTS_EXHAUSTED")
            return cover.status
        cover.closes[role] = attempt
        request = close_request(cover.binding, role, quantity, long=cover.long, attempt=attempt)
        report = await self._writer.submit_system(
            request,
            family=cover.trade.family,
            envelope=request.envelope,
            origin=GateOrigin.SYSTEM,
            trade_id=cover.trade.trade_id,
            safety_exit=True,
            deadline_ns=self._deadline(),
        )
        if report.status in {SystemStatus.RECORDED, SystemStatus.UNKNOWN_OUTCOME}:
            if fraction is None:
                cover.status = ProtectionStatus.CLOSING
                cover.alarms.append(RiskCode.MISSING_PROTECTION)
                self._record_close(cover, request)
            # A partial reduction (LIQ_REDUCE) is not a close: its own reducing fill reaches
            # the trade machine through on_fills, and the stop stays as it is.
        else:
            cover.incidents.append(f"PROTECTION_CLOSE_{report.status.value}")
        if fraction is None:
            return await self._verify_close(cover)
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

    async def _verify_close(self, cover: Cover) -> ProtectionStatus:
        position, _ = await self._position(cover)
        if position is not None and position.signed_quantity == 0:
            cover.status = ProtectionStatus.FLAT
            await self._cleanup(cover)
        return cover.status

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
        try:
            cover.trade, effects = trade_step(
                cover.trade, TradeFillEvidence(_merge((), fills), self._now())
            )
        except ValueError as error:
            cover.incidents.append(str(error))
            return cover.status
        cover.fills = _merge(
            cover.fills, tuple(f for f in fills if f.side is cover.trade.entry_side)
        )
        if TradeEffectKind.PROTECT_FILL in effects and cover.status not in {
            ProtectionStatus.CLOSING,
            ProtectionStatus.FLAT,
        }:
            cover.status = ProtectionStatus.PENDING
            return await self.verify(trade_id)
        return cover.status

    async def on_algo_event(self, trade_id: str, event: AlgoEvent) -> None:
        """ALGO_UPDATE of our stop: the machine decides (REJECTED, EXPIRED, TRIGGERING stall)."""
        cover = self.cover(trade_id)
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

    async def tick(self) -> None:
        """Timers: the original deadline, the trigger stall and the verification reads."""
        now = self._now()
        for cover in tuple(self._covers.values()):
            if cover.status is ProtectionStatus.FLAT:
                continue
            if cover.status is ProtectionStatus.CLOSING:
                await self._verify_close(cover)
                continue
            if cover.retry_pending:
                cover.retry_pending = False
                await self._place_stop(cover)
                continue
            algo = cover.algo
            if algo is not None:
                cover.algo, effects = apply_algo_evidence(algo, TimerEvidence(now))
                if effects:
                    await self._act(cover, effects)
                    continue
                if algo.state is AlgoState.TRIGGERED or (algo.triggering_since_mono_ns is not None):
                    await self._query(cover)
                    continue
            cover.trade, trade_effects = trade_step(cover.trade, TimerEvidence(now))
            if TradeEffectKind.EMERGENCY_CLOSE in trade_effects:
                await self.emergency(cover.trade.trade_id, CloseRole.EMERGENCY)
            elif cover.status is not ProtectionStatus.VERIFIED:
                await self.verify(cover.trade.trade_id)

    async def observe_mark(self, trade_id: str, mark: Decimal) -> ProtectionStatus:
        """The backstop (9.4): the mark at or beyond the trigger for protect.backstop.breach_hold_s
        with no ALGO_UPDATE progress since the breach began gives a reduce-only close (bkp).

        It supplements the exchange-side stop, never replaces it."""
        cover = self.cover(trade_id)
        if not self._keys.backstop_enabled or cover.status in {
            ProtectionStatus.CLOSING,
            ProtectionStatus.FLAT,
        }:
            return cover.status
        if type(mark) is not Decimal or not mark.is_finite() or mark <= 0:
            raise ProtectionError("PROTECTION_MARK_REFUSED")
        now = self._now()
        trigger = cover.trade.stop.trigger_price
        if not stop_breached(long=cover.long, trigger=trigger, mark=mark):
            cover.breach_since_mono_ns = None
            return cover.status
        if cover.breach_since_mono_ns is None:
            cover.breach_since_mono_ns = now
            return cover.status
        held = now - cover.breach_since_mono_ns
        progress = cover.last_algo_progress_mono_ns
        if held >= self._keys.breach_hold_s * 1_000_000_000 and (
            progress is None or progress <= cover.breach_since_mono_ns
        ):
            return await self.emergency(trade_id, CloseRole.BACKSTOP)
        return cover.status

    # --- moves, take-profit, trailing -----------------------------------------------------------
    async def move_stop(  # noqa: C901, PLR0911, PLR0912 - each EX-50/9.4 step returns
        self,
        trade_id: str,
        trigger: Decimal,
        *,
        mark: Decimal,
        approval: ApprovedProtectionIntent | None = None,
        coexistence: bool = False,
    ) -> MoveOutcome:
        """EX-50 / 9.4: a tighter stop through the reduce-only path; a looser one is refused
        under REFUSE, or needs the sealed approval of the full Risk chain.

        Coexistence proven: place the new stop, verify, then cancel the old (no gap). Otherwise
        cancel, place and verify at once; the gap is measured against protect.replace.max_gap_ms;
        if the place fails the old stop is re-placed once, then the emergency close.
        """
        cover = self.cover(trade_id)
        if cover.status is not ProtectionStatus.VERIFIED or cover.algo is None:
            return MoveOutcome(applied=False, code=RiskCode.MISSING_PROTECTION)
        for value in (trigger, mark):
            if type(value) is not Decimal or not value.is_finite() or value <= 0:
                raise ProtectionError("PROTECTION_TRIGGER_REFUSED")
        if stop_breached(long=cover.long, trigger=trigger, mark=mark):
            return MoveOutcome(applied=False, code=RiskCode.STOP_ALREADY_CROSSED)
        current = cover.trade.stop.trigger_price
        widening = loosens(long=cover.long, current=current, proposed=trigger)
        if widening and (self._keys.loosen_policy is LoosenPolicy.REFUSE or approval is None):
            return MoveOutcome(applied=False, code=RiskCode.STOP_LOOSENING_REFUSED)
        old, before, binding = cover.algo, cover.trade, cover.binding
        try:
            # The trade machine re-checks the loosening approval's binding itself.
            cover.trade, _ = trade_step(
                before,
                TradeCommandEvidence(
                    TradeAction.ADJUST, _stop_probe(old.request, trigger), self._now(), approval
                ),
            )
        except ValueError:
            return MoveOutcome(applied=False, code=RiskCode.STOP_LOOSENING_REFUSED)
        if widening:
            cover.binding = replace(
                binding, envelope=replace(binding.envelope, declared_stop=trigger)
            )
        started = self._now()
        cover.deadline_mono_ns = started + self._keys.replace_max_gap_ms * NS_PER_MS
        if not coexistence:
            await self._cancel(cover, old.client_id, OrderStore.ALGO)
            cover.retired = (*cover.retired, old)
            cover.algo = None
        await self._place_stop(cover)
        if _status(cover) is ProtectionStatus.PENDING:
            await self.verify(trade_id)
        gap = None if coexistence else self._now() - started
        if gap is not None:
            cover.gaps_ns.append(gap)
        if _status(cover) is ProtectionStatus.VERIFIED:
            return MoveOutcome(applied=True, gap_ns=gap)
        if _status(cover) in {ProtectionStatus.CLOSING, ProtectionStatus.FLAT}:
            return MoveOutcome(applied=False, code=RiskCode.MISSING_PROTECTION, gap_ns=gap)
        # The new stop failed: re-place the old one once, then the emergency close.
        cover.trade, cover.binding = replace(before, state=TradeState.ADJUSTING), binding
        cover.deadline_mono_ns = self._now() + self._keys.replace_max_gap_ms * NS_PER_MS
        await self._place_stop(cover)
        if _status(cover) is ProtectionStatus.PENDING:
            await self.verify(trade_id)
        if _status(cover) not in {
            ProtectionStatus.VERIFIED,
            ProtectionStatus.CLOSING,
            ProtectionStatus.FLAT,
        }:
            await self.emergency(trade_id, CloseRole.EMERGENCY)
        return MoveOutcome(applied=False, code=RiskCode.MISSING_PROTECTION, gap_ns=gap)

    async def add_take_profit(
        self, trade_id: str, *, price: Decimal, quantity: Decimal
    ) -> SystemReport:
        """exec.tp.kind take-profit; it may move either way and is canceled at flat."""
        cover = self.cover(trade_id)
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


def _slot_of(cover: Cover, target: str) -> int | None:
    """The CLEANUP key slot of one own protective order: a stop's own attempt (+1), an extra's
    index (+200); a second cancel of the same order is therefore a DUPLICATE, never resent."""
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


def is_coin_m(segment: ContractVenue) -> bool:
    return segment is ContractVenue.COIN_M


__all__ = (
    "CALLBACK_RATE_MAX",
    "CALLBACK_RATE_MIN",
    "PINNED_PRICE_PROTECT",
    "PINNED_WORKING_TYPE",
    "CloseMethod",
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
    "close_request",
    "is_coin_m",
    "loosens",
    "own_rows",
    "stop_breached",
    "system_envelope",
    "take_profit_request",
    "trailing_request",
)
