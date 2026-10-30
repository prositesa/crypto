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
"""

import asyncio
import re
from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum
from types import MappingProxyType
from typing import Final, Protocol

from trader_domain.canonical_json import CanonicalJsonError, canonical_bytes, loads_strict
from trader_domain.clock import Clock
from trader_domain.guard_wire import GateOutcome, WireError, decode
from trader_domain.venues import VenueId

READ_VERB: Final = "gate.read"
STREAM_VERB: Final = "stream.attach"
FRAME_CAP_BYTES: Final = 65_536
"""sbox.sock's frame cap (peers.toml max_frame_bytes; conn.py REPLY_CAP_BYTES)."""
MAX_PARAMS: Final = 32
"""verbs.py MAX_PARAMS: a gate.read carries at most 32 parameters."""
_VERSION: Final = 1
_PREFIX_BYTES: Final = 4
_REQUEST_ID: Final = re.compile(r"[A-Za-z0-9_.:-]{1,64}", re.ASCII)
_READ_ID: Final = re.compile(r"[A-Z][A-Z0-9]*(?:-[A-Z0-9]+){1,7}", re.ASCII)
_SEGMENT: Final = re.compile(r"[A-Z][A-Z0-9_]{0,31}", re.ASCII)
_PARAM_NAME: Final = re.compile(r"[A-Za-z][A-Za-z0-9]{0,63}", re.ASCII)
_PARAM_VALUE: Final = re.compile(r"[A-Za-z0-9_.:-]{1,128}", re.ASCII)
_NS_PER_S: Final = 1_000_000_000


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


class SboxGateReader:
    """gate.read on a fresh authenticated connection per read, bounded by the caller deadline."""

    def __init__(self, opener: LinkOpener, clock: Clock) -> None:
        self._opener = opener
        self._clock = clock

    def _remaining_s(self, deadline_ns: int) -> float:
        now = self._clock.monotonic_ns()
        if type(now) is not int or now >= deadline_ns:
            raise TimeoutError
        return (deadline_ns - now) / _NS_PER_S

    async def read(self, request: GateReadRequest, *, deadline_ns: int) -> GateOutcome:
        if type(deadline_ns) is not int or deadline_ns <= 0:
            raise VerbRefusedError("SBOX_DEADLINE_REFUSED")
        body = read_request_body(request)
        phase = LinkPhase.CONNECT
        reason = "IO"
        link: FrameLink | None = None
        try:
            async with asyncio.timeout(self._remaining_s(deadline_ns)):
                link = await self._opener.open(deadline_ns=deadline_ns)
                phase = LinkPhase.WRITE
                await link.send(body)
                phase = LinkPhase.READ
                answer = await link.receive()
            return decode_read_answer(answer, request.request_id)
        except VerbRefusedError:
            reason = "PROTOCOL"
        except TimeoutError:
            reason = "DEADLINE"
        except (OSError, EOFError, asyncio.IncompleteReadError):
            reason = "IO"
        finally:
            if link is not None:
                await link.close()
        raise LinkFailureError(phase, reason)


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


@dataclass(frozen=True, slots=True)
class StreamItem:
    kind: StreamItemKind
    seq: int | None = None
    text: str | None = None


def attach_body(venue: VenueId) -> bytes:
    """The only frame core sends on a stream connection: subscribe to, or ping, ``venue``."""
    if type(venue) is not VenueId:
        raise VerbRefusedError("SBOX_ATTACH_REFUSED")
    return _outer(STREAM_VERB, {"venue": venue.value})


def _seq(value: object) -> int | None:
    return value if type(value) is int and value > 0 else None


def decode_stream_item(body: bytes, venue: VenueId) -> StreamItem:
    """One stream.attach answer of ``venue``'s subscription; anything else is refused."""
    payload = _payload_of(body, STREAM_VERB) if type(body) is bytes else None
    item: StreamItem | None = None
    if payload is not None:
        keys = frozenset(payload)
        name = venue.value
        if keys == {"attached"} and payload["attached"] == name:
            item = StreamItem(StreamItemKind.ATTACHED)
        elif keys == {"pong"} and payload["pong"] == name:
            item = StreamItem(StreamItemKind.PONG)
        elif keys == {"ping"} and _seq(payload["ping"]) is not None:
            item = StreamItem(StreamItemKind.PING, seq=_seq(payload["ping"]))
        elif keys == {"gap", "seq"} and payload["gap"] == name and _seq(payload["seq"]):
            item = StreamItem(StreamItemKind.GAP, seq=_seq(payload["seq"]))
        elif (
            keys == {"frame", "seq", "venue"}
            and payload["venue"] == name
            and type(payload["frame"]) is str
            and _seq(payload["seq"]) is not None
        ):
            item = StreamItem(StreamItemKind.FRAME, seq=_seq(payload["seq"]), text=payload["frame"])
    if item is None:
        raise VerbRefusedError("SBOX_STREAM_ITEM_REFUSED")
    return item
