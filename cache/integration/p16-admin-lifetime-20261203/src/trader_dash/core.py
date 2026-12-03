"""Closed private read and one paired HUMAN disable over native core.sock.

Only the actual portal process and Core peer can exchange the closed display
family. A query is DATA, not caller authentication. The future HTTP owner still
must check its actual current paired device before and after this private read.
No credentials, direct provider calls, generic admin verbs or retries exist.
"""

from __future__ import annotations

import asyncio
import os
import socket
import stat
import struct
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Final

from trader_dash.security import PortalSecurity
from trader_domain import brain_adminwire as aw
from trader_domain import health_wire as hw
from trader_domain import promotion_approval as pa
from trader_domain import promotion_revocation as pr
from trader_domain.brain_catalog import ProviderId
from trader_domain.brain_portal_view import BrainPortalView, PortalRead
from trader_domain.brain_records import AdminVerb
from trader_domain.health_wire import FRAME_HEADER_BYTES, WireError, frame_length
from trader_domain.portal_devices import DeviceRecord
from trader_domain.portal_http_prelude import WriteMethod
from trader_domain.portal_security import RequestFacts

if TYPE_CHECKING:
    from types import TracebackType
    from typing import Self

    from trader_dash.devices import DeviceCustody, PromotionRevocationTicket
    from trader_dash.promotion_pairing import OriginalPromotionPairingIssuer
    from trader_dash.promotion_revocation import PromotionDeviceRevoker
    from trader_domain import trade_display as td

_CORE_UID: Final = 1001
_PORTAL_UID: Final = 1002
_SOCKET_MODE: Final = 0o660
_VERSION: Final = 2
_TIMEOUT_S: Final = 5.0
_DIRECTORY: Final = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
_PEER: Final = struct.Struct("3i")


class PortalCoreRefusedError(ValueError):
    """Fixed refusal without any private request, response, path or peer text."""

    def __init__(self) -> None:
        super().__init__("PORTAL_CORE_READ_REFUSED")


class PortalPageChangedError(PortalCoreRefusedError):
    """A correlated response confirms an actual listing-revision change."""


def _require(*, condition: bool) -> None:
    if not condition:
        raise PortalCoreRefusedError


def _identity(info: os.stat_result) -> tuple[int, int, int, int, int]:
    return info.st_dev, info.st_ino, info.st_mode, info.st_uid, info.st_gid


def _directory(info: os.stat_result) -> None:
    _require(
        condition=stat.S_ISDIR(info.st_mode)
        and info.st_uid in (0, _CORE_UID)
        and stat.S_IMODE(info.st_mode) & 0o022 == 0
    )


@dataclass
class _Endpoint:
    path: Path = field(repr=False)
    directories: list[tuple[int, tuple[int, int, int, int, int]]] = field(
        default_factory=list, repr=False
    )
    socket_identity: tuple[int, int, int, int, int] | None = field(default=None, repr=False)

    def open(self) -> None:
        _require(
            condition=not self.directories
            and self.path.is_absolute()
            and self.path.name == "core.sock"
            and ".." not in self.path.parts
        )
        descriptor = self._open_directory("/")
        for name in self.path.parts[1:-1]:
            descriptor = self._open_directory(name, parent=descriptor)
        info = os.stat(self.path.name, dir_fd=descriptor, follow_symlinks=False)
        _require(
            condition=stat.S_ISSOCK(info.st_mode)
            and info.st_uid == _CORE_UID
            and stat.S_IMODE(info.st_mode) == _SOCKET_MODE
            and info.st_nlink == 1
        )
        self.socket_identity = _identity(info)
        self.check()

    def _open_directory(self, name: str, *, parent: int | None = None) -> int:
        descriptor = os.open(name, _DIRECTORY, dir_fd=parent)
        try:
            info = os.fstat(descriptor)
        except BaseException as primary:
            try:
                os.close(descriptor)
            except BaseException as secondary:
                raise primary from secondary
            raise
        self.directories.append((descriptor, _identity(info)))
        _directory(info)
        return descriptor

    def check(self) -> None:
        _require(condition=os.geteuid() == _PORTAL_UID and bool(self.directories))
        for index, (descriptor, original) in enumerate(self.directories):
            info = os.fstat(descriptor)
            _directory(info)
            _require(condition=_identity(info) == original)
            path_info = (
                Path("/").stat(follow_symlinks=False)
                if index == 0
                else os.stat(
                    self.path.parts[index],
                    dir_fd=self.directories[index - 1][0],
                    follow_symlinks=False,
                )
            )
            _require(condition=_identity(path_info) == original)
        info = os.stat(self.path.name, dir_fd=self.directories[-1][0], follow_symlinks=False)
        _require(
            condition=self.socket_identity is not None
            and _identity(info) == self.socket_identity
            and stat.S_ISSOCK(info.st_mode)
            and info.st_nlink == 1
        )

    def close(self) -> None:
        failure: BaseException | None = None
        retained: list[tuple[int, tuple[int, int, int, int, int]]] = []
        for descriptor, original in reversed(self.directories):
            try:
                _require(condition=_identity(os.fstat(descriptor)) == original)
                os.close(descriptor)
            except BaseException as error:  # noqa: BLE001 -- Retain first failure while attempting every actual owned descriptor.
                retained.append((descriptor, original))
                if failure is None:
                    failure = error
        self.directories = list(reversed(retained))
        if failure is not None:
            raise failure


