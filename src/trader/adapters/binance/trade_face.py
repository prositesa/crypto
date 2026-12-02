"""P5 E8 Core trade face: native builders -> bound durable context -> keyless gate.

No HTTP, signing, default request id, registry activation or runtime authority is
created here. The allowed service must supply actual journal/context, registry,
rate and gate ports. Missing suppliers refuse before RPC. The records below are
DATA, never authentication/commit/permission proofs by themselves.

The gate frame is rebuilt by trader_domain.binance_write.build_write_request, the ONE
builder that also produced the dispatch row's stored request at TX1 (PR20 review M1),
so the rebuilt frame hashes equal to the stored gate_request_sha256 or nothing is sent.
This bounded implementation does not implement gate.read/recon, amendment without
current order/modify facts or COIN-M unverified algo parameters.
Every request it sends must be one the SafeBox allow-list and guard accept (AMENDMENT 5
section 3, exit key categorical_gate_refusals = 0); a shape the gate always refuses is
refused by the builder before RPC instead.
"""

import asyncio
import re
from typing import Protocol

from pydantic import BaseModel

from trader.adapters.base.face_context import (
    BeforeSend,
    DispatchContext,
    DispatchContextSource,
    GateWriter,
    OutcomeObserver,
    RegistryBinding,
    RegistryInput,
)
from trader.adapters.base.gate_face import NativeGateData
from trader.adapters.base.sbox_client import (
    ChannelFailureError,
    ChannelPhase,
    ClientRefusedError,
    ProtocolRefusedError,
)
from trader.adapters.binance.parse_trade import classify_gate_reply
from trader_domain.binance_write import (
    REQUEST_ID,
    NativeRequest,
    WriteBuildError,
    build_write_request,
    frame_sha256,
    request_kind,
)
from trader_domain.clock import Clock
from trader_domain.contract_family import ContractVenue
from trader_domain.exec_ids import DispatchKey, DispatchPurpose
from trader_domain.guard_wire import GateEffect, GateOutcome, WriteRequest
from trader_domain.outcomes import ClassifiedWriteOutcome, TransportPhase, classify_write_outcome
from trader_domain.risk_intent import RiskBook
from trader_domain.venue_models import (
    AlgoRequest,
    AmendRequest,
    CancelRequest,
    OrderRequest,
    SettingRequest,
    VenueAlgo,
    VenueConfig,
    VenueOrder,
    VenueResult,
    VenueScope,
)
from trader_domain.venue_ports import DispatchToken
from trader_domain.venue_write_binding import WriteOperation, WriteRow
from trader_domain.venues import InstrumentKey, VenueId, require_binance_segment

_HASH = re.compile(r"[0-9a-f]{64}")


class TradeFaceRefusedError(ValueError):
    """Local builder/admission refusal before RPC; it is no remote gate outcome."""


