"""MV17/MV18: the venue-neutral keyless gate face core of one Bybit or OKX listing segment.

Owner document: .cache/mv-design/PLAN.md tasks MV17 and MV18 (trade faces behind the venue licence,
    sending through the SafeBox, the write outcome classes, the 403 stop) and section 4.6 (the
    licence: without VenueLicence(v) every write of that venue is NOT_SENT "VENUE_LOCKED" before
    any I/O); P5 AMENDMENT 5 (core is keyless: it sends a structured gate.write frame to sbox.sock
    and the SafeBox signs); the Binance face (trader/adapters/binance/trade_face.py) is the model.
Filled in: multi-venue tasks MV17 and MV18.

One write runs, in this order, and stops at the first refusal with NOT_SENT and no byte sent:

1. the venue latch (an HTTP 403 ban of 600 s, or a HALT answer of the venue) and the licence: the
   face mints VenueLicence(v) for EVERY write from the actual software lock and the venue's
   verifier row; a missing producer is closed;
2. the native request, the scope and the dispatch token bind; the venue builder selects the row;
3. the pinned registry binding of that row and the durable dispatch context (TX2) bind; the
   context is the SHARED record of trader/adapters/base/face_context.py, so the service's one
   durable producer (StoreDispatchContexts) feeds this core as it feeds the Binance face; from
   here every step and the frame write end at the stored send cutoff ``send_by_ns`` (PR52, P5 6
   T3: the gate may sign up to its timeout after it receives the frame);
4. the frame is rebuilt by the ONE venue builder and must hash to the stored gate_request_sha256
   (and so must the stored frame, when the producer passes it: OKX reads its expTime from it);
5. an order's price must sit inside the venue's price-limit band (entries are capped there);
6. the write lanes admit it (reduce-only and cancels have their reserved share);
7. one gate.write that writes the frame before the send cutoff; its answer is classified by the
   venue's own E1 table, never a fill.

No HTTP, signing, credential, default request id, retry or runtime authority lives here. The
records below are DATA, never authentication, commit or permission proofs by themselves.
"""

import asyncio
import hashlib
import re
from collections.abc import Callable
from dataclasses import dataclass, replace
from decimal import Decimal
from enum import StrEnum
from queue import Queue
from types import MethodType
from typing import Final, Protocol

from trader.adapters.base.face_context import (
    DispatchContext,
    DispatchContextSource,
    GateWriter,
    RegistryBinding,
    RegistryInput,
)
from trader.adapters.base.license import VenueLicence, VenueLicensing
from trader.adapters.base.sbox_client import (
    ChannelFailureError,
    ChannelPhase,
    ClientRefusedError,
    ProtocolRefusedError,
    SignedVenueClient,
)
from trader_domain.clock import Clock
from trader_domain.contract_family import ContractVenue
from trader_domain.exec_ids import DispatchKey, DispatchPurpose
from trader_domain.guard_wire import (
    GateEffect,
    GateOutcome,
    GateOutcomeKind,
    WireError,
    WriteRequest,
    decode,
    encode,
)
from trader_domain.linear_write import (
    REQUEST_ID,
    NativeRequest,
    WriteBuildError,
    frame_sha256,
    native,
    request_kind,
)
from trader_domain.outcomes import (
    EXCH_CODE_BY_RULE,
    ClassifiedWriteOutcome,
    OutcomeClass,
    TransportPhase,
    classify_write_outcome,
)
from trader_domain.risk_intent import RiskBook
from trader_domain.venue_models import (
    AlgoRequest,
    AmendRequest,
    CancelRequest,
    OrderRequest,
    OrderSide,
    OrderType,
    VenueScope,
)
from trader_domain.venue_ports import DispatchToken
from trader_domain.venue_write_binding import WriteOperation, WriteRow
from trader_domain.venues import InstrumentKey, VenueId, venue_of

_HASH: Final = re.compile(r"[0-9a-f]{64}")
_NS_PER_S: Final = 1_000_000_000
RULE_VENUE_LOCKED: Final = "write:venue_locked"
RULE_VENUE_BANNED: Final = "write:venue_banned"
RULE_VENUE_HALTED: Final = "write:venue_halted"


