"""Free public Bybit/OKX liquidations beside the existing Binance/Kraken tape.

Bybit covers its published linear contract streams. Coin-margined (inverse)
contracts are not recorded (COIN-M-REMOVED-20261127): no Bybit inverse stream, and
coin-margined OKX swap/futures rows are dropped before writing. OKX explicitly
publishes only a subset of liquidations; neither reconnects nor this recorder can
reconstruct events missed while disconnected. Raw payloads, receive timestamps,
subscription observations and gaps remain available for honest downstream use.
"""

from __future__ import annotations

import argparse
import asyncio
import base64
import contextlib
import fcntl
import importlib.util
import json
import logging
import os
import re
import signal
import sys
import urllib.error
import urllib.parse
from collections import deque
from collections.abc import Awaitable, Callable, Iterator
from contextlib import AbstractAsyncContextManager
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any, Protocol, TextIO, cast

import websockets

LOG = logging.getLogger("public-liquidations")
BYBIT_HTTP = "https://api.bybit.com/v5/market/instruments-info"
BYBIT_WS = "wss://stream.bybit.com/v5/public/"
OKX_WS = "wss://ws.okx.com/ws/v5/public"
BYBIT_CATEGORIES = ("linear",)
OKX_PRODUCTS = ("SWAP", "FUTURES", "MARGIN", "OPTION")
MAX_ARGS_BYTES = 21_000
MAX_SYMBOLS = 20_000
MAX_PAGES = 100
MAX_CURSOR_CHARS = 8192
MAX_RETRY_AFTER_DIGITS = 9
MAX_FRAME_BYTES = 4 * 1024 * 1024
MAX_PENDING_BYTES = 32 * 1024 * 1024
HEARTBEAT_S = 20.0
HEARTBEAT_TIMEOUT_S = 10.0
HANDSHAKE_TIMEOUT_S = 30.0
CATALOGUE_INTERVAL_S = 900.0
FLUSH_INTERVAL_S = 1.0
MAX_BACKOFF_S = 60.0
REFUSAL_BACKOFF_S = 600.0
SYMBOL = re.compile(r"[^\s./\\\x00-\x1f]{1,128}\Z")
Record = dict[str, Any]


class Writer(Protocol):
    def publish(self, area: str, rows: list[Record]) -> int: ...


class Socket(Protocol):
    async def send(self, message: str) -> None: ...
    async def recv(self) -> str | bytes: ...


class GET(Protocol):
    async def get(self, category: str, cursor: str) -> object: ...


@dataclass(frozen=True)
class Clock:
    now_ms: Callable[[], int]
    monotonic_s: Callable[[], float]


@dataclass(frozen=True)
class Subscription:
    venue: str
    category: str
    symbols: tuple[str, ...] = ()

    @property
    def area(self) -> str:
        return f"liquidations/{self.venue}/{self.category}"

    @property
    def url(self) -> str:
        return BYBIT_WS + self.category if self.venue == "bybit" else OKX_WS


Connect = Callable[[Subscription], AbstractAsyncContextManager[Socket]]
Emit = Callable[[str, Record], Awaitable[None]]


def encoded(value: object) -> bytes:
    return json.dumps(value, separators=(",", ":"), allow_nan=False).encode("utf-8")


def mapping(value: object) -> Record:
    if not isinstance(value, dict):
        raise TypeError("public JSON object required")
    return value


def sequence(value: object) -> list[Any]:
    if not isinstance(value, list):
        raise TypeError("public JSON array required")
    return value


def stamp(value: object) -> int:
    if type(value) is int and value >= 0:
        return value
    if isinstance(value, str) and value.isascii() and value.isdecimal():
        return int(value)
    raise ValueError("nonnegative millisecond timestamp required")


def number(value: object, *, positive: bool = False) -> None:
    if not isinstance(value, str) or not value:
        raise ValueError("published decimal text required")
    try:
        decimal = Decimal(value)
    except InvalidOperation as exc:
        raise ValueError("published decimal is invalid") from exc
    if not decimal.is_finite() or (positive and decimal <= 0):
        raise ValueError("published decimal is outside its valid range")


def observation(
    clock: Clock, spec: Subscription, kind: str, data: object, **facts: object
) -> Record:
    return {
        "ts": clock.now_ms(),
        "venue": spec.venue,
        "category": spec.category,
        "kind": kind,
        "data": data,
        "complete_market_coverage": False,
        **facts,
    }


