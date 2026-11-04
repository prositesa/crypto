"""core.sock: the L8 public health/market service and the P5 E17 admin verbs.

The listener is core.sock, never brain.sock. The actual SO_PEERCRED UID is
checked before a request byte is read or any health/market provider is called.
Only the caller's existing public MarketHub view/subscriptions are exposed.
A frame that is not an L8 verb is decoded as an admin verb (trader_domain.admin_wire) and
answered by the composed AdminApi with the kernel uid, which applies the per-verb 4.3 peer
matrix; without an AdminApi every admin verb answers UNAVAILABLE.
"""

import asyncio
import os
import socket
import stat
import struct
from collections.abc import Awaitable, Callable, Collection
from contextlib import suppress
from dataclasses import dataclass
from pathlib import Path
from typing import Final, Literal, Protocol, cast

from trader.marketdata.events import EventSubscription, MarketEvent, MarketEventKind
from trader.marketdata.feeds import FeedClosedError, FeedPolicy
from trader.marketdata.health import HubHealth
from trader_domain import admin_wire
from trader_domain.health_wire import (
    FRAME_HEADER_BYTES,
    MAX_FRAME_BYTES,
    CoreHealth,
    CoreReply,
    ErrorReply,
    HealthReply,
    HealthRequest,
    MarketHealth,
    MarketRow,
    MarketUpdate,
    SnapshotReply,
    SnapshotRequest,
    Subscribed,
    SubscribeRequest,
    WireError,
    decode_request,
    encode_reply,
    frame_length,
)
from trader_domain.market_ports import MarketView

LiteralError = Literal["BAD_REQUEST", "UNAVAILABLE", "LIMIT"]
EventKind = Literal["TOP", "MARK", "VERDICT", "GLOBAL", "UNIVERSE", "INVALIDATED"]

CORE_PEER_UIDS: Final = frozenset({0, 1002, 1003})
MAX_CLIENTS: Final = 64
EVENT_QUEUE_LENGTH: Final = 256
REQUEST_TIMEOUT_S: Final = 5
WRITE_TIMEOUT_S: Final = 5
CLOSE_TIMEOUT_S: Final = 1
SOCKET_MODE: Final = 0o660
_PEER: Final = struct.Struct("3i")
_SUBSCRIBED_KINDS: Final = frozenset(
    {
        MarketEventKind.TOP,
        MarketEventKind.MARK,
        MarketEventKind.VERDICT,
        MarketEventKind.GLOBAL,
        MarketEventKind.UNIVERSE,
        MarketEventKind.INVALIDATED,
    }
)


class PublicMarketHub(Protocol):
    """Exactly the actual hub's local, public read/subscription surface."""

    @property
    def view(self) -> MarketView: ...
    def health(self) -> HubHealth: ...
    def subscribe_events(
        self,
        kinds: Collection[MarketEventKind],
        symbols: Collection[str] | None,
        maxlen: int,
        policy: FeedPolicy,
    ) -> EventSubscription: ...


class AdminHandler(Protocol):
    """The composed AdminApi (P5 E17): one decoded admin request of a kernel uid, answered."""

    async def handle(self, uid: int, request: admin_wire.AdminRequest) -> admin_wire.AdminReply: ...


class PeerSocket(Protocol):
    def getsockopt(self, level: int, optname: int, buflen: int) -> bytes: ...


@dataclass(frozen=True, slots=True)
class PeerIdentity:
    pid: int
    uid: int
    gid: int

    def __post_init__(self) -> None:
        if (
            type(self.pid) is not int
            or self.pid <= 0
            or any(type(x) is not int or x < 0 for x in (self.uid, self.gid))
        ):
            raise ValueError("invalid native peer identity")


def peer_identity(peer: PeerSocket) -> PeerIdentity:
    """Native Linux kernel credentials, never a UID supplied in a frame."""
    raw = peer.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, _PEER.size)
    if type(raw) is not bytes or len(raw) != _PEER.size:
        raise ValueError("kernel peer credentials unavailable")
    return PeerIdentity(*_PEER.unpack(raw))


def peer_allowed(peer: PeerIdentity, allowed_uids: frozenset[int]) -> bool:
    return peer.uid in allowed_uids


async def _close_writer(writer: asyncio.StreamWriter) -> None:
    writer.close()
    try:
        async with asyncio.timeout(CLOSE_TIMEOUT_S):
            await writer.wait_closed()
    except (OSError, TimeoutError):
        writer.transport.abort()


