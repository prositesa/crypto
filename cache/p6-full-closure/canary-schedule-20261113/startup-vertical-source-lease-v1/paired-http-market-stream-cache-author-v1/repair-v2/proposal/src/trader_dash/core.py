"""Closed private read and one paired HUMAN disable over native core.sock.

Only the actual portal process and Core peer can exchange the closed display
family. A query is DATA, not caller authentication. The future HTTP owner still
must check its actual current paired device before and after this private read.
No credentials, direct provider calls, generic admin verbs or retries exist.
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
from types import FunctionType, MethodType
from typing import TYPE_CHECKING, Final, cast

from trader_dash.security import PortalSecurity, http_source_check
from trader_domain import brain_adminwire as aw
from trader_domain import health_wire as hw
from trader_domain.brain_catalog import ProviderId
from trader_domain.brain_portal_view import BrainPortalView, PortalRead
from trader_domain.brain_records import AdminVerb
from trader_domain.health_wire import FRAME_HEADER_BYTES, WireError, frame_length
from trader_domain.portal_devices import DeviceRecord
from trader_domain.portal_http_prelude import WriteMethod
from trader_domain.portal_security import RequestFacts

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable
    from types import CodeType, TracebackType
    from typing import Self

_ABSENT: Final = object()
_CORE_UID: Final = 1001
_PORTAL_UID: Final = 1002
_SOCKET_MODE: Final = 0o660
_VERSION: Final = 2
_TIMEOUT_S: Final = 5.0
_DIRECTORY: Final = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
_PEER: Final = struct.Struct("3i")
_DISABLE_REQUEST: Final = aw.AdminWriteV2
_DISABLE_REPLIES: Final = (aw.AdminStateV2, aw.AdminRefusedV2)
_DISABLE_WIRE: Final = tuple(
    (
        name,
        function,
        function.__code__,
        tuple((key, function.__globals__.get(key, _ABSENT)) for key in function.__code__.co_names),
    )
    for name in ("encode_request", "decode_reply")
    for function in (cast("FunctionType", inspect.getattr_static(aw, name)),)
)


class PortalCoreRefusedError(ValueError):
    """Fixed refusal without any private request, response, path or peer text."""

    def __init__(self) -> None:
        super().__init__("PORTAL_CORE_READ_REFUSED")


def _require(*, condition: bool) -> None:
    if not condition:
        raise PortalCoreRefusedError


def _disable_sources() -> None:
    _require(condition=aw.AdminWriteV2 is _DISABLE_REQUEST)
    _require(
        condition=aw.AdminStateV2 is _DISABLE_REPLIES[0]
        and aw.AdminRefusedV2 is _DISABLE_REPLIES[1]
    )
    for name, function, code, bindings in _DISABLE_WIRE:
        _require(
            condition=inspect.getattr_static(aw, name) is function
            and function.__code__ is code
            and all(function.__globals__.get(key, _ABSENT) is value for key, value in bindings)
        )


_HEALTH_ORIGINALS: Final = hw._HEALTH_HTTP_ORIGINALS  # noqa: SLF001 -- The defining producer retains these originals before any consumer import.


def _health_sources() -> None:
    _require(condition=_HEALTH_ORIGINALS is hw._HEALTH_HTTP_ORIGINALS)  # noqa: SLF001 -- Compare the defining retained tuple, never adopt live aliases.
    for function, code, namespace, bindings, missing in _HEALTH_ORIGINALS:
        if type(function) is not FunctionType:
            raise PortalCoreRefusedError
        original_code: CodeType = function.__code__
        _require(
            condition=original_code is code
            and function.__globals__ is namespace
            and type(namespace) is dict
            and all(namespace.get(key, missing) is value for key, value in bindings)
        )
    _HEALTH_ORIGINALS[0][0]()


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
                    _disable_sources()
                    http_source_check(security)
                    with security.paired_write(facts, cookie, WriteMethod.POST):
                        token = security._cookie(cookie)  # noqa: SLF001 -- Original same-owner cookie delegate, freshly source-checked above.
                        device = security._call("lookup", token)  # noqa: SLF001 -- Original held custody lookup; only its record digest reaches this frame.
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
                        _disable_sources()
                        http_source_check(security)
                        _require(condition=not self._closed and _peer(writer, endpoint) == original)
                        writer.write(frame)
                    await writer.drain()
                    _require(condition=_peer(writer, endpoint) == original)
                    header = await reader.readexactly(FRAME_HEADER_BYTES)
                    body = await reader.readexactly(frame_length(header))
                    _disable_sources()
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
            _disable_sources()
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
        _health_sources()
        request_id = os.urandom(16).hex()
        frame = _HEALTH_ORIGINALS[1][0](request_id)
        endpoint = _Endpoint(self._path)
        writer: asyncio.StreamWriter | None = None
        self._busy, self._operation = True, asyncio.current_task()
        try:
            try:
                async with asyncio.timeout(_TIMEOUT_S):
                    endpoint.open()
                    reader, writer = await asyncio.open_unix_connection(self._path)
                    original = _peer(writer, endpoint)
                    _health_sources()
                    _require(condition=not self._closed)
                    writer.write(frame)
                    await writer.drain()
                    _require(condition=_peer(writer, endpoint) == original)
                    header = await reader.readexactly(FRAME_HEADER_BYTES)
                    _health_sources()
                    body = await reader.readexactly(_HEALTH_ORIGINALS[3][0](header))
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
                _health_sources()
                return _HEALTH_ORIGINALS[2][0](header + body, request_id)
            except (WireError, ValueError):
                raise PortalCoreRefusedError from None
        finally:
            self._busy, self._operation = False, None

    def begin_close(self) -> None:
        self._closed = True

    def subscribe(self, symbols: tuple[str, ...]) -> _MarketChannel:
        """Reserve one owned native market channel, independently of scalar requests."""
        function, code, namespace, bindings = _MARKET_NATIVE_GUARD
        if (
            function.__code__ is not code
            or function.__globals__ is not namespace
            or any(namespace.get(key, _ABSENT) is not value for key, value in bindings)
        ):
            raise _MARKET_ERROR("PORTAL_CORE_READ_REFUSED")
        function()
        _require(condition=not self._closed and self._market_channel is None)
        channel = _MarketChannel(self, symbols)
        self._market_channel = channel
        return channel

    async def close(self) -> None:
        self.begin_close()
        channel = self._market_channel
        factory, code, namespace, bindings = _MARKET_CLOSE_FACTORY

        async def close_market() -> None:
            if channel is None:
                return
            if (
                factory.__code__ is not code
                or factory.__globals__ is not namespace
                or any(namespace.get(key, _ABSENT) is not value for key, value in bindings)
            ):
                raise _MARKET_ERROR("PORTAL_CORE_READ_REFUSED")
            await factory(channel)()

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


_MARKET_WIRE_ORIGINALS: Final = hw.MARKET_CHANNEL_ORIGINALS


def _market_sources() -> None:
    # Authenticate owned callables with native storage before invoking any of them.
    for owner, metaclass, mro, bindings in _MARKET_NATIVE_CLASSES:
        current = type.__getattribute__(owner, "__dict__")
        current_mro = type.__getattribute__(owner, "__mro__")
        if (
            type(owner) is not metaclass
            or len(current_mro) != len(mro)
            or any(left is not right for left, right in zip(current_mro, mro, strict=True))
            or len(current) != len(bindings)
            or any(current.get(key, _ABSENT) is not value for key, value in bindings)
        ):
            raise _MARKET_ERROR("PORTAL_CORE_READ_REFUSED")
    for function, code, namespace, bindings, closure, contents in _MARKET_NATIVE_FUNCTIONS:
        if (
            function.__code__ is not code
            or function.__globals__ is not namespace
            or function.__closure__ is not closure
            or any(namespace.get(key, _ABSENT) is not value for key, value in bindings)
        ):
            raise _MARKET_ERROR("PORTAL_CORE_READ_REFUSED")
        try:
            if any(
                cell.cell_contents is not value
                for cell, value in zip(closure or (), contents, strict=True)
            ):
                raise _MARKET_ERROR("PORTAL_CORE_READ_REFUSED")
        except ValueError:
            raise _MARKET_ERROR("PORTAL_CORE_READ_REFUSED") from None
    for (
        wire_function,
        wire_code,
        wire_namespace,
        wire_bindings,
        wire_missing,
    ) in _MARKET_WIRE_ORIGINALS:
        if (
            wire_function.__code__ is not wire_code
            or wire_function.__globals__ is not wire_namespace
            or any(
                wire_namespace.get(key, wire_missing) is not value for key, value in wire_bindings
            )
        ):
            raise _MARKET_ERROR("PORTAL_CORE_READ_REFUSED")
    _MARKET_WIRE_ORIGINALS[0][0]()


def _market_cleanup_check() -> None:
    """Only native cleanup roots; a changed market decoder cannot prevent safe closing."""
    for owner, metaclass, mro, bindings in _MARKET_CLEANUP_CLASSES:
        current = type.__getattribute__(owner, "__dict__")
        current_mro = type.__getattribute__(owner, "__mro__")
        if (
            type(owner) is not metaclass
            or len(current_mro) != len(mro)
            or any(left is not right for left, right in zip(current_mro, mro, strict=True))
            or any(current.get(key, _ABSENT) is not value for key, value in bindings)
        ):
            raise _MARKET_ERROR("PORTAL_CORE_READ_REFUSED")
    for function, code, namespace, bindings, closure, contents in _MARKET_CLEANUP_FUNCTIONS:
        if (
            function.__code__ is not code
            or function.__globals__ is not namespace
            or function.__closure__ is not closure
            or any(namespace.get(key, _ABSENT) is not value for key, value in bindings)
        ):
            raise _MARKET_ERROR("PORTAL_CORE_READ_REFUSED")
        try:
            if any(
                cell.cell_contents is not value
                for cell, value in zip(closure or (), contents, strict=True)
            ):
                raise _MARKET_ERROR("PORTAL_CORE_READ_REFUSED")
        except ValueError:
            raise _MARKET_ERROR("PORTAL_CORE_READ_REFUSED") from None


def _market_cleanup_scope() -> Callable[[], None]:
    function, code, namespace, bindings = _MARKET_CLEANUP_GUARD
    if (
        function.__code__ is not code
        or function.__globals__ is not namespace
        or any(namespace.get(key, _ABSENT) is not value for key, value in bindings)
    ):
        raise _MARKET_ERROR("PORTAL_CORE_READ_REFUSED")
    function()
    refused = PortalCoreRefusedError()

    def check() -> None:
        if (
            function.__code__ is not code
            or function.__globals__ is not namespace
            or any(namespace.get(key, _ABSENT) is not value for key, value in bindings)
        ):
            raise refused
        function()

    return check


def _market_closer(channel: _MarketChannel) -> Callable[[], Awaitable[None]]:
    guard, code, namespace, bindings = _MARKET_CLEANUP_GUARD
    if (
        guard.__code__ is not code
        or guard.__globals__ is not namespace
        or any(namespace.get(key, _ABSENT) is not value for key, value in bindings)
    ):
        raise _MARKET_ERROR("PORTAL_CORE_READ_REFUSED")
    guard()
    check = _market_cleanup_scope()
    check_function = cast("FunctionType", check)
    check_code = check_function.__code__
    check_namespace = check_function.__globals__
    check_bindings = tuple((key, check_namespace.get(key, _ABSENT)) for key in check_code.co_names)
    check_closure = check_function.__closure__
    check_contents = tuple(cell.cell_contents for cell in check_closure or ())
    function = _MARKET_CLOSE_FUNCTION
    refused = _MARKET_ERROR("PORTAL_CORE_READ_REFUSED")

    async def close() -> None:
        # The selected runtime-created callback is part of this retained owner.
        # A mutation revokes it; the known original physical closer still runs.
        valid = (
            check_function.__code__ is check_code
            and check_function.__globals__ is check_namespace
            and check_function.__closure__ is check_closure
            and all(check_namespace.get(key, _ABSENT) is value for key, value in check_bindings)
        )
        try:
            valid = valid and all(
                cell.cell_contents is value
                for cell, value in zip(check_closure or (), check_contents, strict=True)
            )
        except ValueError:
            valid = False
        if (
            guard.__code__ is not code
            or guard.__globals__ is not namespace
            or any(namespace.get(key, _ABSENT) is not value for key, value in bindings)
        ):
            raise refused
        guard()
        if valid:
            check()
        await function(channel)
        if not valid:
            raise refused

    return close


def _market_endpoint_storage(channel: _MarketChannel) -> _Endpoint:
    endpoint, storage, path, directories, _methods = channel._endpoint_origin  # noqa: SLF001 -- Original channel-owned native endpoint witness.
    if (
        type(endpoint) is not _Endpoint
        or channel._endpoint is not endpoint  # noqa: SLF001 -- Same original channel owner.
        or object.__getattribute__(endpoint, "__dict__") is not storage
        or type(storage) is not dict
        or storage.get("path") is not path
        or path is not channel._path  # noqa: SLF001 -- Same original channel owner.
        or type(storage.get("directories")) is not list
        or type(directories) is not list
        or "socket_identity" not in storage
    ):
        raise _MARKET_ERROR("PORTAL_CORE_READ_REFUSED")
    return endpoint


def _market_endpoint(channel: _MarketChannel) -> _Endpoint:
    endpoint = _market_endpoint_storage(channel)
    storage = object.__getattribute__(endpoint, "__dict__")
    if (
        set(storage) != {"path", "directories", "socket_identity"}
        or storage["directories"] is not channel._endpoint_origin[3]  # noqa: SLF001 -- Still-open native ownership anchor.
    ):
        raise _MARKET_ERROR("PORTAL_CORE_READ_REFUSED")
    retained_methods: tuple[object, ...] = channel._endpoint_origin[4]  # noqa: SLF001 -- Retained before channel exposure.
    for name, original, selected in zip(
        ("open", "check", "_open_directory", "close"),
        _MARKET_ENDPOINT_FUNCTIONS,
        retained_methods,
        strict=True,
    ):
        bound = object.__getattribute__(endpoint, name)
        if (
            type(selected) is not MethodType
            or selected.__self__ is not endpoint
            or selected.__func__ is not original
            or type(bound) is not MethodType
            or bound.__self__ is not endpoint
            or bound.__func__ is not original
        ):
            raise _MARKET_ERROR("PORTAL_CORE_READ_REFUSED")
    return endpoint


def _market_scope(
    channel: _MarketChannel,
) -> tuple[Callable[[], None], Callable[[], Awaitable[None]], Callable[[], None]]:
    function, code, namespace, bindings = _MARKET_NATIVE_GUARD
    if (
        function.__code__ is not code
        or function.__globals__ is not namespace
        or any(namespace.get(key, _ABSENT) is not value for key, value in bindings)
    ):
        raise _MARKET_ERROR("PORTAL_CORE_READ_REFUSED")
    function()
    current = _MARKET_CURRENT_FUNCTION
    close = _market_closer(channel)
    refused = PortalCoreRefusedError()

    def sources() -> None:
        if (
            function.__code__ is not code
            or function.__globals__ is not namespace
            or any(namespace.get(key, _ABSENT) is not value for key, value in bindings)
        ):
            raise refused
        function()

    def check() -> None:
        sources()
        current(channel)

    return check, close, sources


async def _market_close_exchange(writer: asyncio.StreamWriter | None, endpoint: _Endpoint) -> None:
    check = _market_cleanup_scope()
    close = _MARKET_ENDPOINT_CLOSE
    try:
        if writer is not None:
            writer.close()
            async with asyncio.timeout(_TIMEOUT_S):
                await writer.wait_closed()
            check()
    except BaseException as primary:
        try:
            check()
            close(endpoint)
        except BaseException as secondary:
            raise primary from secondary
        raise
    else:
        check()
        close(endpoint)


class _MarketChannel:
    """One pull channel; no buffer, public auth grant, snapshot or retry."""

    def __init__(self, parent: PortalCoreClient, symbols: tuple[str, ...]) -> None:
        _market_sources()
        _require(condition=type(parent) is PortalCoreClient and not parent._closed)  # noqa: SLF001 -- Two fixed native owners and their declaring-source witness.
        self._parent = parent
        self._path = parent._path  # noqa: SLF001 -- Two fixed native owners and their declaring-source witness.
        self._request_id = os.urandom(16).hex()
        self._frame = _MARKET_WIRE_ORIGINALS[1][0](symbols, self._request_id)
        self._endpoint = _Endpoint(self._path)
        self._endpoint_origin = (
            self._endpoint,
            object.__getattribute__(self._endpoint, "__dict__"),
            self._path,
            self._endpoint.directories,
            (
                self._endpoint.open,
                self._endpoint.check,
                self._endpoint._open_directory,  # noqa: SLF001 -- Original same-file endpoint operation.
                self._endpoint.close,
            ),
        )
        self._writer: asyncio.StreamWriter | None = None
        self._reader: asyncio.StreamReader | None = None
        self._peer_identity: tuple[object, ...] | None = None
        self._operation: asyncio.Task[bytes | None] | None = None
        self._cleanup: asyncio.Task[None] | None = None
        self._closer = _market_closer(self)
        close_function = cast("FunctionType", self._closer)
        self._closer_origin = (
            close_function,
            close_function.__code__,
            close_function.__globals__,
            close_function.__closure__,
            tuple(cell.cell_contents for cell in close_function.__closure__ or ()),
        )
        self._entered = False
        self._closed = False
        self._sequence = 0
        self._loss = (0, 0, 0)

    def _current(self) -> None:
        _market_sources()
        storage = object.__getattribute__(self, "__dict__")
        if type(storage) is not dict or set(storage) != _MARKET_CHANNEL_FIELDS:
            raise PortalCoreRefusedError
        _market_endpoint(self)
        _require(
            condition=not self._closed
            and not self._parent._closed  # noqa: SLF001 -- Two fixed native owners and their declaring-source witness.
            and self._parent._market_channel is self  # noqa: SLF001 -- Two fixed native owners and their declaring-source witness.
            and self._parent._path is self._path  # noqa: SLF001 -- Two fixed native owners and their declaring-source witness.
            and os.geteuid() == _PORTAL_UID
        )
        if self._writer is not None:
            _require(condition=_peer(self._writer, self._endpoint) == self._peer_identity)

    async def _frame_read(self) -> bytes | None:
        check, _close, _sources = _market_scope(self)
        check()
        reader = self._reader
        if reader is None:
            raise PortalCoreRefusedError
        first = await reader.read(1)
        check()
        if not first:
            return None
        async with asyncio.timeout(_TIMEOUT_S):
            header = first + await reader.readexactly(FRAME_HEADER_BYTES - 1)
            check()
            size = _MARKET_WIRE_ORIGINALS[4][0](header)
            body = await reader.readexactly(size)
            check()
        return header + body

    async def _open(self) -> bytes | None:
        check, _close, sources = _market_scope(self)
        check()
        storage = object.__getattribute__(self, "__dict__")
        async with asyncio.timeout(_TIMEOUT_S):
            endpoint = _market_endpoint(self)
            _MARKET_ENDPOINT_FUNCTIONS[0](endpoint)
            reader, writer = await asyncio.open_unix_connection(
                self._path, limit=hw.MAX_FRAME_BYTES + FRAME_HEADER_BYTES
            )
            storage["_reader"], storage["_writer"] = reader, writer
            sources()
            _market_endpoint(self)
            self._peer_identity = _peer(writer, self._endpoint)
            check()
            writer.write(self._frame)
            await writer.drain()
            check()
            frame = await self._frame_read()
            if frame is None:
                raise PortalCoreRefusedError
            _MARKET_WIRE_ORIGINALS[2][0](frame, self._request_id)
            check()
        return None

    async def __aenter__(self) -> Self:
        check, close, _sources = _market_scope(self)
        check()
        storage = object.__getattribute__(self, "__dict__")
        refused = PortalCoreRefusedError()
        _require(condition=not self._entered and self._operation is None)
        self._entered = True
        task = self._operation = asyncio.create_task(self._open())
        try:
            await task
            check()
        except (OSError, TimeoutError, WireError, ValueError, asyncio.IncompleteReadError):
            try:
                await close()
            except BaseException as secondary:
                raise refused from secondary
            raise refused from None
        except BaseException as primary:
            try:
                await close()
            except BaseException as secondary:
                raise primary from secondary
            raise
        finally:
            if task.done():
                storage["_operation"] = None
        return self

    async def __aexit__(
        self,
        _kind: type[BaseException] | None,
        primary: BaseException | None,
        _traceback: TracebackType | None,
    ) -> None:
        try:
            check = _market_cleanup_scope()
            check()
            close, code, namespace, closure, contents = self._closer_origin
            valid = (
                self._closer is close
                and close.__code__ is code
                and close.__globals__ is namespace
                and close.__closure__ is closure
                and all(
                    cell.cell_contents is value
                    for cell, value in zip(closure or (), contents, strict=True)
                )
            )
        except ValueError as secondary:
            if primary is not None:
                raise primary from secondary
            raise
        if not valid:
            refused = _MARKET_ERROR("PORTAL_CORE_READ_REFUSED")
            if primary is not None:
                raise primary from refused
            raise refused
        try:
            await close()
        except BaseException as secondary:
            if primary is not None:
                raise primary from secondary
            raise

    async def next(self) -> hw.MarketUpdate:
        check, close, _sources = _market_scope(self)
        storage = object.__getattribute__(self, "__dict__")
        refused = PortalCoreRefusedError()
        _require(condition=self._entered and self._operation is None)
        task: asyncio.Task[bytes | None] | None = None
        update: hw.MarketUpdate | None = None
        try:
            check()
            task = self._operation = asyncio.create_task(self._frame_read())
            frame = await task
            check()
            if frame is not None:
                update = _MARKET_WIRE_ORIGINALS[3][0](frame, self._request_id)
                check()
                counts = (update.dropped, update.conflated, update.rejected)
                _require(
                    condition=update.sequence == self._sequence + 1
                    and all(current >= old for current, old in zip(counts, self._loss, strict=True))
                )
                self._sequence, self._loss = update.sequence, counts
        except (OSError, TimeoutError, WireError, ValueError, asyncio.IncompleteReadError):
            try:
                await close()
            except BaseException as secondary:
                raise refused from secondary
            raise refused from None
        except BaseException as primary:
            try:
                await close()
            except BaseException as secondary:
                raise primary from secondary
            raise
        else:
            if update is None:
                await close()
                raise StopAsyncIteration
            return update
        finally:
            if task is not None and task.done():
                storage["_operation"] = None

    async def close(self) -> None:
        check = _market_cleanup_scope()
        check()
        endpoint = _market_endpoint_storage(self)
        if self._closed and self._cleanup is None and self._parent._market_channel is not self:  # noqa: SLF001 -- Same native channel owner.
            return
        self._closed = True
        task = self._operation
        primary: BaseException | None = None
        if task is not None and task is not asyncio.current_task():
            task.cancel()
            result = await asyncio.gather(task, return_exceptions=True)
            check()
            if isinstance(result[0], BaseException) and not isinstance(
                result[0], asyncio.CancelledError
            ):
                primary = result[0]
        cleanup = self._cleanup
        if cleanup is None:
            cleanup = self._cleanup = asyncio.create_task(
                _market_close_exchange(self._writer, endpoint)
            )
        try:
            await asyncio.shield(cleanup)
            check()
        except BaseException as secondary:
            try:
                await asyncio.shield(cleanup)
                check()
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
                if self._parent._market_channel is self:  # noqa: SLF001 -- Two fixed native owners and their declaring-source witness.
                    self._parent._market_channel = None  # noqa: SLF001 -- Two fixed native owners and their declaring-source witness.
        if primary is not None:
            raise primary


_MARKET_CHANNEL_FIELDS: Final = frozenset(
    {
        "_parent",
        "_path",
        "_request_id",
        "_frame",
        "_endpoint",
        "_endpoint_origin",
        "_writer",
        "_reader",
        "_peer_identity",
        "_operation",
        "_cleanup",
        "_closer",
        "_closer_origin",
        "_entered",
        "_closed",
        "_sequence",
        "_loss",
    }
)
_MARKET_ERROR: Final = ValueError
_MARKET_CURRENT_FUNCTION: Final = _MarketChannel._current  # noqa: SLF001 -- Original same-file channel delegate.
_MARKET_CLOSE_FUNCTION: Final = _MarketChannel.close
_MARKET_ENDPOINT_CLOSE: Final = _Endpoint.close
_MARKET_ENDPOINT_FUNCTIONS: Final = (
    _Endpoint.open,
    _Endpoint.check,
    _Endpoint._open_directory,  # noqa: SLF001 -- Original same-file endpoint operation.
    _Endpoint.close,
)

_MARKET_NATIVE_CLASSES: Final = tuple(
    (
        owner,
        type(owner),
        type.__getattribute__(owner, "__mro__"),
        tuple(type.__getattribute__(owner, "__dict__").items()),
    )
    for owner in (PortalCoreClient, _MarketChannel, _Endpoint, PortalCoreRefusedError)
)
_MARKET_CLEANUP_CLASSES: Final = tuple(
    (
        owner,
        metaclass,
        mro,
        tuple(
            (key, dict(bindings).get(key, _ABSENT))
            for key in (
                "__dict__",
                "__getattribute__",
                "__setattr__",
                "__delattr__",
                *fields,
            )
        ),
    )
    for owner, metaclass, mro, bindings in _MARKET_NATIVE_CLASSES
    for fields in (
        ("_closed", "_market_channel", "_path")
        if owner is PortalCoreClient
        else tuple(_MARKET_CHANNEL_FIELDS)
        if owner is _MarketChannel
        else ("path", "directories", "socket_identity")
        if owner is _Endpoint
        else tuple(key for key, _value in bindings),
    )
)
_MARKET_NATIVE_FUNCTIONS: Final = tuple(
    (
        function,
        function.__code__,
        function.__globals__,
        tuple(
            (key, function.__globals__.get(key, _ABSENT))
            for key in function.__code__.co_names
            if key
            not in (
                "_MARKET_NATIVE_FUNCTIONS",
                "_MARKET_NATIVE_GUARD",
                "_MARKET_CLEANUP_GUARD",
                "_MARKET_CLEANUP_FUNCTIONS",
                "_MARKET_CLOSE_FACTORY",
            )
        ),
        function.__closure__,
        tuple(cell.cell_contents for cell in function.__closure__ or ()),
    )
    for raw in (
        _identity,
        _directory,
        _market_sources,
        _market_scope,
        _market_cleanup_check,
        _market_cleanup_scope,
        _market_closer,
        _market_endpoint_storage,
        _market_endpoint,
        _market_close_exchange,
        _peer,
        _close_exchange,
        _require,
        PortalCoreRefusedError.__init__,
        PortalCoreClient.__init__,
        PortalCoreClient.subscribe,
        PortalCoreClient.begin_close,
        PortalCoreClient.close,
        _Endpoint.__init__,
        _Endpoint.open,
        _Endpoint._open_directory,  # noqa: SLF001 -- Two fixed native owners and their declaring-source witness.
        _Endpoint.check,
        _Endpoint.close,
        _MarketChannel.__init__,
        _MarketChannel._current,  # noqa: SLF001 -- Two fixed native owners and their declaring-source witness.
        _MarketChannel._frame_read,  # noqa: SLF001 -- Two fixed native owners and their declaring-source witness.
        _MarketChannel._open,  # noqa: SLF001 -- Two fixed native owners and their declaring-source witness.
        _MarketChannel.__aenter__,
        _MarketChannel.__aexit__,
        _MarketChannel.next,
        _MarketChannel.close,
    )
    for function in (cast("FunctionType", raw),)
)

_MARKET_CLEANUP_FUNCTIONS: Final = tuple(
    row
    for row in _MARKET_NATIVE_FUNCTIONS
    if row[0]
    in (
        _market_cleanup_check,
        _market_cleanup_scope,
        _market_closer,
        _market_endpoint_storage,
        _market_close_exchange,
        _require,
        _identity,
        PortalCoreRefusedError.__init__,
        _Endpoint.close,
        _MarketChannel.close,
    )
)
_MARKET_NATIVE_GUARD: Final = (
    _market_sources,
    _market_sources.__code__,
    _market_sources.__globals__,
    tuple(
        (key, _market_sources.__globals__.get(key, _ABSENT))
        for key in _market_sources.__code__.co_names
    ),
)
_MARKET_CLEANUP_GUARD: Final = (
    _market_cleanup_check,
    _market_cleanup_check.__code__,
    _market_cleanup_check.__globals__,
    tuple(
        (key, _market_cleanup_check.__globals__.get(key, _ABSENT))
        for key in _market_cleanup_check.__code__.co_names
    ),
)

_MARKET_CLOSE_FACTORY: Final = (
    _market_closer,
    _market_closer.__code__,
    _market_closer.__globals__,
    tuple(
        (key, _market_closer.__globals__.get(key, _ABSENT))
        for key in _market_closer.__code__.co_names
    ),
)
