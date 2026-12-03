"""P5 E2 pure dispatch/protection plans; requests are data, never send authority.

All clocks/configuration/native evidence are explicit inputs. Approval, ids and
venue DTOs retain their existing contracts. Gate bytes and signing stay outside.
"""

from collections.abc import Callable
from dataclasses import dataclass, replace
from decimal import ROUND_CEILING, ROUND_FLOOR, Context, Decimal, localcontext
from enum import StrEnum
from typing import Final

from trader_domain.contract_family import ContractVenue
from trader_domain.exchange_models import Side
from trader_domain.exec_ids import (
    BookLetter,
    ClientIdRole,
    DispatchKey,
    DispatchPurpose,
    Ownership,
    client_id,
)
from trader_domain.exec_machine import TradeRecord
from trader_domain.guard_wire import AuthorityKind, GateEffect, GateEnvelope, GateOrigin, MarginMode
from trader_domain.manage_vocab import (
    INTENT_ACTION_OF,
    ManageAction,
    ManageStep,
    PlannedTakeProfit,
    TakeProfitKind,
)
from trader_domain.risk_codes import RiskCode
from trader_domain.risk_inputs import DepthLevel, InstrumentRiskSpec
from trader_domain.risk_intent import (
    MAX_TAKE_PROFITS,
    IntentAction,
    IntentKey,
    OrderKind,
    RiskBook,
    TimeInForce,
    TradeIntent,
    WorkingType,
    trade_intent_id,
)
from trader_domain.risk_money import LiquidationStatus
from trader_domain.risk_verdict import ApprovedOrderIntent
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
    VenueCapabilities,
    VenueFill,
    VenuePosition,
    VenueScope,
)
from trader_domain.venues import BINANCE_SEGMENTS, InstrumentKey

_NS: Final = 1_000_000_000
_BPS: Final = 10_000
_GTD_MIN_S: Final = 600
_MATH: Final = Context(prec=180)
_BOOKS: Final = {
    RiskBook.LIVE: BookLetter.LIVE,
    RiskBook.PAPER: BookLetter.PAPER,
    RiskBook.SIMULATION: BookLetter.SIMULATION,
    RiskBook.BACKTEST: BookLetter.BACKTEST,
}
# A total native-segment policy table avoids a Binance binary fallback for other venues.
_NO_RESTING: Final = {
    ContractVenue.USD_M: False,
    ContractVenue.COIN_M: True,
    ContractVenue.BYBIT_LINEAR: False,
    ContractVenue.OKX_SWAP: False,
    ContractVenue.KRAKEN_PF: False,
}


class RemainderPolicy(StrEnum):
    CANCEL_AFTER_FIRST_FILL = "CANCEL_AFTER_FIRST_FILL"
    KEEP_UNTIL_EXPIRY = "KEEP_UNTIL_EXPIRY"


@dataclass(frozen=True, slots=True)
class Refusal:
    code: RiskCode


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


def plan_management_order(
    *,
    original_request: OrderRequest,
    intent: TradeIntent,
    step: ManageStep,
    scope: VenueScope,
    key: InstrumentKey,
    entry_side: Side,
) -> OrderRequest:
    """Plan an ordinary reducing order; no admission, approval or new deadline."""
    quantity = step.quantity
    if (
        quantity is None
        or step.action not in {ManageAction.CLOSE, ManageAction.REDUCE}
        or original_request.envelope is None
        or (entry_side is not Side.BUY and entry_side is not Side.SELL)
    ):
        raise ValueError("MANAGEMENT_ORDER_FACTS_REQUIRED")
    if intent.action is not INTENT_ACTION_OF[step.action]:
        raise ValueError("MANAGEMENT_ORDER_ACTION_MISMATCH")
    purpose, role = (
        (DispatchPurpose.MANAGEMENT_CLOSE, ClientIdRole.CLS)
        if step.action is ManageAction.CLOSE
        else (DispatchPurpose.MANAGEMENT_REDUCE, ClientIdRole.RED)
    )
    dispatch = DispatchKey(intent.intent_id, purpose, 0, 0)
    return OrderRequest(
        scope=scope,
        key=key,
        dispatch_key=dispatch,
        envelope=system_envelope(original_request.envelope),
        client_id=client_id(dispatch, role, _BOOKS[scope.book], key.segment, 0),
        side=Side.SELL if entry_side is Side.BUY else Side.BUY,
        stp=StpMode.EXPIRE_MAKER,
        resp_type=RespType.RESULT,
        order_type=OrderType.MARKET,
        quantity=quantity,
        price=None,
        tif=None,
        good_till_date_ms=None,
        reduce_only=True,
    )


def plan_entry_cancel(
    *,
    scope: VenueScope,
    key: InstrumentKey,
    dispatch_key: DispatchKey,
    entry_client_id: str,
) -> CancelRequest:
    """Original single-entry cancellation DATA; actual ownership stays with its caller."""
    if dispatch_key.purpose is not DispatchPurpose.CANCEL_ENTRY:
        raise ValueError("ENTRY_CANCEL_PURPOSE_REQUIRED")
    return CancelRequest(
        scope=scope,
        key=key,
        dispatch_key=dispatch_key,
        client_id=entry_client_id,
        venue_order_id=None,
        store=OrderStore.ORDER,
    )


