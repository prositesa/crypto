"""Free Deribit BTC/ETH option observations, without account access.

Public 100ms trade notifications and 60-second book-summary snapshots retain the
exchange response and host receive time. These are observations, not a continuous
order book or a promise of complete historical coverage. Summary open interest is
documented by Deribit as eight hours delayed. DVOL has a separate history worker.
"""

from __future__ import annotations

import argparse
import asyncio
import contextlib
import datetime as dt
import email.utils
import fcntl
import gzip
import hashlib
import json
import logging
import math
import os
import re
import signal
import stat
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import deque
from collections.abc import Awaitable, Callable, Iterator
from contextlib import AbstractAsyncContextManager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Protocol, TextIO, cast

import websockets

LOG = logging.getLogger("public-deribit")
WS_URL = "wss://www.deribit.com/ws/api/v2"
HTTP_URL = "https://www.deribit.com/api/v2/public/"
CURRENCIES = ("BTC", "ETH", "USDC")
UNDERLYINGS = ("BTC", "ETH")
METHODS = ("get_book_summary_by_currency", "get_instruments")
SUMMARY_INTERVAL_S = 60.0
CATALOGUE_INTERVAL_S = 900.0
HEARTBEAT_S = 10
RECEIVE_TIMEOUT_S = 3 * HEARTBEAT_S
OPEN_INTEREST_DELAY_MS = 8 * 60 * 60 * 1000
HTTP_TIMEOUT_S = 20
MAX_RESPONSE_BYTES = 8 * 1024 * 1024
MAX_PENDING_BYTES = 32 * 1024 * 1024
MAX_BACKOFF_S = 60.0
REFUSAL_BACKOFF_S = 600.0
FLUSH_INTERVAL_S = 1.0
AREA = "options/deribit"
HEARTBEAT_ID = 2
Record = dict[str, Any]

# Own copies of the public_market_recorder.py helpers this worker uses (LIVE-DESIGN 11,
# step L0): the worker no longer loads the recorder file at run time, so a recorder deploy
# cannot change it without its own release and restart. test_public_journal_copies.py pins
# each copy's AST to the recorder's.
NAME = re.compile(r"[A-Za-z0-9_-]+\Z")
FLOOR_EXTRA_BYTES = 20 * 10**9


def now_ms() -> int:
    # Raw host receive time for this standalone interim recorder, never a trading clock.
    return time.time_ns() // 1_000_000  # noqa: TID251 -- Same interim recorder receive-time contract as tape_recorder.py.


def monotonic_s() -> float:
    return time.monotonic()  # noqa: TID251 -- Standalone public recorder pacing/reconnect timer, no execution deadline.