async def joined[T](call: Awaitable[T]) -> T:
    """Keep the real filesystem/HTTP owner until an admitted I/O call finishes."""
    task = asyncio.ensure_future(call)
    cancelled: asyncio.CancelledError | None = None
    while not task.done():
        try:
            await asyncio.shield(task)
        except asyncio.CancelledError as error:
            if cancelled is None:
                cancelled = error
        except BaseException:  # noqa: BLE001 -- Retrieve the actual terminal I/O failure below.
            break
    try:
        result = task.result()
    except BaseException as error:
        if cancelled is not None:
            raise BaseExceptionGroup(
                "I/O failed while joining cancellation", [cancelled, error]
            ) from None
        raise
    if cancelled is not None:
        raise cancelled
    return result


class Buffer:
    """Bounded, backpressured receive queue with retry-stable publication batches."""

    def __init__(self, writer: Writer, *, limit: int = MAX_PENDING_BYTES) -> None:
        self.writer = writer
        self.limit = limit
        self.pending: deque[tuple[str, Record, int]] = deque()
        self.pending_bytes = 0
        self.changed = asyncio.Condition()
        self.flush_lock = asyncio.Lock()
        self.batch: list[tuple[str, Record, int]] | None = None

    async def emit(self, area: str, row: Record) -> None:
        size = len(encoded(row))
        if size > self.limit:
            raise ValueError("liquidation observation exceeds bounded backlog")
        async with self.changed:
            await self.changed.wait_for(lambda: self.pending_bytes + size <= self.limit)
            self.pending.append((area, row, size))
            self.pending_bytes += size
            self.changed.notify_all()

    async def flush(self) -> None:
        async with self.flush_lock:
            if self.batch is None:
                self.batch = list(self.pending)
            if not self.batch:
                self.batch = None
                return
            groups: dict[str, list[Record]] = {}
            for area, row, _size in self.batch:
                groups.setdefault(area, []).append(row)
            for area, rows in groups.items():
                count = await joined(asyncio.to_thread(self.writer.publish, area, rows))
                if count != len(rows):
                    raise OSError("writer did not durably acknowledge the complete batch")
            async with self.changed:
                for _area, _row, size in self.batch:
                    self.pending.popleft()
                    self.pending_bytes -= size
                self.batch = None
                self.changed.notify_all()

    async def run(self) -> None:
        backoff = FLUSH_INTERVAL_S
        while True:
            await asyncio.sleep(backoff)
            try:
                await self.flush()
            except OSError:
                LOG.exception("durable liquidation publication paused; backlog retained")
                backoff = min(MAX_BACKOFF_S, backoff * 2)
            else:
                backoff = FLUSH_INTERVAL_S


class PublicHTTP:
    """One Bybit catalogue request/second; shared provider refusals keep cooldowns."""

    def __init__(self, clock: Clock, request: Callable[[str], object]) -> None:
        self.clock = clock
        self.request = request
        self.next_at = 0.0
        self.mutex = asyncio.Lock()

    async def get(self, category: str, cursor: str) -> object:
        if category not in BYBIT_CATEGORIES:
            raise ValueError("public liquidation category is not supported")
        async with self.mutex:
            await asyncio.sleep(max(0.0, self.next_at - self.clock.monotonic_s()))
            self.next_at = self.clock.monotonic_s() + 1.0
            url = (
                BYBIT_HTTP
                + "?"
                + urllib.parse.urlencode(
                    {"category": category, "status": "Trading", "limit": "1000", "cursor": cursor}
                )
            )
            try:
                return await joined(asyncio.to_thread(self.request, url))
            except urllib.error.HTTPError as exc:
                try:
                    if exc.code in (403, 418, 429):
                        retry = exc.headers.get("Retry-After", "600")
                        seconds = (
                            int(retry)
                            if retry.isascii()
                            and retry.isdecimal()
                            and len(retry) <= MAX_RETRY_AFTER_DIGITS
                            else 600
                        )
                        self.next_at = self.clock.monotonic_s() + max(600, seconds)
                finally:
                    exc.close()
                raise