# RegistryBinding, RegistryInput, DispatchContext and their sources live in
# trader/adapters/base/face_context.py: every face shares them (MV17/MV18 review).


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

    def send_permit(
        self, permit: object, request: WriteRequest, *, scope: VenueScope
    ) -> BeforeSend: ...

    def settle(self, permit: object, reply: GateOutcome | None) -> None:
        """Account the gate's answer: its rate headers, 429/418 and Retry-After."""
        ...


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
        or REQUEST_ID.fullmatch(context.request_id) is None
        or type(context.gate_request_sha256) is not str
        or _HASH.fullmatch(context.gate_request_sha256) is None
    ):
        raise TradeFaceRefusedError("TRADE_DURABLE_ID_REFUSED")
    if type(context.send_by_ns) is not int or context.send_by_ns <= 0:
        raise TradeFaceRefusedError("TRADE_DURABLE_SEND_WINDOW_REFUSED")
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
) -> WriteRequest:
    try:
        wire = build_write_request(
            operation,
            request,
            endpoint_id=row.endpoint_id,
            request_id=context.request_id,
            client_id=context.client_id,
            envelope=context.envelope,
            amendment=context.amendment,
        )
    except WriteBuildError as error:
        raise TradeFaceRefusedError(str(error)) from None
    if frame_sha256(wire) != context.gate_request_sha256:
        raise TradeFaceRefusedError("TRADE_DURABLE_HASH_REFUSED")
    return wire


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
        self._native_data: NativeGateData | None = None
        self._original_data: NativeGateData | None = None

    def bind_native_data(self, owner: NativeGateData) -> None:
        """Pre-use binding to the actual authenticated channel's DATA slot."""
        if (
            type(self) is not BinanceTradeFace
            or type(owner) is not NativeGateData
            or owner._gate is not self._gate  # noqa: SLF001 -- SAME actual native channel.
            or owner.clock is not self._clock
            or (owner._face is not None and owner._face is not self)  # noqa: SLF001 -- A slot has one face owner.
            or self._native_data is not self._original_data
            or (self._native_data is not None and self._native_data is not owner)
        ):
            raise TradeFaceRefusedError("TRADE_NATIVE_DATA_BINDING_REFUSED")
        owner._check()  # noqa: SLF001 -- Fixed native peer/Clock/method identity checks.
        owner._face = self  # noqa: SLF001 -- One actual face for the slot lifetime.
        self._native_data = self._original_data = owner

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
    ) -> tuple[WriteRequest, object, int, BeforeSend]:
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
        request = _native(proposed, request_kind(operation))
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
        # The frame must reach the gate before the stored send cutoff (P5 6, T3): every later
        # preflight step and the frame write itself end there, never at the reply deadline.
        send_by = min(deadline_ns, context.send_by_ns)
        self._remaining(send_by)
        wire = _wire(operation, request, row, context)
        if operation is WriteOperation.ORDER_AMEND:
            # PLAN 4.4/5.3 (BX-DC-08) amend by orderId with modifyId, but the frozen SafeBox
            # rows BN-UM/CM-ORDER-AMEND take origClientOrderId only, so the gate would refuse
            # every amend categorically. Until the user decides that SafeBox change, refuse here.
            raise TradeFaceRefusedError("TRADE_AMEND_GATE_ROW_UNDECIDED")
        effect = None if wire.envelope is None else wire.envelope.effect
        permit = await self._rates.acquire(row, effect=effect, deadline_ns=send_by)
        if permit is None:
            raise TradeFaceRefusedError("TRADE_RATE_UNAVAILABLE")
        try:
            self._remaining(send_by)
            before_send = self._rates.send_permit(permit, wire, scope=self._scope)
        except Exception:
            self._release(permit)
            raise
        return wire, permit, send_by, before_send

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

    async def _write_gate(
        self,
        key: DispatchKey,
        wire: WriteRequest,
        send_by: int,
        deadline: int,
        before_send: BeforeSend,
        on_outcome: OutcomeObserver,
    ) -> GateOutcome:
        data = self._native_data
        if data is not self._original_data or self._gate is None:
            raise TradeFaceRefusedError("TRADE_NATIVE_DATA_BINDING_CHANGED")
        if data is not None and key.purpose is DispatchPurpose.PRIMARY:
            return await data._write(  # noqa: SLF001 -- Original prepared native call only.
                self,
                key,
                wire,
                send_by,
                deadline,
                before_send=before_send,
                on_outcome=on_outcome,
            )
        return await self._gate.write(
            wire,
            send_by_ns=send_by,
            deadline_ns=deadline,
            before_send=before_send,
            on_outcome=on_outcome,
        )

    async def _run(  # noqa: C901 -- One write retains distinct before/after-frame outcomes.
        self,
        operation: WriteOperation,
        token: DispatchToken,
        request: NativeRequest,
        deadline_ns: int,
    ) -> ClassifiedWriteOutcome:
        wire: WriteRequest | None = None
        permit: object | None = None
        before_send: BeforeSend | None = None
        send_by = 0
        try:
            async with asyncio.timeout(self._remaining(deadline_ns)):
                wire, permit, send_by, before_send = await self._prepare(
                    operation, token, request, deadline_ns
                )
        except Exception:  # noqa: BLE001 - before RPC only; private producer/model detail never escapes
            wire = None
        if wire is None or self._gate is None or permit is None or before_send is None:
            if permit is not None:
                self._release(permit)
            return classify_write_outcome(segment=self._scope.segment, local_refused=True)
        # No outer preflight timeout covers RPC: after-send errors must remain unknown.
        # The client writes the frame only before send_by (the stored cutoff); it waits for
        # the reply until deadline_ns, which the dispatcher keeps at or before the last signing
        # time the stored horizon covers (send_by + the gate timeout).
        reply: GateOutcome | None = None
        before_gate: ClassifiedWriteOutcome | None = None

        def capture(outcome: GateOutcome) -> None:
            nonlocal reply
            reply = outcome

        try:
            reply = await self._write_gate(
                token.key, wire, send_by, deadline_ns, before_send, capture
            )
        except asyncio.CancelledError:
            if reply is not None:
                self._settle(permit, reply)
            elif before_send.consumed:
                self._settle(permit, None)
            else:
                self._release(permit)
            raise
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