def canonical(value: object) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def fsync_directory(folder: Path) -> None:
    fd = os.open(folder, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def durable_directory(folder: Path) -> None:
    """Create each directory only after its parent's link is durable, including retries."""
    missing: list[Path] = []
    anchor = folder
    while True:
        try:
            mode = anchor.stat().st_mode
        except FileNotFoundError:
            missing.append(anchor)
            anchor = anchor.parent
        else:
            if not stat.S_ISDIR(mode):
                raise NotADirectoryError(anchor)
            break
    # The previous attempt may have created the anchor then failed its parent fsync.
    fsync_directory(anchor.parent)
    for child in reversed(missing):
        try:
            child.mkdir()
        except FileExistsError:
            if not child.is_dir():
                raise
        fsync_directory(child.parent)


def publish_bytes(path: Path, body: bytes, *, replace: bool = False) -> None:
    """Durable complete publication; an existing archive is never overwritten."""
    durable_directory(path.parent)
    with tempfile.NamedTemporaryFile(dir=path.parent, prefix=".publish-", delete=False) as handle:
        temporary = Path(handle.name)
        try:
            handle.write(body)
            handle.flush()
            os.fsync(handle.fileno())
        except BaseException:
            handle.close()
            temporary.unlink()
            raise
    try:
        if temporary.read_bytes() != body:
            raise OSError("publication read-back differs")
        if replace:
            temporary.replace(path)
        else:
            try:
                os.link(temporary, path)
            except FileExistsError:
                if path.is_symlink() or path.read_bytes() != body:
                    raise OSError(f"existing publication differs: {path}") from None
        fsync_directory(path.parent)
    finally:
        temporary.unlink(missing_ok=True)


class Journal:
    """Compressed immutable batches; reserve refusal is visible, never eviction."""

    def __init__(self, root: Path) -> None:
        self.root = root
        durable_directory(root)

    def publish(self, area: str, rows: list[dict[str, Any]]) -> int:
        if not rows:
            return 0
        if any(NAME.fullmatch(part) is None for part in area.split("/")):
            raise ValueError("invalid journal area")
        stat = os.statvfs(self.root)
        if stat.f_bavail * stat.f_frsize < stat.f_blocks * stat.f_frsize // 10 + FLOOR_EXTRA_BYTES:
            raise OSError("disk free-space floor reached; recording paused, nothing deleted")
        days: dict[str, list[dict[str, Any]]] = {}
        for row in rows:
            stamp = row["ts"]
            if type(stamp) is not int or stamp < 0:
                raise ValueError("integer nonnegative source timestamp required")
            day = dt.datetime.fromtimestamp(stamp / 1000, dt.UTC).strftime("%Y-%m-%d")
            days.setdefault(day, []).append(row)
        for day, samples in days.items():
            plain = b"".join(canonical(row) + b"\n" for row in samples)
            packed = gzip.compress(plain, compresslevel=1, mtime=0)
            if gzip.decompress(packed) != plain:
                raise OSError("gzip read-back differs")
            digest = hashlib.sha256(plain).hexdigest()
            publish_bytes(self.root / area / day / f"{digest}.jsonl.gz", packed)
        return len(rows)


class Writer(Protocol):
    def publish(self, area: str, rows: list[Record]) -> int: ...


class Socket(Protocol):
    async def send(self, message: str) -> None: ...
    async def recv(self) -> str | bytes: ...


class GET(Protocol):
    async def get(self, currency: str, method: str) -> object: ...


@dataclass(frozen=True)
class Clock:
    now_ms: Callable[[], int]
    monotonic_s: Callable[[], float]


@dataclass
class Catalogue:
    names: set[str] = field(default_factory=set)
    bases: dict[str, str] = field(default_factory=dict)
    received_ms: int | None = None


def encoded(value: object) -> bytes:
    return json.dumps(value, separators=(",", ":"), allow_nan=False).encode("utf-8")


async def joined[T](call: Awaitable[T]) -> T:
    """Cancellation joins actual I/O before the writer/lock owner may retire."""
    task = asyncio.ensure_future(call)
    try:
        return await asyncio.shield(task)
    except asyncio.CancelledError:
        try:
            await task
        except Exception:
            LOG.exception("I/O failed while joining cancellation")
        raise


class Buffer:
    """Bounded backlog; an unsuccessful publication never acknowledges its rows."""

    def __init__(self, writer: Writer, *, limit: int = MAX_PENDING_BYTES) -> None:
        self.writer = writer
        self.limit = limit
        self.pending: deque[tuple[Record, int]] = deque()
        self.pending_bytes = 0
        self.changed = asyncio.Condition()
        self.flush_lock = asyncio.Lock()
        self.batch: list[Record] | None = None

    async def emit(self, row: Record) -> None:
        size = len(encoded(row))
        if size > self.limit:
            raise ValueError("observation exceeds bounded backlog")
        async with self.changed:
            await self.changed.wait_for(lambda: self.pending_bytes + size <= self.limit)
            self.pending.append((row, size))
            self.pending_bytes += size
            self.changed.notify_all()

    async def flush(self) -> None:
        async with self.flush_lock:
            if self.batch is None:
                self.batch = [row for row, _size in self.pending]
            if not self.batch:
                self.batch = None
                return
            count = await joined(asyncio.to_thread(self.writer.publish, AREA, self.batch))
            if count != len(self.batch):
                raise OSError("writer did not durably acknowledge the complete batch")
            async with self.changed:
                for _row in self.batch:
                    _saved, size = self.pending.popleft()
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
                LOG.exception("durable publication paused; backlog retained, no history deleted")
                backoff = min(MAX_BACKOFF_S, backoff * 2)
            else:
                backoff = FLUSH_INTERVAL_S


def observation(clock: Clock, currency: str, kind: str, data: object, **facts: object) -> Record:
    return {
        "ts": clock.now_ms(),
        "venue": "deribit",
        "settlement_currency": currency,
        "kind": kind,
        "data": data,
        **facts,
    }


def object_map(value: object) -> Record:
    if not isinstance(value, dict):
        raise TypeError("JSON object required")
    return value


def result_rows(value: object) -> list[Record]:
    body = object_map(value)
    if body.get("jsonrpc") != "2.0" or "error" in body:
        raise ValueError("public JSON-RPC refusal or malformed response")
    result = body.get("result")
    if not isinstance(result, list):
        raise TypeError("public result array required")
    rows = [object_map(row) for row in result]
    if any(
        not isinstance(row.get("instrument_name"), str) or not row["instrument_name"]
        for row in rows
    ):
        raise ValueError("instrument name required")
    return rows


def trade_names(value: list[object]) -> list[str]:
    names = []
    for item in value:
        row = object_map(item)
        if (
            type(row.get("timestamp")) is not int
            or row["timestamp"] < 0
            or not isinstance(row.get("trade_id"), str)
            or not row["trade_id"]
            or type(row.get("trade_seq")) is not int
            or row["trade_seq"] < 0
            or not isinstance(row.get("instrument_name"), str)
            or not row["instrument_name"]
            or row.get("direction") not in ("buy", "sell")
        ):
            raise ValueError("invalid public option trade identity")
        for key in ("price", "amount", "index_price", "iv"):
            if key == "iv" and key not in row:
                continue
            number = row.get(key)
            if (
                isinstance(number, bool)
                or not isinstance(number, (int, float))
                or not math.isfinite(number)
                or number < 0
            ):
                raise ValueError(f"invalid public option trade {key}")
        names.append(row["instrument_name"])
    return names


Emit = Callable[[Record], Awaitable[None]]
Connect = Callable[[], AbstractAsyncContextManager[Socket]]


async def send(socket: Socket, request_id: int, method: str, params: Record) -> None:
    await socket.send(
        encoded({"jsonrpc": "2.0", "id": request_id, "method": method, "params": params}).decode(
            "utf-8"
        )
    )


async def emit_trades(
    currency: str,
    frame: Record,
    catalogue: Catalogue,
    emit: Emit,
    clock: Clock,
    received_ms: int,
    *,
    heartbeat: bool,
) -> None:
    params = object_map(frame.get("params"))
    trades = params.get("data")
    if not isinstance(trades, list):
        raise TypeError("trade notification array required")
    names = trade_names(trades)
    facts = {
        "ts": received_ms,
        "catalogue_received_ms": catalogue.received_ms,
        "heartbeat_acknowledged": heartbeat,
        "continuous_coverage": False,
        "source_trade_count": len(trades),
    }
    if currency != "USDC":
        await emit(
            observation(
                clock,
                currency,
                "trades",
                frame,
                unknown_instruments=sorted(set(names) - catalogue.names),
                **facts,
            )
        )
        return
    selected = [
        trade for trade in trades if catalogue.bases.get(trade["instrument_name"]) in UNDERLYINGS
    ]
    unknown = [trade for trade in trades if trade["instrument_name"] not in catalogue.bases]
    excluded = len(trades) - len(selected) - len(unknown)
    for kind, subset in (("trades", selected), ("unclassified_trades", unknown)):
        if subset:
            await emit(
                observation(
                    clock,
                    currency,
                    kind,
                    {**frame, "params": {**params, "data": subset}},
                    excluded_other_underlyings=excluded,
                    unclassified_count=len(unknown),
                    observed_gap=bool(unknown),
                    selection="catalogue.base_currency in BTC/ETH; unknown retained separately",
                    **facts,
                )
            )


async def session(  # noqa: C901, PLR0912 -- One JSON-RPC state machine contains malformed frames and retains their raw payload.
    currency: str, socket: Socket, emit: Emit, clock: Clock, catalogue: Catalogue
) -> None:
    channel = f"trades.option.{currency}.100ms"
    await send(socket, 1, "public/subscribe", {"channels": [channel]})
    await send(socket, HEARTBEAT_ID, "public/set_heartbeat", {"interval": HEARTBEAT_S})
    subscribed = False
    heartbeat = False
    request_id = HEARTBEAT_ID
    handshake_until = clock.monotonic_s() + RECEIVE_TIMEOUT_S
    while True:
        timeout = (
            RECEIVE_TIMEOUT_S if subscribed and heartbeat else handshake_until - clock.monotonic_s()
        )
        if timeout <= 0:
            raise TimeoutError("public subscription/heartbeat acknowledgement missing")
        raw = await asyncio.wait_for(socket.recv(), timeout)
        received_ms = clock.now_ms()
        try:
            frame = object_map(json.loads(raw))
            if frame.get("jsonrpc") != "2.0":
                raise ValueError("JSON-RPC version required")  # noqa: TRY301 -- Contained malformed frame.
            if "error" in frame:
                await emit(
                    observation(
                        clock, currency, "refusal", frame, observed_gap=True, ts=received_ms
                    )
                )
                raise PublicRefusalError("public subscription/control refused")
            if frame.get("id") == 1:
                if frame.get("result") != [channel]:
                    raise ConnectionError("requested option channel was not acknowledged")
                subscribed = True
                await emit(
                    observation(
                        clock,
                        currency,
                        "subscribed",
                        frame,
                        continuous_coverage=False,
                        ts=received_ms,
                    )
                )
            elif frame.get("id") == HEARTBEAT_ID:
                if frame.get("result") != "ok":
                    raise ConnectionError("public heartbeat was not acknowledged")
                heartbeat = True
            elif frame.get("method") == "heartbeat":
                params = object_map(frame.get("params"))
                if params.get("type") == "test_request":
                    request_id += 1
                    await send(socket, request_id, "public/test", {})
                elif params.get("type") != "heartbeat":
                    raise ValueError("unknown heartbeat type")  # noqa: TRY301 -- Contained malformed frame.
            elif frame.get("method") == "subscription":
                params = object_map(frame.get("params"))
                if params.get("channel") != channel or not subscribed:
                    raise ValueError("unacknowledged or unexpected public channel")  # noqa: TRY301 -- Contained malformed frame.
                await emit_trades(
                    currency, frame, catalogue, emit, clock, received_ms, heartbeat=heartbeat
                )
            elif not (
                type(frame.get("id")) is int
                and HEARTBEAT_ID < frame["id"] <= request_id
                and frame.get("result") is not None
            ):
                raise ValueError("unexpected public response")  # noqa: TRY301 -- Contained malformed frame.
        except (ValueError, TypeError, UnicodeError) as exc:
            # Invalid input is still an immutable observation; it is never counted as valid trades.
            await emit(
                observation(
                    clock,
                    currency,
                    "invalid_frame",
                    raw.decode("utf-8", errors="replace") if isinstance(raw, bytes) else raw,
                    error=str(exc),
                    observed_gap=True,
                    ts=received_ms,
                )
            )


class PublicRefusalError(ConnectionError):
    """A public JSON-RPC refusal needs a conservative pause before resubscription."""


async def stream(
    currency: str,
    connect: Connect,
    emit: Emit,
    clock: Clock,
    catalogue: Catalogue,
    *,
    pause: Callable[[float], Awaitable[None]] = asyncio.sleep,
) -> None:
    backoff = 1.0
    while True:
        started = clock.monotonic_s()
        await emit(observation(clock, currency, "connection_attempt", None, observed_gap=True))
        try:
            async with connect() as socket:
                await session(currency, socket, emit, clock, catalogue)
        except (
            OSError,
            TimeoutError,
            ConnectionError,
            websockets.exceptions.WebSocketException,
        ) as exc:
            await emit(
                observation(
                    clock, currency, "disconnected", None, error=str(exc), observed_gap=True
                )
            )
            if clock.monotonic_s() - started >= SUMMARY_INTERVAL_S:
                backoff = 1.0
            if isinstance(exc, PublicRefusalError):
                backoff = REFUSAL_BACKOFF_S
            elif isinstance(
                exc, websockets.exceptions.InvalidStatus
            ) and exc.response.status_code in (403, 429):
                backoff = retry_after(exc.response.headers.get("Retry-After"), clock.now_ms())
        await pause(backoff)
        backoff = min(MAX_BACKOFF_S, backoff * 2)


def retry_after(value: str | None, now_ms: int) -> float:
    if value is not None:
        try:
            seconds = float(value)
            if math.isfinite(seconds) and seconds >= 0:
                return max(REFUSAL_BACKOFF_S, seconds)
        except ValueError:
            try:
                stamp = email.utils.parsedate_to_datetime(value)
                if stamp.tzinfo is not None:
                    return max(REFUSAL_BACKOFF_S, stamp.timestamp() - now_ms / 1000)
            except (ValueError, TypeError, OverflowError):
                pass
    return REFUSAL_BACKOFF_S


class InvalidResponseError(ValueError):
    def __init__(self, raw: bytes) -> None:
        super().__init__("invalid public JSON response")
        self.payload = raw.decode("utf-8", errors="replace")


class HTTPFailureError(OSError):
    """Detached bounded error details; the original response owns no live socket."""

    def __init__(self, response: urllib.error.HTTPError, raw: bytes) -> None:
        super().__init__(f"public HTTP {response.code}: {response.reason}")
        self.status = response.code
        self.retry_after = response.headers.get("Retry-After")
        self.payload = raw.decode("utf-8", errors="replace")
        self.truncated = len(raw) > MAX_RESPONSE_BYTES


def reject_constant(value: str) -> None:
    raise ValueError(f"invalid JSON numeric constant {value}")


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(
        self,
        req: object,
        fp: object,
        code: int,
        msg: str,
        headers: object,
        newurl: str,
    ) -> None:
        _ = req, fp, code, msg, headers, newurl


class PublicHTTP:
    """Closed public GET API and one conservative shared request/cooldown budget."""

    def __init__(self, clock: Clock) -> None:
        self.clock = clock
        self.lock = asyncio.Lock()
        self.next_at = 0.0

    async def get(self, currency: str, method: str) -> object:
        if currency not in CURRENCIES or method not in METHODS:
            raise ValueError("closed public options GET scope required")
        async with self.lock:
            await asyncio.sleep(max(0.0, self.next_at - self.clock.monotonic_s()))
            self.next_at = self.clock.monotonic_s() + 1.0
            try:
                return await joined(asyncio.to_thread(self.read, currency, method))
            except HTTPFailureError as exc:
                if exc.status in (403, 429):
                    self.next_at = self.clock.monotonic_s() + retry_after(
                        exc.retry_after, self.clock.now_ms()
                    )
                raise

    @staticmethod
    def read(currency: str, method: str) -> object:
        if currency not in CURRENCIES or method not in METHODS:
            raise ValueError("closed public options GET scope required")
        url = (
            HTTP_URL
            + method
            + "?"
            + urllib.parse.urlencode(
                {"currency": currency, "kind": "option", "expired": "false"}
                if method == "get_instruments"
                else {"currency": currency, "kind": "option"}
            )
        )
        request = urllib.request.Request(url, headers={"User-Agent": "trader-vps-public-options/1"})  # noqa: S310 -- Closed public HTTPS host and methods.
        try:
            with urllib.request.build_opener(NoRedirect()).open(
                request, timeout=HTTP_TIMEOUT_S
            ) as response:
                raw = response.read(MAX_RESPONSE_BYTES + 1)
        except urllib.error.HTTPError as exc:
            with exc:
                raw = exc.read(MAX_RESPONSE_BYTES + 1)
            raise HTTPFailureError(exc, raw) from exc
        if len(raw) > MAX_RESPONSE_BYTES:
            raise ValueError("public options response exceeds limit")
        try:
            return json.loads(raw, parse_constant=reject_constant)
        except (ValueError, UnicodeError) as exc:
            raise InvalidResponseError(raw) from exc


def snapshot_scope(
    raw: object, currency: str, method: str
) -> tuple[Record, list[Record], list[Record]]:
    source_rows = result_rows(raw)
    if method == "get_instruments":
        validate_snapshot(source_rows, currency, method)
    elif any(
        not isinstance(row.get("base_currency"), str) or row.get("quote_currency") != currency
        for row in source_rows
    ):
        raise ValueError("summary base/quote currency required for selection")
    selected = [row for row in source_rows if row["base_currency"] in UNDERLYINGS]
    validate_snapshot(selected, currency, method)
    return {**object_map(raw), "result": selected}, source_rows, selected


def validate_snapshot(rows: list[Record], currency: str, method: str) -> None:
    if method == "get_instruments":
        if any(
            row.get("kind") != "option"
            or row.get("settlement_currency") != currency
            or not isinstance(row.get("base_currency"), str)
            for row in rows
        ):
            raise ValueError("catalogue returned instruments outside selected option scope")
        return
    for row in rows:
        if (
            row.get("base_currency") not in UNDERLYINGS
            or row.get("quote_currency") != currency
            or (currency != "USDC" and row.get("base_currency") != currency)
        ):
            raise ValueError("summary returned instruments outside selected option scope")
        if type(row.get("creation_timestamp")) is not int or row["creation_timestamp"] < 0:
            raise ValueError("summary source timestamp required")
        for key in (
            "mark_iv",
            "mark_price",
            "underlying_price",
            "open_interest",
            "bid_price",
            "ask_price",
        ):
            value = row.get(key)
            if key in ("bid_price", "ask_price", "open_interest") and value is None:
                continue
            if (
                isinstance(value, bool)
                or not isinstance(value, (int, float))
                or not math.isfinite(value)
                or value < 0
            ):
                raise ValueError(f"invalid option summary {key}")


async def snapshots(
    currency: str, method: str, http: GET, emit: Emit, clock: Clock, catalogue: Catalogue
) -> None:
    interval = CATALOGUE_INTERVAL_S if method == "get_instruments" else SUMMARY_INTERVAL_S
    backoff = 1.0
    while True:
        raw: object = None
        received_ms: int | None = None
        try:
            raw = await http.get(currency, method)
            received_ms = clock.now_ms()
            selected_raw, source_rows, selected = snapshot_scope(raw, currency, method)
            if method == "get_instruments":
                catalogue.names = {row["instrument_name"] for row in source_rows}
                catalogue.bases = {
                    row["instrument_name"]: row["base_currency"] for row in source_rows
                }
                catalogue.received_ms = received_ms
            await emit(
                {
                    **observation(
                        clock,
                        currency,
                        method,
                        selected_raw,
                        row_count=len(selected),
                        source_row_count=len(source_rows),
                        excluded_other_underlyings=len(source_rows) - len(selected),
                        continuous_coverage=False,
                    ),
                    "ts": received_ms,
                    "open_interest_delay_ms": OPEN_INTEREST_DELAY_MS
                    if method == "get_book_summary_by_currency"
                    else None,
                }
            )
        except (OSError, ValueError, TypeError) as exc:
            if isinstance(exc, (InvalidResponseError, HTTPFailureError)):
                raw = exc.payload
            await emit(
                observation(
                    clock,
                    currency,
                    "snapshot_failure",
                    raw,
                    method=method,
                    response_received_ms=received_ms,
                    error=str(exc),
                    observed_gap=True,
                    http_status=exc.status if isinstance(exc, HTTPFailureError) else None,
                    response_truncated=exc.truncated
                    if isinstance(exc, HTTPFailureError)
                    else False,
                )
            )
            delay = REFUSAL_BACKOFF_S if isinstance(raw, dict) and "error" in raw else backoff
            await asyncio.sleep(delay)
            backoff = min(MAX_BACKOFF_S, backoff * 2)
        else:
            backoff = 1.0
            await asyncio.sleep(interval)


async def run(
    writer: Writer,
    clock: Clock,
    stop: asyncio.Event,
    *,
    http: GET | None = None,
    connect: Connect | None = None,
) -> None:
    buffer = Buffer(writer)
    public = http if http is not None else PublicHTTP(clock)
    if connect is None:

        def connect() -> AbstractAsyncContextManager[Socket]:
            return cast(
                "AbstractAsyncContextManager[Socket]",
                websockets.connect(
                    WS_URL,
                    open_timeout=HTTP_TIMEOUT_S,
                    close_timeout=HEARTBEAT_S,
                    max_size=MAX_RESPONSE_BYTES,
                    max_queue=16,
                ),
            )

    workers: list[asyncio.Task[None]] = []
    flushing = asyncio.create_task(buffer.run(), name="deribit-durable-flush")
    stopped = asyncio.create_task(stop.wait())
    try:
        for currency in CURRENCIES:
            catalogue = Catalogue()
            workers.append(
                asyncio.create_task(
                    stream(currency, connect, buffer.emit, clock, catalogue),
                    name=f"deribit-{currency}-trades",
                )
            )
            workers.extend(
                asyncio.create_task(
                    snapshots(currency, method, public, buffer.emit, clock, catalogue),
                    name=f"deribit-{currency}-{method}",
                )
                for method in METHODS
            )
        done, _pending = await asyncio.wait(
            [*workers, flushing, stopped], return_when=asyncio.FIRST_COMPLETED
        )
        for task in done:
            if task is not stopped:
                task.result()
                raise RuntimeError("public options worker stopped unexpectedly")
    finally:
        for task in [*workers, flushing, stopped]:
            task.cancel()
        await asyncio.gather(*workers, flushing, stopped, return_exceptions=True)
        # The frozen retry batch can precede later arrivals. Producers are now
        # joined, so drain every remaining batch or propagate the real I/O error.
        while buffer.pending:
            await buffer.flush()


@contextlib.contextmanager
def lock(root: Path) -> Iterator[TextIO]:
    # The CLI's Journal has already made every new ancestor durable.
    with (root / ".deribit-options.lock").open("a", encoding="utf-8") as handle:
        fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield handle


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path("/data/tape/public-market"))
    args = parser.parse_args()
    os.umask(0o077)
    logging.basicConfig(level=logging.INFO)
    clock = Clock(now_ms, monotonic_s)
    writer = Journal(args.root)

    async def start() -> None:
        stop = asyncio.Event()
        loop = asyncio.get_running_loop()
        for signum in (signal.SIGINT, signal.SIGTERM):
            loop.add_signal_handler(signum, stop.set)
        await run(writer, clock, stop)

    with lock(args.root):
        asyncio.run(start())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
