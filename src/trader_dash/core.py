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
from trader_domain.brain_portal_view import (
    BrainPortalView,
    DiscussionRead,
    PortalAiBookState,
    PortalAiBookWrite,
    PortalDiscussionView,
    PortalRead,
)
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
    from trader_domain.brain_portal_view import PortalLastState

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


_WriteReply = aw.AdminStateV2 | aw.AdminActionStateV2 | aw.AdminRefusedV2


def _write_request(
    verb: AdminVerb, provider: ProviderId | None, device: DeviceRecord, fields: dict[str, object]
) -> aw.AdminWriteV2 | aw.AdminActionV2 | aw.AdminSignInCodeV2:
    identity = {
        "v": _VERSION,
        "request_id": os.urandom(16).hex(),
        "device_id": device.token_digest,
        "provider_id": provider,
    }
    if verb is AdminVerb.SIGNIN_CODE:
        return aw.AdminSignInCodeV2.model_validate(
            {**fields, **identity, "verb": verb.value}, strict=True
        )
    if verb in aw.ACTION_VERBS:
        return aw.AdminActionV2.model_validate(
            {
                "account_id": None,
                "plan": None,
                "switch_reason": None,
                "session_id": None,
                **fields,
                **identity,
                "verb": verb,
            },
            strict=True,
        )
    if verb is AdminVerb.CYCLE_SET:
        book = PortalAiBookWrite.model_validate(fields, strict=True)
        return aw.AdminWriteV2.model_validate(
            {
                **identity,
                "verb": verb,
                "if_settings_sha256": book.if_settings_sha256,
                "changes": (aw.SettingChangeV2(key="ai.book", value=book.book),),
            },
            strict=True,
        )
    return aw.AdminWriteV2.model_validate(
        {**fields, **identity, "verb": verb, "changes": ()}, strict=True
    )


def _write_reply(
    message: aw.AdminWriteV2 | aw.AdminActionV2 | aw.AdminSignInCodeV2, reply: aw.AdminReply
) -> _WriteReply:
    if isinstance(reply, aw.AdminRefusedV2):
        return reply
    if isinstance(message, aw.AdminWriteV2) and isinstance(reply, aw.AdminStateV2):
        return reply
    if not isinstance(reply, aw.AdminActionStateV2):
        raise PortalCoreRefusedError
    if isinstance(message, aw.AdminActionV2):
        account, session = message.account_id, message.session_id
    elif isinstance(message, aw.AdminSignInCodeV2):
        account, session = None, message.session_id
    else:
        raise PortalCoreRefusedError
    _require(
        condition=reply.action == message.verb
        and reply.provider_id is message.provider_id
        and reply.account_id is not None
        and (account is None or reply.account_id == account)
        and (
            reply.session_id is not None
            if message.verb == AdminVerb.SIGNIN_START
            else reply.session_id == session
        )
    )
    return reply