def _peer(writer: asyncio.StreamWriter, endpoint: _Endpoint) -> tuple[object, ...]:
    endpoint.check()
    native = writer.get_extra_info("socket")
    _require(condition=native is not None)
    pid, uid, gid = _PEER.unpack(
        native.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, _PEER.size)
    )
    info = os.fstat(native.fileno())
    _require(
        condition=pid > 0
        and uid == _CORE_UID
        and gid >= 0
        and stat.S_ISSOCK(info.st_mode)
        and native.getpeername() == str(endpoint.path)
    )
    return native, native.fileno(), _identity(info), pid, uid, gid


async def _close_exchange(writer: asyncio.StreamWriter | None, endpoint: _Endpoint) -> None:
    try:
        if writer is not None:
            writer.close()
            async with asyncio.timeout(_TIMEOUT_S):
                await writer.wait_closed()
    except BaseException as primary:
        try:
            endpoint.close()
        except BaseException as secondary:
            raise primary from secondary
        raise
    else:
        endpoint.close()


async def _promotion_frame(reader: asyncio.StreamReader) -> pa.ApprovalPacket:
    header = await reader.readexactly(FRAME_HEADER_BYTES)
    body = await reader.readexactly(frame_length(header))
    return pa.decode_packet(header + body)


def _promotion_confirmation(
    security: PortalSecurity,
    facts: RequestFacts,
    cookie: object,
    challenge: pa.ApprovalChallenge,
    intent: pa.ApprovalIntent,
) -> bytes:
    with security.paired_write(facts, cookie, WriteMethod.POST):
        _require(condition=challenge.intent_sha256 == intent.body_sha256)
        token = security._cookie(cookie)  # noqa: SLF001 -- Released original paired issuer; raw token never enters a frame.
        device = security._custody.lookup(token)  # noqa: SLF001 -- Current original custody; only its existing digest is bound.
        if type(device) is not DeviceRecord:
            raise PortalCoreRefusedError
        confirmation = pa.ApprovalConfirmation(
            action="promo.approve.confirm",
            session_id=challenge.session_id,
            nonce=challenge.nonce,
            intent_sha256=intent.body_sha256,
            device_digest=device.token_digest,
            method="POST",
        )
        return pa.packet_bytes(confirmation)


