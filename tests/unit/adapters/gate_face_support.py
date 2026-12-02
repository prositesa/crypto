"""MV17/MV18 test rig: DATA ports and a loopback fake venue behind the gate seam.

``LoopbackVenue`` stands where sbox.sock stands. Every frame the face sends goes through the REAL
SafeBox allow-list builder (``trader_safebox.venues.build``: the row ParamSchema, rules, roles);
a frame it refuses is answered REFUSED ALLOWLIST (categorical), as the gate would. An accepted frame
is answered as the venue answers a write (Bybit retCode / OKX code + sCode) and kept in the fake's
order book by its client id, so the recon tests can read it back. These are synthetic DATA
controls, never SI5 interoperability, a registry approval or a venue fact.
"""

import json
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from decimal import Decimal
from typing import Final

from tests.unit.execution.test_venue_models import dispatch_key
from trader.adapters.base.face_context import (
    BeforeSend,
    DispatchContext,
    OutcomeObserver,
    RegistryBinding,
    RegistryInput,
)
from trader.adapters.base.gate_face import PriceBand
from trader.adapters.base.license import VENUE_VERIFIER_ROWS, VenueLicensing
from trader.adapters.base.sbox_client import request_frame
from trader_domain import bybit_write, okx_write
from trader_domain.clock import ManualClock
from trader_domain.contract_family import ContractVenue
from trader_domain.exec_ids import BookLetter, ClientIdRole, DispatchKey, client_id
from trader_domain.guard_wire import (
    GateEffect,
    GateEnvelope,
    GateOrigin,
    GateOutcome,
    GateOutcomeKind,
    GateRefusal,
    GuardCode,
    RefusalKind,
    SentAnswer,
    WriteRequest,
)
from trader_domain.linear_write import NativeRequest, frame_sha256
from trader_domain.risk_intent import RiskBook
from trader_domain.venue_models import (
    AlgoRequest,
    AlgoType,
    CancelRequest,
    OrderRequest,
    OrderSide,
    OrderStore,
    OrderType,
    RespType,
    SettingRequest,
    StpMode,
    Tif,
    VenueScope,
    WorkingType,
)
from trader_domain.venue_ports import DispatchToken
from trader_domain.venue_write_binding import WriteOperation, WriteRow
from trader_domain.venues import InstrumentKey, VenueId, venue_of
from trader_safebox.venues import AllowlistRefusedError, build
from trader_safebox.wire import Venue

PIN: Final = "a" * 64
RID: Final = "SYNTHETIC_MV_DISPATCH"
DEADLINE: Final = 10**15
SEND_BY: Final = DEADLINE - 10**14
"""The synthetic stored send cutoff (PR52): the frame write ends here, the reply at DEADLINE."""
NOT_AFTER_MS: Final = 1_790_000_000_000
BYBIT: Final = ContractVenue.BYBIT_LINEAR
OKX: Final = ContractVenue.OKX_SWAP
SYMBOL: Final = {BYBIT: "BTCUSDT", OKX: "BTC-USDT-SWAP"}


def scope(segment: ContractVenue, book: RiskBook = RiskBook.LIVE) -> VenueScope:
    return VenueScope(book=book, venue_id=venue_of(segment), segment=segment)


def key(segment: ContractVenue) -> InstrumentKey:
    return InstrumentKey(segment, SYMBOL[segment])


def cid(role: ClientIdRole, segment: ContractVenue) -> str:
    return client_id(dispatch_key(), role, BookLetter.LIVE, segment, 0)


def envelope(
    effect: GateEffect, segment: ContractVenue, *, leverage: int | None = None
) -> GateEnvelope:
    return GateEnvelope(
        origin=GateOrigin.AI,
        effect=effect,
        reference_symbol=SYMBOL[segment],
        authority_ref=None,
        authority_kind=None,
        declared_stop=None,
        worst_entry_price=None,
        target_leverage=leverage,
        margin_type=None,
        ceiling_set_sha256="0" * 64,
        guard_facts_sha256=None,
        facts_seq=None,
        mark_event_ms=None,
        bracket_sha256=None,
    )


