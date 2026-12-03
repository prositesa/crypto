"""Core's keyless gate.read and stream.attach clients (P5 AMENDMENT 5 E8/E9; SI5 4.4).

Owner document: .cache/p5-design/PLAN.md AMENDMENT 5 section 2 ("Signed reads: gate.read, one
    call, returning status, rate headers and body"; "User streams: ... core reads their inbound
    frames through stream.attach. Core never holds a listenKey") and .cache/si-design/PLAN.md 4.4
    (gate.read {request_id, venue, segment, read_id | path, params}; stream.attach {venue}).

Core never signs, never builds a URL, a query or a header, and never sees a key or a session.
A signed read is a ``GateReadRequest`` naming an allow-list READ row by its id; sbox builds the
GET itself and answers a ``GateOutcome``. A private stream is a ``stream.attach`` subscription:
sbox relays the inbound frames of the session it owns, and the only frame core ever sends on
it is ``stream.attach {venue}`` again (a ping of its own subscription).

The byte transport is injected: ``LinkOpener.open`` returns a ``FrameLink`` on an sbox.sock
connection whose kernel peer the producer has ALREADY checked (the image-owned opener, beside
the gate.write client). ``StreamLink`` frames any asyncio stream pair. Nothing here opens a
socket, so a test can run the real SI5 relay and verbs on a socket pair.

Connections (si-design 4.4 PC2-21: "core's one subscription connection plus 5 request
connections"; peers.toml gives core ``max_connections = 6`` on sbox.sock and sbox refuses any
more at accept): the service owns ONE ``StreamHub``, whose single stream connection carries the
stream.attach subscription of every venue and fans each venue's items out to that venue's
consumers (the USD-M and the COIN-M user streams share the Binance one), and ONE
``SboxGateReader``, which never holds more than ``READ_CONNECTIONS_MAX`` gate.read connections
at once. One subscription connection plus three read connections leaves two of the six for
gate.write, so a protective write is never refused at CONNECT because reads used the slots.
"""

import asyncio
import contextlib
import hashlib
import re
import threading
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from enum import StrEnum
from types import MappingProxyType
from typing import Final, Protocol

from trader_domain.canonical_json import CanonicalJsonError, canonical_bytes, loads_strict
from trader_domain.charter import CharterDigest
from trader_domain.clock import Clock, ClockOffsetUnavailableError
from trader_domain.clock_service import ObservedExchangeTime, OwnedExchangeObservation
from trader_domain.contract_family import ContractVenue
from trader_domain.custody_inventory import (
    CUSTODY_READ_ID,
    CustodyInventory,
    CustodyInventoryError,
    decode_inventory,
)
from trader_domain.exec_ids import OWN_CLIENT_ID_RE
from trader_domain.guard_wire import CeilingView, GateOutcome, GuardFacts, WireError, decode
from trader_domain.risk_intent import RiskBook
from trader_domain.venue_models import VenueScope
from trader_domain.venues import InstrumentKey, VenueId, venue_of

READ_VERB: Final = "gate.read"
STREAM_VERB: Final = "stream.attach"
GUARD_FACTS_VERB: Final = "guard.facts"
STATUS_VERB: Final = "write.status"
CHARTER_VERB: Final = "charter.get"
CEILINGS_VERB: Final = "ceilings.get"
_CEILING_DECIMAL_TEXT_MAX: Final = 32  # SafeBox ceiling store DECIMAL_TEXT_MAX.
_BOOT_ID: Final = re.compile(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}", re.ASCII)
_HTTP_MIN: Final = 100
_HTTP_MAX: Final = 599
FRAME_CAP_BYTES: Final = 65_536
"""sbox.sock's frame cap (peers.toml max_frame_bytes; conn.py REPLY_CAP_BYTES)."""
MAX_PARAMS: Final = 32
"""verbs.py MAX_PARAMS: a gate.read carries at most 32 parameters."""
CORE_SBOX_CONNECTIONS: Final = 6
"""peers.toml [sockets."sbox.sock".peers.core] max_connections (pinned by a test)."""
READ_CONNECTIONS_MAX: Final = 3
"""gate.read connections core holds at once: with the one stream connection, two of core's six
sbox.sock connections always stay free for gate.write."""
WRITE_CONNECTIONS_RESERVED: Final = CORE_SBOX_CONNECTIONS - 1 - READ_CONNECTIONS_MAX
_VERSION: Final = 1
_PREFIX_BYTES: Final = 4
_REQUEST_ID: Final = re.compile(r"[A-Za-z0-9_.:-]{1,64}", re.ASCII)
_READ_ID: Final = re.compile(r"[A-Z][A-Z0-9]*(?:-[A-Z0-9]+){1,7}", re.ASCII)
_SEGMENT: Final = re.compile(r"[A-Z][A-Z0-9_]{0,31}", re.ASCII)
_PARAM_NAME: Final = re.compile(r"[A-Za-z][A-Za-z0-9]{0,63}", re.ASCII)
_PARAM_VALUE: Final = re.compile(r"[A-Za-z0-9_.:-]{1,128}", re.ASCII)
_NS_PER_S: Final = 1_000_000_000
# The same HUMAN limit bounds checked by CeilingStore.check.
_CHARTER_LIMIT_MIN_BYTES: Final = 1024
_CHARTER_LIMIT_MAX_BYTES: Final = 16384


class VerbRefusedError(ValueError):
    """A local precondition refused the request before any byte; no payload is echoed."""


class LinkPhase(StrEnum):
    """How far a request got toward sbox (a read changes nothing, so every phase may retry)."""

    CONNECT = "CONNECT"
    WRITE = "WRITE"
    READ = "READ"


class LinkFailureError(RuntimeError):
    def __init__(self, phase: LinkPhase, reason: str) -> None:
        self.phase = phase
        self.reason = reason
        super().__init__("SBOX_LINK_" + phase.value + "_" + reason)


class FrameLink(Protocol):
    """One authenticated sbox.sock connection carrying length-prefixed canonical frames."""

    async def send(self, body: bytes) -> None: ...

    async def receive(self) -> bytes: ...

    async def close(self) -> None: ...


class LinkOpener(Protocol):
    async def open(self, *, deadline_ns: int) -> FrameLink:
        """A connection to sbox.sock whose kernel peer was checked before this returns."""
        ...


