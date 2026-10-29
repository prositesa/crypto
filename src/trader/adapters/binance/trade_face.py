"""P5 E8 Core trade face: native builders -> bound durable context -> keyless gate.

No HTTP, signing, default request id, registry activation or runtime authority is
created here. The allowed service must supply actual journal/context, registry,
rate and gate ports. Missing suppliers refuse before RPC. The records below are
DATA, never authentication/commit/permission proofs by themselves.

This bounded implementation does not implement gate.read/recon, amendment without
current order/modify facts, COIN-M unverified algo parameters or production wiring.
Every request it sends must be one the SafeBox allow-list and guard accept (AMENDMENT 5
section 3, exit key categorical_gate_refusals = 0); a shape the gate always refuses is
refused here before RPC instead.
"""

import asyncio
import hashlib
import re
from dataclasses import dataclass
from decimal import Decimal
from fractions import Fraction
from typing import Protocol

from pydantic import BaseModel

from trader.adapters.base.sbox_client import (
    ChannelFailureError,
    ChannelPhase,
    ClientRefusedError,
    ProtocolRefusedError,
)
from trader.adapters.binance.parse_trade import classify_gate_reply
from trader_domain.clock import Clock
from trader_domain.contract_family import ContractVenue, decimal_text
from trader_domain.exec_ids import DispatchKey
from trader_domain.guard_wire import (
    GateEffect,
    GateEnvelope,
    GateOutcome,
    WriteRequest,
    decode,
    encode,
)
from trader_domain.outcomes import ClassifiedWriteOutcome, TransportPhase, classify_write_outcome
from trader_domain.risk_intent import RiskBook
from trader_domain.venue_amend import DurableAmendContext
from trader_domain.venue_models import (
    AlgoRequest,
    AmendRequest,
    CancelRequest,
    OrderRequest,
    OrderStore,
    OrderType,
    RespType,
    SettingRequest,
    StpMode,
    Tif,
    VenueAlgo,
    VenueConfig,
    VenueOrder,
    VenueResult,
    VenueScope,
    WorkingType,
)
from trader_domain.venue_ports import DispatchToken
from trader_domain.venue_write_binding import WriteOperation, WriteRow
from trader_domain.venues import InstrumentKey, VenueId, require_binance_segment

_HASH = re.compile(r"[0-9a-f]{64}")
_REQUEST_ID = re.compile(r"[A-Za-z0-9_.:-]{1,128}")
_ORDER_EFFECTS = frozenset({GateEffect.RISK_INCREASING, GateEffect.RISK_REDUCING})
# SafeBox rows BN-UM/CM-LEVERAGE accept leverage 1..50 only (AMENDMENT 5 section 3).
_GATE_LEVERAGE = range(1, 51)
# SafeBox COIN-M rows take a contract count of at most ten digits: ^[1-9][0-9]{0,9}$.
_COIN_M_CONTRACTS_CEILING = 10**10
type NativeRequest = OrderRequest | AlgoRequest | CancelRequest | AmendRequest | SettingRequest


class TradeFaceRefusedError(ValueError):
    """Local builder/admission refusal before RPC; it is no remote gate outcome."""


@dataclass(frozen=True, slots=True)
class RegistryBinding:
    row: WriteRow
    registry_sha256: str


@dataclass(frozen=True, slots=True)
class DispatchContext:
    """Existing dispatch context DATA; the owner must supply actual durable tx2 facts."""

    key: DispatchKey
    scope: VenueScope
    instrument: InstrumentKey
    request_id: str
    client_id: str
    envelope: GateEnvelope | None
    gate_request_sha256: str
    amendment: DurableAmendContext | None = None


class RegistrySource(Protocol):
    async def row(self, endpoint_id: str, *, deadline_ns: int) -> RegistryBinding | None: ...


@dataclass(frozen=True, slots=True)
class RegistryInput:
    """Explicit composition input, never an approval or runtime registry proof."""

    source: RegistrySource | None
    pin: str | None


