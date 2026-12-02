"""Core keyless gate.write client (P5 AMENDMENT 5 E7/E8; SI4.4 ABI engineering v1).

Only public L0 codecs cross the boundary. No signer, HTTP write, private session,
credential read, remote readiness assertion or fallback route lives here.
Profiles/pins must come from the image-owned producer, never the RPC body. Policy
records alone are not authentication: actual peer credentials are checked before bytes.
Actual SI5/P0 interoperability remains unqualified until the independent real producer.
"""

import asyncio
import re
import socket
import struct
import sys
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from dataclasses import dataclass
from enum import StrEnum
from typing import Protocol

from trader.adapters.base.face_context import BeforeSend, OutcomeObserver
from trader.adapters.base.license import SoftwareAdmission, SoftwareLockRefusedError
from trader_domain.canonical_json import CanonicalJsonError, canonical_bytes, loads_strict
from trader_domain.clock import Clock
from trader_domain.guard_wire import GateOutcome, WireError, WriteRequest, decode, encode

_SOCKET_PATH = "/run/trader-sbox/sbox.sock"
_REQUEST_CAP = 64 * 1024
_CLIENT_REPLY_CEILING = 64 * 1024  # initial client allocation guard, NOT SI5's endpoint cap
_FRAME_CEILING_MS = 1000
_ID = re.compile(r"[A-Za-z0-9_.:-]{1,128}")
_VERB = "gate.write"
_VERSION = 1
_SBOX_UID = 1010
_UCRED_BYTES = 12


class ClientRefusedError(RuntimeError):
    """A local precondition refused the RPC; this is not remote GateOutcome.REFUSED."""


class ProtocolRefusedError(ValueError):
    """Invalid local/untrusted wire data, with no payload echoed."""


class ChannelPhase(StrEnum):
    """Progress toward the gate, DISTINCT from the exchange phase inside GateOutcome."""

    CONNECT = "CONNECT"
    WRITE = "WRITE"
    READ = "READ"


class ChannelFailureError(RuntimeError):
    def __init__(self, phase: ChannelPhase, reason: str) -> None:
        self.phase = phase
        self.reason = reason
        super().__init__("SBOX_CHANNEL_" + phase.value + "_" + reason)

    @property
    def may_have_reached_gate(self) -> bool:
        """After RPC transmission, reconcile by id; never infer an exchange outcome or retry."""
        return self.phase is not ChannelPhase.CONNECT


class PeerMode(StrEnum):
    UID = "uid"
    KEY = "key"
    TLS = "tls"


@dataclass(frozen=True, slots=True)
class ImagePeerPin:
    """Composition-owned expected identity DATA; kernel verification is still mandatory."""

    mode: PeerMode
    uid: int

    def __post_init__(self) -> None:
        if type(self.mode) is not PeerMode or type(self.uid) is not int or self.uid != _SBOX_UID:
            raise ClientRefusedError("SBOX_PIN_REFUSED")


@dataclass(frozen=True, slots=True)
class ChannelLimits:
    """Required producer limits; frame ceiling is normative, reply ceiling is client-only."""

    connect_timeout_ms: int
    frame_timeout_ms: int
    reply_cap_bytes: int

    def __post_init__(self) -> None:
        if any(
            type(value) is not int or value <= 0
            for value in (self.connect_timeout_ms, self.frame_timeout_ms, self.reply_cap_bytes)
        ):
            raise ClientRefusedError("SBOX_LIMITS_REFUSED")
        if (
            self.frame_timeout_ms > _FRAME_CEILING_MS
            or self.reply_cap_bytes > _CLIENT_REPLY_CEILING
        ):
            raise ClientRefusedError("SBOX_LIMITS_REFUSED")


@dataclass(frozen=True, slots=True)
class ChannelProfile:
    """Actual image-owned profile source required; this record never proves its own provenance."""

    peer_pin: ImagePeerPin | None
    limits: ChannelLimits | None


class ChannelProfileSource(Protocol):
    async def channel_profile(self, *, deadline_ns: int) -> ChannelProfile | None:
        """Actual pinned profile, or None; caller labels/body claims are not this producer."""
        ...