class CoreServer:
    """One owner, one event loop. start/close never start/stop the supplied hub."""

    def __init__(
        self,
        hub: PublicMarketHub,
        health: Callable[[], CoreHealth],
        *,
        path: Path,
        socket_gid: int,
        allowed_uids: frozenset[int] = CORE_PEER_UIDS,
        admin: AdminHandler | None = None,
    ) -> None:
        if not path.is_absolute() or path.name in {"", ".", ".."}:
            raise ValueError("public endpoint must be an absolute public socket path")
        if type(socket_gid) is not int or socket_gid < 0:
            raise ValueError("socket_gid is an explicit native group id")
        if (
            type(allowed_uids) is not frozenset
            or not allowed_uids
            or any(type(uid) is not int for uid in allowed_uids)
            or not allowed_uids <= CORE_PEER_UIDS
        ):
            raise ValueError("peer UIDs must be a nonempty subset of 0/1002/1003")
        self._hub = hub
        self._health = health
        self._path = path
        self._gid = socket_gid
        self._allowed = allowed_uids
        self._admin = admin
        self._server: asyncio.Server | None = None
        self._tasks: set[asyncio.Task[None]] = set()
        self._writers: set[asyncio.StreamWriter] = set()
        self._inode: tuple[int, int] | None = None
        self._closing = False
        self._cleanup_task: asyncio.Task[None] | None = None
        self._owned_shutdown: Callable[[], None] | None = None
        self._before_shutdown: Callable[[], None] | None = None
        self._after_quiescence: Callable[[], Awaitable[None]] | None = None
        self._shutdown_registered = self._after_registered = self._start_attempted = False
        self._close_complete = False

    def own_shutdown(
        self, callback: Callable[[], None], *, before: Callable[[], None] | None = None
    ) -> None:
        """Adopt one synchronous resource close and captured RAM revocation."""
        if not callable(callback):
            raise TypeError("owned shutdown callback must be callable")
        if before is not None and not callable(before):
            raise TypeError("RAM shutdown callback must be callable")
        if self._closing or self._start_attempted or self._shutdown_registered:
            raise RuntimeError("owned shutdown already registered, started or closed")
        self._owned_shutdown, self._before_shutdown = callback, before
        self._shutdown_registered = True

    def after_quiescence(self, callback: Callable[[], Awaitable[None]]) -> None:
        """Adopt the service's borrowed-owner stack before start, without recursion."""
        if not callable(callback):
            raise TypeError("quiescence callback must be callable")
        if self._closing or self._start_attempted or self._after_registered:
            raise RuntimeError("quiescence callback already registered, started or closed")
        self._after_quiescence, self._after_registered = callback, True

    @property
    def shutdown_debt(self) -> bool:
        return self._closing and not self._close_complete

    @property
    def path(self) -> Path:
        return self._path

    @property
    def active_clients(self) -> int:
        return len(self._tasks)

    def _parent(self) -> None:
        parent = self._path.parent
        owner = os.geteuid()
        if parent.resolve(strict=True) != parent:
            raise ValueError("socket ancestors must not contain symlinks")
        for ancestor in (parent, *parent.parents):
            info = ancestor.lstat()
            sticky_root = info.st_uid == 0 and bool(info.st_mode & stat.S_ISVTX)
            if (
                not stat.S_ISDIR(info.st_mode)
                or info.st_uid not in {0, owner}
                or (stat.S_IMODE(info.st_mode) & 0o022 and not sticky_root)
            ):
                raise ValueError("socket ancestors must be owned real directories")
        info = parent.lstat()
        if info.st_uid != owner or stat.S_IMODE(info.st_mode) & 0o022:
            raise ValueError("socket parent must be owned and not writable by other UIDs")

    async def _prepare_path(self) -> None:
        self._parent()
        try:
            existing = self._path.lstat()
        except FileNotFoundError:
            return
        if not stat.S_ISSOCK(existing.st_mode) or existing.st_uid != os.geteuid():
            raise FileExistsError("refuse a foreign or non-socket endpoint")
        try:
            async with asyncio.timeout(REQUEST_TIMEOUT_S):
                _, writer = await asyncio.open_unix_connection(self._path)
        except ConnectionRefusedError:
            # Only a kernel refusal proves a stale listener. No body/health request is sent.
            self._parent()
            current = self._path.lstat()
            if (
                (current.st_dev, current.st_ino) != (existing.st_dev, existing.st_ino)
                or not stat.S_ISSOCK(current.st_mode)
                or current.st_uid != os.geteuid()
            ):
                raise FileExistsError("endpoint changed during stale check") from None
            self._path.unlink()
        else:
            await _close_writer(writer)
            raise FileExistsError("refuse an existing live public listener")

    async def start(self) -> None:
        if self._server is not None or self._closing:
            raise RuntimeError("server already started or closed")
        self._start_attempted = True
        await self._prepare_path()
        if self._closing:
            raise RuntimeError("server closed while preparing the endpoint")
        # bind() atomically refuses any arrival. asyncio path= would unlink it first.
        owned = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        handed_off = False
        try:
            owned.bind(str(self._path))
            self._capture_endpoint()
            self._configure_endpoint()
            listener = await asyncio.start_unix_server(
                self._accept,
                sock=owned,
                limit=MAX_FRAME_BYTES + FRAME_HEADER_BYTES,
                start_serving=False,
                cleanup_socket=False,
            )
            self._server = listener
            handed_off = True  # asyncio now owns the same socket object/descriptor.
            await listener.start_serving()
        except BaseException:
            try:
                if not handed_off:
                    owned.close()
            finally:
                await self.close()
            raise

    def _capture_endpoint(self) -> None:
        # A socket FD's kernel inode is distinct from its filesystem pathname inode.
        # This path is captured only after our successful bind in the checked owned parent.
        info = self._path.lstat()
        if not stat.S_ISSOCK(info.st_mode) or info.st_uid != os.geteuid():
            raise ValueError("bound endpoint identity changed")
        self._inode = (info.st_dev, info.st_ino)

    def _configure_endpoint(self) -> None:
        info = self._path.lstat()
        if (
            (info.st_dev, info.st_ino) != self._inode
            or not stat.S_ISSOCK(info.st_mode)
            or info.st_uid != os.geteuid()
        ):
            raise ValueError("bound endpoint identity changed")
        os.chown(self._path, -1, self._gid, follow_symlinks=False)
        self._path.chmod(SOCKET_MODE, follow_symlinks=False)
        info = self._path.lstat()
        if (
            (info.st_dev, info.st_ino) != self._inode
            or not stat.S_ISSOCK(info.st_mode)
            or info.st_uid != os.geteuid()
            or stat.S_IMODE(info.st_mode) != SOCKET_MODE
            or info.st_gid != self._gid
        ):
            raise ValueError("bound endpoint mode/group changed")

    def _accept(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        if self._closing or len(self._tasks) >= MAX_CLIENTS:
            writer.close()
            return
        self._writers.add(writer)
        task = asyncio.create_task(self._serve(reader, writer))
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)

    async def close(self) -> None:
        self._closing = True  # Stop admission before RAM revocation or consumer cancellation.
        if self._cleanup_task is None:
            if self._before_shutdown is not None:
                self._before_shutdown()
                self._before_shutdown = None
            self._cleanup_task = asyncio.create_task(self._finish_close())
            self._cleanup_task.add_done_callback(self._observe_cleanup)
        await asyncio.shield(self._cleanup_task)  # Once: the caller's deadline is authoritative.

    @staticmethod
    def _observe_cleanup(task: asyncio.Task[None]) -> None:
        if not task.cancelled():
            task.exception()  # Retain task/error/debt without an unobserved-task warning.

    async def _finish_close(self) -> None:
        await self._close_owned()
        callback, self._owned_shutdown = self._owned_shutdown, None
        if callback is not None:
            callback()
        after, self._after_quiescence = self._after_quiescence, None
        if after is not None:
            await after()
        self._close_complete = True

    async def _close_owned(self) -> None:
        self._closing = True
        listener = self._server
        self._server = None
        try:
            if listener is not None:
                listener.close()
            tasks = tuple(self._tasks)
            for task in tasks:
                task.cancel()
            if tasks:
                await asyncio.gather(*tasks, return_exceptions=True)
            if self._writers:
                await asyncio.gather(*(_close_writer(writer) for writer in tuple(self._writers)))
            self._writers.clear()
            # Python 3.14 wait_closed also waits for transports: stop those first.
            if listener is not None:
                async with asyncio.timeout(CLOSE_TIMEOUT_S):
                    await listener.wait_closed()
        finally:
            self._unlink_endpoint()

    def _unlink_endpoint(self) -> None:
        if self._inode is None:
            return
        try:
            info = self._path.lstat()
        except FileNotFoundError:
            pass
        else:
            if (
                (info.st_dev, info.st_ino) == self._inode
                and stat.S_ISSOCK(info.st_mode)
                and info.st_uid == os.geteuid()
            ):
                self._path.unlink()
        self._inode = None

    async def _send(self, writer: asyncio.StreamWriter, reply: CoreReply) -> None:
        data = encode_reply(reply)
        writer.write(data)
        async with asyncio.timeout(WRITE_TIMEOUT_S):
            await writer.drain()

    def _row(self, symbol: str) -> MarketRow:
        view = self._hub.view
        return MarketRow(symbol=symbol, snapshot=view.symbol(symbol), verdict=view.verdict(symbol))

    async def _serve(  # noqa: PLR0912 - one branch per verb family and per fixed refusal
        self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter
    ) -> None:
        request_id: str | None = None
        authorized = False
        try:
            native = cast("PeerSocket", writer.get_extra_info("socket"))
            identity = peer_identity(native)
            if not peer_allowed(identity, self._allowed):
                return
            authorized = True
            async with asyncio.timeout(REQUEST_TIMEOUT_S):
                header = await reader.readexactly(FRAME_HEADER_BYTES)
                size = frame_length(header)
                frame = header + await reader.readexactly(size)
            try:
                request = decode_request(frame)
            except WireError:
                admin = admin_wire.decode_request(frame)
                await self._answer_admin(writer, identity.uid, admin)
                return
            request_id = request.request_id
            if isinstance(request, HealthRequest):
                await self._send(writer, self._health_reply(request_id))
            elif isinstance(request, SnapshotRequest):
                await self._send(
                    writer,
                    SnapshotReply(
                        v=1,
                        request_id=request_id,
                        verb="market.snapshot",
                        rows=tuple(self._row(s) for s in request.symbols),
                        global_verdict=self._hub.view.global_verdict(),
                    ),
                )
            else:
                await self._stream(reader, writer, request)
        except WireError:
            if authorized:
                await self._refuse(
                    writer, request_id, "BAD_REQUEST" if request_id is None else "LIMIT"
                )
        except (ValueError, asyncio.IncompleteReadError):
            if authorized:
                await self._refuse(writer, request_id, "BAD_REQUEST")
        except (OSError, TimeoutError, FeedClosedError):
            pass
        except (RuntimeError, TypeError, AttributeError):
            if authorized:
                await self._refuse(writer, request_id, "UNAVAILABLE")
        finally:
            self._writers.discard(writer)
            await _close_writer(writer)

    def _health_reply(self, request_id: str) -> HealthReply:
        health = self._hub.health()
        market = MarketHealth(
            as_of_mono_ns=health.as_of_mono_ns,
            connections=len(health.connections),
            parse_errors=health.parse_errors,
            unknown_events=health.unknown_events,
            dropped=health.feeds.dropped,
            conflated=health.feeds.conflated,
            rejected=health.feeds.rejected,
        )
        return HealthReply(
            v=1, request_id=request_id, verb="health", health=self._health(), market=market
        )

    async def _answer_admin(
        self, writer: asyncio.StreamWriter, uid: int, request: admin_wire.AdminRequest
    ) -> None:
        if self._admin is None:
            reply: admin_wire.AdminReply = admin_wire.RefusedReply(
                v=1,
                request_id=request.request_id,
                verb="refused",
                code=admin_wire.RefusalCode.UNAVAILABLE,
            )
        else:
            reply = await self._admin.handle(uid, request)
        writer.write(admin_wire.encode_reply(reply))
        async with asyncio.timeout(WRITE_TIMEOUT_S):
            await writer.drain()

    async def _refuse(
        self, writer: asyncio.StreamWriter, request_id: str | None, code: LiteralError
    ) -> None:
        with suppress(OSError, TimeoutError, WireError):
            await self._send(
                writer, ErrorReply(v=1, request_id=request_id, verb="error", code=code)
            )

    async def _stream(
        self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter, request: SubscribeRequest
    ) -> None:
        subscription = self._hub.subscribe_events(
            _SUBSCRIBED_KINDS, request.symbols, EVENT_QUEUE_LENGTH, FeedPolicy.DROP_OLDEST_COUNTED
        )
        disconnect: asyncio.Task[bytes] | None = None
        pending: asyncio.Task[MarketEvent] | None = None
        try:
            await self._send(
                writer, Subscribed(v=1, request_id=request.request_id, verb="market.subscribe")
            )
            disconnect = asyncio.create_task(reader.read(1))
            sequence = 0
            while True:
                pending = asyncio.create_task(subscription.get())
                done, _ = await asyncio.wait(
                    (disconnect, pending), return_when=asyncio.FIRST_COMPLETED
                )
                if disconnect in done:
                    return
                event = pending.result()
                pending = None
                sequence += 1
                counts = subscription.counters
                row = None if event.symbol is None else self._row(event.symbol)
                global_verdict = self._hub.view.global_verdict()
                kind = event.kind.value
                if kind not in {"TOP", "MARK", "VERDICT", "GLOBAL", "UNIVERSE", "INVALIDATED"}:
                    raise ValueError("unsupported public event")
                await self._send(
                    writer,
                    MarketUpdate(
                        v=1,
                        request_id=request.request_id,
                        verb="market.update",
                        sequence=sequence,
                        kind=cast("EventKind", kind),
                        as_of_mono_ns=event.as_of_mono_ns,
                        row=row,
                        global_verdict=global_verdict,
                        dropped=counts.dropped,
                        conflated=counts.conflated,
                        rejected=counts.rejected,
                    ),
                )
        finally:
            subscription.close()
            owned = tuple(t for t in (disconnect, pending) if t is not None)
            for task in owned:
                task.cancel()
            if owned:
                await asyncio.gather(*owned, return_exceptions=True)