class DispatchContextSource(Protocol):
    async def context(self, key: DispatchKey, *, deadline_ns: int) -> DispatchContext | None: ...


class RateSource(Protocol):
    """The shared Core rate governor, not a second pool or a trade-authority flag.

    P5 AMENDMENT 5 E11: the governor reads the rate headers the gate returns. The face hands
    every admission back exactly once: ``release`` when no byte left core, ``settle`` with the
    gate's answer (or None when it is unknown) after the RPC. The permit is opaque here.
    """

    async def acquire(
        self, row: WriteRow, *, effect: GateEffect | None, deadline_ns: int
    ) -> object | None:
        """One admission, or None when the local budget refuses (zero bytes leave)."""
        ...

    def release(self, permit: object) -> None:
        """Return an admission whose request never reached the gate."""
        ...

    def settle(self, permit: object, reply: GateOutcome | None) -> None:
        """Account the gate's answer: its rate headers, 429/418 and Retry-After."""
        ...


class GateWriter(Protocol):
    async def write(self, request: WriteRequest, *, deadline_ns: int) -> GateOutcome: ...


def _native[T: BaseModel](value: object, kind: type[T]) -> T:
    if type(value) is not kind:
        raise TradeFaceRefusedError("TRADE_NATIVE_KIND_REFUSED")
    fields = value.__dict__
    names = set(kind.model_fields)
    if (
        type(fields) is not dict
        or set(fields) != names
        or type(value.__pydantic_fields_set__) is not set
        or value.__pydantic_fields_set__ != names
        or value.__pydantic_extra__ is not None
        or value.__pydantic_private__ is not None
    ):
        raise TradeFaceRefusedError("TRADE_NATIVE_ENVELOPE_REFUSED")
    # Python mapping roundtrip invokes the existing strict native validators, no JSON normalization.
    return kind.model_validate(dict(fields), strict=True)


def _key(value: DispatchKey) -> DispatchKey:
    if (
        type(value) is not DispatchKey
        or type(value.intent_id) is not str
        or type(value.attempt) is not int
        or type(value.slice) is not int
    ):
        raise TradeFaceRefusedError("TRADE_DISPATCH_KEY_REFUSED")
    return DispatchKey(value.intent_id, value.purpose, value.attempt, value.slice)


def _number(value: Decimal, segment: ContractVenue, *, quantity: bool = False) -> str:
    require_binance_segment(segment)
    if type(value) is not Decimal or not value.is_finite() or value <= 0:
        raise TradeFaceRefusedError("TRADE_NUMBER_REFUSED")
    if (
        quantity
        and segment is ContractVenue.COIN_M
        and (Fraction(value).denominator != 1 or value >= _COIN_M_CONTRACTS_CEILING)
    ):
        raise TradeFaceRefusedError("TRADE_CONTRACT_QUANTITY_REFUSED")
    return decimal_text(value)


def _stp(request: OrderRequest | AlgoRequest, envelope: GateEnvelope) -> None:
    if envelope.effect not in _ORDER_EFFECTS:
        raise TradeFaceRefusedError("TRADE_ENVELOPE_EFFECT_REFUSED")
    increasing = envelope.effect is GateEffect.RISK_INCREASING
    expected = StpMode.EXPIRE_TAKER if increasing else StpMode.EXPIRE_MAKER
    if request.stp is not expected or (increasing and request.reduce_only):
        raise TradeFaceRefusedError("TRADE_STP_REFUSED")