def _outer(payload: object) -> bytes:
    return canonical_bytes({"v": _VERSION, "verb": _VERB, "payload": payload})


def request_frame(request: WriteRequest) -> tuple[bytes, str]:
    """Capture fresh native codec bytes, including mutable mappings, before any I/O."""
    data: bytes | None = None
    captured: WriteRequest | None = None
    if type(request) is WriteRequest:
        try:
            encoded = encode(request)
            captured = decode(WriteRequest, encoded)
            data = _outer(loads_strict(encoded))
        except (WireError, CanonicalJsonError, ValueError, TypeError, AttributeError):
            data = None
    if data is None or captured is None or _ID.fullmatch(captured.request_id) is None:
        raise ProtocolRefusedError("SBOX_REQUEST_REFUSED")
    if len(data) > _REQUEST_CAP:
        raise ProtocolRefusedError("SBOX_REQUEST_OVERSIZE")
    return data, captured.request_id


def decode_reply(data: bytes, request_id: str) -> GateOutcome:
    """DATA decode only; caller must separately establish actual channel authentication."""
    result: GateOutcome | None = None
    try:
        outer = loads_strict(data)
        if (
            type(outer) is dict
            and set(outer) == {"v", "verb", "payload"}
            and type(outer["v"]) is int
            and outer["v"] == _VERSION
            and outer["verb"] == _VERB
            and type(outer["payload"]) is dict
            and canonical_bytes(outer) == data
        ):
            result = decode(GateOutcome, canonical_bytes(outer["payload"]))
    except (WireError, CanonicalJsonError, ValueError, TypeError, AttributeError):
        result = None
    if result is None or result.request_id != request_id:
        raise ProtocolRefusedError("SBOX_REPLY_REFUSED")
    return result


