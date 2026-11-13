"""L12 portal-owned Unix operator transport; SSH/IMAGE/HTTP remain unhooked.

The production server is Linux uid/gid1002; only real kernel peer uid1003 may
issue a code or revoke one exact digest. Endpoint mechanics on ordinary-owned
temporary paths are DATA and cannot grant operator admission. No browser code
exchange, caller-supplied UID/paired flag, Core route or LIVE action exists.
"""

from __future__ import annotations

import asyncio
import inspect
import os
import socket
import stat
import struct
import sys
from dataclasses import dataclass, field
from pathlib import Path
from types import CodeType, FunctionType
from typing import Final

from trader_dash._device_sources import _native_sources, _SourceChangedError
from trader_dash.devices import CustodyBusyError, CustodyHeldError, DeviceCustody
from trader_domain.portal_pairing_wire import (
    FRAME_HEADER_BYTES,
    PairingReply,
    PairingRequest,
    PairingWireError,
    PairReply,
    PairRequest,
    UnpairReply,
    UnpairRequest,
    decode_request,
    encode_reply,
    payload_size,
)

PORTAL_UID: Final = 1002
DEPLOY_UID: Final = 1003
SOCKET_GID: Final = 1004
PAIR_SOCKET: Final = Path("/run/trader-portal/pair.sock")
_STATE_ROOT: Final = Path("/data/portal")
DIRECTORY_MODE: Final = 0o750
SOCKET_MODE: Final = 0o660
IO_TIMEOUT_S: Final = 1
MAX_CLIENTS: Final = 4
_PEER: Final = struct.Struct("3i")
_CUSTODY: Final = DeviceCustody
_ABSENT: Final = object()


class PairingHeldError(RuntimeError):
    """Fixed transport refusal, never raw peer/path/code/error material."""

    def __init__(self) -> None:
        super().__init__("PORTAL_PAIRING_HELD")


def _require(*, condition: bool) -> None:
    if not condition:
        raise PairingHeldError


def _native_process() -> None:
    _require(
        condition=sys.platform == "linux"
        and os.getresuid() == (PORTAL_UID,) * 3
        and os.getresgid() == (PORTAL_UID,) * 3
    )


def _identity(info: os.stat_result) -> tuple[int, ...]:
    return info.st_dev, info.st_ino, info.st_uid, info.st_gid, info.st_mode


def _socket_identity(peer: socket.socket) -> tuple[int, ...]:
    _require(condition=type(peer) is socket.socket and peer.family == socket.AF_UNIX)
    _require(condition=peer.getsockopt(socket.SOL_SOCKET, socket.SO_TYPE) == socket.SOCK_STREAM)
    info = os.fstat(peer.fileno())
    _require(condition=stat.S_ISSOCK(info.st_mode))
    return _identity(info)


def _peer_identity(peer: socket.socket) -> tuple[int, int, int]:
    _socket_identity(peer)
    raw = peer.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, _PEER.size)
    _require(condition=type(raw) is bytes and len(raw) == _PEER.size)
    pid, uid, gid = _PEER.unpack(raw)
    _require(condition=pid >= 0 and uid == DEPLOY_UID and gid >= 0)
    return pid, uid, gid


def _close_socket(peer: socket.socket, identity: tuple[int, ...]) -> None:
    if peer.fileno() < 0:
        return
    try:
        current = _socket_identity(peer)
    except (OSError, PairingHeldError):
        peer.detach()  # A foreign reused descriptor must not be closed by this owner.
        raise PairingHeldError from None
    if current[:2] != identity[:2]:
        peer.detach()
        raise PairingHeldError
    peer.close()


def _retain_cleanup(
    primary: BaseException | None,
    secondary: BaseException,
    note: str,
) -> BaseException:
    if primary is None:
        return secondary
    if primary is not secondary:
        BaseException.add_note(primary, note)
    return primary