def _gate_shape(
    request: OrderRequest | AlgoRequest, segment: ContractVenue, envelope: GateEnvelope
) -> None:
    """Refuse before RPC every new-order shape the gate refuses categorically.

    The guard classifies an order by its exchange-enforced reduceOnly flag and an algo by
    reduceOnly or closePosition; a declaration that disagrees is GUARD.ENVELOPE_MISMATCH
    (trader_safebox guard rules _order_effect/_conditional_effect). The allow-list takes algo
    orders only reduce-only or closePosition, no goodTillDate on an algo or on COIN-M, and no
    COIN-M risk-increasing order (P5 C-11, si-design Q22).
    """
    require_binance_segment(segment)
    increasing = envelope.effect is GateEffect.RISK_INCREASING
    reducing = request.reduce_only or (isinstance(request, AlgoRequest) and request.close_position)
    if reducing == increasing:
        raise TradeFaceRefusedError("TRADE_EFFECT_BINDING_REFUSED")
    if increasing and isinstance(request, AlgoRequest):
        raise TradeFaceRefusedError("TRADE_ALGO_REDUCE_ONLY_REQUIRED")
    if increasing and segment is ContractVenue.COIN_M:
        raise TradeFaceRefusedError("TRADE_COINM_ENTRY_REFUSED")
    if request.good_till_date_ms is not None and (
        isinstance(request, AlgoRequest) or segment is ContractVenue.COIN_M
    ):
        raise TradeFaceRefusedError("TRADE_GTD_REFUSED")


def _order_params(
    request: OrderRequest, segment: ContractVenue, envelope: GateEnvelope
) -> dict[str, str]:
    params = {
        "type": request.order_type.value,
        "quantity": _number(request.quantity, segment, quantity=True),
        "newClientOrderId": request.client_id,
        "reduceOnly": "true" if request.reduce_only else "false",
        "newOrderRespType": request.resp_type.value,
    }
    if request.order_type is OrderType.MARKET and (
        not request.reduce_only or envelope.effect is not GateEffect.RISK_REDUCING
    ):
        raise TradeFaceRefusedError("TRADE_MARKET_ENTRY_REFUSED")
    if (
        request.order_type is OrderType.MARKET or request.tif in {Tif.IOC, Tif.FOK}
    ) and request.resp_type is not RespType.RESULT:
        raise TradeFaceRefusedError("TRADE_RESULT_REQUIRED")
    if request.resp_type is RespType.FULL:
        raise TradeFaceRefusedError("TRADE_RESPONSE_TYPE_REFUSED")
    if request.price is not None:
        params["price"] = _number(request.price, segment)
    return params


def _algo_params(request: AlgoRequest, segment: ContractVenue) -> dict[str, str]:
    if request.working_type is not WorkingType.MARK_PRICE or request.price_protect is not False:
        raise TradeFaceRefusedError("TRADE_PROTECTION_PIN_REFUSED")
    # The SafeBox algo rows take priceProtect only as the exact text TRUE or FALSE.
    params = {
        "algoType": "CONDITIONAL",
        "type": request.algo_type.value,
        "clientAlgoId": request.client_id,
        "workingType": request.working_type.value,
        "priceProtect": "FALSE",
    }
    if request.close_position:
        params["closePosition"] = "true"
    else:
        if request.quantity is None:
            raise TradeFaceRefusedError("TRADE_QUANTITY_MISSING")
        params["quantity"] = _number(request.quantity, segment, quantity=True)
        params["reduceOnly"] = "true" if request.reduce_only else "false"
    for name, value in (
        ("triggerPrice", request.trigger_price),
        ("price", request.limit_price),
        ("callbackRate", request.callback_rate),
        ("activatePrice", request.activation_price),
    ):
        if value is not None:
            params[name] = _number(value, segment)
    return params


def _new_params(
    request: OrderRequest | AlgoRequest, segment: ContractVenue, envelope: GateEnvelope
) -> dict[str, str]:
    _stp(request, envelope)
    _gate_shape(request, segment, envelope)
    params = {
        "symbol": request.key.symbol,
        "side": request.side.value,
        "positionSide": "BOTH",
        "selfTradePreventionMode": request.stp.value,
    }
    params.update(
        _order_params(request, segment, envelope)
        if isinstance(request, OrderRequest)
        else _algo_params(request, segment)
    )
    if request.tif is not None:
        params["timeInForce"] = request.tif.value
    if request.good_till_date_ms is not None:
        params["goodTillDate"] = str(request.good_till_date_ms)
    return params