def _book_state(state: aw.AdminStateV2) -> PortalAiBookState:
    book = next((row.value for row in state.values if row.key == "ai.book"), "PREDICT_ONLY")
    if book not in ("PREDICT_ONLY", "PAPER"):
        raise PortalCoreRefusedError
    return PortalAiBookState.model_validate(
        {"book": book, "settings_sha256": state.settings_sha256}, strict=True
    )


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
        self._signin_channel: _SignInChannel | None = None
        self._promotion_revocation_children: set[PortalCoreClient] = set()
        self._promotion_revoker: PromotionDeviceRevoker | None = None
        self._promotion_pairing_issuer: OriginalPromotionPairingIssuer | None = None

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
        view, _provider_state = await self._read_projection(query, snapshot=False)
        return view

    async def read_snapshot(
        self, query: PortalRead
    ) -> tuple[BrainPortalView, PortalLastState | None]:
        _require(condition=type(query) is PortalRead and query.provider_id is ProviderId.CLAUDE_CLI)
        return await self._read_projection(query, snapshot=True)

    async def _read_projection(
        self, query: PortalRead, *, snapshot: bool
    ) -> tuple[BrainPortalView, PortalLastState | None]:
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
        request_id = os.urandom(16).hex()
        message: aw.AdminPortalReadV2 | aw.AdminPortalSnapshotReadV2
        if snapshot:
            message = aw.AdminPortalSnapshotReadV2(
                v=2,
                request_id=request_id,
                verb="brain.status",
                projection="private-portal/v2",
                query=native_query,
            )
        else:
            message = aw.AdminPortalReadV2(
                v=2,
                request_id=request_id,
                verb="brain.status",
                projection="private-portal/v1",
                query=native_query,
            )
        reply = await self._read_reply(message)
        if isinstance(reply, aw.AdminPortalSnapshotStateV2):
            return reply.view, reply.provider_state
        if isinstance(reply, aw.AdminPortalStateV2):
            return reply.view, None
        raise PortalCoreRefusedError

    async def read_discussions(self, query: DiscussionRead) -> PortalDiscussionView:
        """One private source-history read; no record/owner/cursor is created here."""
        message = aw.AdminDiscussionReadV2(
            v=2,
            request_id=os.urandom(16).hex(),
            verb="brain.discussion",
            projection="private-discussion/v1",
            query=query,
        )
        reply = await self._read_reply(message)
        if not isinstance(reply, aw.AdminDiscussionStateV2):
            raise PortalCoreRefusedError
        return reply.view

    async def read_book(self) -> PortalAiBookState:
        reply = await self._read_reply(
            aw.AdminReadV2(v=2, request_id=os.urandom(16).hex(), verb="brain.status")
        )
        if not isinstance(reply, aw.AdminStateV2) or reply.state != "CURRENT":
            raise PortalCoreRefusedError
        return _book_state(reply)

    async def _read_reply(
        self,
        message: aw.AdminReadV2
        | aw.AdminPortalReadV2
        | aw.AdminPortalSnapshotReadV2
        | aw.AdminDiscussionReadV2,
    ) -> (
        aw.AdminStateV2
        | aw.AdminPortalStateV2
        | aw.AdminPortalSnapshotStateV2
        | aw.AdminDiscussionStateV2
    ):
        _require(
            condition=not self._closed
            and not self._busy
            and self._cleanup is None
            and os.geteuid() == _PORTAL_UID
        )
        frame = aw.encode_request(message)
        endpoint = _Endpoint(self._path)
        writer: asyncio.StreamWriter | None = None
        self._busy = True
        self._operation = asyncio.current_task()
        result: (
            aw.AdminStateV2
            | aw.AdminPortalStateV2
            | aw.AdminPortalSnapshotStateV2
            | aw.AdminDiscussionStateV2
        )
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
                    if isinstance(message, aw.AdminReadV2) and isinstance(reply, aw.AdminStateV2):
                        result = reply
                    elif (
                        (
                            isinstance(message, aw.AdminPortalSnapshotReadV2)
                            and isinstance(reply, aw.AdminPortalSnapshotStateV2)
                        )
                        or (
                            isinstance(message, aw.AdminPortalReadV2)
                            and isinstance(reply, aw.AdminPortalStateV2)
                        )
                        or (
                            isinstance(message, aw.AdminDiscussionReadV2)
                            and isinstance(reply, aw.AdminDiscussionStateV2)
                        )
                    ):
                        _require(
                            condition=reply.projection == message.projection
                            and reply.query == message.query
                        )
                        result = reply
                    else:
                        raise PortalCoreRefusedError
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
            return result
        finally:
            self._busy = False
            self._operation = None

    async def write_book(
        self,
        security: PortalSecurity,
        facts: RequestFacts,
        cookie: object,
        selection: PortalAiBookWrite,
    ) -> PortalAiBookState | aw.AdminRefusedV2:
        reply = await self._write(
            security, facts, cookie, None, AdminVerb.CYCLE_SET, selection.model_dump(mode="python")
        )
        if isinstance(reply, aw.AdminRefusedV2):
            return reply
        if isinstance(reply, aw.AdminStateV2):
            state = _book_state(reply)
            if state.book == selection.book:
                return state
        raise PortalCoreRefusedError

    async def disable(
        self,
        security: PortalSecurity,
        facts: RequestFacts,
        cookie: object,
        provider: ProviderId,
        settings_sha256: str,
    ) -> aw.AdminStateV2 | aw.AdminRefusedV2:
        """One original HUMAN disable; no grant survives a connection await."""
        reply = await self._write(
            security,
            facts,
            cookie,
            provider,
            AdminVerb.PROVIDER_DISABLE,
            {"if_settings_sha256": settings_sha256},
        )
        if isinstance(reply, aw.AdminActionStateV2):
            raise PortalCoreRefusedError
        return reply

    async def claude_write(
        self,
        security: PortalSecurity,
        facts: RequestFacts,
        cookie: object,
        verb: AdminVerb,
        fields: dict[str, object],
    ) -> _WriteReply:
        """Claude-only HTTP adapter for the existing Core-owned commands."""
        _require(
            condition=type(verb) is AdminVerb
            and verb
            in (
                *aw.ACTION_VERBS,
                AdminVerb.SIGNIN_CODE,
                AdminVerb.PROVIDER_ENABLE,
                AdminVerb.TEST,
            )
        )
        return await self._write(security, facts, cookie, ProviderId.CLAUDE_CLI, verb, fields)

    async def _write(
        self,
        security: PortalSecurity,
        facts: RequestFacts,
        cookie: object,
        provider: ProviderId | None,
        verb: AdminVerb,
        fields: dict[str, object],
    ) -> _WriteReply:
        _require(
            condition=not self._closed
            and not self._busy
            and self._cleanup is None
            and os.geteuid() == _PORTAL_UID
            and type(security) is PortalSecurity
            and type(facts) is RequestFacts
            and (provider is None if verb is AdminVerb.CYCLE_SET else type(provider) is ProviderId)
        )
        method = WriteMethod.DELETE if verb is AdminVerb.ACCOUNT_REMOVE else WriteMethod.POST
        endpoint = _Endpoint(self._path)
        writer: asyncio.StreamWriter | None = None
        self._busy, self._operation = True, asyncio.current_task()
        try:
            try:
                async with asyncio.timeout(_TIMEOUT_S):
                    endpoint.open()
                    reader, writer = await asyncio.open_unix_connection(self._path)
                    original = _peer(writer, endpoint)
                    with security.paired_write(facts, cookie, method):
                        token = security._cookie(cookie)  # noqa: SLF001 -- Original same-owner cookie delegate, freshly source-checked above.
                        device = security._custody.lookup(token)  # noqa: SLF001 -- Original held custody lookup; only its record digest reaches this frame.
                        if type(device) is not DeviceRecord:
                            raise PortalCoreRefusedError
                        message = _write_request(verb, provider, device, fields)
                        frame = aw.encode_request(message)
                        _require(condition=not self._closed and _peer(writer, endpoint) == original)
                        writer.write(frame)
                    await writer.drain()
                    _require(condition=_peer(writer, endpoint) == original)
                    header = await reader.readexactly(FRAME_HEADER_BYTES)
                    body = await reader.readexactly(frame_length(header))
                    native_reply = aw.decode_reply(header + body)
                    _require(
                        condition=native_reply.request_id == message.request_id
                        and native_reply.v == _VERSION
                    )
                    reply = _write_reply(message, native_reply)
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

    def subscribe_signin(self, account_id: str, session_id: str) -> _SignInChannel:
        _require(condition=not self._closed and self._signin_channel is None)
        channel = _SignInChannel(self, account_id, session_id)
        self._signin_channel = channel
        return channel

    async def close(self) -> None:
        self.begin_close()
        channels = (self._market_channel, self._signin_channel)

        async def close_channels() -> None:
            results = await asyncio.gather(
                self._close_promotion_revocations(),
                *(channel.close() for channel in channels if channel is not None),
                return_exceptions=True,
            )
            failures = [result for result in results if isinstance(result, BaseException)]
            if len(failures) > 1:
                raise BaseExceptionGroup("Portal channel cleanup", failures)
            if failures:
                raise failures[0]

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
                await close_channels()
            except BaseException as secondary:
                if primary is not None:
                    raise primary from secondary
                raise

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