@dataclass(frozen=True, slots=True)
class _Operation:
    name: str
    function: FunctionType = field(repr=False)
    code: CodeType = field(repr=False)
    namespace: dict[str, object] = field(repr=False)
    bindings: tuple[tuple[str, object], ...] = field(repr=False)

    @classmethod
    def of(cls, name: str) -> _Operation:
        function = inspect.getattr_static(_CUSTODY, name)
        _require(condition=type(function) is FunctionType)
        if not isinstance(function, FunctionType):
            raise PairingHeldError
        namespace = function.__globals__
        return cls(
            name,
            function,
            function.__code__,
            namespace,
            tuple((key, namespace.get(key, _ABSENT)) for key in function.__code__.co_names),
        )

    def check(self) -> None:
        _require(
            condition=DeviceCustody is _CUSTODY
            and inspect.getattr_static(_CUSTODY, self.name, None) is self.function
            and self.function.__code__ is self.code
            and self.function.__globals__ is self.namespace
            and all(self.namespace.get(key, _ABSENT) is value for key, value in self.bindings)
        )


_ISSUE: Final = _Operation.of("issue_pairing")
_REVOKE: Final = _Operation.of("revoke")


class _Endpoint:
    """Owned pathname/FD mechanics only; neither peer nor operator authority."""

    def __init__(self, path: Path, uid: int, gid: int) -> None:
        self.path, self.uid, self.gid = path, uid, gid
        self.parent_fd: int | None = None
        self.parent_identity: tuple[int, ...] | None = None
        self.listener: socket.socket | None = None
        self.listener_identity: tuple[int, ...] | None = None
        self.path_identity: tuple[int, ...] | None = None

    def _parent(self) -> None:
        parent = self.path.parent
        _require(condition=parent.is_absolute() and parent.resolve(strict=True) == parent)
        for ancestor in (parent, *parent.parents):
            info = ancestor.lstat()
            sticky = info.st_uid == 0 and bool(info.st_mode & stat.S_ISVTX)
            _require(
                condition=stat.S_ISDIR(info.st_mode)
                and info.st_uid in {0, self.uid}
                and (not info.st_mode & 0o022 or sticky)
            )
        info = parent.lstat()
        _require(
            condition=(info.st_uid, info.st_gid, stat.S_IMODE(info.st_mode))
            == (self.uid, self.gid, DIRECTORY_MODE)
        )
        if self.parent_fd is not None:
            _require(
                condition=_identity(info) == self.parent_identity
                and _identity(os.fstat(self.parent_fd)) == self.parent_identity
            )

    def open(self) -> None:
        _require(condition=self.parent_fd is None and self.listener is None)
        self._parent()
        self.parent_fd = os.open(
            self.path.parent, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
        )
        self.parent_identity = _identity(os.fstat(self.parent_fd))
        self._parent()
        try:
            self.path.lstat()
        except FileNotFoundError:
            pass
        else:
            raise PairingHeldError
        listener = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.listener = listener
        self.listener_identity = _socket_identity(listener)
        listener.set_inheritable(False)
        listener.bind(str(self.path))
        # Kernel socket-FD inode and filesystem endpoint inode are distinct.
        self.path_identity = _identity(self.path.lstat())
        self._parent()
        _require(
            condition=stat.S_ISSOCK(self.path.lstat().st_mode)
            and self.path.lstat().st_uid == self.uid
        )
        self._configure_path()
        listener.listen(MAX_CLIENTS)
        listener.setblocking(False)  # noqa: FBT003 -- Native async socket API.
        self.check()

    def _configure_path(self) -> None:
        original = self.path_identity
        if original is None:
            raise PairingHeldError
        self._parent()
        _require(condition=_identity(self.path.lstat()) == original)
        os.chown(self.path, -1, self.gid, follow_symlinks=False)
        changed = self.path.lstat()
        _require(
            condition=_identity(changed)[:3] == original[:3]
            and stat.S_ISSOCK(changed.st_mode)
            and changed.st_gid == self.gid
        )
        self.path_identity = _identity(changed)
        self._parent()
        _require(condition=_identity(self.path.lstat()) == self.path_identity)
        self.path.chmod(SOCKET_MODE, follow_symlinks=False)
        changed = self.path.lstat()
        _require(
            condition=_identity(changed)[:4] == self.path_identity[:4]
            and stat.S_ISSOCK(changed.st_mode)
            and stat.S_IMODE(changed.st_mode) == SOCKET_MODE
        )
        self.path_identity = _identity(changed)

    def check(self) -> None:
        self._parent()
        _require(condition=self.listener is not None and self.path_identity is not None)
        listener = self.listener
        if listener is None:
            raise PairingHeldError
        info = self.path.lstat()
        _require(
            condition=_identity(info) == self.path_identity
            and stat.S_ISSOCK(info.st_mode)
            and (info.st_uid, info.st_gid, stat.S_IMODE(info.st_mode))
            == (self.uid, self.gid, SOCKET_MODE)
            and _socket_identity(listener) == self.listener_identity
            and listener.getsockopt(socket.SOL_SOCKET, socket.SO_ACCEPTCONN) == 1
        )

    def close(self) -> None:
        failure: BaseException | None = None
        try:
            if self.path_identity is not None:
                self._parent()
                info = self.path.lstat()
                _require(
                    condition=_identity(info) == self.path_identity and stat.S_ISSOCK(info.st_mode)
                )
                self.path.unlink()
        except BaseException as error:  # noqa: BLE001 -- First error is re-raised.
            failure = error
        finally:
            self.path_identity = None
            listener, self.listener = self.listener, None
            try:
                if listener is not None and self.listener_identity is not None:
                    try:
                        _close_socket(listener, self.listener_identity)
                    except BaseException as error:  # noqa: BLE001 -- First error is re-raised.
                        failure = _retain_cleanup(failure, error, "PAIRING_ENDPOINT_CLEANUP_HELD")
            finally:
                descriptor, self.parent_fd = self.parent_fd, None
                if descriptor is not None:
                    try:
                        original = self.parent_identity
                        _require(
                            condition=original is not None
                            and _identity(os.fstat(descriptor))[:2] == original[:2]
                        )
                        os.close(descriptor)
                    except BaseException as error:  # noqa: BLE001 -- First error is re-raised.
                        failure = _retain_cleanup(failure, error, "PAIRING_ENDPOINT_CLEANUP_HELD")
        if failure is not None:
            raise failure


