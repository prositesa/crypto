"""core.sock: the L8 public health/market service and the P5 E17 admin verbs.

CoreServer owns core.sock public health/market reads, P5 AdminApi verbs and the
portal-only B7 admin projection. BrainServer has a separate runner-only listener
and codec. Native peer checks precede bytes and every provider or admin call;
each admin owner retains its own peer policy and UNAVAILABLE fallback.
"""

import asyncio
import os
import socket
import stat
import struct
import sys
from collections import deque
from collections.abc import Awaitable, Callable, Collection
from contextlib import suppress
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Final, Literal, Protocol, cast

if TYPE_CHECKING:
    from trader.sys.service.tool_intake import ToolIntake
    from contextlib import AbstractAsyncContextManager

    from trader.sys.service.paper_account_events import PaperAccountEventStream

from trader.admin.api.portal_accounts import PortalAccountReadApi
from trader.agent.brain.runtime import RUNNER_UID_OF, BrainRuntime, RuntimeRefusedError, Session
from trader.marketdata.events import EventSubscription, MarketEvent, MarketEventKind
from trader.marketdata.feeds import FeedClosedError, FeedPolicy
from trader.marketdata.health import HubHealth
from trader.sys.service.brain_admin import BrainAdmin
from trader.sys.service.brain_current_status import CurrentStatusOwner
from trader_domain import admin_wire
from trader_domain import brain_adminwire as aw
from trader_domain import brain_wire as bw
from trader_domain import portal_account_wire as paw
from trader_domain import portal_paper_events_wire as pew
from trader_domain import portal_learning_wire as plw
from trader_domain import portal_paper_wire as papw
from trader_domain import portal_promotion_wire as ppw
from trader_domain import portal_recovery_wire as prw
from trader_domain import trade_display as td
from trader_domain.brain_catalog import ProviderId
from trader_domain.brain_records import SecurityEventKind
from trader_domain.canonical_json import CanonicalJsonError, loads_strict
from trader_domain.health_wire import (
    FRAME_HEADER_BYTES,
    MAX_FRAME_BYTES,
    CoreHealth,
    CoreReply,
    CoreRequest,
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
    TradeDetailReply,
    TradeDetailRequest,
    TradeUniverseRequest,
    WireError,
    decode_request,
    encode_reply,
    frame_length,
)
from trader_domain.market_ports import MarketView
from trader_domain.trade_page_budget import fit_trade_universe_reply

LiteralError = Literal["BAD_REQUEST", "UNAVAILABLE", "LIMIT", "PAGE_REVISION_CHANGED"]
EventKind = Literal["TOP", "MARK", "VERDICT", "GLOBAL", "UNIVERSE", "INVALIDATED"]

PORTAL_PEER_UID: Final = 1002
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


class PublicTradeBorrow(Protocol):
    """The actual Hub interest held by one native public stream."""

    def close(self) -> None: ...


class PublicMarketHub(Protocol):
    """Exactly the actual hub's local, public read/subscription surface."""

    @property
    def view(self) -> MarketView: ...
    def health(self) -> HubHealth: ...
    def trade_universe(
        self, *, after: str | None = None, revision: int | None = None, limit: int = 64
    ) -> td.TradeUniversePage: ...
    def trade_detail(self, symbol: str) -> td.TradeSymbolDetail | None: ...
    def borrow_trade_detail(self, symbol: str) -> PublicTradeBorrow: ...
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


class PortalPaperHandler(Protocol):
    async def handle_paper_v2(
        self, uid: int, request: papw.PaperAccountRequestV2
    ) -> papw.PaperAccountResponseV2: ...


class PortalAccountHandler(Protocol):
    async def handle_account_v2(
        self, uid: int, request: paw.AccountReadRequestV2
    ) -> paw.AccountReadResponseV2: ...


class PortalPaperEventsHandler(Protocol):
    def open_paper_events(
        self, uid: int, request: pew.PaperAccountSubscribeV2
    ) -> "AbstractAsyncContextManager[PaperAccountEventStream]": ...


class PortalLearningHandler(Protocol):
    async def handle_learning_v2(
        self, uid: int, request: plw.LearningReadRequestV2
    ) -> plw.LearningReadResponseV2: ...


class PortalRecoveryHandler(Protocol):
    async def handle_recovery_v2(
        self, uid: int, request: prw.RecoveryReadRequestV2
    ) -> prw.RecoveryReadResponseV2: ...


class PortalPromotionHandler(Protocol):
    async def handle_promotion_v2(
        self, uid: int, request: ppw.PromotionReadRequestV2
    ) -> ppw.PromotionReadResponseV2: ...


def _promotion_unavailable(request: ppw.PromotionReadRequestV2) -> ppw.PromotionReadRefusedV2:
    return ppw.PromotionReadRefusedV2(
        v=2,
        request_id=request.request_id,
        verb="refused",
        request_verb="promotion.catalogue",
        code=admin_wire.PortalRefusalCode.UNAVAILABLE,
        detail="SOURCE_UNAVAILABLE",
    )


def _promotion_request(frame: bytes) -> ppw.PromotionReadRequestV2 | None:
    """Select only the closed catalogue verb, preserving other promotion families."""
    try:
        value = loads_strict(frame[FRAME_HEADER_BYTES:])
    except (CanonicalJsonError, ValueError, TypeError):
        raise WireError("invalid promotion discriminator") from None
    if type(value) is not dict or type(value.get("verb")) is not str:
        raise WireError("invalid promotion discriminator")
    if value["verb"] == "promotion.catalogue":
        return ppw.decode_promotion_request(frame)
    return None


def _recovery_unavailable(request: prw.RecoveryReadRequestV2) -> prw.RecoveryReadRefusedV2:
    return prw.RecoveryReadRefusedV2(
        v=2,
        request_id=request.request_id,
        verb="refused",
        request_verb="recovery.observations",
        book="PAPER",
        code=admin_wire.PortalRefusalCode.UNAVAILABLE,
        detail="SOURCE_UNAVAILABLE",
    )


def _recovery_request(frame: bytes) -> prw.RecoveryReadRequestV2 | None:
    """A malformed recovery family cannot fall through to another codec or an action."""
    try:
        value = loads_strict(frame[FRAME_HEADER_BYTES:])
    except (CanonicalJsonError, ValueError, TypeError):
        raise WireError("invalid recovery discriminator") from None
    if type(value) is not dict or type(value.get("verb")) is not str:
        raise WireError("invalid recovery discriminator")
    if value["verb"].startswith("recovery."):
        return prw.decode_recovery_request(frame)
    return None


def _learning_unavailable(request: plw.LearningReadRequestV2) -> plw.LearningReadRefusedV2:
    return plw.LearningReadRefusedV2(
        v=2,
        request_id=request.request_id,
        verb="refused",
        code=admin_wire.PortalRefusalCode.UNAVAILABLE,
        detail="SOURCE_UNAVAILABLE",
    )


def _learning_request(frame: bytes) -> plw.LearningReadRequestV2 | None:
    """A malformed known learning family never falls through to an admin or write codec."""
    try:
        value = loads_strict(frame[FRAME_HEADER_BYTES:])
    except (CanonicalJsonError, ValueError, TypeError):
        raise WireError("invalid learning discriminator") from None
    if type(value) is not dict or type(value.get("verb")) is not str:
        raise WireError("invalid learning discriminator")
    if value["verb"].startswith("learn."):
        return plw.decode_learning_request(frame)
    return None