def plan_take_profit_request(  # noqa: PLR0913 -- Explicit original request facts; no manufactured TradeRecord/Cover.
    *,
    scope: VenueScope,
    key: InstrumentKey,
    dispatch_key: DispatchKey,
    envelope: GateEnvelope,
    kind: TakeProfitKind,
    price: Decimal,
    quantity: Decimal,
    entry_side: Side,
    revision: int,
) -> OrderRequest | AlgoRequest:
    """The original TP constructor, shared by the existing Desk and ordinary TP."""
    if (
        type(kind) is not TakeProfitKind
        or (entry_side is not Side.BUY and entry_side is not Side.SELL)
        or dispatch_key.purpose is not DispatchPurpose.PROTECT_TP
    ):
        raise ValueError("TAKE_PROFIT_ORIGINAL_REQUEST_FACTS_REQUIRED")
    cid = client_id(dispatch_key, ClientIdRole.TKP, _BOOKS[scope.book], scope.segment, revision)
    side = Side.SELL if entry_side is Side.BUY else Side.BUY
    if kind is TakeProfitKind.REDUCE_ONLY_LIMIT:
        return OrderRequest(
            scope=scope,
            key=key,
            dispatch_key=dispatch_key,
            envelope=envelope,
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
        scope=scope,
        key=key,
        dispatch_key=dispatch_key,
        envelope=envelope,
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
        working_type=WorkingType.MARK_PRICE,
        reduce_only=True,
        close_position=False,
        price_protect=False,
        callback_rate=None,
        activation_price=None,
    )


def plan_management_take_profit(
    *,
    original_request: OrderRequest,
    intent: TradeIntent,
    plan: PlannedTakeProfit,
    kind: TakeProfitKind,
    scope: VenueScope,
    key: InstrumentKey,
    entry_side: Side,
) -> OrderRequest | AlgoRequest:
    """Raw ordinary TP plan; the caller retains all Core/Risk/Guard/H/FULL checks."""
    if (
        type(plan) is not PlannedTakeProfit
        or original_request.envelope is None
        or intent.action not in {IntentAction.CLOSE, IntentAction.REDUCE}
        or intent.book is not scope.book
        or intent.instrument_key != key
        or original_request.scope != scope
        or original_request.key != key
        or original_request.side is not entry_side
        or intent.order_kind
        is not (OrderKind.LIMIT if kind is TakeProfitKind.REDUCE_ONLY_LIMIT else OrderKind.MARKET)
        or intent.entry_price
        != (plan.target.price if kind is TakeProfitKind.REDUCE_ONLY_LIMIT else None)
    ):
        raise ValueError("MANAGEMENT_TP_ORIGINAL_REQUEST_FACTS_REQUIRED")
    return plan_take_profit_request(
        scope=scope,
        key=key,
        dispatch_key=DispatchKey(intent.intent_id, DispatchPurpose.PROTECT_TP, 0, 0),
        envelope=system_envelope(original_request.envelope),
        kind=kind,
        price=plan.target.price,
        quantity=plan.target.quantity,
        entry_side=entry_side,
        revision=0,
    )