def entry(segment: ContractVenue, **changes: object) -> OrderRequest:
    values: dict[str, object] = {
        "scope": scope(segment),
        "key": key(segment),
        "dispatch_key": dispatch_key(),
        "client_id": cid(ClientIdRole.ENT, segment),
        "side": OrderSide.BUY,
        "order_type": OrderType.LIMIT,
        "quantity": Decimal("0.125"),
        "price": Decimal(100),
        "tif": Tif.IOC,
        "stp": StpMode.EXPIRE_TAKER,
        "resp_type": RespType.RESULT,
        "good_till_date_ms": None,
        "envelope": envelope(GateEffect.RISK_INCREASING, segment),
        "reduce_only": False,
    }
    values.update(changes)
    return OrderRequest.model_validate(values)


def reduce(segment: ContractVenue, **changes: object) -> OrderRequest:
    values: dict[str, object] = {
        "client_id": cid(ClientIdRole.RED, segment),
        "side": OrderSide.SELL,
        "order_type": OrderType.MARKET,
        "price": None,
        "tif": None,
        "stp": StpMode.EXPIRE_MAKER,
        "envelope": envelope(GateEffect.RISK_REDUCING, segment),
        "reduce_only": True,
    }
    values.update(changes)
    return entry(segment, **values)


def protect(
    segment: ContractVenue, algo_type: AlgoType = AlgoType.STOP_MARKET, **changes: object
) -> AlgoRequest:
    trailing = algo_type is AlgoType.TRAILING_STOP_MARKET
    role = {
        AlgoType.STOP_MARKET: ClientIdRole.STP,
        AlgoType.TAKE_PROFIT_MARKET: ClientIdRole.TKP,
    }.get(algo_type, ClientIdRole.TRL)
    values: dict[str, object] = {
        "scope": scope(segment),
        "key": key(segment),
        "dispatch_key": dispatch_key(),
        "client_id": cid(role, segment),
        "side": OrderSide.SELL,
        "stp": StpMode.EXPIRE_MAKER,
        "resp_type": RespType.ACK,
        "envelope": envelope(GateEffect.RISK_REDUCING, segment),
        "algo_type": algo_type,
        "quantity": Decimal("0.125"),
        "trigger_price": None if trailing else Decimal(90),
        "limit_price": None,
        "tif": None,
        "good_till_date_ms": None,
        "working_type": WorkingType.MARK_PRICE,
        "reduce_only": True,
        "close_position": False,
        "price_protect": False,
        "callback_rate": Decimal("1.5") if trailing else None,
        "activation_price": Decimal("110.25") if trailing else None,
    }
    values.update(changes)
    return AlgoRequest.model_validate(values)


def cancel(
    segment: ContractVenue, store: OrderStore, role: ClientIdRole = ClientIdRole.ENT
) -> CancelRequest:
    return CancelRequest(
        scope=scope(segment),
        key=key(segment),
        dispatch_key=dispatch_key(),
        client_id=cid(role, segment),
        venue_order_id=None,
        store=store,
    )


def leverage(segment: ContractVenue, value: int) -> tuple[SettingRequest, GateEnvelope]:
    request = SettingRequest(
        scope=scope(segment),
        key=key(segment),
        dispatch_key=dispatch_key(),
        leverage=value,
        margin_type=None,
    )
    return request, envelope(GateEffect.SETTING, segment, leverage=value)


def envelope_of(request: NativeRequest, given: GateEnvelope | None) -> GateEnvelope | None:
    if isinstance(request, (OrderRequest, AlgoRequest)):
        return request.envelope
    return given


