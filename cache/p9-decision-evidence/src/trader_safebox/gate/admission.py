"""PA-1 and PA-2 admission of a raw accepted socket before any request byte is read.

One pool belongs to one future listener. It owns each admitted socket until its
lease closes. This module creates no listener, transport, thread or readiness.
PA-1 ("uid") checks SO_PEERCRED; PA-2 ("key", si-design 4.4) sends a 32-byte nonce
and reads only the fixed-size signed hello (peerauth.py) within the frame deadline;
the connection is then bound to that peer id (the matrix row of that role). That
deadline is ONE absolute monotonic deadline for the nonce and the whole hello, set
before each recv (as conn.py reads a frame), never a timeout renewed per read: a
peer trickling its hello a byte at a time holds a handshake slot (server.py
HANDSHAKE_SLOTS) no longer than the frame deadline.
"""

from __future__ import annotations

import os
import select
import socket
import struct
import threading
from contextlib import contextmanager, suppress
from typing import TYPE_CHECKING, Self

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator
    from types import TracebackType

    from trader_safebox.vault.clock import Clock

from trader_safebox.gate.peerauth import (
    PEER_AUTH_MODES,
    PeerAuthError,
    PinTable,
    hello_size,
    new_nonce,
    verify_hello,
)
from trader_safebox.gate.peers import PeerPolicy, SocketPolicy, socket_policy

_CREDENTIALS = struct.Struct("3i")
_DESCRIPTOR = struct.Struct("i")
_NS_PER_MS = 1_000_000
_NS_PER_S = 1_000_000_000


_ROOT_IMPORT_DESCRIPTORS = 3


class AdmissionError(ValueError):
    """A constant local admission refusal; contains no payload or credential."""


