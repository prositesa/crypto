"""MV17/MV18: the shared pure rules of the keyless Bybit and OKX gate write builders.

Owner document: .cache/mv-design/PLAN.md tasks MV17 and MV18 (the P5 vocabulary mapped onto the
    Bybit V5 and OKX V5 write rows) and P5 AMENDMENT 5 section 3 (every request core sends is one
    the SafeBox allow-list and guard accept; exit key categorical_gate_refusals = 0).
Filled in: multi-venue tasks MV17 and MV18.

The dispatch row's stored frame and the frame the trade face rebuilds before RPC come from the ONE
venue builder (``bybit_write`` / ``okx_write``), which uses these rules, so the rebuilt frame
hashes equal to the stored ``gate_request_sha256`` or nothing is sent (PR20 review M1, the Binance
precedent). No I/O, time, randomness, signing, credential, registry, rate or send authority: the
result is DATA for the durable journal and the gate, never a permission.
"""

import hashlib
import re
from decimal import Decimal
from typing import Final

from pydantic import BaseModel

from trader_domain.contract_family import ContractVenue, decimal_text
from trader_domain.exec_ids import OWN_CLIENT_ID_RE
from trader_domain.guard_wire import GateEffect, GateEnvelope, WriteRequest, decode, encode
from trader_domain.venue_models import (
    AlgoRequest,
    AmendRequest,
    CancelRequest,
    OrderRequest,
    SettingRequest,
    StpMode,
)
from trader_domain.venue_write_binding import WriteOperation
from trader_domain.venues import VenueId, venue_of

REQUEST_ID: Final = re.compile(r"[A-Za-z0-9_.:-]{1,128}")
"""The gate's request-id grammar (the Binance builder's, unchanged)."""
GATE_DECIMAL: Final = re.compile(r"(?:0|[1-9][0-9]{0,19})(?:\.[0-9]{1,18})?", re.ASCII)
"""The SafeBox allow-list decimal grammar (venues/common.py DECIMAL_TEXT): a value it refuses is
refused here, before any row is stored."""
GATE_LEVERAGE: Final = range(1, 51)
"""The SafeBox leverage rows of both venues take 1..50 only (allow-list bybit.json, okx.json)."""
_ORDER_EFFECTS: Final = frozenset({GateEffect.RISK_INCREASING, GateEffect.RISK_REDUCING})
type NativeRequest = OrderRequest | AlgoRequest | CancelRequest | AmendRequest | SettingRequest


class WriteBuildError(ValueError):
    """Local builder refusal before any row or byte; never a remote gate outcome."""


def native[T: BaseModel](value: object, kind: type[T]) -> T:
    """The exact native request, revalidated strictly (no subclass, extra or private state)."""
    if type(value) is not kind:
        raise WriteBuildError("TRADE_NATIVE_KIND_REFUSED")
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
        raise WriteBuildError("TRADE_NATIVE_ENVELOPE_REFUSED")
    return kind.model_validate(dict(fields), strict=True)


def request_kind(operation: WriteOperation) -> type[NativeRequest]:
    """The one native request type each write verb takes."""
    if type(operation) is not WriteOperation:
        raise WriteBuildError("TRADE_OPERATION_REFUSED")
    if operation is WriteOperation.ORDER_NEW:
        return OrderRequest
    if operation is WriteOperation.ALGO_NEW:
        return AlgoRequest
    if operation is WriteOperation.ORDER_AMEND:
        return AmendRequest
    if operation in {WriteOperation.ORDER_CANCEL, WriteOperation.ALGO_CANCEL}:
        return CancelRequest
    return SettingRequest


def require_segment(request: NativeRequest, segment: ContractVenue) -> None:
    """The request belongs to the builder's one listing segment and its own account."""
    if request.scope.segment is not segment or request.key.segment is not segment:
        raise WriteBuildError("TRADE_SEGMENT_REFUSED")
    if request.scope.venue_id is not venue_of(segment):
        raise WriteBuildError("TRADE_SCOPE_REFUSED")


def positive_text(value: object) -> str:
    """A positive finite Decimal as the gate's decimal text, or a refusal."""
    if type(value) is not Decimal or not value.is_finite() or value <= 0:
        raise WriteBuildError("TRADE_NUMBER_REFUSED")
    text = decimal_text(value)
    if GATE_DECIMAL.fullmatch(text) is None:
        raise WriteBuildError("TRADE_NUMBER_GRAMMAR_REFUSED")
    return text