class GateFaceRefusedError(ValueError):
    """Local builder/admission refusal before RPC; it is no remote gate outcome."""


_CLIENT_METHODS: Final = tuple(
    (name, getattr(SignedVenueClient, name))
    for name in (
        "write",
        "_remaining",
        "_profile",
        "_admit",
        "_exchange",
        "_roundtrip",
        "_send",
        "_receive",
    )
)
_CLIENT_CLOSE: Final = SignedVenueClient._close  # noqa: SLF001 -- Capture actual socket retirement.
_CLIENT_PEER: Final = SignedVenueClient._check_peer  # noqa: SLF001 -- Capture the original native authentication operation.


class NativeGateData:
    """One native PRIMARY reply slot, DATA only, with no permission or SQL effect.

    The actual face brackets its original authenticated client call. Fake writers,
    copied observations and an unsafe constructor cannot populate this owner.
    Unconsumed data is retained rather than overwritten by another PRIMARY call.
    """

    def __init__(self, gate: SignedVenueClient, clock: Clock) -> None:
        if type(gate) is not SignedVenueClient:
            raise GateFaceRefusedError("TRADE_NATIVE_CHANNEL_REQUIRED")
        self._gate, self.clock = gate, clock
        self._face: object | None = None
        self._signed_slot: Queue[tuple[object, DispatchKey, str, int, str]] | None = None
        self._original_slot: Queue[tuple[object, DispatchKey, str, int, str]] | None = None
        self._signed_token: object | None = None
        self._profile = gate._profile_source  # noqa: SLF001 -- Bind the actual original channel producers.
        self._lock = gate._live_lock  # noqa: SLF001 -- Bind the actual original channel producers.
        self._active: tuple[object, asyncio.Task[object], DispatchKey, bytes] | None = None
        self._reply: tuple[DispatchKey, bytes, bytes | None] | None = None
        self._check()

    def _check(self) -> None:
        gate = self._gate
        if (
            type(self) is not NativeGateData
            or type(gate) is not SignedVenueClient
            or self._signed_slot is not self._original_slot
            or (self._signed_slot is not None and self._signed_slot.maxsize != 1)
            or gate._clock is not self.clock  # noqa: SLF001 -- SAME native channel Clock.
            or gate._profile_source is not self._profile  # noqa: SLF001 -- Actual producer identity.
            or gate._live_lock is not self._lock  # noqa: SLF001 -- Actual producer identity.
            or gate._check_peer is not _CLIENT_PEER  # noqa: SLF001 -- Never accept a substituted peer check.
            or gate._close is not _CLIENT_CLOSE  # noqa: SLF001 -- Preserve actual socket retirement.
        ):
            raise GateFaceRefusedError("TRADE_NATIVE_CHANNEL_CHANGED")
        for name, original in _CLIENT_METHODS:
            method = getattr(gate, name)
            if (
                type(method) is not MethodType
                or method.__self__ is not gate
                or method.__func__ is not original
            ):
                raise GateFaceRefusedError("TRADE_NATIVE_CHANNEL_CHANGED")

    def bind_signed_channel(
        self, slot: Queue[tuple[object, DispatchKey, str, int, str]], token: object
    ) -> None:
        self._check()
        if (
            type(slot) is not Queue
            or slot.maxsize != 1
            or self._face is not None
            or self._signed_slot is not None
            or self._signed_token is not None
        ):
            raise GateFaceRefusedError("TRADE_NATIVE_CHANNEL_BINDING_REFUSED")
        self._signed_slot = self._original_slot = slot
        self._signed_token = token

    def _begin(self, face: object, key: DispatchKey, wire: WriteRequest) -> None:
        self._check()
        task = asyncio.current_task()
        if (
            face is not self._face
            or self._active is not None
            or self._reply is not None
            or (self._signed_slot is not None and not self._signed_slot.empty())
            or task is None
        ):
            raise GateFaceRefusedError("TRADE_NATIVE_DATA_STILL_OWNED")
        captured_key = DispatchKey(key.intent_id, key.purpose, key.attempt, key.slice)
        self._active = (face, task, captured_key, encode(decode(WriteRequest, encode(wire))))

    def _finish(
        self, face: object, key: DispatchKey, wire: WriteRequest, reply: GateOutcome | None
    ) -> None:
        self._check()
        expected = (face, asyncio.current_task(), key, encode(wire))
        if self._active != expected:
            raise GateFaceRefusedError("TRADE_NATIVE_CALL_CHANGED")
        encoded = None if reply is None else encode(decode(GateOutcome, encode(reply)))
        if reply is not None and reply.request_id != wire.request_id:
            raise GateFaceRefusedError("TRADE_NATIVE_REPLY_CHANGED")
        captured_key = DispatchKey(key.intent_id, key.purpose, key.attempt, key.slice)
        self._reply = (captured_key, encode(wire), encoded)
        if (
            reply is not None
            and reply.outcome is GateOutcomeKind.SENT
            and reply.sent is not None
            and self._signed_slot is not None
        ):
            self._signed_slot.put_nowait(
                (
                    self._signed_token,
                    captured_key,
                    frame_sha256(wire),
                    reply.sent.sign_ts,
                    hashlib.sha256(encode(reply)).hexdigest(),
                )
            )
        self._active = None

    async def _write(
        self, face: object, key: DispatchKey, wire: WriteRequest, send_by: int, deadline: int
    ) -> GateOutcome:
        self._begin(face, key, wire)
        reply: GateOutcome | None = None
        try:
            reply = await self._gate.write(wire, send_by_ns=send_by, deadline_ns=deadline)
            return reply
        finally:
            self._finish(face, key, wire, reply)

    def take(self, key: DispatchKey) -> tuple[WriteRequest, GateOutcome | None] | None:
        """Detach original native codec DATA; this grants no execution truth."""
        self._check()
        retained = self._reply
        if retained is None:
            return None
        actual, request, reply = retained
        if type(key) is not DispatchKey or actual != key:
            raise GateFaceRefusedError("TRADE_NATIVE_REPLY_FOREIGN")
        result = (
            decode(WriteRequest, request),
            None if reply is None else decode(GateOutcome, reply),
        )
        self._reply = None
        return result


