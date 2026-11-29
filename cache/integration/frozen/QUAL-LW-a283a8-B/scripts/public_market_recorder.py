"""Free public market recording for the router; no account or trading requests.

Each published batch is an independently verified gzip file under its UTC day.
Live recording reads the pinned Binance symbol inventory. Records retain exchange
payloads; overlapping REST pages are intentionally deduplicated by their source
timestamp by downstream readers, never silently discarded here.

'live --venue binance|bybit|okx --config FILE' records one venue per process and
re-reads the live settings file every minute; 'check-config FILE' validates it.
"""

from __future__ import annotations

import argparse
import asyncio
import contextlib
import datetime as dt
import fcntl
import gzip
import hashlib
import json
import logging
import os
import re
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
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
from typing import TYPE_CHECKING, Any, Protocol, TextIO

import websockets

if TYPE_CHECKING:
    from collections.abc import Coroutine, Iterator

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
# Bybit's documented total public-connection args limit (docs/v5/ws/connect).
WS_ARGS_LIMIT = 21_000
HEARTBEAT_S = 20
STABLE_STREAM_S = 60
CATALOGUE_ATTEMPTS = 3
CATALOGUE_RETRY_S = 5
COPY_BLOCK = 1024 * 1024
STREAM_CHUNK = re.compile(r"[0-9a-f]{64}\.jsonl\.gz\Z")
NIGHT_BEGIN_UTC = 21
NIGHT_END_UTC = 3
# One live worker process per venue (LIVE-DESIGN 2), each re-reading its settings file.
LIVE_VENUES = ("binance", "bybit", "okx")
SETTINGS_REREAD_S = 60
# Binance closes every market-stream connection after 24 h (LIVE-DESIGN 0.4).
BINANCE_CONNECTION_LIFE_S = 86_400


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


async def bybit_symbols(http: PublicGET) -> list[str]:
    symbols: set[str] = set()
    cursor = ""
    seen: set[str] = set()
    while True:
        params = {"category": "linear", "limit": "1000", "cursor": cursor}
        result = mapping(await http.get("bybit", "/v5/market/instruments-info", params))["result"]
        symbols.update(
            row["symbol"]
            for row in result["list"]
            if row["status"] == "Trading"
            and row["contractType"] == "LinearPerpetual"
            and row["quoteCoin"] == "USDT"
        )
        cursor = result.get("nextPageCursor", "")
        if not cursor:
            break
        if cursor in seen:
            raise ValueError("Bybit instrument cursor did not advance")
        seen.add(cursor)
    if any(re.fullmatch(r"[A-Z0-9]+USDT", symbol) is None for symbol in symbols):
        raise ValueError("invalid Bybit linear symbol")
    return sorted(symbols)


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


async def _catalogue_retry(http: PublicGET, *, history: bool, venue: str) -> list[Ratio]:
    for attempt in range(CATALOGUE_ATTEMPTS):
        try:
            return await ratio_catalogue(http, history=history, venue=venue)
        except (OSError, ValueError, KeyError, TypeError):
            if attempt + 1 == CATALOGUE_ATTEMPTS:
                raise
            await asyncio.sleep(CATALOGUE_RETRY_S * (attempt + 1))
    raise RuntimeError("catalogue retry exhausted")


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

    def append(self, payload: object) -> None:
        self.rows.append({"ts": now_ms(), "data": payload})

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
        latest = 0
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
                latest = max(latest, row["last_trade_ms"])
                del self.buckets[key]
        return latest


