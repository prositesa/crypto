"""PA-1 admission of a raw accepted socket before any read or stream prefetch.

One pool belongs to one future listener. It owns each admitted socket until its
lease closes. This module creates no listener, transport, thread or readiness.
"""

from __future__ import annotations

import select
import socket
import struct
import threading
from typing import TYPE_CHECKING, Self

if TYPE_CHECKING:
    from types import TracebackType

from trader_safebox.gate.peers import PeerPolicy, SocketPolicy, socket_policy

_CREDENTIALS = struct.Struct("3i")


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
        self._owner.require_active(self)
        if verb not in self._peer.verbs:
            raise AdmissionError("verb unavailable to this kernel peer")

    def receive(self, count: int, timeout_s: float) -> bytes:
        self._owner.require_active(self)
        self._raw.settimeout(timeout_s)
        return self._raw.recv(count)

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
        try:
            self._raw.shutdown(socket.SHUT_RDWR)
        except OSError:
            return

    def close(self) -> None:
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

    def __init__(self, socket_name: str, *, peer_auth: str) -> None:
        if type(peer_auth) is not str or peer_auth != "uid":
            raise AdmissionError("unsupported peer authentication mode")
        if not hasattr(socket, "SO_PEERCRED"):
            raise AdmissionError("kernel peer credentials unavailable")
        self._policy = socket_policy(socket_name)
        self._seal = object()
        self._lock = threading.Lock()
        self._active: set[AcceptedConnection] = set()
        self._counts: dict[int, int] = {}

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
            if lease.closed or lease not in self._active:
                raise AdmissionError("connection is closed")

    def release_closed(self, lease: AcceptedConnection) -> None:
        if not lease.closed:
            raise AdmissionError("connection is not closed")
        with self._lock:
            if lease in self._active:
                self._active.remove(lease)
                self._counts[lease.uid] -= 1