def _amend_params(
    request: AmendRequest,
    envelope: GateEnvelope | None,
    amendment: DurableAmendContext | None,
    request_id: str | None,
) -> dict[str, str]:
    if type(amendment) is not DurableAmendContext or request_id is None:
        raise TradeFaceRefusedError("TRADE_AMEND_CONTEXT_UNAVAILABLE")
    facts = _native(amendment, DurableAmendContext).checked_for(request, request_id)
    segment = request.scope.segment
    require_binance_segment(segment)
    if envelope is None or envelope.effect is not GateEffect.RISK_INCREASING:
        raise TradeFaceRefusedError("TRADE_AMEND_ENTRY_ENVELOPE_REQUIRED")
    if segment is ContractVenue.COIN_M:
        raise TradeFaceRefusedError("TRADE_COINM_ENTRY_UNVERIFIED")
    # Futures Modify has no STP input and resets it to NONE (PLAN5.3/C21).
    # The typed binding rejects protective/reduce-only/unknown local orders.
    return {
        "symbol": request.key.symbol,
        "side": facts.side.value,
        "orderId": facts.order_id,
        "quantity": _number(
            facts.quantity if request.quantity is None else request.quantity,
            segment,
            quantity=True,
        ),
        "price": _number(facts.price if request.price is None else request.price, segment),
        "modifyId": str(facts.modify_id),
    }


def _params(
    operation: WriteOperation,
    request: NativeRequest,
    envelope: GateEnvelope | None,
    *,
    amendment: DurableAmendContext | None = None,
    request_id: str | None = None,
) -> dict[str, str]:
    segment = request.scope.segment
    if isinstance(request, (OrderRequest, AlgoRequest)):
        if envelope is None:
            raise TradeFaceRefusedError("TRADE_ENVELOPE_MISSING")
        return _new_params(request, segment, envelope)
    if isinstance(request, AmendRequest):
        return _amend_params(request, envelope, amendment, request_id)
    params = {"symbol": request.key.symbol}
    if isinstance(request, CancelRequest):
        expected = OrderStore.ALGO if operation is WriteOperation.ALGO_CANCEL else OrderStore.ORDER
        if request.store is not expected or request.client_id is None:
            raise TradeFaceRefusedError("TRADE_CANCEL_TARGET_REFUSED")
        field = "clientAlgoId" if expected is OrderStore.ALGO else "origClientOrderId"
        params[field] = request.client_id
        return params
    if envelope is None or envelope.effect is not GateEffect.SETTING:
        raise TradeFaceRefusedError("TRADE_SETTING_ENVELOPE_MISSING")
    if operation is WriteOperation.LEVERAGE and request.leverage is not None:
        if envelope.target_leverage != request.leverage:
            raise TradeFaceRefusedError("TRADE_SETTING_BINDING_REFUSED")
        if request.leverage not in _GATE_LEVERAGE:
            raise TradeFaceRefusedError("TRADE_LEVERAGE_RANGE_REFUSED")
        params["leverage"] = str(request.leverage)
    elif operation is WriteOperation.MARGIN_TYPE and request.margin_type is not None:
        if (
            request.margin_type.value != "ISOLATED"
            or envelope.margin_type is None
            or envelope.margin_type.value != request.margin_type.value
        ):
            raise TradeFaceRefusedError("TRADE_MARGIN_BINDING_REFUSED")
        params["marginType"] = request.margin_type.value
    else:
        raise TradeFaceRefusedError("TRADE_SETTING_VERB_REFUSED")
    return params


def _request_kind(operation: WriteOperation) -> type[NativeRequest]:
    if operation is WriteOperation.ORDER_NEW:
        return OrderRequest
    if operation is WriteOperation.ALGO_NEW:
        return AlgoRequest
    if operation is WriteOperation.ORDER_AMEND:
        return AmendRequest
    if operation in {WriteOperation.ORDER_CANCEL, WriteOperation.ALGO_CANCEL}:
        return CancelRequest
    return SettingRequest