async def stream(root: Path, symbols: list[str], venue: str) -> None:  # noqa: C901, PLR0912, PLR0915 -- One connection and its actual flush/gap/reconnect lifetime.
    journal = Journal(root)
    batch = StreamBatch(journal, f"trades/{venue}")
    gaps = StreamBatch(journal, f"gaps/{venue}")
    takers = TakerBuckets() if venue == "bybit" else None
    compactor = StreamCompactor(root) if venue == "binance" else None
    progress = root / "progress" / "streams" / f"{venue}.json"
    previous = mapping(json.loads(progress.read_bytes())) if progress.exists() else {}
    down_since: int | None = previous.get("latest_ms", now_ms())

    def flush(*, final: bool = False) -> None:
        latest = max((row["ts"] for row in batch.rows), default=0)
        days = {utc_day(row["ts"]) for row in batch.rows}
        batch.flush()
        if takers is not None:
            latest = max(latest, takers.flush(journal, all_rows=final))
        if latest:
            publish_bytes(progress, canonical({"latest_ms": latest}), replace=True)
        if compactor is not None and not final:
            compactor.schedule(days)

    if venue == "binance":
        url = "wss://fstream.binance.com/market/stream?streams=" + "/".join(
            f"{s.lower()}@aggTrade" for s in symbols
        )
    else:
        url = "wss://stream.bybit.com/v5/public/linear"
    backoff = 1
    try:
        while True:
            try:
                async with websockets.connect(
                    url, open_timeout=20, close_timeout=5, max_size=2**22
                ) as ws:
                    if venue == "bybit":
                        await ws.send(
                            json.dumps(
                                {"op": "subscribe", "args": [f"publicTrade.{s}" for s in symbols]}
                            )
                        )
                    opened, flushed, pinged = monotonic_s(), monotonic_s(), monotonic_s()
                    while True:
                        if venue == "bybit" and monotonic_s() - pinged >= HEARTBEAT_S:
                            await ws.send('{"op":"ping"}')
                            pinged = monotonic_s()
                        try:
                            message = await asyncio.wait_for(ws.recv(), timeout=1)
                        except TimeoutError:
                            flush()
                            continue
                        value = mapping(json.loads(message))
                        if venue == "binance":
                            data = mapping(value.get("data", value))
                            ready = data.get("e") == "aggTrade" and data.get("s") in symbols
                        else:
                            topic = value.get("topic", "")
                            if not isinstance(topic, str):
                                raise TypeError("public stream topic must be text")  # noqa: TRY301 -- Reconnect a malformed external frame.
                            ready = topic.startswith("publicTrade.")
                            if value.get("success") is False:
                                raise ValueError("Bybit subscription refused")  # noqa: TRY301 -- Reconnect the refused external subscription with backoff.
                            if ready and takers is not None:
                                ready = takers.observe(value)
                        if ready:
                            if down_since is not None:
                                gaps.append({"from_ms": down_since, "to_ms": now_ms()})
                                gaps.flush()
                                down_since = None
                            if takers is None:
                                batch.append(value)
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
            if compactor is not None:
                await compactor.close()


async def bybit_stream(root: Path) -> None:
    """Bybit taker buckets on one subscription; a catalogue outage is retried every minute."""
    while True:
        try:
            by_symbols = await bybit_symbols(PublicHTTP())
            if (
                not by_symbols
                or len(json.dumps([f"publicTrade.{s}" for s in by_symbols])) > WS_ARGS_LIMIT
            ):
                raise ValueError(  # noqa: TRY301 -- Keep Binance independent of catalogue outages.
                    "Bybit subscription requires a bounded nonempty instrument catalogue"
                )
            await stream(root, by_symbols, "bybit")
        except (OSError, ValueError, KeyError, TypeError) as exc:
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


async def watch_live_settings(settings: LiveSettings) -> None:
    while True:
        await asyncio.sleep(SETTINGS_REREAD_S)
        await asyncio.to_thread(settings.reload)


def _venue_job(
    root: Path, venue: str, config: dict[str, Any], symbols: list[str] | None
) -> Coroutine[Any, Any, None] | None:
    """Today's scope of the venue: its recording job, or None for an idle venue."""
    scope = config[venue]["raw" if venue == "bybit" else "state"]
    if venue == "binance" and scope == "pinned" and symbols is not None:
        return stream(root, symbols, "binance")
    if venue == "bybit" and scope == "off":
        # The taker buckets always run; 'raw' off writes no trades/bybit rows (as today).
        return bybit_stream(root)
    if venue == "okx" and scope == "off":
        return None
    raise ValueError(f"live {venue} scope {scope!r} is not implemented by this release")


async def live_worker(
    root: Path, venue: str, settings: LiveSettings, symbols: list[str] | None
) -> None:
    """One venue in its own process (LIVE-DESIGN 2) beside its settings re-read.

    An idle venue (OKX 'off') keeps the process alive and only re-reads the settings.
    """
    job = _venue_job(root, venue, settings.current, symbols)
    async with asyncio.TaskGroup() as group:
        group.create_task(watch_live_settings(settings))
        if job is not None:
            group.create_task(job)


def check_config(path: Path) -> int:
    try:
        load_live_config(path)
    except LiveConfigError as exc:
        print(f"LIVE CONFIG INVALID: {exc}", file=sys.stderr)
        return 1
    print(f"LIVE CONFIG OK: {path}")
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
    parser.add_argument("mode", nargs="?", choices=("ratios", "history", "live", "check-config"))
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
    if args.mode == "check-config":
        return check_config(args.path)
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