def bybit_instrument(value: object) -> str | None:
    row = mapping(value)
    symbol = row.get("symbol")
    if not isinstance(symbol, str) or SYMBOL.fullmatch(symbol) is None:
        raise ValueError("invalid public Bybit contract symbol")
    if row.get("status") != "Trading":
        return None
    if row.get("contractType") not in ("LinearPerpetual", "LinearFutures"):
        raise ValueError("Bybit contract type differs from requested category")
    return symbol


async def bybit_catalogue(http: GET, category: str) -> list[str]:
    cursor = ""
    seen: set[str] = set()
    symbols: set[str] = set()
    for _page in range(MAX_PAGES):
        response = mapping(await http.get(category, cursor))
        if type(response.get("retCode")) is not int or response["retCode"] != 0:
            raise ValueError("Bybit public instrument catalogue refused")
        result = mapping(response.get("result"))
        if result.get("category") != category:
            raise ValueError("Bybit public instrument category differs")
        for value in sequence(result.get("list")):
            symbol = bybit_instrument(value)
            if symbol is not None:
                symbols.add(symbol)
            if len(symbols) > MAX_SYMBOLS:
                raise ValueError("Bybit contract catalogue exceeds bounded capacity")
        next_cursor = result.get("nextPageCursor", "")
        if not isinstance(next_cursor, str) or len(next_cursor) > MAX_CURSOR_CHARS:
            raise TypeError("Bybit instrument cursor must be bounded text")
        if not next_cursor:
            if not symbols:
                raise ValueError("Bybit active contract catalogue is empty")
            return sorted(symbols)
        if next_cursor in seen:
            raise ValueError("Bybit instrument cursor did not advance")
        seen.add(next_cursor)
        cursor = next_cursor
    raise ValueError("Bybit instrument catalogue exceeded bounded page count")


def bybit_subscriptions(category: str, symbols: list[str]) -> list[Subscription]:
    groups: list[Subscription] = []
    current: list[str] = []
    for symbol in symbols:
        candidate = [*current, symbol]
        args = [f"allLiquidation.{name}" for name in candidate]
        if len(encoded(args)) > MAX_ARGS_BYTES:
            if not current:
                raise ValueError("Bybit liquidation topic exceeds connection limit")
            groups.append(Subscription("bybit", category, tuple(current)))
            current = [symbol]
        else:
            current = candidate
    if current:
        groups.append(Subscription("bybit", category, tuple(current)))
    return groups


def bybit_frame(spec: Subscription, frame: Record) -> list[int]:
    timestamps: list[int] = []
    topic = frame.get("topic")
    if (
        not isinstance(topic, str)
        or not topic.startswith("allLiquidation.")
        or topic.removeprefix("allLiquidation.") not in spec.symbols
    ):
        raise ValueError("Bybit liquidation arrived outside subscribed contracts")
    if frame.get("type") != "snapshot":
        raise ValueError("Bybit liquidation snapshot type required")
    stamp(frame.get("ts"))
    for value in sequence(frame.get("data")):
        row = mapping(value)
        if topic != f"allLiquidation.{row.get('s')}" or row.get("S") not in ("Buy", "Sell"):
            raise ValueError("Bybit liquidation symbol or position side differs")
        timestamps.append(stamp(row.get("T")))
        number(row.get("v"), positive=True)
        number(row.get("p"), positive=True)
    return timestamps


def okx_detail(detail: Record, product: str) -> int:
    if product in ("SWAP", "FUTURES"):
        number(detail.get("bkPx"), positive=True)
        number(detail.get("sz"), positive=True)
        if detail.get("side") not in ("buy", "sell") or detail.get("posSide") not in (
            "long",
            "short",
            "net",
        ):
            raise ValueError("OKX contract liquidation side and position side required")
    elif product == "MARGIN":
        number(detail.get("sz"), positive=True)
        if not isinstance(detail.get("ccy"), str):
            raise ValueError("OKX margin liquidation currency required")
    for name in ("bkPx", "sz", "bkLoss"):
        if detail.get(name) not in (None, ""):
            positive = (name == "sz" and product in ("SWAP", "FUTURES", "MARGIN")) or (
                name == "bkPx" and product in ("SWAP", "FUTURES")
            )
            number(detail[name], positive=positive)
    if detail.get("side") not in (None, "", "buy", "sell"):
        raise ValueError("invalid OKX liquidation order side")
    if detail.get("posSide") not in (None, "", "long", "short", "net"):
        raise ValueError("invalid OKX liquidation position side")
    return stamp(detail.get("ts"))