class _SignInChannel:
    """One private, independently reserved subscription to the original Core session."""

    def __init__(self, parent: PortalCoreClient, account_id: str, session_id: str) -> None:
        self._parent = parent
        self._endpoint = _Endpoint(parent._path)  # noqa: SLF001 -- Same protected Core binding.
        self._request = aw.AdminSignInSubscribeV2(
            v=2,
            request_id=os.urandom(16).hex(),
            verb="brain.stream",
            projection="private-signin/v1",
            provider_id=ProviderId.CLAUDE_CLI,
            account_id=account_id,
            session_id=session_id,
        )
        self._reader: asyncio.StreamReader | None = None
        self._writer: asyncio.StreamWriter | None = None
        self._identity: tuple[object, ...] | None = None
        self._operation: asyncio.Task[object] | None = None
        self._cleanup: asyncio.Task[None] | None = None
        self._sequence = 0
        self._closed = self._terminal = False

    def _current(self) -> None:
        _require(
            condition=not self._closed
            and not self._parent._closed  # noqa: SLF001 -- Reservation belongs to the current parent.
            and self._parent._signin_channel is self  # noqa: SLF001 -- Exclusive sign-in child.
            and self._endpoint.path == self._parent._path  # noqa: SLF001 -- Held socket path.
            and os.geteuid() == _PORTAL_UID
        )
        if self._writer is not None:
            _require(condition=_peer(self._writer, self._endpoint) == self._identity)

    async def _open(self) -> None:
        self._endpoint.open()
        self._reader, self._writer = await asyncio.open_unix_connection(
            self._endpoint.path, limit=hw.MAX_FRAME_BYTES + FRAME_HEADER_BYTES
        )
        self._identity = _peer(self._writer, self._endpoint)
        self._current()
        self._writer.write(aw.encode_request(self._request))
        await self._writer.drain()
        self._current()

    async def _frame(self) -> aw.AdminSignInEventV2:
        reader = self._reader
        if reader is None:
            raise PortalCoreRefusedError
        first = await reader.readexactly(1)
        self._current()
        async with asyncio.timeout(_TIMEOUT_S):
            header = first + await reader.readexactly(FRAME_HEADER_BYTES - 1)
            body = await reader.readexactly(frame_length(header))
            self._current()
            event = aw.decode_reply(header + body)
            if not isinstance(event, aw.AdminSignInEventV2):
                raise PortalCoreRefusedError
            request = self._request
            _require(
                condition=event.request_id == request.request_id
                and event.account_id == request.account_id
                and event.session_id == request.session_id
                and event.sequence == self._sequence
            )
            if event.terminal:
                _require(condition=await reader.read(1) == b"")
                self._current()
        self._sequence += 1
        self._terminal = event.terminal
        return event

    async def next(self) -> aw.AdminSignInEventV2:
        self._current()
        _require(condition=self._operation is None and not self._terminal)
        self._operation = asyncio.current_task()
        try:
            if self._reader is None:
                async with asyncio.timeout(_TIMEOUT_S):
                    await self._open()
                    return await self._frame()
            return await self._frame()
        except (OSError, TimeoutError, WireError, asyncio.IncompleteReadError):
            raise PortalCoreRefusedError from None
        finally:
            self._operation = None

    async def _retire(self) -> None:
        operation = self._operation
        primary: BaseException | None = None
        if operation is not None:
            operation.cancel()
            results = await asyncio.gather(operation, return_exceptions=True)
            result = results[0]
            if isinstance(result, BaseException) and not isinstance(result, asyncio.CancelledError):
                primary = result
        try:
            await _close_exchange(self._writer, self._endpoint)
        except BaseException as secondary:
            if primary is not None:
                raise primary from secondary
            raise
        self._writer = self._reader = None
        self._cleanup = None
        self._parent._signin_channel = None  # noqa: SLF001 -- Release only after physical cleanup.
        if primary is not None:
            raise primary

    async def close(self) -> None:
        if self._parent._signin_channel is not self:  # noqa: SLF001 -- Already retired.
            return
        self._closed = True
        if self._cleanup is None:
            self._cleanup = asyncio.create_task(self._retire())
        cleanup = self._cleanup
        cancelled: asyncio.CancelledError | None = None
        while not cleanup.done():
            try:
                await asyncio.shield(cleanup)
            except asyncio.CancelledError as error:
                if cancelled is None:
                    cancelled = error
            except BaseException as error:
                if cancelled is not None:
                    raise cancelled from error
                raise
        try:
            cleanup.result()
        except BaseException as error:
            if cancelled is not None and cancelled is not error:
                raise cancelled from error
            raise
        if cancelled is not None:
            raise cancelled
