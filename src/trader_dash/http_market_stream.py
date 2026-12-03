"""Paired public market relay with one bounded pull and actual owned cleanup.

Adapted from saved paired13: current device checks surround every send, an idle
watcher stops revoked/expired devices, and disconnects cancel actual native IPC.
No reconnect, provider calls or write/trading authority are introduced.
"""

from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING, Final, cast
from urllib.parse import parse_qsl

from trader_dash.core import PortalCoreClient
from trader_domain import health_wire as wire
from trader_domain import portal_security as policy
from trader_domain import trade_display as td
from trader_domain.canonical_json import canonical_bytes

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable

    from starlette.types import Message, Receive, Send

    from trader_dash.core import _MarketChannel, _SignInChannel
    from trader_dash.paper_account_channel import PaperAccountChannel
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


def _json_event(kind: bytes, document: object) -> bytes:
    payload = canonical_bytes(document)
    if not 0 < len(payload) <= wire.MAX_FRAME_BYTES or b"\n" in payload or b"\r" in payload:
        raise StreamHeldError
    return b"event: " + kind + b"\ndata: " + payload + b"\n\n"


def _event(update: wire.MarketUpdate) -> bytes:
    return _json_event(b"market", update.model_dump(mode="python"))


def _stream_headers() -> list[tuple[bytes, bytes]]:
    headers = [
        (key.lower().encode("ascii"), value.encode("ascii"))
        for key, value in policy.response_headers(policy.ResponseKind.STREAM)
    ]
    headers.append((b"content-type", b"text/event-stream"))
    return headers


class HTTPMarketStream:
    """One native subscription; reservation survives a failed physical retirement."""

    def __init__(
        self,
        security: PortalSecurity,
        client: PortalCoreClient,
        facts: policy.RequestFacts,
        cookie: object,
        current: Callable[[], None],
        *,
        details: bool = False,
    ) -> None:
        self._security = security
        self._client = PortalCoreClient(client._path) if details else client  # noqa: SLF001 -- Each Trade stream exclusively owns a native client at the configured protected endpoint.
        self._owned_client = details
        self._facts, self._cookie, self._current = facts, cookie, current
        self._details = details
        self._display_client = self._client if details else None

        self._channel: _MarketChannel | _SignInChannel | PaperAccountChannel | None = None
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
        channel = self._channel = self._client.subscribe(symbols, details=self._details)
        await self._wait(asyncio.create_task(channel.__aenter__()))
        await self._wait(
            asyncio.create_task(
                self._deliver(
                    send,
                    {
                        "type": "http.response.start",
                        "status": 200,
                        "headers": _stream_headers(),
                    },
                )
            )
        )
        if self._details:
            for symbol in symbols:
                await self._detail(symbol, send)
        while True:
            update = await self._wait(asyncio.create_task(channel.next()))
            self._check()
            if self._details and update.kind == "DISPLAY":
                await self._display(update, symbols, send)
                continue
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
            if self._details and update.row is not None and update.kind in {"VERDICT", "UNIVERSE"}:
                for symbol in symbols:
                    if update.row.symbol == symbol:
                        await self._detail(symbol, send)

    async def _detail(self, symbol: str, send: Send) -> None:
        reader = self._display_client
        if reader is None:
            raise StreamHeldError
        detail = await self._wait(asyncio.create_task(reader.trade_detail(symbol)))
        document = wire.TradeDetailReply(
            v=1, request_id="http", verb="trade.detail", symbol=symbol, detail=detail
        )
        await self._wait(
            asyncio.create_task(
                self._deliver(
                    send,
                    {
                        "type": "http.response.body",
                        "body": _json_event(b"trade.detail", document.model_dump(mode="python")),
                        "more_body": True,
                    },
                )
            )
        )

    async def _display(
        self, update: wire.MarketUpdate, symbols: tuple[str, ...], send: Send
    ) -> None:
        change = update.display
        if change is None:
            raise StreamHeldError
        if change.kind is td.TradeDisplayKind.TICKER24H:
            payload = update.model_dump(mode="python")["display"]
            payload.update(
                v=1,
                as_of_mono_ns=update.as_of_mono_ns,
                sequence=update.sequence,
                dropped=update.dropped,
                conflated=update.conflated,
                rejected=update.rejected,
            )
            await self._wait(
                asyncio.create_task(
                    self._deliver(
                        send,
                        {
                            "type": "http.response.body",
                            "body": _json_event(b"trade.ticker", payload),
                            "more_body": True,
                        },
                    )
                )
            )
        else:
            # Counts accompany non-ticker notifications too: loss never becomes quiet availability.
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
        if change.symbol in symbols:
            # A coalesced selected ticker may stand for a book/candle change as well.
            await self._detail(change.symbol, send)

    async def _relay_signin(self, account_id: str, session_id: str, send: Send) -> None:
        self._check()
        channel = self._channel = self._client.subscribe_signin(account_id, session_id)
        event = await self._wait(asyncio.create_task(channel.next()))
        await self._wait(
            asyncio.create_task(
                self._deliver(
                    send,
                    {"type": "http.response.start", "status": 200, "headers": _stream_headers()},
                )
            )
        )
        while True:
            terminal = event.terminal
            payload = _json_event(b"signin", event.model_dump(mode="json"))
            del event
            await self._wait(
                asyncio.create_task(
                    self._deliver(
                        send,
                        {"type": "http.response.body", "body": payload, "more_body": not terminal},
                    )
                )
            )
            del payload
            if terminal:
                return
            event = await self._wait(asyncio.create_task(channel.next()))

    async def run(self, symbols: tuple[str, ...], receive: Receive, send: Send) -> None:
        await self._run(lambda: self._relay(symbols, send), receive, send)

    async def run_signin(
        self, account_id: str, session_id: str, receive: Receive, send: Send
    ) -> None:
        await self._run(lambda: self._relay_signin(account_id, session_id, send), receive, send)

    async def _run(
        self, relay: Callable[[], Awaitable[None]], receive: Receive, send: Send
    ) -> None:
        primary: BaseException | None = None
        try:
            self._check()
            self._disconnect = asyncio.create_task(self._disconnected(receive))
            self._watcher = asyncio.create_task(self._watch())
            try:
                await relay()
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
        closers = []
        if self._owned_client:
            closers.append(self._client.close())
        elif self._channel is not None:
            closers.append(self._channel.close())
        close_results = await asyncio.gather(*closers, return_exceptions=True)
        close_failure = next(
            (result for result in close_results if isinstance(result, BaseException)), None
        )
        if close_failure is not None:
            if primary is not None and close_failure is not primary:
                raise primary from close_failure
            raise close_failure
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