class LatchKind(StrEnum):
    """Why a face stops every later write (MV17 M17-3: a 403 stops writes; the HALT codes)."""

    BAN = "BAN"
    HALT = "HALT"


@dataclass(frozen=True, slots=True)
class Latch:
    """BAN holds writes for ``hold_s`` seconds from the answer; HALT until a new composition."""

    kind: LatchKind
    hold_s: int | None


@dataclass(frozen=True, slots=True)
class PriceBand:
    """The venue's price-limit band of one instrument: a sell below ``sell_floor`` or a buy above
    ``buy_ceiling`` is refused (OKX sellLmt / buyLmt; Bybit the price-limit band)."""

    sell_floor: Decimal
    buy_ceiling: Decimal


class WriteLaneSource(Protocol):
    async def acquire(self, row: WriteRow, *, reducing: bool, deadline_ns: int) -> bool:
        """The per-UID write lanes; never a trade-authority flag."""
        ...


class PriceBandSource(Protocol):
    async def band(self, key: InstrumentKey, *, deadline_ns: int) -> PriceBand | None: ...


type FrameBuilder = Callable[[WriteOperation, NativeRequest, DispatchContext], WriteRequest]
type SentClassifier = Callable[[WriteOperation, int, str], ClassifiedWriteOutcome]
type LatchRule = Callable[[ClassifiedWriteOutcome], Latch | None]


@dataclass(frozen=True, slots=True)
class VenueCodec:
    """The venue-specific half: row selection, the ONE frame builder, the E1 table, the latch."""

    venue: VenueId
    segment: ContractVenue
    endpoint: Callable[[WriteOperation, NativeRequest], str]
    build: FrameBuilder
    classify_sent: SentClassifier
    latch: LatchRule


