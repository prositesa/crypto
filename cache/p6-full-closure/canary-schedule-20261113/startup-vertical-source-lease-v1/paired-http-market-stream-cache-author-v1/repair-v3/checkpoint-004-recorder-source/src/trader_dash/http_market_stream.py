"""One paired public market relay, retaining native lifetime and bounded pull pressure.

No listener, reconnect, snapshot or private data. The app authenticates the fixed
source witness before construction; this owner rechecks it across every await.
"""

from __future__ import annotations

import asyncio
import inspect
from types import CellType, CodeType, FunctionType, MethodType
from typing import TYPE_CHECKING, Final, NamedTuple, cast
from urllib.parse import parse_qsl

from trader_dash import core as core_source
from trader_domain import health_wire as wire
from trader_domain import portal_security as policy
from trader_domain.canonical_json import canonical_bytes

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable

    from trader_dash import app as http_types
    from trader_dash.core import PortalCoreClient
    from trader_dash.security import PortalSecurity

PATH: Final = "/api/v1/market/stream"
_RECHECK_S: Final = 1.0
_QUERY_BYTES: Final = 64 * 132
_ABSENT: Final = object()
_NATIVE_ERROR_NEW: Final = RuntimeError.__new__
_NATIVE_ERROR_INIT: Final = BaseException.__init__


class StreamHeldError(RuntimeError):
    def __init__(self) -> None:
        super().__init__("PORTAL_STREAM_SOURCE_HELD")


_HELD_ERROR: Final = StreamHeldError


class _DisconnectedError(Exception):
    pass


class _Closer(NamedTuple):
    function: FunctionType
    code: CodeType
    namespace: dict[str, object]
    closure: tuple[CellType, ...] | None
    contents: tuple[object, ...]


def stream_query(query: bytes) -> tuple[str, ...]:
    """One exact symbols field; the original wire validates each symbol and uniqueness."""
    if type(query) is not bytes or not 0 < len(query) <= _QUERY_BYTES:
        raise ValueError("PORTAL_STREAM_QUERY")
    rows = parse_qsl(
        query.decode("ascii"),
        keep_blank_values=True,
        strict_parsing=True,
        encoding="utf-8",
        errors="strict",
    )
    if len(rows) != 1 or rows[0][0] != "symbols":
        raise ValueError("PORTAL_STREAM_QUERY")
    symbols = tuple(rows[0][1].split(","))
    _WIRE_CHECK()
    _WIRE_REQUEST(symbols, "0" * 32)
    return symbols


def stream_source_check() -> None:
    """Finite module witness; the app retains the complete table before first use."""
    for cls, metaclass, mro, values in _CLASS_ROWS:
        current = type.__getattribute__(cls, "__dict__")
        if (
            type(cls) is not metaclass
            or type.__getattribute__(cls, "__mro__") != mro
            or len(current) != len(values)
            or any(current.get(key, _ABSENT) is not value for key, value in values)
        ):
            error = _NATIVE_ERROR_NEW(_HELD_ERROR, "PORTAL_STREAM_SOURCE_HELD")
            _NATIVE_ERROR_INIT(error, "PORTAL_STREAM_SOURCE_HELD")
            raise error from None
    for owner, name, function, code, namespace, bindings, closure, contents in _SOURCE_ROWS:
        if (
            (
                namespace.get(name, _ABSENT)
                if owner is None
                else inspect.getattr_static(owner, name, _ABSENT)
            )
            is not function
            or function.__code__ is not code
            or function.__globals__ is not namespace
            or function.__closure__ is not closure
            or any(namespace.get(key, _ABSENT) is not value for key, value in bindings)
        ):
            error = _NATIVE_ERROR_NEW(_HELD_ERROR, "PORTAL_STREAM_SOURCE_HELD")
            _NATIVE_ERROR_INIT(error, "PORTAL_STREAM_SOURCE_HELD")
            raise error from None
        try:
            if len(closure or ()) != len(contents) or any(
                cell.cell_contents is not value
                for cell, value in zip(() if closure is None else closure, contents, strict=True)
            ):
                error = _NATIVE_ERROR_NEW(_HELD_ERROR, "PORTAL_STREAM_SOURCE_HELD")
                _NATIVE_ERROR_INIT(error, "PORTAL_STREAM_SOURCE_HELD")
                raise error from None
        except ValueError:
            error = _NATIVE_ERROR_NEW(_HELD_ERROR, "PORTAL_STREAM_SOURCE_HELD")
            _NATIVE_ERROR_INIT(error, "PORTAL_STREAM_SOURCE_HELD")
            raise error from None
    if wire.MARKET_CHANNEL_ORIGINALS is not _WIRE_ORIGINS:
        error = _NATIVE_ERROR_NEW(_HELD_ERROR, "PORTAL_STREAM_SOURCE_HELD")
        _NATIVE_ERROR_INIT(error, "PORTAL_STREAM_SOURCE_HELD")
        raise error from None
    for wire_function, wire_code, wire_namespace, wire_bindings, missing in _WIRE_ORIGINS:
        if (
            wire_function.__code__ is not wire_code
            or wire_function.__globals__ is not wire_namespace
            or any(wire_namespace.get(key, missing) is not value for key, value in wire_bindings)
        ):
            error = _NATIVE_ERROR_NEW(_HELD_ERROR, "PORTAL_STREAM_SOURCE_HELD")
            _NATIVE_ERROR_INIT(error, "PORTAL_STREAM_SOURCE_HELD")
            raise error from None
    _WIRE_CHECK()