class AcceptedConnection:
    """An owned quota lease minted only after this raw socket's kernel check."""

    def __init__(
        self,
        raw: socket.socket,
        owner: Admission,
        peer: PeerPolicy,
        pid: int,
        *,
        seal: object,
    ) -> None:
        if type(owner) is not Admission or not owner.matches_seal(seal):
            raise AdmissionError("connection was not admitted")
        self._raw = raw
        self._owner = owner
        self._peer = peer
        self._pid = pid
        self._closed = False
        self._tracks_frame = owner.policy.name == "attest.sock"
        self._state_lock = threading.Lock()
        self._shutdown = False
        self._frame: tuple[Clock, int] | None = None
        self._frame_last_ns = -1
        self._waker: Callable[[], None] | None = None

    def _begin_frame(self, clock: Clock, started_ns: int, deadline_ns: int) -> None:
        with self._state_lock:
            self._frame = (clock, deadline_ns)
            self._frame_last_ns = started_ns

    def _frame_progress(self, now_ns: int) -> None:
        with self._state_lock:
            self._frame_last_ns = now_ns

    def _frame_last(self) -> int:
        with self._state_lock:
            return self._frame_last_ns

    def _frame_timing(self) -> tuple[Clock, int] | None:
        with self._state_lock:
            return self._frame

    @property
    def stopped(self) -> bool:
        return self._shutdown

    @contextmanager
    def _wake_on_shutdown(self, wake: Callable[[], None]) -> Iterator[None]:
        with self._state_lock:
            if self._waker is not None:
                raise AdmissionError("lease wake already owned")
            self._waker = wake
            stopped = self._shutdown
        if stopped:
            wake()
        try:
            yield
        finally:
            with self._state_lock:
                if self._waker is wake:
                    self._waker = None

    def _mark_shutdown(self) -> None:
        with self._state_lock:
            self._shutdown = True
            wake = self._waker
        if wake is not None:
            wake()

    @property
    def uid(self) -> int:
        return self._peer.uid

    @property
    def role(self) -> str:
        """The matrix role of the kernel peer (DATA from the pinned matrix, never the body)."""
        return self._peer.role

    @property
    def pid(self) -> int:
        return self._pid

    @property
    def closed(self) -> bool:
        return self._closed

    @property
    def max_frame_bytes(self) -> int:
        return self._owner.policy.max_frame_bytes

    @property
    def frame_deadline_ms(self) -> int:
        return self._owner.policy.frame_deadline_ms

    @property
    def idle_close_s(self) -> int:
        return self._owner.policy.idle_close_s

    def require_verb(self, verb: str) -> None:
        """The verb is in the peer's matrix row, as a verb or a forward-only verb (4.4)."""
        self._owner.require_active(self)
        if verb not in self._peer.verbs and verb not in self._peer.forward_only:
            raise AdmissionError("verb unavailable to this kernel peer")

    def forwarding(self, verb: str) -> bool:
        """True when the peer may use ``verb`` only to forward one of his presses (core's halt
        and venue.stop, 4.4): its handler then requires the forwarded source verb."""
        return verb in self._peer.forward_only and verb not in self._peer.verbs

    def receive(self, count: int, timeout_s: float) -> bytes:
        self._owner.require_active(self)
        self._raw.settimeout(timeout_s)
        return self._raw.recv(count)

    def receive_import_piece(self, count: int, timeout_s: float) -> tuple[bytes, tuple[int, ...]]:
        """Only native root.sock import framing may obtain owned readonly metadata FDs.

        Roles/descriptor types are checked by the import owner. Every recvmsg is
        ancillary-aware, so extra/late rights cannot be silently discarded. A
        malformed control message closes every integer descriptor actually read.
        """
        self._owner.require_active(self)
        if self._owner.policy.name != "root.sock" or self.uid != 0 or self.pid <= 0:
            raise AdmissionError("root import transport unavailable")
        self._raw.settimeout(timeout_s)
        data, controls, flags, _address = self._raw.recvmsg(
            count,
            socket.CMSG_SPACE(_ROOT_IMPORT_DESCRIPTORS * _DESCRIPTOR.size),
            socket.MSG_CMSG_CLOEXEC,
        )
        descriptors: list[int] = []
        invalid = bool(flags & (socket.MSG_CTRUNC | socket.MSG_TRUNC))
        try:
            for level, kind, value in controls:
                if (level, kind) != (socket.SOL_SOCKET, socket.SCM_RIGHTS):
                    invalid = True
                    continue
                usable = len(value) - len(value) % _DESCRIPTOR.size
                descriptors.extend(item[0] for item in _DESCRIPTOR.iter_unpack(value[:usable]))
                invalid |= usable != len(value)
            if (
                invalid
                or len(descriptors) > _ROOT_IMPORT_DESCRIPTORS
                or len(set(descriptors)) != len(descriptors)
            ):
                raise AdmissionError("root import control refused")  # noqa: TRY301 -- Close all received native descriptors before propagating refusal.
            for descriptor in descriptors:
                os.set_inheritable(descriptor, False)  # noqa: FBT003 -- Native API is positional-only; never inherit received custody.
            return data, tuple(descriptors)
        except BaseException:
            for descriptor in descriptors:
                with suppress(OSError):
                    os.close(descriptor)
            raise

    def send(self, data: bytes, timeout_s: float) -> None:
        """Write one complete reply frame; a failure is the caller's to close (SI5)."""
        self._owner.require_active(self)
        self._raw.settimeout(timeout_s)
        self._raw.sendall(data)

    def wait(self, timeout_s: float, wake: socket.socket) -> bool:
        """Block until the peer sent bytes (True), ``wake`` is readable or the time is up (False).

        For a stream.attach connection (relay.py): one thread waits on the peer and on its relay
        doorbell at once, so the socket timeout of ``receive`` and ``send`` is never shared.
        """
        self._owner.require_active(self)
        readable, _, _ = select.select([self._raw, wake], [], [], timeout_s)
        return self._raw in readable

    def shutdown(self) -> None:
        """Wake a blocked receive from another thread (server stop); close stays the owner's."""
        self._mark_shutdown()
        try:
            self._raw.shutdown(socket.SHUT_RDWR)
        except OSError:
            return

    def close(self) -> None:
        self._mark_shutdown()
        self._closed = True
        try:
            self._raw.close()
        finally:
            self._owner.release_closed(self)

    def __enter__(self) -> Self:
        self._owner.require_active(self)
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_value: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        self.close()


