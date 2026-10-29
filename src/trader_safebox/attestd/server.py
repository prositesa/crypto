"""SI6A peer/admission server component; actual execution and attestation are trusted ports.

This is attestd.sock, not sbox's attest.sock. Its body uses the existing CallRun 512KiB bound.
The listener must be bound by trusted composition. That composition must supply a finite
whole-frame timeout: no sbox timeout, call deadline, episode or role mapping is guessed here.
No CLI, account file, release verification, charter or authority ledger is implemented here.
"""

import asyncio
import hashlib
import math
import re
import socket
import struct
from typing import Protocol, cast

from trader_safebox import wire
from trader_safebox.attestd.call_fault_execution import ObservedToolFault
from trader_safebox.attestd.protocol import (
    MAX_CALL_BYTES,
    BoundCall,
    CallRun,
    ProtocolError,
    bind_call,
    decode_call,
)
from trader_safebox.attestd.slots import SlotPool, SlotRefusedError
from trader_safebox.attestd.spawn_profile import LaunchProfile, ProfileError, ProfileTable

_LENGTH_BYTES = 4
_CREDENTIALS = struct.Struct("3i")
_HASH = re.compile(r"[0-9a-f]{64}")


class ServiceRefusedError(ValueError):
    """A constant local refusal; never includes a prompt, backend exception or credential."""


class ExecutionPort(Protocol):
    """Future SAFE_BOX/IMAGE backend owns charter, actual pipe bytes and execution limits.

    An implementation must cancel its operation when this await is cancelled. A test double
    demonstrates coordination only; returning a frame is not proof of an actual CLI call.
    """

    async def execute(self, call: BoundCall) -> wire.AttestFrame | ObservedToolFault: ...


class AttestationPort(Protocol):
    """Return exactly True only after the actual trusted receiver acknowledges these fields."""

    async def submit(self, frame: wire.AttestFrame) -> bool: ...


class _PeerSocket(Protocol):
    @property
    def family(self) -> int: ...

    def getsockopt(self, level: int, option: int, size: int) -> bytes: ...


def _seconds(milliseconds: int | None) -> float:
    if type(milliseconds) is not int or milliseconds <= 0:
        raise ServiceRefusedError("whole-frame timeout is not configured")
    try:
        seconds = milliseconds / 1000
    except OverflowError:
        raise ServiceRefusedError("invalid whole-frame timeout") from None
    if not math.isfinite(seconds):
        raise ServiceRefusedError("invalid whole-frame timeout")
    return seconds


def peer_uid(writer: asyncio.StreamWriter) -> int:
    """Use Linux kernel credentials of this AF_UNIX connection, never a JSON field."""
    option = getattr(socket, "SO_PEERCRED", None)
    raw_socket = writer.get_extra_info("socket")
    if type(option) is not int or raw_socket is None:
        raise ServiceRefusedError("peer credentials unavailable")
    peer = cast("_PeerSocket", raw_socket)
    if peer.family != socket.AF_UNIX:
        raise ServiceRefusedError("local socket required")
    try:
        credentials = peer.getsockopt(socket.SOL_SOCKET, option, _CREDENTIALS.size)
        pid, uid, gid = _CREDENTIALS.unpack(credentials)
    except (OSError, struct.error):
        raise ServiceRefusedError("invalid peer credentials") from None
    if pid <= 0 or uid < 0 or gid < 0:
        raise ServiceRefusedError("invalid peer credentials")
    return int(uid)


async def read_call(reader: asyncio.StreamReader, *, frame_timeout_ms: int) -> CallRun:
    """One timeout covers prefix AND body, so another byte never renews the allowance."""
    async with asyncio.timeout(_seconds(frame_timeout_ms)):
        header = await reader.readexactly(_LENGTH_BYTES)
        length = int.from_bytes(header, "big")
        if not 0 < length <= MAX_CALL_BYTES:
            raise ProtocolError("invalid call frame size")
        body = await reader.readexactly(length)
        return decode_call(body)


def _checked_frame(call: BoundCall, value: wire.AttestFrame) -> wire.AttestFrame:
    if type(value) is not wire.AttestFrame:
        raise ServiceRefusedError("invalid backend result")
    if not call.request.attested:
        # P78-2 R1: a FORECASTER/ADVISOR/PROBE/STATUS/VERSION run never reaches attest.sock.
        raise ServiceRefusedError("a non-attested call kind has no attest frame")
    frame = wire.decode(wire.AttestFrame, wire.encode(value))
    request = call.request
    if (
        frame.provider_id,
        frame.call_id,
        frame.episode_id,
        frame.call_kind,
        frame.role,
        frame.model,
        frame.cli_version,
    ) != (
        call.profile.provider,
        request.call_id,
        request.episode_id,
        request.kind,
        request.role,
        request.model,
        call.profile.version,
    ):
        raise ServiceRefusedError("backend result is not bound to this call")
    digests = (
        frame.charter_core_sha256,
        frame.system_sha256,
        frame.prompt_sha256,
        frame.answer_sha256,
    )
    if any(_HASH.fullmatch(digest) is None for digest in digests):
        raise ServiceRefusedError("invalid backend digest")
    if hashlib.sha256(frame.answer_bytes.encode("utf-8")).hexdigest() != frame.answer_sha256:
        raise ServiceRefusedError("answer bytes differ from their digest")
    if frame.t_end_ns < frame.t_start_ns:
        raise ServiceRefusedError("invalid backend interval")
    return frame