def _event(update: wire.MarketUpdate) -> bytes:
    _WIRE_CHECK()
    if type(update) is not _UPDATE:
        error = _NATIVE_ERROR_NEW(_HELD_ERROR, "PORTAL_STREAM_SOURCE_HELD")
        _NATIVE_ERROR_INIT(error, "PORTAL_STREAM_SOURCE_HELD")
        raise error from None
    payload = _CANONICAL(_MODEL_DUMP(update, mode="python"))
    if not 0 < len(payload) <= wire.MAX_FRAME_BYTES or b"\n" in payload or b"\r" in payload:
        error = _NATIVE_ERROR_NEW(_HELD_ERROR, "PORTAL_STREAM_SOURCE_HELD")
        _NATIVE_ERROR_INIT(error, "PORTAL_STREAM_SOURCE_HELD")
        raise error from None
    _WIRE_CHECK()
    return b"event: market\ndata: " + payload + b"\n\n"


class HTTPMarketStream:
    """One owned stream; a failed physical retirement keeps the reservation visible."""

    def __init__(
        self,
        security: PortalSecurity,
        client: PortalCoreClient,
        facts: policy.RequestFacts,
        cookie: object,
        current: Callable[[], None],
    ) -> None:
        stream_source_check()
        self._security, self._client = security, client
        self._facts, self._cookie = facts, cookie
        self._current = current
        if type(current) is not MethodType:
            error = _NATIVE_ERROR_NEW(_HELD_ERROR, "PORTAL_STREAM_SOURCE_HELD")
            _NATIVE_ERROR_INIT(error, "PORTAL_STREAM_SOURCE_HELD")
            raise error from None
        function = current.__func__
        self._current_origin = (
            current.__self__,
            function,
            function.__code__,
            function.__globals__,
            function.__closure__,
        )
        self._channel: core_source._MarketChannel | None = None
        self._channel_close: Callable[[], Awaitable[None]] | None = None
        self._closed = False
        self._operation: asyncio.Task[object] | None = None
        self._disconnect: asyncio.Task[None] | None = None
        self._watcher: asyncio.Task[None] | None = None
        self._cleanup: asyncio.Task[None] | None = None
        self._source = (
            stream_source_check,
            stream_source_check.__code__,
            stream_source_check.__globals__,
            _SOURCE_ROWS,
        )
        self._cleanup_source = _FINISH_ORIGIN
        self._retired = False
        self._closer_origin: _Closer | None = None
        self._authority = (security, client, facts, cookie, current)
        self._check()

    def _check(self) -> None:
        if type(self) is not HTTPMarketStream:
            error = _NATIVE_ERROR_NEW(_HELD_ERROR, "PORTAL_STREAM_SOURCE_HELD")
            _NATIVE_ERROR_INIT(error, "PORTAL_STREAM_SOURCE_HELD")
            raise error from None
        storage = object.__getattribute__(self, "__dict__")
        if (
            type(storage) is not dict
            or set(storage) != _FIELDS
            or any(
                storage.get(name) is not value
                for name, value in zip(
                    ("_security", "_client", "_facts", "_cookie", "_current"),
                    self._authority,
                    strict=True,
                )
            )
        ):
            error = _NATIVE_ERROR_NEW(_HELD_ERROR, "PORTAL_STREAM_SOURCE_HELD")
            _NATIVE_ERROR_INIT(error, "PORTAL_STREAM_SOURCE_HELD")
            raise error from None
        function, code, namespace, rows = self._source
        if (
            function is not stream_source_check
            or function.__code__ is not code
            or function.__globals__ is not namespace
            or namespace.get("_SOURCE_ROWS") is not rows
        ):
            error = _NATIVE_ERROR_NEW(_HELD_ERROR, "PORTAL_STREAM_SOURCE_HELD")
            _NATIVE_ERROR_INIT(error, "PORTAL_STREAM_SOURCE_HELD")
            raise error from None
        function()
        core_function, core_code, core_namespace, core_bindings = _CORE_GUARD
        if (
            core_function is not _CORE_CHECK
            or core_function.__code__ is not core_code
            or core_function.__globals__ is not core_namespace
            or any(core_namespace.get(key, _ABSENT) is not value for key, value in core_bindings)
        ):
            error = _NATIVE_ERROR_NEW(_HELD_ERROR, "PORTAL_STREAM_SOURCE_HELD")
            _NATIVE_ERROR_INIT(error, "PORTAL_STREAM_SOURCE_HELD")
            raise error from None
        core_function()
        for name, original in _METHODS:
            if inspect.getattr_static(self, name, _ABSENT) is not original:
                error = _NATIVE_ERROR_NEW(_HELD_ERROR, "PORTAL_STREAM_SOURCE_HELD")
                _NATIVE_ERROR_INIT(error, "PORTAL_STREAM_SOURCE_HELD")
                raise error from None
        owner, current, current_code, current_globals, closure = self._current_origin
        if (
            type(self._current) is not MethodType
            or self._current.__self__ is not owner
            or self._current.__func__ is not current
            or current.__code__ is not current_code
            or current.__globals__ is not current_globals
            or current.__closure__ is not closure
        ):
            error = _NATIVE_ERROR_NEW(_HELD_ERROR, "PORTAL_STREAM_SOURCE_HELD")
            _NATIVE_ERROR_INIT(error, "PORTAL_STREAM_SOURCE_HELD")
            raise error from None
        if self._closed:
            error = _NATIVE_ERROR_NEW(_HELD_ERROR, "PORTAL_STREAM_SOURCE_HELD")
            _NATIVE_ERROR_INIT(error, "PORTAL_STREAM_SOURCE_HELD")
            raise error from None
        current(owner)
        with self._security.paired_stream(self._facts, self._cookie):
            pass

    async def _deliver(self, send: http_types.HTTPSend, message: http_types.HTTPMessage) -> None:
        check, check_code, check_namespace, check_bindings = _CHECK_ORIGIN
        if (
            check.__code__ is not check_code
            or check.__globals__ is not check_namespace
            or any(check_namespace.get(key, _ABSENT) is not value for key, value in check_bindings)
        ):
            error = _NATIVE_ERROR_NEW(_HELD_ERROR, "PORTAL_STREAM_SOURCE_HELD")
            _NATIVE_ERROR_INIT(error, "PORTAL_STREAM_SOURCE_HELD")
            raise error from None
        check(self)
        with self._security.paired_stream(self._facts, self._cookie):
            await send(message)
        if (
            check.__code__ is not check_code
            or check.__globals__ is not check_namespace
            or any(check_namespace.get(key, _ABSENT) is not value for key, value in check_bindings)
        ):
            error = _NATIVE_ERROR_NEW(_HELD_ERROR, "PORTAL_STREAM_SOURCE_HELD")
            _NATIVE_ERROR_INIT(error, "PORTAL_STREAM_SOURCE_HELD")
            raise error from None
        check(self)

    async def _watch(self) -> None:
        check, check_code, check_namespace, check_bindings = _CHECK_ORIGIN
        while True:
            if (
                check.__code__ is not check_code
                or check.__globals__ is not check_namespace
                or any(
                    check_namespace.get(key, _ABSENT) is not value for key, value in check_bindings
                )
            ):
                error = _NATIVE_ERROR_NEW(_HELD_ERROR, "PORTAL_STREAM_SOURCE_HELD")
                _NATIVE_ERROR_INIT(error, "PORTAL_STREAM_SOURCE_HELD")
                raise error from None
            check(self)
            await asyncio.sleep(_RECHECK_S)
            if (
                check.__code__ is not check_code
                or check.__globals__ is not check_namespace
                or any(
                    check_namespace.get(key, _ABSENT) is not value for key, value in check_bindings
                )
            ):
                error = _NATIVE_ERROR_NEW(_HELD_ERROR, "PORTAL_STREAM_SOURCE_HELD")
                _NATIVE_ERROR_INIT(error, "PORTAL_STREAM_SOURCE_HELD")
                raise error from None
            check(self)

    async def _disconnected(self, receive: http_types.HTTPReceive) -> None:
        message = await receive()
        if message["type"] != "http.disconnect":
            raise ValueError("PORTAL_STREAM_REQUEST_AFTER_BODY")

    async def _wait(self, operation: asyncio.Task[object]) -> object:
        self._operation = operation
        check, check_code, check_namespace, check_bindings = _CHECK_ORIGIN
        if (
            check.__code__ is not check_code
            or check.__globals__ is not check_namespace
            or any(check_namespace.get(key, _ABSENT) is not value for key, value in check_bindings)
        ):
            error = _NATIVE_ERROR_NEW(_HELD_ERROR, "PORTAL_STREAM_SOURCE_HELD")
            _NATIVE_ERROR_INIT(error, "PORTAL_STREAM_SOURCE_HELD")
            raise error from None
        check(self)
        disconnect, watcher = self._disconnect, self._watcher
        if disconnect is None or watcher is None:
            error = _NATIVE_ERROR_NEW(_HELD_ERROR, "PORTAL_STREAM_SOURCE_HELD")
            _NATIVE_ERROR_INIT(error, "PORTAL_STREAM_SOURCE_HELD")
            raise error from None
        done, _pending = await asyncio.wait(
            (operation, disconnect, watcher), return_when=asyncio.FIRST_COMPLETED
        )
        if (
            check.__code__ is not check_code
            or check.__globals__ is not check_namespace
            or any(check_namespace.get(key, _ABSENT) is not value for key, value in check_bindings)
        ):
            error = _NATIVE_ERROR_NEW(_HELD_ERROR, "PORTAL_STREAM_SOURCE_HELD")
            _NATIVE_ERROR_INIT(error, "PORTAL_STREAM_SOURCE_HELD")
            raise error from None
        check(self)
        if disconnect in done:
            disconnect.result()
            raise _DisconnectedError
        if watcher in done:
            watcher.result()
            error = _NATIVE_ERROR_NEW(_HELD_ERROR, "PORTAL_STREAM_SOURCE_HELD")
            _NATIVE_ERROR_INIT(error, "PORTAL_STREAM_SOURCE_HELD")
            raise error from None
        self._operation = None
        return operation.result()

    async def _relay(self, symbols: tuple[str, ...], send: http_types.HTTPSend) -> None:
        check, check_code, check_namespace, check_bindings = _CHECK_ORIGIN
        wait = self._wait
        if (
            check.__code__ is not check_code
            or check.__globals__ is not check_namespace
            or any(check_namespace.get(key, _ABSENT) is not value for key, value in check_bindings)
        ):
            error = _NATIVE_ERROR_NEW(_HELD_ERROR, "PORTAL_STREAM_SOURCE_HELD")
            _NATIVE_ERROR_INIT(error, "PORTAL_STREAM_SOURCE_HELD")
            raise error from None
        check(self)
        channel = self._channel = self._client.subscribe(symbols)
        closer = _CORE_CLOSER(channel)
        self._channel_close = closer
        self._closer_origin = _Closer(
            cast("FunctionType", closer),
            closer.__code__,
            closer.__globals__,
            closer.__closure__,
            tuple(cell.cell_contents for cell in closer.__closure__ or ()),
        )
        await wait(asyncio.create_task(channel.__aenter__()))
        if (
            check.__code__ is not check_code
            or check.__globals__ is not check_namespace
            or any(check_namespace.get(key, _ABSENT) is not value for key, value in check_bindings)
        ):
            error = _NATIVE_ERROR_NEW(_HELD_ERROR, "PORTAL_STREAM_SOURCE_HELD")
            _NATIVE_ERROR_INIT(error, "PORTAL_STREAM_SOURCE_HELD")
            raise error from None
        check(self)
        headers = [
            (key.lower().encode("ascii"), value.encode("ascii"))
            for key, value in policy.response_headers(policy.ResponseKind.STREAM)
        ]
        headers.append((b"content-type", b"text/event-stream"))
        await wait(
            asyncio.create_task(
                self._deliver(
                    send,
                    cast(
                        "http_types.HTTPMessage",
                        {"type": "http.response.start", "status": 200, "headers": headers},
                    ),
                )
            )
        )
        while True:
            update = await wait(asyncio.create_task(channel.next()))
            if (
                check.__code__ is not check_code
                or check.__globals__ is not check_namespace
                or any(
                    check_namespace.get(key, _ABSENT) is not value for key, value in check_bindings
                )
            ):
                error = _NATIVE_ERROR_NEW(_HELD_ERROR, "PORTAL_STREAM_SOURCE_HELD")
                _NATIVE_ERROR_INIT(error, "PORTAL_STREAM_SOURCE_HELD")
                raise error from None
            check(self)
            body = _event(cast("wire.MarketUpdate", update))
            with self._security.paired_stream(self._facts, self._cookie):
                await wait(
                    asyncio.create_task(
                        self._deliver(
                            send,
                            cast(
                                "http_types.HTTPMessage",
                                {
                                    "type": "http.response.body",
                                    "body": body,
                                    "more_body": True,
                                },
                            ),
                        )
                    )
                )

    async def run(
        self, symbols: tuple[str, ...], receive: http_types.HTTPReceive, send: http_types.HTTPSend
    ) -> None:
        check, check_code, check_namespace, check_bindings = _CHECK_ORIGIN
        if (
            check.__code__ is not check_code
            or check.__globals__ is not check_namespace
            or any(check_namespace.get(key, _ABSENT) is not value for key, value in check_bindings)
        ):
            error = _NATIVE_ERROR_NEW(_HELD_ERROR, "PORTAL_STREAM_SOURCE_HELD")
            _NATIVE_ERROR_INIT(error, "PORTAL_STREAM_SOURCE_HELD")
            raise error from None
        check(self)
        wait = self._wait
        close_function = _CLOSE_FUNCTION
        close_origin = (
            close_function,
            close_function.__code__,
            close_function.__globals__,
            close_function.__closure__,
            tuple(cell.cell_contents for cell in close_function.__closure__ or ()),
        )

        self._disconnect = asyncio.create_task(self._disconnected(receive))
        self._watcher = asyncio.create_task(self._watch())
        primary: BaseException | None = None
        try:
            try:
                await self._relay(symbols, send)
            except _DisconnectedError:
                pass
            except StopAsyncIteration:
                if (
                    check.__code__ is not check_code
                    or check.__globals__ is not check_namespace
                    or any(
                        check_namespace.get(key, _ABSENT) is not value
                        for key, value in check_bindings
                    )
                ):
                    error = _NATIVE_ERROR_NEW(_HELD_ERROR, "PORTAL_STREAM_SOURCE_HELD")
                    _NATIVE_ERROR_INIT(error, "PORTAL_STREAM_SOURCE_HELD")
                    raise error from None
                check(self)
                await wait(
                    asyncio.create_task(
                        self._deliver(
                            send,
                            cast(
                                "http_types.HTTPMessage",
                                {"type": "http.response.body", "body": b"", "more_body": False},
                            ),
                        )
                    )
                )
        except BaseException as caught_error:
            primary = caught_error
            raise
        finally:
            try:
                if (
                    close_function.__code__ is not close_origin[1]
                    or close_function.__globals__ is not close_origin[2]
                    or close_function.__closure__ is not close_origin[3]
                    or any(
                        cell.cell_contents is not value
                        for cell, value in zip(
                            close_function.__closure__ or (), close_origin[4], strict=True
                        )
                    )
                ):
                    error = _NATIVE_ERROR_NEW(_HELD_ERROR, "PORTAL_STREAM_SOURCE_HELD")
                    _NATIVE_ERROR_INIT(error, "PORTAL_STREAM_SOURCE_HELD")
                    raise error from None  # noqa: TRY301 -- Native refusal cannot dispatch mutable code.
                await close_function(self)
            except BaseException as secondary:
                if secondary is primary:
                    raise
                if primary is not None:
                    raise primary from secondary
                raise

    async def _finish(self) -> None:
        tasks = tuple(
            task
            for task in (self._operation, self._disconnect, self._watcher)
            if task is not None and task is not asyncio.current_task()
        )
        for task in tasks:
            task.cancel()
        results = await asyncio.gather(*tasks, return_exceptions=True)
        failures = tuple(
            value
            for value in results
            if isinstance(value, BaseException)
            and not isinstance(value, (asyncio.CancelledError, StopAsyncIteration))
        )
        primary = failures[0] if failures else None
        task_secondary = next((value for value in failures[1:] if value is not primary), None)
        try:
            if self._closer_origin is not None:
                closer, code, namespace, closure, contents = self._closer_origin
                if (
                    closer.__code__ is not code
                    or closer.__globals__ is not namespace
                    or closer.__closure__ is not closure
                    or any(
                        cell.cell_contents is not value
                        for cell, value in zip(
                            () if closure is None else closure, contents, strict=True
                        )
                    )
                ):
                    error = _NATIVE_ERROR_NEW(_HELD_ERROR, "PORTAL_STREAM_SOURCE_HELD")
                    _NATIVE_ERROR_INIT(error, "PORTAL_STREAM_SOURCE_HELD")
                    raise error from None  # noqa: TRY301 -- Native refusal cannot dispatch mutable code.
                changed = self._channel_close is not closer
                await closer()
                if changed:
                    error = _NATIVE_ERROR_NEW(_HELD_ERROR, "PORTAL_STREAM_SOURCE_HELD")
                    _NATIVE_ERROR_INIT(error, "PORTAL_STREAM_SOURCE_HELD")
                    raise error from None  # noqa: TRY301 -- Native refusal cannot dispatch mutable code.
        except BaseException as secondary:
            if primary is not None:
                raise primary from secondary
            raise
        self._operation = self._disconnect = self._watcher = None
        self._channel = None
        self._channel_close = None
        self._closer_origin = None
        self._retired = True
        if primary is not None:
            if task_secondary is not None:
                raise primary from task_secondary
            raise primary

    async def close(self) -> None:
        if self._retired:
            return
        self._closed = True
        if self._cleanup is None or self._cleanup.done():
            function, code, namespace, bindings = self._cleanup_source
            if (
                function.__code__ is not code
                or function.__globals__ is not namespace
                or any(namespace.get(key, _ABSENT) is not value for key, value in bindings)
            ):
                error = _NATIVE_ERROR_NEW(_HELD_ERROR, "PORTAL_STREAM_SOURCE_HELD")
                _NATIVE_ERROR_INIT(error, "PORTAL_STREAM_SOURCE_HELD")
                raise error from None
            self._cleanup = asyncio.create_task(function(self))
        cleanup = self._cleanup
        try:
            await asyncio.shield(cleanup)
        except asyncio.CancelledError as primary:
            try:
                await asyncio.shield(cleanup)
            except BaseException as secondary:
                raise primary from secondary
            raise
        else:
            self._cleanup = None

    def retired(self) -> bool:
        return self._retired


