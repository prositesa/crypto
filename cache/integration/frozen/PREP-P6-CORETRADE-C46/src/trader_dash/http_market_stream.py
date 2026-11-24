"""Paired public market relay with one bounded pull and actual owned cleanup.

Adapted from saved paired13: current device checks surround every send, an idle
watcher stops revoked/expired devices, and disconnects cancel actual native IPC.
No reconnect, provider calls or write/trading authority are introduced.
"""

from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING, Final, cast
from urllib.parse import parse_qsl

from trader_domain import health_wire as wire
from trader_domain import portal_security as policy
from trader_domain.canonical_json import canonical_bytes

if TYPE_CHECKING:
    from collections.abc import Callable

    from starlette.types import Message, Receive, Send

    from trader_dash.core import PortalCoreClient, _MarketChannel
    from trader_dash.security import PortalSecurity

PATH: Final = "/api/v1/market/stream"
_RECHECK_S: Final = 1.0
_QUERY_BYTES: Final = wire.MAX_SYMBOLS * 132


class StreamHeldError(RuntimeError):
    def __init__(self) -> None:
        super().__init__("PORTAL_STREAM_HELD")


class _DisconnectedError(Exception):
    pass


def stream_query(query: bytes) -> tuple[str, ...]:
    """One exact symbols field, with the real wire's size/uniqueness grammar."""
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
    wire.market_channel_request(symbols, "0" * 32)
    return symbols


def _event(update: wire.MarketUpdate) -> bytes:
    payload = canonical_bytes(update.model_dump(mode="python"))
    if not 0 < len(payload) <= wire.MAX_FRAME_BYTES or b"\n" in payload or b"\r" in payload:
        raise StreamHeldError
    return b"event: market\ndata: " + payload + b"\n\n"


class HTTPMarketStream:
    """One native subscription; reservation survives a failed physical retirement."""

    def __init__(
        self,
        security: PortalSecurity,
        client: PortalCoreClient,
        facts: policy.RequestFacts,
        cookie: object,
        current: Callable[[], None],
    ) -> None:
        self._security, self._client = security, client
        self._facts, self._cookie, self._current = facts, cookie, current
        self._channel: _MarketChannel | None = None
        self._operation: asyncio.Task[object] | None = None
        self._disconnect: asyncio.Task[None] | None = None
        self._watcher: asyncio.Task[None] | None = None
        self._cleanup: asyncio.Task[None] | None = None
        self._closed = self._retired = False

    def _check(self) -> None:
        if self._closed:
            raise StreamHeldError
        self._current()
        with self._security.paired_stream(self._facts, self._cookie):
            pass

    async def _deliver(self, send: Send, message: Message) -> None:
        self._check()
        with self._security.paired_stream(self._facts, self._cookie):
            await send(message)
        self._check()

    async def _watch(self) -> None:
        while True:
            self._check()
            await asyncio.sleep(_RECHECK_S)

    @staticmethod
    async def _disconnected(receive: Receive) -> None:
        message = await receive()
        if message["type"] != "http.disconnect":
            raise ValueError("PORTAL_STREAM_REQUEST_AFTER_BODY")

    async def _wait[T](self, operation: asyncio.Task[T]) -> T:
        self._operation = cast("asyncio.Task[object]", operation)
        self._check()
        disconnect, watcher = self._disconnect, self._watcher
        if disconnect is None or watcher is None:
            raise StreamHeldError
        done, _pending = await asyncio.wait(
            (operation, disconnect, watcher),
            return_when=asyncio.FIRST_COMPLETED,
        )
        self._check()
        if disconnect in done:
            disconnect.result()
            raise _DisconnectedError
        if watcher in done:
            watcher.result()
            raise StreamHeldError
        result = operation.result()
        self._operation = None
        return result

    async def _relay(self, symbols: tuple[str, ...], send: Send) -> None:
        self._check()
        channel = self._channel = self._client.subscribe(symbols)
        await self._wait(asyncio.create_task(channel.__aenter__()))
        headers = [
            (key.lower().encode("ascii"), value.encode("ascii"))
            for key, value in policy.response_headers(policy.ResponseKind.STREAM)
        ]
        headers.append((b"content-type", b"text/event-stream"))
        await self._wait(
            asyncio.create_task(
                self._deliver(
                    send,
                    {
                        "type": "http.response.start",
                        "status": 200,
                        "headers": headers,
                    },
                )
            )
        )
        while True:
            update = await self._wait(asyncio.create_task(channel.next()))
            self._check()
            await self._wait(
                asyncio.create_task(
                    self._deliver(
                        send,
                        {
                            "type": "http.response.body",
                            "body": _event(update),
                            "more_body": True,
                        },
                    )
                )
            )

    async def run(self, symbols: tuple[str, ...], receive: Receive, send: Send) -> None:
        self._check()
        self._disconnect = asyncio.create_task(self._disconnected(receive))
        self._watcher = asyncio.create_task(self._watch())
        primary: BaseException | None = None
        try:
            try:
                await self._relay(symbols, send)
            except _DisconnectedError:
                pass
            except StopAsyncIteration:
                await self._wait(
                    asyncio.create_task(
                        self._deliver(
                            send,
                            {
                                "type": "http.response.body",
                                "body": b"",
                                "more_body": False,
                            },
                        )
                    )
                )
        except BaseException as error:
            primary = error
            raise
        finally:
            try:
                await self.close()
            except BaseException as secondary:
                if primary is not None and secondary is not primary:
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
        try:
            if self._channel is not None:
                await self._channel.close()
        except BaseException as secondary:
            if primary is not None and secondary is not primary:
                raise primary from secondary
            raise
        self._operation = self._disconnect = self._watcher = None
        self._channel = None
        self._retired = True
        if primary is not None:
            raise primary

    async def close(self) -> None:
        if self._retired:
            return
        self._closed = True
        if self._cleanup is None or self._cleanup.done():
            self._cleanup = asyncio.create_task(self._finish())
        cleanup = self._cleanup
        primary: BaseException | None = None
        while not cleanup.done():
            try:
                await asyncio.shield(cleanup)
            except asyncio.CancelledError as error:
                if primary is None:
                    primary = error
            except BaseException as error:  # noqa: BLE001 -- Awaited actual cleanup preserves the first failure across repeated cancellation.
                if primary is None:
                    primary = error
        results = await asyncio.gather(cleanup, return_exceptions=True)
        for result in results:
            if isinstance(result, BaseException):
                if primary is not None and primary is not result:
                    raise primary from result
                raise result
        self._cleanup = None
        if primary is not None:
            raise primary

    def retired(self) -> bool:
        return self._retired
