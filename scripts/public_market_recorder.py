"""Free public market recording for the router; no account or trading requests.

Each published batch is an independently verified gzip file under its UTC day.
Live recording reads the pinned Binance symbol inventory. Records retain exchange
payloads; overlapping REST pages are intentionally deduplicated by their source
timestamp by downstream readers, never silently discarded here.

'live --venue binance|bybit|okx --config FILE' records one venue per process and
re-reads the live settings file every minute; 'check-config FILE' validates it. Each venue
worker writes its hourly status and its storage file; 'storage-report' (read-only) prints the
days left to the disk free-space floor.
"""

from __future__ import annotations

import argparse
import asyncio
import bisect
import contextlib
import datetime as dt
import fcntl
import gzip
import hashlib
import http.client
import json
import logging
import os
import re
import secrets
import signal
import stat
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
import zlib
from collections import deque
from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import dataclass, field
from decimal import Decimal
from pathlib import Path
from typing import TYPE_CHECKING, Any, Protocol, TextIO

import websockets

if TYPE_CHECKING:
    from collections.abc import Callable, Collection, Coroutine, Iterator

LOG = logging.getLogger("public-market")
HOSTS = {
    "bybit": "https://api.bybit.com",
    "okx": "https://www.okx.com",
}
PERIODS = frozenset({"5m", "5min", "15min", "30min", "1h", "1H", "4h", "1d", "1D"})
# The five-minute period of each venue that the 'ratios' worker polls. The
# 'history' worker backfills it and bridges to the 'ratios' worker's coverage with
# one catchup; after that only the 'ratios' worker writes its newer rows.
LATEST_PERIODS = {"okx": "5m", "bybit": "5min"}
NAME = re.compile(r"[A-Za-z0-9_-]+\Z")
FLOOR_EXTRA_BYTES = 20 * 10**9
SYMBOL_COUNT = 50
REST_PAGE_SIZE = 500
ID_WINDOW = 100_000
# Bybit's documented public args limit per connection (docs/v5/ws/connect).
WS_ARGS_LIMIT = 21_000
# The Bybit pool (LIVE-DESIGN 4.1): each connection's args JSON stays under live.json
# bybit.args_chars_per_connection; the combined 'live' mode reads no settings file and keeps
# this, the shipped default.
BYBIT_ARGS_CHARS = 15_000
BYBIT_URL = "wss://stream.bybit.com/v5/public/linear"
CONNECTION_KEY = re.compile(r"c[0-9]{2,}\Z")
# progress/streams/bybit/<conn>-<generation>.json (LIVE-DESIGN 5.3, one generation per layout).
PROGRESS_FILE = re.compile(r"(c[0-9]{2,})-([0-9]+)\.json\Z")
BACKOFF_MAX_S = 60
# At most one connection attempt per second per worker (LIVE-DESIGN 4.4), well inside Bybit's
# 500 connections per 5 minutes per domain (docs/v5/ws/connect).
CONNECT_SPACING_S = 1.0
# The pool's flush and settings-cap check interval (today's one-second stream flush).
POOL_TICK_S = 1.0
HEARTBEAT_S = 20
STABLE_STREAM_S = 60
CATALOGUE_ATTEMPTS = 3
CATALOGUE_RETRY_S = 5
# The live Bybit catalogue (LIVE-DESIGN 1 Bybit row, 3): crypto USDT- and USDC-margined perpetuals,
# trading or pre-launch (DATA-TOOLS-DESIGN-ANSWERS-20261127 (1): TradFi is not recorded). Measured
# 2026-11-29 on instruments-info linear: the default read serves Trading rows only and PreLaunch
# rows come only with status=PreLaunch; crypto is symbolType '' or 'innovation' (TradFi seen:
# stock, ETF, commodity, forex); settleCoin equals quoteCoin; every USDT perpetual ends in USDT,
# every USDC one in PERP (68 of 68). The PreLaunch read runs first: a listing that switches to
# Trading between the two reads is then in both, never in neither.
BYBIT_LIVE_READS = ("PreLaunch", "")
BYBIT_LIVE_STATUSES = frozenset({"Trading", "PreLaunch"})
BYBIT_CRYPTO_TYPES = frozenset({"", "innovation"})
BYBIT_LIVE_NAMES = {"USDT": re.compile(r"[A-Z0-9]+USDT\Z"), "USDC": re.compile(r"[A-Z0-9]+PERP\Z")}
# live.json defaults (LIVE-DESIGN 6), kept by the combined 'live' mode (it reads no settings file).
CATALOGUE_REFRESH_S = 300
MAX_DROP_FRACTION = 0.10
# A failed catalogue read: a refused or malformed answer, or a cut connection. http.client raises
# HTTPException, not OSError, for IncompleteRead (a cut body), BadStatusLine and LineTooLong.
CATALOGUE_ERRORS: tuple[type[Exception], ...] = (
    OSError,
    ValueError,
    KeyError,
    TypeError,
    http.client.HTTPException,
)
# Bybit's subscribe refusals that name a topic (measured 2026-11-29 on the public linear stream):
# 'handler not found' (an unknown topic) subscribes nothing of the request and names its first
# unknown topic; 'already subscribed' subscribes the topics before it and none after it.
BYBIT_REFUSED_TOPIC = re.compile(
    r"error:(handler not found|already subscribed),topic:publicTrade\.([A-Za-z0-9_-]+)\Z"
)
COPY_BLOCK = 1024 * 1024
STREAM_CHUNK = re.compile(r"[0-9a-f]{64}\.jsonl\.gz\Z")
NIGHT_BEGIN_UTC = 21
NIGHT_END_UTC = 3
# One live worker process per venue (LIVE-DESIGN 2), each re-reading its settings file.
LIVE_VENUES = ("binance", "bybit", "okx")
SETTINGS_REREAD_S = 60
# Binance closes every market-stream connection after 24 h (LIVE-DESIGN 0.4).
BINANCE_CONNECTION_LIFE_S = 86_400
# The venue worker's status and storage files (LIVE-DESIGN 5.3 status, 8).
HOUR_MS = 3_600_000
DAY_MS = 86_400_000
# How often the status writer looks at the module clock for the end of the UTC hour.
STATUS_TICK_S = 10
# A window also closes once it has run an hour and a tick by the monotonic clock, whatever the
# wall clock does (stopped, or stepped back after running ahead).
STATUS_WINDOW_S = HOUR_MS // 1000 + STATUS_TICK_S
# Closed windows kept in progress/streams/<venue>/status.json: two measure days of hours.
STATUS_HOURS = 48
# progress/storage/<venue>.json keeps the published bytes of the last STORAGE_DAYS UTC days and
# their free-bytes samples, at most two per hour on average (a worker that restarts often, e.g. at
# the floor, samples at each stop).
STORAGE_DAYS = 60
STORAGE_SAMPLES = 2 * 24 * STORAGE_DAYS
# storage-report's free-bytes trend: the samples of the last week, spanning at least a day.
STORAGE_TREND_DAYS = 7
STORAGE_MIN_SPAN_MS = DAY_MS
# Upper bounds (ms) of the receive-lag histogram buckets; one more bucket counts the lags above
# the last bound. Gate 7.3 (b)'s p99 limit, 5 s, is a bound: a p99 shown above it is a real one.
LAG_BOUNDS_MS = (
    0,
    1,
    2,
    5,
    10,
    20,
    50,
    100,
    200,
    500,
    1_000,
    2_000,
    3_000,
    4_000,
    5_000,
    7_500,
    10_000,
    20_000,
    60_000,
    300_000,
)
PROC_STAT = Path("/proc/self/stat")
PROC_STATUS = Path("/proc/self/status")
# proc(5): in /proc/<pid>/stat, after the ')' that ends the command name, the first field is
# field 3 (state); utime is field 14 and stime field 15, both in clock ticks.
PROC_UTIME_FIELD = 14 - 3
PROC_STIME_FIELD = 15 - 3
# The Binance stream's one connection, as the status file names it.
BINANCE_CONNECTION = "c00"


def now_ms() -> int:
    # Raw host receive time for this standalone interim recorder, never a trading clock.
    return time.time_ns() // 1_000_000  # noqa: TID251 -- Same interim recorder receive-time contract as tape_recorder.py.


def monotonic_s() -> float:
    return time.monotonic()  # noqa: TID251 -- Standalone public recorder pacing/reconnect timer, no execution deadline.


def mapping(value: object) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise TypeError("public JSON object required")
    return value


def sequence(value: object) -> list[Any]:
    if not isinstance(value, list):
        raise TypeError("public JSON array required")
    return value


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


def disk_space(path: Path) -> tuple[int, int]:
    """(free, total) bytes of the filesystem holding path; free as an unprivileged writer sees it
    (f_bavail), the measure the free-space floor is checked against."""
    space = os.statvfs(path)
    return space.f_bavail * space.f_frsize, space.f_blocks * space.f_frsize


def free_space_floor(total: int) -> int:
    """The free bytes below which Journal.publish refuses: a tenth of the filesystem + 20 GB."""
    return total // 10 + FLOOR_EXTRA_BYTES


class Journal:
    """Compressed immutable batches; reserve refusal is visible, never eviction. A meter, when
    given, counts each publication and each refusal at the free-space floor (VenueStatus)."""

    def __init__(self, root: Path, meter: StreamMeter | None = None) -> None:
        self.root, self.meter = root, meter
        durable_directory(root)

    def publish(self, area: str, rows: list[dict[str, Any]]) -> int:
        if not rows:
            return 0
        if any(NAME.fullmatch(part) is None for part in area.split("/")):
            raise ValueError("invalid journal area")
        free, total = disk_space(self.root)
        if free < free_space_floor(total):
            if self.meter is not None:
                self.meter.refused_at_floor()
            raise OSError("disk free-space floor reached; recording paused, nothing deleted")
        days: dict[str, list[dict[str, Any]]] = {}
        for row in rows:
            stamp = row["ts"]
            if type(stamp) is not int or stamp < 0:
                raise ValueError("integer nonnegative source timestamp required")
            day = dt.datetime.fromtimestamp(stamp / 1000, dt.UTC).strftime("%Y-%m-%d")
            days.setdefault(day, []).append(row)
        sizes: dict[str, int] = {}
        for day, samples in days.items():
            plain = b"".join(canonical(row) + b"\n" for row in samples)
            packed = gzip.compress(plain, compresslevel=1, mtime=0)
            if gzip.decompress(packed) != plain:
                raise OSError("gzip read-back differs")
            digest = hashlib.sha256(plain).hexdigest()
            publish_bytes(self.root / area / day / f"{digest}.jsonl.gz", packed)
            sizes[day] = len(packed)
        if self.meter is not None:
            self.meter.published(area, rows, sizes)
        return len(rows)


class PublicRefusalError(ValueError):
    """A public endpoint answered with a non-zero venue code (retCode/code) and its message."""

    def __init__(self, code: object, message: object) -> None:
        super().__init__(f"public API refused: {code}")
        self.code = str(code)
        self.message = str(message)


# OKX rubik statistics serve a fixed window per period (measured on the router 2026-11-28:
# 5m about 48 h, 1H about 30 days) and answer an end time outside it with this code and
# message instead of an empty page. Only that exact pair, on a page with an end time, means
# "nothing older is served"; every other refusal still fails loudly.
OKX_OUTSIDE_WINDOW = ("50030", "Illegal time range")


class PublicGET(Protocol):
    async def get(self, venue: str, path: str, params: dict[str, str] | None = None) -> object: ...


class PublicHTTP:
    """One conservative budget per host, shared by all this process's tasks."""

    def __init__(self) -> None:
        self.locks: dict[str, asyncio.Lock] = {}
        self.next_at: dict[str, float] = {}

    async def get(self, venue: str, path: str, params: dict[str, str] | None = None) -> object:
        async with self.locks.setdefault(venue, asyncio.Lock()):
            await asyncio.sleep(max(0.0, self.next_at.get(venue, 0.0) - monotonic_s()))
            self.next_at[venue] = monotonic_s() + 1.0
            url = HOSTS[venue] + path + ("?" + urllib.parse.urlencode(params) if params else "")
            try:
                return await asyncio.to_thread(self._get, url)
            except urllib.error.HTTPError as exc:
                if exc.code in (418, 429, 403):
                    retry = exc.headers.get("Retry-After", "600")
                    seconds = int(retry) if retry.isdigit() else 600
                    self.next_at[venue] = monotonic_s() + max(600, seconds)
                raise

    @staticmethod
    def _get(url: str) -> object:
        if urllib.parse.urlsplit(url).scheme != "https" or urllib.parse.urlsplit(
            url
        ).netloc not in {urllib.parse.urlsplit(host).netloc for host in HOSTS.values()}:
            raise ValueError("fixed public HTTPS host required")
        request = urllib.request.Request(url, headers={"User-Agent": "trader-vps-public-data/1"})  # noqa: S310 -- Scheme and closed host set checked above.
        with urllib.request.urlopen(request, timeout=20) as response:  # noqa: S310 -- Fixed public HTTPS host.
            body = response.read(16 * 1024 * 1024 + 1)
        if len(body) > 16 * 1024 * 1024:
            raise ValueError("public response too large")
        value: object = json.loads(body)
        if isinstance(value, dict) and (
            value.get("retCode", 0) != 0 or value.get("code", "0") != "0"
        ):
            code = value.get("retCode", value.get("code"))
            raise PublicRefusalError(code, value.get("retMsg", value.get("msg", "")))
        return value


def inventory(path: Path) -> list[str]:
    value = json.loads(path.read_bytes())
    symbols = value["symbols"]
    if (
        value.get("schema") != 1
        or not isinstance(symbols, list)
        or len(symbols) != SYMBOL_COUNT
        or any(not isinstance(s, str) or re.fullmatch(r"[A-Z0-9]+USDT", s) is None for s in symbols)
        or len(set(symbols)) != SYMBOL_COUNT
    ):
        raise ValueError("pinned fifty-symbol inventory required")
    return symbols