def frame_for(
    segment: ContractVenue,
    operation: WriteOperation,
    request: NativeRequest,
    given: GateEnvelope | None = None,
    *,
    not_after_ms: int | None = NOT_AFTER_MS,
) -> WriteRequest:
    """The TX1 side: the ONE domain builder makes the frame the dispatch row would store."""
    own = getattr(request, "client_id", None)
    common = {
        "request_id": RID,
        "client_id": own if own is not None else cid(ClientIdRole.ENT, segment),
        "envelope": envelope_of(request, given),
    }
    if segment is BYBIT:
        return bybit_write.build_write_request(operation, request, **common)  # type: ignore[arg-type]
    return okx_write.build_write_request(
        operation,
        request,
        not_after_ms=not_after_ms,
        **common,  # type: ignore[arg-type]
    )


class SoftwareData:
    def __init__(self, value: object = True) -> None:
        self.value = value
        self.calls = 0

    async def require_open(self, *, deadline_ns: int) -> bool:
        assert deadline_ns > 0
        self.calls += 1
        if isinstance(self.value, Exception):
            raise self.value
        return self.value  # type: ignore[return-value]


class RowsData:
    def __init__(self, rows: object) -> None:
        self.rows = rows

    async def verifier_rows(self, *, deadline_ns: int) -> tuple[str, ...] | None:
        assert deadline_ns > 0
        return self.rows  # type: ignore[return-value]


def licensing(venue: VenueId, *, software: object = True) -> VenueLicensing:
    return VenueLicensing(SoftwareData(software), RowsData((VENUE_VERIFIER_ROWS[venue],)))


class RegistryData:
    def __init__(self, rows: tuple[WriteRow, ...]) -> None:
        self.rows = rows
        self.calls: list[str] = []
        self.pin = PIN

    async def row(self, endpoint_id: str, *, deadline_ns: int) -> RegistryBinding | None:
        assert deadline_ns > 0
        self.calls.append(endpoint_id)
        found = [row for row in self.rows if row.endpoint_id == endpoint_id]
        return RegistryBinding(found[0], self.pin) if found else None


class ContextData:
    def __init__(self, value: DispatchContext | None) -> None:
        self.value = value

    async def context(self, value: DispatchKey, *, deadline_ns: int) -> DispatchContext | None:
        assert deadline_ns > 0
        assert type(value) is DispatchKey
        return self.value


class LanesData:
    def __init__(self) -> None:
        self.allowed = True
        self.calls: list[tuple[str, bool]] = []

    async def acquire(self, row: WriteRow, *, reducing: bool, deadline_ns: int) -> bool:
        assert deadline_ns > 0
        self.calls.append((row.endpoint_id, reducing))
        return self.allowed


class BandData:
    def __init__(self, band: PriceBand | None = None) -> None:
        self.value: PriceBand | None = (
            band if band is not None else PriceBand(Decimal(50), Decimal(150))
        )

    async def band(self, value: InstrumentKey, *, deadline_ns: int) -> PriceBand | None:
        assert deadline_ns > 0
        assert type(value) is InstrumentKey
        return self.value


type Answer = Callable[[WriteRequest], tuple[int, str]]


def bybit_answer(code: int = 0, status: int = 200) -> Answer:
    def answer(request: WriteRequest) -> tuple[int, str]:
        result = {"orderId": "1", "orderLinkId": request.client_id} if code == 0 else {}
        body = {"retCode": code, "retMsg": "OK" if code == 0 else "x", "result": result}
        return status, json.dumps(body | {"retExtInfo": {}, "time": 1})

    return answer


def okx_answer(code: str = "0", s_code: str | None = "0", status: int = 200) -> Answer:
    def answer(request: WriteRequest) -> tuple[int, str]:
        item: dict[str, str] = {"clOrdId": request.client_id, "ordId": "1"}
        if s_code is not None:
            item |= {"sCode": s_code, "sMsg": ""}
        return status, json.dumps({"code": code, "msg": "", "data": [item]})

    return answer