class SignedVenueClient:
    """One bounded authenticated local RPC; signing stays exclusively with the SafeBox."""

    def __init__(
        self,
        clock: Clock,
        *,
        profile_source: ChannelProfileSource | None,
        live_lock: SoftwareAdmission | None,
        on_retirement_failure: Callable[[BaseException], None] | None = None,
    ) -> None:
        self._clock = clock
        self._profile_source = profile_source
        self._live_lock = live_lock
        self._last_mono = -1
        self._on_retirement_failure = on_retirement_failure
        self._retirement_failure: BaseException | None = None
        self._retirement_writers: list[asyncio.StreamWriter] = []
        self._loop: asyncio.AbstractEventLoop | None = None
        self._operations: dict[asyncio.Future[None], asyncio.Task[object]] = {}
        self._retirements: set[asyncio.Task[None]] = set()
        self._closing: asyncio.Task[None] | None = None
        self._closed = False

    def _same_loop(self) -> asyncio.AbstractEventLoop:
        loop = asyncio.get_running_loop()
        if self._loop is None:
            self._loop = loop
        elif self._loop is not loop:
            raise ClientRefusedError("SBOX_CLIENT_LOOP_CHANGED")
        return loop

    @asynccontextmanager
    async def _operation(self) -> AsyncIterator[None]:
        loop = self._same_loop()
        if self._closed:
            raise ClientRefusedError("SBOX_CLIENT_CLOSED")
        task = asyncio.current_task()
        if task is None:
            raise ClientRefusedError("SBOX_CLIENT_OPERATION_REQUIRED")
        completion: asyncio.Future[None] = loop.create_future()
        self._operations[completion] = task
        try:
            yield
        finally:
            # This marks this call's own scope, not its caller's larger Task or
            # a physical close. Original socket retirement is owned separately.
            del self._operations[completion]
            completion.set_result(None)

    def _close_observed(self, task: asyncio.Task[None]) -> None:
        if not task.cancelled() and task.exception() is None:
            self._retirements.discard(task)

    async def _close_original(self, writer: asyncio.StreamWriter, limits: ChannelLimits) -> None:
        try:
            await self._close(writer, limits)
        except BaseException as failure:
            self._retain_retirement_failure(writer, failure)
            raise

    async def _retire_writer(self, writer: asyncio.StreamWriter, limits: ChannelLimits) -> None:
        task = asyncio.create_task(self._close_original(writer, limits))
        self._retirements.add(task)
        task.add_done_callback(self._close_observed)
        # Observer cancellation cannot cancel the original close or renew its cap.
        await asyncio.shield(task)

    async def _retire(self) -> None:
        if self._operations:
            # Internal call completions only: awaiting their callers' larger
            # Tasks here could deadlock a caller that closes after its RPC.
            await asyncio.gather(*(asyncio.shield(done) for done in tuple(self._operations)))
        if self._retirements:
            await asyncio.gather(
                *(asyncio.shield(task) for task in tuple(self._retirements)),
                return_exceptions=True,
            )
        if self._retirement_failure is not None:
            raise self._retirement_failure

    async def close(self) -> None:
        """Stop new RPCs and join the same original calls and socket retirements."""
        self._same_loop()
        self._closed = True
        if asyncio.current_task() in self._operations.values():
            raise ClientRefusedError("SBOX_CLIENT_CLOSE_FROM_ACTIVE_RPC")
        if self._closing is None:
            self._closing = asyncio.create_task(self._retire())
            self._closing.add_done_callback(self._close_observed)
        await asyncio.shield(self._closing)

    @property
    def release_ready(self) -> bool:
        """Client calls and their original closes drained; no trading authority."""
        closing = self._closing
        return (
            self._closed
            and not self._operations
            and not self._retirements
            and self._retirement_failure is None
            and closing is not None
            and closing.done()
            and not closing.cancelled()
            and closing.exception() is None
        )

    @property
    def retirement_failure(self) -> BaseException | None:
        """The original unconfirmed connection retirement, independent of its RPC result."""
        return self._retirement_failure

    def _retain_retirement_failure(
        self, writer: asyncio.StreamWriter, failure: BaseException
    ) -> None:
        # Keep the actual connection owned when retirement could not be established.
        self._retirement_writers.append(writer)
        previous = self._retirement_failure
        self._retirement_failure = (
            failure
            if previous is None
            else BaseExceptionGroup("SBOX_RETIREMENT_FAILURES", [previous, failure])
        )
        if self._on_retirement_failure is not None:
            try:
                self._on_retirement_failure(failure)
            except Exception as notification:  # noqa: BLE001 -- Retain failure of the actual halt owner too.
                self._retirement_failure = BaseExceptionGroup(
                    "SBOX_RETIREMENT_NOTIFICATION_FAILED",
                    [self._retirement_failure, notification],
                )

    def _remaining(self, deadline_ns: int) -> float:
        now = self._clock.monotonic_ns()
        if type(now) is not int or now < self._last_mono or now < 0:
            raise TimeoutError("SBOX_CLOCK_REFUSED")
        self._last_mono = now
        if now >= deadline_ns:
            raise TimeoutError("SBOX_DEADLINE")
        return (deadline_ns - now) / 1_000_000_000

    async def _profile(self, deadline_ns: int) -> tuple[ImagePeerPin, ChannelLimits]:
        if self._profile_source is None:
            raise ClientRefusedError("SBOX_PROFILE_PRODUCER_MISSING")
        profile: ChannelProfile | None = None
        try:
            profile = await self._profile_source.channel_profile(deadline_ns=deadline_ns)
        except Exception:  # noqa: BLE001 - no producer exception/payload crosses this boundary
            profile = None
        if type(profile) is not ChannelProfile:
            raise ClientRefusedError("SBOX_PROFILE_UNKNOWN")
        validated: tuple[ImagePeerPin, ChannelLimits] | None = None
        try:
            pin, limits = profile.peer_pin, profile.limits
            if type(pin) is ImagePeerPin and type(limits) is ChannelLimits:
                pin = ImagePeerPin(pin.mode, pin.uid)
                limits = ChannelLimits(
                    limits.connect_timeout_ms, limits.frame_timeout_ms, limits.reply_cap_bytes
                )
                if pin.mode is PeerMode.UID:
                    validated = pin, limits
        except (AttributeError, ClientRefusedError):
            validated = None
        if validated is None:
            raise ClientRefusedError("SBOX_PIN_OR_LIMITS_REFUSED")
        return validated

    async def write(
        self,
        request: WriteRequest,
        *,
        send_by_ns: int,
        deadline_ns: int,
        before_send: BeforeSend | None = None,
        on_outcome: OutcomeObserver | None = None,
    ) -> GateOutcome:
        """``send_by_ns`` ends every step up to and including the frame write; only the
        reply wait may last until ``deadline_ns``.

        The gate may sign up to its own timeout after it receives the frame (P5 AMENDMENT 5),
        so the caller's stored horizon covers that signing only while the frame left before
        its send cutoff (execution.dispatch.send_window). Nothing is retried here.
        """
        if self._retirement_failure is not None:
            raise ClientRefusedError("SBOX_RETIREMENT_UNCONFIRMED")
        if self._closed:
            raise ClientRefusedError("SBOX_CLIENT_CLOSED")
        if (
            type(deadline_ns) is not int
            or type(send_by_ns) is not int
            or send_by_ns <= 0
            or send_by_ns > deadline_ns
        ):
            raise ClientRefusedError("SBOX_DEADLINE_REFUSED")
        if sys.platform != "linux":
            raise ClientRefusedError("SBOX_PLATFORM_UNSUPPORTED")
        if self._live_lock is None:
            raise ClientRefusedError("SBOX_SOFTWARE_LOCK_MISSING")
        data, request_id = request_frame(request)
        try:
            remaining = self._remaining(send_by_ns)
        except TimeoutError:
            remaining = 0
        if remaining <= 0:
            raise ClientRefusedError("SBOX_DEADLINE_REFUSED")
        # Bound profile/phase producers too; they cannot manufacture a cached pass after timeout.
        async with self._operation():
            try:
                async with asyncio.timeout(remaining):
                    await self._admit(send_by_ns)
                    pin, limits = await self._profile(send_by_ns)
            except SoftwareLockRefusedError:
                reason = "SBOX_SOFTWARE_LOCK_CLOSED"
            except TimeoutError:
                reason = "SBOX_PRODUCER_DEADLINE"
            else:
                return await self._exchange(
                    data,
                    request_id,
                    pin,
                    limits,
                    deadline_ns,
                    send_by_ns=send_by_ns,
                    before_send=before_send,
                    on_outcome=on_outcome,
                )
        raise ClientRefusedError(reason)

    async def _admit(self, deadline_ns: int) -> None:
        admitted: object = False
        if self._live_lock is not None:
            try:
                admitted = await self._live_lock.require_open(deadline_ns=deadline_ns)
            except Exception:  # noqa: BLE001 - failed/malformed producer is closed without private detail
                admitted = False
        if admitted is not True:
            raise SoftwareLockRefusedError("SOFTWARE_LOCK_CLOSED")

    async def _exchange(  # noqa: PLR0913 -- One RPC and its original two internal hooks.
        self,
        data: bytes,
        request_id: str,
        pin: ImagePeerPin,
        limits: ChannelLimits,
        deadline_ns: int,
        *,
        send_by_ns: int,
        before_send: BeforeSend | None = None,
        on_outcome: OutcomeObserver | None = None,
    ) -> GateOutcome:
        async with self._operation():
            writer: asyncio.StreamWriter | None = None
            reason = "IO"
            try:
                async with asyncio.timeout(
                    min(limits.connect_timeout_ms / 1000, self._remaining(send_by_ns))
                ):
                    reader, writer = await asyncio.open_unix_connection(_SOCKET_PATH)
                self._check_peer(writer, pin)
                # Still before any request byte: a cutoff reached while connecting is NOT_SENT.
                self._remaining(send_by_ns)
                return await self._roundtrip(
                    reader,
                    writer,
                    data,
                    request_id,
                    limits,
                    deadline_ns,
                    send_by_ns=send_by_ns,
                    before_send=before_send,
                    on_outcome=on_outcome,
                )
            except TimeoutError:
                reason = "DEADLINE"
            except OSError:
                reason = "IO"
            finally:
                if writer is not None:
                    try:
                        await self._retire_writer(writer, limits)
                    except asyncio.CancelledError:
                        raise
                    except Exception:  # noqa: BLE001, S110 -- The original close task retains and reports its failure independently of the RPC result.
                        pass
        raise ChannelFailureError(ChannelPhase.CONNECT, reason)

    async def _roundtrip(  # noqa: PLR0913 -- The original frame lifecycle and its one permit.
        self,
        reader: asyncio.StreamReader,
        writer: asyncio.StreamWriter,
        data: bytes,
        request_id: str,
        limits: ChannelLimits,
        deadline_ns: int,
        *,
        send_by_ns: int,
        before_send: BeforeSend | None = None,
        on_outcome: OutcomeObserver | None = None,
    ) -> GateOutcome:
        """Framing only. The production caller must have checked the peer BEFORE this method.

        Its timeout belongs here, so after-write failure cannot become a producer refusal.
        Framing fixtures exercise this method without claiming channel authentication.
        The frame write ends at ``send_by_ns``; the reply wait at ``deadline_ns``.
        """
        phase = ChannelPhase.WRITE
        reason = "IO"
        try:
            async with asyncio.timeout(self._remaining(deadline_ns)):
                await self._send(writer, data, limits, send_by_ns, before_send=before_send)
                phase = ChannelPhase.READ
                reply = await self._receive(reader, limits, deadline_ns)
                self._remaining(deadline_ns)
                outcome = decode_reply(reply, request_id)
        except ProtocolRefusedError:
            reason = "PROTOCOL"
        except TimeoutError:
            reason = "DEADLINE"
        except (OSError, EOFError):
            reason = "IO"
        else:
            if on_outcome is not None:
                on_outcome(outcome)
            return outcome
        raise ChannelFailureError(phase, reason)

    @staticmethod
    def _check_peer(writer: asyncio.StreamWriter, pin: ImagePeerPin) -> None:
        peer_socket = writer.get_extra_info("socket")
        if peer_socket is None:
            raise ClientRefusedError("SBOX_PEER_UNOBSERVED")
        raw: object = peer_socket.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, _UCRED_BYTES)
        if type(raw) is not bytes or len(raw) != _UCRED_BYTES:
            raise ClientRefusedError("SBOX_PEER_UNOBSERVED")
        _pid, uid, _gid = struct.unpack("=iII", raw)
        if uid != pin.uid:
            raise ClientRefusedError("SBOX_PEER_REFUSED")

    async def _send(
        self,
        writer: asyncio.StreamWriter,
        data: bytes,
        limits: ChannelLimits,
        deadline_ns: int,
        *,
        before_send: BeforeSend | None = None,
    ) -> None:
        async with asyncio.timeout(
            min(limits.frame_timeout_ms / 1000, self._remaining(deadline_ns))
        ):
            # A different in-flight call may have failed retirement while this one connected.
            if self._retirement_failure is not None:
                raise ClientRefusedError("SBOX_RETIREMENT_UNCONFIRMED")
            if self._closed:
                raise ClientRefusedError("SBOX_CLIENT_CLOSED")
            if before_send is not None:
                try:
                    before_send.consume(data)
                except ClientRefusedError:
                    raise
                except Exception as error:
                    raise ClientRefusedError("SBOX_PRE_SEND_REFUSED") from error
                try:
                    self._remaining(deadline_ns)
                except TimeoutError:
                    raise ClientRefusedError("SBOX_DEADLINE_REFUSED") from None
            writer.write(struct.pack("!I", len(data)) + data)
            await writer.drain()

    async def _receive(
        self, reader: asyncio.StreamReader, limits: ChannelLimits, deadline_ns: int
    ) -> bytes:
        # The frame deadline starts with the first byte, not while the gate may be waiting upstream.
        first = await reader.readexactly(1)
        async with asyncio.timeout(
            min(limits.frame_timeout_ms / 1000, self._remaining(deadline_ns))
        ):
            header = first + await reader.readexactly(3)
            length = struct.unpack("!I", header)[0]
            if not 0 < length <= limits.reply_cap_bytes:
                raise ProtocolRefusedError("SBOX_REPLY_OVERSIZE")
            return await reader.readexactly(length)

    @staticmethod
    async def _close(writer: asyncio.StreamWriter, limits: ChannelLimits) -> None:
        writer.close()
        async with asyncio.timeout(limits.frame_timeout_ms / 1000):
            await writer.wait_closed()