_FIELDS: Final = frozenset(
    {
        "_security",
        "_client",
        "_facts",
        "_cookie",
        "_current",
        "_current_origin",
        "_channel",
        "_channel_close",
        "_closed",
        "_operation",
        "_disconnect",
        "_watcher",
        "_cleanup",
        "_source",
        "_cleanup_source",
        "_retired",
        "_closer_origin",
        "_authority",
    }
)
_CLOSE_FUNCTION: Final = cast("FunctionType", inspect.getattr_static(HTTPMarketStream, "close"))
_CORE_GUARD: Final = core_source._MARKET_NATIVE_GUARD  # noqa: SLF001 -- Defining native verifier capsule.
_CORE_CHECK: Final = core_source._market_sources  # noqa: SLF001 -- Original native source witness.
_CORE_CLOSER: Final = core_source._market_closer  # noqa: SLF001 -- Original physical closer factory.
_WIRE_ORIGINS: Final = wire.MARKET_CHANNEL_ORIGINALS
_WIRE_CHECK: Final = wire.market_channel_check
_WIRE_REQUEST: Final = wire.market_channel_request
_UPDATE: Final = wire.MarketUpdate
_MODEL_DUMP: Final = wire.MarketUpdate.model_dump
_CANONICAL: Final = canonical_bytes
_METHODS: Final = tuple(
    (name, inspect.getattr_static(HTTPMarketStream, name))
    for name in (
        "__init__",
        "_check",
        "_deliver",
        "_watch",
        "_disconnected",
        "_wait",
        "_relay",
        "run",
        "_finish",
        "close",
        "retired",
    )
)
_CHECK_ORIGIN: Final = (
    cast("FunctionType", inspect.getattr_static(HTTPMarketStream, "_check")),
    cast("FunctionType", inspect.getattr_static(HTTPMarketStream, "_check")).__code__,
    cast("FunctionType", inspect.getattr_static(HTTPMarketStream, "_check")).__globals__,
    tuple(
        (
            key,
            cast(
                "FunctionType", inspect.getattr_static(HTTPMarketStream, "_check")
            ).__globals__.get(key, _ABSENT),
        )
        for key in cast(
            "FunctionType", inspect.getattr_static(HTTPMarketStream, "_check")
        ).__code__.co_names
    ),
)
_FINISH_ORIGIN: Final = (
    cast("FunctionType", inspect.getattr_static(HTTPMarketStream, "_finish")),
    cast("FunctionType", inspect.getattr_static(HTTPMarketStream, "_finish")).__code__,
    cast("FunctionType", inspect.getattr_static(HTTPMarketStream, "_finish")).__globals__,
    tuple(
        (
            key,
            cast(
                "FunctionType", inspect.getattr_static(HTTPMarketStream, "_finish")
            ).__globals__.get(key, _ABSENT),
        )
        for key in cast(
            "FunctionType", inspect.getattr_static(HTTPMarketStream, "_finish")
        ).__code__.co_names
    ),
)