@dataclass
class LoopbackVenue:
    """The gate seam: the REAL allow-list check, then the venue's answer; never a socket."""

    answer: Answer
    calls: list[WriteRequest] = field(default_factory=list)
    deadlines: list[tuple[int, int]] = field(default_factory=list)
    refused: list[str] = field(default_factory=list)
    book: dict[str, dict[str, str]] = field(default_factory=dict)
    error: Exception | None = None

    async def write(
        self,
        request: WriteRequest,
        *,
        send_by_ns: int,
        deadline_ns: int,
        before_send: BeforeSend | None = None,
        on_outcome: OutcomeObserver | None = None,
    ) -> GateOutcome:
        del on_outcome  # This fixture has no suspension after constructing its reply.
        assert 0 < send_by_ns <= deadline_ns
        if before_send is not None:
            before_send.consume(request_frame(request)[0])
        self.calls.append(request)
        self.deadlines.append((send_by_ns, deadline_ns))
        if self.error is not None:
            raise self.error
        try:
            build(Venue(request.venue.value), request.segment, request.endpoint_id, request.params)
        except AllowlistRefusedError as error:
            self.refused.append(str(error))
            return GateOutcome(
                request_id=request.request_id,
                outcome=GateOutcomeKind.REFUSED,
                sent=None,
                refusal=GateRefusal(
                    code=GuardCode.ALLOWLIST, kind=RefusalKind.CATEGORICAL, retry_after_ms=None
                ),
                not_ready=None,
                fault_phase=None,
            )
        status, body = self.answer(request)
        if status == 200 and "cancel" not in request.endpoint_id.lower():
            self.book[request.client_id] = dict(request.params)
        return GateOutcome(
            request_id=request.request_id,
            outcome=GateOutcomeKind.SENT,
            sent=SentAnswer(status=status, rate_headers={}, body=body, sign_ts=1),
            refusal=None,
            not_ready=None,
            fault_phase=None,
        )


@dataclass
class Rig:
    face: object
    gate: LoopbackVenue
    registry: RegistryData
    contexts: ContextData
    lanes: LanesData
    bands: BandData
    clock: ManualClock
    token: DispatchToken


def context_for(
    segment: ContractVenue,
    operation: WriteOperation,
    request: NativeRequest,
    given: GateEnvelope | None = None,
) -> DispatchContext:
    wire = frame_for(segment, operation, request, given)
    return DispatchContext(
        key=request.dispatch_key,
        scope=request.scope,
        instrument=request.key,
        request_id=wire.request_id,
        client_id=wire.client_id,
        envelope=wire.envelope,
        gate_request_sha256=frame_sha256(wire),
        send_by_ns=SEND_BY,
        stored_request=wire,
    )


def rig(  # noqa: PLR0913 - a test rig with explicit overrides
    face_type: type,
    rows: tuple[WriteRow, ...],
    segment: ContractVenue,
    operation: WriteOperation,
    request: NativeRequest,
    given: GateEnvelope | None = None,
    *,
    answer: Answer | None = None,
    licence: VenueLicensing | str | None = "open",
) -> Rig:
    venue = venue_of(segment)
    clock = ManualClock(0)
    try:
        context: DispatchContext | None = context_for(segment, operation, request, given)
    except ValueError:
        # The TX1 builder refused it: no row would be stored; the face must refuse it too.
        context = replace(
            context_for(segment, WriteOperation.ORDER_NEW, entry(segment)),
            key=request.dispatch_key,
        )
    default = bybit_answer() if segment is BYBIT else okx_answer()
    gate = LoopbackVenue(answer or default)
    registry = RegistryData(rows)
    contexts = ContextData(context)
    lanes = LanesData()
    bands = BandData()
    chosen = licensing(venue) if licence == "open" else licence
    face = face_type(
        scope(segment),
        clock,
        rows=rows,
        gate=gate,
        registry=RegistryInput(registry, PIN),
        contexts=contexts,
        lanes=lanes,
        licensing=chosen,
        bands=bands,
    )
    return Rig(face, gate, registry, contexts, lanes, bands, clock, DispatchToken(dispatch_key()))