def _paper_unavailable(request: papw.PaperAccountRequestV2) -> papw.PaperAccountRefusedV2:
    return papw.PaperAccountRefusedV2(
        v=2,
        request_id=request.request_id,
        verb="refused",
        book="PAPER",
        query_sha256=request.query_sha256(),
        code="SOURCE_UNAVAILABLE",
    )


def _paper_request(frame: bytes) -> papw.PaperAccountRequestV2 | None:
    """Only V2/PAPER snapshot is new; original V1 snapshot stays on its original route."""
    try:
        value = loads_strict(frame[FRAME_HEADER_BYTES:])
    except (CanonicalJsonError, ValueError, TypeError):
        raise WireError("invalid PAPER account discriminator") from None
    if type(value) is not dict or type(value.get("verb")) is not str:
        raise WireError("invalid PAPER account discriminator")
    if value["verb"] != admin_wire.AdminVerb.ACCOUNT_SNAPSHOT.value:
        return None
    version = value.get("v")
    if type(version) is int and version == 1:
        return None
    if (
        type(version) is not int
        or version != papw.PAPER_ACCOUNT_WIRE_VERSION
        or value.get("book") != "PAPER"
    ):
        raise WireError("invalid PAPER account discriminator")
    return papw.decode_paper_account_request(frame)


def _account_unavailable(request: paw.AccountReadRequestV2) -> paw.AccountReadRefusedV2:
    return paw.AccountReadRefusedV2(
        v=2,
        request_id=request.request_id,
        verb="refused",
        code=admin_wire.PortalRefusalCode.UNAVAILABLE,
        detail="SOURCE_UNAVAILABLE",
    )


class PortalAccountDispatcher:
    """Actual account API and its existing Core Writer clock; one finite read deadline."""

    def __init__(self, api: PortalAccountReadApi, *, request_wait_ns: int) -> None:
        if type(request_wait_ns) is not int or not 0 < request_wait_ns <= 2**63 - 1:
            raise ValueError("the account request needs its registered finite wait")
        self._api = api
        self._clock = api.repository.owner.clock
        self._request_wait_ns = request_wait_ns
        self._closed = False

    def close(self) -> None:
        """Withdraw this read lifetime; an in-flight result cannot restore it."""
        self._closed = True

    def _current(self) -> bool:
        return not self._closed

    async def handle_account_v2(
        self, uid: int, request: paw.AccountReadRequestV2
    ) -> paw.AccountReadResponseV2:
        if not self._current():
            return _account_unavailable(request)
        admitted = self._clock.monotonic_ns()
        if type(admitted) is not int or admitted < 0:
            return _account_unavailable(request)
        deadline = admitted + self._request_wait_ns
        reply = await self._api.handle(uid, request, deadline_ns=deadline)
        finished = self._clock.monotonic_ns()
        if type(finished) is int and admitted <= finished < deadline and self._current():
            return reply
        return _account_unavailable(request)


def _account_request(frame: bytes) -> paw.AccountReadRequestV2 | None:
    """Select the account family before decoding; malformed known shapes cannot fall through."""
    try:
        value = loads_strict(frame[FRAME_HEADER_BYTES:])
    except (CanonicalJsonError, ValueError, TypeError):
        raise WireError("invalid account discriminator") from None
    if type(value) is not dict:
        raise WireError("invalid account discriminator")
    verb = value.get("verb")
    if type(verb) is not str:
        raise WireError("invalid account discriminator")
    legacy = (
        type(value.get("v")) is int
        and value["v"] == 1
        and verb
        in {
            admin_wire.AdminVerb.ACCOUNT_SNAPSHOT.value,
            admin_wire.AdminVerb.ACCOUNT_SUBSCRIBE.value,
        }
    )
    if verb.startswith("account.") and not legacy:
        return paw.decode_account_request(frame)
    return None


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


def _paper_subscription_request(frame: bytes) -> pew.PaperAccountSubscribeV2 | None:
    try:
        document = loads_strict(frame[FRAME_HEADER_BYTES:])
    except (CanonicalJsonError, ValueError) as error:
        raise WireError("PAPER subscription document refused") from error
    if not isinstance(document, dict) or document.get("verb") != "account.subscribe":
        return None
    version = document.get("v")
    if type(version) is int and version == 1:
        return None
    return pew.decode_paper_subscribe(frame)