def liquidation_frame(spec: Subscription, frame: Record) -> list[int]:
    """Validate external event fields while retaining the exact published payload."""
    if spec.venue == "bybit":
        return bybit_frame(spec, frame)
    arg = mapping(frame.get("arg"))
    if arg.get("channel") != "liquidation-orders" or arg.get("instType") not in OKX_PRODUCTS:
        raise ValueError("unexpected OKX liquidation channel")
    timestamps: list[int] = []
    for value in sequence(frame.get("data")):
        row = mapping(value)
        if (
            row.get("instType") != arg["instType"]
            or not isinstance(row.get("instId"), str)
            or not row["instId"]
        ):
            raise ValueError("OKX liquidation instrument type or identity differs")
        timestamps.extend(
            okx_detail(mapping(item), row["instType"]) for item in sequence(row.get("details"))
        )
    return timestamps


def okx_coin_margined(row: Record) -> bool:
    """An OKX inverse swap or future: it quotes USD and settles in the coin.

    BTC-USD-SWAP and BTC-USD-250328 are coin-margined; BTC-USDT-SWAP and
    BTC-USDC-250328 are not. Margin and option rows are not classified here.
    """
    quote = row["instId"].split("-")[1:2]
    return row["instType"] in ("SWAP", "FUTURES") and quote == ["USD"]


def okx_recorded(frame: Record) -> Record | None:
    """A validated frame without coin-margined rows; None when nothing else remains."""
    rows = sequence(frame.get("data"))
    kept = [row for row in rows if not okx_coin_margined(mapping(row))]
    if rows and not kept:
        return None
    return frame if len(kept) == len(rows) else {**frame, "data": kept}


class PublicRefusalError(ConnectionError):
    """A public subscription refusal receives conservative reconnect pacing."""


def bybit_pong(frame: Record) -> None:
    if frame.get("op") == "ping":
        if (
            frame.get("success") is not True
            or frame.get("ret_msg") != "pong"
            or frame.get("req_id") not in (None, "", "heartbeat")
        ):
            raise ValueError("malformed Bybit heartbeat acknowledgement")
    else:
        args = sequence(frame.get("args"))
        if len(args) != 1:
            raise ValueError("Bybit pong timestamp required")
        stamp(args[0])