class Admission:
    """Explicit image PA mode and fixed matrix socket; no default authorization."""

    def __init__(
        self,
        socket_name: str,
        *,
        peer_auth: str,
        pins: PinTable | None = None,
        address: str | None = None,
        clock: Clock | None = None,
    ) -> None:
        if type(peer_auth) is not str or peer_auth not in PEER_AUTH_MODES:
            raise AdmissionError("unsupported peer authentication mode")
        if peer_auth == "key" and (
            type(pins) is not PinTable or type(address) is not str or clock is None
        ):
            raise AdmissionError("PA-2 needs the pin table, the socket path and a clock")
        if not hasattr(socket, "SO_PEERCRED"):
            raise AdmissionError("kernel peer credentials unavailable")
        self._mode = peer_auth
        self._pins = pins
        self._address = address or ""
        self._clock = clock
        self._policy = socket_policy(socket_name)
        if peer_auth == "key" and any(
            peer.pid_in_namespace for peer in self._policy.peers.values()
        ):
            raise AdmissionError("a local socket stays on SO_PEERCRED")
        self._roles = {peer.role: peer for peer in self._policy.peers.values()}
        self._seal = object()
        self._lock = threading.Lock()
        self._active: set[AcceptedConnection] = set()
        self._counts: dict[int, int] = {}

    @property
    def mode(self) -> str:
        """The image-pinned PA mode of this pool: "uid" or "key"."""
        return self._mode

    @property
    def connection_count(self) -> int:
        with self._lock:
            return len(self._active)

    @property
    def policy(self) -> SocketPolicy:
        """Immutable matrix DATA, never peer authentication or readiness."""
        return self._policy

    def matches_seal(self, seal: object) -> bool:
        return seal is self._seal

    def _kernel_peer(self, raw: socket.socket) -> tuple[PeerPolicy, int]:
        if (
            raw.family != socket.AF_UNIX
            or raw.type != socket.SOCK_STREAM
            or raw.getsockopt(socket.SOL_SOCKET, socket.SO_ACCEPTCONN) != 0
        ):
            raise AdmissionError("connected local stream required")
        raw.getpeername()
        credentials = raw.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, _CREDENTIALS.size)
        pid, uid, gid = _CREDENTIALS.unpack(credentials)
        if self._mode == "key":
            return self._key_peer(raw), pid
        peer = self._policy.peers.get(uid)
        if (
            uid < 0
            or gid < 0
            or pid < 0
            or peer is None
            or not peer.verbs
            or (peer.pid_in_namespace and pid == 0)
        ):
            raise AdmissionError("kernel peer refused")
        return peer, pid

    def _key_peer(self, raw: socket.socket) -> PeerPolicy:
        """PA-2: the nonce, then exactly one bounded hello, all within one frame deadline."""
        pins, clock = self._pins, self._clock
        if pins is None or clock is None:
            raise AdmissionError("kernel peer refused")
        deadline = _Deadline(clock, self._policy.frame_deadline_ms)
        nonce = new_nonce()
        raw.settimeout(deadline.remaining_s())
        raw.sendall(nonce)
        try:
            first = _exact(raw, 1, deadline)
            data = first + _exact(raw, hello_size(first[0]), deadline)
            role = verify_hello(pins, nonce, self._address, data)
        except PeerAuthError:
            raise AdmissionError("kernel peer refused") from None
        peer = self._roles.get(role)
        if peer is None or not peer.verbs:
            raise AdmissionError("kernel peer refused")
        return peer

    def _reserve(self, raw: socket.socket, peer: PeerPolicy, pid: int) -> AcceptedConnection:
        with self._lock:
            if (
                self._policy.total_connections
                and len(self._active) >= self._policy.total_connections
            ) or (peer.max_connections and self._counts.get(peer.uid, 0) >= peer.max_connections):
                raise AdmissionError("connection quota exhausted")
            lease = AcceptedConnection(raw, self, peer, pid, seal=self._seal)
            self._active.add(lease)
            self._counts[peer.uid] = self._counts.get(peer.uid, 0) + 1
        return lease

    def accept(self, raw: socket.socket) -> AcceptedConnection:
        """Take ownership of an already accepted native socket, including on refusal."""
        # No recv/read/makefile or asyncio transport exists before admission.
        if type(raw) is not socket.socket:
            raise AdmissionError("native accepted socket required")
        try:
            peer, pid = self._kernel_peer(raw)
            lease = self._reserve(raw, peer, pid)
        except (OSError, struct.error):
            raw.close()
            raise AdmissionError("kernel peer credentials unavailable") from None
        except BaseException:
            raw.close()
            raise
        else:
            return lease

    def require_active(self, lease: AcceptedConnection) -> None:
        with self._lock:
            if lease.closed or lease.stopped or lease not in self._active:
                raise AdmissionError("connection is closed")

    def release_closed(self, lease: AcceptedConnection) -> None:
        if not lease.closed:
            raise AdmissionError("connection is not closed")
        with self._lock:
            if lease in self._active:
                self._active.remove(lease)
                self._counts[lease.uid] -= 1


class _Deadline:
    """One absolute monotonic deadline shared by every step of a PA-2 handshake."""

    def __init__(self, clock: Clock, budget_ms: int) -> None:
        self._clock = clock
        self._previous = self._now()
        self._end = self._previous + budget_ms * _NS_PER_MS

    def _now(self) -> int:
        value = self._clock.monotonic_ns()
        if type(value) is not int or value < 0:
            raise AdmissionError("kernel peer refused")
        return value

    def remaining_s(self) -> float:
        """The seconds left; refused once the deadline has passed or the clock went back."""
        now = self._now()
        if now < self._previous or now >= self._end:
            raise AdmissionError("kernel peer refused")
        self._previous = now
        return (self._end - now) / _NS_PER_S


def _exact(raw: socket.socket, count: int, deadline: _Deadline) -> bytes:
    data = bytearray()
    while len(data) < count:
        raw.settimeout(deadline.remaining_s())
        part = raw.recv(count - len(data))
        if not part:
            raise AdmissionError("kernel peer refused")
        data.extend(part)
    return bytes(data)