@dataclass(frozen=True)
class Ratio:
    venue: str
    symbol: str
    metric: str
    period: str

    def __post_init__(self) -> None:
        if (
            self.venue not in ("bybit", "okx")
            or self.metric not in ("long_short", "taker")
            or self.period not in PERIODS
            or NAME.fullmatch(self.symbol) is None
            or (self.venue == "bybit" and self.metric != "long_short")
        ):
            raise ValueError("unsupported public ratio specification")

    @property
    def area(self) -> str:
        return f"ratios/{self.venue}/{self.metric}/{self.symbol}/{self.period}"

    async def page(self, http: PublicGET, *, before: int | None = None) -> list[dict[str, Any]]:
        if self.venue == "bybit":
            params = {
                "category": "linear",
                "symbol": self.symbol,
                "period": self.period,
                "limit": "500",
            }
            if before is not None:
                params["endTime"] = str(before)
            response = mapping(await http.get("bybit", "/v5/market/account-ratio", params))
            return [
                {"ts": int(row["timestamp"]), "data": row} for row in response["result"]["list"]
            ]
        path = "/api/v5/rubik/stat/" + (
            "taker-volume" if self.metric == "taker" else "contracts/long-short-account-ratio"
        )
        params = {"ccy": self.symbol, "period": self.period}
        if self.metric == "taker":
            params["instType"] = "CONTRACTS"
        if before is not None:
            params["end"] = str(before)
        try:
            response = mapping(await http.get("okx", path, params))
        except PublicRefusalError as exc:
            if before is None or (exc.code, exc.message) != OKX_OUTSIDE_WINDOW:
                raise
            return []
        rows: list[dict[str, Any]] = []
        expected_fields = 3 if self.metric == "taker" else 2
        for value in sequence(response["data"]):
            row = sequence(value)
            if len(row) != expected_fields:
                raise ValueError("OKX ratio row differs from its documented field count")
            rows.append({"ts": int(row[0]), "data": row})
        return rows


async def _bybit_linear_pages(http: PublicGET, status: str = "") -> list[dict[str, Any]]:
    """Every cursor page of instruments-info linear (the default status filter, or status); a
    repeated cursor refuses instead of looping."""
    pages: list[dict[str, Any]] = []
    cursor = ""
    seen: set[str] = set()
    while True:
        params = {"category": "linear", "limit": "1000", "cursor": cursor}
        if status:
            params["status"] = status
        pages.append(mapping(await http.get("bybit", "/v5/market/instruments-info", params)))
        cursor = mapping(pages[-1]["result"]).get("nextPageCursor", "")
        if not cursor:
            return pages
        if cursor in seen:
            raise ValueError("Bybit instrument cursor did not advance")
        seen.add(cursor)


async def bybit_symbols(http: PublicGET) -> list[str]:
    """The ratio catalogue's Bybit symbols: USDT LinearPerpetual Trading of every symbolType."""
    symbols: set[str] = set()
    for page in await _bybit_linear_pages(http):
        symbols.update(
            row["symbol"]
            for row in page["result"]["list"]
            if row["status"] == "Trading"
            and row["contractType"] == "LinearPerpetual"
            and row["quoteCoin"] == "USDT"
        )
    if any(re.fullmatch(r"[A-Z0-9]+USDT", symbol) is None for symbol in symbols):
        raise ValueError("invalid Bybit linear symbol")
    return sorted(symbols)


@dataclass(frozen=True)
class BybitCatalogue:
    """One read of the live Bybit catalogue: its crypto scope and the sha256 of its source pages
    (canonical JSON of every response, in request order)."""

    symbols: tuple[str, ...]
    source_sha256: str


def bybit_live_scope(row: dict[str, Any]) -> bool:
    """A crypto USDT- or USDC-margined perpetual, trading or pre-launch (LIVE-DESIGN 1)."""
    quote = row["quoteCoin"]
    return (
        row["contractType"] == "LinearPerpetual"
        and row["status"] in BYBIT_LIVE_STATUSES
        and quote in BYBIT_LIVE_NAMES
        and row["settleCoin"] == quote
        and row["symbolType"] in BYBIT_CRYPTO_TYPES
    )


async def bybit_live_catalogue(http: PublicGET) -> BybitCatalogue:
    """The live recording's Bybit scope, read from both status reads. A live-only function:
    bybit_symbols (the ratio catalogue) keeps its own scope."""
    pages: list[dict[str, Any]] = []
    for status in BYBIT_LIVE_READS:
        pages.extend(await _bybit_linear_pages(http, status))
    symbols: set[str] = set()
    for page in pages:
        for item in sequence(mapping(page["result"])["list"]):
            row = mapping(item)
            if bybit_live_scope(row):
                symbol = row["symbol"]
                if not isinstance(symbol, str) or not BYBIT_LIVE_NAMES[row["quoteCoin"]].fullmatch(
                    symbol
                ):
                    raise ValueError(f"invalid Bybit live symbol {symbol!r}")
                symbols.add(symbol)
    return BybitCatalogue(tuple(sorted(symbols)), hashlib.sha256(canonical(pages)).hexdigest())


async def ratio_catalogue(
    http: PublicGET, *, history: bool, venue: str | None = None
) -> list[Ratio]:
    specs: list[Ratio] = []
    if venue in (None, "okx"):
        response = mapping(await http.get("okx", "/api/v5/rubik/stat/trading-data/support-coin"))
        coins = sequence(mapping(response["data"])["contract"])
        latest = LATEST_PERIODS["okx"]
        periods = (latest, "1H", "1D") if history else (latest,)
        specs.extend(
            Ratio("okx", coin, metric, period)
            for period in periods
            for coin in sorted(coins)
            for metric in ("long_short", "taker")
        )
    if venue in (None, "bybit"):
        symbols = await bybit_symbols(http)
        latest = LATEST_PERIODS["bybit"]
        bybit_periods = (latest, "15min", "30min", "1h", "4h", "1d") if history else (latest,)
        specs.extend(
            Ratio("bybit", symbol, "long_short", period)
            for period in bybit_periods
            for symbol in symbols
        )
    if venue not in (None, "okx", "bybit"):
        raise ValueError("unsupported ratio venue")
    return specs


async def _retried[T](read: Callable[[], Coroutine[Any, Any, T]]) -> T:
    """A catalogue read with CATALOGUE_ATTEMPTS tries spaced 5 s, 10 s, ...; the last failure is
    raised for the caller to keep what it knows."""
    for attempt in range(CATALOGUE_ATTEMPTS):
        try:
            return await read()
        except CATALOGUE_ERRORS:
            if attempt + 1 == CATALOGUE_ATTEMPTS:
                raise
            await asyncio.sleep(CATALOGUE_RETRY_S * (attempt + 1))
    raise RuntimeError("catalogue retry exhausted")


async def _catalogue_retry(http: PublicGET, *, history: bool, venue: str) -> list[Ratio]:
    return await _retried(lambda: ratio_catalogue(http, history=history, venue=venue))


def _ratio_state(path: Path) -> dict[str, Any]:
    try:
        return mapping(json.loads(path.read_bytes()))
    except FileNotFoundError:
        return {}


def _five_minute_handover(
    progress: Path, spec: Ratio, state: dict[str, Any], *, history: bool, fresh: bool
) -> tuple[bool, bool]:
    """Return (skip, bridge) for a 'history' run of the series.

    Only the five-minute series the 'ratios' worker polls is affected. Once it is
    handed over, the 'ratios' worker alone writes its newer rows (and repairs its own
    outages), so another catchup would fetch and write them a second time. A fresh
    catchup that starts while the 'ratios' worker already holds a durable frontier
    bridges both coverages and hands the series over.
    """
    if not history or spec.period != LATEST_PERIODS[spec.venue]:
        return False, False
    if state.get("handed_over", False):
        return True, False
    return False, fresh and "latest" in _ratio_state(progress / "latest" / (spec.area + ".json"))


def _latest_holds_frontier(progress: Path, spec: Ratio) -> bool:
    """The 'ratios' worker polls this five-minute series and holds a durable frontier."""
    return spec.period == LATEST_PERIODS[spec.venue] and "latest" in _ratio_state(
        progress / "latest" / (spec.area + ".json")
    )


def _missed(
    state: dict[str, Any],
    frontier: int,
    pending: dict[str, Any],
    peak: int,
    *,
    history: bool,
    handover: bool = False,
) -> dict[str, Any]:
    state = {
        **state,
        "checked_ms": now_ms(),
        "complete": False,
        "gap": "durable_frontier_not_available",
    }
    if history and not handover:
        return state
    # The exchange no longer serves the rows after the 'ratios' worker's durable
    # frontier. Keep that missing range on record and record newer rows from the
    # peak on: a stuck catchup would stop the live five-minute series.
    missing = {"after_ms": frontier, "before_ms": pending["before"] + 1}
    state = {**state, "latest": peak, "gaps": [*sequence(state.get("gaps", [])), missing]}
    state.pop("catchup", None)
    if handover:
        # A history catchup of a five-minute series can never reach a frontier older than
        # the exchange's window again (OKX 5m: about 48 h); the 'ratios' worker already
        # owns the newer rows, so the series is handed over with its missing range on
        # record instead of failing on every pass. It stays incomplete.
        state["handed_over"] = True
    return state


async def _publish_missed(
    cursor_path: Path, spec: Ratio, state: dict[str, Any], frontier: int
) -> None:
    """Publish a catchup that cannot reach its durable frontier; only a handed-over
    five-minute history series ends without an error."""
    await asyncio.to_thread(publish_bytes, cursor_path, canonical(state), replace=True)
    if not state.get("handed_over", False):
        raise ValueError("ratio catchup did not reach durable frontier")
    LOG.warning(
        "ratio %s: history catchup cannot reach its frontier %s; handed over with the "
        "missing range recorded",
        spec.area,
        frontier,
    )


def _caught_up(state: dict[str, Any], peak: int, *, bridge: bool) -> dict[str, Any]:
    state = {**state, "latest": peak, "checked_ms": now_ms(), "complete": True}
    if bridge:
        state["handed_over"] = True
    state.pop("catchup", None)
    state.pop("gap", None)
    return state


async def _record_ratio(journal: Journal, http: PublicGET, spec: Ratio, *, history: bool) -> None:
    progress = journal.root / "progress"
    cursor_path = progress / ("history" if history else "latest") / (spec.area + ".json")
    state = _ratio_state(cursor_path)
    pending = mapping(state["catchup"]) if "catchup" in state else None
    # Each worker walks back to its own durable frontier: 'history' once its backfill
    # is complete, 'ratios' once it holds one (after an outage longer than one page).
    catchup = (
        bool(state.get("complete", False) or pending is not None) if history else "latest" in state
    )
    skip, bridge = _five_minute_handover(
        progress, spec, state, history=history, fresh=catchup and pending is None
    )
    frontier = state.get("latest", 0)
    before = (
        pending.get("before")
        if pending is not None
        else state.get("before")
        if history and not catchup
        else None
    )
    while True:
        hour = dt.datetime.fromtimestamp(now_ms() / 1000, dt.UTC).hour
        if skip or (history and not (hour >= NIGHT_BEGIN_UTC or hour < NIGHT_END_UTC)):
            return
        rows = await spec.page(http, before=before)
        if before is not None and any(row["ts"] > before for row in rows):
            raise ValueError("history endpoint ignored its end boundary")
        oldest = min((row["ts"] for row in rows), default=None)
        kept = rows if history and not catchup else [row for row in rows if row["ts"] >= frontier]
        await asyncio.to_thread(journal.publish, spec.area, kept)
        latest = max([frontier, *(row["ts"] for row in rows)])
        finished = not history
        if catchup:
            peak = max(latest, pending.get("latest", frontier) if pending else frontier)
            if not rows and pending is not None and peak > frontier:
                missed = _missed(
                    state,
                    frontier,
                    pending,
                    peak,
                    history=history,
                    # Only a catchup that started fresh while 'ratios' held its frontier
                    # (PR227's bridge, kept in its pending state across nights) may hand over.
                    handover=history
                    and (bridge or pending.get("bridge") is True)
                    and _latest_holds_frontier(progress, spec),
                )
                await _publish_missed(cursor_path, spec, missed, frontier)
                return
            if oldest is None or oldest <= frontier:
                state = _caught_up(state, peak, bridge=bridge)
                finished = True
            else:
                before = oldest - 1
                carried = bridge or (pending is not None and pending.get("bridge") is True)
                pending = {"frontier": frontier, "before": before, "latest": peak} | (
                    {"bridge": True} if carried else {}
                )
                state = {**state, "catchup": pending, "checked_ms": now_ms(), "complete": False}
                finished = False
        elif history:
            if oldest is None:
                state = {**state, "checked_ms": now_ms(), "complete": True}
                finished = True
            else:
                before = oldest - 1
                state = {
                    "before": before,
                    "latest": latest,
                    "checked_ms": now_ms(),
                    "complete": False,
                }
                frontier = latest
        else:
            state = {**state, "latest": latest, "checked_ms": now_ms()}
        await asyncio.to_thread(publish_bytes, cursor_path, canonical(state), replace=True)
        if finished:
            return


async def ratios(root: Path, *, once: bool, history: bool) -> None:
    journal, http = Journal(root), PublicHTTP()

    async def venue_loop(venue: str) -> int:
        known: list[Ratio] = []
        while True:
            failures = 0
            try:
                known = await _catalogue_retry(http, history=history, venue=venue)
            except (OSError, ValueError, KeyError, TypeError):
                failures += 1
                LOG.exception(
                    "%s ratio catalogue failed; retained %s known jobs", venue, len(known)
                )
            for spec in known:
                try:
                    await _record_ratio(journal, http, spec, history=history)
                except (OSError, ValueError, KeyError, TypeError):
                    failures += 1
                    LOG.exception("ratio %s failed", spec.area)
            if once:
                return failures
            await asyncio.sleep(300 if not history else 3600)

    async with asyncio.TaskGroup() as group:
        jobs = [group.create_task(venue_loop(venue)) for venue in ("okx", "bybit")]
    failures = sum(job.result() for job in jobs)
    if failures:
        raise RuntimeError(f"{failures} public ratio jobs failed")


class StreamBatch:
    def __init__(self, journal: Journal, area: str) -> None:
        self.journal, self.area = journal, area
        self.rows: list[dict[str, Any]] = []

    def append(self, payload: object) -> int:
        """Queue payload stamped with its receive time and return that time."""
        stamp = now_ms()
        self.rows.append({"ts": stamp, "data": payload})
        return stamp

    def flush(self) -> None:
        if self.rows:
            self.journal.publish(self.area, self.rows)
            self.rows.clear()