async def session(spec: Subscription, socket: Socket, emit: Emit, clock: Clock) -> None:  # noqa: C901, PLR0912, PLR0915 -- One bounded subscription/heartbeat state machine.
    if spec.venue == "bybit":
        args: list[Any] = [f"allLiquidation.{symbol}" for symbol in spec.symbols]
        request = {"req_id": "liquidations", "op": "subscribe", "args": args}
        needed = {"bybit"}
    else:
        args = [{"channel": "liquidation-orders", "instType": item} for item in OKX_PRODUCTS]
        request = {"id": "liquidations", "op": "subscribe", "args": args}
        needed = set(OKX_PRODUCTS)
    await socket.send(encoded(request).decode("utf-8"))
    acknowledged: set[str] = set()
    deadline = clock.monotonic_s() + HANDSHAKE_TIMEOUT_S
    next_ping = clock.monotonic_s() + HEARTBEAT_S
    pong_until: float | None = None
    while True:
        now = clock.monotonic_s()
        if acknowledged != needed and now >= deadline:
            raise TimeoutError("liquidation subscription acknowledgement missing")
        if pong_until is not None and now >= pong_until:
            raise TimeoutError("liquidation heartbeat acknowledgement missing")
        if now >= next_ping:
            await socket.send(
                '{"req_id":"heartbeat","op":"ping"}' if spec.venue == "bybit" else "ping"
            )
            pong_until = now + HEARTBEAT_TIMEOUT_S
            next_ping = now + HEARTBEAT_S
        try:
            raw = await asyncio.wait_for(socket.recv(), timeout=1.0)
        except TimeoutError:
            continue
        received = clock.now_ms()
        try:
            if spec.venue == "okx" and raw in ("pong", b"pong"):
                expected = pong_until is not None
                pong_until = None
                await emit(
                    spec.area,
                    observation(
                        clock,
                        spec,
                        "heartbeat" if expected else "unsolicited_heartbeat",
                        None,
                        ts=received,
                    ),
                )
                continue
            frame = mapping(json.loads(raw))
            if frame.get("event") == "error" or frame.get("success") is False:
                await emit(
                    spec.area,
                    observation(clock, spec, "refusal", frame, ts=received, observed_gap=True),
                )
                raise PublicRefusalError("public liquidation subscription refused")
            if spec.venue == "bybit" and frame.get("op") in ("ping", "pong"):
                bybit_pong(frame)
                expected = pong_until is not None
                pong_until = None
                await emit(
                    spec.area,
                    observation(
                        clock,
                        spec,
                        "heartbeat" if expected else "unsolicited_heartbeat",
                        frame,
                        ts=received,
                    ),
                )
                continue
            if spec.venue == "bybit" and frame.get("op") == "subscribe":
                if frame.get("req_id") != "liquidations" or frame.get("success") is not True:
                    raise PublicRefusalError("Bybit liquidation subscription was not acknowledged")
                acknowledged.add("bybit")
            elif spec.venue == "okx" and frame.get("event") == "subscribe":
                arg = mapping(frame.get("arg"))
                if arg.get("channel") != "liquidation-orders" or arg.get("instType") not in needed:
                    raise ValueError("unexpected OKX subscription acknowledgement")  # noqa: TRY301 -- Retain the malformed external acknowledgement below.
                acknowledged.add(arg["instType"])
            else:
                product = (
                    "bybit" if spec.venue == "bybit" else mapping(frame.get("arg")).get("instType")
                )
                if product not in acknowledged:
                    raise ValueError(  # noqa: TRY301 -- Retain unacknowledged external data as an observed gap.
                        "liquidation data preceded its subscription acknowledgement"
                    )
                timestamps = liquidation_frame(spec, frame)
                if spec.venue == "okx":
                    recorded = okx_recorded(frame)
                    if recorded is None:
                        continue  # Coin-margined rows only: not recorded (COIN-M-REMOVED).
                    if recorded is not frame:
                        frame, timestamps = recorded, liquidation_frame(spec, recorded)
                await emit(
                    spec.area,
                    observation(
                        clock,
                        spec,
                        "liquidations" if timestamps else "empty_snapshot",
                        frame,
                        ts=received,
                        source_timestamps_ms=timestamps,
                        published_scope="OKX sampled public feed"
                        if spec.venue == "okx"
                        else "Bybit subscribed contracts",
                    ),
                )
                continue
            await emit(
                spec.area,
                observation(
                    clock, spec, "subscribed", frame, ts=received, ready=acknowledged == needed
                ),
            )
        except (ValueError, TypeError, UnicodeError) as error:
            retained = (
                {"raw_base64": base64.b64encode(raw).decode("ascii")}
                if isinstance(raw, bytes)
                else {"raw_text": raw}
            )
            await emit(
                spec.area,
                observation(
                    clock,
                    spec,
                    "invalid_frame",
                    retained,
                    ts=received,
                    error=str(error),
                    observed_gap=True,
                ),
            )


async def stream(
    spec: Subscription,
    connect: Connect,
    emit: Emit,
    clock: Clock,
    *,
    pause: Callable[[float], Awaitable[None]] = asyncio.sleep,
) -> None:
    backoff = 1.0
    while True:
        opened = clock.monotonic_s()
        await emit(
            spec.area, observation(clock, spec, "connection_attempt", None, observed_gap=True)
        )
        try:
            async with connect(spec) as socket:
                await session(spec, socket, emit, clock)
        except (
            OSError,
            TimeoutError,
            ConnectionError,
            websockets.exceptions.WebSocketException,
        ) as error:
            await emit(
                spec.area,
                observation(clock, spec, "disconnected", None, error=str(error), observed_gap=True),
            )
            if clock.monotonic_s() - opened >= MAX_BACKOFF_S:
                backoff = 1.0
            if isinstance(error, PublicRefusalError):
                backoff = REFUSAL_BACKOFF_S
            if isinstance(
                error, websockets.exceptions.InvalidStatus
            ) and error.response.status_code in (403, 429):
                backoff = REFUSAL_BACKOFF_S
        await pause(backoff)
        backoff = min(MAX_BACKOFF_S, backoff * 2)