def _registry(binding: RegistryBinding | None, row: WriteRow, pin: str) -> None:
    if type(binding) is not RegistryBinding or type(binding.row) is not WriteRow:
        raise TradeFaceRefusedError("TRADE_REGISTRY_BINDING_REFUSED")
    actual = binding.row
    if (
        type(actual.segment) is not ContractVenue
        or type(actual.operation) is not WriteOperation
        or any(type(getattr(actual, name)) is not str for name in ("endpoint_id", "method", "path"))
        or type(actual.algo_params_verified) is not type(row.algo_params_verified)
        or actual != row
        or type(binding.registry_sha256) is not str
        or binding.registry_sha256 != pin
    ):
        raise TradeFaceRefusedError("TRADE_REGISTRY_BINDING_REFUSED")


def _context(
    context: DispatchContext | None, key: DispatchKey, scope: VenueScope, request: NativeRequest
) -> DispatchContext:
    if (
        type(context) is not DispatchContext
        or _key(context.key) != key
        or _native(context.scope, VenueScope) != scope
        or type(context.instrument) is not InstrumentKey
        or type(context.instrument.symbol) is not str
        or type(context.instrument.segment) is not ContractVenue
        or context.instrument != request.key
    ):
        raise TradeFaceRefusedError("TRADE_DURABLE_CONTEXT_MISSING")
    if (
        type(context.request_id) is not str
        or _REQUEST_ID.fullmatch(context.request_id) is None
        or type(context.gate_request_sha256) is not str
        or _HASH.fullmatch(context.gate_request_sha256) is None
    ):
        raise TradeFaceRefusedError("TRADE_DURABLE_ID_REFUSED")
    if (
        isinstance(request, (OrderRequest, AlgoRequest, AmendRequest))
        and request.envelope != context.envelope
    ):
        raise TradeFaceRefusedError("TRADE_ENVELOPE_BINDING_REFUSED")
    return context


def _wire(
    operation: WriteOperation,
    request: NativeRequest,
    row: WriteRow,
    context: DispatchContext,
    key: DispatchKey,
    scope: VenueScope,
) -> WriteRequest:
    params = _params(
        operation,
        request,
        context.envelope,
        amendment=context.amendment,
        request_id=context.request_id,
    )
    client_id = (
        request.client_id
        if isinstance(request, (OrderRequest, AlgoRequest, CancelRequest, AmendRequest))
        else None
    )
    if type(context.client_id) is not str or not context.client_id:
        raise TradeFaceRefusedError("TRADE_CLIENT_ID_MISSING")
    if client_id is None:
        client_id = context.client_id
    elif client_id != context.client_id:
        raise TradeFaceRefusedError("TRADE_CLIENT_ID_BINDING_REFUSED")
    wire = WriteRequest(
        request_id=context.request_id,
        venue=VenueId.BINANCE,
        segment=scope.segment.value,
        endpoint_id=row.endpoint_id,
        params=params,
        client_id=client_id,
        intent_id=key.intent_id,
        envelope=context.envelope,
    )
    if hashlib.sha256(encode(wire)).hexdigest() != context.gate_request_sha256:
        raise TradeFaceRefusedError("TRADE_DURABLE_HASH_REFUSED")
    return decode(WriteRequest, encode(wire))