class PortalCoreClient:
    """Single owned in-flight read; constructor path is configuration DATA only.

    Production factory must supply its actual qualified Core endpoint. Native
    UID and protected path/descriptor checks are repeated at every consumption.
    """

    def __init__(self, path: Path) -> None:
        raw_path: object = path
        _require(condition=isinstance(raw_path, Path))
        if not isinstance(raw_path, Path):
            raise PortalCoreRefusedError
        _require(condition=raw_path.is_absolute() and raw_path.name == "core.sock")
        self._path = raw_path
        self._busy = False
        self._closed = False
        self._cleanup: asyncio.Task[None] | None = None
        self._operation: asyncio.Task[object] | None = None
        self._market_channel: _MarketChannel | None = None
        self._promotion_revocation_children: set[PortalCoreClient] = set()
        self._promotion_revoker: PromotionDeviceRevoker | None = None
        self._promotion_pairing_issuer: OriginalPromotionPairingIssuer | None = None

    def bind_promotion_revoker(self, owner: PromotionDeviceRevoker) -> None:
        """Explicit adapter composition enables its original custody before any issuer use."""
        _require(
            condition=not self._closed
            and not self._busy
            and self._cleanup is None
            and not self._promotion_revocation_children
            and self._promotion_revoker is None
            and owner.client is self
        )
        owner.custody.enable_promotion_fencing()
        self._promotion_revoker = owner

    def bind_promotion_pairing_issuer(self, owner: OriginalPromotionPairingIssuer) -> None:
        """Explicit complete original issuer/rotation-owner composition, never a POST."""
        _require(
            condition=not self._closed
            and not self._busy
            and self._cleanup is None
            and not self._promotion_revocation_children
            and self._promotion_pairing_issuer is None
            and owner.client is self
            and owner.revoker is self._promotion_revoker
        )
        owner.custody.enable_promotion_current_source()
        self._promotion_pairing_issuer = owner

    def _approval_confirmation(
        self,
        security: PortalSecurity,
        facts: RequestFacts,
        cookie: object,
        challenge: pa.ApprovalChallenge,
        intent: pa.ApprovalIntent,
    ) -> bytes:
        issuer = self._promotion_pairing_issuer
        if issuer is not None:
            return issuer.confirmation(security, facts, cookie, challenge, intent)
        return _promotion_confirmation(security, facts, cookie, challenge, intent)

    async def _finish(self, writer: asyncio.StreamWriter | None, endpoint: _Endpoint) -> None:
        task = asyncio.create_task(_close_exchange(writer, endpoint))
        self._cleanup = task
        try:
            await asyncio.shield(task)
        except BaseException as primary:
            try:
                await asyncio.shield(task)
            except BaseException as secondary:
                if secondary is not primary:
                    raise primary from secondary
            raise
        finally:
            if task.done() and not task.cancelled() and task.exception() is None:
                self._cleanup = None

    async def read(self, query: PortalRead) -> BrainPortalView:
        _require(
            condition=not self._closed
            and not self._busy
            and self._cleanup is None
            and os.geteuid() == _PORTAL_UID
            and type(query) is PortalRead
        )
        native_query = PortalRead.model_validate(
            {name: getattr(query, name) for name in PortalRead.model_fields}, strict=True
        )
        message = aw.AdminPortalReadV2(
            v=2,
            request_id=os.urandom(16).hex(),
            verb="brain.status",
            projection="private-portal/v1",
            query=native_query,
        )
        frame = aw.encode_request(message)
        endpoint = _Endpoint(self._path)
        writer: asyncio.StreamWriter | None = None
        self._busy = True
        self._operation = asyncio.current_task()
        try:
            try:
                async with asyncio.timeout(_TIMEOUT_S):
                    endpoint.open()
                    reader, writer = await asyncio.open_unix_connection(self._path)
                    original = _peer(writer, endpoint)
                    writer.write(frame)
                    await writer.drain()
                    _require(condition=_peer(writer, endpoint) == original)
                    header = await reader.readexactly(FRAME_HEADER_BYTES)
                    body = await reader.readexactly(frame_length(header))
                    reply = aw.decode_reply(header + body)
                    _require(
                        condition=reply.request_id == message.request_id and reply.v == _VERSION
                    )
                    if type(reply) is aw.AdminRefusedV2:
                        raise PortalCoreRefusedError
                    _require(condition=type(reply) is aw.AdminPortalStateV2)
                    if type(reply) is not aw.AdminPortalStateV2:
                        raise PortalCoreRefusedError
                    _require(condition=reply.query == native_query)
                    _require(condition=await reader.read(1) == b"")
                    _require(condition=_peer(writer, endpoint) == original)
                    result = reply.view
            except (OSError, TimeoutError, WireError, asyncio.IncompleteReadError):
                raise PortalCoreRefusedError from None
        except BaseException as primary:
            try:
                await self._finish(writer, endpoint)
            except BaseException as secondary:
                raise primary from secondary
            raise
        else:
            await self._finish(writer, endpoint)
            return result
        finally:
            self._busy = False
            self._operation = None

    async def disable(
        self,
        security: PortalSecurity,
        facts: RequestFacts,
        cookie: object,
        provider: ProviderId,
        settings_sha256: str,
    ) -> aw.AdminStateV2 | aw.AdminRefusedV2:
        """One original HUMAN disable; no grant survives a connection await."""
        _require(
            condition=not self._closed
            and not self._busy
            and self._cleanup is None
            and os.geteuid() == _PORTAL_UID
            and type(security) is PortalSecurity
            and type(facts) is RequestFacts
            and type(provider) is ProviderId
        )
        endpoint = _Endpoint(self._path)
        writer: asyncio.StreamWriter | None = None
        self._busy, self._operation = True, asyncio.current_task()
        try:
            try:
                async with asyncio.timeout(_TIMEOUT_S):
                    endpoint.open()
                    reader, writer = await asyncio.open_unix_connection(self._path)
                    original = _peer(writer, endpoint)
                    with security.paired_write(facts, cookie, WriteMethod.POST):
                        token = security._cookie(cookie)  # noqa: SLF001 -- Original same-owner cookie delegate, freshly source-checked above.
                        device = security._custody.lookup(token)  # noqa: SLF001 -- Original held custody lookup; only its record digest reaches this frame.
                        if type(device) is not DeviceRecord:
                            raise PortalCoreRefusedError
                        message = aw.AdminWriteV2(
                            v=2,
                            request_id=os.urandom(16).hex(),
                            verb=AdminVerb.PROVIDER_DISABLE,
                            device_id=device.token_digest,
                            provider_id=provider,
                            if_settings_sha256=settings_sha256,
                            changes=(),
                        )
                        frame = aw.encode_request(message)
                        _require(condition=not self._closed and _peer(writer, endpoint) == original)
                        writer.write(frame)
                    await writer.drain()
                    _require(condition=_peer(writer, endpoint) == original)
                    header = await reader.readexactly(FRAME_HEADER_BYTES)
                    body = await reader.readexactly(frame_length(header))
                    reply = aw.decode_reply(header + body)
                    _require(
                        condition=reply.request_id == message.request_id and reply.v == _VERSION
                    )
                    if not isinstance(reply, (aw.AdminStateV2, aw.AdminRefusedV2)):
                        raise PortalCoreRefusedError
                    _require(condition=type(reply) in (aw.AdminStateV2, aw.AdminRefusedV2))
                    _require(condition=await reader.read(1) == b"")
                    _require(condition=_peer(writer, endpoint) == original)
            except (OSError, TimeoutError, WireError, asyncio.IncompleteReadError):
                raise PortalCoreRefusedError from None
        except BaseException as primary:
            try:
                await self._finish(writer, endpoint)
            except BaseException as secondary:
                raise primary from secondary
            raise
        else:
            await self._finish(writer, endpoint)
            return reply
        finally:
            self._busy, self._operation = False, None

    async def approve_promotion(
        self,
        security: PortalSecurity,
        facts: RequestFacts,
        cookie: object,
        intent: pa.ApprovalIntent,
    ) -> pa.ApprovalReply | pa.ApprovalUnavailable:
        """Issue one native confirmation from this actual paired HTTP POST.

        The browser supplies only intent. Device identity, Core challenge and
        connection binding are read here; no native admission DTO is a body field.
        Pairing/revocation and the protected native peer are rechecked before
        confirmation and before any private result is consumed. No grant escapes.
        """
        _require(
            condition=not self._closed
            and not self._busy
            and self._cleanup is None
            and not self._promotion_revocation_children
            and os.geteuid() == _PORTAL_UID
        )
        with security.paired_write(facts, cookie, WriteMethod.POST):
            owner = self._promotion_revoker
            if (
                owner is None
                or owner.custody is not security._custody  # noqa: SLF001 -- Same original custody; no token/CSRF is copied.
                or not owner.custody.promotion_fencing_enabled()
            ):
                return pa.ApprovalUnavailable(
                    action="promo.approve.unavailable", reason="ORIGINAL_OWNER_UNAVAILABLE"
                )
            start_frame = pa.packet_bytes(
                pa.ApprovalStart(action="promo.approve.start", intent=intent)
            )
        endpoint = _Endpoint(self._path)
        writer: asyncio.StreamWriter | None = None
        self._busy, self._operation = True, asyncio.current_task()

        try:
            try:
                async with asyncio.timeout(_TIMEOUT_S):
                    endpoint.open()
                    reader, writer = await asyncio.open_unix_connection(self._path)
                    original = _peer(writer, endpoint)
                    with security.paired_write(facts, cookie, WriteMethod.POST):
                        _require(condition=not self._closed and _peer(writer, endpoint) == original)
                        writer.write(start_frame)
                    await writer.drain()
                    challenge = await _promotion_frame(reader)
                    with security.paired_write(facts, cookie, WriteMethod.POST):
                        _require(condition=not self._closed and _peer(writer, endpoint) == original)
                        if isinstance(challenge, pa.ApprovalUnavailable):
                            reply: pa.ApprovalReply | pa.ApprovalUnavailable = challenge
                        elif isinstance(challenge, pa.ApprovalChallenge):
                            writer.write(
                                self._approval_confirmation(
                                    security, facts, cookie, challenge, intent
                                )
                            )
                            # This original admission scope holds no custody lock.
                            # Its exit rechecks revocation before consuming a reply.
                            await writer.drain()
                            received = await _promotion_frame(reader)
                            _require(
                                condition=not self._closed and _peer(writer, endpoint) == original
                            )
                            if (
                                not isinstance(received, pa.ApprovalReply)
                                or received.session_id != challenge.session_id
                            ):
                                raise PortalCoreRefusedError
                            reply = received
                        else:
                            raise PortalCoreRefusedError
                    _require(condition=await reader.read(1) == b"")
                    with security.paired_write(facts, cookie, WriteMethod.POST):
                        _require(condition=not self._closed and _peer(writer, endpoint) == original)
            except (
                OSError,
                TimeoutError,
                WireError,
                pa.ApprovalWireError,
                asyncio.IncompleteReadError,
            ):
                raise PortalCoreRefusedError from None
        except BaseException as primary:
            try:
                await self._finish(writer, endpoint)
            except BaseException as secondary:
                raise primary from secondary
            raise
        else:
            await self._finish(writer, endpoint)
            return reply
        finally:
            self._busy, self._operation = False, None

    async def finish_promotion_revocation(
        self, custody: DeviceCustody, ticket: PromotionRevocationTicket, *, deadline_ns: int
    ) -> bool:
        """Independent reducing channel; it can fence an already busy approval exchange.

        The exact ACK is consumed only after actual Core peer/nonce checks and
        original channel cleanup. A failure leaves original custody debt intact.
        """
        _require(
            condition=not self._closed
            and not self._promotion_revocation_children
            and os.geteuid() == _PORTAL_UID
        )
        remaining = (deadline_ns - custody.clock.monotonic_ns()) / 1_000_000_000
        _require(condition=remaining > 0)
        request = pr.RevocationRequest(
            action="promo.revoke.fence",
            request_id=os.urandom(16).hex(),
            device_digest=ticket.device_digest,
            custody_revision=ticket.custody_revision,
            deadline_ns=deadline_ns,
        )
        child = PortalCoreClient(self._path)
        self._promotion_revocation_children.add(child)
        endpoint = _Endpoint(self._path)
        writer: asyncio.StreamWriter | None = None
        child._busy, child._operation = True, asyncio.current_task()
        try:
            try:
                async with asyncio.timeout(min(_TIMEOUT_S, remaining)):
                    endpoint.open()
                    reader, writer = await asyncio.open_unix_connection(self._path)
                    original = _peer(writer, endpoint)
                    writer.write(pr.frame(request))
                    await writer.drain()
                    header = await reader.readexactly(FRAME_HEADER_BYTES)
                    body = await reader.readexactly(frame_length(header))
                    reply = pr.reply_frame(header + body)
                    _require(
                        condition=_peer(writer, endpoint) == original
                        and reply.request_id == request.request_id
                        and reply.device_digest == ticket.device_digest
                        and reply.custody_revision == ticket.custody_revision
                        and reply.status == "DRAINED"
                    )
                    _require(condition=await reader.read(1) == b"")
                    _require(condition=_peer(writer, endpoint) == original)
            except BaseException as primary:
                try:
                    await child._finish(writer, endpoint)
                except BaseException as secondary:
                    raise primary from secondary
                raise
            else:
                await child._finish(writer, endpoint)
                active = True

                class OriginalDrain:
                    def require_drained(self, given: PromotionRevocationTicket) -> None:
                        # Only this actual completed native ACK exchange creates the scope.
                        _require(condition=active and given == ticket and reply.status == "DRAINED")

                try:
                    return custody.finish_promotion_revocation(ticket, OriginalDrain())
                finally:
                    active = False
        finally:
            child._busy, child._operation = False, None
            if child._cleanup is None:
                self._promotion_revocation_children.discard(child)

    @property
    def promotion_revocation_debt(self) -> bool:
        return bool(self._promotion_revocation_children)

    async def _close_promotion_revocations(self) -> None:
        children = tuple(self._promotion_revocation_children)
        results = await asyncio.gather(
            *(child.close() for child in children), return_exceptions=True
        )
        failures = []
        for child, result in zip(children, results, strict=True):
            if isinstance(result, BaseException):
                failures.append(result)
            else:
                self._promotion_revocation_children.discard(child)
        if failures:
            raise failures[0]

    async def health(self) -> str:
        """One fresh original public health exchange over the selected native owner."""
        _require(
            condition=not self._closed
            and not self._busy
            and self._cleanup is None
            and os.geteuid() == _PORTAL_UID
        )
        request_id = os.urandom(16).hex()
        frame = hw.health_http_request(request_id)
        endpoint = _Endpoint(self._path)
        writer: asyncio.StreamWriter | None = None
        self._busy, self._operation = True, asyncio.current_task()
        try:
            try:
                async with asyncio.timeout(_TIMEOUT_S):
                    endpoint.open()
                    reader, writer = await asyncio.open_unix_connection(self._path)
                    original = _peer(writer, endpoint)
                    _require(condition=not self._closed)
                    writer.write(frame)
                    await writer.drain()
                    _require(condition=_peer(writer, endpoint) == original)
                    header = await reader.readexactly(FRAME_HEADER_BYTES)
                    body = await reader.readexactly(frame_length(header))
                    _require(condition=await reader.read(1) == b"")
                    _require(condition=_peer(writer, endpoint) == original)
            except (OSError, TimeoutError, WireError, ValueError, asyncio.IncompleteReadError):
                raise PortalCoreRefusedError from None
        except BaseException as primary:
            try:
                await self._finish(writer, endpoint)
            except BaseException as secondary:
                raise primary from secondary
            raise
        else:
            await self._finish(writer, endpoint)
            try:
                _require(condition=not self._closed)
                return hw.health_http_state(header + body, request_id)
            except (WireError, ValueError):
                raise PortalCoreRefusedError from None
        finally:
            self._busy, self._operation = False, None

    async def _trade_exchange(self, frame: bytes) -> bytes:
        _require(
            condition=not self._closed
            and not self._busy
            and self._cleanup is None
            and os.geteuid() == _PORTAL_UID
        )
        endpoint = _Endpoint(self._path)
        writer: asyncio.StreamWriter | None = None
        self._busy, self._operation = True, asyncio.current_task()
        try:
            try:
                async with asyncio.timeout(_TIMEOUT_S):
                    endpoint.open()
                    reader, writer = await asyncio.open_unix_connection(self._path)
                    original = _peer(writer, endpoint)
                    _require(condition=not self._closed)
                    writer.write(frame)
                    await writer.drain()
                    _require(condition=_peer(writer, endpoint) == original)
                    header = await reader.readexactly(FRAME_HEADER_BYTES)
                    body = await reader.readexactly(frame_length(header))
                    _require(condition=await reader.read(1) == b"")
                    _require(condition=_peer(writer, endpoint) == original)
            except (OSError, TimeoutError, WireError, ValueError, asyncio.IncompleteReadError):
                raise PortalCoreRefusedError from None
        except BaseException as primary:
            try:
                await self._finish(writer, endpoint)
            except BaseException as secondary:
                raise primary from secondary
            raise
        else:
            await self._finish(writer, endpoint)
            _require(condition=not self._closed)
            return header + body
        finally:
            self._busy, self._operation = False, None

    async def trade_universe(
        self, *, after: str | None = None, revision: int | None = None, limit: int = hw.MAX_SYMBOLS
    ) -> td.TradeUniversePage:
        request_id = os.urandom(16).hex()
        try:
            frame = hw.trade_universe_request(
                request_id, after=after, revision=revision, limit=limit
            )
            return hw.trade_universe_state(
                await self._trade_exchange(frame),
                request_id,
                after=after,
                revision=revision,
                limit=limit,
            )
        except hw.TradePageChangedError:
            raise PortalPageChangedError from None
        except (ValueError, TypeError):
            raise PortalCoreRefusedError from None

    async def trade_detail(self, symbol: str) -> td.TradeSymbolDetail | None:
        request_id = os.urandom(16).hex()
        try:
            frame = hw.trade_detail_request(request_id, symbol)
            return hw.trade_detail_state(await self._trade_exchange(frame), request_id, symbol)
        except (ValueError, TypeError):
            raise PortalCoreRefusedError from None

    def begin_close(self) -> None:
        self._closed = True

    def subscribe(self, symbols: tuple[str, ...], *, details: bool = False) -> _MarketChannel:
        """Reserve one owned native market channel, independently of scalar requests."""
        _require(condition=not self._closed and self._market_channel is None)
        channel = _MarketChannel(self, symbols, details=details)
        self._market_channel = channel
        return channel

    async def close(self) -> None:
        self.begin_close()
        channel = self._market_channel

        async def close_market() -> None:
            try:
                await self._close_promotion_revocations()
            finally:
                if channel is not None:
                    await channel.close()

        try:
            task = self._operation
            primary: BaseException | None = None
            if task is not None and task is not asyncio.current_task():
                task.cancel()
                result = await asyncio.gather(task, return_exceptions=True)
                if isinstance(result[0], BaseException) and not isinstance(
                    result[0], asyncio.CancelledError
                ):
                    primary = result[0]
            try:
                cleanup = self._cleanup
                if cleanup is not None:
                    await asyncio.shield(cleanup)
            except BaseException as secondary:
                if primary is not None:
                    raise primary from secondary
                raise
            if primary is not None:
                raise primary
        finally:
            primary = sys.exception()
            try:
                await close_market()
            except BaseException as secondary:
                if primary is not None:
                    raise primary from secondary
                raise