class StreamLink:
    """``FrameLink`` over an asyncio stream pair: a 4-byte big-endian length, then the body."""

    def __init__(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        self._reader = reader
        self._writer = writer

    async def send(self, body: bytes) -> None:
        if type(body) is not bytes or not 0 < len(body) <= FRAME_CAP_BYTES:
            raise VerbRefusedError("SBOX_FRAME_REFUSED")
        self._writer.write(len(body).to_bytes(_PREFIX_BYTES, "big") + body)
        await self._writer.drain()

    async def receive(self) -> bytes:
        head = await self._reader.readexactly(_PREFIX_BYTES)
        length = int.from_bytes(head, "big")
        if not 0 < length <= FRAME_CAP_BYTES:
            raise VerbRefusedError("SBOX_FRAME_OVERSIZE")
        return await self._reader.readexactly(length)

    async def close(self) -> None:
        self._writer.close()
        try:
            async with asyncio.timeout(1.0):
                await self._writer.wait_closed()
        except (OSError, TimeoutError):
            return


def _outer(verb: str, payload: Mapping[str, object]) -> bytes:
    return canonical_bytes({"payload": dict(payload), "v": _VERSION, "verb": verb})


def _payload_of(body: bytes, verb: str) -> dict[str, object] | None:
    """The payload of one canonical answer frame of ``verb``, or None (DATA check only)."""
    try:
        outer = loads_strict(body)
        if (
            type(outer) is dict
            and set(outer) == {"v", "verb", "payload"}
            and type(outer["v"]) is int
            and outer["v"] == _VERSION
            and outer["verb"] == verb
            and type(outer["payload"]) is dict
            and canonical_bytes(outer) == body
        ):
            return outer["payload"]
    except (CanonicalJsonError, ValueError, TypeError, RecursionError):
        return None
    return None


# ---------------------------------------------------------------------------------------------
# gate.read
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class GateReadRequest:
    """One signed read by allow-list READ row id; never a method, path, URL or header."""

    request_id: str
    venue: VenueId
    segment: str
    read_id: str
    params: Mapping[str, str]

    def __post_init__(self) -> None:
        params: object = self.params
        if (
            type(self.request_id) is not str
            or _REQUEST_ID.fullmatch(self.request_id) is None
            or type(self.venue) is not VenueId
            or type(self.segment) is not str
            or _SEGMENT.fullmatch(self.segment) is None
            or type(self.read_id) is not str
            or _READ_ID.fullmatch(self.read_id) is None
            or not isinstance(params, Mapping)
            or len(params) > MAX_PARAMS
        ):
            raise VerbRefusedError("SBOX_READ_REFUSED")
        copied: dict[str, str] = {}
        for name, value in params.items():
            if (
                type(name) is not str
                or _PARAM_NAME.fullmatch(name) is None
                or type(value) is not str
                or _PARAM_VALUE.fullmatch(value) is None
            ):
                raise VerbRefusedError("SBOX_READ_PARAM_REFUSED")
            copied[name] = value
        object.__setattr__(self, "params", MappingProxyType(dict(sorted(copied.items()))))


@dataclass(frozen=True, slots=True)
class ObservedGateRead:
    """One original gate.read result and the Core clock point at frame receipt."""

    request: GateReadRequest
    outcome: GateOutcome
    observation: OwnedExchangeObservation | None
    deadline_ns: int


class ObservedReadCancelled(asyncio.CancelledError):
    """Cancellation after a decoded read; the receipt remains available to its caller."""

    def __init__(self, receipt: ObservedGateRead) -> None:
        super().__init__("SBOX_READ_CANCELLED_AFTER_REPLY")
        self.receipt = receipt


class ObservedReadCloseUnconfirmedError(RuntimeError):
    """The frame completed but native link retirement did not complete."""

    def __init__(self, receipt: ObservedGateRead) -> None:
        super().__init__("SBOX_READ_CLOSE_UNCONFIRMED")
        self.receipt = receipt


class _ObservedCloseCancelledError(RuntimeError):
    """The close operation itself was cancelled, independently of the observer."""


def read_request_body(request: GateReadRequest) -> bytes:
    """The canonical gate.read frame body, captured before any I/O."""
    if type(request) is not GateReadRequest:
        raise VerbRefusedError("SBOX_READ_REFUSED")
    checked = GateReadRequest(
        request.request_id, request.venue, request.segment, request.read_id, dict(request.params)
    )
    body = _outer(
        READ_VERB,
        {
            "params": dict(checked.params),
            "read_id": checked.read_id,
            "request_id": checked.request_id,
            "segment": checked.segment,
            "venue": checked.venue.value,
        },
    )
    if len(body) > FRAME_CAP_BYTES:
        raise VerbRefusedError("SBOX_READ_OVERSIZE")
    return body


def decode_read_answer(body: bytes, request_id: str) -> GateOutcome:
    """The GateOutcome of one gate.read answer; anything else is ``VerbRefusedError``."""
    payload = _payload_of(body, READ_VERB) if type(body) is bytes else None
    result: GateOutcome | None = None
    if payload is not None:
        try:
            result = decode(GateOutcome, canonical_bytes(payload))
        except (WireError, CanonicalJsonError, ValueError, TypeError, AttributeError):
            result = None
    if result is None or result.request_id != request_id:
        raise VerbRefusedError("SBOX_READ_ANSWER_REFUSED")
    return result


def _decode_custody_inventory(body: bytes, request_id: str) -> CustodyInventory:
    payload = _payload_of(body, READ_VERB) if type(body) is bytes else None
    if payload is not None:
        try:
            return decode_inventory(canonical_bytes(payload), request_id)
        except (CustodyInventoryError, CanonicalJsonError):
            pass
    raise VerbRefusedError("SBOX_CUSTODY_ANSWER_REFUSED")


class WriteStatusKind(StrEnum):
    SENT = "SENT"
    NEVER_SENT = "NEVER_SENT"
    UNKNOWN = "UNKNOWN"


@dataclass(frozen=True, slots=True)
class WriteStatusReceipt:
    """Original journal response to the client's status lookup."""

    client_id: str
    kind: WriteStatusKind
    status: int | None
    body: str | None


def _write_status_body(client_id: str, tx2_boot_id: str) -> bytes:
    if (
        type(client_id) is not str
        or OWN_CLIENT_ID_RE.fullmatch(client_id) is None
        or type(tx2_boot_id) is not str
        or _BOOT_ID.fullmatch(tx2_boot_id) is None
    ):
        raise VerbRefusedError("SBOX_WRITE_STATUS_REQUEST_REFUSED")
    return _outer(STATUS_VERB, {"client_id": client_id, "tx2_boot_id": tx2_boot_id})


def _decode_write_status(body: bytes, client_id: str) -> WriteStatusReceipt:
    payload = _payload_of(body, STATUS_VERB) if type(body) is bytes else None
    if (
        payload is None
        or set(payload) != {"body", "client_id", "kind", "status"}
        or payload["client_id"] != client_id
    ):
        raise VerbRefusedError("SBOX_WRITE_STATUS_ANSWER_REFUSED")
    kind, status, raw = payload["kind"], payload["status"], payload["body"]
    if (
        kind == "SENT"
        and type(status) is int
        and _HTTP_MIN <= status <= _HTTP_MAX
        and type(raw) is str
    ):
        return WriteStatusReceipt(client_id, WriteStatusKind.SENT, status, raw)
    if kind in ("UNKNOWN", "NEVER_SENT") and type(kind) is str and status is None and raw is None:
        return WriteStatusReceipt(client_id, WriteStatusKind(kind), None, None)
    raise VerbRefusedError("SBOX_WRITE_STATUS_ANSWER_REFUSED")


def _decode_scoped_write_status(
    body: bytes, client_id: str, venue: str, segment: str, symbol: str
) -> WriteStatusReceipt:
    payload = _payload_of(body, STATUS_VERB) if type(body) is bytes else None
    if (
        payload is None
        or set(payload) != {"body", "client_id", "kind", "status", "venue", "segment", "symbol"}
        or (payload["venue"], payload["segment"], payload["symbol"]) != (venue, segment, symbol)
    ):
        raise VerbRefusedError("SBOX_SCOPED_WRITE_STATUS_ANSWER_REFUSED")
    legacy = {name: payload[name] for name in ("body", "client_id", "kind", "status")}
    return _decode_write_status(_outer(STATUS_VERB, legacy), client_id)


def _decode_charter_digest(body: bytes) -> CharterDigest:
    payload = _payload_of(body, CHARTER_VERB)
    if (
        payload is None
        or set(payload) != {"type", "format", "revision", "core_sha256"}
        or payload["type"] != "charter.digest"
        or type(payload["format"]) is not int
        or payload["format"] != 1
        or type(payload["revision"]) is not int
        or not 0 < payload["revision"] <= (1 << 63) - 1
        or type(payload["core_sha256"]) is not str
        or re.fullmatch(r"[0-9a-f]{64}", payload["core_sha256"]) is None
    ):
        raise VerbRefusedError("SBOX_CHARTER_DIGEST_REFUSED")
    return CharterDigest(payload["revision"], payload["core_sha256"])


def _ceiling_number(value: object) -> Decimal:
    if type(value) is not str or not value or len(value) > _CEILING_DECIMAL_TEXT_MAX:
        raise VerbRefusedError("SBOX_CEILING_VIEW_REFUSED")
    try:
        number = Decimal(value)
    except InvalidOperation:
        raise VerbRefusedError("SBOX_CEILING_VIEW_REFUSED") from None
    if not number.is_finite():
        raise VerbRefusedError("SBOX_CEILING_VIEW_REFUSED")
    return number


def _ceiling_map(value: object) -> dict[str, Decimal]:
    if type(value) is not dict or any(type(key) is not str for key in value):
        raise VerbRefusedError("SBOX_CEILING_VIEW_REFUSED")
    return {key: _ceiling_number(item) for key, item in value.items()}


def _ceiling_intake_policy(value: object) -> bool:
    return (
        type(value) is dict
        and set(value) == {"ttl_s", "max_per_10min", "max_failures", "lockout_s"}
        and all(type(item) is int and 1 <= item <= (1 << 53) - 1 for item in value.values())
    )


def _ceiling_expected_view(
    numbers: object, constants: object, view: CeilingView
) -> dict[str, object]:
    if (
        type(numbers) is not dict
        or set(numbers)
        not in (
            {"values", "liquidity", "max_slippage_bps", "allowed_families", "gap_budget"},
            {
                "values",
                "liquidity",
                "max_slippage_bps",
                "allowed_families",
                "gap_budget",
                "brain_charter_max_bytes",
            },
            {
                "values",
                "liquidity",
                "max_slippage_bps",
                "allowed_families",
                "gap_budget",
                "venue_key_intake",
            },
            {
                "values",
                "liquidity",
                "max_slippage_bps",
                "allowed_families",
                "gap_budget",
                "brain_charter_max_bytes",
                "venue_key_intake",
            },
        )
        or (
            "venue_key_intake" in numbers
            and not _ceiling_intake_policy(numbers["venue_key_intake"])
        )
        or (
            "brain_charter_max_bytes" in numbers
            and (
                type(numbers["brain_charter_max_bytes"]) is not int
                or not _CHARTER_LIMIT_MIN_BYTES
                <= numbers["brain_charter_max_bytes"]
                <= _CHARTER_LIMIT_MAX_BYTES
            )
        )
        or type(constants) is not dict
        or set(constants) != {"f_v", "slippage_allowance", "m_min", "band_tol"}
    ):
        raise VerbRefusedError("SBOX_CEILING_VIEW_REFUSED")
    values, liquidity, band = numbers["values"], numbers["liquidity"], constants["band_tol"]
    if (
        type(values) is not dict
        or any(type(key) is not str for key in values)
        or type(liquidity) is not dict
        or set(liquidity)
        != {
            "min_quote_volume_24h",
            "max_notional_share_of_volume_24h",
            "new_listing_cooldown_hours",
            "max_spread_bps",
        }
        or type(band) is not dict
        or set(band) != {"min_bps", "min_ticks"}
        or type(numbers["allowed_families"]) is not list
        or type(numbers["gap_budget"]) is not bool
        or type(liquidity["new_listing_cooldown_hours"]) is not int
        or type(band["min_ticks"]) is not int
    ):
        raise VerbRefusedError("SBOX_CEILING_VIEW_REFUSED")
    mapped = {
        key: item if key == "MARGIN_MODE" else _ceiling_number(item) for key, item in values.items()
    }
    return {
        "values": mapped,
        "liquidity": {
            "min_quote_volume_24h": _ceiling_number(liquidity["min_quote_volume_24h"]),
            "max_notional_share_of_volume_24h": _ceiling_number(
                liquidity["max_notional_share_of_volume_24h"]
            ),
            "new_listing_cooldown_hours": liquidity["new_listing_cooldown_hours"],
            "max_spread_bps": _ceiling_map(liquidity["max_spread_bps"]),
        },
        "max_slippage_bps": _ceiling_map(numbers["max_slippage_bps"]),
        "allowed_families": numbers["allowed_families"],
        "gap_budget_on": numbers["gap_budget"],
        "f_v": _ceiling_map(constants["f_v"]),
        "slippage_allowance": _ceiling_number(constants["slippage_allowance"]),
        "m_min": _ceiling_number(constants["m_min"]),
        "band_tol_bps": {
            "min_bps": _ceiling_number(band["min_bps"]),
            "min_ticks": band["min_ticks"],
        },
        "version": view.version,
        "sha256": view.sha256,
        "as_of_ns": view.as_of_ns,
    }


def _decode_ceiling_view(body: bytes) -> CeilingView:
    payload = _payload_of(body, CEILINGS_VERB)
    if payload is None or set(payload) != {"view", "numbers", "constants"}:
        raise VerbRefusedError("SBOX_CEILING_VIEW_REFUSED")
    try:
        raw = canonical_bytes(payload["view"])
        view = decode(CeilingView, raw)
        digest = hashlib.sha256(
            canonical_bytes({"numbers": payload["numbers"], "constants": payload["constants"]})
        ).hexdigest()
        if (
            view.version <= 0
            or view.as_of_ns < 0
            or view.sha256 != digest
            or canonical_bytes(
                _ceiling_expected_view(payload["numbers"], payload["constants"], view)
            )
            != raw
        ):
            raise VerbRefusedError("SBOX_CEILING_VIEW_REFUSED")
    except (WireError, CanonicalJsonError, TypeError, ValueError, KeyError):
        raise VerbRefusedError("SBOX_CEILING_VIEW_REFUSED") from None
    return view


class SboxGateReader:
    """gate.read on a fresh authenticated connection per read, bounded by the caller deadline.

    One instance serves every reader of the service (both Binance segments, every venue): it
    never holds more than ``max_connections`` connections at once (``READ_CONNECTIONS_MAX``), so
    reads cannot use up the sbox.sock slots a gate.write needs. A read that waits for a slot
    past its deadline fails at CONNECT: nothing was sent."""

    def __init__(
        self,
        opener: LinkOpener,
        clock: Clock,
        *,
        max_connections: int = READ_CONNECTIONS_MAX,
        status_opener: LinkOpener | None = None,
        charter_opener: LinkOpener | None = None,
        ceilings_opener: LinkOpener | None = None,
    ) -> None:
        if type(max_connections) is not int or not 1 <= max_connections <= READ_CONNECTIONS_MAX:
            raise ValueError("gate.read connections are 1 to READ_CONNECTIONS_MAX")
        self._opener = opener
        self._status_opener = status_opener
        self._charter_opener = charter_opener
        self._ceilings_opener = ceilings_opener
        self._clock = clock
        self._exchange_clock: ObservedExchangeTime | None = None
        self._slots = asyncio.Semaphore(max_connections)
        self._open = 0

    @property
    def connections(self) -> int:
        """Nonprotective connection resources held now, never above ``max_connections``."""
        return self._open

    async def acquire_nonprotective_connection(self, *, deadline_ns: int) -> "SboxConnectionLease":
        """Borrow this service's existing resource limit; this authenticates no operation.

        The borrower owns the returned resource through confirmed physical close.
        Unknown cleanup retains it, so mail cannot consume a protective-write slot.
        """
        if type(deadline_ns) is not int or deadline_ns <= 0:
            raise VerbRefusedError("SBOX_DEADLINE_REFUSED")
        try:
            async with asyncio.timeout(self._remaining_s(deadline_ns)):
                await self._slots.acquire()
        except TimeoutError:
            raise LinkFailureError(LinkPhase.CONNECT, "DEADLINE") from None
        self._open += 1
        return SboxConnectionLease(self)

    def _remaining_s(self, deadline_ns: int) -> float:
        now = self._clock.monotonic_ns()
        if type(now) is not int or now >= deadline_ns:
            raise TimeoutError
        return (deadline_ns - now) / _NS_PER_S

    async def read(self, request: GateReadRequest, *, deadline_ns: int) -> GateOutcome:
        if type(deadline_ns) is not int or deadline_ns <= 0:
            raise VerbRefusedError("SBOX_DEADLINE_REFUSED")
        body = read_request_body(request)
        return await self._request(
            self._opener,
            body,
            deadline_ns,
            lambda answer: decode_read_answer(answer, request.request_id),
        )

    def bind_exchange_clock(self, observer: ObservedExchangeTime) -> None:
        """Bind the service's existing Binance clock without changing read authority."""
        if self._exchange_clock is not None or not isinstance(observer, ObservedExchangeTime):
            raise ValueError("SBOX_READ_CLOCK_BINDING_REFUSED")
        self._exchange_clock = observer

    async def read_observed(
        self,
        request: GateReadRequest,
        *,
        deadline_ns: int,
        observer: ObservedExchangeTime | None = None,
    ) -> ObservedGateRead:
        """Pair a real read with the observed Binance clock, before link retirement."""
        if type(deadline_ns) is not int or deadline_ns <= 0:
            raise VerbRefusedError("SBOX_DEADLINE_REFUSED")
        body = read_request_body(request)
        selected = observer if observer is not None else self._exchange_clock
        observed: OwnedExchangeObservation | None = None
        completed: GateOutcome | None = None

        def receive_point() -> None:
            nonlocal observed
            if selected is not None and request.venue is VenueId.BINANCE:
                try:
                    point = selected.observe()
                except ClockOffsetUnavailableError:
                    return
                if point.source is VenueId.BINANCE:
                    observed = point

        def decode_observed(answer: bytes) -> GateOutcome:
            nonlocal completed
            completed = decode_read_answer(answer, request.request_id)
            return completed

        try:
            outcome = await self._request(
                self._opener,
                body,
                deadline_ns,
                decode_observed,
                receive_point,
                wait_for_close=True,
            )
        except _ObservedCloseCancelledError as error:
            if completed is not None:
                raise ObservedReadCloseUnconfirmedError(
                    ObservedGateRead(request, completed, observed, deadline_ns)
                ) from error
            raise
        except asyncio.CancelledError:
            if completed is not None:
                raise ObservedReadCancelled(
                    ObservedGateRead(request, completed, observed, deadline_ns)
                ) from None
            raise
        return ObservedGateRead(request, outcome, observed, deadline_ns)

    async def write_status(
        self, client_id: str, tx2_boot_id: str, *, deadline_ns: int
    ) -> WriteStatusReceipt:
        """Read an original placement receipt on the same bounded pool as gate.read."""
        if type(deadline_ns) is not int or deadline_ns <= 0:
            raise VerbRefusedError("SBOX_DEADLINE_REFUSED")
        body = _write_status_body(client_id, tx2_boot_id)
        if self._status_opener is None:
            raise LinkFailureError(LinkPhase.CONNECT, "STATUS_UNAVAILABLE")
        return await self._request(
            self._status_opener,
            body,
            deadline_ns,
            lambda answer: _decode_write_status(answer, client_id),
        )

    async def write_status_scoped(
        self,
        scope: VenueScope,
        key: InstrumentKey,
        client_id: str,
        tx2_boot_id: str,
        *,
        deadline_ns: int,
    ) -> WriteStatusReceipt:
        """Read the original journal placement using its exact venue instrument key."""
        if type(deadline_ns) is not int or deadline_ns <= 0:
            raise VerbRefusedError("SBOX_DEADLINE_REFUSED")
        if type(scope) is not VenueScope or type(key) is not InstrumentKey:
            raise VerbRefusedError("SBOX_SCOPED_WRITE_STATUS_REQUEST_REFUSED")
        if scope.book is not RiskBook.LIVE or scope.segment is not key.segment:
            raise VerbRefusedError("SBOX_SCOPED_WRITE_STATUS_REQUEST_REFUSED")
        _write_status_body(client_id, tx2_boot_id)
        venue, segment, symbol = scope.venue_id.value, key.segment.value, key.symbol
        body = _outer(
            STATUS_VERB,
            {
                "client_id": client_id,
                "tx2_boot_id": tx2_boot_id,
                "venue": venue,
                "segment": segment,
                "symbol": symbol,
            },
        )
        if self._status_opener is None:
            raise LinkFailureError(LinkPhase.CONNECT, "STATUS_UNAVAILABLE")
        return await self._request(
            self._status_opener,
            body,
            deadline_ns,
            lambda answer: _decode_scoped_write_status(answer, client_id, venue, segment, symbol),
        )

    async def custody_inventory(self, request_id: str, *, deadline_ns: int) -> CustodyInventory:
        """Read public custody DATA on the original authenticated read pool and cap."""
        if type(deadline_ns) is not int or deadline_ns <= 0:
            raise VerbRefusedError("SBOX_DEADLINE_REFUSED")
        request = GateReadRequest(request_id, VenueId.BINANCE, "USD_M", CUSTODY_READ_ID, {})

        def received() -> None:
            self._remaining_s(deadline_ns)

        return await self._request(
            self._opener,
            read_request_body(request),
            deadline_ns,
            lambda answer: _decode_custody_inventory(answer, request_id),
            received,
            wait_for_close=True,
        )

    async def charter_digest(self, *, deadline_ns: int) -> CharterDigest:
        """Read the actual SafeBox charter head on the existing bounded read pool."""
        if type(deadline_ns) is not int or deadline_ns <= 0:
            raise VerbRefusedError("SBOX_DEADLINE_REFUSED")
        if self._charter_opener is None:
            raise LinkFailureError(LinkPhase.CONNECT, "CHARTER_UNAVAILABLE")
        return await self._request(
            self._charter_opener,
            _outer(CHARTER_VERB, {}),
            deadline_ns,
            _decode_charter_digest,
        )

    async def ceiling_view(self, *, deadline_ns: int) -> CeilingView:
        """Read the original ledger-hashed ceiling view on the existing bounded pool."""
        if type(deadline_ns) is not int or deadline_ns <= 0:
            raise VerbRefusedError("SBOX_DEADLINE_REFUSED")
        if self._ceilings_opener is None:
            raise LinkFailureError(LinkPhase.CONNECT, "CEILINGS_UNAVAILABLE")
        return await self._request(
            self._ceilings_opener,
            _outer(CEILINGS_VERB, {"view": True}),
            deadline_ns,
            _decode_ceiling_view,
        )

    async def _request[T](
        self,
        opener: LinkOpener,
        body: bytes,
        deadline_ns: int,
        decode_answer: Callable[[bytes], T],
        on_receive: Callable[[], None] | None = None,
        *,
        wait_for_close: bool = False,
    ) -> T:
        try:
            async with asyncio.timeout(self._remaining_s(deadline_ns)):
                await self._slots.acquire()
        except TimeoutError:
            raise LinkFailureError(LinkPhase.CONNECT, "DEADLINE") from None
        self._open += 1
        try:
            return await self._exchange(
                opener, body, deadline_ns, decode_answer, on_receive, wait_for_close=wait_for_close
            )
        finally:
            self._open -= 1
            self._slots.release()

    async def _exchange[T](
        self,
        opener: LinkOpener,
        body: bytes,
        deadline_ns: int,
        decode_answer: Callable[[bytes], T],
        on_receive: Callable[[], None] | None = None,
        *,
        wait_for_close: bool = False,
    ) -> T:
        phase = LinkPhase.CONNECT
        reason = "IO"
        link: FrameLink | None = None
        try:
            async with asyncio.timeout(self._remaining_s(deadline_ns)):
                link = await opener.open(deadline_ns=deadline_ns)
                phase = LinkPhase.WRITE
                await link.send(body)
                phase = LinkPhase.READ
                answer = await link.receive()
                if on_receive is not None:
                    on_receive()
            return decode_answer(answer)
        except VerbRefusedError:
            reason = "PROTOCOL"
        except TimeoutError:
            reason = "DEADLINE"
        except (OSError, EOFError, asyncio.IncompleteReadError):
            reason = "IO"
        finally:
            if link is not None:
                if wait_for_close:
                    await _close_observed_link(link)
                else:
                    await link.close()
        raise LinkFailureError(phase, reason)


class SboxConnectionLease:
    """One existing nonprotective connection resource, returned only after physical close."""

    def __init__(self, reader: SboxGateReader) -> None:
        self._reader, self._released = reader, False

    def release(self) -> None:
        if self._released:
            raise RuntimeError("SBOX_CONNECTION_RESOURCE_ALREADY_RETURNED")
        self._released = True
        self._reader._open -= 1  # noqa: SLF001 -- Lease and Reader share this exact original resource.
        self._reader._slots.release()  # noqa: SLF001 -- Return only this exact Reader resource.


async def _close_observed_link(link: FrameLink) -> None:
    """Retain the original close and pool slot through any observer cancellation."""
    task = asyncio.create_task(link.close())
    cancelled: asyncio.CancelledError | None = None
    while not task.done():
        try:
            await asyncio.shield(task)
        except asyncio.CancelledError as error:
            if task.cancelled():
                raise _ObservedCloseCancelledError("SBOX_READ_CLOSE_CANCELLED") from error
            cancelled = error
    if task.cancelled():
        raise _ObservedCloseCancelledError("SBOX_READ_CLOSE_CANCELLED")
    task.result()
    if cancelled is not None:
        raise cancelled


# ---------------------------------------------------------------------------------------------
# stream.attach
# ---------------------------------------------------------------------------------------------


class StreamItemKind(StrEnum):
    """The closed set of what sbox sends on a stream connection (relay.py)."""

    ATTACHED = "ATTACHED"
    PONG = "PONG"
    FRAME = "FRAME"
    GAP = "GAP"
    PING = "PING"
    SESSION = "SESSION"
    SCOPED = "SCOPED"


@dataclass(frozen=True, slots=True)
class StreamItem:
    kind: StreamItemKind
    seq: int | None = None
    text: str | None = None
    segment: ContractVenue | None = None
    state: str | None = None
    generation: int | None = None


def attach_body(venue: VenueId) -> bytes:
    """The only frame core sends on a stream connection: subscribe to, or ping, ``venue``."""
    if type(venue) is not VenueId:
        raise VerbRefusedError("SBOX_ATTACH_REFUSED")
    return _outer(STREAM_VERB, {"venue": venue.value})


def session_attach_body(venue: VenueId, segment: ContractVenue) -> bytes:
    """Request the original private-session state on the existing stream."""
    if (
        type(venue) is not VenueId
        or type(segment) is not ContractVenue
        or venue_of(segment) is not venue
    ):
        raise VerbRefusedError("SBOX_SESSION_SCOPE_REFUSED")
    return _outer(STREAM_VERB, {"venue": venue.value, "segment": segment.value})


def scoped_frames_body(venue: VenueId) -> bytes:
    if type(venue) is not VenueId:
        raise VerbRefusedError("SBOX_ATTACH_REFUSED")
    return _outer(STREAM_VERB, {"venue": venue.value, "scoped_frames": True})


def _seq(value: object) -> int | None:
    return value if type(value) is int and value > 0 else None


def _venue_named(value: object) -> VenueId | None:
    if type(value) is not str:
        return None
    try:
        return VenueId(value)
    except ValueError:
        return None


def decode_relay_item(body: bytes) -> tuple[VenueId | None, StreamItem]:  # noqa: C901, PLR0912 -- One closed relay grammar.
    """One item of a stream connection that carries any venues' subscriptions, with the venue
    it belongs to (None for sbox's connection-wide ping); anything else is refused."""
    payload = _payload_of(body, STREAM_VERB) if type(body) is bytes else None
    found: tuple[VenueId | None, StreamItem] | None = None
    if payload is not None:
        keys = frozenset(payload)
        if keys == {"attached"} and (venue := _venue_named(payload["attached"])) is not None:
            found = venue, StreamItem(StreamItemKind.ATTACHED)
        elif keys == {"scoped"} and (venue := _venue_named(payload["scoped"])) is not None:
            found = venue, StreamItem(StreamItemKind.SCOPED)
        elif keys == {"pong"} and (venue := _venue_named(payload["pong"])) is not None:
            found = venue, StreamItem(StreamItemKind.PONG)
        elif keys == {"ping"} and _seq(payload["ping"]) is not None:
            found = None, StreamItem(StreamItemKind.PING, seq=_seq(payload["ping"]))
        elif (
            keys == {"gap", "seq"}
            and (venue := _venue_named(payload["gap"])) is not None
            and _seq(payload["seq"]) is not None
        ):
            found = venue, StreamItem(StreamItemKind.GAP, seq=_seq(payload["seq"]))
        elif (
            keys == {"venue", "segment", "state", "generation", "seq"}
            and (venue := _venue_named(payload["venue"])) is not None
            and type(payload["segment"]) is str
            and type(payload["state"]) is str
            and payload["state"] in {"UNKNOWN", "LIVE", "DOWN"}
            and type(payload["generation"]) is int
            and payload["generation"] >= 0
            and (payload["state"] != "UNKNOWN" or payload["generation"] == 0)
            and (payload["state"] == "UNKNOWN" or payload["generation"] > 0)
            and _seq(payload["seq"]) is not None
        ):
            try:
                segment = ContractVenue(payload["segment"])
            except ValueError:
                raise VerbRefusedError("SBOX_SESSION_SCOPE_REFUSED") from None
            if venue_of(segment) is not venue:
                raise VerbRefusedError("SBOX_SESSION_SCOPE_REFUSED")
            found = (
                venue,
                StreamItem(
                    StreamItemKind.SESSION,
                    seq=_seq(payload["seq"]),
                    segment=segment,
                    state=payload["state"],
                    generation=payload["generation"],
                ),
            )
        elif (
            keys == {"frame", "seq", "venue", "segment", "generation"}
            and (venue := _venue_named(payload["venue"])) is not None
            and type(payload["frame"]) is str
            and type(payload["segment"]) is str
            and type(payload["generation"]) is int
            and payload["generation"] > 0
            and _seq(payload["seq"]) is not None
        ):
            try:
                segment = ContractVenue(payload["segment"])
            except ValueError:
                raise VerbRefusedError("SBOX_SESSION_SCOPE_REFUSED") from None
            if venue_of(segment) is not venue:
                raise VerbRefusedError("SBOX_SESSION_SCOPE_REFUSED")
            found = (
                venue,
                StreamItem(
                    StreamItemKind.FRAME,
                    seq=_seq(payload["seq"]),
                    text=payload["frame"],
                    segment=segment,
                    generation=payload["generation"],
                ),
            )
        elif (
            keys == {"frame", "seq", "venue"}
            and (venue := _venue_named(payload["venue"])) is not None
            and type(payload["frame"]) is str
            and _seq(payload["seq"]) is not None
        ):
            item = StreamItem(StreamItemKind.FRAME, seq=_seq(payload["seq"]), text=payload["frame"])
            found = venue, item
    if found is None:
        raise VerbRefusedError("SBOX_STREAM_ITEM_REFUSED")
    return found


def decode_stream_item(body: bytes, venue: VenueId) -> StreamItem:
    """One stream.attach answer of ``venue``'s subscription; anything else is refused."""
    owner, item = decode_relay_item(body)
    if owner is not None and owner is not venue:
        raise VerbRefusedError("SBOX_STREAM_ITEM_REFUSED")
    return item


# ---------------------------------------------------------------------------------------------
# Core's one stream connection (PC2-21)
# ---------------------------------------------------------------------------------------------

SUBSCRIBER_QUEUE_CAP: Final = 10_000
"""Items held for one consumer; beyond it what was held becomes one GAP (as the relay's queue)."""
RECONNECT_S: Final = (1.0, 2.0, 5.0, 10.0, 30.0)
OPEN_TIMEOUT_S: Final = 10.0
"""Opening the connection, and each venue's ATTACHED answer, must come within this."""
SILENCE_S_MAX: Final = 3_599


class LinkEnd(StrEnum):
    DISCONNECTED = "DISCONNECTED"
    SILENCE = "SILENCE"


@dataclass(frozen=True, slots=True)
class HubSignal:
    """The connection of a consumer's venue: ``opened`` (its ATTACHED answer arrived) or lost."""

    opened: bool
    end: LinkEnd | None = None


type HubItem = StreamItem | HubSignal | None
"""What a consumer receives: a FRAME or GAP of its venue, a connection signal, or None (a wake
the consumer asked for itself)."""


class HubSubscription:
    """One consumer of one venue's items on the hub's single connection."""

    def __init__(
        self, hub: "StreamHub", venue: VenueId | None, segment: ContractVenue | None = None
    ) -> None:
        self.venue = venue
        self.segment = segment
        self._hub = hub
        self._queue: asyncio.Queue[tuple[int, HubItem]] = asyncio.Queue()
        self._lifetime = object()
        self._revision = self._dequeued_revision = 0
        self._revision_guard = threading.RLock()
        self._guard_latest: StreamItem | None = None
        self._session_snapshot: tuple[int, str | None] | None = None
        self.closed = False

    def put(self, item: HubItem) -> None:
        """Queue ``item``; a backlog over the cap becomes one GAP (the last signal is kept)."""
        with self._revision_guard:
            invalidate = isinstance(item, HubSignal) or (
                isinstance(item, StreamItem) and item.kind is StreamItemKind.GAP
            )
            overflow = self._queue.qsize() >= SUBSCRIBER_QUEUE_CAP
            if (
                overflow
                or (isinstance(item, StreamItem) and item.kind is StreamItemKind.GAP)
                or (isinstance(item, HubSignal) and not item.opened)
            ):
                self._session_snapshot = None
            if invalidate:
                self._revision += 1
            if self.venue is None and (invalidate or overflow):
                self._guard_latest = None
            if overflow:
                self._revision += 1  # Overflow invalidates pending observations too.
                if self.venue is not None and self.segment is not None:
                    self._hub._request_session(self.venue, self.segment)  # noqa: SLF001 -- Same bounded subscription lifetime.
                last: HubSignal | None = None
                while not self._queue.empty():
                    _, dropped = self._queue.get_nowait()
                    if self.segment is None and isinstance(dropped, HubSignal):
                        last = dropped
                self._queue.put_nowait((self._revision, StreamItem(StreamItemKind.GAP)))
                if last is not None:
                    self._queue.put_nowait((self._revision, last))
                if self.segment is not None and isinstance(item, HubSignal) and item.opened:
                    item = None  # An overflow requires a new session snapshot after the GAP.
            self._queue.put_nowait((self._revision, item))
            if (
                self.venue is None
                and not overflow
                and isinstance(item, StreamItem)
                and item.kind is StreamItemKind.FRAME
            ):
                self._guard_latest = item

    def put_session(self, generation: int, state: str | None) -> None:
        """Deliver a fresh session observation once per subscription and gap epoch."""
        with self._revision_guard:
            snapshot = generation, state
            if self._session_snapshot == snapshot:
                return
            overflow = self._queue.qsize() >= SUBSCRIBER_QUEUE_CAP
            self.put(
                HubSignal(
                    opened=state == "LIVE",
                    end=None if state == "LIVE" else LinkEnd.DISCONNECTED,
                )
            )
            if not overflow:
                self._session_snapshot = snapshot

    def request_session(self) -> None:
        """Re-observe this subscription after its own stream became stale."""
        with self._revision_guard:
            if self.venue is not None and self.segment is not None:
                self._session_snapshot = None
                self._hub._request_session(self.venue, self.segment)  # noqa: SLF001 -- Same original session.

    def wake(self) -> None:
        with self._revision_guard:
            self._queue.put_nowait((self._revision, None))

    @property
    def lifetime(self) -> object:
        return self._lifetime

    @property
    def revision(self) -> int:
        with self._revision_guard:
            return self._revision

    @property
    def dequeued_revision(self) -> int:
        with self._revision_guard:
            return self._dequeued_revision

    async def get(self) -> HubItem:
        revision, item = await self._queue.get()
        with self._revision_guard:
            self._dequeued_revision = revision
        return item

    def close(self) -> None:
        with self._revision_guard:
            if self.closed:
                return
            self.closed = True
            self._guard_latest = None
        self._hub.unsubscribe(self)


class StreamHub:
    """Core's ONE stream connection: the stream.attach subscription of every venue a consumer
    asked for, each venue's FRAME and GAP items fanned out to that venue's consumers in order.

    Liveness is the connection's: every ``ping_s`` core sends stream.attach {venue} again for
    each attached venue (sbox answers PONG, which keeps its idle close away), and nothing at all
    from sbox (no frame, ping, pong or gap) for ``silence_s`` ends the connection. A lost
    connection is ``HubSignal(opened=False)`` to every consumer; after the next reconnect pause a
    new connection attaches every subscribed venue again, and each venue's ATTACHED answer is
    ``HubSignal(opened=True)`` to its consumers. ``start`` runs it in the current event loop; the
    service owns it and calls ``close`` at shutdown."""

    def __init__(
        self,
        opener: LinkOpener,
        clock: Clock,
        *,
        silence_s: float = 200,
        ping_s: float = 60,
        reconnect_s: tuple[float, ...] = RECONNECT_S,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    ) -> None:
        if not 0 < silence_s <= SILENCE_S_MAX or not 0 < ping_s < silence_s:
            raise ValueError("silence_s in (0, 3599] and 0 < ping_s < silence_s")
        if not reconnect_s or any(pause < 0 for pause in reconnect_s):
            raise ValueError("reconnect pauses are nonnegative")
        self._opener = opener
        self._clock = clock
        self._silence_s = float(silence_s)
        self._ping_s = float(ping_s)
        self._pauses = tuple(float(pause) for pause in reconnect_s)
        self._sleep = sleep
        self._subscribers: dict[VenueId | None, list[HubSubscription]] = {}
        self._guard_attached = False
        self._guard_publication_lock = threading.RLock()
        self._guard_latest: GuardFacts | None = None
        self._guard_latest_item: StreamItem | None = None
        self._guard_seq = 0
        self._guard_pending: float | None = None
        self._guard_supported: bool | None = None
        self._attached: set[VenueId] = set()
        self._session_requested: set[tuple[VenueId, ContractVenue]] = set()
        self._session_generations: dict[tuple[VenueId, ContractVenue], int] = {}
        self._session_states: dict[tuple[VenueId, ContractVenue], str | None] = {}
        self._scoped_requested: dict[VenueId, float] = {}
        self._scoped_attached: set[VenueId] = set()
        self._relay_seq: dict[VenueId, int] = {}
        self._session_supported = False
        self._pending: dict[VenueId, float] = {}
        self._wake = asyncio.Event()
        self._task: asyncio.Task[None] | None = None
        self._ended: asyncio.Future[LinkEnd] | None = None
        self._closed = False
        self._last_in = 0.0
        self.connections_opened = 0

    @property
    def closed(self) -> bool:
        return self._closed

    def subscribe(self, venue: VenueId) -> HubSubscription:
        """A consumer of ``venue``; it hears OPENED at once when the venue is already attached."""
        if type(venue) is not VenueId:
            raise VerbRefusedError("SBOX_ATTACH_REFUSED")
        subscription = HubSubscription(self, venue)
        self._subscribers.setdefault(venue, []).append(subscription)
        if venue in self._attached:
            subscription.put(HubSignal(opened=True))
        self._wake.set()
        return subscription

    def subscribe_session(self, venue: VenueId, segment: ContractVenue) -> HubSubscription:
        """Subscribe to one original session, without treating local attach as live."""
        session_attach_body(venue, segment)
        subscription = HubSubscription(self, venue, segment)
        self._subscribers.setdefault(venue, []).append(subscription)
        self._request_session(venue, segment)
        return subscription

    def _request_session(self, venue: VenueId, segment: ContractVenue) -> None:
        self._session_requested.discard((venue, segment))
        self._wake.set()

    def subscribe_guard(self) -> HubSubscription:
        """Subscribe to the SafeBox publication on this same multiplexed connection."""
        subscription = HubSubscription(self, None)
        self._subscribers.setdefault(None, []).append(subscription)
        if self._guard_attached:
            subscription.put(HubSignal(opened=True))
        elif self._guard_supported is False:
            subscription.put(HubSignal(opened=False, end=LinkEnd.DISCONNECTED))
        self._wake.set()
        return subscription

    def unsubscribe(self, subscription: HubSubscription) -> None:
        found = self._subscribers.get(subscription.venue, [])
        if subscription in found:
            found.remove(subscription)

    def start(self) -> None:
        """Run the connection in the current event loop (once; again only after it ended)."""
        if not self._closed and (self._task is None or self._task.done()):
            self._task = asyncio.get_running_loop().create_task(self.run())

    def close(self) -> None:
        self._closed = True
        self._wake.set()
        if self._ended is not None:
            self._finish(self._ended, LinkEnd.DISCONNECTED)

    async def reap(self) -> None:
        """Retire the one connection and its actual reader/heartbeat children."""
        self.close()
        if self._task is not None:
            try:
                await asyncio.shield(self._task)
            except asyncio.CancelledError:
                current = asyncio.current_task()
                if current is None or current.cancelling() or not self._task.cancelled():
                    raise

    @property
    def release_ready(self) -> bool:
        return self._closed and (
            self._task is None
            or (self._task.done() and (self._task.cancelled() or self._task.exception() is None))
        )

    def _wanted(self) -> list[VenueId]:
        return [venue for venue, found in self._subscribers.items() if venue is not None and found]

    def _signal(self, venue: VenueId | None, signal: HubSignal) -> None:
        for subscription in tuple(self._subscribers.get(venue, ())):
            if signal.opened and subscription.segment is not None:
                continue  # ATTACHED is only the local relay, not the private session.
            subscription.put(signal)

    async def run(self) -> None:  # noqa: C901, PLR0912, PLR0915 -- One multiplexed connection lifecycle.
        """Open, attach, relay; after a loss, pause and open again. Ends only at ``close``."""
        attempt = 0
        loop = asyncio.get_running_loop()
        while not self._closed:
            end = LinkEnd.DISCONNECTED
            tasks: list[asyncio.Task[None]] = []
            link: FrameLink | None = None
            ended: asyncio.Future[LinkEnd] = loop.create_future()
            self._ended = ended
            try:
                async with asyncio.timeout(OPEN_TIMEOUT_S):
                    link = await self._opener.open(
                        deadline_ns=self._clock.monotonic_ns() + int(OPEN_TIMEOUT_S * _NS_PER_S)
                    )
                if self.closed:
                    continue
                self.connections_opened += 1
                self._last_in = loop.time()
                self._guard_supported = getattr(link, "guard_facts_allowed", True) is True
                self._session_supported = getattr(link, "session_liveness_allowed", False) is True
                for venue in self._wanted():  # attach first: sbox answers ATTACHED to each
                    self._pending[venue] = loop.time() + OPEN_TIMEOUT_S
                    await link.send(attach_body(venue))
                if self._subscribers.get(None) and self._guard_supported:
                    self._guard_pending = loop.time() + OPEN_TIMEOUT_S
                    await link.send(_outer(GUARD_FACTS_VERB, {"subscribe": True}))
                elif self._subscribers.get(None):
                    self._signal(None, HubSignal(opened=False, end=LinkEnd.DISCONNECTED))
                tasks = [
                    loop.create_task(self._read(link, ended)),
                    loop.create_task(self._keep(link, ended)),
                ]
                end = await ended
            except (LinkFailureError, VerbRefusedError, OSError, EOFError, TimeoutError):
                end = LinkEnd.DISCONNECTED
            finally:
                self._invalidate_guard(end)
                for task in tasks:
                    task.cancel()
                if tasks:
                    await asyncio.gather(*tasks, return_exceptions=True)
                if link is not None:
                    with contextlib.suppress(OSError, LinkFailureError, VerbRefusedError):
                        await link.close()
                lost = set(self._attached) | set(self._pending)
                if self._attached:
                    attempt = 0
                self._attached.clear()
                self._pending.clear()
                self._session_requested.clear()
                self._session_generations.clear()
                self._session_states.clear()
                self._scoped_requested.clear()
                self._scoped_attached.clear()
                self._relay_seq.clear()
                self._session_supported = False
                guard_lost = self._guard_attached or self._guard_pending is not None
                self._guard_attached = False
                self._guard_seq = 0
                self._guard_pending = None
                self._guard_supported = None
                self._ended = None
            if self.closed:
                return
            if guard_lost:
                self._signal(None, HubSignal(opened=False, end=end))
            for venue in sorted(set(self._wanted()) | lost):
                self._signal(venue, HubSignal(opened=False, end=end))
            await self._sleep(self._pauses[min(attempt, len(self._pauses) - 1)])
            attempt += 1

    def _invalidate_guard(self, end: LinkEnd) -> None:
        with self._guard_publication_lock:
            self._guard_latest = None
            self._guard_latest_item = None
            if self._guard_attached or self._guard_pending is not None:
                self._signal(None, HubSignal(opened=False, end=end))

    @staticmethod
    def _finish(ended: asyncio.Future[LinkEnd], end: LinkEnd) -> None:
        if not ended.done():
            ended.set_result(end)

    async def _read(self, link: FrameLink, ended: asyncio.Future[LinkEnd]) -> None:
        """One task owns the receive side, so no timeout ever cuts a frame in half."""
        loop = asyncio.get_running_loop()
        try:
            while True:
                body = await link.receive()
                guard = _payload_of(body, GUARD_FACTS_VERB)
                self._last_in = loop.time()
                if guard is not None:
                    self._dispatch_guard(guard)
                else:
                    venue, got = decode_relay_item(body)
                    self._dispatch(venue, got)
        except asyncio.CancelledError:
            raise
        except BaseException:  # noqa: BLE001 - any failure ends this connection
            self._invalidate_guard(LinkEnd.DISCONNECTED)
            self._finish(ended, LinkEnd.DISCONNECTED)

    def _dispatch(self, venue: VenueId | None, item: StreamItem) -> None:  # noqa: C901, PLR0912, PLR0915 -- One ordered multiplexed stream.
        if item.kind in {StreamItemKind.PING, StreamItemKind.PONG}:
            return  # liveness only
        if venue is None:
            raise VerbRefusedError("SBOX_STREAM_ITEM_REFUSED")
        if item.kind is StreamItemKind.ATTACHED:
            if venue not in self._pending:
                raise VerbRefusedError("SBOX_STREAM_NOT_ASKED")
            del self._pending[venue]
            self._attached.add(venue)
            self._relay_seq[venue] = 0
            self._signal(venue, HubSignal(opened=True))
            self._wake.set()
            return
        if venue not in self._attached:
            raise VerbRefusedError("SBOX_STREAM_NOT_ATTACHED")
        if item.seq is not None:
            prior_seq = self._relay_seq.get(venue, 0)
            self._relay_seq[venue] = item.seq
            if venue in self._scoped_attached and item.seq != prior_seq + 1:
                for subscription in tuple(self._subscribers.get(venue, ())):
                    subscription.put(StreamItem(StreamItemKind.GAP, seq=item.seq))
                    if subscription.segment is not None:
                        self._session_states.pop((venue, subscription.segment), None)
                        self._request_session(venue, subscription.segment)
                return
        if item.kind is StreamItemKind.SCOPED:
            deadline = self._scoped_requested.get(venue)
            if (
                deadline is None
                or venue in self._scoped_attached
                or asyncio.get_running_loop().time() >= deadline
            ):
                raise VerbRefusedError("SBOX_SCOPED_NOT_ASKED")
            self._scoped_attached.add(venue)
            self._wake.set()
            return
        if item.kind is StreamItemKind.SESSION:
            if item.segment is None or item.generation is None:
                raise VerbRefusedError("SBOX_SESSION_SCOPE_REFUSED")
            scope = venue, item.segment
            prior = self._session_generations.get(scope, -1)
            if scope not in self._session_requested or item.generation < prior:
                raise VerbRefusedError("SBOX_SESSION_GENERATION_REFUSED")
            self._session_generations[scope] = item.generation
            self._session_states[scope] = item.state
            for subscription in tuple(self._subscribers.get(venue, ())):
                if subscription.segment is item.segment:
                    subscription.put_session(item.generation, item.state)
            return
        if item.kind is StreamItemKind.FRAME:
            frame_scope = (venue, item.segment) if item.segment is not None else None
            valid = (
                frame_scope is not None
                and venue in self._scoped_attached
                and self._session_states.get(frame_scope) == "LIVE"
                and self._session_generations.get(frame_scope) == item.generation
            )
            for subscription in tuple(self._subscribers.get(venue, ())):
                if subscription.segment is None:
                    subscription.put(StreamItem(StreamItemKind.FRAME, seq=item.seq, text=item.text))
                elif valid and subscription.segment is item.segment:
                    subscription.put(item)
                elif item.segment is None or subscription.segment is item.segment:
                    self._session_states.pop((venue, subscription.segment), None)
                    subscription.put(StreamItem(StreamItemKind.GAP, seq=item.seq))
                    self._request_session(venue, subscription.segment)
            return
        if item.kind is StreamItemKind.GAP:
            for subscription in tuple(self._subscribers.get(venue, ())):
                if subscription.segment is not None:
                    self._session_states.pop((venue, subscription.segment), None)
                    self._request_session(venue, subscription.segment)
        for subscription in tuple(self._subscribers.get(venue, ())):
            subscription.put(item)

    def _dispatch_guard(self, payload: dict[str, object]) -> None:
        if payload == {"subscribed": True} and type(payload["subscribed"]) is bool:
            if self._guard_pending is None:
                raise VerbRefusedError("SBOX_GUARD_NOT_ASKED")
            self._guard_pending = None
            self._guard_attached = True
            self._signal(None, HubSignal(opened=True))
            return
        if not self._guard_attached:
            raise VerbRefusedError("SBOX_GUARD_NOT_ATTACHED")
        if payload == {"pong": True} and type(payload["pong"]) is bool:
            return
        if payload == {"gap": True} and type(payload["gap"]) is bool:
            item = StreamItem(StreamItemKind.GAP)
            facts = None
        elif set(payload) == {"facts", "sha256"} and type(payload["sha256"]) is str:
            raw = canonical_bytes(payload["facts"])
            if hashlib.sha256(raw).hexdigest() != payload["sha256"]:
                raise VerbRefusedError("SBOX_GUARD_HASH_REFUSED")
            try:
                facts = decode(GuardFacts, raw)
            except WireError:
                raise VerbRefusedError("SBOX_GUARD_FACTS_REFUSED") from None
            if facts.facts_seq <= self._guard_seq:
                raise VerbRefusedError("SBOX_GUARD_SEQUENCE_REFUSED")
            self._guard_seq = facts.facts_seq
            item = StreamItem(StreamItemKind.FRAME, text=canonical_bytes(payload).decode("ascii"))
        else:
            raise VerbRefusedError("SBOX_GUARD_FACTS_REFUSED")
        with self._guard_publication_lock:
            self._guard_latest = facts
            self._guard_latest_item = item if facts is not None else None
            for subscription in tuple(self._subscribers.get(None, ())):
                subscription.put(item)

    async def _keep(self, link: FrameLink, ended: asyncio.Future[LinkEnd]) -> None:  # noqa: C901, PLR0912 -- One connection and its scoped subscriptions.
        """Attach every wanted venue and ping each attached one every ``ping_s``; silence for
        ``silence_s``, or an ATTACHED answer later than ``OPEN_TIMEOUT_S``, ends the connection."""
        loop = asyncio.get_running_loop()
        next_ping = loop.time() + self._ping_s
        try:
            while True:
                self._wake.clear()
                now = loop.time()
                if now - self._last_in >= self._silence_s:
                    self._invalidate_guard(LinkEnd.SILENCE)
                    self._finish(ended, LinkEnd.SILENCE)
                    return
                if (
                    any(now >= deadline for deadline in self._pending.values())
                    or any(
                        now >= deadline
                        for venue, deadline in self._scoped_requested.items()
                        if venue not in self._scoped_attached
                    )
                    or (self._guard_pending is not None and now >= self._guard_pending)
                ):
                    self._invalidate_guard(LinkEnd.DISCONNECTED)
                    self._finish(ended, LinkEnd.DISCONNECTED)
                    return
                if (
                    self._subscribers.get(None)
                    and self._guard_supported is True
                    and not self._guard_attached
                    and self._guard_pending is None
                ):
                    self._guard_pending = now + OPEN_TIMEOUT_S
                    await link.send(_outer(GUARD_FACTS_VERB, {"subscribe": True}))
                for venue in self._wanted():
                    if venue not in self._attached and venue not in self._pending:
                        self._pending[venue] = now + OPEN_TIMEOUT_S
                        await link.send(attach_body(venue))
                    if venue in self._attached and self._session_supported:
                        if (
                            any(s.segment is not None for s in self._subscribers.get(venue, ()))
                            and venue not in self._scoped_requested
                        ):
                            self._scoped_requested[venue] = now + OPEN_TIMEOUT_S
                            async with asyncio.timeout_at(self._scoped_requested[venue]):
                                await link.send(scoped_frames_body(venue))
                        if venue not in self._scoped_attached:
                            continue
                        for subscription in tuple(self._subscribers.get(venue, ())):
                            segment = subscription.segment
                            if (
                                segment is not None
                                and (venue, segment) not in self._session_requested
                            ):
                                self._session_requested.add((venue, segment))
                                await link.send(session_attach_body(venue, segment))
                if now >= next_ping:
                    for venue in sorted(self._attached):
                        await link.send(attach_body(venue))
                    if self._guard_attached:
                        await link.send(_outer(GUARD_FACTS_VERB, {"subscribe": True}))
                    next_ping = now + self._ping_s
                pending: tuple[float, ...] = (
                    () if self._guard_pending is None else (self._guard_pending,)
                )
                pending += tuple(
                    deadline
                    for venue, deadline in self._scoped_requested.items()
                    if venue not in self._scoped_attached
                )
                wait = min(
                    next_ping, self._last_in + self._silence_s, *self._pending.values(), *pending
                )
                with contextlib.suppress(TimeoutError):
                    async with asyncio.timeout_at(wait):
                        await self._wake.wait()
        except asyncio.CancelledError:
            raise
        except BaseException:  # noqa: BLE001 - any failure ends this connection
            self._invalidate_guard(LinkEnd.DISCONNECTED)
            self._finish(ended, LinkEnd.DISCONNECTED)