def order_effect(request: OrderRequest | AlgoRequest, envelope: GateEnvelope | None) -> bool:
    """True for a risk-increasing order; refuses every shape the guard refuses categorically.

    The guard classifies an order by its exchange-enforced reduce flag; a declaration that
    disagrees is GUARD.ENVELOPE_MISMATCH. Entries carry the taker-side self-trade rule and reduces
    the maker-side one (MV17 smpType, MV18 stpMode); a conditional order is reduce-only.
    """
    if type(envelope) is not GateEnvelope:
        raise WriteBuildError("TRADE_ENVELOPE_MISSING")
    if envelope.effect not in _ORDER_EFFECTS:
        raise WriteBuildError("TRADE_ENVELOPE_EFFECT_REFUSED")
    increasing = envelope.effect is GateEffect.RISK_INCREASING
    expected = StpMode.EXPIRE_TAKER if increasing else StpMode.EXPIRE_MAKER
    if request.stp is not expected:
        raise WriteBuildError("TRADE_STP_REFUSED")
    reducing = request.reduce_only or (isinstance(request, AlgoRequest) and request.close_position)
    if reducing == increasing:
        raise WriteBuildError("TRADE_EFFECT_BINDING_REFUSED")
    if increasing and isinstance(request, AlgoRequest):
        raise WriteBuildError("TRADE_ALGO_REDUCE_ONLY_REQUIRED")
    return increasing


def leverage_text(request: SettingRequest, envelope: GateEnvelope | None) -> str:
    """The bound target leverage of a SETTING envelope, inside the gate's 1..50."""
    if type(envelope) is not GateEnvelope or envelope.effect is not GateEffect.SETTING:
        raise WriteBuildError("TRADE_SETTING_ENVELOPE_MISSING")
    leverage = request.leverage
    if leverage is None or request.margin_type is not None:
        raise WriteBuildError("TRADE_SETTING_VERB_REFUSED")
    if envelope.target_leverage != leverage or envelope.reference_symbol != request.key.symbol:
        raise WriteBuildError("TRADE_SETTING_BINDING_REFUSED")
    if type(leverage) is not int or leverage not in GATE_LEVERAGE:
        raise WriteBuildError("TRADE_LEVERAGE_RANGE_REFUSED")
    return str(leverage)


def cancel_target(request: CancelRequest, operation: WriteOperation) -> str:
    """The own client id a cancel names; venue order ids are not sent by these faces."""
    expected = "ALGO" if operation is WriteOperation.ALGO_CANCEL else "ORDER"
    if request.store.value != expected or request.client_id is None:
        raise WriteBuildError("TRADE_CANCEL_TARGET_REFUSED")
    return request.client_id


def frame(  # noqa: PLR0913 - every frame field explicit, nothing defaulted
    *,
    venue: VenueId,
    segment: ContractVenue,
    endpoint_id: str,
    params: dict[str, str],
    request_id: str,
    client_id: str,
    intent_id: str,
    envelope: GateEnvelope | None,
) -> WriteRequest:
    """The gate.write frame, rebuilt through its own codec so it is the stored bytes exactly."""
    if type(request_id) is not str or REQUEST_ID.fullmatch(request_id) is None:
        raise WriteBuildError("TRADE_DURABLE_ID_REFUSED")
    if type(client_id) is not str or OWN_CLIENT_ID_RE.fullmatch(client_id) is None:
        raise WriteBuildError("TRADE_CLIENT_ID_REFUSED")
    if venue is not venue_of(segment):
        raise WriteBuildError("TRADE_SCOPE_REFUSED")
    wire = WriteRequest(
        request_id=request_id,
        venue=venue,
        segment=segment.value,
        endpoint_id=endpoint_id,
        params=dict(params),
        client_id=client_id,
        intent_id=intent_id,
        envelope=envelope,
    )
    return decode(WriteRequest, encode(wire))


def frame_sha256(wire: WriteRequest) -> str:
    """The SHA-256 of the frame's canonical bytes (the dispatch row's gate_request_sha256)."""
    return hashlib.sha256(encode(wire)).hexdigest()


def bound_client_id(request: NativeRequest, client_id: str) -> str:
    """The request's own client id must be the durable one (a setting takes the durable id)."""
    own = (
        request.client_id
        if isinstance(request, (OrderRequest, AlgoRequest, CancelRequest, AmendRequest))
        else None
    )
    if type(client_id) is not str or not client_id:
        raise WriteBuildError("TRADE_CLIENT_ID_MISSING")
    if own is not None and own != client_id:
        raise WriteBuildError("TRADE_CLIENT_ID_BINDING_REFUSED")
    return client_id