_CLASS_ROWS: Final = tuple(
    (
        owner,
        type(owner),
        type.__getattribute__(owner, "__mro__"),
        tuple(type.__getattribute__(owner, "__dict__").items()),
    )
    for owner in (HTTPMarketStream, StreamHeldError, _DisconnectedError, _Closer)
)
# One local self-reference is sealed by the app's complete importer capsule and
# each instance's raw source witness. No generic source matcher is relaxed.
_SOURCE_ROWS: Final = tuple(
    (
        owner,
        name,
        function,
        function.__code__,
        function.__globals__,
        tuple(
            (key, function.__globals__.get(key, _ABSENT))
            for key in function.__code__.co_names
            if key != "_SOURCE_ROWS"
        ),
        function.__closure__,
        tuple(cell.cell_contents for cell in function.__closure__ or ()),
    )
    for owner, names in (
        (None, ("stream_query", "stream_source_check", "_event")),
        (StreamHeldError, ("__init__",)),
        (
            HTTPMarketStream,
            (
                "__init__",
                "_check",
                "_deliver",
                "_watch",
                "_disconnected",
                "_wait",
                "_relay",
                "run",
                "_finish",
                "close",
                "retired",
            ),
        ),
    )
    for name in names
    for function in (
        cast(
            "FunctionType",
            globals()[name] if owner is None else inspect.getattr_static(owner, name),
        ),
    )
)


STREAM_SOURCE_ROWS: Final = _SOURCE_ROWS