def _frame_payload(frame: wire.AttestFrame) -> bytes:
    payload = wire.encode(frame)
    if len(payload) > MAX_CALL_BYTES:
        raise ServiceRefusedError("backend frame exceeds transport bound")
    return payload


class AttestServer:
    """One-frame connections with an explicitly shared authoritative lease pool.

    Unknown profile pins and missing trusted dependencies refuse. This component does not
    turn an injected fake backend/receiver into a verified service or an authority.
    """

    def __init__(
        self,
        profiles: ProfileTable,
        slots: SlotPool,
        *,
        execution: ExecutionPort | None = None,
        attestation: AttestationPort | None = None,
        frame_timeout_ms: int | None = None,
    ) -> None:
        if type(profiles) is not ProfileTable or type(slots) is not SlotPool:
            raise ServiceRefusedError("invalid admission domain")
        if not slots.matches(profiles):
            raise ServiceRefusedError("pool and profiles differ")
        if frame_timeout_ms is not None:
            _seconds(frame_timeout_ms)
        self._profiles = profiles
        self._slots = slots
        self._execution = execution
        self._attestation = attestation
        self._frame_timeout_ms = frame_timeout_ms

    def _ready(self) -> int:
        if self._execution is None or self._attestation is None:
            raise ServiceRefusedError("trusted backend unavailable")
        _seconds(self._frame_timeout_ms)
        return cast("int", self._frame_timeout_ms)

    async def start(self, listener: socket.socket) -> asyncio.AbstractServer:
        """Use an already-bound trusted listener; create no path, chmod or release state."""
        self._ready()
        if (
            listener.family != socket.AF_UNIX
            or listener.getsockopt(socket.SOL_SOCKET, socket.SO_TYPE) != socket.SOCK_STREAM
            or listener.getsockopt(socket.SOL_SOCKET, socket.SO_ACCEPTCONN) != 1
        ):
            raise ServiceRefusedError("bound local stream listener required")
        return await asyncio.start_unix_server(self.handle_connection, sock=listener)

    async def _produce(self, call: BoundCall) -> bytes:
        self._ready()
        execution, attestation = self._execution, self._attestation
        if execution is None or attestation is None:
            raise ServiceRefusedError("trusted backend unavailable")
        try:
            value = await execution.execute(call)
            if isinstance(value, ObservedToolFault):
                if type(value) is not ObservedToolFault:
                    raise ServiceRefusedError("invalid observed result type")
                return value.payload_for(call)
            frame = _checked_frame(call, value)
            payload = _frame_payload(frame)
            acknowledged = await attestation.submit(frame)
        except (OSError, RuntimeError, ValueError, TypeError):
            raise ServiceRefusedError("trusted backend refused") from None
        if acknowledged is not True or wire.encode(frame) != payload:
            raise ServiceRefusedError("attestation not acknowledged for these bytes")
        return payload

    async def _admitted_connection(
        self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter, profile: LaunchProfile
    ) -> None:
        """Internal path after kernel authentication; unit fixtures use synthetic profiles."""
        timeout_ms = self._ready()
        lease = self._slots.acquire(profile.provider)
        try:
            request = await read_call(reader, frame_timeout_ms=timeout_ms)
            call = bind_call(request, peer_uid=profile.runner_uid, profiles=self._profiles)
            if call.profile is not profile:
                raise ServiceRefusedError("profile changed during admission")
            work = asyncio.create_task(self._produce(call))
            disconnect = asyncio.create_task(reader.read(1))
            try:
                done, _ = await asyncio.wait(
                    (work, disconnect), return_when=asyncio.FIRST_COMPLETED
                )
                if disconnect in done:
                    raise ServiceRefusedError("peer closed or sent another frame")
                payload = work.result()
                writer.write(len(payload).to_bytes(_LENGTH_BYTES, "big") + payload)
                async with asyncio.timeout(_seconds(timeout_ms)):
                    await writer.drain()
            finally:
                work.cancel()
                disconnect.cancel()
                await asyncio.gather(work, disconnect, return_exceptions=True)
        finally:
            self._slots.release(lease)

    async def _close_writer(self, writer: asyncio.StreamWriter) -> None:
        """Bound flush/close with the trusted timeout; abort on refusal, timeout or cancellation."""
        closed = False
        try:
            writer.close()
            if self._frame_timeout_ms is None:
                return
            async with asyncio.timeout(_seconds(self._frame_timeout_ms)):
                await writer.wait_closed()
            closed = True
        except OSError:
            return
        finally:
            if not closed:
                writer.transport.abort()

    async def handle_connection(
        self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter
    ) -> None:
        """Only this listener callback authenticates a network peer; refusal sends no body."""
        try:
            self._ready()
            profile = self._profiles.for_peer(peer_uid(writer))
            await self._admitted_connection(reader, writer, profile)
        except (
            ServiceRefusedError,
            ProtocolError,
            ProfileError,
            SlotRefusedError,
            wire.WireError,
            asyncio.IncompleteReadError,
            ConnectionError,
            TimeoutError,
        ):
            return
        finally:
            await self._close_writer(writer)