class _MarketChannel:
    """One owned native pull channel with no reconnect or buffered authority."""

    def __init__(
        self, parent: PortalCoreClient, symbols: tuple[str, ...], *, details: bool = False
    ) -> None:
        _require(condition=type(parent) is PortalCoreClient and not parent._closed)  # noqa: SLF001 -- Actual parent owns the channel reservation.
        self._parent = parent
        self._path = parent._path  # noqa: SLF001 -- Same configured native endpoint owner.
        self._request_id = os.urandom(16).hex()
        self._frame = hw.market_channel_request(symbols, self._request_id, details=details)
        self._endpoint = _Endpoint(self._path)
        self._writer: asyncio.StreamWriter | None = None
        self._reader: asyncio.StreamReader | None = None
        self._peer_identity: tuple[object, ...] | None = None
        self._operation: asyncio.Task[bytes | None] | None = None
        self._cleanup: asyncio.Task[None] | None = None
        self._entered = self._closed = False
        self._sequence = 0
        self._loss = (0, 0, 0)

    def _current(self) -> None:
        _require(
            condition=not self._closed
            and not self._parent._closed  # noqa: SLF001 -- Actual parent lifecycle and exclusive reservation.
            and self._parent._market_channel is self  # noqa: SLF001 -- Actual parent lifecycle and exclusive reservation.
            and self._parent._path == self._path  # noqa: SLF001 -- Same configured native endpoint.
            and self._endpoint.path == self._path
            and os.geteuid() == _PORTAL_UID
        )
        if self._writer is not None:
            _require(condition=_peer(self._writer, self._endpoint) == self._peer_identity)

    async def _frame_read(self) -> bytes | None:
        self._current()
        reader = self._reader
        if reader is None:
            raise PortalCoreRefusedError
        first = await reader.read(1)
        self._current()
        if not first:
            return None
        async with asyncio.timeout(_TIMEOUT_S):
            header = first + await reader.readexactly(FRAME_HEADER_BYTES - 1)
            self._current()
            body = await reader.readexactly(frame_length(header))
            self._current()
        return header + body

    async def _open(self) -> bytes | None:
        self._current()
        async with asyncio.timeout(_TIMEOUT_S):
            self._endpoint.open()
            self._reader, self._writer = await asyncio.open_unix_connection(
                self._path, limit=hw.MAX_FRAME_BYTES + FRAME_HEADER_BYTES
            )
            self._peer_identity = _peer(self._writer, self._endpoint)
            self._current()
            self._writer.write(self._frame)
            await self._writer.drain()
            self._current()
            frame = await self._frame_read()
            if frame is None:
                raise PortalCoreRefusedError
            hw.market_channel_ack(frame, self._request_id)
            self._current()
        return None

    async def __aenter__(self) -> Self:
        self._current()
        refused = PortalCoreRefusedError()
        _require(condition=not self._entered and self._operation is None)
        self._entered = True
        task = self._operation = asyncio.create_task(self._open())
        try:
            await task
            self._current()
        except (OSError, TimeoutError, WireError, ValueError, asyncio.IncompleteReadError):
            try:
                await self.close()
            except BaseException as secondary:
                raise refused from secondary
            raise refused from None
        except BaseException as primary:
            try:
                await self.close()
            except BaseException as secondary:
                raise primary from secondary
            raise
        finally:
            if task.done():
                self._operation = None
        return self

    async def __aexit__(
        self,
        _kind: type[BaseException] | None,
        primary: BaseException | None,
        _traceback: TracebackType | None,
    ) -> None:
        try:
            await self.close()
        except BaseException as secondary:
            if primary is not None:
                raise primary from secondary
            raise

    async def next(self) -> hw.MarketUpdate:
        refused = PortalCoreRefusedError()
        _require(condition=self._entered and self._operation is None)
        task: asyncio.Task[bytes | None] | None = None
        update: hw.MarketUpdate | None = None
        try:
            self._current()
            task = self._operation = asyncio.create_task(self._frame_read())
            frame = await task
            self._current()
            if frame is not None:
                update = hw.market_channel_update(frame, self._request_id)
                self._current()
                counts = (update.dropped, update.conflated, update.rejected)
                _require(
                    condition=update.sequence == self._sequence + 1
                    and all(current >= old for current, old in zip(counts, self._loss, strict=True))
                )
                self._sequence, self._loss = update.sequence, counts
        except (OSError, TimeoutError, WireError, ValueError, asyncio.IncompleteReadError):
            try:
                await self.close()
            except BaseException as secondary:
                raise refused from secondary
            raise refused from None
        except BaseException as primary:
            try:
                await self.close()
            except BaseException as secondary:
                raise primary from secondary
            raise
        else:
            if update is None:
                await self.close()
                raise StopAsyncIteration
            return update
        finally:
            if task is not None and task.done():
                self._operation = None

    async def close(self) -> None:
        if self._closed and self._cleanup is None and self._parent._market_channel is not self:  # noqa: SLF001 -- Same native channel owner.
            return
        self._closed = True
        task = self._operation
        primary: BaseException | None = None
        if task is not None and task is not asyncio.current_task():
            task.cancel()
            result = await asyncio.gather(task, return_exceptions=True)
            if isinstance(result[0], BaseException) and not isinstance(
                result[0], asyncio.CancelledError
            ):
                primary = result[0]
        cleanup = self._cleanup
        if cleanup is None:
            cleanup = self._cleanup = asyncio.create_task(
                _close_exchange(self._writer, self._endpoint)
            )
        try:
            await asyncio.shield(cleanup)
        except BaseException as secondary:
            try:
                await asyncio.shield(cleanup)
            except BaseException as after:
                if primary is not None:
                    raise primary from after
                raise secondary from after
            raise
        else:
            if not cleanup.cancelled() and cleanup.exception() is None:
                self._cleanup = None
                self._writer = self._reader = None
                self._operation = None
                if self._parent._market_channel is self:  # noqa: SLF001 -- Actual exclusive reservation is released only after cleanup.
                    self._parent._market_channel = None  # noqa: SLF001
        if primary is not None:
            raise primary