def write_result(
    kind: OutcomeClass,
    rule: str,
    segment: ContractVenue,
    status: int | None,
    code: int | None,
    *,
    clock_resync: bool = False,
) -> ClassifiedWriteOutcome:
    """A venue table row as the L0 write record (the caller-facing reason from the L0 catalogue)."""
    return ClassifiedWriteOutcome(
        kind,
        rule,
        status,
        code,
        segment=segment,
        reason_code=EXCH_CODE_BY_RULE.get(rule),
        needs_clock_resync=clock_resync,
    )


def unknown_write(segment: ContractVenue, status: int | None = None) -> ClassifiedWriteOutcome:
    """An answer no table names: INDETERMINATE (the request may have executed)."""
    return write_result(OutcomeClass.INDETERMINATE, "write:indeterminate", segment, status, None)


def classify_gate_reply(
    codec: VenueCodec, operation: WriteOperation, reply: object, *, request_id: str
) -> ClassifiedWriteOutcome:
    """A SENT answer goes to the venue's own table; REFUSED, NOT_READY and FAULT keep the typed
    L0 gate classification. A malformed or foreign reply stays unknown (never a success)."""
    captured: GateOutcome | None = None
    if type(reply) is GateOutcome:
        try:
            captured = decode(GateOutcome, encode(reply))
        except (WireError, AttributeError, TypeError, ValueError):
            captured = None
    if captured is not None and captured.request_id != request_id:
        captured = None
    if (
        captured is not None
        and captured.outcome is GateOutcomeKind.SENT
        and captured.sent is not None
    ):
        sent = captured.sent
        if type(sent.status) is int and type(sent.body) is str:
            return codec.classify_sent(operation, sent.status, sent.body)
        return unknown_write(codec.segment)
    return classify_write_outcome(segment=codec.segment, gate_outcome=captured)


def _key(value: object) -> DispatchKey:
    if (
        type(value) is not DispatchKey
        or type(value.intent_id) is not str
        or type(value.attempt) is not int
        or type(value.slice) is not int
    ):
        raise GateFaceRefusedError("TRADE_DISPATCH_KEY_REFUSED")
    return DispatchKey(value.intent_id, value.purpose, value.attempt, value.slice)


def _same_endpoint(actual: object, row: WriteRow) -> bool:
    return (
        type(actual) is WriteRow
        and type(actual.segment) is ContractVenue
        and all(type(getattr(actual, name)) is str for name in ("endpoint_id", "method", "path"))
        and (actual.endpoint_id, actual.segment, actual.method, actual.path)
        == (row.endpoint_id, row.segment, row.method, row.path)
    )


def _reducing(request: NativeRequest, context: DispatchContext) -> bool:
    if isinstance(request, CancelRequest):
        return True
    envelope = context.envelope
    return envelope is not None and envelope.effect is GateEffect.RISK_REDUCING


def _inside(band: PriceBand | None, side: OrderSide, price: Decimal) -> bool:
    if (
        type(band) is not PriceBand
        or type(band.sell_floor) is not Decimal
        or type(band.buy_ceiling) is not Decimal
        or not band.sell_floor.is_finite()
        or not band.buy_ceiling.is_finite()
        or band.sell_floor <= 0
        or band.sell_floor > band.buy_ceiling
    ):
        return False
    if side is OrderSide.BUY:
        return price <= band.buy_ceiling
    return side is OrderSide.SELL and price >= band.sell_floor