_EXPECTED: Final = (
    OSError,
    TimeoutError,
    PairingHeldError,
    PairingWireError,
    CustodyHeldError,
    CustodyBusyError,
)


async def _exact(peer: socket.socket, size: int) -> bytes:
    chunks: list[bytes] = []
    remaining = size
    loop = asyncio.get_running_loop()
    while remaining:
        piece = await loop.sock_recv(peer, remaining)
        if not piece:
            raise PairingWireError
        chunks.append(piece)
        remaining -= len(piece)
    return b"".join(chunks)


async def _frame(peer: socket.socket) -> bytes:
    header = await _exact(peer, FRAME_HEADER_BYTES)
    body = await _exact(peer, payload_size(header))
    if await asyncio.get_running_loop().sock_recv(peer, 1):
        raise PairingWireError
    return header + body


class PortalPairingServer:
    """One bounded operator transport over one actual original device owner."""

    def __init__(self, custody: DeviceCustody) -> None:
        _require(condition=type(custody) is _CUSTODY)
        self._custody = self._original_custody = custody
        self._endpoint = self._original_endpoint = _Endpoint(PAIR_SOCKET, PORTAL_UID, SOCKET_GID)
        self._acceptor: asyncio.Task[None] | None = None
        self._close_task: asyncio.Task[None] | None = None
        self._tasks: set[asyncio.Task[None]] = set()
        self._clients: dict[socket.socket, tuple[int, ...]] = {}
        self._mutation = asyncio.Lock()
        self._failure: BaseException | None = None
        self._stopped = asyncio.Event()
        self._started = self._closing = self._closed = False

    def _binding(self) -> None:
        _native_process()
        _require(
            condition=type(self) is PortalPairingServer
            and self._custody is self._original_custody
            and type(self._custody) is _CUSTODY
            and self._endpoint is self._original_endpoint
            and type(self._endpoint) is _Endpoint
            and (self._endpoint.path, self._endpoint.uid, self._endpoint.gid)
            == (PAIR_SOCKET, PORTAL_UID, SOCKET_GID)
        )
        _ISSUE.check()
        _REVOKE.check()
        # These are the actual inherited custody facts, never operator fields.
        anchors = self._custody._anchors  # noqa: SLF001 -- Same held private file owner.
        uids = self._custody._uids  # noqa: SLF001 -- Original native custody identity.
        gids = self._custody._gids  # noqa: SLF001 -- Original native custody identity.
        _require(
            condition=bool(anchors)
            and anchors[-1].path == _STATE_ROOT
            and uids == (PORTAL_UID,) * 3
            and gids == (PORTAL_UID,) * 3
        )
        clock = self._custody._clock  # noqa: SLF001 -- Original custody Clock, not a new source.
        random_bytes = self._custody._random_bytes  # noqa: SLF001 -- Original native entropy.
        try:
            _native_sources(clock, random_bytes)
        except _SourceChangedError:
            raise PairingHeldError from None

    def _current(self, peer: socket.socket, stamp: tuple[int, int, int]) -> None:
        self._binding()
        _require(condition=not self._closing)
        self._endpoint.check()
        _require(
            condition=_peer_identity(peer) == stamp
            and _socket_identity(peer) == self._clients.get(peer)
        )

    async def start(self) -> None:
        self._binding()
        _require(condition=not self._started and not self._closed)
        self._started = True
        try:
            _ISSUE.check()
            _REVOKE.check()
            self._endpoint.open()
            self._acceptor = asyncio.create_task(self._accept())
            self._acceptor.add_done_callback(self._done)
        except BaseException as primary:
            try:
                self._original_endpoint.close()
            except BaseException:  # noqa: BLE001 -- Re-raise exact primary after cleanup.
                BaseException.add_note(primary, "PAIRING_START_CLEANUP_HELD")
                raise primary from None
            raise

    def _done(self, task: asyncio.Task[None]) -> None:
        self._tasks.discard(task)
        if task.cancelled():
            return
        error = task.exception()
        if error is not None and self._failure is None:
            self._failure = error
            self._closing = True
            listener = self._endpoint.listener
            identity = self._endpoint.listener_identity
            try:
                if listener is not None and identity is not None:
                    _close_socket(listener, identity)
            except BaseException:  # noqa: BLE001 -- Original worker failure stays observable.
                BaseException.add_note(error, "PAIRING_LISTENER_CLEANUP_HELD")
            finally:
                try:
                    if self._acceptor is not None and task is not self._acceptor:
                        self._acceptor.cancel()
                finally:
                    self._stopped.set()

    async def _accept(self) -> None:
        listener = self._endpoint.listener
        if listener is None:
            raise PairingHeldError
        loop = asyncio.get_running_loop()
        while not self._closing:
            peer, _ = await loop.sock_accept(listener)
            self._admit(peer, loop.time() + IO_TIMEOUT_S)

    def _admit(self, peer: socket.socket, deadline: float) -> None:
        owned = False
        primary: BaseException | None = None
        try:
            _native_process()
            if self._closing or len(self._clients) >= MAX_CLIENTS:
                return
            peer.setblocking(False)  # noqa: FBT003 -- Native async socket API.
            identity = _socket_identity(peer)
            stamp = _peer_identity(peer)  # Actual UID1003, before frame read/decode.
            self._clients[peer] = identity
            task = asyncio.create_task(self._serve(peer, stamp, deadline))
            self._tasks.add(task)
            task.add_done_callback(self._done)
            owned = True
        except _EXPECTED:
            pass
        except BaseException as error:
            primary = error
            raise
        finally:
            if not owned:
                self._clients.pop(peer, None)
                try:
                    peer.close()
                except OSError:
                    if primary is None:
                        raise
                    BaseException.add_note(primary, "PAIRING_ADMISSION_CLEANUP_HELD")

    def _perform(self, request: PairingRequest) -> PairingReply:
        if type(request) is PairRequest:
            issued = _ISSUE.function(self._custody)
            return PairReply(
                v=1,
                verb="pair.result",
                code=issued.code,
                issued_ms=issued.issued_ms,
                expires_ms=issued.expires_ms,
            )
        if type(request) is UnpairRequest:
            changed = _REVOKE.function(self._custody, request.device_digest)
            return UnpairReply(v=1, verb="unpair.result", changed=changed)
        raise PairingWireError

    def _before(self, peer: socket.socket, stamp: tuple[int, int, int], deadline: float) -> None:
        self._current(peer, stamp)
        if asyncio.get_running_loop().time() >= deadline:
            raise TimeoutError

    async def _serve(
        self, peer: socket.socket, stamp: tuple[int, int, int], deadline: float
    ) -> None:
        primary: BaseException | None = None
        try:
            async with asyncio.timeout_at(deadline):
                frame = await _frame(peer)
                self._before(peer, stamp, deadline)
                request = decode_request(frame)
                async with self._mutation:
                    self._before(peer, stamp, deadline)
                    try:
                        reply = self._perform(request)
                    except BaseException as error:
                        try:
                            self._current(peer, stamp)
                        except _EXPECTED:
                            BaseException.add_note(error, "PAIRING_SOURCE_POSTCHECK_HELD")
                        raise
                    self._before(peer, stamp, deadline)
                    encoded = encode_reply(reply)
                    self._before(peer, stamp, deadline)
                    await asyncio.get_running_loop().sock_sendall(peer, encoded)
        except _EXPECTED:
            pass  # No success or retry; an already committed lost reply remains uncertain.
        except BaseException as error:
            primary = error
            raise
        finally:
            identity = self._clients.pop(peer, None)
            if identity is not None:
                try:
                    _close_socket(peer, identity)
                except _EXPECTED:
                    if primary is None:
                        raise
                    BaseException.add_note(primary, "PAIRING_PEER_CLEANUP_HELD")

    async def wait(self) -> None:
        """A composition owner must observe unexpected worker errors; no ready verdict."""
        await self._stopped.wait()
        if self._failure is not None:
            raise self._failure

    async def close(self) -> None:
        self._closing = True
        if self._close_task is None:
            self._close_task = asyncio.create_task(self._finish_close())
            self._close_task.add_done_callback(self._done)
        # Caller cancellation does not abandon the retained cleanup task. A
        # composition owner can await the same close again to confirm retirement.
        await asyncio.shield(self._close_task)

    def _retire_clients(self) -> None:
        # The original ownership map exists before the worker's first step.
        # Its cleanup therefore cannot depend on entering _serve's finally.
        for peer, identity in tuple(self._clients.items()):
            try:
                _close_socket(peer, identity)
                _require(condition=peer.fileno() < 0)
            except BaseException as error:  # noqa: BLE001 -- Close re-raises retained failure.
                self._failure = _retain_cleanup(self._failure, error, "PAIRING_PEER_CLEANUP_HELD")
            finally:
                # Failed retirement of an open original descriptor remains owned
                # and the retained error prevents close from claiming success.
                if peer.fileno() < 0:
                    self._clients.pop(peer, None)

    async def _finish_close(self) -> None:
        acceptor = self._acceptor
        tasks = tuple(self._tasks)
        for task in (acceptor, *tasks):
            if task is not None:
                task.cancel()
        try:
            owned = tuple(task for task in (acceptor, *tasks) if task is not None)
            if owned:
                results = await asyncio.gather(*owned, return_exceptions=True)
                for result in results:
                    if isinstance(result, BaseException) and not isinstance(
                        result, asyncio.CancelledError
                    ):
                        self._failure = self._failure or result
        finally:
            self._acceptor = None
            try:
                self._retire_clients()
            finally:
                try:
                    self._original_endpoint.close()
                except BaseException as error:  # noqa: BLE001 -- Close re-raises retained failure.
                    self._failure = _retain_cleanup(
                        self._failure, error, "PAIRING_ENDPOINT_CLEANUP_HELD"
                    )
                finally:
                    self._closed = True
                    self._stopped.set()
        if self._failure is not None:
            raise self._failure