class CoreServer:
    """One owner, one event loop. start/close never start/stop the supplied hub."""

    def __init__(  # noqa: PLR0913 -- Explicit original owners for the separate closed read families.
        self,
        hub: PublicMarketHub,
        health: Callable[[], CoreHealth],
        *,
        path: Path,
        socket_gid: int,
        allowed_uids: frozenset[int] = CORE_PEER_UIDS,
        admin: AdminHandler | None = None,
        portal_paper: PortalPaperHandler | None = None,
        portal_paper_events: PortalPaperEventsHandler | None = None,
        portal_accounts: PortalAccountHandler | None = None,
        portal_learning: PortalLearningHandler | None = None,
        portal_recovery: PortalRecoveryHandler | None = None,
        portal_promotion: PortalPromotionHandler | None = None,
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
        self._brain_admin: BrainAdmin | None = None
        self._hub = hub
        self._health = health
        self._path = path
        self._gid = socket_gid
        self._allowed = allowed_uids
        self._admin = admin
        self._portal_paper = portal_paper
        self._portal_paper_events = portal_paper_events
        self._portal_accounts = portal_accounts
        self._portal_learning = portal_learning
        self._portal_recovery = portal_recovery
        self._portal_promotion = portal_promotion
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
        self._before_disposal: Callable[[], Awaitable[None]] | None = None
        self._dependents_registered = False

    def bind_portal_paper_events(self, handler: PortalPaperEventsHandler) -> None:
        if self._start_attempted or self._closing or self._portal_paper_events is not None:
            raise RuntimeError("PAPER event handler already bound, started or closed")
        self._portal_paper_events = handler

    def bind_portal_paper(self, handler: PortalPaperHandler) -> None:
        if self._portal_paper is not None or self._closing or self._start_attempted:
            raise ValueError("the PAPER account read owner must bind once before start")
        self._portal_paper = handler

    def bind_portal_accounts(self, handler: PortalAccountHandler) -> None:
        if self._portal_accounts is not None or self._closing or self._start_attempted:
            raise ValueError("the account read owner must bind once before start")
        self._portal_accounts = handler

    def bind_portal_learning(self, handler: PortalLearningHandler) -> None:
        if self._portal_learning is not None or self._closing or self._start_attempted:
            raise ValueError("the learning read owner must bind once before start")
        self._portal_learning = handler

    def bind_portal_recovery(self, handler: PortalRecoveryHandler) -> None:
        if self._portal_recovery is not None or self._closing or self._start_attempted:
            raise ValueError("the recovery read owner must bind once before start")
        self._portal_recovery = handler

    def bind_portal_promotion(self, handler: PortalPromotionHandler) -> None:
        if self._portal_promotion is not None or self._closing or self._start_attempted:
            raise ValueError("the promotion read owner must bind once before start")
        self._portal_promotion = handler

    def bind_brain_admin(self, admin: BrainAdmin) -> None:
        if (
            type(self) is not CoreServer
            or type(admin) is not BrainAdmin
            or self._brain_admin is not None
            or self._closing
        ):
            raise ValueError("native Core brain admin owner required")
        self._brain_admin = admin

    async def _admin_frame(
        self,
        frame: bytes,
        identity: PeerIdentity,
        native: PeerSocket,
        writer: asyncio.StreamWriter,
        *,
        reader: asyncio.StreamReader | None = None,
    ) -> bool:
        if not aw.is_brain_frame(frame):
            return False
        # Public health peers0/1003 cannot enter this private path. The field
        # device_id is trusted only after the real kernel's fixed portalUID.
        if identity.uid != PORTAL_PEER_UID or peer_identity(native) != identity:
            return True
        request = aw.decode_request(frame)
        if isinstance(request, aw.AdminSignInSubscribeV2) and reader is not None:
            await self._signin_stream(reader, writer, native, identity, request)
            return True
        reply: aw.AdminReply
        if self._brain_admin is None:
            if request.v == 1:
                reply = aw.AdminRefused(
                    v=1,
                    request_id=request.request_id,
                    verb="brain.refused",
                    code="CAPABILITY_UNAVAILABLE",
                )
            else:
                reply = aw.AdminRefusedV2(
                    v=2,
                    request_id=request.request_id,
                    verb="brain.refused",
                    code="CAPABILITY_UNAVAILABLE",
                )
        else:
            reply = self._brain_admin.handle(request)
        if peer_identity(native) != identity:
            return True
        try:
            data = aw.encode_reply(reply)
        except aw.DiscussionFrameSizeError:
            if not isinstance(request, aw.AdminDiscussionReadV2):
                raise
            data = aw.encode_reply(
                aw.AdminRefusedV2(
                    v=2,
                    request_id=request.request_id,
                    verb="brain.refused",
                    code="CAPABILITY_UNAVAILABLE",
                )
            )
        writer.write(data)
        async with asyncio.timeout(WRITE_TIMEOUT_S):
            await writer.drain()
        return True

    def _signin_current(self, native: PeerSocket, identity: PeerIdentity) -> bool:
        return not self._closing and peer_identity(native) == identity

    async def _signin_send(
        self,
        writer: asyncio.StreamWriter,
        native: PeerSocket,
        identity: PeerIdentity,
        reply: aw.AdminSignInEventV2 | aw.AdminRefusedV2,
    ) -> bool:
        if not self._signin_current(native, identity):
            return False
        writer.write(aw.encode_reply(reply))
        async with asyncio.timeout(WRITE_TIMEOUT_S):
            await writer.drain()
        return self._signin_current(native, identity)

    @staticmethod
    async def _retire_signin_waits[T](
        disconnect: asyncio.Task[bytes],
        changed: asyncio.Task[T] | None,
    ) -> None:
        owned = (disconnect,) if changed is None else (disconnect, changed)
        for task in owned:
            if not task.done():
                task.cancel()
        results = await asyncio.gather(*owned, return_exceptions=True)
        failures = [
            result
            for result in results
            if isinstance(result, BaseException) and not isinstance(result, asyncio.CancelledError)
        ]
        if failures:
            first = failures[0]
            if len(failures) > 1:
                first.__cause__ = BaseExceptionGroup(
                    "Other private sign-in wait errors", failures[1:]
                )
            raise first

    async def _signin_stream(
        self,
        reader: asyncio.StreamReader,
        writer: asyncio.StreamWriter,
        native: PeerSocket,
        identity: PeerIdentity,
        request: aw.AdminSignInSubscribeV2,
    ) -> None:
        """Latest original sign-in facts; one wake has no queue or scalar command ownership."""
        disconnect = asyncio.create_task(reader.read(1))
        changed: asyncio.Task[bool] | None = None
        sequence = 0
        try:
            while not self._closing:
                if peer_identity(native) != identity:
                    return
                if disconnect.done():
                    disconnect.result()
                    return
                admin = self._brain_admin
                if admin is None:
                    await self._signin_send(
                        writer,
                        native,
                        identity,
                        aw.AdminRefusedV2(
                            v=2,
                            request_id=request.request_id,
                            verb="brain.refused",
                            code="CAPABILITY_UNAVAILABLE",
                        ),
                    )
                    return
                observed = admin.signin_observation(request)
                if isinstance(observed, aw.AdminRefusedV2):
                    await self._signin_send(writer, native, identity, observed)
                    return
                event = aw.AdminSignInEventV2(
                    v=2,
                    request_id=request.request_id,
                    verb="brain.signin.view",
                    projection="private-signin/v1",
                    provider_id=request.provider_id,
                    account_id=request.account_id,
                    session_id=request.session_id,
                    sequence=sequence,
                    as_of_utc_ns=observed.as_of_utc_ns,
                    code_submissions=observed.code_submissions,
                    signin=observed.signin,
                    terminal=observed.terminal,
                )
                wake, terminal = observed.changed, observed.terminal
                del observed
                try:
                    sent = await self._signin_send(writer, native, identity, event)
                finally:
                    del event
                if not sent or terminal:
                    return
                sequence += 1
                changed = asyncio.create_task(wake.wait())
                del wake
                done, _pending = await asyncio.wait(
                    (disconnect, changed), return_when=asyncio.FIRST_COMPLETED
                )
                if disconnect in done:
                    disconnect.result()
                    return
                changed.result()
                changed = None
        finally:
            await self._finish_signin_waits(disconnect, changed, sys.exception())

    async def _finish_signin_waits[T](
        self,
        disconnect: asyncio.Task[bytes],
        changed: asyncio.Task[T] | None,
        primary: BaseException | None,
    ) -> None:
        """Join completed results even if the caller cancels again during retirement."""
        cleanup = asyncio.create_task(self._retire_signin_waits(disconnect, changed))
        cancelled = False
        try:
            while not cleanup.done():
                try:
                    await asyncio.shield(cleanup)
                except asyncio.CancelledError:
                    cancelled = True
            cleanup.result()
        except BaseException as error:
            if primary is None:
                raise
            if error is not primary:
                prior = primary.__cause__
                primary.__cause__ = (
                    error
                    if prior is None
                    else BaseExceptionGroup(
                        "Private sign-in cleanup and original cause", [prior, error]
                    )
                )
                primary.add_note("Private sign-in wait cleanup: " + type(error).__name__)
        if cancelled and primary is None:
            raise asyncio.CancelledError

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

    def before_disposal(self, callback: Callable[[], Awaitable[None]]) -> None:
        """Retain dependent owners until they quiesce, before disposing shared safety."""
        if not callable(callback):
            raise TypeError("dependent cleanup must be callable")
        if self._closing or self._start_attempted or self._dependents_registered:
            raise RuntimeError("dependent cleanup already registered, started or closed")
        self._before_disposal, self._dependents_registered = callback, True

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
        if type(self) is BrainServer:
            async with self._close_lock:
                await self._close_owned()
            return
        self._closing = True  # Stop admission before RAM revocation or consumer cancellation.
        if self._cleanup_task is None:
            self._cleanup_task = asyncio.create_task(self._finish_close())
            self._cleanup_task.add_done_callback(self._observe_cleanup)
        await asyncio.shield(self._cleanup_task)  # Once: the caller's deadline is authoritative.

    @staticmethod
    def _observe_cleanup(task: asyncio.Task[None]) -> None:
        if not task.cancelled():
            task.exception()  # Retain task/error/debt without an unobserved-task warning.

    async def _finish_close(self) -> None:
        before, self._before_shutdown = self._before_shutdown, None
        if before is not None:
            before()
        await self._close_owned()
        dependent, self._before_disposal = self._before_disposal, None
        if dependent is not None:
            await dependent()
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

    async def _serve(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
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
            paper_subscription = _paper_subscription_request(frame)
            if paper_subscription is not None:
                await self._answer_paper_events(reader, writer, identity, native, paper_subscription)
                return
            if await self._portal_read_frame(frame, writer, identity, native):
                return
            if await self._admin_frame(frame, identity, native, writer, reader=reader):
                return
            try:
                request = decode_request(frame)
            except WireError:
                admin = admin_wire.decode_request(frame)
                await self._answer_admin(writer, identity.uid, admin)
                return
            request_id = request.request_id
            await self._public_request(reader, writer, request)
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

    async def _paper_events_refused(
        self, writer: asyncio.StreamWriter, native: PeerSocket, identity: PeerIdentity,
        request: pew.PaperAccountSubscribeV2, code: admin_wire.RefusalCode,
    ) -> None:
        if not self._account_current(native, identity):
            return
        reply = admin_wire.RefusedReply(
            v=1, request_id=request.request_id, verb="refused", code=code
        )
        writer.write(admin_wire.encode_reply(reply))
        async with asyncio.timeout(WRITE_TIMEOUT_S):
            await writer.drain()

    async def _answer_paper_events(
        self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter,
        identity: PeerIdentity, native: PeerSocket, request: pew.PaperAccountSubscribeV2,
    ) -> None:
        if not self._account_current(native, identity):
            return
        rule = admin_wire.rule_of(admin_wire.AdminVerb.ACCOUNT_SUBSCRIBE.value)
        if rule.kind is not admin_wire.VerbKind.READ or identity.uid not in rule.peers:
            await self._paper_events_refused(
                writer, native, identity, request, admin_wire.RefusalCode.PEER_REFUSED
            )
            return
        handler = self._portal_paper_events
        if handler is None:
            await self._paper_events_refused(
                writer, native, identity, request, admin_wire.RefusalCode.UNAVAILABLE
            )
            return
        disconnect = asyncio.create_task(reader.read(1))
        changed: asyncio.Task[admin_wire.AccountUpdate] | None = None
        sequence = 0
        try:
            async with handler.open_paper_events(identity.uid, request) as source:
                while self._account_current(native, identity):
                    changed = asyncio.create_task(source.next())
                    done, _pending = await asyncio.wait(
                        (disconnect, changed), return_when=asyncio.FIRST_COMPLETED
                    )
                    if disconnect in done:
                        disconnect.result()
                        return
                    reply = changed.result()
                    changed = None
                    if not self._account_current(native, identity):
                        return
                    pew.paper_update_generation(request, reply, expected_seq=sequence)
                    writer.write(admin_wire.encode_reply(reply))
                    async with asyncio.timeout(WRITE_TIMEOUT_S):
                        await writer.drain()
                    sequence += 1
        finally:
            await self._finish_signin_waits(disconnect, changed, sys.exception())

    async def _portal_read_frame(
        self,
        frame: bytes,
        writer: asyncio.StreamWriter,
        identity: PeerIdentity,
        native: PeerSocket,
    ) -> bool:
        paper = _paper_request(frame)
        if paper is not None:
            await self._answer_portal_paper(writer, identity, native, paper)
            return True
        account = _account_request(frame)
        if account is not None:
            await self._answer_portal_accounts(writer, identity, native, account)
            return True
        learning = _learning_request(frame)
        if learning is not None:
            await self._answer_portal_learning(writer, identity, native, learning)
            return True
        recovery = _recovery_request(frame)
        if recovery is not None:
            await self._answer_portal_recovery(writer, identity, native, recovery)
            return True
        promotion = _promotion_request(frame)
        if promotion is not None:
            await self._answer_portal_promotion(writer, identity, native, promotion)
            return True
        return False

    async def _public_request(
        self,
        reader: asyncio.StreamReader,
        writer: asyncio.StreamWriter,
        request: CoreRequest,
    ) -> None:
        request_id = request.request_id
        if isinstance(request, HealthRequest):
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
            await self._send(
                writer,
                HealthReply(
                    v=1,
                    request_id=request_id,
                    verb="health",
                    health=self._health(),
                    market=market,
                ),
            )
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
        elif isinstance(request, TradeUniverseRequest):
            try:
                page = self._hub.trade_universe(
                    after=request.after, revision=request.revision, limit=request.limit
                )
            except ValueError as error:
                if error.args != ("TRADE_PAGE_REVISION_CHANGED",):
                    raise
                await self._refuse(writer, request_id, "PAGE_REVISION_CHANGED")
                return
            await self._send(writer, fit_trade_universe_reply(request_id, page))
        elif isinstance(request, TradeDetailRequest):
            await self._send(
                writer,
                TradeDetailReply(
                    v=1,
                    request_id=request_id,
                    verb="trade.detail",
                    symbol=request.symbol,
                    detail=self._hub.trade_detail(request.symbol),
                ),
            )
        else:
            await self._stream(reader, writer, request)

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

    async def _answer_portal_paper(
        self,
        writer: asyncio.StreamWriter,
        identity: PeerIdentity,
        native: PeerSocket,
        request: papw.PaperAccountRequestV2,
    ) -> None:
        if not self._account_current(native, identity):
            return
        rule = admin_wire.rule_of(admin_wire.AdminVerb.ACCOUNT_SNAPSHOT.value)
        handler = self._portal_paper
        if rule is None or rule.kind is not admin_wire.VerbKind.READ:
            reply: papw.PaperAccountResponseV2 = _paper_unavailable(request)
        elif identity.uid not in rule.peers:
            reply = papw.PaperAccountRefusedV2(
                v=2,
                request_id=request.request_id,
                verb="refused",
                book="PAPER",
                query_sha256=request.query_sha256(),
                code="PEER_REFUSED",
            )
        elif handler is None:
            reply = _paper_unavailable(request)
        else:
            reply = await handler.handle_paper_v2(identity.uid, request)
        papw.validate_paper_account_response(request, reply)
        encoded = papw.encode_paper_account_reply(reply)
        if not self._account_current(native, identity):
            return
        writer.write(encoded)
        async with asyncio.timeout(WRITE_TIMEOUT_S):
            await writer.drain()

    async def _answer_portal_accounts(
        self,
        writer: asyncio.StreamWriter,
        identity: PeerIdentity,
        native: PeerSocket,
        request: paw.AccountReadRequestV2,
    ) -> None:
        if not self._account_current(native, identity):
            return
        peers = admin_wire.PORTAL_VERB_SPECS[admin_wire.PortalVerb.ACCOUNT_INCOME].peers
        handler = self._portal_accounts
        if identity.uid not in peers:
            reply: paw.AccountReadResponseV2 = paw.AccountReadRefusedV2(
                v=2,
                request_id=request.request_id,
                verb="refused",
                code=admin_wire.PortalRefusalCode.PEER_REFUSED,
                detail="PEER_REFUSED",
            )
        elif handler is None:
            reply = _account_unavailable(request)
        else:
            reply = await handler.handle_account_v2(identity.uid, request)
        paw.validate_account_response(request, reply)
        encoded = paw.encode_account_reply(reply)
        if not self._account_current(native, identity):
            return
        writer.write(encoded)
        async with asyncio.timeout(WRITE_TIMEOUT_S):
            await writer.drain()

    def _account_current(self, native: PeerSocket, identity: PeerIdentity) -> bool:
        return not self._closing and peer_identity(native) == identity

    async def _answer_portal_learning(
        self,
        writer: asyncio.StreamWriter,
        identity: PeerIdentity,
        native: PeerSocket,
        request: plw.LearningReadRequestV2,
    ) -> None:
        if not self._account_current(native, identity):
            return
        peers = admin_wire.PORTAL_VERB_SPECS[admin_wire.PortalVerb.LEARN_STATUS].peers
        handler = self._portal_learning
        if identity.uid not in peers:
            reply: plw.LearningReadResponseV2 = plw.LearningReadRefusedV2(
                v=2,
                request_id=request.request_id,
                verb="refused",
                code=admin_wire.PortalRefusalCode.PEER_REFUSED,
                detail="PEER_REFUSED",
            )
        elif handler is None:
            reply = _learning_unavailable(request)
        else:
            reply = await handler.handle_learning_v2(identity.uid, request)
        plw.validate_learning_response(request, reply)
        encoded = plw.encode_learning_reply(reply)
        if not self._account_current(native, identity):
            return
        writer.write(encoded)
        async with asyncio.timeout(WRITE_TIMEOUT_S):
            await writer.drain()

    async def _answer_portal_recovery(
        self,
        writer: asyncio.StreamWriter,
        identity: PeerIdentity,
        native: PeerSocket,
        request: prw.RecoveryReadRequestV2,
    ) -> None:
        if not self._account_current(native, identity):
            return
        peers = admin_wire.PORTAL_VERB_SPECS[admin_wire.PortalVerb.RECOVERY_OBSERVATIONS].peers
        handler = self._portal_recovery
        if identity.uid not in peers:
            reply: prw.RecoveryReadResponseV2 = prw.RecoveryReadRefusedV2(
                v=2,
                request_id=request.request_id,
                verb="refused",
                request_verb="recovery.observations",
                book="PAPER",
                code=admin_wire.PortalRefusalCode.PEER_REFUSED,
                detail="PEER_REFUSED",
            )
        elif handler is None:
            reply = _recovery_unavailable(request)
        else:
            reply = await handler.handle_recovery_v2(identity.uid, request)
        prw.validate_recovery_response(request, reply)
        encoded = prw.encode_recovery_reply(reply)
        if not self._account_current(native, identity):
            return
        writer.write(encoded)
        async with asyncio.timeout(WRITE_TIMEOUT_S):
            await writer.drain()

    async def _answer_portal_promotion(
        self,
        writer: asyncio.StreamWriter,
        identity: PeerIdentity,
        native: PeerSocket,
        request: ppw.PromotionReadRequestV2,
    ) -> None:
        if not self._account_current(native, identity):
            return
        peers = admin_wire.PORTAL_VERB_SPECS[admin_wire.PortalVerb.PROMOTION_CATALOGUE].peers
        handler = self._portal_promotion
        if identity.uid not in peers:
            reply: ppw.PromotionReadResponseV2 = ppw.PromotionReadRefusedV2(
                v=2,
                request_id=request.request_id,
                verb="refused",
                request_verb="promotion.catalogue",
                code=admin_wire.PortalRefusalCode.PEER_REFUSED,
                detail="PEER_REFUSED",
            )
        elif handler is None:
            reply = _promotion_unavailable(request)
        else:
            reply = await handler.handle_promotion_v2(identity.uid, request)
        ppw.validate_promotion_response(request, reply)
        encoded = ppw.encode_promotion_reply(reply)
        if not self._account_current(native, identity):
            return
        writer.write(encoded)
        async with asyncio.timeout(WRITE_TIMEOUT_S):
            await writer.drain()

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
        if request.details:
            await self._trade_stream(reader, writer, request)
            return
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

    @staticmethod
    async def _retire_trade_stream(
        subscriptions: tuple[EventSubscription, ...],
        borrows: tuple[PublicTradeBorrow, ...],
        disconnect: asyncio.Task[bytes] | None,
        pending: tuple[asyncio.Task[MarketEvent], ...],
    ) -> None:
        errors: list[BaseException] = []
        for subscription in subscriptions:
            try:
                subscription.close()
            except BaseException as error:  # noqa: BLE001 -- Join every actual owned resource before reraising the first error.
                errors.append(error)
        owned = (*pending, *((disconnect,) if disconnect is not None else ()))
        for task in owned:
            task.cancel()
        if owned:
            results = await asyncio.gather(*owned, return_exceptions=True)
            for task, result in zip(owned, results, strict=True):
                if (
                    isinstance(result, BaseException)
                    and not isinstance(result, asyncio.CancelledError | FeedClosedError)
                    and (task is not disconnect or not isinstance(result, OSError))
                ):
                    errors.append(result)
        for borrow in reversed(borrows):
            try:
                borrow.close()
            except BaseException as error:  # noqa: BLE001 -- A real close fault cannot strand the other actual borrower handles.
                errors.append(error)
        if errors:
            primary = errors[0]
            if len(errors) > 1:
                primary.__cause__ = BaseExceptionGroup(
                    "Other Trade stream retirement errors", errors[1:]
                )
            raise primary

    async def _trade_stream(  # noqa: C901, PLR0912, PLR0915 -- One native request owns two bounded feeds and their physical borrower retirement.
        self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter, request: SubscribeRequest
    ) -> None:
        borrows: list[PublicTradeBorrow] = []
        subscriptions: list[EventSubscription] = []
        pending: dict[asyncio.Task[MarketEvent], EventSubscription] = {}
        disconnect: asyncio.Task[bytes] | None = None
        primary: BaseException | None = None
        selected = frozenset(request.symbols)
        try:
            borrows.extend(self._hub.borrow_trade_detail(symbol) for symbol in request.symbols)
            subscriptions.append(
                self._hub.subscribe_events(
                    _SUBSCRIBED_KINDS - {MarketEventKind.UNIVERSE},
                    request.symbols,
                    EVENT_QUEUE_LENGTH,
                    FeedPolicy.DROP_OLDEST_COUNTED,
                )
            )
            subscriptions.append(
                self._hub.subscribe_events(
                    (MarketEventKind.DISPLAY, MarketEventKind.UNIVERSE),
                    None,
                    EVENT_QUEUE_LENGTH,
                    FeedPolicy.DROP_OLDEST_COUNTED,
                )
            )
            await self._send(
                writer, Subscribed(v=1, request_id=request.request_id, verb="market.subscribe")
            )
            disconnect = asyncio.create_task(reader.read(1))
            for subscription in subscriptions:
                pending[asyncio.create_task(subscription.get())] = subscription
            sequence = 0
            while True:
                done, _ = await asyncio.wait(
                    (disconnect, *pending), return_when=asyncio.FIRST_COMPLETED
                )
                if disconnect in done:
                    return
                for task in tuple(pending):
                    if task not in done:
                        continue
                    subscription = pending.pop(task)
                    event = task.result()
                    change = event.display
                    row = None
                    if event.kind is MarketEventKind.DISPLAY:
                        # The actual Event constructor already binds its typed display payload.
                        change = cast("td.TradeDisplayChange", change)
                        if change.kind is not td.TradeDisplayKind.TICKER24H:
                            if change.symbol not in selected:
                                pending[asyncio.create_task(subscription.get())] = subscription
                                continue
                            detail = self._hub.trade_detail(change.symbol)
                            if (
                                detail is None
                                and change.kind is not td.TradeDisplayKind.UNAVAILABLE
                            ):
                                pending[asyncio.create_task(subscription.get())] = subscription
                                continue
                            if detail is not None:
                                row = MarketRow(
                                    symbol=detail.record.symbol,
                                    snapshot=detail.snapshot,
                                    verdict=detail.verdict,
                                )
                    else:
                        row = None if event.symbol is None else self._row(event.symbol)
                    global_verdict = self._hub.view.global_verdict()
                    as_of = self._hub.health().as_of_mono_ns
                    counts = tuple(item.counters for item in subscriptions)
                    sequence += 1
                    if change is not None:
                        update = MarketUpdate(
                            v=1,
                            request_id=request.request_id,
                            verb="market.update",
                            sequence=sequence,
                            kind="DISPLAY",
                            as_of_mono_ns=as_of,
                            row=row,
                            global_verdict=global_verdict,
                            dropped=sum(item.dropped for item in counts),
                            conflated=sum(item.conflated for item in counts),
                            rejected=sum(item.rejected for item in counts),
                            display=change,
                        )
                    else:
                        kind = event.kind.value
                        update = MarketUpdate(
                            v=1,
                            request_id=request.request_id,
                            verb="market.update",
                            sequence=sequence,
                            kind=cast("EventKind", kind),
                            as_of_mono_ns=as_of,
                            row=row,
                            global_verdict=global_verdict,
                            dropped=sum(item.dropped for item in counts),
                            conflated=sum(item.conflated for item in counts),
                            rejected=sum(item.rejected for item in counts),
                        )
                    await self._send(writer, update)
                    pending[asyncio.create_task(subscription.get())] = subscription
        except BaseException as error:
            primary = error
            raise
        finally:
            cleanup = asyncio.create_task(
                self._retire_trade_stream(
                    tuple(subscriptions), tuple(borrows), disconnect, tuple(pending)
                )
            )
            cancelled = False
            try:
                while not cleanup.done():
                    try:
                        await asyncio.shield(cleanup)
                    except asyncio.CancelledError:
                        cancelled = True
                cleanup.result()
            except BaseException as error:
                if primary is None:
                    raise
                previous = primary.__cause__
                primary.__cause__ = (
                    error
                    if previous is None
                    else BaseExceptionGroup("Trade stream and retirement causes", [previous, error])
                )
            if cancelled and primary is None:
                raise asyncio.CancelledError


BRAIN_PARENT_MODE: Final = 0o710
BRAIN_FRAMES_PER_SECOND: Final = 10
BRAIN_NS_PER_SECOND: Final = 1_000_000_000


class BrainPeerSocket(PeerSocket, Protocol):
    @property
    def family(self) -> int: ...
    def fileno(self) -> int: ...


def _brain_peer(writer: asyncio.StreamWriter) -> tuple[int, int, int, int, int]:
    raw = cast("BrainPeerSocket | None", writer.get_extra_info("socket"))
    if raw is None or raw.family != socket.AF_UNIX:
        raise RuntimeRefusedError("NATIVE_UNIX_PEER_REQUIRED")
    pid, uid, gid = _PEER.unpack(raw.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, _PEER.size))
    info = os.fstat(raw.fileno())
    # PID0 can be a genuine peer outside this PID namespace; native UID is identity.
    if pid < 0 or uid < 0 or gid < 0 or not stat.S_ISSOCK(info.st_mode):
        raise RuntimeRefusedError("NATIVE_UNIX_PEER_REQUIRED")
    return pid, uid, gid, info.st_dev, info.st_ino


class _BrainChannel:
    def __init__(
        self,
        server: "BrainServer",
        writer: asyncio.StreamWriter,
        stamp: tuple[int, int, int, int, int],
    ) -> None:
        self.server, self.writer, self.stamp = server, writer, stamp
        self.times: deque[int] = deque()
        self.previous: int | None = None
        self.lock = asyncio.Lock()

    def current(self) -> None:
        if (
            self.server.closing
            or self.writer.is_closing()
            or _brain_peer(self.writer) != self.stamp
        ):
            raise RuntimeRefusedError("RUNNER_CONNECTION_CHANGED")

    def take(self) -> None:
        now = self.server.runtime.clock.monotonic_ns()
        if type(now) is not int or now < 0 or (self.previous is not None and now < self.previous):
            raise RuntimeRefusedError("BRAIN_CLOCK_REFUSED")
        self.previous = now
        while self.times and now - self.times[0] >= BRAIN_NS_PER_SECOND:
            self.times.popleft()
        if len(self.times) >= BRAIN_FRAMES_PER_SECOND:
            raise RuntimeRefusedError("FRAME_RATE_EXCEEDED")
        self.times.append(now)

    async def write(self, data: bytes) -> None:
        async with self.lock:
            self.current()
            self.take()
            self.writer.write(data)
            async with asyncio.timeout(self.server.seconds):
                await self.writer.drain()
            self.current()

    async def send(self, frame: bw.LinkFrame) -> None:
        if type(frame) is not bw.LinkFrame or frame.verb not in bw.LINK_VERBS_TO_RUNNER:
            raise RuntimeRefusedError("RUNNER_VERB_REFUSED")
        await self.write(bw.encode_frame(frame))


class BrainServer(CoreServer):
    """Separate B7 listener with native brn identity and exact HELLO acknowledgement.

    Reuses L8 bind/stale-check/close/unlink and its existing0660 socket mode.
    Narrower ROOT decision: parent0710 and native brainrun group; no world
    fallback. Production factory separately verifies actual CoreUID/membership.
    B1 limits each frame before read; the inherited reader watermark is not a
    frame-size maximum (readexactly supports bodies beyond its watermark).
    """

    class InstallationOwner(Protocol):
        @property
        def runtime(self) -> BrainRuntime: ...

        async def before_attach(self, hello: bw.RunnerHello) -> None: ...

    def __init__(self, runtime: BrainRuntime, *, path: Path, socket_gid: int) -> None:
        if (
            type(runtime) is not BrainRuntime
            or not path.is_absolute()
            or path.name != "brain.sock"
            or type(socket_gid) is not int
            or socket_gid < 0
        ):
            raise ValueError("BRAIN_SERVER_OWNER_REQUIRED")
        self.runtime = runtime
        self.seconds = runtime.settings.frame_timeout_ms / 1000
        self._path, self._gid = path, socket_gid
        self._allowed = frozenset(RUNNER_UID_OF.values())
        self._server = None
        self._tasks = set()
        self._writers = set()
        self._inode = None
        self._closing = False
        self._close_lock = asyncio.Lock()
        self._peers: set[int] = set()
        self._installation: BrainServer.InstallationOwner | None = None
        self._connections: dict[int, tuple[Session, _BrainChannel, asyncio.Task[None]]] = {}
        self._retirements: set[asyncio.Task[None]] = set()
        self._cleanups: set[asyncio.Task[None]] = set()
        self._current_status_owner: CurrentStatusOwner | None = None

    def bind_current_status(self, owner: CurrentStatusOwner) -> None:
        if (
            type(owner) is not CurrentStatusOwner
            or owner.runtime is not self.runtime
            or self._current_status_owner is not None
            or self._server is not None
            or self._tasks
            or self._writers
            or self._closing
        ):
            raise RuntimeRefusedError("CORE_CURRENT_STATUS_OWNER_REQUIRED")
        CurrentStatusOwner.check_binding(owner)
        self._current_status_owner = owner

    def bind_installation(self, owner: "BrainServer.InstallationOwner") -> None:
        if (
            owner.runtime is not self.runtime
            or self._installation is not None
            or self._server is not None
            or self._tasks
            or self._writers
            or self._closing
        ):
            raise RuntimeRefusedError("CORE_INSTALLATION_OWNER_REQUIRED")
        self._installation = owner

    def _owned_connection(
        self, session: Session
    ) -> tuple[Session, _BrainChannel, asyncio.Task[None]]:
        record = self._connections.get(session.peer_uid)
        if (
            record is None
            or record[0] is not session
            or type(session.channel) is not _BrainChannel
            or record[1] is not session.channel
            or record[1].server is not self
            or record[1].writer not in self._writers
            or record[2] not in self._tasks
            or record[2].done()
            or self.runtime._sessions.get(session.provider_id) is not session  # noqa: SLF001 -- Same Core owner; cleanup must not depend on available.
        ):
            raise RuntimeRefusedError("BRAIN_SESSION_RETIREMENT_REFUSED")
        record[1].current()  # Actual native socket stamp, never a caller UID label.
        if record[1].stamp[1] != session.peer_uid:
            raise RuntimeRefusedError("BRAIN_SESSION_RETIREMENT_REFUSED")
        return record

    def installation_quiescent(
        self, sessions: tuple[Session, ...], *, owner: "BrainServer.InstallationOwner"
    ) -> bool:
        if self._installation is None or owner is not self._installation:
            raise RuntimeRefusedError("CORE_INSTALLATION_OWNER_REQUIRED")
        records = tuple(self._owned_connection(session) for session in sessions)
        return all(not channel.lock.locked() for _session, channel, _task in records)

    def installation_retired(
        self, providers: frozenset[ProviderId], *, owner: "BrainServer.InstallationOwner"
    ) -> bool:
        """Exact target native registries; an empty Runtime map is insufficient."""
        if self._installation is None or owner is not self._installation:
            raise RuntimeRefusedError("CORE_INSTALLATION_OWNER_REQUIRED")
        return not (
            self._retirements
            or self._cleanups
            or any(
                session.provider_id in providers
                for session, _channel, _task in self._connections.values()
            )
            or any(RUNNER_UID_OF[provider] in self._peers for provider in providers)
            or any(provider in self.runtime._sessions for provider in providers)  # noqa: SLF001 -- Same constructor-bound native owner, never caller DATA.
        )

    async def _retire_connection(
        self, record: tuple[Session, _BrainChannel, asyncio.Task[None]]
    ) -> None:
        session, channel, task = record
        await _close_writer(channel.writer)
        try:
            async with asyncio.timeout(CLOSE_TIMEOUT_S):
                await asyncio.shield(task)
        except TimeoutError:
            channel.writer.transport.abort()
            task.cancel()
            try:
                async with asyncio.timeout(CLOSE_TIMEOUT_S):
                    await asyncio.shield(task)
            except TimeoutError:
                raise RuntimeRefusedError("BRAIN_SESSION_RETIREMENT_UNCONFIRMED") from None
            except asyncio.CancelledError:
                if not task.done():
                    raise
        except asyncio.CancelledError:
            if not task.done():
                raise
        if (
            not task.done()
            or self._connections.get(session.peer_uid) is record
            or channel.writer in self._writers
            or self.runtime._sessions.get(session.provider_id) is session  # noqa: SLF001 -- Exact old session identity only.
        ):
            raise RuntimeRefusedError("BRAIN_SESSION_RETIREMENT_UNCONFIRMED")

    async def retire_installation_sessions(
        self, sessions: tuple[Session, ...], *, owner: "BrainServer.InstallationOwner"
    ) -> None:
        if self._installation is None or owner is not self._installation:
            raise RuntimeRefusedError("CORE_INSTALLATION_OWNER_REQUIRED")
        # Validate every target before closing any writer, including foreign/stale refs.
        records = tuple(self._owned_connection(session) for session in sessions)
        if any(channel.lock.locked() for _session, channel, _task in records):
            raise RuntimeRefusedError("BRAIN_SESSION_RETIREMENT_BUSY")
        if not records:
            return

        async def retire() -> None:
            results = await asyncio.gather(
                *(self._retire_connection(record) for record in records), return_exceptions=True
            )
            failures = [result for result in results if isinstance(result, BaseException)]
            if failures:
                raise RuntimeRefusedError("BRAIN_SESSION_RETIREMENT_UNCONFIRMED") from failures[0]

        task = asyncio.create_task(retire())
        self._retirements.add(task)
        cancelled = False
        try:
            while not task.done():
                try:
                    await asyncio.shield(task)
                except asyncio.CancelledError:
                    cancelled = True
            task.result()
        finally:
            if task.done():
                self._retirements.discard(task)
        if cancelled:
            raise asyncio.CancelledError

    async def close(self) -> None:
        if self._retirements:
            await asyncio.gather(*tuple(self._retirements), return_exceptions=True)
        await super().close()
        if self._cleanups:
            await asyncio.gather(*tuple(self._cleanups), return_exceptions=True)
        if self._connections:
            raise RuntimeRefusedError("BRAIN_SESSION_RETIREMENT_UNCONFIRMED")

    @property
    def closing(self) -> bool:
        return self._closing

    def _parent(self) -> None:
        super()._parent()
        info = self._path.parent.lstat()
        if info.st_gid != self._gid or stat.S_IMODE(info.st_mode) != BRAIN_PARENT_MODE:
            raise ValueError("native brainrun parent0710 required")

    async def _hello_frame(self, reader: asyncio.StreamReader) -> bytes:
        async with asyncio.timeout(self.seconds):
            header = await reader.readexactly(bw.FRAME_HEADER_BYTES)
            size = bw.frame_length(header)
            return header + await reader.readexactly(size)

    async def _next_frame(self, reader: asyncio.StreamReader) -> bytes | None:
        try:
            first = await reader.read(1)
        except ConnectionResetError:
            # Linux resets the reader when a peer closes with Core frames unread.
            first = b""
        if not first:
            # The runner left between whole frames: a detach, not a refused frame.
            return None
        # Start one whole-frame deadline with the first byte, never reset at body.
        async with asyncio.timeout(self.seconds):
            header = first + await reader.readexactly(bw.FRAME_HEADER_BYTES - 1)
            size = bw.frame_length(header)
            return header + await reader.readexactly(size)

    def _application(self, session: Session, body: object) -> None:
        if type(body) is bw.BrainCallResult:
            self.runtime.receive(session, body)
        elif type(body) in {bw.AccountOperationReportV1, bw.AccountOperationLookupReportV1}:
            self.runtime.account_operation_report(
                session,
                cast("bw.AccountOperationReportV1 | bw.AccountOperationLookupReportV1", body),
            )
        elif type(body) is bw.AccountStatusReportV1:
            self.runtime.account_status(session, body)
        elif type(body) is bw.AccountStatusReportV2:
            self.runtime.account_current_status(session, body)
        elif type(body) is bw.ProviderStatusReport:
            self.runtime.status(session, body)
        elif type(body) is bw.SignInEvent:
            self.runtime.signin_event(session, body)
        else:
            # install.event stays refused until the B10 release owner exists.
            raise RuntimeRefusedError("APPLICATION_CAPABILITY_UNAVAILABLE")

    async def _admit_hello(
        self, uid: int, hello: bw.RunnerHello, channel: _BrainChannel
    ) -> Session:
        if self._installation is not None:
            async with asyncio.timeout(self.seconds):
                await self._installation.before_attach(hello)
            channel.current()
        task = asyncio.current_task()
        if task is None or task not in self._tasks or channel.writer not in self._writers:
            raise RuntimeRefusedError("BRAIN_SESSION_OWNER_REQUIRED")
        session = self.runtime.attach(uid, hello, channel)
        self._connections[uid] = session, channel, task
        return session

    async def _serve(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        session: Session | None = None
        uid: int | None = None
        claimed = False
        try:
            stamp = _brain_peer(writer)
            uid = stamp[1]
            if uid not in self._allowed or uid in self._peers:
                self.runtime.security(SecurityEventKind.PEER_REFUSED, uid=uid)
                return
            self._peers.add(uid)
            claimed = True  # Claim before reading HELLO; a second socket cannot queue here.
            channel = _BrainChannel(self, writer, stamp)
            first = await self._hello_frame(reader)
            channel.current()
            channel.take()
            hello = bw.decode_frame(first, accept=frozenset({bw.LinkVerb.HELLO}))
            if type(hello.body) is not bw.RunnerHello or bw.encode_frame(hello) != first:
                raise RuntimeRefusedError("HELLO_REFUSED")
            session = await self._admit_hello(uid, hello.body, channel)
            await channel.write(first)
            if self._current_status_owner is not None:
                CurrentStatusOwner.notify_startup(self._current_status_owner, session)
            while not self._closing and (raw := await self._next_frame(reader)) is not None:
                channel.current()
                channel.take()
                frame = bw.decode_frame(raw, accept=bw.LINK_VERBS_TO_CORE - {bw.LinkVerb.HELLO})
                if (
                    bw.encode_frame(frame) != raw
                    or getattr(frame.body, "provider_id", None) is not session.provider_id
                ):
                    raise RuntimeRefusedError("APPLICATION_BINDING_REFUSED")
                self._application(session, frame.body)
        except (
            ValueError,
            RuntimeError,
            OSError,
            TimeoutError,
            struct.error,
            asyncio.IncompleteReadError,
        ) as error:
            if uid is not None and not (
                isinstance(error, RuntimeRefusedError) and error.code == "INSTALLATION_UNAVAILABLE"
            ):
                with suppress(ValueError, RuntimeError):
                    self.runtime.security(SecurityEventKind.FRAME_REFUSED, uid=uid)
        finally:
            await self._finish_session(writer, session, uid, claimed=claimed)

    async def _finish_session(
        self,
        writer: asyncio.StreamWriter,
        session: Session | None,
        uid: int | None,
        *,
        claimed: bool,
    ) -> None:
        # Keep the UID/session owned until the actual close/abort has completed.
        # Repeated cancellation cannot turn a still-running cleanup into release.
        cleanup = asyncio.create_task(_close_writer(writer))
        self._cleanups.add(cleanup)
        cancelled = False
        try:
            while not cleanup.done():
                try:
                    await asyncio.shield(cleanup)
                except asyncio.CancelledError:
                    cancelled = True
            cleanup.result()
            if session is not None:
                self.runtime.detach(session)
            if claimed and uid is not None:
                record = self._connections.get(uid)
                if record is not None and record[0] is session and record[1].writer is writer:
                    del self._connections[uid]
                self._peers.discard(uid)
            self._writers.discard(writer)
        finally:
            if cleanup.done():
                self._cleanups.discard(cleanup)
        if cancelled:
            raise asyncio.CancelledError


TOOL_CORE_UID: Final = 1001
TOOL_PEER_UID: Final = 1000
TOOL_PARENT_MODE: Final = 0o711
TOOL_SOCKET_MODE: Final = 0o666


class ToolServer(CoreServer):
    """Only E18 intent.submit; kernel UID1000 is checked before payload parsing."""

    def __init__(
        self,
        hub: PublicMarketHub,
        health: Callable[[], CoreHealth],
        *,
        path: Path,
        intake: "ToolIntake",
    ) -> None:
        super().__init__(
            hub, health, path=path, socket_gid=os.getegid(), allowed_uids=CORE_PEER_UIDS
        )
        self._allowed = frozenset(
            {TOOL_PEER_UID}
        )  # Separate TOOL policy; Core policy is unchanged.
        self._tool_intake = intake

    def _parent(self) -> None:
        super()._parent()
        info = self._path.parent.lstat()
        if info.st_uid != TOOL_CORE_UID or stat.S_IMODE(info.st_mode) != TOOL_PARENT_MODE:
            raise ValueError("Core-owned searchable TOOL parent required")

    def _configure_endpoint(self) -> None:
        info = self._path.lstat()
        if (
            (info.st_dev, info.st_ino) != self._inode
            or not stat.S_ISSOCK(info.st_mode)
            or info.st_uid != TOOL_CORE_UID
        ):
            raise ValueError("bound TOOL endpoint changed")
        self._path.chmod(TOOL_SOCKET_MODE, follow_symlinks=False)
        after = self._path.lstat()
        if (
            (after.st_dev, after.st_ino) != self._inode
            or after.st_uid != TOOL_CORE_UID
            or stat.S_IMODE(after.st_mode) != TOOL_SOCKET_MODE
        ):
            raise ValueError("bound TOOL endpoint mode changed")

    async def _serve(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        from trader_domain import tool_wire  # noqa: PLC0415 -- Independent closed TOOL codec.

        request_id: str | None = None
        try:
            native = cast("PeerSocket", writer.get_extra_info("socket"))
            identity = peer_identity(native)
            if identity.uid != TOOL_PEER_UID:
                return  # No header or payload is read from a foreign native UID.
            async with asyncio.timeout(REQUEST_TIMEOUT_S):
                header = await reader.readexactly(FRAME_HEADER_BYTES)
                size = frame_length(header)
                request = tool_wire.decode_request(header + await reader.readexactly(size))
            request_id = request.request_id
            reply = await self._tool_intake.handle(request)
            writer.write(tool_wire.encode_reply(reply))
            async with asyncio.timeout(CLOSE_TIMEOUT_S):
                await writer.drain()
        except (tool_wire.ToolWireError, WireError):
            reply = tool_wire.ToolReply(
                request_id=request_id,
                error=tool_wire.ToolErrorCode.BAD_REQUEST,
                risk=None,
                execution=None,
            )
            writer.write(tool_wire.encode_reply(reply))
            async with asyncio.timeout(CLOSE_TIMEOUT_S):
                await writer.drain()
        except (asyncio.IncompleteReadError, OSError, TimeoutError):
            pass
        finally:
            self._writers.discard(writer)
            await _close_writer(writer)

    async def close(self) -> None:
        self._tool_intake.close()
        await super().close()