class GateFaceCore:
    """One LIVE-book listing segment of Bybit or OKX; only the service composes production ports."""

    def __init__(  # noqa: PLR0913 - every producer explicit, none defaulted
        self,
        codec: VenueCodec,
        scope: VenueScope,
        clock: Clock,
        *,
        rows: tuple[WriteRow, ...] | None,
        gate: GateWriter | None,
        registry: RegistryInput | None,
        contexts: DispatchContextSource | None,
        lanes: WriteLaneSource | None,
        licensing: VenueLicensing | None,
        bands: PriceBandSource | None,
    ) -> None:
        if type(codec) is not VenueCodec or codec.venue is not venue_of(codec.segment):
            raise GateFaceRefusedError("TRADE_CODEC_REFUSED")
        self._codec = codec
        self._scope = native(scope, VenueScope)
        if (
            self._scope.segment is not codec.segment
            or self._scope.venue_id is not codec.venue
            or self._scope.book is not RiskBook.LIVE
        ):
            raise GateFaceRefusedError("TRADE_SCOPE_REFUSED")
        self._clock = clock
        self._rows = rows
        self._gate = gate
        self._registry = registry.source if type(registry) is RegistryInput else None
        self._registry_pin = registry.pin if type(registry) is RegistryInput else None
        self._contexts = contexts
        self._lanes = lanes
        self._licensing = licensing
        self._bands = bands
        self._last_mono = -1
        self._banned_until_ns: int | None = None
        self._halted = False
        self._native_data: NativeGateData | None = None
        self._original_data: NativeGateData | None = None

    def bind_native_data(self, owner: NativeGateData) -> None:
        """Pre-use composition of the actual channel's one DATA slot."""
        if (
            type(self) is not GateFaceCore
            or type(owner) is not NativeGateData
            or owner._gate is not self._gate  # noqa: SLF001 -- Bind the actual channel owner.
            or owner.clock is not self._clock
            or (owner._face is not None and owner._face is not self)  # noqa: SLF001 -- One actual face per slot.
            or self._native_data is not self._original_data
            or (self._native_data is not None and self._native_data is not owner)
        ):
            raise GateFaceRefusedError("TRADE_NATIVE_DATA_BINDING_REFUSED")
        owner._check()  # noqa: SLF001 -- Native method/Clock identity.
        owner._face = self  # noqa: SLF001 -- One actual face per slot.
        self._native_data = self._original_data = owner

    @property
    def scope(self) -> VenueScope:
        return native(self._scope, VenueScope)

    @property
    def halted(self) -> bool:
        """True after a HALT answer: every later write is NOT_SENT until a new composition."""
        return self._halted

    def _now(self) -> int:
        now = self._clock.monotonic_ns()
        if type(now) is not int or now < 0 or now < self._last_mono:
            raise GateFaceRefusedError("TRADE_CLOCK_REFUSED")
        self._last_mono = now
        return now

    def _remaining(self, deadline_ns: int) -> float:
        now = self._now()
        if type(deadline_ns) is not int or deadline_ns <= now:
            raise GateFaceRefusedError("TRADE_DEADLINE_REFUSED")
        return (deadline_ns - now) / _NS_PER_S

    def _latched(self) -> str | None:
        if self._halted:
            return RULE_VENUE_HALTED
        if self._banned_until_ns is not None:
            if self._now() < self._banned_until_ns:
                return RULE_VENUE_BANNED
            self._banned_until_ns = None
        return None

    def _row(self, operation: WriteOperation, endpoint_id: str) -> WriteRow:
        if type(self._rows) is not tuple:
            raise GateFaceRefusedError("TRADE_ROWS_MISSING")
        rows = [
            row
            for row in self._rows
            if type(row) is WriteRow
            and row.segment is self._scope.segment
            and row.operation is operation
            and row.endpoint_id == endpoint_id
        ]
        if len(rows) != 1:
            raise GateFaceRefusedError("TRADE_ROW_AMBIGUOUS_OR_MISSING")
        return rows[0]

    async def _licence(self, deadline_ns: int) -> None:
        licence: VenueLicence | None = None
        if type(self._licensing) is VenueLicensing:
            try:
                licence = await self._licensing.mint(self._codec.venue, deadline_ns=deadline_ns)
            except Exception:  # noqa: BLE001 - every producer failure is the closed venue lock
                licence = None
        if type(licence) is not VenueLicence or licence.venue is not self._codec.venue:
            raise _VenueLockedError(RULE_VENUE_LOCKED)

    def _context(
        self, context: object, key: DispatchKey, request: NativeRequest
    ) -> DispatchContext:
        if (
            type(context) is not DispatchContext
            or _key(context.key) != key
            or native(context.scope, VenueScope) != self._scope
            or type(context.instrument) is not InstrumentKey
            or context.instrument != request.key
        ):
            raise GateFaceRefusedError("TRADE_DURABLE_CONTEXT_MISSING")
        if (
            type(context.request_id) is not str
            or REQUEST_ID.fullmatch(context.request_id) is None
            or type(context.gate_request_sha256) is not str
            or _HASH.fullmatch(context.gate_request_sha256) is None
            or (
                context.stored_request is not None
                and type(context.stored_request) is not WriteRequest
            )
        ):
            raise GateFaceRefusedError("TRADE_DURABLE_ID_REFUSED")
        if type(context.send_by_ns) is not int or context.send_by_ns <= 0:
            raise GateFaceRefusedError("TRADE_DURABLE_SEND_WINDOW_REFUSED")
        if (
            isinstance(request, (OrderRequest, AlgoRequest, AmendRequest))
            and request.envelope != context.envelope
        ):
            raise GateFaceRefusedError("TRADE_ENVELOPE_BINDING_REFUSED")
        return context

    async def _band(self, request: NativeRequest, deadline_ns: int) -> None:
        if not isinstance(request, OrderRequest) or request.order_type is not OrderType.LIMIT:
            return
        price = request.price
        band = (
            None
            if self._bands is None
            else await self._bands.band(request.key, deadline_ns=deadline_ns)
        )
        if price is None or not _inside(band, request.side, price):
            raise GateFaceRefusedError("TRADE_PRICE_OUTSIDE_BAND")

    async def _prepare(
        self,
        operation: WriteOperation,
        token: DispatchToken,
        proposed: NativeRequest,
        deadline_ns: int,
    ) -> tuple[WriteRequest, int]:
        await self._licence(deadline_ns)
        if (
            self._registry is None
            or self._contexts is None
            or self._lanes is None
            or self._gate is None
        ):
            raise GateFaceRefusedError("TRADE_PRODUCER_MISSING")
        if type(self._registry_pin) is not str or _HASH.fullmatch(self._registry_pin) is None:
            raise GateFaceRefusedError("TRADE_REGISTRY_PIN_MISSING")
        if type(token) is not DispatchToken:
            raise GateFaceRefusedError("TRADE_TOKEN_REFUSED")
        key = _key(token.key)
        request = native(proposed, request_kind(operation))
        if request.scope != self._scope or _key(request.dispatch_key) != key:
            raise GateFaceRefusedError("TRADE_REQUEST_BINDING_REFUSED")
        row = self._row(operation, self._codec.endpoint(operation, request))
        binding = await self._registry.row(row.endpoint_id, deadline_ns=deadline_ns)
        if (
            type(binding) is not RegistryBinding
            or not _same_endpoint(binding.row, row)
            or binding.registry_sha256 != self._registry_pin
        ):
            raise GateFaceRefusedError("TRADE_REGISTRY_BINDING_REFUSED")
        context = self._context(
            await self._contexts.context(key, deadline_ns=deadline_ns), key, request
        )
        # The frame must reach the gate before the stored send cutoff (P5 6, T3; PR52): every
        # later preflight step and the frame write itself end there, never at the reply deadline.
        send_by = min(deadline_ns, context.send_by_ns)
        self._remaining(send_by)
        wire = self._codec.build(operation, request, context)
        stored = context.stored_request
        if (
            type(wire) is not WriteRequest
            or wire.endpoint_id != row.endpoint_id
            or frame_sha256(wire) != context.gate_request_sha256
            or (stored is not None and frame_sha256(stored) != context.gate_request_sha256)
        ):
            raise GateFaceRefusedError("TRADE_DURABLE_HASH_REFUSED")
        await self._band(request, send_by)
        reducing = _reducing(request, context)
        if await self._lanes.acquire(row, reducing=reducing, deadline_ns=send_by) is not True:
            raise GateFaceRefusedError("TRADE_RATE_UNAVAILABLE")
        self._remaining(send_by)
        return wire, send_by

    def _local(self, rule: str | None = None) -> ClassifiedWriteOutcome:
        outcome = classify_write_outcome(segment=self._codec.segment, local_refused=True)
        return outcome if rule is None else replace(outcome, rule=rule)

    def _observe(self, outcome: ClassifiedWriteOutcome) -> None:
        """Latch on the answer; it never loses the outcome. A ban whose end cannot be read from
        the clock (or a malformed latch) stops writes like a HALT: closed, never open."""
        latch = self._codec.latch(outcome)
        if latch is None:
            return
        if latch.kind is LatchKind.BAN and type(latch.hold_s) is int and latch.hold_s > 0:
            try:
                until = self._now() + latch.hold_s * _NS_PER_S
            except GateFaceRefusedError:
                self._halted = True
                return
            if self._banned_until_ns is None or until > self._banned_until_ns:
                self._banned_until_ns = until
            return
        self._halted = True

    async def _write_gate(
        self, key: DispatchKey, wire: WriteRequest, send_by: int, deadline: int
    ) -> GateOutcome:
        data = self._native_data
        if data is not self._original_data or self._gate is None:
            raise GateFaceRefusedError("TRADE_NATIVE_DATA_BINDING_CHANGED")
        if data is not None and key.purpose is DispatchPurpose.PRIMARY:
            return await data._write(self, key, wire, send_by, deadline)  # noqa: SLF001 -- Original prepared native call only.
        return await self._gate.write(wire, send_by_ns=send_by, deadline_ns=deadline)

    async def run(
        self,
        operation: WriteOperation,
        token: DispatchToken,
        request: NativeRequest,
        deadline_ns: int,
    ) -> ClassifiedWriteOutcome:
        """One write, classified; a refusal before RPC is NOT_SENT and sends no byte."""
        latched: str | None
        try:
            latched = self._latched()
        except GateFaceRefusedError:
            latched = "write:local_refused"
        if latched is not None:
            return self._local(latched)
        wire: WriteRequest | None = None
        send_by = 0
        locked = False
        try:
            async with asyncio.timeout(self._remaining(deadline_ns)):
                wire, send_by = await self._prepare(operation, token, request, deadline_ns)
        except _VenueLockedError:
            locked = True
        except Exception:  # noqa: BLE001 - before RPC only; private producer/model detail never escapes
            wire = None
        if locked:
            return self._local(RULE_VENUE_LOCKED)
        if wire is None or self._gate is None:
            return self._local()
        # No outer preflight timeout covers RPC: after-send errors must remain unknown. The
        # client writes the frame only before send_by (the stored cutoff) and waits for the
        # reply until deadline_ns.
        reply: GateOutcome | None = None
        before_gate: ClassifiedWriteOutcome | None = None
        try:
            reply = await self._write_gate(token.key, wire, send_by, deadline_ns)
        except (ClientRefusedError, ProtocolRefusedError):
            before_gate = self._local()
        except ChannelFailureError as error:
            if error.phase is ChannelPhase.CONNECT and error.may_have_reached_gate is False:
                before_gate = classify_write_outcome(
                    segment=self._codec.segment, fault_phase=TransportPhase.CONNECT
                )
        except Exception:  # noqa: BLE001 - after-RPC producer errors stay unknown; never expose payloads
            reply = None
        if before_gate is not None:
            return before_gate
        outcome = classify_gate_reply(self._codec, operation, reply, request_id=wire.request_id)
        self._observe(outcome)
        return outcome


class _VenueLockedError(GateFaceRefusedError):
    """VenueLicence(v) could not be minted: the venue is locked (MV 4.6 VENUE_LOCKED)."""


def build_frame(
    builder: Callable[..., WriteRequest],
    operation: WriteOperation,
    request: NativeRequest,
    context: DispatchContext,
    **extra: object,
) -> WriteRequest:
    """Call a venue builder with the durable context's ids; a builder refusal stays local."""
    try:
        return builder(
            operation,
            request,
            request_id=context.request_id,
            client_id=context.client_id,
            envelope=context.envelope,
            **extra,
        )
    except WriteBuildError as error:
        raise GateFaceRefusedError(str(error)) from None