def utc_day(stamp: int) -> str:
    return dt.datetime.fromtimestamp(stamp / 1000, dt.UTC).strftime("%Y-%m-%d")


def gzip_members(path: Path) -> list[tuple[str, str]]:
    """Stream each member's CRC plus plain/compressed digests with bounded buffers."""
    members: list[tuple[str, str]] = []
    decoder = None
    plain, packed = hashlib.sha256(), hashlib.sha256()
    with path.open("rb") as source:
        pending = b""
        while True:
            if not pending:
                pending = source.read(COPY_BLOCK)
                if not pending:
                    break
            if decoder is None:
                decoder = zlib.decompressobj(31)
                plain, packed = hashlib.sha256(), hashlib.sha256()
            body = decoder.decompress(pending, COPY_BLOCK)
            plain.update(body)
            rest = decoder.unused_data if decoder.eof else decoder.unconsumed_tail
            packed.update(pending[: len(pending) - len(rest)])
            pending = rest
            if decoder.eof:
                members.append((plain.hexdigest(), packed.hexdigest()))
                decoder = None
    if decoder is not None or not members:
        raise ValueError(f"incomplete gzip stream: {path}")
    return members


def stream_chunks(folder: Path) -> list[Path]:
    try:
        entries = list(folder.iterdir())
    except FileNotFoundError:
        return []
    return sorted(
        path
        for path in entries
        if STREAM_CHUNK.fullmatch(path.name) and stat.S_ISREG(path.lstat().st_mode)
    )