async def retire_subscriptions(tasks: list[asyncio.Task[None]]) -> None:
    outcomes = await asyncio.gather(*tasks, return_exceptions=True)
    failures = [
        outcome
        for outcome in outcomes
        if isinstance(outcome, BaseException) and not isinstance(outcome, asyncio.CancelledError)
    ]
    if failures:
        raise BaseExceptionGroup("retiring liquidation connections failed", failures)


async def bybit(category: str, http: GET, connect: Connect, emit: Emit, clock: Clock) -> None:
    catalogue_spec = Subscription("bybit", category)
    active: dict[Subscription, asyncio.Task[None]] = {}
    async with asyncio.TaskGroup() as group:
        while True:
            delay = CATALOGUE_INTERVAL_S
            try:
                symbols = await bybit_catalogue(http, category)
                subscriptions = bybit_subscriptions(category, symbols)
            except (OSError, ValueError, TypeError, KeyError) as error:
                await emit(
                    catalogue_spec.area,
                    observation(
                        clock,
                        catalogue_spec,
                        "catalogue_failure",
                        {"retained_connections": len(active)},
                        error=str(error),
                        observed_gap=True,
                    ),
                )
                delay = MAX_BACKOFF_S
            else:
                current = set(subscriptions)
                retired = [active.pop(spec) for spec in list(active) if spec not in current]
                for task in retired:
                    task.cancel()
                if retired:
                    await joined(retire_subscriptions(retired))
                for spec in subscriptions:
                    if spec not in active:
                        active[spec] = group.create_task(stream(spec, connect, emit, clock))
                await emit(
                    catalogue_spec.area,
                    observation(
                        clock,
                        catalogue_spec,
                        "catalogue",
                        {"symbols": symbols, "connections": len(active)},
                    ),
                )
            await asyncio.sleep(delay)


def connect(spec: Subscription) -> AbstractAsyncContextManager[Socket]:
    return cast(
        "AbstractAsyncContextManager[Socket]",
        websockets.connect(
            spec.url, open_timeout=20, close_timeout=5, max_size=MAX_FRAME_BYTES, max_queue=16
        ),
    )


async def run(
    writer: Writer, clock: Clock, stop: asyncio.Event, http: GET, *, connector: Connect = connect
) -> None:
    buffer = Buffer(writer)
    original: BaseException | None = None
    try:
        async with asyncio.TaskGroup() as group:
            workers = [group.create_task(buffer.run(), name="liquidation-durable-flush")]
            workers.extend(
                group.create_task(bybit(category, http, connector, buffer.emit, clock))
                for category in BYBIT_CATEGORIES
            )
            workers.append(
                group.create_task(stream(Subscription("okx", "all"), connector, buffer.emit, clock))
            )
            await stop.wait()
            for task in workers:
                task.cancel()
    except BaseException as error:  # noqa: BLE001 -- Join every worker and preserve its exact terminal failure.
        original = error
    try:
        while buffer.pending:
            await buffer.flush()
    except BaseException as error:
        if original is not None:
            raise BaseExceptionGroup(
                "liquidation worker and final durable flush failed", [original, error]
            ) from None
        raise
    if original is not None:
        raise original


@contextlib.contextmanager
def lock(root: Path) -> Iterator[TextIO]:
    with (root / ".liquidations.lock").open("a", encoding="utf-8") as handle:
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield handle


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path("/data/tape/public-market"))
    args = parser.parse_args()
    os.umask(0o077)
    logging.basicConfig(level=logging.INFO)
    spec = importlib.util.spec_from_file_location(
        "public_liquidation_journal", Path(__file__).with_name("public_market_recorder.py")
    )
    if spec is None or spec.loader is None:
        raise RuntimeError("installed public journal unavailable")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    clock = Clock(module.now_ms, module.monotonic_s)
    writer = module.Journal(args.root)
    http = PublicHTTP(clock, module.PublicHTTP._get)  # noqa: SLF001 -- Reuse the existing closed-host bounded public HTTP transport.

    async def start() -> None:
        stop = asyncio.Event()
        loop = asyncio.get_running_loop()
        for signum in (signal.SIGINT, signal.SIGTERM):
            loop.add_signal_handler(signum, stop.set)
        await run(writer, clock, stop, http)

    with lock(args.root):
        asyncio.run(start())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