class BinanceTradeFace:
    """One LIVE-book Binance listing segment; only the service composes production ports."""

    def __init__(
        self,
        scope: VenueScope,
        clock: Clock,
        *,
        rows: tuple[WriteRow, ...] | None,
        gate: GateWriter | None,
        registry: RegistryInput | None,
        contexts: DispatchContextSource | None,
        rates: RateSource | None,
    ) -> None:
        self._scope = _native(scope, VenueScope)
        require_binance_segment(self._scope.segment)
        if self._scope.venue_id is not VenueId.BINANCE or self._scope.book is not RiskBook.LIVE:
            raise TradeFaceRefusedError("TRADE_SCOPE_REFUSED")
        self._clock = clock
        self._rows = rows
        self._gate = gate
        self._registry = registry.source if type(registry) is RegistryInput else None
        self._registry_pin = registry.pin if type(registry) is RegistryInput else None
        self._contexts = contexts
        self._rates = rates
        self._last_mono = -1

    @property
    def scope(self) -> VenueScope:
        return _native(self._scope, VenueScope)

    def _remaining(self, deadline_ns: int) -> float:
        now = self._clock.monotonic_ns()
        if (
            type(deadline_ns) is not int
            or type(now) is not int
            or now < self._last_mono
            or now < 0
            or deadline_ns <= now
        ):
            raise TradeFaceRefusedError("TRADE_DEADLINE_REFUSED")
        self._last_mono = now
        return (deadline_ns - now) / 1000000000

    def _row(self, operation: WriteOperation) -> WriteRow:
        if type(self._rows) is not tuple:
            raise TradeFaceRefusedError("TRADE_ROWS_MISSING")
        rows = [
            row
            for row in self._rows
            if type(row) is WriteRow
            and row.segment is self._scope.segment
            and row.operation is operation
        ]
        if len(rows) != 1:
            raise TradeFaceRefusedError("TRADE_ROW_AMBIGUOUS_OR_MISSING")
        return rows[0]

    async def _prepare(
        self,
        operation: WriteOperation,
        token: DispatchToken,
        proposed: NativeRequest,
        deadline_ns: int,
    ) -> tuple[WriteRequest, object]:
        if (
            self._registry is None
            or self._contexts is None
            or self._rates is None
            or self._gate is None
        ):
            raise TradeFaceRefusedError("TRADE_PRODUCER_MISSING")
        if type(self._registry_pin) is not str or _HASH.fullmatch(self._registry_pin) is None:
            raise TradeFaceRefusedError("TRADE_REGISTRY_PIN_MISSING")
        if type(token) is not DispatchToken:
            raise TradeFaceRefusedError("TRADE_TOKEN_REFUSED")
        key = _key(token.key)
        request = _native(proposed, _request_kind(operation))
        if request.scope != self._scope or _key(request.dispatch_key) != key:
            raise TradeFaceRefusedError("TRADE_REQUEST_BINDING_REFUSED")
        row = self._row(operation)
        if row.algo_params_verified is False:
            raise TradeFaceRefusedError("TRADE_ALGO_PARAMS_UNVERIFIED")
        binding = await self._registry.row(row.endpoint_id, deadline_ns=deadline_ns)
        _registry(binding, row, self._registry_pin)
        context = _context(
            await self._contexts.context(key, deadline_ns=deadline_ns), key, self._scope, request
        )
        wire = _wire(operation, request, row, context, key, self._scope)
        if operation is WriteOperation.ORDER_AMEND:
            # PLAN 4.4/5.3 (BX-DC-08) amend by orderId with modifyId, but the frozen SafeBox
            # rows BN-UM/CM-ORDER-AMEND take origClientOrderId only, so the gate would refuse
            # every amend categorically. Until the user decides that SafeBox change, refuse here.
            raise TradeFaceRefusedError("TRADE_AMEND_GATE_ROW_UNDECIDED")
        effect = None if wire.envelope is None else wire.envelope.effect
        permit = await self._rates.acquire(row, effect=effect, deadline_ns=deadline_ns)
        if permit is None:
            raise TradeFaceRefusedError("TRADE_RATE_UNAVAILABLE")
        try:
            self._remaining(deadline_ns)
        except Exception:
            self._release(permit)
            raise
        return wire, permit

    def _release(self, permit: object) -> None:
        try:
            if self._rates is not None:
                self._rates.release(permit)
        except Exception:  # noqa: BLE001, S110 - accounting never changes a zero-byte refusal
            pass

    def _settle(self, permit: object, reply: GateOutcome | None) -> None:
        try:
            if self._rates is not None:
                self._rates.settle(permit, reply)
        except Exception:  # noqa: BLE001, S110 - accounting never changes an after-RPC result
            pass

    async def _run(
        self,
        operation: WriteOperation,
        token: DispatchToken,
        request: NativeRequest,
        deadline_ns: int,
    ) -> ClassifiedWriteOutcome:
        wire: WriteRequest | None = None
        permit: object | None = None
        try:
            async with asyncio.timeout(self._remaining(deadline_ns)):
                wire, permit = await self._prepare(operation, token, request, deadline_ns)
        except Exception:  # noqa: BLE001 - before RPC only; private producer/model detail never escapes
            wire = None
        if wire is None or self._gate is None or permit is None:
            if permit is not None:
                self._release(permit)
            return classify_write_outcome(segment=self._scope.segment, local_refused=True)
        # No outer preflight timeout covers RPC: after-send errors must remain unknown.
        reply: GateOutcome | None = None
        before_gate: ClassifiedWriteOutcome | None = None
        try:
            reply = await self._gate.write(wire, deadline_ns=deadline_ns)
        except (ClientRefusedError, ProtocolRefusedError):
            # The client raises both before any byte reaches sbox.sock (lock, profile, frame).
            before_gate = classify_write_outcome(segment=self._scope.segment, local_refused=True)
        except ChannelFailureError as error:
            if error.phase is ChannelPhase.CONNECT and error.may_have_reached_gate is False:
                # AMENDMENT 5: FAULT CONNECT is NOT_SENT. Rule write:connect is the gate-down
                # signal (NTC.GATE_DOWN) for the caller; it never grants a retry.
                before_gate = classify_write_outcome(
                    segment=self._scope.segment, fault_phase=TransportPhase.CONNECT
                )
        except Exception:  # noqa: BLE001 - after-RPC producer errors stay unknown; never expose payloads
            reply = None
        if before_gate is not None:
            self._release(permit)
            return before_gate
        self._settle(permit, reply)
        return classify_gate_reply(self._scope.segment, reply, request_id=wire.request_id)

    async def submit_order(
        self, token: DispatchToken, request: OrderRequest, *, deadline_ns: int
    ) -> VenueResult[VenueOrder]:
        return VenueResult(
            await self._run(WriteOperation.ORDER_NEW, token, request, deadline_ns), None
        )

    async def submit_algo(
        self, token: DispatchToken, request: AlgoRequest, *, deadline_ns: int
    ) -> VenueResult[VenueAlgo]:
        return VenueResult(
            await self._run(WriteOperation.ALGO_NEW, token, request, deadline_ns), None
        )

    async def cancel_order(
        self, token: DispatchToken, request: CancelRequest, *, deadline_ns: int
    ) -> VenueResult[VenueOrder]:
        return VenueResult(
            await self._run(WriteOperation.ORDER_CANCEL, token, request, deadline_ns), None
        )

    async def cancel_algo(
        self, token: DispatchToken, request: CancelRequest, *, deadline_ns: int
    ) -> VenueResult[VenueAlgo]:
        return VenueResult(
            await self._run(WriteOperation.ALGO_CANCEL, token, request, deadline_ns), None
        )

    async def amend_order(
        self, token: DispatchToken, request: AmendRequest, *, deadline_ns: int
    ) -> VenueResult[VenueOrder]:
        return VenueResult(
            await self._run(WriteOperation.ORDER_AMEND, token, request, deadline_ns), None
        )

    async def set_leverage(
        self, token: DispatchToken, request: SettingRequest, *, deadline_ns: int
    ) -> VenueResult[VenueConfig]:
        return VenueResult(
            await self._run(WriteOperation.LEVERAGE, token, request, deadline_ns), None
        )

    async def set_margin_type(
        self, token: DispatchToken, request: SettingRequest, *, deadline_ns: int
    ) -> VenueResult[VenueConfig]:
        return VenueResult(
            await self._run(WriteOperation.MARGIN_TYPE, token, request, deadline_ns), None
        )