def file_digest(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for block in iter(lambda: source.read(COPY_BLOCK), b""):
            digest.update(block)
    return digest.hexdigest()


def seal_stream_members(sealed: Path, sources: list[Path], expected: list[tuple[str, str]]) -> None:
    """Publish one verified member sequence before any source chunk can be retired."""
    folder = sealed.parent
    size = sum(path.stat().st_size for path in sources)
    room = os.statvfs(folder)
    floor = room.f_blocks * room.f_frsize // 10 + FLOOR_EXTRA_BYTES
    if room.f_bavail * room.f_frsize - size < floor:
        raise OSError("disk free-space floor reached; stream chunks retained")
    with tempfile.NamedTemporaryFile(dir=folder, prefix=".compact-", delete=False) as target:
        temporary = Path(target.name)
        digest = hashlib.sha256()
        try:
            for path in sources:
                with path.open("rb") as source:
                    for block in iter(lambda: source.read(COPY_BLOCK), b""):
                        target.write(block)
                        digest.update(block)
            target.flush()
            os.fsync(target.fileno())
        except BaseException:
            target.close()
            temporary.unlink()
            raise
    try:
        if gzip_members(temporary) != expected or file_digest(temporary) != digest.hexdigest():
            raise OSError("compacted stream read-back differs")
        temporary.replace(sealed)
        fsync_directory(folder)
        if file_digest(sealed) != digest.hexdigest():
            raise OSError("published stream artifact differs")
    finally:
        temporary.unlink(missing_ok=True)


def compact_stream_day(root: Path, day: str) -> int:
    """Seal only an owned closed Binance day; incomplete retirement is restartable."""
    if dt.date.fromisoformat(day).isoformat() != day or day >= utc_day(now_ms()):
        raise ValueError("only a closed UTC stream day may be compacted")
    folder = root / "trades" / "binance" / day
    if any(path.is_symlink() for path in (root / "trades", folder.parent, folder)):
        raise ValueError("stream compaction directory must not be a symlink")
    chunks = stream_chunks(folder)
    if not chunks:
        return 0
    sealed = folder / "sealed.jsonl.gz"
    if sealed.is_symlink():
        raise ValueError("stream day artifact must not be a symlink")
    try:
        old = gzip_members(sealed)
    except FileNotFoundError:
        old = []
    included = set(old)
    expected = list(old)
    snapshots: list[tuple[Path, str]] = []
    additions: list[Path] = []
    for path in chunks:
        members = gzip_members(path)
        if len(members) != 1 or members[0][0] != path.name.split(".", 1)[0]:
            raise ValueError(f"stream chunk digest differs: {path}")
        snapshots.append((path, members[0][1]))
        if members[0] not in included:
            additions.append(path)
            expected.extend(members)
            included.update(members)
    if additions:
        seal_stream_members(sealed, ([sealed] if old else []) + additions, expected)
    # A previous attempt may have renamed the artifact before a failed directory sync.
    fsync_directory(folder)
    # The sealed artifact is already verified/durable; a crash after any unlink
    # leaves either archived bytes or the original chunk, never a missing record.
    for path, digest in snapshots:
        if file_digest(path) != digest:
            raise OSError("stream chunk changed during compaction; retained")
        path.unlink()
    fsync_directory(folder)
    return len(snapshots)


class StreamCompactor:
    """One retained physical worker; only closed trades/binance days are eligible."""

    def __init__(self, root: Path) -> None:
        self.root = root
        self.known: set[str] = set()
        self.finished: set[str] = set()
        self.failed: set[str] = set()
        self.pool: ThreadPoolExecutor | None = None
        self.future: Future[int] | None = None
        self.day: str | None = None
        try:
            for path in (root / "trades" / "binance").iterdir():
                if path.is_dir() and not path.is_symlink():
                    try:
                        if dt.date.fromisoformat(path.name).isoformat() == path.name:
                            self.known.add(path.name)
                    except ValueError:
                        continue
        except FileNotFoundError:
            pass

    def _collect(self) -> None:
        if self.future is None or not self.future.done():
            return
        day = self.day
        if day is None:
            raise RuntimeError("compaction worker has no day")
        try:
            self.future.result()
            if not stream_chunks(self.root / "trades" / "binance" / day):
                self.finished.add(day)
        except (OSError, ValueError, EOFError, zlib.error):
            self.failed.add(day)
            LOG.exception("stream day %s compaction failed; recoverable bytes retained", day)
        finally:
            self.future, self.day = None, None

    def schedule(self, days: set[str]) -> None:
        self.known.update(days)
        self._collect()
        if self.future is not None:
            return
        eligible = sorted(
            day for day in self.known - self.finished - self.failed if day < utc_day(now_ms())
        )
        if eligible:
            if self.pool is None:
                self.pool = ThreadPoolExecutor(
                    max_workers=1, thread_name_prefix="public-stream-seal"
                )
            self.day = eligible[0]
            self.future = self.pool.submit(compact_stream_day, self.root, self.day)

    async def close(self) -> None:
        try:
            if self.future is not None:
                waiting = asyncio.wrap_future(self.future)
                while not waiting.done():
                    try:
                        await asyncio.shield(waiting)
                    except asyncio.CancelledError:
                        continue
                    except (OSError, ValueError, EOFError, zlib.error):
                        break
                self._collect()
        finally:
            if self.pool is not None:
                self.pool.shutdown(wait=True)


class TakerBuckets:
    """Observed public Bybit fills, not an invented historical ratio endpoint.

    Preserve base and quote amounts and observed coverage. Reconnects/restarts
    are explicit gaps. Even a connected stream is labelled observed, not a
    complete exchange archive; downstream readers must respect that distinction.
    """

    def __init__(self) -> None:
        self.buckets: dict[tuple[str, int], dict[str, Any]] = {}
        self.ids: set[tuple[str, str]] = set()
        self.queue: deque[tuple[str, str]] = deque()

    def observe(self, message: dict[str, Any]) -> bool:
        parsed = []
        for item in sequence(message["data"]):
            trade = mapping(item)
            symbol, side, stamp = trade["s"], trade["S"], trade["T"]
            if (
                NAME.fullmatch(symbol) is None
                or side not in ("Buy", "Sell")
                or type(stamp) is not int
                or stamp < 0
            ):
                raise ValueError("invalid Bybit public trade")
            identity = (symbol, trade["i"])
            if not isinstance(trade["i"], str) or not trade["i"]:
                raise ValueError("public trade identity required")
            quantity, price = Decimal(trade["v"]), Decimal(trade["p"])
            if not quantity.is_finite() or not price.is_finite() or quantity <= 0 or price <= 0:
                raise ValueError("positive finite public trade values required")
            parsed.append((symbol, side, stamp, identity, quantity, price))
        for symbol, side, stamp, identity, quantity, price in parsed:
            if identity in self.ids:
                continue
            self.ids.add(identity)
            self.queue.append(identity)
            if len(self.queue) > ID_WINDOW:
                self.ids.remove(self.queue.popleft())
            start = stamp // 300_000 * 300_000
            row = self.buckets.setdefault(
                (symbol, start),
                {
                    "ts": start,
                    "symbol": symbol,
                    "buy_base": Decimal(0),
                    "sell_base": Decimal(0),
                    "buy_quote": Decimal(0),
                    "sell_quote": Decimal(0),
                    "observed_trades": 0,
                    "first_trade_ms": stamp,
                    "last_trade_ms": stamp,
                    "coverage": "observed_live_stream",
                },
            )
            prefix = "buy" if side == "Buy" else "sell"
            row[prefix + "_base"] += quantity
            row[prefix + "_quote"] += quantity * price
            row["observed_trades"] += 1
            row["first_trade_ms"] = min(row["first_trade_ms"], stamp)
            row["last_trade_ms"] = max(row["last_trade_ms"], stamp)
        return bool(parsed)

    def flush(self, journal: Journal, *, all_rows: bool = False) -> int:
        return max(self.flush_symbols(journal, all_rows=all_rows).values(), default=0)

    def flush_symbols(self, journal: Journal, *, all_rows: bool = False) -> dict[str, int]:
        """Publish the closed buckets; return each published symbol's latest trade time."""
        latest: dict[str, int] = {}
        for key, row in tuple(self.buckets.items()):
            if all_rows or row["ts"] + 300_000 <= now_ms():
                sample = {
                    name: str(value) if isinstance(value, Decimal) else value
                    for name, value in row.items()
                }
                sample["buy_sell_base_ratio"] = (
                    None if row["sell_base"] == 0 else str(row["buy_base"] / row["sell_base"])
                )
                journal.publish("ratios/bybit/taker_observed/" + key[0] + "/5min", [sample])
                latest[key[0]] = max(latest.get(key[0], 0), row["last_trade_ms"])
                del self.buckets[key]
        return latest


# --- Venue worker status and storage files (LIVE-DESIGN 5.3 status, 8) -------------------------


def wire_size(message: str | bytes) -> int:
    """A received frame's size in bytes, text as UTF-8; ASCII text (the usual frame) is not
    encoded again."""
    if isinstance(message, bytes):
        return len(message)
    return len(message) if message.isascii() else len(message.encode())


def closed_gap_ms(row: dict[str, Any]) -> int:
    """A gap row's closed length (to_ms - from_ms); an open (stopped) gap row counts none."""
    data = row.get("data")
    if (
        isinstance(data, dict)
        and type(data.get("from_ms")) is int
        and type(data.get("to_ms")) is int
    ):
        return int(data["to_ms"] - data["from_ms"])
    return 0


def lag_percentile(counts: list[int], maximum: int | None, percent: int) -> int | None:
    """The nearest-rank percentile of a receive-lag histogram (a count per LAG_BOUNDS_MS bucket and
    one above the last bound): the bound of the bucket holding that rank, capped by the largest
    lag. It is never below the true lag of that rank and exceeds it by less than one bucket; None
    for an empty histogram."""
    if maximum is None:
        return None
    rank = -(-percent * sum(counts) // 100)
    seen = 0
    for bound, count in zip((*LAG_BOUNDS_MS, maximum), counts, strict=True):
        seen += count
        if seen >= rank:
            return min(bound, maximum)
    return maximum


class LagHistogram:
    """One connection's receive lags (ms) in one status window: a count per bucket and the largest
    lag, a fixed size whatever the number of frames."""

    def __init__(self) -> None:
        self.counts = [0] * (len(LAG_BOUNDS_MS) + 1)
        self.maximum: int | None = None

    def add(self, lag_ms: int) -> None:
        self.counts[bisect.bisect_left(LAG_BOUNDS_MS, lag_ms)] += 1
        if self.maximum is None or lag_ms > self.maximum:
            self.maximum = lag_ms

    def summary(self) -> dict[str, int | None]:
        return {
            "lag_samples": sum(self.counts),
            "lag_p50_ms": lag_percentile(self.counts, self.maximum, 50),
            "lag_p99_ms": lag_percentile(self.counts, self.maximum, 99),
            "lag_max_ms": self.maximum,
        }


@dataclass
class ConnectionMeter:
    """One connection's frames, raw bytes, reconnects and receive lags in the open window."""

    messages: int = 0
    raw_bytes: int = 0
    reconnects: int = 0
    lag: LagHistogram = field(default_factory=LagHistogram)

    def summary(self) -> dict[str, int | None]:
        return {
            "messages": self.messages,
            "raw_bytes": self.raw_bytes,
            "reconnects": self.reconnects,
            **self.lag.summary(),
        }


@dataclass
class StatusWindow:
    """A venue worker's counters since its status window opened: per connection, and the rows,
    compressed bytes, gap rows (with their closed length) and floor refusals of its Journal."""

    connections: dict[str, ConnectionMeter] = field(default_factory=dict)
    rows: int = 0
    compressed_bytes: int = 0
    gaps: int = 0
    gap_ms: int = 0
    floor_refusals: int = 0

    def connection(self, key: str) -> ConnectionMeter:
        meter = self.connections.get(key)
        if meter is None:
            meter = self.connections[key] = ConnectionMeter()
        return meter

    def summary(self) -> dict[str, Any]:
        meters = [self.connections[key] for key in sorted(self.connections)]
        return {
            "messages": sum(meter.messages for meter in meters),
            "raw_bytes": sum(meter.raw_bytes for meter in meters),
            "rows": self.rows,
            "compressed_bytes": self.compressed_bytes,
            "reconnects": sum(meter.reconnects for meter in meters),
            "gaps": self.gaps,
            "gap_ms": self.gap_ms,
            "floor_refusals": self.floor_refusals,
            "connections": {
                key: self.connections[key].summary() for key in sorted(self.connections)
            },
        }


class StreamMeter:
    """One venue worker's counters (LIVE-DESIGN 5.3 status), fed by its connections and its
    Journal, in memory only: the open window (replaced at each close), the published bytes per UTC
    day not yet in the storage file, and the FLOOR state. A VenueStatus writes them; a plain meter
    (the combined 'live' mode, a stream or pool started without one) is never written."""

    def __init__(self) -> None:
        self.window = StatusWindow()
        self.day_bytes: dict[str, int] = {}
        self.floor = False
        self.floor_ms: int | None = None

    def received(self, key: str, message: str | bytes) -> None:
        meter = self.window.connection(key)
        meter.messages += 1
        meter.raw_bytes += wire_size(message)

    def lag(self, key: str, received_ms: int, event_ms: object) -> None:
        """A recorded frame's receive lag; a frame without an integer event time adds none."""
        if type(event_ms) is int:
            self.window.connection(key).lag.add(received_ms - event_ms)

    def disconnected(self, key: str) -> None:
        self.window.connection(key).reconnects += 1

    def published(self, area: str, rows: list[dict[str, Any]], sizes: dict[str, int]) -> None:
        """A durable publication: its rows, its compressed bytes per UTC day, and, for a gap area,
        its gap rows. It ends the FLOOR state."""
        window = self.window
        window.rows += len(rows)
        window.compressed_bytes += sum(sizes.values())
        for day, size in sizes.items():
            self.day_bytes[day] = self.day_bytes.get(day, 0) + size
        if area.startswith("gaps/"):
            window.gaps += len(rows)
            window.gap_ms += sum(closed_gap_ms(row) for row in rows)
        if self.floor:
            self.floor = False
            self.floor_changed()

    def refused_at_floor(self) -> None:
        """Journal.publish refused at the free-space floor (it raises next): the FLOOR state."""
        self.window.floor_refusals += 1
        self.floor_ms = now_ms()
        if not self.floor:
            self.floor = True
            self.floor_changed()

    def floor_changed(self) -> None:
        """The FLOOR state changed: a VenueStatus writes its status at once, a plain meter not."""


def proc_cpu_ticks(line: str) -> int:
    """utime + stime (clock ticks) of a /proc/<pid>/stat line; its fields are counted after the
    last ')', since the command name may hold spaces and parentheses."""
    fields = line[line.rindex(")") + 1 :].split()
    return int(fields[PROC_UTIME_FIELD]) + int(fields[PROC_STIME_FIELD])


def proc_status_bytes(text: str, field: str) -> int:
    """A kB field of a /proc/<pid>/status text, in bytes: VmHWM is the peak resident set of the
    process's life, VmRSS the current one."""
    for line in text.splitlines():
        name, _separator, value = line.partition(":")
        if name == field:
            number, unit = value.split()
            if unit != "kB":
                raise ValueError(f"{field} unit {unit!r}")
            return int(number) * 1024
    raise ValueError(f"{field} missing from the /proc status")


def read_status(path: Path) -> tuple[list[dict[str, Any]], bool, int | None]:
    """A status file's closed windows, FLOOR flag and last floor refusal."""
    value = mapping(json.loads(path.read_bytes()))
    hours = [mapping(hour) for hour in sequence(value["hours"])]
    floor, floor_ms = value["floor"], value["floor_ms"]
    if (
        value.get("schema") != 1
        or type(floor) is not bool
        or not (floor_ms is None or type(floor_ms) is int)
    ):
        raise ValueError(f"invalid status file: {path}")
    return hours[-STATUS_HOURS:], floor, floor_ms


def _free_sample(value: object) -> list[int]:
    stamp, free = sequence(value)
    if type(stamp) is not int or type(free) is not int:
        raise TypeError("a free-bytes sample is [ms, bytes], both integers")
    return [stamp, free]


def read_storage(path: Path) -> tuple[dict[str, int], list[list[int]]]:
    """A storage file's published bytes per UTC day and its free-bytes samples [ms, bytes]."""
    value = mapping(json.loads(path.read_bytes()))
    days = mapping(value["days"])
    if value.get("schema") != 1 or any(
        dt.date.fromisoformat(day).isoformat() != day or type(size) is not int
        for day, size in days.items()
    ):
        raise ValueError(f"invalid storage file: {path}")
    return dict(days), [_free_sample(sample) for sample in sequence(value["free"])]


def _previous[T](path: Path, read: Callable[[Path], T]) -> T | None:
    """The previous process's file as read gives it; None when absent or unreadable (logged)."""
    try:
        return read(path)
    except FileNotFoundError:
        return None
    except (OSError, ValueError, TypeError, KeyError) as exc:
        LOG.warning("%s unreadable, started afresh: %s", path, exc)
        return None


def trimmed_samples(samples: list[list[int]], now: int) -> list[list[int]]:
    """The free-bytes samples of the STORAGE_DAYS up to now, at most STORAGE_SAMPLES. A sample
    stamped after now was taken while the wall clock ran ahead and is dropped."""
    recent = [sample for sample in samples if now - STORAGE_DAYS * DAY_MS < sample[0] <= now]
    return recent[-STORAGE_SAMPLES:]


class VenueStatus(StreamMeter):
    """A venue worker's status and storage files (LIVE-DESIGN 5.3 status, 8); the worker's own
    .live-<venue>.lock makes it their one writer.

    progress/streams/<venue>/status.json keeps the last STATUS_HOURS closed windows (one per UTC
    hour; a start or a stop splits one) and the FLOOR state: floor is true from a refusal at the
    free-space floor until a publication succeeds again, floor_ms is the last refusal, and both
    carry across restarts (the worker exits at the floor and its supervisor restarts it).
    progress/storage/<venue>.json keeps the published bytes per UTC day and the filesystem's free
    bytes at each close, never a sample stamped after the wall time of its write. A window closes
    at the first tick of a later UTC hour (the module clock), once it has run STATUS_WINDOW_S by
    the monotonic clock (whatever the wall clock does), and at the stop; both files are written
    then, and the status also at once when the FLOOR state changes. Each window has its measured
    duration_s (monotonic), so its rates never depend on the wall clock. A wall clock stepped back
    behind the window's opening moves the opening there (logged, counters kept), so no window
    ends before it opens. Each window holds the process's peak RSS of its life so far (VmHWM) and
    its current RSS at the close (VmRSS), so growth below an early peak still shows. A file that
    cannot be written is logged and written at the next close; a previous file that cannot be read
    is logged and started afresh: a report never stops the recording."""

    def __init__(
        self,
        root: Path,
        venue: str,
        *,
        proc_stat: Path = PROC_STAT,
        proc_status: Path = PROC_STATUS,
    ) -> None:
        super().__init__()
        self.root, self.venue = root, venue
        self.proc_stat, self.proc_status = proc_stat, proc_status
        self.status_path = root / "progress" / "streams" / venue / "status.json"
        self.storage_path = root / "progress" / "storage" / f"{venue}.json"
        self.started_ms = self.opened_ms = now_ms()
        self.opened_mono = monotonic_s()
        self.opened_ticks = self._usage()[0]
        status = _previous(self.status_path, read_status)
        self.hours, self.floor, self.floor_ms = ([], False, None) if status is None else status
        storage = _previous(self.storage_path, read_storage)
        self.days, self.free = ({}, []) if storage is None else storage

    async def run(self) -> None:
        """Close the window at the end of each UTC hour, for the worker's life."""
        while True:
            await asyncio.sleep(STATUS_TICK_S)
            self.tick()

    def tick(self) -> None:
        """Close the window once the module clock is in a later UTC hour than its opening, or once
        it has run STATUS_WINDOW_S by the monotonic clock."""
        stamp = self._wall(now_ms())
        later_hour = stamp // HOUR_MS > self.opened_ms // HOUR_MS
        if later_hour or monotonic_s() - self.opened_mono >= STATUS_WINDOW_S:
            self.close(stamp)

    def stop(self) -> None:
        """The worker's recording has ended: its last window is closed and written now."""
        self.close(now_ms())

    def _wall(self, stamp: int) -> int:
        """The wall time stamp, after one stepped back behind the window's opening has moved the
        opening there (logged once per step; the counters are kept)."""
        if stamp < self.opened_ms:
            LOG.warning(
                "%s status: wall clock stepped back %s ms behind the window's opening; the window "
                "now opens at %s",
                self.venue,
                self.opened_ms - stamp,
                stamp,
            )
            self.opened_ms = stamp
        return stamp

    def close(self, stamp: int) -> None:
        """Close the open window at wall time stamp into the status, with its monotonic duration,
        add its published bytes and a free-bytes sample to the storage, open the next window and
        write both files."""
        stamp = self._wall(stamp)
        elapsed = monotonic_s()
        ticks, peak, resident = self._usage()
        cpu = None
        if ticks is not None and self.opened_ticks is not None:
            cpu = (ticks - self.opened_ticks) / os.sysconf("SC_CLK_TCK")
        entry: dict[str, Any] = {"from_ms": self.opened_ms, "to_ms": stamp}
        entry |= {"duration_s": round(elapsed - self.opened_mono, 3), "cpu_s": cpu}
        entry |= {"max_rss_bytes": peak, "rss_bytes": resident}
        self.hours = [*self.hours, entry | self.window.summary()][-STATUS_HOURS:]
        self.window, self.opened_ms, self.opened_ticks = StatusWindow(), stamp, ticks
        self.opened_mono = elapsed
        for day, size in self.day_bytes.items():
            self.days[day] = self.days.get(day, 0) + size
        self.day_bytes = {}
        self.days = dict(sorted(self.days.items())[-STORAGE_DAYS:])
        self._write_storage(stamp)
        self._write_status()

    def floor_changed(self) -> None:
        self._write_status()

    def _usage(self) -> tuple[int | None, int | None, int | None]:
        """This process's CPU clock ticks, peak RSS bytes (VmHWM) and current RSS bytes (VmRSS);
        all None, logged, when /proc cannot be read."""
        try:
            ticks = proc_cpu_ticks(self.proc_stat.read_text(encoding="utf-8", errors="replace"))
            text = self.proc_status.read_text(encoding="utf-8", errors="replace")
            peak = proc_status_bytes(text, "VmHWM")
            resident = proc_status_bytes(text, "VmRSS")
        except (OSError, ValueError, IndexError) as exc:
            LOG.warning("%s status: process usage unreadable: %s", self.venue, exc)
            return None, None, None
        return ticks, peak, resident

    def _write_status(self) -> None:
        status = {
            "schema": 1,
            "venue": self.venue,
            "written_ms": now_ms(),
            "started_ms": self.started_ms,
            "floor": self.floor,
            "floor_ms": self.floor_ms,
            "hours": self.hours,
        }
        try:
            publish_bytes(self.status_path, canonical(status), replace=True)
        except OSError as exc:
            LOG.warning("%s status not written, kept for the next write: %s", self.venue, exc)

    def _write_storage(self, stamp: int) -> None:
        """The storage file, with the free bytes of the filesystem its own folder is on; that
        folder is made first, so the write never depends on another file having made it."""
        folder = self.storage_path.parent
        try:
            durable_directory(folder)
            free, _total = disk_space(folder)
            self.free = trimmed_samples([*self.free, [stamp, free]], stamp)
            storage = {"schema": 1, "venue": self.venue, "days": self.days, "free": self.free}
            publish_bytes(self.storage_path, canonical(storage), replace=True)
        except OSError as exc:
            LOG.warning("%s storage not written, kept for the next write: %s", self.venue, exc)


async def stream(  # noqa: C901, PLR0912, PLR0915 -- One connection and its actual flush/gap/reconnect lifetime.
    root: Path, symbols: list[str], venue: str, meter: StreamMeter | None = None
) -> None:
    if venue != "binance":
        raise ValueError("stream() records Binance; Bybit runs on BybitPool")
    counters = StreamMeter() if meter is None else meter
    journal = Journal(root, counters)
    batch = StreamBatch(journal, f"trades/{venue}")
    gaps = StreamBatch(journal, f"gaps/{venue}")
    compactor = StreamCompactor(root)
    progress = root / "progress" / "streams" / f"{venue}.json"
    previous = mapping(json.loads(progress.read_bytes())) if progress.exists() else {}
    down_since: int | None = previous.get("latest_ms", now_ms())

    def flush(*, final: bool = False) -> None:
        latest = max((row["ts"] for row in batch.rows), default=0)
        days = {utc_day(row["ts"]) for row in batch.rows}
        batch.flush()
        if latest:
            publish_bytes(progress, canonical({"latest_ms": latest}), replace=True)
        if not final:
            compactor.schedule(days)

    url = "wss://fstream.binance.com/market/stream?streams=" + "/".join(
        f"{s.lower()}@aggTrade" for s in symbols
    )
    backoff = 1
    try:
        while True:
            try:
                async with websockets.connect(
                    url, open_timeout=20, close_timeout=5, max_size=2**22
                ) as ws:
                    opened, flushed = monotonic_s(), monotonic_s()
                    while True:
                        try:
                            message = await asyncio.wait_for(ws.recv(), timeout=1)
                        except TimeoutError:
                            flush()
                            continue
                        counters.received(BINANCE_CONNECTION, message)
                        value = mapping(json.loads(message))
                        data = mapping(value.get("data", value))
                        if data.get("e") == "aggTrade" and data.get("s") in symbols:
                            if down_since is not None:
                                gaps.append({"from_ms": down_since, "to_ms": now_ms()})
                                gaps.flush()
                                down_since = None
                            # The receive lag against the aggregate's event time (E).
                            counters.lag(BINANCE_CONNECTION, batch.append(value), data.get("E"))
                        if len(batch.rows) >= REST_PAGE_SIZE or monotonic_s() - flushed >= 1:
                            flush()
                            flushed = monotonic_s()
                        if monotonic_s() - opened >= STABLE_STREAM_S:
                            backoff = 1
            except (
                OSError,
                ValueError,
                KeyError,
                TypeError,
                ArithmeticError,
                websockets.WebSocketException,
            ) as exc:
                LOG.warning("%s stream disconnected: %s", venue, exc)
                counters.disconnected(BINANCE_CONNECTION)
                flush()
                if down_since is None:
                    down_since = now_ms()
                await asyncio.sleep(backoff)
                backoff = min(backoff * 2, 60)
    finally:
        try:
            flush(final=True)
            if down_since is not None:
                gaps.append({"from_ms": down_since, "to_ms": None, "stopped_ms": now_ms()})
                gaps.flush()
        finally:
            await compactor.close()


class BybitRefusalError(ValueError):
    """Bybit answered a stream request with success false. Its public linear answers carry no
    numeric code, only ret_msg (docs/v5/ws/connect), so ret_msg is the refusal code logged."""

    def __init__(self, answer: dict[str, Any]) -> None:
        self.code = str(answer.get("ret_msg", ""))
        self.op = str(answer.get("op", ""))
        super().__init__(f"Bybit refused {self.op}: {self.code}")


def bybit_topics(symbols: list[str]) -> list[str]:
    return [f"publicTrade.{symbol}" for symbol in symbols]


def args_chars(symbols: list[str]) -> int:
    """One connection's subscription args length, as Bybit counts its 21,000-character limit."""
    return len(json.dumps(bybit_topics(symbols)))


def connection_key(index: int) -> str:
    return f"c{index:02d}"


def symbols_digest(symbols: list[str]) -> str:
    return hashlib.sha256(canonical(symbols)).hexdigest()


def reconnect_jitter() -> float:
    """A random 0-1 s added to every reconnect backoff (LIVE-DESIGN 4.4)."""
    return secrets.randbelow(1001) / 1000


def _cancelling() -> bool:
    """True while the current task has a pending cancellation request."""
    task = asyncio.current_task()
    return task is not None and task.cancelling() > 0


def _fits(symbols: list[str], cap: int) -> bool:
    chars = args_chars(symbols)
    return chars < cap and chars < WS_ARGS_LIMIT


def split_connections(symbols: list[str], cap: int) -> dict[str, list[str]]:
    """Full split (first start or a changed cap): the sorted symbols fill c00, c01, ... in order,
    each connection's args JSON under the cap."""
    connections: list[list[str]] = []
    for symbol in sorted(symbols):
        if connections and _fits([*connections[-1], symbol], cap):
            connections[-1].append(symbol)
        elif _fits([symbol], cap):
            connections.append([symbol])
        else:
            raise ValueError(f"Bybit symbol {symbol} alone exceeds the args cap {cap}")
    return {connection_key(index): members for index, members in enumerate(connections)}


def assign_connections(
    previous: dict[str, list[str]], symbols: list[str], cap: int
) -> dict[str, list[str]]:
    """Stable assignment (LIVE-DESIGN 4.2): a kept symbol stays on its connection, a removed one
    moves nobody, a new one joins the connection with the most room, else a new connection."""
    wanted = set(symbols)
    kept = {key: [s for s in members if s in wanted] for key, members in sorted(previous.items())}
    connections = {key: members for key, members in kept.items() if members}
    placed = {symbol for members in connections.values() for symbol in members}
    for symbol in sorted(wanted - placed):
        roomiest = min(connections, key=lambda key: args_chars(connections[key]), default=None)
        if roomiest is not None and _fits(sorted([*connections[roomiest], symbol]), cap):
            connections[roomiest] = sorted([*connections[roomiest], symbol])
        else:
            free = next(
                i for i in range(len(connections) + 1) if connection_key(i) not in connections
            )
            connections[connection_key(free)] = [symbol]
    return dict(sorted(connections.items()))


@dataclass(frozen=True)
class StoredLayout:
    """progress/catalogue/bybit.json: the cap, the connections and the generation whose progress
    files (progress/streams/bybit/<conn>-<generation>.json) hold their coverage, the change of the
    recorded set this generation applied (None for none) and the file's sha256."""

    cap: int
    generation: int
    connections: dict[str, list[str]]
    change: dict[str, Any] | None = None
    sha256: str = ""


def progress_path(folder: Path, key: str, generation: int) -> Path:
    return folder / f"{key}-{generation}.json"


def set_change(
    ms: int, added: list[str], removed: list[str], source_sha256: str
) -> dict[str, Any] | None:
    """A change of the recorded set as a layout carries it (None when nothing changed)."""
    if not added and not removed:
        return None
    return {"ms": ms, "added": added, "removed": removed, "source_sha256": source_sha256}


def _valid_change(change: object) -> bool:
    if change is None:
        return True
    if not isinstance(change, dict) or set(change) != {"ms", "added", "removed", "source_sha256"}:
        return False
    names = [change["added"], change["removed"]]
    return (
        type(change["ms"]) is int
        and change["ms"] >= 0
        and isinstance(change["source_sha256"], str)
        and all(isinstance(group, list) for group in names)
        and all(isinstance(s, str) and NAME.fullmatch(s) for group in names for s in group)
    )


def _stored_assignment(path: Path) -> StoredLayout | None:
    """The layout of progress/catalogue/bybit.json, or None before its first start."""
    try:
        body = path.read_bytes()
    except FileNotFoundError:
        return None
    value = mapping(json.loads(body))
    cap, generation = value["args_chars_per_connection"], value["generation"]
    connections = mapping(value["connections"])
    members = [symbol for symbols in connections.values() for symbol in sequence(symbols)]
    if (
        value.get("schema") != 1
        or type(cap) is not int
        or type(generation) is not int
        or generation < 1
        or any(CONNECTION_KEY.fullmatch(key) is None for key in connections)
        or any(not isinstance(symbol, str) or NAME.fullmatch(symbol) is None for symbol in members)
        or len(set(members)) != len(members)
        or not _valid_change(value.get("change"))
    ):
        raise ValueError(f"invalid Bybit connection assignment: {path}")
    layout = {key: list(symbols) for key, symbols in connections.items()}
    digest = hashlib.sha256(body).hexdigest()
    return StoredLayout(cap, generation, layout, value.get("change"), digest)


def _saved_progress(path: Path) -> dict[str, Any] | None:
    """A stream progress file, or None when absent; latest_ms is None before a durable trade.
    refused (absent in older files) maps each refused member to the time its coverage stopped."""
    try:
        value = mapping(json.loads(path.read_bytes()))
    except FileNotFoundError:
        return None
    latest, refused = value.get("latest_ms"), value.get("refused", {})
    if (
        (latest is not None and (type(latest) is not int or latest < 0))
        or not isinstance(refused, dict)
        or any(NAME.fullmatch(symbol) is None for symbol in refused)
        or any(type(since) is not int or since < 0 for since in refused.values())
    ):
        raise ValueError(f"invalid stream progress: {path}")
    return value


def _stored_refusals(stored: StoredLayout, folder: Path) -> list[tuple[str, str, int]]:
    """(connection, symbol, since) of each refusal the stored generation's progress files keep,
    for a symbol that is still a stored member of that connection."""
    refusals: list[tuple[str, str, int]] = []
    for key, members in stored.connections.items():
        saved = _saved_progress(progress_path(folder, key, stored.generation)) or {}
        refused: dict[str, int] = saved.get("refused", {})
        refusals.extend((key, s, since) for s, since in sorted(refused.items()) if s in members)
    return refusals


def _prior_latest(
    symbols: list[str], stored: StoredLayout | None, folder: Path, legacy: Path
) -> dict[str, int | None]:
    """Each symbol's durable coverage point before this start (LIVE-DESIGN 5.3): its stored
    connection's latest_ms in the stored generation's file, None for a symbol new since the
    stored assignment.

    Those files are never overwritten while the assignment names them (_publish_layout), so they
    hold the stored members. One that is absent or names other members (a manual change) gets
    the oldest point known (the stored generation's files and the legacy one-connection file,
    which is read here and never written), never a later one."""
    if stored is None:
        return dict.fromkeys(symbols, (_saved_progress(legacy) or {}).get("latest_ms"))
    saved = {
        key: _saved_progress(progress_path(folder, key, stored.generation))
        for key in stored.connections
    }
    trusted = {
        key: value.get("latest_ms")
        for key, value in saved.items()
        if value is not None and value.get("symbols") == stored.connections[key]
    }
    oldest = None
    if len(trusted) < len(saved):
        known = [value.get("latest_ms") for value in saved.values() if value is not None]
        known.append((_saved_progress(legacy) or {}).get("latest_ms"))
        oldest = min((stamp for stamp in known if stamp is not None), default=None)
    owner = {symbol: key for key, members in stored.connections.items() for symbol in members}
    prior: dict[str, int | None] = dict.fromkeys(symbols)
    for symbol in symbols:
        if symbol in owner:
            # A trusted file's own value wins, even None (never recorded); others get the oldest.
            prior[symbol] = trusted.get(owner[symbol], oldest)
    return prior


def _holds(path: Path, plain: bytes) -> bool:
    """True when path is a regular gzip file whose content is exactly plain. False when it is
    absent, or anything else (a link, other content, unreadable): Journal.publish then writes it
    or refuses the different publication under that name."""
    try:
        return stat.S_ISREG(path.lstat().st_mode) and gzip.decompress(path.read_bytes()) == plain
    except (OSError, EOFError, zlib.error):
        return False


def _carried(members: list[str], prior: dict[str, int | None]) -> int | None:
    """A connection keeps the oldest coverage point of its symbols, so no gap is understated."""
    return min((stamp for symbol in members if (stamp := prior[symbol]) is not None), default=None)


class StreamSocket(Protocol):
    async def send(self, message: str) -> None: ...


@dataclass(frozen=True)
class CatalogueRules:
    """The live catalogue's refresh period and drop limit (live.json, LIVE-DESIGN 3)."""

    refresh_s: int
    max_drop_fraction: float


def _default_catalogue_rules() -> CatalogueRules:
    return CatalogueRules(CATALOGUE_REFRESH_S, MAX_DROP_FRACTION)


@dataclass
class BybitConnection:
    """One connection of the Bybit pool, with its own progress file and gap state.

    symbols are the members the assignment gives it; subscribed are the members its open socket
    holds (from before a subscribe is sent until after its unsubscribe is sent, empty once the
    socket is closed); resubscribe asks its session to bring subscribed to symbols. A member whose
    topic Bybit refused is blocked (not subscribed again before the next refresh) and
    refused_since keeps when its coverage stopped; pending holds this socket's unanswered
    subscribe requests by req_id, sent counts its requests."""

    key: str
    symbols: list[str]
    latest: int | None
    down_since: int | None
    opened_ms: int | None = None
    backoff: int = 1
    subscribed: frozenset[str] = frozenset()
    resubscribe: bool = False
    blocked: set[str] = field(default_factory=set)
    refused_since: dict[str, int] = field(default_factory=dict)
    pending: dict[str, list[str]] = field(default_factory=dict)
    sent: int = 0

    def progress(self) -> bytes:
        """The progress file: the connection's coverage and, per member, an open refusal."""
        refused = {s: since for s, since in self.refused_since.items() if s in self.symbols}
        return canonical(
            {
                "latest_ms": self.latest,
                "symbols": self.symbols,
                "symbols_sha256": symbols_digest(self.symbols),
                "opened_ms": self.opened_ms,
                "refused": refused,
            }
        )

    def gap(
        self, to_ms: int | None, symbols: list[str] | None = None, since: int | None = None
    ) -> dict[str, Any]:
        """A gap row of today's shape plus the connection and the symbols it covers (default its
        members, from down_since unless since is given)."""
        members = self.symbols if symbols is None else symbols
        row = {
            "from_ms": self.down_since if since is None else since,
            "to_ms": to_ms,
            "conn": self.key,
            "symbols_sha256": symbols_digest(members),
            "symbols": list(members),
        }
        if to_ms is None:
            row["stopped_ms"] = now_ms()
        return row


class BybitPool:
    """Bybit taker buckets over connections of bounded args (LIVE-DESIGN 3, 4.1, 4.2, 4.4, 5.3).

    One shared TakerBuckets is fed by every connection and each publicTrade topic is subscribed
    on exactly one connection. A symbol keeps its connection key for the process life and across
    restarts (progress/catalogue/bybit.json); only a changed cap re-splits, with gap rows. Each
    layout is a new generation of progress files, so a kill at any write leaves the durable
    assignment with intact files of its own generation.

    With a catalogue source the set is re-read every refresh_s and its difference is subscribed
    and unsubscribed on the open connections (no reconnect, no gap row). The subscription is the
    union of the scopes this pool records, today the taker scope alone; each writer keeps only
    its own scope's frames. The meter (the venue worker's status) counts every connection's frames,
    receive lags and reconnects and every publication of the pool's Journal.
    """

    def __init__(
        self,
        root: Path,
        symbols: list[str],
        cap: Callable[[], int],
        rules: Callable[[], CatalogueRules] = _default_catalogue_rules,
        *,
        source: Callable[[], Coroutine[Any, Any, BybitCatalogue]] | None = None,
        source_sha256: str = "",
        meter: StreamMeter | None = None,
    ) -> None:
        self.root, self.cap_source, self.cap = root, cap, cap()
        self.symbols = sorted(set(symbols))
        # The taker writer's own scope (crypto, DATA-TOOLS-DESIGN-ANSWERS-20261127 (1)).
        self.taker_scope = frozenset(self.symbols)
        # source_sha256: the start catalogue's, journaled with the start's change of the set.
        self.rules, self.source, self.source_sha256 = rules, source, source_sha256
        self.fetch: asyncio.Task[BybitCatalogue] | None = None
        self.next_refresh = 0.0
        self.meter = StreamMeter() if meter is None else meter
        self.journal = Journal(root, self.meter)
        self.gaps = StreamBatch(self.journal, "gaps/bybit")
        self.takers = TakerBuckets()
        self.folder = root / "progress" / "streams" / "bybit"
        self.assignment = root / "progress" / "catalogue" / "bybit.json"
        self.assignment_sha256 = ""
        self.generation = 0
        self.connections: dict[str, BybitConnection] = {}
        self.tasks: dict[str, asyncio.Task[None]] = {}
        self.attempt_lock = asyncio.Lock()
        self.next_attempt = 0.0

    def plan(self) -> None:
        """Assign the symbols at start: stable unless the stored cap differs (a logged re-split).

        The start's change of the recorded set against the stored assignment is carried by the
        new layout and journaled; a stored member no longer in the set gets a stopped gap row from
        its prior coverage, as a removal while running does."""
        stored = _stored_assignment(self.assignment)
        legacy = self.root / "progress" / "streams" / "bybit.json"
        before = set() if stored is None else {s for m in stored.connections.values() for s in m}
        if stored is not None:
            # A kill between its assignment and its journal row left that row unwritten; the row
            # is content-addressed, so writing it again adds nothing when it exists.
            self._journal_change(stored.change, stored.sha256)
        prior = _prior_latest(sorted(before | set(self.symbols)), stored, self.folder, legacy)
        if stored is not None and stored.cap == self.cap:
            layout = assign_connections(stored.connections, self.symbols, self.cap)
        else:
            if stored is not None:
                LOG.warning("bybit args cap %s -> %s: full re-split", stored.cap, self.cap)
            layout = split_connections(self.symbols, self.cap)
        self.generation = 0 if stored is None else stored.generation
        stamp = now_ms()
        if stored is not None:
            self._stop_removed(stored, prior)
        connections = {}
        for key, members in layout.items():
            # A connection none of whose members has prior coverage starts its saved coverage at
            # this start (as one a refresh opens does), so a kill before its first flush still
            # gives the restart a gap from here, and a member dropped later a stopped row.
            latest = _carried(members, prior)
            start = stamp if latest is None else latest
            connections[key] = BybitConnection(key, members, start, start)
        added, removed = sorted(set(self.symbols) - before), sorted(before - set(self.symbols))
        change = set_change(stamp, added, removed, self.source_sha256)
        self._publish_layout(connections, self.cap, change)

    def _stop_removed(self, stored: StoredLayout, prior: dict[str, int | None]) -> None:
        """Stopped gap rows, written before the new assignment (a kill can repeat a row but never
        lose one): for the stored members a start drops, from their prior coverage (a member
        never recorded has none to stop), and for each stored refusal, its symbol's own row from
        the refusal. The connection's restart gap starts at its saved coverage, so with that row
        a refused symbol's loss counts from its refusal, its co-members' from their coverage."""
        kept = set(self.symbols)
        for key, members in stored.connections.items():
            gone = [symbol for symbol in members if symbol not in kept]
            since = _carried(gone, prior)
            if since is not None:
                self.gaps.append(BybitConnection(key, gone, since, since).gap(None))
        for key, symbol, refused in _stored_refusals(stored, self.folder):
            self.gaps.append(BybitConnection(key, [symbol], refused, refused).gap(None))
        self.gaps.flush()

    def _save(self, connection: BybitConnection) -> None:
        # One writer per file: this worker's pool, in the generation the assignment names. A gap
        # row still queued (a refused write) is made durable before the state the file keeps.
        self.gaps.flush()
        path = progress_path(self.folder, connection.key, self.generation)
        publish_bytes(path, connection.progress(), replace=True)

    def _publish_layout(
        self,
        connections: dict[str, BybitConnection],
        cap: int,
        change: dict[str, Any] | None = None,
    ) -> None:
        """Install a layout as the next generation: its progress files first, then the assignment
        naming that generation and the change of the recorded set it applies (one atomic replace:
        the commit), then that change's journal row, then the older generations' files are
        removed. A file the durable assignment names is never overwritten for other members, so
        a kill at any write leaves an intact generation; leftovers are harmless orphans. A gap
        row still queued is made durable before any progress file."""
        self.gaps.flush()
        generation = self.generation + 1
        for key, connection in connections.items():
            path = progress_path(self.folder, key, generation)
            publish_bytes(path, connection.progress(), replace=True)
        layout = {key: connection.symbols for key, connection in connections.items()}
        record = {
            "schema": 1,
            "args_chars_per_connection": cap,
            "generation": generation,
            "connections": layout,
            "change": change,
        }
        body = canonical(record)
        publish_bytes(self.assignment, body, replace=True)
        self.connections, self.cap, self.generation = connections, cap, generation
        self.assignment_sha256 = hashlib.sha256(body).hexdigest()
        self._journal_change(change, self.assignment_sha256)
        self._remove_other_generations()

    def _journal_change(self, change: dict[str, Any] | None, assignment_sha256: str) -> None:
        """Journal a layout's change of the recorded set (catalogue/bybit). The row is stamped
        with the change's own time, so it always has the same content-derived file name: one row
        per change, never none.

        A file under that name holding the same plain row already IS the row, whatever its gzip
        bytes (another zlib build compresses differently), so it is not written again: a start
        re-writing a stored change can never be refused for it. A different row under that name
        is still refused by Journal.publish."""
        if change is None:
            return
        data = {
            "added": change["added"],
            "removed": change["removed"],
            "assignment_sha256": assignment_sha256,
            "source_sha256": change["source_sha256"],
        }
        row = {"ts": change["ms"], "data": data}
        # Journal.publish's name for a one-row batch: <area>/<UTC day>/<sha256 of its line>.
        plain = canonical(row) + b"\n"
        name = f"{hashlib.sha256(plain).hexdigest()}.jsonl.gz"
        if not _holds(self.root / "catalogue" / "bybit" / utc_day(change["ms"]) / name, plain):
            self.journal.publish("catalogue/bybit", [row])

    def _remove_other_generations(self) -> None:
        """Delete progress files no durable assignment names any more (older generations, or a
        newer one a killed publish left behind). A failed delete only leaves an orphan, which the
        next publish removes, so it is logged, not raised."""
        for path in sorted(self.folder.iterdir()):
            match = PROGRESS_FILE.fullmatch(path.name)
            if match is not None and int(match.group(2)) != self.generation:
                try:
                    path.unlink(missing_ok=True)
                except OSError as exc:
                    LOG.warning("bybit stale progress file %s kept: %s", path.name, exc)

    async def run(self) -> None:
        self.plan()
        try:
            self._start()
            # The start read the catalogue: the first refresh is one period later.
            self.next_refresh = monotonic_s() + self.rules().refresh_s
            while True:
                await asyncio.sleep(POOL_TICK_S)
                self._raise_failed()
                self.flush()
                cap = self.cap_source()
                if cap != self.cap:
                    await self._resplit(cap)
                await self._refresh()
        finally:
            await self._shutdown()

    async def _refresh(self) -> None:
        """Start a catalogue read every refresh_s and apply it at the first tick after it ends,
        so every layout change stays in this loop. A failed read keeps the last set."""
        if self.source is None:
            return
        if self.fetch is None:
            if monotonic_s() >= self.next_refresh:
                self.next_refresh = monotonic_s() + self.rules().refresh_s
                self.fetch = asyncio.create_task(self.source())
            return
        if not self.fetch.done():
            return
        fetch, self.fetch = self.fetch, None
        try:
            catalogue = fetch.result()
        except CATALOGUE_ERRORS as exc:
            LOG.warning(
                "bybit catalogue refresh failed; keeping the last %s symbols: %s",
                len(self.symbols),
                exc,
            )
            return
        # The topics Bybit refused since the last refresh are tried again.
        for connection in self.connections.values():
            if connection.blocked:
                connection.blocked.clear()
                connection.resubscribe = True
        await self._apply(catalogue)

    async def _apply(self, catalogue: BybitCatalogue) -> None:
        """Subscribe the new symbols and unsubscribe the removed ones on the open connections
        (LIVE-DESIGN 3, 4.2): a new symbol joins the connection with the most room (else a new
        connection), a removal moves nobody, and a drop above max_drop_fraction is refused."""
        current, wanted = set(self.symbols), set(catalogue.symbols)
        removed = sorted(current - wanted)
        limit = self.rules().max_drop_fraction
        if len(removed) > limit * len(current):
            LOG.warning(
                "bybit catalogue refresh refused: it removes %s of %s symbols (limit %s); "
                "the last set is kept",
                len(removed),
                len(current),
                limit,
            )
            return
        held = self._still_subscribed()
        deferred = sorted((wanted - current) & held)
        if deferred:
            LOG.warning(
                "bybit symbols %s are still held by a socket that dropped them; "
                "they are added at the next refresh",
                deferred,
            )
        added = sorted(wanted - current - held)
        if not added and not removed:
            return
        members = {key: connection.symbols for key, connection in self.connections.items()}
        layout = assign_connections(members, sorted((current & wanted) | set(added)), self.cap)
        # added or removed is not empty here: the change set_change would build.
        change = {
            "ms": now_ms(),
            "added": added,
            "removed": removed,
            "source_sha256": catalogue.source_sha256,
        }
        # A connection left without members is closed first; it holds only removed symbols.
        await self._stop([key for key in self.connections if key not in layout])
        self._install(layout, change)
        self._start([key for key in layout if key not in self.tasks])

    def _still_subscribed(self) -> set[str]:
        """Symbols a socket still holds although its connection dropped them (the unsubscribe is
        not sent yet): placing one on another connection now could subscribe its topic twice."""
        held: set[str] = set()
        for connection in self.connections.values():
            held.update(connection.subscribed.difference(connection.symbols))
        return held

    def _install(self, layout: dict[str, list[str]], change: dict[str, Any]) -> None:
        """Install a refreshed layout as the next generation carrying its change, with no await,
        so no session sees it half installed. A kept connection keeps its socket and its session
        resubscribes the difference; a new key is a new connection whose saved coverage and gap
        start at the change (none of its symbols was recorded before), so a kill before its first
        flush still gives its restart a gap from there. Removed symbols of a down connection get
        their stopped gap row first: a kill can repeat a row but never lose one.

        If the publication fails before its commit (the assignment), the member lists are
        restored: the pool keeps the durable layout. From the commit on the new layout is the
        durable one, so it is kept even when a later step (the journal row, the clean-up) fails."""
        stamp, gone = change["ms"], set(change["removed"])
        previous = dict(self.connections)
        before = {key: connection.symbols for key, connection in previous.items()}
        for key, connection in previous.items():
            lost = [symbol for symbol in before[key] if symbol in gone]
            if lost and connection.down_since is not None:
                # Uncovered since down_since and now out of scope: their gap stops here.
                self.gaps.append(connection.gap(None, lost))
        self.gaps.flush()
        connections = {
            key: previous[key] if key in previous else BybitConnection(key, members, stamp, stamp)
            for key, members in layout.items()
        }
        for key, members in layout.items():
            connections[key].symbols = members
        generation = self.generation
        try:
            self._publish_layout(connections, self.cap, change)
        finally:
            if self.generation == generation:
                for key, members in before.items():
                    previous[key].symbols = members
            else:
                self._adopt(previous, before, gone)

    def _adopt(
        self, previous: dict[str, BybitConnection], before: dict[str, list[str]], gone: set[str]
    ) -> None:
        """After a refreshed layout's commit: resubscribe every kept connection whose members
        changed, forget the removed symbols' refusals and take the new set as the taker scope."""
        for key, connection in previous.items():
            if key in self.connections and connection.symbols != before[key]:
                connection.resubscribe = True
            connection.blocked.difference_update(gone)
            for symbol in gone:
                connection.refused_since.pop(symbol, None)
        self.symbols = sorted(
            s for connection in self.connections.values() for s in connection.symbols
        )
        self.taker_scope = frozenset(self.symbols)

    async def _shutdown(self) -> None:
        """Stop every connection, then flush and close the open gaps. A failure of the final
        flush (e.g. the disk floor) is raised, but never in place of a cancellation: SIGTERM must
        end the worker, which otherwise keeps its locks until SIGKILL."""
        try:
            await self._stop()
        finally:
            try:
                self._final()
            except (OSError, ValueError, KeyError, TypeError, ArithmeticError):
                if not _cancelling():
                    raise
                LOG.exception("bybit final flush failed while cancelled; its gaps stay open")

    def _start(self, keys: Collection[str] | None = None) -> None:
        for key in self.connections if keys is None else keys:
            self.tasks[key] = asyncio.create_task(self._connection(self.connections[key]))

    def _raise_failed(self) -> None:
        """A connection loop ends only on an unexpected error; it stops the whole pool."""
        for task in self.tasks.values():
            error = None if not task.done() or task.cancelled() else task.exception()
            if error is not None:
                raise error

    async def _stop(self, keys: Collection[str] | None = None) -> None:
        """Cancel and await the connection tasks of keys (default all, with the catalogue read);
        each closes its socket. A task stays listed until it has ended, so an interrupted stop is
        finished by the next."""
        chosen = list(self.tasks) if keys is None else [key for key in keys if key in self.tasks]
        fetch = self.fetch if keys is None else None
        tasks: list[asyncio.Task[Any]] = [self.tasks[key] for key in chosen]
        if fetch is not None:
            tasks.append(fetch)
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        for key in chosen:
            del self.tasks[key]
        if fetch is not None:
            self.fetch = None

    def _final(self) -> None:
        self.flush(final=True)
        for connection in self.connections.values():
            if connection.down_since is not None:
                self.gaps.append(connection.gap(None))
        self.gaps.flush()

    def flush(self, *, final: bool = False) -> None:
        latest = self.takers.flush_symbols(self.journal, all_rows=final)
        if not latest:
            return
        for connection in self.connections.values():
            stamp = max((latest[s] for s in connection.symbols if s in latest), default=None)
            if stamp is not None and connection.down_since is not None:
                # Until its first frame a member may be uncovered since down_since; buckets of
                # other members (the TakerBuckets are shared, e.g. filled before a re-split) must
                # not move its saved coverage past that point.
                stamp = min(stamp, connection.down_since)
            # A refused member is tracked by its own refusal (saved in the same file), never by
            # this shared coverage: its co-members' coverage is not held back by it.
            if stamp is not None and (connection.latest is None or stamp > connection.latest):
                connection.latest = stamp
                self._save(connection)

    async def _resplit(self, cap: int) -> None:
        """A changed cap re-splits the symbols, but only connections whose members change are
        closed and reopened (LIVE-DESIGN 4.2: one reconnect per affected connection). Their new
        gap rows start where their symbols' old connections stopped covering them."""
        layout = split_connections(self.symbols, cap)
        current = {key: connection.symbols for key, connection in self.connections.items()}
        changed = sorted(
            key for key in current.keys() | layout.keys() if current.get(key) != layout.get(key)
        )
        LOG.warning(
            "bybit args cap %s -> %s: re-split, %s connections change (%s before, %s after)",
            self.cap,
            cap,
            len(changed),
            len(current),
            len(layout),
        )
        # Taken before the close handshakes (up to close_timeout each): the affected connections
        # stop recording now, so their gap must start no later than this.
        stamp = now_ms()
        affected = [self.connections[key] for key in changed if key in self.connections]
        await self._stop(changed)
        # An unchanged connection keeps all its symbols, so every symbol of a changed connection
        # comes from an affected one.
        starts: dict[str, int] = {}
        prior: dict[str, int | None] = {}
        refused: dict[str, int] = {}
        blocked: set[str] = set()
        for old in affected:
            for symbol in old.symbols:
                starts[symbol] = stamp if old.down_since is None else old.down_since
                prior[symbol] = old.latest
            refused.update(old.refused_since)
            blocked.update(old.blocked)
        # The new layout is installed only by its publication: if a write fails, the pool keeps
        # the durable old layout and never saves its files for other members.
        connections = {key: c for key, c in self.connections.items() if key not in changed}
        opened = [key for key in changed if key in layout]
        for key in opened:
            members = layout[key]
            down = min(starts[symbol] for symbol in members)
            connection = BybitConnection(key, members, _carried(members, prior), down)
            # A refused member's own refusal (and block) moves with it to its new connection, keyed
            # by symbol: its gap counts from its refusal; the connection's coverage is not capped.
            connection.refused_since = {s: refused[s] for s in members if s in refused}
            connection.blocked = {s for s in members if s in blocked}
            connections[key] = connection
        self._publish_layout(dict(sorted(connections.items())), cap)
        self._start(opened)

    async def _attempt_slot(self) -> None:
        """At most one connection attempt per second for the whole worker (LIVE-DESIGN 4.4)."""
        async with self.attempt_lock:
            await asyncio.sleep(max(0.0, self.next_attempt - monotonic_s()))
            self.next_attempt = monotonic_s() + CONNECT_SPACING_S

    async def _connection(self, connection: BybitConnection) -> None:
        """One connection's reconnect loop: backoff 1 -> 60 s plus a 0-1 s jitter."""
        while True:
            await self._attempt_slot()
            try:
                await self._session(connection)
            except (
                OSError,
                ValueError,
                KeyError,
                TypeError,
                ArithmeticError,
                websockets.WebSocketException,
            ) as exc:
                LOG.warning("bybit %s stream disconnected: %s", connection.key, exc)
                self.meter.disconnected(connection.key)
                if connection.down_since is None:
                    connection.down_since = now_ms()
                await asyncio.sleep(connection.backoff + reconnect_jitter())
                connection.backoff = min(connection.backoff * 2, BACKOFF_MAX_S)

    async def _session(self, connection: BybitConnection) -> None:
        try:
            async with websockets.connect(
                BYBIT_URL, open_timeout=20, close_timeout=5, max_size=2**22
            ) as ws:
                members = [s for s in connection.symbols if s not in connection.blocked]
                if members:
                    await self._subscribe(ws, connection, members)
                connection.opened_ms = now_ms()
                self._save(connection)
                opened = pinged = monotonic_s()
                while True:
                    if monotonic_s() - pinged >= HEARTBEAT_S:
                        await ws.send('{"op":"ping"}')
                        pinged = monotonic_s()
                    if connection.resubscribe:
                        await self._resubscribe(ws, connection)
                    try:
                        message = await asyncio.wait_for(ws.recv(), timeout=1)
                    except TimeoutError:
                        continue
                    self.meter.received(connection.key, message)
                    self._frame(connection, mapping(json.loads(message)))
                    if monotonic_s() - opened >= STABLE_STREAM_S:
                        connection.backoff = 1
        finally:
            # The socket is closed (or abandoned) here: it holds no topic and no request any more.
            connection.subscribed = frozenset()
            connection.pending = {}

    @staticmethod
    async def _subscribe(ws: StreamSocket, connection: BybitConnection, symbols: list[str]) -> None:
        """One subscribe request with its own req_id, which Bybit echoes in its answer (measured
        2026-11-29). Its topics are held from before the send, so a topic that may be on the wire
        is never placed on another connection (BybitPool._still_subscribed)."""
        connection.sent += 1
        req_id = f"{connection.key}-{connection.sent}"
        connection.pending[req_id] = symbols
        connection.subscribed = connection.subscribed.union(symbols)
        request = {"op": "subscribe", "args": bybit_topics(symbols), "req_id": req_id}
        await ws.send(json.dumps(request))

    @staticmethod
    async def _resubscribe(ws: StreamSocket, connection: BybitConnection) -> None:
        """Bring the open socket's subscription to the connection's members on that socket (but
        a blocked one): the unsubscribe first, so it never holds more args than the members."""
        connection.resubscribe = False
        members = set(connection.symbols)
        gone = sorted(connection.subscribed - members)
        if gone:
            await ws.send(json.dumps({"op": "unsubscribe", "args": bybit_topics(gone)}))
            connection.subscribed = connection.subscribed.difference(gone)
        new = sorted(members - connection.subscribed - connection.blocked)
        if new:
            await BybitPool._subscribe(ws, connection, new)

    def _frame(self, connection: BybitConnection, value: dict[str, Any]) -> None:
        topic = value.get("topic", "")
        if not isinstance(topic, str):
            raise TypeError("public stream topic must be text")
        if value.get("success") is False:
            self._refused(connection, value)
            return
        if value.get("success") is True and value.get("op") == "subscribe":
            acked = connection.pending.pop(str(value.get("req_id")), [])
            # An acknowledged topic is covered from now (no trade yet only means no trading).
            self._resumed(connection, [s for s in acked if s in connection.refused_since])
        # The taker writer keeps its own scope only: an unsubscribed topic's frames still arrive
        # for a while (measured 2026-11-29) and are not bucketed.
        symbol = topic.removeprefix("publicTrade.")
        if (
            not topic.startswith("publicTrade.")
            or symbol not in self.taker_scope
            or not self.takers.observe(value)
        ):
            return
        stamp = now_ms()
        # The receive lag against the time Bybit generated the push (its top-level ts).
        self.meter.lag(connection.key, stamp, value.get("ts"))
        if connection.down_since is not None:
            self.gaps.append(connection.gap(stamp))
            self.gaps.flush()
            connection.down_since = None
        if symbol in connection.refused_since:
            self._resumed(connection, [symbol])

    def _resumed(self, connection: BybitConnection, symbols: list[str]) -> None:
        """End the refusals of symbols now covered again: each one's own gap row from its refusal
        to now, then the progress file without them (a kill in between only makes the restart
        write a stopped row for it as well)."""
        if not symbols:
            return
        stamp = now_ms()
        for symbol in symbols:
            since = connection.refused_since[symbol]
            self.gaps.append(connection.gap(stamp, [symbol], since=since))
        self.gaps.flush()
        for symbol in symbols:
            del connection.refused_since[symbol]
        self._save(connection)

    def _refused(self, connection: BybitConnection, value: dict[str, Any]) -> None:
        """A refusal that names a topic of a subscribe this socket sent is handled per topic, and
        the connection's other members stay recorded (measured 2026-11-29): 'handler not found'
        subscribed nothing of the request, so its topic is blocked until the next refresh, with
        its own stopped gap row from now, and the rest is sent again; 'already subscribed'
        subscribed the topics before it, so those after it are sent again. A refusal of a symbol
        that is no longer a member (a refresh removed it while the request was out) leaves no
        state. Any other refusal cannot be attributed to topics and reconnects the connection
        (BybitRefusalError, LIVE-DESIGN 4.4).

        The refusal is tracked per symbol: in memory at once (a repeated refusal never queues a
        second row), in the progress file only after its row is durable (_save writes a queued
        gap row first, so a refused write is retried there, once)."""
        message, req_id = str(value.get("ret_msg", "")), str(value.get("req_id", ""))
        match = BYBIT_REFUSED_TOPIC.fullmatch(message)
        request = connection.pending.get(req_id) if value.get("op") == "subscribe" else None
        if match is None or request is None or match.group(2) not in request:
            raise BybitRefusalError(value)
        symbol, recorded = match.group(2), False
        if match.group(1) == "already subscribed":
            again = request[request.index(symbol) + 1 :]
        else:
            again = request
            if symbol not in connection.symbols:
                LOG.warning(
                    "bybit %s refused %s, no longer one of its members: ignored",
                    connection.key,
                    symbol,
                )
            else:
                connection.blocked.add(symbol)
                if symbol not in connection.refused_since:
                    stamp = now_ms()
                    connection.refused_since[symbol] = stamp
                    self.gaps.append(connection.gap(None, [symbol], since=stamp))
                    recorded = True
        del connection.pending[req_id]
        connection.subscribed = connection.subscribed.difference(again)
        connection.resubscribe = True
        LOG.warning(
            "bybit %s subscribe refused (%s): %s blocked until the next refresh",
            connection.key,
            message,
            sorted(connection.blocked),
        )
        if recorded:
            self._save(connection)


def _default_bybit_cap() -> int:
    return BYBIT_ARGS_CHARS


def _catalogue_source(http: PublicGET) -> Callable[[], Coroutine[Any, Any, BybitCatalogue]]:
    """The pool's refresh read: the live catalogue with the catalogue retries."""

    async def read() -> BybitCatalogue:
        return await _retried(lambda: bybit_live_catalogue(http))

    return read


async def bybit_stream(
    root: Path,
    cap: Callable[[], int] = _default_bybit_cap,
    rules: Callable[[], CatalogueRules] = _default_catalogue_rules,
    meter: StreamMeter | None = None,
) -> None:
    """Bybit taker buckets of the crypto scope over a connection pool whose catalogue is refreshed
    on the open connections; a catalogue outage at start is retried every minute. Every pool counts
    into meter (the venue worker's status)."""
    while True:
        try:
            http = PublicHTTP()
            catalogue = await bybit_live_catalogue(http)
            if not catalogue.symbols:
                # A ValueError, so the start retry below takes it (Binance stays independent).
                raise ValueError("Bybit subscription requires a nonempty instrument catalogue")
            await BybitPool(
                root,
                list(catalogue.symbols),
                cap,
                rules,
                source=_catalogue_source(http),
                source_sha256=catalogue.source_sha256,
                meter=meter,
            ).run()
        except CATALOGUE_ERRORS as exc:
            if _cancelling():
                # An error raised while the worker is being stopped must not turn the stop into a
                # retry: the TaskGroup cancels a child once, so SIGTERM would never finish.
                raise asyncio.CancelledError from exc
            LOG.warning("Bybit catalogue unavailable: %s", exc)
            await asyncio.sleep(60)


async def live(root: Path, symbols: list[str]) -> None:
    async with asyncio.TaskGroup() as group:
        group.create_task(stream(root, symbols, "binance"))
        group.create_task(bybit_stream(root))


class LiveConfigError(ValueError):
    """The live settings file cannot be read or breaks schema 1 (LIVE-DESIGN 6)."""


# Closed keys of every object of the live settings file, schema 1 (LIVE-DESIGN 6), parents first.
LIVE_SECTIONS: tuple[tuple[str, frozenset[str]], ...] = (
    (
        "",
        frozenset(
            {
                "schema",
                "catalogue_refresh_s",
                "max_drop_fraction",
                "binance",
                "bybit",
                "okx",
                "storage",
                "prune",
            }
        ),
    ),
    (
        "binance",
        frozenset(
            {
                "state",
                "classes",
                "streams_per_connection",
                "subscribe_batch",
                "rotate_after_s",
                "overlap_s",
            }
        ),
    ),
    ("bybit", frozenset({"raw", "classes", "args_chars_per_connection"})),
    ("okx", frozenset({"state", "classes", "requests_per_hour"})),
    ("storage", frozenset({"warn_days"})),
    ("prune", frozenset({"binance"})),
    ("prune.binance", frozenset({"enabled", "min_age_days"})),
)
# The exact values a key accepts in THIS release. A recording scope is accepted only when this
# code implements it (Binance 'pinned', Bybit taker buckets with raw 'off', OKX 'off'); a later
# release widens a set together with the code of that scope ('measure', 'on', the reconcile
# prune). Live recording is crypto only (DATA-TOOLS-DESIGN-ANSWERS-20261127 (1)).
LIVE_CHOICES: dict[str, tuple[object, ...]] = {
    "schema": (1,),
    "binance.state": ("pinned",),
    "binance.classes": (["crypto"],),
    "bybit.raw": ("off",),
    "bybit.classes": (["crypto"],),
    "okx.state": ("off",),
    "okx.classes": (["crypto"],),
    "prune.binance.enabled": (False,),
}
# Inclusive integer ranges. Official limits (LIVE-DESIGN 0.4): Binance 1024 streams per
# connection and a 24 h connection life, Bybit 21,000 characters of subscription args, OKX 480
# subscribe requests per connection per hour; the design caps the rotation overlap at 300 s.
# The other bounds only keep a value within a sane order of magnitude.
LIVE_RANGES: dict[str, tuple[int, int]] = {
    "catalogue_refresh_s": (60, 86_400),
    "binance.streams_per_connection": (1, 1_024),
    "binance.subscribe_batch": (1, 1_024),
    "binance.rotate_after_s": (3_600, BINANCE_CONNECTION_LIFE_S - 1),
    "binance.overlap_s": (1, 300),
    "bybit.args_chars_per_connection": (1_000, WS_ARGS_LIMIT),
    "okx.requests_per_hour": (1, 480),
    "storage.warn_days": (1, 3_650),
    "prune.binance.min_age_days": (1, 3_650),
}


def _live_value(config: object, dotted: str) -> object:
    value = config
    for part in filter(None, dotted.split(".")):
        value = mapping(value)[part]
    return value


def _same(value: object, choice: object) -> bool:
    # Exact type as well as value: JSON true is not the integer 1, nor 0 the boolean false.
    return type(value) is type(choice) and value == choice


def _live_sections_problem(config: object) -> str:
    for dotted, keys in LIVE_SECTIONS:
        value = _live_value(config, dotted)
        if not isinstance(value, dict) or set(value) != keys:
            return (
                f"{dotted or 'the settings'} must be an object with exactly the keys {sorted(keys)}"
            )
    return ""


def _live_values_problem(config: dict[str, Any]) -> str:
    for dotted, choices in LIVE_CHOICES.items():
        if not any(_same(_live_value(config, dotted), choice) for choice in choices):
            return f"{dotted} must be " + " or ".join(json.dumps(choice) for choice in choices)
    for dotted, (low, high) in LIVE_RANGES.items():
        value = _live_value(config, dotted)
        if type(value) is not int or not low <= value <= high:
            return f"{dotted} must be an integer in {low}..{high}"
    fraction = config["max_drop_fraction"]
    if type(fraction) is not float or not 0 < fraction < 1:
        return "max_drop_fraction must be a number strictly between 0 and 1"
    binance = config["binance"]
    if binance["subscribe_batch"] > binance["streams_per_connection"]:
        return "binance.subscribe_batch must not exceed binance.streams_per_connection"
    if binance["rotate_after_s"] + binance["overlap_s"] >= BINANCE_CONNECTION_LIFE_S:
        return "binance.rotate_after_s + binance.overlap_s must stay below the 24 h connection life"
    return ""


def live_config_problem(config: object) -> str:
    """'' when config follows schema 1 of the live settings file, else its first problem."""
    return _live_sections_problem(config) or _live_values_problem(mapping(config))


def _unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    if len({key for key, _value in pairs}) != len(pairs):
        raise ValueError("duplicate key in the live settings file")
    return dict(pairs)


def load_live_config(path: Path) -> dict[str, Any]:
    try:
        value: object = json.loads(path.read_bytes(), object_pairs_hook=_unique_object)
    except (OSError, ValueError, RecursionError) as exc:
        raise LiveConfigError(f"{path}: {exc}") from exc
    problem = live_config_problem(value)
    if problem:
        raise LiveConfigError(f"{path}: {problem}")
    return mapping(value)


class LiveSettings:
    """The last valid live settings; an invalid re-read keeps them and logs (LIVE-DESIGN 6)."""

    def __init__(self, path: Path) -> None:
        self.path = path
        self.current = load_live_config(path)

    def reload(self) -> bool:
        """Re-read the file; True when its valid settings changed."""
        try:
            fresh = load_live_config(self.path)
        except LiveConfigError as exc:
            LOG.warning("live settings invalid, keeping the last valid settings: %s", exc)
            return False
        changed = fresh != self.current
        if changed:
            LOG.info("live settings changed: %s", self.path)
        self.current = fresh
        return changed

    def bybit_cap(self) -> int:
        """The Bybit pool's args cap from the last valid settings (re-read every minute)."""
        cap: int = self.current["bybit"]["args_chars_per_connection"]
        return cap

    def catalogue_rules(self) -> CatalogueRules:
        """The live catalogue's refresh period and drop limit from the last valid settings."""
        return _config_rules(self.current)


def _config_rules(config: dict[str, Any]) -> CatalogueRules:
    return CatalogueRules(config["catalogue_refresh_s"], config["max_drop_fraction"])


async def watch_live_settings(settings: LiveSettings) -> None:
    while True:
        await asyncio.sleep(SETTINGS_REREAD_S)
        await asyncio.to_thread(settings.reload)


def _venue_job(
    root: Path,
    venue: str,
    config: dict[str, Any],
    symbols: list[str] | None,
    bybit_cap: Callable[[], int] | None = None,
    catalogue_rules: Callable[[], CatalogueRules] | None = None,
    meter: StreamMeter | None = None,
) -> Coroutine[Any, Any, None] | None:
    """Today's scope of the venue: its recording job, or None for an idle venue.

    bybit_cap and catalogue_rules re-read the Bybit args cap and the catalogue refresh rules of
    the current settings (default: this config's); the job counts into meter (its status).
    """
    scope = config[venue]["raw" if venue == "bybit" else "state"]
    if venue == "binance" and scope == "pinned" and symbols is not None:
        return stream(root, symbols, "binance", meter)
    if venue == "bybit" and scope == "off":
        # The taker buckets always run; 'raw' off writes no trades/bybit rows (as today).
        cap, rules = config["bybit"]["args_chars_per_connection"], _config_rules(config)
        return bybit_stream(
            root, bybit_cap or (lambda: cap), catalogue_rules or (lambda: rules), meter
        )
    if venue == "okx" and scope == "off":
        return None
    raise ValueError(f"live {venue} scope {scope!r} is not implemented by this release")


async def live_worker(
    root: Path, venue: str, settings: LiveSettings, symbols: list[str] | None
) -> None:
    """One venue in its own process (LIVE-DESIGN 2) beside its settings re-read.

    A recording venue also keeps its hourly status and storage files (LIVE-DESIGN 5.3, 8); its
    last window is closed after the job has ended (a stop, or the floor's exit), so it counts the
    job's final flush. An idle venue (OKX 'off') keeps the process alive, only re-reads the
    settings and writes nothing.
    """
    status = VenueStatus(root, venue)
    job = _venue_job(
        root, venue, settings.current, symbols, settings.bybit_cap, settings.catalogue_rules, status
    )
    try:
        async with asyncio.TaskGroup() as group:
            group.create_task(watch_live_settings(settings))
            if job is not None:
                group.create_task(job)
                group.create_task(status.run())
    finally:
        if job is not None:
            status.stop()


def check_config(path: Path) -> int:
    try:
        load_live_config(path)
    except LiveConfigError as exc:
        print(f"LIVE CONFIG INVALID: {exc}", file=sys.stderr)
        return 1
    print(f"LIVE CONFIG OK: {path}")
    return 0


def days_to_floor(
    samples: Collection[tuple[int, int]],
    free_bytes: int,
    floor_bytes: int,
    at_ms: int,
    window_ms: int,
    min_span_ms: int,
) -> dict[str, Any]:
    """The free-space forecast (LIVE-DESIGN 8), pure arithmetic: no I/O and no clock, so the
    standalone reconcile can carry an AST-identical copy.

    The trend is the filesystem's own free bytes, (ms, bytes) samples, so the growth of every tape
    on it counts (measured 2026-11-29: summed per-folder growth of touched files is unreliable):
    the least-squares slope of the samples of the window_ms up to at_ms, computed exactly in
    integers. Samples spanning less than min_span_ms are not enough. A filesystem at or below the
    floor has 0 days left; a trend that does not decrease gives no date."""
    recent = sorted(sample for sample in samples if at_ms - window_ms <= sample[0] <= at_ms)
    span = recent[-1][0] - recent[0][0] if recent else 0
    above = free_bytes - floor_bytes
    decrease = None
    if span > 0 and span >= min_span_ms:
        count = len(recent)
        sum_t = sum(stamp for stamp, _free in recent)
        sum_f = sum(free for _stamp, free in recent)
        sxx = count * sum(stamp * stamp for stamp, _free in recent) - sum_t * sum_t
        sxy = count * sum(stamp * free for stamp, free in recent) - sum_t * sum_f
        decrease = -sxy * DAY_MS / sxx
    days: float | None = None
    if above <= 0:
        days = 0
    elif decrease is not None and decrease > 0:
        days = round(above / decrease, 1)
    trend = "not enough samples"
    if decrease is not None:
        trend = "decreasing" if decrease > 0 else "not decreasing"
    return {
        "free_bytes": free_bytes,
        "floor_bytes": floor_bytes,
        "above_floor_bytes": above,
        "samples": len(recent),
        "span_days": round(span / DAY_MS, 2),
        "trend": trend,
        "decrease_bytes_per_day": None if decrease is None else round(decrease),
        "days_to_floor": days,
    }


def venue_bytes_per_day(days: dict[str, int], today: str, window_days: int) -> dict[str, Any]:
    """A venue's published bytes on the closed UTC days of the window_days before today, and their
    mean (information beside the filesystem forecast)."""
    first = (dt.date.fromisoformat(today) - dt.timedelta(days=window_days)).isoformat()
    closed = {day: size for day, size in sorted(days.items()) if first <= day < today}
    mean = sum(closed.values()) // len(closed) if closed else None
    return {"closed_days": closed, "bytes_per_day": mean}


def storage_report(root: Path) -> dict[str, Any]:
    """storage-report (read-only): the forecast from the free-bytes samples of every venue's
    progress/storage file under root (one filesystem), the free bytes now and the floor of
    Journal.publish, with each venue's published bytes per day as information. A storage file that
    cannot be read is named and skipped."""
    at = now_ms()
    free, total = disk_space(root)
    samples: list[tuple[int, int]] = []
    venues: dict[str, Any] = {}
    unreadable: list[str] = []
    for path in sorted((root / "progress" / "storage").glob("*.json")):
        try:
            days, free_samples = read_storage(path)
        except (OSError, ValueError, TypeError, KeyError) as exc:
            unreadable.append(f"{path.name}: {exc}")
            continue
        samples.extend((stamp, size) for stamp, size in free_samples)
        venues[path.stem] = venue_bytes_per_day(days, utc_day(at), STORAGE_TREND_DAYS)
    window = STORAGE_TREND_DAYS * DAY_MS
    forecast = days_to_floor(
        samples, free, free_space_floor(total), at, window, STORAGE_MIN_SPAN_MS
    )
    return forecast | {
        "at_ms": at,
        "total_bytes": total,
        "venues": venues,
        "unreadable": unreadable,
    }


def _read_only(parser: argparse.ArgumentParser, args: argparse.Namespace) -> int:
    """check-config and storage-report read only: no lock, no folder, no file is made."""
    if args.mode == "check-config":
        return check_config(args.path)
    if not args.root.is_dir():
        parser.error(f"storage-report needs an existing --root folder: {args.root}")
    print(json.dumps(storage_report(args.root), sort_keys=True, indent=1))
    return 0


def take_lock(root: Path, name: str) -> TextIO:
    durable_directory(root)
    handle = (root / f".{name}.lock").open("a+", encoding="utf-8")
    try:
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BaseException:
        handle.close()
        raise
    return handle


def share_lock(root: Path, name: str) -> TextIO:
    """A shared hold on .<name>.lock, refused while take_lock(root, name) is held and refusing
    it in turn; several shared holders coexist."""
    durable_directory(root)
    handle = (root / f".{name}.lock").open("a+", encoding="utf-8")
    try:
        fcntl.flock(handle, fcntl.LOCK_SH | fcntl.LOCK_NB)
    except BaseException:
        handle.close()
        raise
    return handle


@contextlib.contextmanager
def mode_locks(root: Path, mode: str, venue: str | None) -> Iterator[None]:
    """The mode's exclusive lock; a venue worker holds a shared .live.lock first, for its life.

    The combined live and the venue workers write the same trades, gaps and progress files and
    compact the same closed days, which only the process lock makes theirs: a worker is refused
    while the combined live holds .live.lock, the combined live while any worker holds its share,
    and workers of different venues coexist, each with its own exclusive .live-<venue>.lock.
    """
    if venue is None:
        with take_lock(root, mode):
            yield
    else:
        with share_lock(root, "live"), take_lock(root, f"live-{venue}"):
            yield


def selftest() -> None:
    with tempfile.TemporaryDirectory(prefix="public-market-selftest-") as folder:
        root = Path(folder)
        rows = [{"ts": 0, "data": {"sample": "public-only"}}]
        journal = Journal(root)
        journal.publish("offline/check", rows)
        paths = list(root.rglob("*.jsonl.gz"))
        if len(paths) != 1 or gzip.decompress(paths[0].read_bytes()) != canonical(rows[0]) + b"\n":
            raise OSError("offline compressed publication self-check failed")
    print("SELFTEST PASS: public recorder offline compressed publication")


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "mode",
        nargs="?",
        choices=("ratios", "history", "live", "check-config", "storage-report"),
    )
    parser.add_argument("path", nargs="?", type=Path, help="live settings file; check-config only")
    parser.add_argument("--selftest", action="store_true")
    parser.add_argument("--root", type=Path, default=Path("/data/tape/public-market"))
    parser.add_argument(
        "--inventory",
        type=Path,
        default=Path("/data/recorder/market-symbols.json"),
        help="pinned symbol inventory; read by live and by live --venue binance (pinned) only",
    )
    parser.add_argument(
        "--venue", choices=LIVE_VENUES, help="live only: record this one venue in this process"
    )
    parser.add_argument("--config", type=Path, help="live --venue only: the live settings file")
    return parser


def _cli_problem(args: argparse.Namespace) -> str:
    rules = (
        (
            (args.mode == "check-config") == (args.path is not None),
            "check-config takes one settings file path; the other modes take none",
        ),
        (args.venue is None or args.mode == "live", "--venue applies to live only"),
        ((args.venue is None) == (args.config is None), "live --venue and --config go together"),
    )
    return next((message for ok, message in rules if not ok), "")


def _job(args: argparse.Namespace, settings: LiveSettings | None) -> Coroutine[Any, Any, None]:
    if settings is not None:
        pinned = args.venue == "binance" and settings.current["binance"]["state"] == "pinned"
        symbols = inventory(args.inventory) if pinned else None
        return live_worker(args.root, args.venue, settings, symbols)
    if args.mode == "live":
        return live(args.root, inventory(args.inventory))
    return ratios(args.root, once=False, history=args.mode == "history")


def main() -> int:
    parser = _parser()
    args = parser.parse_args()
    if os.name != "posix":
        parser.error("Linux only")
    if args.selftest:
        selftest()
        return 0
    if args.mode is None:
        parser.error("a recording mode is required")
    problem = _cli_problem(args)
    if problem:
        parser.error(problem)
    if args.mode in ("check-config", "storage-report"):
        return _read_only(parser, args)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    settings: LiveSettings | None = None
    if args.venue is not None:
        try:
            settings = LiveSettings(args.config)
        except LiveConfigError as exc:
            print(f"LIVE CONFIG INVALID: {exc}", file=sys.stderr)
            return 1
    with mode_locks(args.root, args.mode, args.venue):
        loop = asyncio.SelectorEventLoop()
        task: asyncio.Task[None] | None = None
        try:
            task = loop.create_task(_job(args, settings))
            for sig in (signal.SIGINT, signal.SIGTERM):
                loop.add_signal_handler(sig, task.cancel)
            with contextlib.suppress(asyncio.CancelledError):
                loop.run_until_complete(task)
        finally:
            try:
                if task is not None and not task.done():
                    task.cancel()
                    with contextlib.suppress(asyncio.CancelledError):
                        loop.run_until_complete(task)
            finally:
                try:
                    loop.run_until_complete(loop.shutdown_default_executor())
                finally:
                    loop.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