def plan_management_entry_cancel(
    *, original_request: OrderRequest, intent: TradeIntent, step: ManageStep
) -> CancelRequest:
    """Cancel the same original PRIMARY entry, without creating dispatch authority."""
    if (
        step.action is not ManageAction.CANCEL_ENTRY
        or step.quantity is not None
        or original_request.envelope is None
        or original_request.dispatch_key.purpose is not DispatchPurpose.PRIMARY
        or original_request.reduce_only
    ):
        raise ValueError("MANAGEMENT_CANCEL_ENTRY_FACTS_REQUIRED")
    if intent.action is not INTENT_ACTION_OF[step.action]:
        raise ValueError("MANAGEMENT_CANCEL_ENTRY_ACTION_MISMATCH")
    if (
        intent.book is not original_request.scope.book
        or intent.instrument_key != original_request.key
        or intent.target_ref != original_request.client_id
    ):
        raise ValueError("MANAGEMENT_CANCEL_ENTRY_TARGET_MISMATCH")
    return plan_entry_cancel(
        scope=original_request.scope,
        key=original_request.key,
        dispatch_key=DispatchKey(intent.intent_id, DispatchPurpose.CANCEL_ENTRY, 0, 0),
        entry_client_id=original_request.client_id,
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class PlanFacts:
    scope: VenueScope
    capabilities: VenueCapabilities
    dispatch_key: DispatchKey
    role: ClientIdRole
    revision: int
    reference_price: Decimal
    mark_price: Decimal
    liquidation_price: Decimal | None
    best_opposite: Decimal
    max_slippage_bps: Decimal
    now_utc_ns: int
    now_mono_ns: int
    gtd_s: int
    gtx_ttl_s: int
    resting_allowed: bool
    remainder_policy: RemainderPolicy
    protection_deadline_mono_ns: int
    # Supplemental planning DATA. The native producer must bind the status to
    # its original risk result; absent metadata never means a known absent root.
    liquidation_status: LiquidationStatus | None = None


@dataclass(frozen=True, slots=True)
class ProtectionPlan:
    stop: AlgoRequest
    take_profits: tuple[AlgoRequest, ...]
    trailing: AlgoRequest | None
    deadline_mono_ns: int
    remainder_policy: RemainderPolicy


@dataclass(frozen=True, slots=True)
class DispatchPlan:
    approved: ApprovedOrderIntent
    request: OrderRequest
    protection: ProtectionPlan
    entry_cancel_due_mono_ns: int | None


@dataclass(frozen=True, slots=True, kw_only=True)
class ProtectionContext:
    trade: TradeRecord
    revision: int
    position: VenuePosition
    spec: InstrumentRiskSpec
    dispatch_key: DispatchKey
    envelope: GateEnvelope
    now_mono_ns: int
    position_observed_mono_ns: int
    max_position_age_ns: int
    remainder_policy: RemainderPolicy
    liquidation_status: LiquidationStatus | None = None


@dataclass(frozen=True, slots=True)
class SystemIntent:
    key: IntentKey
    trigger_ref: str
    purpose: DispatchPurpose
    request: OrderRequest | AlgoRequest | CancelRequest
    origin: GateOrigin

    def __post_init__(self) -> None:
        if (
            self.origin is not GateOrigin.SYSTEM
            or self.trigger_ref != self.key.trigger_ref
            or self.request.dispatch_key.intent_id != trade_intent_id(self.key)
            or self.request.dispatch_key.purpose is not self.purpose
        ):
            raise ValueError("E2_SYSTEM_IDENTITY_MISMATCH")
        if (self.request.scope.book, self.request.scope.segment, self.request.key.symbol) != (
            self.key.book,
            self.key.venue,
            self.key.symbol,
        ):
            raise ValueError("E2_SYSTEM_IDENTITY_MISMATCH")
        if (
            isinstance(self.request, (OrderRequest, AlgoRequest))
            and self.request.envelope is not None
        ) and (
            self.request.envelope.origin is not GateOrigin.SYSTEM
            or self.request.envelope.effect is not GateEffect.RISK_REDUCING
        ):
            raise ValueError("E2_SYSTEM_ENVELOPE_MISMATCH")
        if isinstance(self.request, (OrderRequest, AlgoRequest)) and not (
            self.request.reduce_only
            or (type(self.request) is AlgoRequest and self.request.close_position)
        ):
            raise ValueError("E2_SYSTEM_RISK_INCREASE")


@dataclass(frozen=True, slots=True)
class TwapSlice:
    key: DispatchKey
    quantity: Decimal
    due_mono_ns: int


def _money(value: object, *, zero: bool = False) -> bool:
    return type(value) is Decimal and value.is_finite() and (value >= 0 if zero else value > 0)


def _uint(value: object) -> bool:
    return type(value) is int and value >= 0


def _native_bool(value: object) -> bool:
    return type(value) is bool


def _rounded(value: Decimal, step: Decimal, *, up: bool) -> Decimal:
    with localcontext(_MATH):
        rounding = ROUND_CEILING if up else ROUND_FLOOR
        return (value / step).to_integral_value(rounding=rounding) * step


def cap_price(side: Side, reference: Decimal, bps: Decimal, spec: InstrumentRiskSpec) -> Decimal:
    if (
        type(side) is not Side
        or side not in {Side.BUY, Side.SELL}
        or (not _money(reference) or not _money(bps, zero=True) or bps >= _BPS)
    ):
        raise ValueError("E2_INVALID_PRICE_CAP")
    spec = InstrumentRiskSpec.model_validate(spec, strict=True)
    with localcontext(_MATH):
        fraction = bps / Decimal(10_000)
        cap = reference * (1 + fraction if side is Side.BUY else 1 - fraction)
    return _rounded(cap, spec.tick, up=side is Side.SELL)


def _facts(approved: ApprovedOrderIntent, spec: InstrumentRiskSpec, facts: PlanFacts) -> None:
    if type(facts) is not PlanFacts or type(facts.scope) is not VenueScope:
        raise ValueError("E2_INVALID_PLAN_FACTS")
    if (
        (approved.book, approved.key, approved.family) != (facts.scope.book, spec.key, spec.family)
        or (facts.scope.segment, facts.capabilities.scope) != (spec.venue, facts.scope)
        or facts.dispatch_key.intent_id != approved.intent_id
    ):
        raise ValueError("E2_PLAN_BINDING_MISMATCH")
    if facts.dispatch_key.purpose is not DispatchPurpose.PRIMARY or facts.role not in {
        ClientIdRole.ENT,
        ClientIdRole.ADD,
        ClientIdRole.MAN,
        ClientIdRole.RPL,
    }:
        raise ValueError("E2_INVALID_ENTRY_ROLE")
    if not all(
        _uint(value)
        for value in (
            facts.now_utc_ns,
            facts.now_mono_ns,
            facts.protection_deadline_mono_ns,
            facts.revision,
        )
    ) or not all(type(value) is int and value > 0 for value in (facts.gtd_s, facts.gtx_ttl_s)):
        raise ValueError("E2_INVALID_PLAN_TIME")
    if (
        facts.gtd_s <= _GTD_MIN_S
        or not _native_bool(facts.resting_allowed)
        or (not isinstance(facts.remainder_policy, RemainderPolicy))
    ):
        raise ValueError("E2_INVALID_PLAN_CONFIG")
    if not all(
        _money(value)
        for value in (
            facts.reference_price,
            facts.mark_price,
            facts.best_opposite,
        )
    ) or (facts.liquidation_price is not None and not _money(facts.liquidation_price)):
        raise ValueError("E2_INVALID_PLAN_PRICE")
    status = facts.liquidation_status
    if status is not None and (
        type(status) is not LiquidationStatus
        or status not in {LiquidationStatus.PRICE, LiquidationStatus.NONE}
        or (status is LiquidationStatus.PRICE) != (facts.liquidation_price is not None)
    ):
        raise ValueError("E2_INVALID_PLAN_LIQUIDATION")


def _envelope(approved: ApprovedOrderIntent) -> GateEnvelope:
    provenance = approved.provenance
    if provenance is None:
        raise ValueError("E2_MISSING_APPROVAL_PROVENANCE")
    return GateEnvelope(
        origin=GateOrigin(provenance.origin.value),
        effect=GateEffect.RISK_INCREASING,
        reference_symbol=provenance.reference_symbol,
        authority_ref=provenance.authority_ref,
        authority_kind=None
        if provenance.authority_kind is None
        else AuthorityKind(provenance.authority_kind.value),
        declared_stop=provenance.declared_stop,
        worst_entry_price=provenance.worst_entry_price,
        target_leverage=approved.target_leverage,
        margin_type=MarginMode(approved.target_margin_type.value),
        ceiling_set_sha256=provenance.ceiling_set_sha256,
        guard_facts_sha256=provenance.guard_snapshot_sha256,
        facts_seq=provenance.guard_facts_seq,
        mark_event_ms=provenance.mark_event_ms,
        bracket_sha256=provenance.bracket_sha256,
    )


def _quantity(quantity: Decimal, price: Decimal, spec: InstrumentRiskSpec, *, market: bool) -> bool:
    step = spec.market_step if market else spec.step
    minimum = spec.market_min_qty if market else spec.min_qty
    maximum = spec.market_max_qty if market else spec.max_qty
    if not minimum <= quantity <= maximum or _rounded(quantity, step, up=False) != quantity:
        return False
    with localcontext(_MATH):
        notional = quantity * price
        if spec.contract_size is not None:
            notional = quantity * spec.contract_size
        elif spec.contract_value is not None:
            notional *= spec.contract_value
    return spec.min_notional is None or notional >= spec.min_notional


def _entry_tif(
    approved: ApprovedOrderIntent, facts: PlanFacts
) -> tuple[Tif, int | None, int | None]:
    tif = approved.time_in_force
    if approved.order_kind is OrderKind.MARKET:
        return Tif.IOC, None, None
    if tif in {TimeInForce.GTC, TimeInForce.GTX}:
        if not facts.resting_allowed or _NO_RESTING[facts.scope.segment]:
            raise ValueError("E2_RESTING_ENTRY_REFUSED")
        if tif is TimeInForce.GTX:
            if facts.capabilities.post_only_tif is not Tif.GTX:
                raise ValueError("E2_UNVERIFIED_POST_ONLY")
            return Tif.GTX, None, facts.now_mono_ns + facts.gtx_ttl_s * _NS
        if not facts.capabilities.gtd:
            raise ValueError("E2_UNSUPPORTED_GTD")
        return Tif.GTD, (facts.now_utc_ns // _NS + facts.gtd_s) * 1000, None
    if tif is TimeInForce.IOC:
        return Tif.IOC, None, None
    if tif is TimeInForce.FOK:
        return Tif.FOK, None, None
    raise ValueError("E2_INVALID_TIME_IN_FORCE")


@dataclass(frozen=True, slots=True)
class _StopIdentity:
    scope: VenueScope
    key: InstrumentKey
    dispatch: DispatchKey
    revision: int


def _stop_request(
    identity: _StopIdentity,
    envelope: GateEnvelope,
    trigger: Decimal,
    quantity: Decimal,
    *,
    whole: bool,
    side: Side,
) -> AlgoRequest:
    scope, key, dispatch, revision = (
        identity.scope,
        identity.key,
        identity.dispatch,
        identity.revision,
    )
    return AlgoRequest(
        scope=scope,
        key=key,
        dispatch_key=dispatch,
        envelope=envelope,
        client_id=client_id(
            dispatch, ClientIdRole.STP, _BOOKS[scope.book], scope.segment, revision
        ),
        side=side,
        stp=StpMode.EXPIRE_MAKER,
        resp_type=RespType.ACK,
        algo_type=AlgoType.STOP_MARKET,
        quantity=None if whole else quantity,
        trigger_price=trigger,
        limit_price=None,
        tif=None,
        good_till_date_ms=None,
        working_type=WorkingType.MARK_PRICE,
        reduce_only=not whole,
        close_position=whole,
        price_protect=False,
        callback_rate=None,
        activation_price=None,
    )


def _entry_stop(
    approved: ApprovedOrderIntent,
    spec: InstrumentRiskSpec,
    facts: PlanFacts,
    envelope: GateEnvelope,
) -> AlgoRequest:
    side = Side.SELL if approved.side is Side.BUY else Side.BUY
    trigger = _rounded(approved.stop.trigger_price, spec.tick, up=approved.side is Side.BUY)
    entry = approved.entry_price
    if (
        entry is None
        or (approved.side is Side.BUY and not trigger < entry)
        or (approved.side is Side.SELL and not trigger > entry)
    ):
        raise ValueError("E2_STOP_WRONG_SIDE")
    if (approved.side is Side.BUY and trigger >= facts.mark_price) or (
        approved.side is Side.SELL and trigger <= facts.mark_price
    ):
        raise ValueError("E2_STOP_ALREADY_CROSSED")
    liquidation = facts.liquidation_price
    if liquidation is None:
        if facts.liquidation_status is not LiquidationStatus.NONE:
            raise ValueError("E2_STOP_BEYOND_LIQUIDATION")
    elif (approved.side is Side.BUY and trigger <= liquidation) or (
        approved.side is Side.SELL and trigger >= liquidation
    ):
        raise ValueError("E2_STOP_BEYOND_LIQUIDATION")
    if (
        facts.scope.book is RiskBook.LIVE
        and _NO_RESTING[facts.scope.segment]
        and (not facts.capabilities.algo_params_verified)
    ):
        raise ValueError("E2_UNVERIFIED_ALGO_PARAMETERS")
    whole = (
        facts.scope.segment in BINANCE_SEGMENTS
        and facts.capabilities.close_position_stop is not CapabilityStatus.REFUSED
    )
    dispatch = DispatchKey(
        approved.intent_id,
        DispatchPurpose.PROTECT_STOP,
        facts.dispatch_key.attempt,
        facts.dispatch_key.slice,
    )
    return replace_request_side(
        _stop_request(
            _StopIdentity(facts.scope, approved.key, dispatch, facts.revision),
            replace(envelope, effect=GateEffect.RISK_REDUCING),
            trigger,
            approved.quantity,
            whole=whole,
            side=side,
        ),
        side,
    )


def replace_request_side(request: AlgoRequest, side: Side) -> AlgoRequest:
    return AlgoRequest.model_validate(request.model_copy(update={"side": side}), strict=True)


def _entry_quote_matches(approved: ApprovedOrderIntent, facts: PlanFacts, price: Decimal) -> bool:
    crossing = (
        price >= facts.best_opposite if approved.side is Side.BUY else price <= facts.best_opposite
    )
    if approved.time_in_force is TimeInForce.GTX and approved.order_kind is not OrderKind.MARKET:
        return not crossing
    if approved.order_kind is OrderKind.MARKET:
        return crossing
    return True


def _dispatch_price(
    approved: ApprovedOrderIntent,
    spec: InstrumentRiskSpec,
    facts: PlanFacts,
    envelope: GateEnvelope,
) -> Decimal | Refusal:
    cap = cap_price(approved.side, facts.reference_price, facts.max_slippage_bps, spec)
    worst = envelope.worst_entry_price
    if worst is None:
        raise ValueError("E2_MISSING_WORST_ENTRY")
    with localcontext(_MATH):
        upper = (
            facts.mark_price * spec.percent_price_up
            if spec.percent_price_up is not None
            else Decimal("Infinity")
        )
        lower = (
            facts.mark_price * spec.percent_price_down
            if spec.percent_price_down is not None
            else Decimal(0)
        )
        if spec.market_take_bound is not None:
            upper = min(upper, facts.mark_price * (1 + spec.market_take_bound))
            lower = max(lower, facts.mark_price * (1 - spec.market_take_bound))
    if approved.side is Side.BUY:
        price = min(cap, upper, worst)
        if approved.entry_price is not None:
            price = min(price, approved.entry_price)
        price = _rounded(price, spec.tick, up=False)
        if price < lower or not _entry_quote_matches(approved, facts, price):
            return Refusal(RiskCode.EXCESSIVE_SLIPPAGE)
    else:
        price = max(cap, lower, worst)
        if approved.entry_price is not None:
            price = max(price, approved.entry_price)
        price = _rounded(price, spec.tick, up=True)
        if price > upper or not _entry_quote_matches(approved, facts, price):
            return Refusal(RiskCode.EXCESSIVE_SLIPPAGE)
    return price


def _initial_refusal(
    approved: ApprovedOrderIntent,
    spec: InstrumentRiskSpec,
    facts: PlanFacts,
) -> Refusal | None:
    if facts.now_utc_ns > approved.valid_until_utc_ns:
        return Refusal(RiskCode.STALE_INTENT)
    if not spec.is_trading:
        return Refusal(RiskCode.SYMBOL_NOT_ACTIVE)
    if approved.price_tick != spec.tick or approved.quantity_step != spec.step:
        return Refusal(RiskCode.CALC_FAILURE)
    return None


def _build_dispatch(
    approved: ApprovedOrderIntent,
    spec: InstrumentRiskSpec,
    facts: PlanFacts,
) -> DispatchPlan | Refusal:
    if type(approved) is not ApprovedOrderIntent or type(spec) is not InstrumentRiskSpec:
        raise ValueError("E2_INVALID_PLAN_INPUT")
    approved.verify()
    approved = ApprovedOrderIntent.model_validate(approved, strict=True)
    spec = InstrumentRiskSpec.model_validate(spec, strict=True)
    _facts(approved, spec, facts)
    refusal = _initial_refusal(approved, spec, facts)
    if refusal is not None:
        return refusal
    envelope = _envelope(approved)
    price = _dispatch_price(approved, spec, facts, envelope)
    if isinstance(price, Refusal):
        return price
    if not _quantity(
        approved.quantity, price, spec, market=approved.order_kind is OrderKind.MARKET
    ):
        return Refusal(RiskCode.SIZE_BELOW_MINIMUM)
    tif, good_till, cancel_due = _entry_tif(approved, facts)
    request = OrderRequest(
        scope=facts.scope,
        key=approved.key,
        dispatch_key=facts.dispatch_key,
        envelope=envelope,
        client_id=client_id(
            facts.dispatch_key, facts.role, _BOOKS[approved.book], approved.venue, facts.revision
        ),
        side=approved.side,
        stp=StpMode.EXPIRE_TAKER,
        resp_type=RespType.RESULT,
        order_type=OrderKind.LIMIT,
        quantity=approved.quantity,
        price=price,
        tif=tif,
        good_till_date_ms=good_till,
        reduce_only=False,
    )
    stop = _entry_stop(approved, spec, facts, envelope)
    if facts.remainder_policy is RemainderPolicy.KEEP_UNTIL_EXPIRY and not stop.close_position:
        return Refusal(RiskCode.CALC_FAILURE)
    take_profits = []
    for index, level in enumerate(approved.take_profits):
        dispatch = DispatchKey(
            approved.intent_id,
            DispatchPurpose.PROTECT_TP,
            facts.dispatch_key.attempt,
            facts.dispatch_key.slice * MAX_TAKE_PROFITS + index,
        )
        tp = stop.model_copy(
            update={
                "dispatch_key": dispatch,
                "client_id": client_id(
                    dispatch,
                    ClientIdRole.TKP,
                    _BOOKS[approved.book],
                    approved.venue,
                    facts.revision,
                ),
                "algo_type": AlgoType.TAKE_PROFIT_MARKET,
                "trigger_price": level.trigger_price,
                "quantity": level.quantity,
                "reduce_only": True,
                "close_position": False,
            }
        )
        take_profits.append(AlgoRequest.model_validate(tp, strict=True))
    protection = ProtectionPlan(
        stop, tuple(take_profits), None, facts.protection_deadline_mono_ns, facts.remainder_policy
    )
    return DispatchPlan(approved, request, protection, cancel_due)


def plan_dispatch(
    approved: ApprovedOrderIntent,
    spec: InstrumentRiskSpec,
    facts: PlanFacts,
) -> DispatchPlan | Refusal:
    try:
        return _build_dispatch(approved, spec, facts)
    except (ValueError, TypeError, AttributeError, ArithmeticError):
        return Refusal(RiskCode.CALC_FAILURE)


def _build_protection(
    trade: ProtectionContext,
    fills: tuple[VenueFill, ...],
    capabilities: VenueCapabilities,
) -> ProtectionPlan | Refusal:
    if not all(
        _uint(value)
        for value in (
            trade.now_mono_ns,
            trade.position_observed_mono_ns,
            trade.max_position_age_ns,
        )
    ) or not trade.position_observed_mono_ns <= trade.now_mono_ns <= (
        trade.position_observed_mono_ns + trade.max_position_age_ns
    ):
        raise ValueError("E2_STALE_PROTECTION_POSITION")
    position = VenuePosition.model_validate(trade.position, strict=True)
    spec = InstrumentRiskSpec.model_validate(trade.spec, strict=True)
    owned = trade.trade
    if (position.scope, position.key, position.family, capabilities.scope) != (
        owned.scope,
        owned.key,
        owned.family,
        owned.scope,
    ) or (spec.key, spec.family) != (owned.key, owned.family):
        raise ValueError("E2_PROTECTION_BINDING_MISMATCH")
    if position.signed_quantity == 0 or (
        (position.signed_quantity > 0) != (owned.entry_side is Side.BUY)
    ):
        raise ValueError("E2_PROTECTION_DIRECTION_MISMATCH")
    seen: set[tuple[str, str]] = set()
    quantity = Decimal(0)
    for raw in fills:
        fill = VenueFill.model_validate(raw, strict=True)
        if (
            (fill.scope, fill.key, fill.ownership)
            != (
                owned.scope,
                owned.key,
                Ownership.OWN,
            )
            or fill.client_id not in owned.entry_client_ids
            or fill.side is not owned.entry_side
            or (fill.order_id, fill.trade_id) in seen
        ):
            raise ValueError("E2_INVALID_PROTECTION_FILL")
        seen.add((fill.order_id, fill.trade_id))
        with localcontext(_MATH):
            quantity += fill.quantity
    if quantity == 0 or quantity < abs(position.signed_quantity):
        raise ValueError("E2_UNKNOWN_PROTECTION_QUANTITY")
    if (
        trade.envelope.declared_stop is None
        or trade.envelope.effect is not GateEffect.RISK_REDUCING
    ):
        raise ValueError("E2_INVALID_PROTECTION_ENVELOPE")
    long = position.signed_quantity > 0
    trigger = _rounded(owned.stop.trigger_price, spec.tick, up=long)
    mark, liquidation = position.mark_price, position.liquidation_price
    liquidation_status = trade.liquidation_status
    declared = trade.envelope.declared_stop
    if (
        mark is None
        or liquidation_status not in {None, LiquidationStatus.PRICE, LiquidationStatus.NONE}
        or (liquidation_status is LiquidationStatus.NONE and liquidation is not None)
        or (
            liquidation_status is LiquidationStatus.PRICE
            and (liquidation is None or liquidation <= 0)
        )
        or (liquidation is None and liquidation_status is not LiquidationStatus.NONE)
        or not (
            trigger < mark
            and trigger >= declared
            and (liquidation is None or liquidation < trigger)
            if long
            else mark < trigger
            and trigger <= declared
            and (liquidation is None or trigger < liquidation)
        )
    ):
        raise ValueError("E2_INVALID_PROTECTION_TRIGGER")
    whole = (
        owned.scope.segment in BINANCE_SEGMENTS
        and capabilities.close_position_stop is not CapabilityStatus.REFUSED
    )
    if (
        owned.scope.book is RiskBook.LIVE
        and _NO_RESTING[owned.scope.segment]
        and (not capabilities.algo_params_verified)
    ):
        raise ValueError("E2_UNVERIFIED_ALGO_PARAMETERS")
    stop = replace_request_side(
        _stop_request(
            _StopIdentity(owned.scope, owned.key, trade.dispatch_key, trade.revision),
            trade.envelope,
            trigger,
            abs(position.signed_quantity),
            whole=whole,
            side=Side.SELL if long else Side.BUY,
        ),
        Side.SELL if long else Side.BUY,
    )
    if trade.remainder_policy is RemainderPolicy.KEEP_UNTIL_EXPIRY and not whole:
        raise ValueError("E2_INVALID_REMAINDER_POLICY")
    return ProtectionPlan(stop, (), None, owned.protection_deadline_mono_ns, trade.remainder_policy)


def plan_protection(
    trade: ProtectionContext,
    fills: tuple[VenueFill, ...],
    capabilities: VenueCapabilities,
) -> ProtectionPlan | Refusal:
    try:
        return _build_protection(trade, fills, capabilities)
    except (ValueError, TypeError, AttributeError, ArithmeticError):
        return Refusal(RiskCode.CALC_FAILURE)


def system_intent(
    kind: DispatchPurpose,
    trigger_ref: str,
    key: IntentKey,
    request: OrderRequest | AlgoRequest | CancelRequest,
) -> SystemIntent:
    """Bind an already planned safety request; never mint an ApprovedOrderIntent."""
    if kind in {
        DispatchPurpose.PRIMARY,
        DispatchPurpose.SETTING_MARGIN,
        DispatchPurpose.SETTING_LEVERAGE,
    }:
        raise ValueError("E2_SYSTEM_RISK_INCREASE")
    if type(key) is not IntentKey or not trigger_ref or type(trigger_ref) is not str:
        raise ValueError("E2_INVALID_SYSTEM_TRIGGER")
    if type(request) not in {OrderRequest, AlgoRequest, CancelRequest}:
        raise ValueError("E2_INVALID_SYSTEM_REQUEST")
    try:
        key = IntentKey.model_validate(key, strict=True)
        request = type(request).model_validate(request, strict=True)
    except (ValueError, TypeError, AttributeError):
        raise ValueError("E2_INVALID_SYSTEM_REQUEST") from None
    return SystemIntent(key, trigger_ref, kind, request, GateOrigin.SYSTEM)


def _visible_depth(approved: ApprovedOrderIntent, depth: tuple[DepthLevel, ...]) -> Decimal:
    visible = Decimal(0)
    for price, quantity in depth:
        if not _money(price) or not _money(quantity, zero=True):
            raise ValueError("E2_INVALID_DEPTH")
        cap = approved.entry_price
        if cap is None:
            raise ValueError("E2_UNPRICED_TWAP")
        inside = price <= cap if approved.side is Side.BUY else price >= cap
        if inside:
            with localcontext(_MATH):
                visible += quantity
    return visible


def _build_schedule(
    approved: ApprovedOrderIntent,
    depth: tuple[DepthLevel, ...],
    keys: tuple[DispatchKey, ...],
    *,
    now_mono_ns: int,
    interval_ns: int,
    max_slices: int,
    depth_fraction_trigger: Decimal,
) -> tuple[TwapSlice, ...] | Refusal:
    approved.verify()
    if approved.book not in {RiskBook.SIMULATION, RiskBook.PAPER}:
        return Refusal(RiskCode.CALC_FAILURE)
    if (
        not _uint(now_mono_ns)
        or not _uint(interval_ns)
        or interval_ns == 0
        or (
            type(max_slices) is not int
            or max_slices < 1
            or not _money(depth_fraction_trigger)
            or depth_fraction_trigger > 1
        )
        or type(depth) is not tuple
        or type(keys) is not tuple
    ):
        raise ValueError("E2_INVALID_TWAP_FACTS")
    visible = _visible_depth(approved, depth)
    if visible == 0:
        return Refusal(RiskCode.MISSING_ORDER_BOOK)
    with localcontext(_MATH):
        per_slice = _rounded(visible * depth_fraction_trigger, approved.quantity_step, up=False)
        if per_slice <= 0:
            return Refusal(RiskCode.SIZE_BELOW_MINIMUM)
        needed = int((approved.quantity / per_slice).to_integral_value(rounding=ROUND_CEILING))
    count = min(max_slices, needed)
    if len(keys) != count or len(set(keys)) != count:
        raise ValueError("E2_INVALID_SLICE_KEYS")
    result = []
    remaining = approved.quantity
    for index, dispatch in enumerate(keys):
        if (
            dispatch.intent_id != approved.intent_id
            or dispatch.purpose is not DispatchPurpose.PRIMARY
            or (dispatch.slice != index or dispatch.attempt != keys[0].attempt)
        ):
            raise ValueError("E2_INVALID_SLICE_KEYS")
        with localcontext(_MATH):
            quantity = _rounded(min(per_slice, remaining), approved.quantity_step, up=False)
            remaining -= quantity
        if quantity > 0:
            result.append(TwapSlice(dispatch, quantity, now_mono_ns + index * interval_ns))
    return tuple(result)


def twap_schedule(
    approved: ApprovedOrderIntent,
    depth: tuple[DepthLevel, ...],
    keys: tuple[DispatchKey, ...],
    *,
    now_mono_ns: int,
    interval_ns: int,
    max_slices: int,
    depth_fraction_trigger: Decimal,
) -> tuple[TwapSlice, ...] | Refusal:
    try:
        return _build_schedule(
            approved,
            depth,
            keys,
            now_mono_ns=now_mono_ns,
            interval_ns=interval_ns,
            max_slices=max_slices,
            depth_fraction_trigger=depth_fraction_trigger,
        )
    except (ValueError, TypeError, AttributeError, ArithmeticError):
        return Refusal(RiskCode.CALC_FAILURE)


def _build_slice(
    request: OrderRequest, quantity: Decimal, spec: InstrumentRiskSpec, *, market: bool
) -> OrderRequest | Refusal:
    request = OrderRequest.model_validate(request, strict=True)
    spec = InstrumentRiskSpec.model_validate(spec, strict=True)
    if (
        request.reduce_only
        or request.dispatch_key.purpose is not DispatchPurpose.PRIMARY
        or request.order_type is not OrderKind.LIMIT
        or request.price is None
        or request.tif not in {Tif.IOC, Tif.FOK}
        or not _native_bool(market)
        or (request.key, request.scope.segment) != (spec.key, spec.venue)
    ):
        raise ValueError("E14_INVALID_SLICE_REQUEST")
    if not _money(quantity) or quantity > request.quantity:
        # A slice only ever shrinks the planned quantity (P5 E14 "Must not").
        raise ValueError("E14_SLICE_RAISES_QUANTITY")
    if not _quantity(quantity, request.price, spec, market=market):
        return Refusal(RiskCode.SIZE_BELOW_MINIMUM)
    return OrderRequest.model_validate(
        request.model_copy(update={"quantity": quantity}), strict=True
    )


def slice_request(
    request: OrderRequest, quantity: Decimal, spec: InstrumentRiskSpec, *, market: bool
) -> OrderRequest | Refusal:
    """P5 E14: one TWAP slice of a planned capped-IOC entry.

    The planned request already carries the slice's own dispatch key and client id (the slice
    index is in the cid hash) and the capped price of a fresh reference; only the quantity
    changes, and only downward. ``market`` selects the filters the entry was planned with.
    """
    try:
        return _build_slice(request, quantity, spec, market=market)
    except (ValueError, TypeError, AttributeError, ArithmeticError):
        return Refusal(RiskCode.CALC_FAILURE)


def _native_paper_setting_envelope() -> Callable[[ApprovedOrderIntent], GateEnvelope]:
    """Plain envelope builder for remaining consumers."""
    return _envelope
