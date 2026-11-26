# ruff: noqa: INP001 -- Standalone deployment payload, not an import package.
"""Temporary market-tape recorder for trader-vps (the user's approval of 2026-10-15).

Binance keeps no history of liquidations and only about 30 days of the futures statistics, so this
records them from today until the program's own Phase 3 hub runs on the router and takes over:

* liquidations: USD-M from the all-market stream ``!forceOrder@arr`` on fstream's routed
``/market/ws``
  path (the legacy ``/ws`` path went silent when Binance decommissioned it on 2026-04-23); COIN-M
  from
  the per-symbol ``<symbol>@forceOrder`` streams of every TRADING COIN-M contract, combined on one
  dstream connection (measured on 2026-10-15: dstream's all-market ``!`` streams now carry USD-M
  data,
  so they cannot be used for COIN-M). Binance pushes at most one liquidation per symbol per second,
  so counts are lower bounds.
  One JSON line per message: {"rt": local receive time in ms, "m": the raw message}.
* futures statistics for every TRADING USD-M perpetual: openInterestHist, takerlongshortRatio and
  basis at period 5m. The first pass uses a conservative 29-day backfill window. Full sweeps
  target an hourly cadence; during long sweeps BTCUSDT and ETHUSDT are also checked when due
  between statistics requests. Rows are appended once each (deduplicated by timestamp).

* spreads: the best bid and ask of every USD-M and COIN-M contract every 5 minutes (books/um,
books/cm);
* depth: a 20-level book snapshot of every TRADING USD-M contract once per 30 minutes, evenly spaced
  (depth/um), added on 2026-10-15 under the Phase 12 default Q11 (lost book history cannot be
  recovered).

Kraken Derivatives, the fourth exchange (added 2026-10-16; RC-KR3 of .cache/kr-design/PLAN.md
6.4), keyless on
futures.kraken.com:

* trades: one WebSocket to wss://futures.kraken.com/ws/v1 with the trade feed of every live PF_
perpetual (the
  list read from /instruments every hour; a new listing is subscribed on the open connection), a
  protocol
  ping every 30 s, and on every (re)connect the whole list subscribed again and a gap row written
  (kraken/trades and kraken/trades-gaps: the same {"rt", "m"} rows and gap rows as the liquidation
  streams).
  Every trade type is kept. The types other than fill (liquidation, partialLiquidation, "partial
  liquidation", assignment, termination, block) are Kraken's counterpart of !forceOrder@arr, with
  the taker
  side and every print. Each trade type is logged the first time it is seen, with an hourly count of
  messages and bytes.
* tickers: /derivatives/api/v3/tickers every 60 s (kraken/tickers: every ticker as Kraken sends
it, plus
  "usdt", the PF_USDTUSD index, the USDT/USD history);
* status: /derivatives/api/v3/instruments/status every 5 minutes, changes only (kraken/status; the
first
  row of each day file and of each run is the full list);
* depth: /derivatives/api/v3/orderbook of the 13 Kraken-floor coins (full depth, trimmed to 20
levels a
  side, best first) once per 30 minutes, evenly spaced (kraken/depth).
Kraken's public REST requests are at least 0.5 s apart (its public budget is 2 a second); a 429,
403 or
Cloudflare 1015 answer, or apiLimitExceeded, stops them all for 600 s.

* funding: every 5 minutes, one snapshot of every contract's funding on the other venues, for the
SL-C8 and
  SL-C11 evidence: funding/bn (Binance /fapi/v1/premiumIndex, weight 10), funding/by (Bybit
  /v5/market/tickers?category=linear) and funding/ok (OKX /api/v5/public/funding-rate?instId=ANY).

The folders added on 2026-10-16 gzip their finished days in a worker thread (BackgroundDayFiles,
the same
gzip_day steps), so a day file of about 200 MB does not stall the streams; the Binance folders are
unchanged.

Public data only, no key. Requests to /futures/data/* are paced to at most 300 per 5 minutes (the
documented IP limit is 1000 per 5 minutes); a 418 or 429 stops all polling for the time Binance
asks. Files live under /data/tape (the persistent NVMe); finished days are gzipped. One instance
only (flock on /data/tape/.lock). Stdlib plus websockets 17.2 (the project's own pin).

Crash safety (LA-2 of .cache/p17-design/PLAN.md): a day is gzipped to .jsonl.gz.tmp, fsynced, read
back
and compared, renamed, and only then is the .jsonl deleted; a torn last line (bytes after the last
newline) is cut when a day file is opened; writes are flushed at once and fsynced at most once a
second;
each liquidation stream starts with a gap row from the last record of the previous run to its first
new message.
"""

from __future__ import annotations

import asyncio
import contextlib
import datetime as dt
import gzip
import hashlib
import http.client
import json
import logging
import logging.handlers
import os
import re
import signal
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import zlib
from collections import Counter, deque
from pathlib import Path
from types import ModuleType, SimpleNamespace
from typing import (
    TYPE_CHECKING,
    Any,
    ClassVar,
    Literal,
    NoReturn,
    Protocol,
    Self,
    TextIO,
    TypedDict,
)

if TYPE_CHECKING:
    from collections.abc import AsyncIterator, Awaitable, Callable, Coroutine, Sequence
    from email.message import Message

try:
    import fcntl as _fcntl
except (
    ImportError
):  # --selftest and the offline tests also run on Windows; main() needs Linux (the router)
    fcntl: ModuleType | None = None
else:
    fcntl = _fcntl

import websockets

ROOT = Path(os.environ.get("TAPE_ROOT", "/data/tape"))
UM_LIQUIDATIONS = "wss://fstream.binance.com/market/ws/!forceOrder@arr"
CM_COMBINED = "wss://dstream.binance.com/stream?streams="
FAPI = "https://fapi.binance.com"
DAPI = "https://dapi.binance.com"
METRICS = {
    # name: (path, symbol parameter name, extra parameters)
    "open_interest": ("/futures/data/openInterestHist", "symbol", {}),
    "taker_ratio": ("/futures/data/takerlongshortRatio", "symbol", {}),
    "basis": ("/futures/data/basis", "pair", {"contractType": "PERPETUAL"}),
}
PERIOD = "5m"
PERIOD_MS = 5 * 60 * 1000
BACKFILL_DAYS = 29
PAGE = 500
PACE_REQUESTS = 300
PACE_WINDOW_S = 300.0
REFRESH_S = 3600.0
HTTP_TIMEOUT_S = 15.0
USER_AGENT = "trader-vps-tape-recorder/1"

log = logging.getLogger("tape")


class SpaceStat(Protocol):
    @property
    def f_frsize(self) -> int: ...

    @property
    def f_blocks(self) -> int: ...

    @property
    def f_bavail(self) -> int: ...


class Sender(Protocol):
    async def send(self, text: str, /) -> None: ...


class StreamOptions(TypedDict, total=False):
    ping_interval: float


class BodyResponse(Protocol):
    @property
    def headers(self) -> Message[str, str] | None: ...

    def read(self) -> bytes: ...


def utc_day(ms: int) -> str:
    return dt.datetime.fromtimestamp(ms / 1000, dt.UTC).strftime("%Y-%m-%d")


def now_ms() -> int:
    return time.time_ns() // 1_000_000  # noqa: TID251 -- Archival receive time, never trading authority.


def fsync_dir(folder: Path) -> None:
    if (
        os.name != "posix"
    ):  # a folder cannot be opened on Windows (where only --selftest and the offline tests run)
        return
    fd = os.open(folder, os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def trim_torn_tail(path: Path) -> int:
    """Cut the bytes after the last newline of a day file (a line torn by a crash or a power cut);
    returns how many bytes were cut."""
    try:
        size = path.stat().st_size
    except FileNotFoundError:
        return 0
    keep = 0
    with Path(path).open("r+b") as handle:
        end = size
        while end > 0:
            start = max(0, end - 65536)
            handle.seek(start)
            newline = handle.read(end - start).rfind(b"\n")
            if newline >= 0:
                keep = start + newline + 1
                break
            end = start
        if keep < size:
            handle.truncate(keep)
            handle.flush()
            os.fsync(handle.fileno())
    if keep < size:
        log.warning("%s: cut a torn last line (%d bytes)", path, size - keep)
    return size - keep


def gzip_day(path: Path) -> bool:
    """X.jsonl -> X.jsonl.gz with no window of loss: write X.jsonl.gz.tmp, fsync, read it back and
    compare,
    rename, fsync the folder, and only then delete X.jsonl. False (X.jsonl kept) when the
    read-back differs."""
    trim_torn_tail(path)
    target = path.with_name(path.name + ".gz")
    tmp = path.with_name(path.name + ".gz.tmp")
    plain, packed = hashlib.sha256(), hashlib.sha256()
    with Path(path).open("rb") as src, Path(tmp).open("wb") as raw:
        with gzip.GzipFile(filename=path.name, mode="wb", fileobj=raw) as dst:
            while chunk := src.read(1 << 20):
                plain.update(chunk)
                dst.write(chunk)
        raw.flush()
        os.fsync(raw.fileno())
    try:
        with gzip.open(tmp, "rb") as back:
            while chunk := back.read(1 << 20):
                packed.update(chunk)
    except (OSError, EOFError, zlib.error) as exc:
        log.error(  # noqa: TRY400 -- Preserve the existing bounded single-line public recorder error contract.
            "gzip of %s does not read back (%s: %s); the plain file is kept",
            path,
            type(exc).__name__,
            exc,
        )
        tmp.unlink(missing_ok=True)
        return False
    if packed.digest() != plain.digest():
        log.error("gzip of %s reads back different; the plain file is kept", path)
        tmp.unlink(missing_ok=True)
        return False
    Path(tmp).replace(target)
    fsync_dir(path.parent)
    path.unlink()
    return True


def last_record_ms(folder: Path) -> int | None:
    """The "rt" of the last complete record in the newest day file (.jsonl or .jsonl.gz) of a
    folder;
    an older file is read when the newest has none. None when there is no record at all."""
    for path in sorted(folder.glob("*.jsonl*"), reverse=True):
        if not path.name.endswith((".jsonl", ".jsonl.gz")):
            continue
        try:
            with (
                gzip.open(path, "rb") if path.name.endswith(".gz") else Path(path).open("rb")
            ) as handle:
                if not path.name.endswith(".gz"):
                    with contextlib.suppress(OSError):
                        handle.seek(-(1 << 20), os.SEEK_END)
                tail = deque(handle, maxlen=64)
        except (OSError, EOFError, zlib.error) as exc:
            log.warning("%s unreadable: %s: %s", path, type(exc).__name__, exc)
            continue
        for raw in reversed(tail):
            with contextlib.suppress(ValueError, TypeError, KeyError):
                return int(json.loads(raw)["rt"])
    return None


# The interim reserve guard (.cache/kr-design/PLAN.md 6.4 head; readme :169 "keep 10 % free"),
# until the learning
# plan's storage governor (LE-SG) lands. Sizes in decimal GB, as the plan writes them.
RESERVE_FRACTION = 0.10  # the fixed 10 % free reserve of the filesystem
RESERVE_PAUSE_BYTES = (
    20 * 10**9
)  # raw writes pause below the reserve + 20 GB (the SAFE BOX HOLD level)
RESERVE_RESUME_BYTES = 30 * 10**9  # and resume by themselves above the reserve + 30 GB
RESERVE_WARN_BYTES = (
    60 * 10**9
)  # below the reserve + 60 GB with no governor: ERROR once a day, with the days left
RESERVE_CHECK_EVERY_S = 60.0  # statvfs at most once a minute, and before every new day file
RESERVE_COMPLAIN_EVERY_S = 3600.0  # the ERROR while paused, once an hour
RESERVE_WARN_EVERY_S = 86_400.0


class ReserveGuard:
    """The interim reserve guard of one process. allow() is asked before each write (force=True
    before a new day or
    unit file is opened); it reads os.statvfs of the tape root at most once a minute. Free =
    f_bavail x f_frsize,
    filesystem = f_blocks x f_frsize. Below 10 % + 20 GB it pauses raw writes (allow() is False,
    the writer drops the
    row and calls drop()), logs ERROR at once and then once an hour; above 10 % + 30 GB it resumes
    by itself and
    writes ONE row {"reason": "disk_reserve", "from", "to", "dropped": {folder: rows}} to
    ROOT/disk-reserve/ (also at
    a clean stop while paused, with "to" = the stop time). Between the reserve + 30 GB and + 60 GB
    it logs ERROR once
    a day: "the storage governor is not built; raw recording pauses in about N days". It never
    deletes anything: no
    writer deletes a file by age; deletion is the storage governor's job (readme :169). A failing
    statvfs (or none,
    on Windows) allows the write: recording everything wins over a guard that cannot see the
    disk."""

    def __init__(
        self,
        path_of: Callable[[], Path] | None = None,
        statvfs: Callable[[str], SpaceStat] | None = None,
        clock: Callable[[], float] = time.monotonic,  # noqa: TID251 -- Archival receive/pacing/fsync metadata; never trading clock authority.
        wall: Callable[[], int] | None = None,
    ) -> None:
        self.path_of = path_of or (lambda: ROOT)
        self.statvfs = statvfs if statvfs is not None else getattr(os, "statvfs", None)
        self.clock = clock
        self.wall = wall or now_ms
        self.paused = False
        self.paused_from = 0
        self.checked: float | None = None
        self.complained = 0.0
        self.warned: float | None = None
        self.first: tuple[float, int] | None = None
        self.dropped: Counter[str] = Counter()

    def allow(self, force: bool = False) -> bool:  # noqa: FBT001, FBT002 -- Keep the existing positional public/helper call contract.
        now = self.clock()
        if force or self.checked is None or now - self.checked >= RESERVE_CHECK_EVERY_S:
            self.checked = now
            self._read(now)
        if self.paused and now - self.complained >= RESERVE_COMPLAIN_EVERY_S:
            self.complained = now
            log.error(
                "disk reserve: raw writes are still paused (since %s UTC); nothing is deleted",
                dt.datetime.fromtimestamp(self.paused_from / 1000, dt.UTC).strftime(
                    "%Y-%m-%d %H:%M:%S"
                ),
            )
        return not self.paused

    def drop(self, folder: str) -> None:
        self.dropped[folder] += 1

    def _read(self, now: float) -> None:
        if self.statvfs is None:
            return
        try:
            st = self.statvfs(str(self.path_of()))
        except OSError as exc:
            log.warning(
                "disk reserve: statvfs failed (%s: %s); writing on", type(exc).__name__, exc
            )
            return
        free, total = st.f_bavail * st.f_frsize, st.f_blocks * st.f_frsize
        reserve = RESERVE_FRACTION * total
        if self.first is None:
            self.first = (now, free)
        if not self.paused and free < reserve + RESERVE_PAUSE_BYTES:
            self.paused, self.paused_from, self.complained = True, self.wall(), now
            log.error(
                "disk reserve: %.1f GB free of %.1f GB, below the 10 %% reserve + %.0f GB; "
                "raw writes pause and "
                "resume by themselves above the reserve + %.0f GB; nothing is deleted",
                free / 1e9,
                total / 1e9,
                RESERVE_PAUSE_BYTES / 1e9,
                RESERVE_RESUME_BYTES / 1e9,
            )
        elif self.paused and free > reserve + RESERVE_RESUME_BYTES:
            self._end(self.wall())
            log.info("disk reserve: %.1f GB free; raw writes resume", free / 1e9)
        elif (
            not self.paused
            and free < reserve + RESERVE_WARN_BYTES
            and (self.warned is None or now - self.warned >= RESERVE_WARN_EVERY_S)
        ):
            self.warned = now
            first_at, first_free = self.first
            rate = (
                (first_free - free) / (now - first_at) if now - first_at >= 3600 else 0.0  # noqa: PLR2004 -- Existing protocol/sample limit; preserve literal behavior and offline oracle.
            )  # bytes a second
            left = free - (reserve + RESERVE_PAUSE_BYTES)
            days = f"{left / rate / 86_400:.1f}" if rate > 0 else "an unknown number of"
            log.error(
                "disk reserve: %.1f GB free, below the 10 %% reserve + %.0f GB; "
                "the storage governor is not "
                "built; raw recording pauses in about %s days",
                free / 1e9,
                RESERVE_WARN_BYTES / 1e9,
                days,
            )

    def _end(self, to_ms: int) -> None:
        row = {
            "reason": "disk_reserve",
            "from": self.paused_from,
            "to": to_ms,
            "dropped": dict(sorted(self.dropped.items())),
        }
        self.paused = False
        self.dropped.clear()
        try:
            folder = self.path_of() / "disk-reserve"
            folder.mkdir(parents=True, exist_ok=True)
            with Path(folder / f"{utc_day(to_ms)}.jsonl").open("a", encoding="utf-8") as handle:
                handle.write(json.dumps(row, separators=(",", ":")) + "\n")
                handle.flush()
                os.fsync(handle.fileno())
        except OSError as exc:
            log.error(  # noqa: TRY400 -- Preserve the existing bounded single-line public recorder error contract.
                "disk reserve: the row %s could not be written: %s: %s",
                row,
                type(exc).__name__,
                exc,
            )

    def close(self) -> None:
        """At a clean stop: the row of a pause still open, with "to" = now."""
        if self.paused:
            self._end(self.wall())


GUARD = ReserveGuard()


class DayFiles:
    """Append-only JSONL files per UTC day; earlier days are gzipped once a newer day starts.
    Every write is flushed; the file is fsynced at most once a second (and on close).
    Every write first asks the reserve guard (GUARD, re-read before each new day file): while it
    pauses, the row is
    dropped and counted. A write that fails (a full disk) is logged, the row is dropped and the
    next write opens the
    day file again (cutting a torn tail), so a poll task lives on instead of ending under
    gather()."""

    def __init__(self, folder: Path) -> None:
        self.folder = folder
        folder.mkdir(parents=True, exist_ok=True)
        self.day = ""
        self.handle: TextIO | None = None
        self.synced = 0.0
        self.label = "/".join(folder.parts[-2:])
        self.failed_at: float | None = None
        self.checked_day = ""

    def write(self, line: str, at_ms: int) -> None:
        day = utc_day(at_ms)
        force, self.checked_day = (
            day != self.checked_day,
            day,
        )  # statvfs before each new day file, once
        if not GUARD.allow(force=force):
            GUARD.drop(self.label)
            return
        try:
            self._write(day, line)
        except OSError as exc:
            now = time.monotonic()  # noqa: TID251 -- Archival receive/pacing/fsync metadata; never trading clock authority.
            if self.failed_at is None or now - self.failed_at >= 60:  # noqa: PLR2004 -- Existing protocol/sample limit; preserve literal behavior and offline oracle.
                self.failed_at = now
                log.error(  # noqa: TRY400 -- Preserve the existing bounded single-line public recorder error contract.
                    "%s: a write failed (%s: %s); the row is dropped and the day file opened again",
                    self.label,
                    type(exc).__name__,
                    exc,
                )
            handle, self.handle, self.day = self.handle, None, ""
            if handle is not None:
                with contextlib.suppress(OSError):
                    handle.close()

    def _write(self, day: str, line: str) -> None:
        if day != self.day:
            self.close()
            self.day = day
            path = self.folder / f"{day}.jsonl"
            trim_torn_tail(path)
            self.handle = Path(path).open("a", encoding="utf-8")  # noqa: SIM115
            self.compress_old()
        assert self.handle is not None  # noqa: S101 -- Existing internal file-handle invariant before append, not external authorization.
        self.handle.write(line + "\n")
        self.handle.flush()
        now = time.monotonic()  # noqa: TID251 -- Archival receive/pacing/fsync metadata; never trading clock authority.
        if now - self.synced >= 1.0:
            os.fsync(self.handle.fileno())
            self.synced = now

    def compress_old(self) -> None:
        for path in sorted(self.folder.glob("*.jsonl")):
            if path.stem < self.day:
                try:
                    gzip_day(path)
                except OSError as exc:
                    log.error(  # noqa: TRY400 -- Preserve the existing bounded single-line public recorder error contract.
                        "gzip of %s failed (%s: %s); the plain file is kept",
                        path,
                        type(exc).__name__,
                        exc,
                    )
                    path.with_name(path.name + ".gz.tmp").unlink(missing_ok=True)

    def close(self) -> None:
        if self.handle is not None:
            self.handle.flush()
            os.fsync(self.handle.fileno())
            self.handle.close()
            self.handle = None


GZIP_WORKERS: list[threading.Thread] = []


class BackgroundDayFiles(DayFiles):
    """DayFiles whose finished days are gzipped by a worker thread with the same gzip_day steps,
    so a large day
    file (Kraken tickers, Bybit tickers: about 200 MB plain a day) does not stall the event loop,
    and every
    stream on it, for the many seconds a gzip takes on the router. Used by the folders added on
    2026-10-16; the
    Binance folders keep DayFiles. One worker at a time per folder (a lock); a crash mid-gzip
    leaves the plain
    file, which gzip_day handles on the next start."""

    def __init__(self, folder: Path) -> None:
        super().__init__(folder)
        self.gzip_lock = threading.Lock()

    def compress_old(self) -> None:
        worker = threading.Thread(
            target=self.compress_before, args=(self.day,), name=f"gzip {self.folder}"
        )
        GZIP_WORKERS[:] = [w for w in GZIP_WORKERS if w.is_alive()]
        GZIP_WORKERS.append(worker)
        worker.start()

    def compress_before(self, day: str) -> None:
        with self.gzip_lock:
            for path in sorted(self.folder.glob("*.jsonl")):
                if path.stem < day:
                    try:
                        gzip_day(path)
                    except (OSError, EOFError, ValueError, zlib.error) as exc:
                        log.error(  # noqa: TRY400 -- Preserve the existing bounded single-line public recorder error contract.
                            "gzip of %s failed (%s: %s); the plain file is kept",
                            path,
                            type(exc).__name__,
                            exc,
                        )
                        path.with_name(path.name + ".gz.tmp").unlink(missing_ok=True)


def join_gzip_workers(timeout: float | None = None) -> None:
    """Wait for the gzip workers started so far (main before it returns and lets go of the lock;
    tests)."""
    for worker in list(GZIP_WORKERS):  # noqa: PERF101 -- Preserve the original admitted-worker snapshot while joining.
        worker.join(timeout)


def coinm_url() -> str:
    """One combined dstream URL with <symbol>@forceOrder for every TRADING COIN-M contract."""
    request = urllib.request.Request(  # noqa: S310 -- Existing fixed public HTTPS source, or its offline selftest transport replacement.
        f"{DAPI}/dapi/v1/exchangeInfo", headers={"User-Agent": USER_AGENT}
    )
    with urllib.request.urlopen(request, timeout=HTTP_TIMEOUT_S) as response:  # noqa: S310 - fixed https host
        body = json.loads(response.read())
    symbols = sorted(
        s["symbol"].lower() for s in body.get("symbols", []) if s.get("contractStatus") == "TRADING"
    )
    if not symbols:
        raise OSError("no TRADING COIN-M symbols")
    return CM_COMBINED + "/".join(f"{s}@forceOrder" for s in symbols[:200])


async def record_stream(  # noqa: C901, PLR0912, PLR0913, PLR0915 -- Preserve one existing connection/selftest lifetime and its cleanup ordering.
    name: str,
    url_of: Callable[[], str],
    stop: asyncio.Event,
    subscribe: Callable[[Sender], Coroutine[Any, Any, None]] | None = None,
    *,
    base: str = "liquidations",
    options: StreamOptions | None = None,
    observe: Callable[[object, int], list[dict[str, Any]] | None] | None = None,
    files_class: type[DayFiles] = DayFiles,
    stable_s: float | None = None,
    ready: Callable[[object], bool] | None = None,
) -> None:
    """One WebSocket recorded as {"rt", "m"} rows in ROOT/<base>/<name>/ with its gap rows in
    ROOT/<base>/<name>-gaps/.

    subscribe (added for Kraken on 2026-10-16): a coroutine function given each new connection; it
    sends the
    subscribe messages and runs beside the reader until that connection ends, so every reconnect
    subscribes
    again. options go to websockets.connect (Kraken: its ping interval); observe(message, size)
    sees every
    parsed message after its row is written; files_class makes the day files. stable_s: the
    reconnect backoff
    starts again at 1 s only after a connection that lasted at least this long, so a server that
    accepts and
    then drops each connection is not reconnected to (and resubscribed, with its trade snapshots)
    every second;
    None resets the backoff on every connect. ready (added for Kraken on 2026-10-17, PLAT-10):
    when given, the start
    gap and a reconnect gap close only at the first message for which ready(message) is true
    (Kraken: the first
    trade or trade_snapshot, never its {"event": "info"} frame), and a reconnect gap runs from the
    loss to that
    message; observe may return extra gap rows (Kraken's per-product trade_snapshot gaps), written
    to the gap folder.
    Without them (the Binance streams) the connection, the backoff, the files, the rows and the
    log lines are
    exactly as before."""
    label = name if base == "liquidations" else f"{base}/{name}"
    files = files_class(ROOT / base / name)
    gaps = files_class(ROOT / base / f"{name}-gaps")
    backoff = 1.0
    # The first gap runs from the last record of the previous run (or from this start, when there is
    # none) to the first new message; reconnects before that message lie inside it.
    start_gap: int | None = await asyncio.to_thread(last_record_ms, files.folder) or now_ms()
    down_since: int | None = None
    try:
        while not stop.is_set():
            opened: int | None = None
            try:
                url = await asyncio.to_thread(url_of)
                async with websockets.connect(
                    url, open_timeout=20, close_timeout=5, max_size=2**22, **(options or {})
                ) as ws:
                    opened = now_ms()
                    if subscribe is None:
                        log.info("%s: connected (%d streams)", label, url.count("@"))
                    else:
                        log.info("%s: connected", label)
                    if down_since is not None and ready is None:
                        up = now_ms()
                        gaps.write(json.dumps({"from": down_since, "to": up}), up)
                        down_since = None
                    if stable_s is None:
                        backoff = 1.0
                    feeder = None if subscribe is None else asyncio.create_task(subscribe(ws))
                    try:
                        async for message in ws:
                            received = now_ms()
                            parsed = json.loads(message)
                            row = json.dumps({"rt": received, "m": parsed}, separators=(",", ":"))
                            if ready is None or ready(parsed):
                                if start_gap is not None:
                                    gaps.write(
                                        json.dumps({"from": start_gap, "to": received}), received
                                    )
                                    start_gap = None
                                elif down_since is not None:
                                    gaps.write(
                                        json.dumps({"from": down_since, "to": received}), received
                                    )
                                    down_since = None
                            files.write(row, received)
                            if observe is not None:
                                for extra in observe(parsed, len(message)) or ():
                                    gaps.write(json.dumps(extra), received)
                            if stop.is_set():
                                break
                    finally:
                        if feeder is not None:
                            feeder.cancel()
            except (
                TimeoutError,
                OSError,
                ValueError,
                websockets.WebSocketException,
                json.JSONDecodeError,
            ) as exc:
                log.warning("%s: %s: %s", label, type(exc).__name__, exc)
            if stable_s is not None and opened is not None and now_ms() - opened >= stable_s * 1000:
                backoff = 1.0
            if down_since is None and start_gap is None:
                down_since = now_ms()
            if stop.is_set():
                break
            await asyncio.sleep(backoff)
            backoff = min(backoff * 2, 60.0)
    finally:
        files.close()
        gaps.close()


class Pacer:
    """At most PACE_REQUESTS requests per PACE_WINDOW_S, and a global pause after 418 or 429."""

    def __init__(self) -> None:
        self.sent: deque[float] = deque()
        self.paused_until = 0.0

    async def wait(self) -> None:
        while True:
            now = time.monotonic()  # noqa: TID251 -- Archival receive/pacing/fsync metadata; never trading clock authority.
            if now < self.paused_until:
                await asyncio.sleep(self.paused_until - now)
                continue
            while self.sent and now - self.sent[0] > PACE_WINDOW_S:
                self.sent.popleft()
            if len(self.sent) < PACE_REQUESTS:
                self.sent.append(now)
                return
            await asyncio.sleep(PACE_WINDOW_S - (now - self.sent[0]) + 0.1)

    def pause(self, seconds: float) -> None:
        self.paused_until = max(self.paused_until, time.monotonic() + seconds)  # noqa: TID251 -- Archival receive/pacing/fsync metadata; never trading clock authority.


def http_get(path: str, params: dict[str, str]) -> tuple[int, object, dict[str, str]]:
    url = f"{FAPI}{path}?{urllib.parse.urlencode(params)}"
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})  # noqa: S310 -- Existing fixed public HTTPS source, or its offline selftest transport replacement.
    try:
        with urllib.request.urlopen(request, timeout=HTTP_TIMEOUT_S) as response:  # noqa: S310 - fixed https host
            return response.status, json.loads(response.read()), dict(response.headers)
    except urllib.error.HTTPError as exc:
        with exc:
            return exc.code, None, dict(exc.headers or {})


async def fetch(pacer: Pacer, path: str, params: dict[str, str]) -> object | None:
    await pacer.wait()
    status, body, headers = await asyncio.to_thread(http_get, path, params)
    if status in (418, 429):
        retry = float(headers.get("Retry-After") or 120)
        log.warning("rate limited (%s) on %s; pausing %.0f s", status, path, retry)
        pacer.pause(retry)
        return None
    if status != 200:  # noqa: PLR2004 -- Existing protocol/sample limit; preserve literal behavior and offline oracle.
        log.warning("HTTP %s on %s %s", status, path, params)
        return None
    return body


async def perpetual_symbols(pacer: Pacer) -> list[str]:
    body = await fetch(pacer, "/fapi/v1/exchangeInfo", {})
    if not isinstance(body, dict):
        return []
    return sorted(
        s["symbol"]
        for s in body.get("symbols", [])
        if s.get("status") == "TRADING" and s.get("contractType") == "PERPETUAL"
    )


class MetricFile:
    """One JSONL file per metric and symbol; remembers the last timestamp written."""

    def __init__(self, metric: str, symbol: str) -> None:
        folder = ROOT / "futures_data" / metric
        folder.mkdir(parents=True, exist_ok=True)
        self.path = folder / f"{symbol}.jsonl"
        self.last = 0
        if self.path.exists():
            with Path(self.path).open("rb") as handle:
                with contextlib.suppress(OSError):
                    handle.seek(-4096, os.SEEK_END)
                for raw in handle.read().splitlines()[-5:]:
                    with contextlib.suppress(ValueError, KeyError, TypeError):
                        self.last = max(self.last, int(json.loads(raw)["timestamp"]))

    def append(self, rows: list[dict[str, Any]]) -> int:
        fresh = sorted(
            (r for r in rows if int(r.get("timestamp", 0)) > self.last),
            key=lambda r: int(r["timestamp"]),
        )
        if fresh and not GUARD.allow():
            GUARD.drop("futures_data/" + self.path.parent.name)
            return 0  # self.last stays: the next pass asks again (Binance keeps these 30 days)
        if fresh:
            with Path(self.path).open("a", encoding="utf-8") as handle:
                handle.writelines(json.dumps(row, separators=(",", ":")) + "\n" for row in fresh)
                handle.flush()
                os.fsync(handle.fileno())
            fsync_dir(self.path.parent)
            self.last = int(fresh[-1]["timestamp"])
        return len(fresh)

    def record_recovery_gap(self, recovery_start: int, observed: int) -> bool:
        """Persist the skipped policy interval before admitting its replacement page.

        The29-day retry boundary includes a conservative margin inside Binance's
        documented roughly30-day window. The whole interval is unrecorded here;
        this marker does not assert that every skipped row is irretrievable.
        """
        if not GUARD.allow(force=True):
            GUARD.drop("futures_data/recovery_gaps")
            return False
        folder = ROOT / "futures_data" / "recovery_gaps"
        folder.mkdir(parents=True, exist_ok=True)
        fsync_dir(folder.parent)
        path = folder / f"{self.path.parent.name}-{self.path.stem}.jsonl"
        trim_torn_tail(path)
        row = {
            "kind": "retention_recovery",
            "reason": "backfill_policy_window",
            "metric": self.path.parent.name,
            "symbol": self.path.stem,
            "from_ms": self.last + 1,
            "to_ms": recovery_start,
            "interval": "[from_ms,to_ms)",
            "observed_at_ms": observed,
            "recovery_days": BACKFILL_DAYS,
            "documented_window_start_ms": observed - 30 * 86_400_000,
            "entire_interval_proven_unavailable": False,
        }
        with path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(row, separators=(",", ":")) + "\n")
            handle.flush()
            os.fsync(handle.fileno())
        fsync_dir(folder)
        return True


async def poll_symbol(
    pacer: Pacer,
    symbol: str,
    files: dict[tuple[str, str], MetricFile],
    *,
    on_page: Callable[[], Awaitable[None]] | None = None,
) -> int:
    added = 0
    for metric, (path, key, extra) in METRICS.items():
        mf = files.setdefault((metric, symbol), MetricFile(metric, symbol))
        observed = now_ms()
        recovery_start = observed - BACKFILL_DAYS * 86_400_000
        start = mf.last + 1 if mf.last else recovery_start
        if metric in {"open_interest", "taker_ratio"} and mf.last and start < recovery_start:
            if not mf.record_recovery_gap(recovery_start, observed):
                continue
            start = recovery_start
        end_all = observed - PERIOD_MS
        while start < end_all:
            # basis refuses startTime without endTime (-1102); a window of PAGE periods is one page.
            end = min(start + PAGE * PERIOD_MS - 1, end_all)
            params = {
                key: symbol,
                "period": PERIOD,
                "limit": str(PAGE),
                "startTime": str(start),
                "endTime": str(end),
            } | extra
            body = await fetch(pacer, path, params)
            if not isinstance(body, list):
                if on_page is not None:
                    await on_page()
                break  # an error or a rate-limit pause: the next pass retries from mf.last
            added += mf.append([r for r in body if isinstance(r, dict)])
            start = (
                end + 1
            )  # an empty window (no data yet, for example before a listing) is skipped
            if on_page is not None:
                await on_page()
    return added


async def poll_statistics(stop: asyncio.Event) -> None:
    pacer = Pacer()
    files: dict[tuple[str, str], MetricFile] = {}
    while not stop.is_set():
        began = time.monotonic()  # noqa: TID251 -- Archival receive/pacing/fsync metadata; never trading clock authority.
        symbols = await perpetual_symbols(pacer)
        symbols.sort(key=lambda symbol: (symbol not in {"BTCUSDT", "ETHUSDT"}, symbol))
        added = 0
        focus = tuple(symbol for symbol in ("BTCUSDT", "ETHUSDT") if symbol in symbols)
        focus_due = began + REFRESH_S

        async def refresh_focus_if_due(focus_symbols: tuple[str, ...] = focus) -> None:
            nonlocal added, focus_due
            observed = time.monotonic()  # noqa: TID251 -- Existing archival pacing clock; share one sequential statistics writer.
            if stop.is_set() or observed < focus_due:
                return
            focus_due = observed + REFRESH_S
            for focus_symbol in focus_symbols:
                if stop.is_set():
                    break
                try:
                    # No hook on focus calls: retain one writer without recursive scheduling.
                    new_rows = await poll_symbol(pacer, focus_symbol, files)
                    added += new_rows
                except (OSError, ValueError, TypeError) as exc:
                    log.warning("statistics %s: %s: %s", focus_symbol, type(exc).__name__, exc)

        for symbol in symbols:
            if stop.is_set():
                break
            try:
                await refresh_focus_if_due()
                if symbol in focus:
                    new_rows = await poll_symbol(pacer, symbol, files)
                else:
                    new_rows = await poll_symbol(pacer, symbol, files, on_page=refresh_focus_if_due)
                added += new_rows
            except (OSError, ValueError, TypeError) as exc:
                log.warning("statistics %s: %s: %s", symbol, type(exc).__name__, exc)
        log.info(
            "statistics pass: %d symbols, %d new rows, %.0f s",
            len(symbols),
            added,
            time.monotonic() - began,  # noqa: TID251 -- Archival receive/pacing/fsync metadata; never trading clock authority.
        )
        with contextlib.suppress(asyncio.TimeoutError):
            await asyncio.wait_for(
                stop.wait(),
                timeout=max(60.0, REFRESH_S - (time.monotonic() - began)),  # noqa: TID251 -- Archival receive/pacing/fsync metadata; never trading clock authority.
            )


BOOK_EVERY_S = 300.0
DEPTH_EVERY_S = 1800.0
DEPTH_LIMIT = 20


async def get_json(url: str) -> object | None:
    """One public GET on fapi or dapi (request weight, not the /futures/data limit), or the Bybit
    and OKX funding
    snapshots; None on any error."""
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})  # noqa: S310 -- Existing fixed public HTTPS source, or its offline selftest transport replacement.

    def call() -> tuple[int, object, dict[str, str]]:
        try:
            with urllib.request.urlopen(request, timeout=HTTP_TIMEOUT_S) as response:  # noqa: S310 - fixed https hosts
                return response.status, json.loads(response.read()), dict(response.headers)
        except urllib.error.HTTPError as exc:
            return exc.code, None, dict(exc.headers or {})

    status, body, headers = await asyncio.to_thread(call)
    if status in (418, 429):
        retry = float(headers.get("Retry-After") or 120)
        log.warning(
            "rate limited (%s) on %s; pausing %.0f s", status, url.split("?", maxsplit=1)[0], retry
        )
        await asyncio.sleep(retry)
        return None
    if status != 200:  # noqa: PLR2004 -- Existing protocol/sample limit; preserve literal behavior and offline oracle.
        log.warning("HTTP %s on %s", status, url)
        return None
    return body


async def wait_until(stop: asyncio.Event, deadline: float) -> None:
    with contextlib.suppress(asyncio.TimeoutError):
        await asyncio.wait_for(stop.wait(), timeout=max(0.0, deadline - time.monotonic()))  # noqa: TID251 -- Archival receive/pacing/fsync metadata; never trading clock authority.


async def poll_books(stop: asyncio.Event) -> None:
    """Best bid and ask of EVERY contract, USD-M and COIN-M, every 5 minutes (spreads; weight 5 +
    2)."""
    files = {"um": DayFiles(ROOT / "books" / "um"), "cm": DayFiles(ROOT / "books" / "cm")}
    urls = {"um": f"{FAPI}/fapi/v1/ticker/bookTicker", "cm": f"{DAPI}/dapi/v1/ticker/bookTicker"}
    while not stop.is_set():
        began = time.monotonic()  # noqa: TID251 -- Archival receive/pacing/fsync metadata; never trading clock authority.
        for venue, url in urls.items():
            try:
                body = await get_json(url)
            except (OSError, ValueError) as exc:
                log.warning("books %s: %s: %s", venue, type(exc).__name__, exc)
                continue
            if isinstance(body, list):
                received = now_ms()
                files[venue].write(
                    json.dumps({"rt": received, "rows": body}, separators=(",", ":")), received
                )
        await wait_until(stop, began + BOOK_EVERY_S)


async def poll_depth(stop: asyncio.Event) -> None:
    """A 20-level book snapshot of every TRADING USD-M contract once per 30 minutes, evenly spaced
    (weight 2 each: about 53 weight a minute for about 800 contracts, about 2% of the IP limit)."""
    files = DayFiles(ROOT / "depth" / "um")
    while not stop.is_set():
        began = time.monotonic()  # noqa: TID251 -- Archival receive/pacing/fsync metadata; never trading clock authority.
        info = await get_json(f"{FAPI}/fapi/v1/exchangeInfo")
        symbols = (
            sorted(s["symbol"] for s in info.get("symbols", []) if s.get("status") == "TRADING")
            if isinstance(info, dict)
            else []
        )
        gap = DEPTH_EVERY_S / max(len(symbols), 1)
        taken = 0
        for i, symbol in enumerate(symbols):
            if stop.is_set():
                break
            try:
                body = await get_json(f"{FAPI}/fapi/v1/depth?symbol={symbol}&limit={DEPTH_LIMIT}")
            except (OSError, ValueError) as exc:
                log.warning("depth %s: %s: %s", symbol, type(exc).__name__, exc)
                body = None
            if isinstance(body, dict):
                received = now_ms()
                row = {
                    "rt": received,
                    "s": symbol,
                    "E": body.get("E"),
                    "T": body.get("T"),
                    "b": body.get("bids"),
                    "a": body.get("asks"),
                }
                files.write(json.dumps(row, separators=(",", ":")), received)
                taken += 1
            await wait_until(stop, began + (i + 1) * gap)
        log.info(
            "depth pass: %d of %d symbols, %.0f s",
            taken,
            len(symbols),
            time.monotonic() - began,  # noqa: TID251 -- Archival receive/pacing/fsync metadata; never trading clock authority.
        )
        if not symbols:
            await wait_until(stop, began + 300.0)


IP_WATCH_EVERY_S = 300.0


async def watch_public_ip(stop: asyncio.Event) -> None:
    """How often the home public IP changes (the user's ISP gives no static IP; 2026-10-16). Every
    5 minutes
    it reads Cloudflare's trace page and writes a row ONLY when the address changes, keeping a
    short hash of
    it, never the address itself (ipwatch/<day>.jsonl: rt and h)."""
    files = DayFiles(ROOT / "ipwatch")
    last = ""
    while not stop.is_set():
        began = time.monotonic()  # noqa: TID251 -- Archival receive/pacing/fsync metadata; never trading clock authority.
        try:

            def read() -> str:
                req = urllib.request.Request(
                    "https://1.1.1.1/cdn-cgi/trace", headers={"User-Agent": USER_AGENT}
                )
                with urllib.request.urlopen(req, timeout=HTTP_TIMEOUT_S) as r:  # noqa: S310 - fixed https host
                    text = r.read().decode("ascii", "replace")
                return next(
                    (line[3:].strip() for line in text.splitlines() if line.startswith("ip=")), ""
                )

            ip = await asyncio.to_thread(read)
            if ip:
                digest = hashlib.sha256(ip.encode()).hexdigest()[:12]
                if digest != last:
                    received = now_ms()
                    files.write(
                        json.dumps({"rt": received, "h": digest}, separators=(",", ":")), received
                    )
                    if last:
                        log.info("public IP changed (hash %s)", digest)
                    last = digest
        except (OSError, ValueError) as exc:
            log.warning("ip watch: %s: %s", type(exc).__name__, exc)
        await wait_until(stop, began + IP_WATCH_EVERY_S)


# Kraken Derivatives (RC-KR3 of .cache/kr-design/PLAN.md 6.4, 2026-10-16); keyless, home line.
KRAKEN_WS = "wss://futures.kraken.com/ws/v1"
KRAKEN_API = "https://futures.kraken.com/derivatives/api/v3"
KRAKEN_SYMBOL_RE = re.compile(r"PF_[A-Z0-9]{1,30}USD")
KRAKEN_FLOOR = (  # the 13 Kraken-floor coins (PLAN 4.12 K5; BTC is XBT on Kraken)
    "PF_XBTUSD",
    "PF_ETHUSD",
    "PF_ZECUSD",
    "PF_SOLUSD",
    "PF_XRPUSD",
    "PF_NEARUSD",
    "PF_HYPEUSD",
    "PF_DOGEUSD",
    "PF_STRKUSD",
    "PF_LINKUSD",
    "PF_BNBUSD",
    "PF_TAOUSD",
    "PF_ADAUSD",
)
KRAKEN_PING_S = 30.0  # a WebSocket protocol ping (Kraken wants one at least every 60 s)
KRAKEN_STABLE_S = (
    30.0  # the reconnect backoff restarts at 1 s only after a connection that lasted this long
)
KRAKEN_SUBSCRIBE_CHUNK = (
    200  # product ids per subscribe message (207 in one message measured on 2026-10-16)
)
KRAKEN_INSTRUMENTS_EVERY_S = 3600.0
KRAKEN_RETRY_S = 60.0
KRAKEN_TICKERS_EVERY_S = 60.0
KRAKEN_STATUS_EVERY_S = 300.0
KRAKEN_DEPTH_EVERY_S = 1800.0
KRAKEN_DEPTH_LEVELS = 20
KRAKEN_MIN_GAP_S = 0.5  # the public REST budget is 2 requests a second (PLAN 4.8)
KRAKEN_PAUSE_S = 600.0  # after a Cloudflare 429, 403 or 1015, or apiLimitExceeded (PLAN 4.8)
KRAKEN_RETRY_AFTER_MAX_S = (
    3600.0  # a longer Retry-After is honoured up to an hour (never an endless pause)
)
KRAKEN_STATS_EVERY_S = 3600.0
CLOUDFLARE_1015_RE = re.compile(
    r"(?<![0-9A-Za-z])1015(?![0-9A-Za-z])"
)  # "error code: 1015", not a Ray ID


def read_body(response: BodyResponse) -> bytes:
    raw = response.read()
    headers = response.headers
    encoding = headers.get("Content-Encoding") if headers else None
    if (encoding or "").lower() == "gzip":
        raw = gzip.decompress(raw)
    return raw


def http_get_json(url: str) -> tuple[int, object, dict[str, str]]:
    """One public GET that accepts gzip: (status, parsed JSON, headers). An error status gives its
    body parsed
    when it is JSON, else as at most 2,000 characters of text (Cloudflare's 1015 page is text)."""
    request = urllib.request.Request(  # noqa: S310 -- Existing fixed public HTTPS source, or its offline selftest transport replacement.
        url, headers={"User-Agent": USER_AGENT, "Accept-Encoding": "gzip"}
    )
    try:
        with urllib.request.urlopen(request, timeout=HTTP_TIMEOUT_S) as response:  # noqa: S310 - fixed https host
            return response.status, json.loads(read_body(response)), dict(response.headers)
    except urllib.error.HTTPError as exc:
        headers = dict(exc.headers or {})
        try:
            text = read_body(exc).decode("utf-8", "replace")
        except (OSError, EOFError, zlib.error):
            text = ""
        finally:
            exc.close()
        with contextlib.suppress(ValueError):
            return exc.code, json.loads(text), headers
        return exc.code, text[:2000], headers


def retry_after_s(headers: dict[str, str]) -> float:
    value = next((v for k, v in headers.items() if k.lower() == "retry-after"), None)
    try:
        return (
            min(max(0.0, float(value)), KRAKEN_RETRY_AFTER_MAX_S) if value else 0.0
        )  # nan gives 0, inf the cap
    except ValueError:
        return 0.0  # an HTTP date: the fixed pause applies


class KrakenRest:
    """Kraken's public REST, shared by the Kraken polls: requests at least KRAKEN_MIN_GAP_S apart,
    and a 429, 403
    or Cloudflare 1015 answer, or apiLimitExceeded, stops all of them for KRAKEN_PAUSE_S (a longer
    Retry-After
    wins, up to an hour); while stopped, get() returns None at once. get() returns the answer only
    when its result is
    "success"; every other answer (the four Kraken error shapes, a timeout) is logged and gives
    None."""

    def __init__(self) -> None:
        self.paused_until = 0.0
        self.next_at = 0.0

    async def get(self, path: str) -> dict[str, Any] | None:
        now = time.monotonic()  # noqa: TID251 -- Archival receive/pacing/fsync metadata; never trading clock authority.
        if now < self.paused_until:
            return None
        slot = max(now, self.next_at)
        self.next_at = slot + KRAKEN_MIN_GAP_S
        if slot > now:
            await asyncio.sleep(slot - now)
            if time.monotonic() < self.paused_until:  # noqa: TID251 -- Archival receive/pacing/fsync metadata; never trading clock authority.
                # Another poll stopped Kraken REST while this one waited for its slot.
                return None
        try:
            status, body, headers = await asyncio.to_thread(http_get_json, KRAKEN_API + path)
        except (OSError, ValueError, EOFError, zlib.error, http.client.HTTPException) as exc:
            log.warning("kraken %s: %s: %s", path, type(exc).__name__, exc)
            return None
        error = body.get("error") if isinstance(body, dict) else None
        cloudflare_1015 = isinstance(body, str) and CLOUDFLARE_1015_RE.search(body) is not None
        if status in (403, 429) or cloudflare_1015 or error == "apiLimitExceeded":
            pause = max(KRAKEN_PAUSE_S, retry_after_s(headers))
            self.paused_until = time.monotonic() + pause  # noqa: TID251 -- Archival receive/pacing/fsync metadata; never trading clock authority.
            log.warning(
                "kraken: HTTP %s on %s (%s); all Kraken REST paused %.0f s",
                status,
                path,
                str(body)[:200],
                pause,
            )
            return None
        if status != 200 or not isinstance(body, dict) or body.get("result") != "success":  # noqa: PLR2004 -- Existing protocol/sample limit; preserve literal behavior and offline oracle.
            log.warning("kraken: HTTP %s on %s: %s", status, path, str(body)[:200])
            return None
        return body


def live_perpetuals(instruments: object) -> set[str]:
    """Every live PF_ perpetual of an /instruments answer: a PF_<X>USD name, tradeable, not
    expired."""
    if not isinstance(instruments, list):
        return set()
    return {
        i["symbol"]
        for i in instruments
        if isinstance(i, dict)
        and isinstance(i.get("symbol"), str)
        and KRAKEN_SYMBOL_RE.fullmatch(i["symbol"])
        and i.get("tradeable") is not False
        and not i.get("isExpired")
    }


def kraken_ready(message: object) -> bool:
    """The ready rule of the Kraken trade stream (PLAN 6.4 RC-KR3): a gap closes at the first
    trade or trade_snapshot
    message, not at the {"event": "info"} frame that opens every connection, nor at a subscribed
    or alert event."""
    return (
        isinstance(message, dict)
        and "event" not in message
        and message.get("feed") in ("trade", "trade_snapshot")
    )


def trade_time(trade: object) -> int | None:
    value = trade.get("time") if isinstance(trade, dict) else None
    return value if isinstance(value, int) and not isinstance(value, bool) else None


class KrakenTrades:
    """The trade feed of every live PF_ perpetual on one Kraken WebSocket. The product list comes
    from
    /instruments (poll_kraken_instruments, hourly); subscribe() sends the whole list on each new
    connection and
    then, on the open connection, the hourly diff: a subscribe for each product that appears and
    an unsubscribe for
    each that is gone. observe() logs every alert, each trade type the first time it is seen
    (U-KR-17) and, hourly,
    the count of messages, bytes and trade types (section 8 traffic). It also keeps the time of
    the last recorded
    trade of each product: every (re)subscribe re-delivers up to 100 past trades per product
    (trade_snapshot), and
    when a product's snapshot does not reach back to that time, observe() returns the gap row
    {"product", "from": its last recorded trade time, "to": the oldest trade time in the snapshot}
    (ms), which
    record_stream writes to kraken/trades-gaps. The analysis de-duplicates by trade uid."""

    def __init__(self) -> None:
        self.symbols: frozenset[str] = frozenset()
        self.changed = asyncio.Event()
        self.seen_types: set[str] = set()
        self.counts: Counter[str] = Counter()
        self.messages = 0
        self.size = 0
        self.window = time.monotonic()  # noqa: TID251 -- Archival receive/pacing/fsync metadata; never trading clock authority.
        self.last_trade: dict[str, int] = {}

    def update(self, symbols: set[str]) -> None:
        fresh = frozenset(symbols)
        added, gone = fresh - self.symbols, self.symbols - fresh
        if added or gone:
            log.info(
                "kraken: %d live PF_ perpetuals (%d new, %d gone)",
                len(fresh),
                len(added),
                len(gone),
            )
        self.symbols = fresh
        if added or gone:
            self.changed.set()  # wakes the open connection's subscribe()
            self.changed = asyncio.Event()

    async def subscribe(self, ws: Sender) -> None:
        sent: set[str] = set()
        with contextlib.suppress(AttributeError, TypeError):
            response = getattr(ws, "response")  # noqa: B009 -- Optional diagnostic attribute; absence is already suppressed.
            log.info(
                "kraken/trades: extensions %s", response.headers.get("Sec-WebSocket-Extensions")
            )
        try:
            while True:
                changed = (
                    self.changed
                )  # taken before the sends, so an update during them is not missed
                fresh = sorted(self.symbols - sent)
                for i in range(0, len(fresh), KRAKEN_SUBSCRIBE_CHUNK):
                    chunk = fresh[i : i + KRAKEN_SUBSCRIBE_CHUNK]
                    await ws.send(
                        json.dumps({"event": "subscribe", "feed": "trade", "product_ids": chunk})
                    )
                    sent.update(chunk)
                if fresh:
                    log.info(
                        "kraken/trades: subscribed %d products (%d on this connection)",
                        len(fresh),
                        len(sent),
                    )
                gone = sorted(sent - self.symbols)
                for i in range(0, len(gone), KRAKEN_SUBSCRIBE_CHUNK):
                    chunk = gone[i : i + KRAKEN_SUBSCRIBE_CHUNK]
                    await ws.send(
                        json.dumps({"event": "unsubscribe", "feed": "trade", "product_ids": chunk})
                    )
                    sent.difference_update(chunk)
                if gone:
                    log.info(
                        "kraken/trades: unsubscribed %d products (%d on this connection)",
                        len(gone),
                        len(sent),
                    )
                await changed.wait()
        except (OSError, websockets.WebSocketException) as exc:
            log.warning("kraken/trades: subscribe failed: %s: %s", type(exc).__name__, exc)

    def observe(self, message: object, size: int) -> list[dict[str, Any]] | None:
        self.messages += 1
        self.size += size
        gaps = None
        if isinstance(message, dict):
            if message.get("event") == "alert":
                log.warning("kraken/trades: alert: %s", str(message.get("message"))[:300])
            elif "event" not in message and message.get("feed") == "trade":
                self.count(message, "")
                self.seen(message.get("product_id"), [trade_time(message)])
            elif (
                "event" not in message
                and message.get("feed") == "trade_snapshot"
                and isinstance(message.get("trades"), list)
            ):
                for trade in message["trades"]:
                    self.count(trade, "snapshot:")
                gaps = self.snapshot_gap(
                    message.get("product_id"), [trade_time(t) for t in message["trades"]]
                )
        now = time.monotonic()  # noqa: TID251 -- Archival receive/pacing/fsync metadata; never trading clock authority.
        if now - self.window >= KRAKEN_STATS_EVERY_S:
            log.info(
                "kraken/trades: last %.0f min: %d messages, %.1f MB, trade types %s",
                (now - self.window) / 60,
                self.messages,
                self.size / 1e6,
                dict(sorted(self.counts.items())),
            )
            self.window, self.messages, self.size = now, 0, 0
            self.counts.clear()
        return gaps

    def snapshot_gap(self, product: object, times: list[int | None]) -> list[dict[str, Any]] | None:
        """The gap row of one product's trade_snapshot, or None: only when the product has a
        recorded trade in this
        run and the oldest trade of the snapshot is later than it (an empty snapshot gives none)."""
        known = [t for t in times if t is not None]
        last = self.last_trade.get(product) if isinstance(product, str) else None
        gaps = None
        if last is not None and known and min(known) > last:
            gaps = [{"product": product, "from": last, "to": min(known)}]
            log.info(
                "kraken/trades: %s trade_snapshot starts %d ms after its last recorded trade "
                "(a gap row)",
                product,
                min(known) - last,
            )
        self.seen(product, known)
        return gaps

    def seen(self, product: object, times: Sequence[int | None]) -> None:
        known = [t for t in times if t is not None]
        if isinstance(product, str) and known:
            self.last_trade[product] = max(known + [self.last_trade.get(product, known[0])])  # noqa: RUF005 -- Preserve existing snapshot lower-bound calculation.

    def count(self, trade: object, where: str) -> None:
        if not isinstance(trade, dict):
            return
        kind = str(trade.get("type"))
        self.counts[where + kind] += 1
        if kind not in self.seen_types:
            self.seen_types.add(kind)
            log.info(
                "kraken/trades: trade type %r first seen (%s%s)",
                kind,
                where,
                trade.get("product_id"),
            )


async def poll_kraken_instruments(
    stop: asyncio.Event, rest: KrakenRest, trades: KrakenTrades
) -> None:
    """The live PF_ list for the trade feed, from /instruments every hour (every minute until one
    read works)."""
    while not stop.is_set():
        began = time.monotonic()  # noqa: TID251 -- Archival receive/pacing/fsync metadata; never trading clock authority.
        body = await rest.get("/instruments")
        symbols = live_perpetuals(body.get("instruments")) if body is not None else set()
        if symbols:
            trades.update(symbols)
        elif body is not None:
            log.warning("kraken /instruments: no live PF_ perpetual in the answer")
        await wait_until(stop, began + (KRAKEN_INSTRUMENTS_EVERY_S if symbols else KRAKEN_RETRY_S))


async def poll_kraken_tickers(stop: asyncio.Event, rest: KrakenRest) -> None:
    """Every Kraken ticker every 60 s (mark, index, bid and ask, absolute, relative and predicted
    funding, OI,
    24 h volume ...), with "usdt" = the PF_USDTUSD index (the USDT/USD history)."""
    files = BackgroundDayFiles(ROOT / "kraken" / "tickers")
    try:
        while not stop.is_set():
            began = time.monotonic()  # noqa: TID251 -- Archival receive/pacing/fsync metadata; never trading clock authority.
            body = await rest.get("/tickers")
            rows = body.get("tickers") if body is not None else None
            if body is not None and isinstance(rows, list):
                usdt = next(
                    (
                        t.get("indexPrice")
                        for t in rows
                        if isinstance(t, dict) and t.get("symbol") == "PF_USDTUSD"
                    ),
                    None,
                )
                received = now_ms()
                row = {"rt": received, "st": body.get("serverTime"), "usdt": usdt, "rows": rows}
                files.write(json.dumps(row, separators=(",", ":")), received)
            await wait_until(stop, began + KRAKEN_TICKERS_EVERY_S)
    finally:
        files.close()


async def poll_kraken_status(stop: asyncio.Event, rest: KrakenRest) -> None:
    """/instruments/status every 5 minutes, written only when something changed: {"rt", "st",
    "full": false,
    "rows": the entries that changed or are new, "gone": the names no longer listed (when any)}.
    The first row
    of a run and of each UTC day is the full list ("full": true), so each day file stands alone."""
    files = BackgroundDayFiles(ROOT / "kraken" / "status")
    last: dict[str, dict[str, Any]] = {}
    full_day = ""
    try:
        while not stop.is_set():
            began = time.monotonic()  # noqa: TID251 -- Archival receive/pacing/fsync metadata; never trading clock authority.
            body = await rest.get("/instruments/status")
            entries = body.get("instrumentStatus") if body is not None else None
            if body is not None and isinstance(entries, list):
                state = {
                    e["tradeable"]: e
                    for e in entries
                    if isinstance(e, dict) and isinstance(e.get("tradeable"), str)
                }
                received = now_ms()
                row: dict[str, object] = {"rt": received, "st": body.get("serverTime")}
                if utc_day(received) != full_day:
                    row |= {"full": True, "rows": [state[k] for k in sorted(state)]}
                    full_day = utc_day(received)
                else:
                    changed = [state[k] for k in sorted(state) if last.get(k) != state[k]]
                    gone = sorted(set(last) - set(state))
                    row |= {"full": False, "rows": changed} | ({"gone": gone} if gone else {})
                    if not changed and not gone:
                        row = {}
                if row:
                    files.write(json.dumps(row, separators=(",", ":")), received)
                last = state
            await wait_until(stop, began + KRAKEN_STATUS_EVERY_S)
    finally:
        files.close()


def top_levels(
    levels: object,
    best_is_highest: bool,  # noqa: FBT001 -- Preserve existing positional helper callers.
    depth: int = KRAKEN_DEPTH_LEVELS,
) -> list[list[float]]:
    """The best `depth` [price, size] levels, best first. Kraken's REST book lists both sides in
    rising price
    (bids worst first), so the order is never trusted."""
    if not isinstance(levels, list):
        return []
    valid = [
        [lv[0], lv[1]]
        for lv in levels
        if isinstance(lv, list)
        and len(lv) >= 2  # noqa: PLR2004 -- Existing protocol/sample limit; preserve literal behavior and offline oracle.
        and isinstance(lv[0], (int, float))
        and not isinstance(lv[0], bool)
    ]
    return sorted(valid, key=lambda lv: lv[0], reverse=best_is_highest)[:depth]


async def poll_kraken_depth(stop: asyncio.Event, rest: KrakenRest) -> None:
    """A 20-level book (trimmed from Kraken's full depth) of each Kraken-floor coin once per 30
    minutes, evenly
    spaced: {"rt", "s", "st": Kraken's serverTime, "b": bids best first, "a": asks best first}."""
    files = BackgroundDayFiles(ROOT / "kraken" / "depth")
    gap = KRAKEN_DEPTH_EVERY_S / len(KRAKEN_FLOOR)
    try:
        while not stop.is_set():
            began = time.monotonic()  # noqa: TID251 -- Archival receive/pacing/fsync metadata; never trading clock authority.
            taken = 0
            for i, symbol in enumerate(KRAKEN_FLOOR):
                if stop.is_set():
                    break
                body = await rest.get(f"/orderbook?symbol={symbol}")
                book = body.get("orderBook") if body is not None else None
                if body is not None and isinstance(book, dict):
                    received = now_ms()
                    row = {
                        "rt": received,
                        "s": symbol,
                        "st": body.get("serverTime"),
                        "b": top_levels(book.get("bids"), True),  # noqa: FBT003 -- Keep the existing best-side positional book helper contract.
                        "a": top_levels(book.get("asks"), False),  # noqa: FBT003 -- Keep the existing best-side positional book helper contract.
                    }
                    files.write(json.dumps(row, separators=(",", ":")), received)
                    taken += 1
                await wait_until(stop, began + (i + 1) * gap)
            log.info(
                "kraken depth pass: %d of %d symbols, %.0f s",
                taken,
                len(KRAKEN_FLOOR),
                time.monotonic() - began,  # noqa: TID251 -- Archival receive/pacing/fsync metadata; never trading clock authority.
            )
    finally:
        files.close()


# Funding snapshots of the other venues (RC-KR3), for the SL-C8 and SL-C11 evidence (PLAT-16).
FUNDING_EVERY_S = 300.0  # the grid: UTC multiples of 300 s
FUNDING_SETTLE_OFFSETS_S = (
    -300,
    -120,
    30,
    120,
)  # the SL-C11 instants around each settlement time T
FUNDING_HORIZON_MS = 2 * 86_400_000  # settlement times further ahead are not scheduled yet
FUNDING_URLS = {
    "bn": f"{FAPI}/fapi/v1/premiumIndex",  # weight 10, every USD-M contract
    # Every linear contract, one page.
    "by": "https://api.bybit.com/v5/market/tickers?category=linear",
    "ok": "https://www.okx.com/api/v5/public/funding-rate?instId=ANY",  # every SWAP
}
FUNDING_T_FIELD = {
    "bn": "nextFundingTime",
    "by": "nextFundingTime",
    "ok": "fundingTime",
}  # OKX: the coming one


def funding_row(venue: str, body: object, received: int) -> dict[str, Any] | None:
    """The day-file row of a good answer ({"rt", "rows"}, Bybit adds its server "t"); None
    otherwise."""
    if venue == "bn":
        return {"rt": received, "rows": body} if isinstance(body, list) else None
    if venue == "by":
        if not isinstance(body, dict):
            return None
        result = body.get("result") if body.get("retCode") == 0 else None
        rows = result.get("list") if isinstance(result, dict) else None
        return (
            {"rt": received, "t": body.get("time"), "rows": rows}
            if isinstance(rows, list)
            else None
        )
    data = body.get("data") if isinstance(body, dict) and body.get("code") == "0" else None
    return {"rt": received, "rows": data} if isinstance(data, list) else None


def settlement_times(venue: str, rows: object, now: int) -> set[int]:
    """The distinct next settlement times T (ms) in one snapshot's rows: Binance and Bybit
    nextFundingTime, OKX
    fundingTime (its nextFundingTime is the one after). Only T in (now, now + 2 days] are kept."""
    field = FUNDING_T_FIELD[venue]
    found = set()
    for row in rows if isinstance(rows, list) else ():
        value = row.get(field) if isinstance(row, dict) else None
        if value is None or isinstance(value, bool):
            continue
        try:
            t = int(value)
        except (TypeError, ValueError):
            continue
        if now < t <= now + FUNDING_HORIZON_MS:
            found.add(t)
    return found


class FundingSchedule:
    """When to take a venue's funding snapshot: every UTC multiple of 300 s, plus T - 300, T -
    120, T + 30 and
    T + 120 s around each settlement time T learned from the previous snapshot (a free-running 300
    s timer lands
    anywhere within +-150 s of them; SL-C11 needs exactly those instants). T - 300 of an hourly T
    lies on the grid."""

    def __init__(self) -> None:
        self.extras: dict[int, set[tuple[int, int]]] = {}  # instant (ms) -> {(T, offset_s)}

    def learn(self, times: set[int], now: int) -> None:
        for t in times:
            for offset in FUNDING_SETTLE_OFFSETS_S:
                instant = t + offset * 1000
                if instant > now:
                    self.extras.setdefault(instant, set()).add((t, offset))

    def next_slot(self, now: int) -> tuple[int, list[list[int]], bool]:
        """(the next instant after now, the [T, offset_s] pairs it serves, whether it is a grid
        instant); the
        instants up to it are forgotten."""
        every = int(FUNDING_EVERY_S * 1000)
        grid = (now // every + 1) * every
        for instant in [i for i in self.extras if i <= now]:
            del self.extras[instant]
        slot = min([grid, *self.extras])
        tags = sorted([t, offset] for t, offset in self.extras.pop(slot, ()))
        return slot, tags, slot == grid


async def poll_funding(stop: asyncio.Event, venue: str) -> None:
    """One venue's funding snapshot to funding/<venue>: one at start (to learn the settlement
    times), then at each
    slot of FundingSchedule (one task per venue, so a rate-limit pause of one never delays the
    others). Rows:
    {"rt", "slot": the instant it was taken for (null for the start one), "settle": [[T,
    offset_s], ...] when the
    slot serves a settlement instant, "rows"} (Bybit adds "t")."""
    files = BackgroundDayFiles(ROOT / "funding" / venue)
    url = FUNDING_URLS[venue]
    schedule = FundingSchedule()
    slot: int | None = None
    tags: list[list[int]] = []
    try:
        while not stop.is_set():
            try:
                body = await get_json(url)
            except (OSError, ValueError, http.client.HTTPException) as exc:
                log.warning("funding %s: %s: %s", venue, type(exc).__name__, exc)
                body = None
            received = now_ms()
            row = funding_row(venue, body, received) if body is not None else None
            if row is not None:
                extra = {"slot": slot} | ({"settle": tags} if tags else {})
                row = {"rt": row["rt"]} | extra | {k: v for k, v in row.items() if k != "rt"}
                files.write(json.dumps(row, separators=(",", ":")), received)
                schedule.learn(settlement_times(venue, row["rows"], received), received)
            elif body is not None:
                log.warning("funding %s: unexpected answer %s", venue, str(body)[:200])
            now = now_ms()
            slot, tags, _ = schedule.next_slot(now)
            await wait_until(stop, time.monotonic() + (slot - now) / 1000)  # noqa: TID251 -- Archival receive/pacing/fsync metadata; never trading clock authority.
    finally:
        files.close()


def setup_logging() -> None:
    ROOT.mkdir(parents=True, exist_ok=True)
    handler = logging.handlers.RotatingFileHandler(
        ROOT / "recorder.log", maxBytes=5_000_000, backupCount=3
    )
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    logging.basicConfig(level=logging.INFO, handlers=[handler])


def take_lock(path: Path) -> TextIO | None:
    """The open lock file with an exclusive flock and this pid written in it ("<pid>\\n"); None
    when another process
    holds it. The file is opened for append, so a refused second start never truncates the
    holder's pid line (the
    stop step of restart-recorder.sh reads it); only the holder truncates it, after its flock
    succeeded."""
    if fcntl is None:
        raise OSError("the recorder lifetime lock requires Linux fcntl")
    handle = Path(path).open("a", encoding="ascii")  # noqa: SIM115 - held for the life of the process
    try:
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        handle.close()
        return None
    handle.truncate(0)
    handle.write(f"{os.getpid()}\n")
    handle.flush()
    return handle


async def main() -> None:
    setup_logging()
    lock = take_lock(ROOT / ".lock")  # held for the life of the process
    if lock is None:
        log.error("another recorder holds %s; exiting", ROOT / ".lock")
        return
    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    tasks = [
        asyncio.create_task(record_stream("um", lambda: UM_LIQUIDATIONS, stop)),
        asyncio.create_task(record_stream("cm", coinm_url, stop)),
    ]
    tasks.append(asyncio.create_task(poll_statistics(stop)))
    tasks.append(asyncio.create_task(poll_books(stop)))
    tasks.append(asyncio.create_task(poll_depth(stop)))
    tasks.append(asyncio.create_task(watch_public_ip(stop)))
    kraken_rest = KrakenRest()
    kraken = KrakenTrades()
    tasks.append(asyncio.create_task(poll_kraken_instruments(stop, kraken_rest, kraken)))
    tasks.append(
        asyncio.create_task(
            record_stream(
                "trades",
                lambda: KRAKEN_WS,
                stop,
                kraken.subscribe,
                base="kraken",
                options={"ping_interval": KRAKEN_PING_S},
                observe=kraken.observe,
                files_class=BackgroundDayFiles,
                stable_s=KRAKEN_STABLE_S,
                ready=kraken_ready,
            )
        )
    )
    tasks.append(asyncio.create_task(poll_kraken_tickers(stop, kraken_rest)))
    tasks.append(asyncio.create_task(poll_kraken_status(stop, kraken_rest)))
    tasks.append(asyncio.create_task(poll_kraken_depth(stop, kraken_rest)))
    for venue in FUNDING_URLS:
        tasks.append(asyncio.create_task(poll_funding(stop, venue)))  # noqa: PERF401 -- Keep explicit per-venue task registration and order.

    def shutdown() -> None:
        # A quiet stream would wait for its next message before seeing ``stop``: cancel instead.
        stop.set()
        for task in tasks:
            task.cancel()

    for sig in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):
        loop.add_signal_handler(sig, shutdown)
    log.info("recorder started (pid %d)", os.getpid())
    await asyncio.gather(*tasks, return_exceptions=True)
    # A day gzip still running in a worker finishes while this process holds the lock (the lock
    # file closes when
    # main returns), so a recorder started meanwhile can never gzip the same day file at the same
    # time.
    join_gzip_workers()
    GUARD.close()
    log.info("recorder stopped")


#
# -----------------------------------------------------------------------------------------------
# --selftest: offline checks of this file on built-in samples, for the router deploy's self-check
# (kr PLAN LA-KR6/7)
#
# -----------------------------------------------------------------------------------------------

WEBSOCKETS_VERSION = "17.2"
USAGE = (
    "usage: tape_recorder.py              run the recorder "
    "(one instance: flock on /data/tape/.lock)\n"
    "       tape_recorder.py --help       show this usage without starting the recorder\n"
    "       tape_recorder.py --selftest   offline self-test: no network, no lock, "
    "nothing written under /data"
)


class _SelftestDisk:
    def __init__(self, free_gb: float) -> None:
        self.free = int(free_gb * 10**9)

    def __call__(self, _path: str) -> SpaceStat:
        return SimpleNamespace(f_frsize=4096, f_blocks=10**12 // 4096, f_bavail=self.free // 4096)


class _SelftestSocket:
    """A fake Kraken connection for the record_stream check: the clock moves to each message's
    time."""

    def __init__(
        self,
        clock: list[int],
        opened: int,
        messages: list[tuple[int, dict[str, Any]]],
        closed: int,
        stop: asyncio.Event | None = None,
    ) -> None:
        self.sent: list[dict[str, Any]]
        self.clock, self.opened, self.messages, self.closed, self.stop, self.sent = (
            clock,
            opened,
            messages,
            closed,
            stop,
            [],
        )

    async def __aenter__(self) -> Self:
        self.clock[0] = self.opened
        return self

    async def __aexit__(self, *_exc: object) -> Literal[False]:
        return False

    async def send(self, text: str) -> None:
        self.sent.append(json.loads(text))

    def __aiter__(self) -> AsyncIterator[str]:
        return self._receive()

    async def _receive(self) -> AsyncIterator[str]:
        for _ in range(5):
            await asyncio.sleep(0)
        for at, message in self.messages:
            self.clock[0] = at
            yield json.dumps(message)
            for _ in range(5):
                await asyncio.sleep(0)
        self.clock[0] = self.closed
        if self.stop is not None:
            self.stop.set()


def _read_rows(folder: Path) -> list[dict[str, Any]]:
    rows = []
    for path in sorted(folder.glob("*.jsonl*")):
        if path.name.endswith(".jsonl"):
            rows += [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
        elif path.name.endswith(".jsonl.gz"):
            rows += [json.loads(line) for line in gzip.decompress(path.read_bytes()).splitlines()]
    return rows


def selftest() -> int:  # noqa: C901, PLR0915 -- Preserve one existing connection/selftest lifetime and its cleanup ordering.
    """Offline checks on built-in samples in a temporary folder. It sends no network request
    (urlopen and
    websockets.connect are replaced and every call is counted), takes no lock, writes nothing
    under /data, and
    prints one PASS or FAIL line per check, then "SELFTEST: PASS (n of n checks passed; no network
    was used)"."""
    global ROOT, GUARD  # noqa: PLW0603 -- Offline selftest restores these original module bindings in finally.
    results: list[tuple[str, bool, str]] = []
    network: list[str] = []
    saved = (
        ROOT,
        GUARD,
        urllib.request.urlopen,  # noqa: S310 -- Existing fixed public HTTPS source, or its offline selftest transport replacement.
        websockets.connect,
        log.disabled,
        now_ms,
        asyncio.sleep,
    )

    def refused_urlopen(*_args: object, **_kwargs: object) -> NoReturn:
        network.append("urlopen")
        raise OSError("selftest: no network")

    def refused_connect(*_args: object, **_kwargs: object) -> NoReturn:
        network.append("websockets.connect")
        raise OSError("selftest: no network")

    def check(name: str, fn: Callable[[], bool | tuple[bool, str]]) -> None:
        try:
            outcome = fn()
            ok, detail = (outcome, "") if isinstance(outcome, bool) else outcome
        except Exception as exc:  # noqa: BLE001 - a selftest reports every failure as FAIL, never a traceback
            ok, detail = False, f"{type(exc).__name__}: {exc}"
        results.append((name, bool(ok), detail))

    tmp = tempfile.TemporaryDirectory(prefix="tape-selftest-")
    try:
        ROOT = Path(tmp.name)
        GUARD = ReserveGuard(statvfs=_SelftestDisk(500))
        urllib.request.urlopen = refused_urlopen
        setattr(websockets, "connect", refused_connect)  # noqa: B010 -- Offline selftest replaces the connect class with a factory and restores it.
        log.disabled = True

        check(
            f"websockets is {WEBSOCKETS_VERSION} (the recorder's pin)",
            lambda: (
                getattr(websockets, "__version__", None) == WEBSOCKETS_VERSION,
                f"found {getattr(websockets, '__version__', None)}",
            ),
        )
        check(
            "the streams: Binance liquidations on /market/ws/!forceOrder@arr, Kraken on ws/v1",
            lambda: (
                UM_LIQUIDATIONS == "wss://fstream.binance.com/market/ws/!forceOrder@arr"
                and KRAKEN_WS == "wss://futures.kraken.com/ws/v1"
            ),
        )

        def gzip_check() -> bool:
            folder = ROOT / "gz"
            folder.mkdir()
            body = b"".join(b'{"rt":%d,"m":"%s"}\n' % (i, b"x" * 50) for i in range(3000))
            plain = folder / "2026-10-14.jsonl"
            plain.write_bytes(body + b'{"rt":9,"m"')
            ok = gzip_day(plain)
            return (
                ok
                and not plain.exists()
                and gzip.decompress((folder / "2026-10-14.jsonl.gz").read_bytes()) == body
            )

        check("a finished day is gzipped, read back, and the torn last line cut", gzip_check)

        def reserve_check() -> tuple[bool, str]:
            disk = _SelftestDisk(121)  # 1000 GB: pause below 120 GB, resume above 130 GB
            clock, wall = [0.0], [1_792_100_000_000]
            guard = ReserveGuard(statvfs=disk, clock=lambda: clock[0], wall=lambda: wall[0])
            global GUARD  # noqa: PLW0603 -- Offline selftest restores these original module bindings in finally.
            previous, GUARD = GUARD, guard
            try:
                files = DayFiles(ROOT / "liquidations" / "um")
                files.write('{"rt":1}', wall[0])
                disk.free = 119 * 10**9
                clock[0] += 60
                files.write('{"rt":2}', wall[0] + 1)
                disk.free = 125 * 10**9
                clock[0] += 60
                files.write('{"rt":3}', wall[0] + 2)
                disk.free = 131 * 10**9
                clock[0] += 60
                wall[0] += 180_000
                files.write('{"rt":4}', wall[0])
                files.close()
            finally:
                GUARD = previous
            rows = _read_rows(ROOT / "liquidations" / "um")
            marks = _read_rows(ROOT / "disk-reserve")
            return (
                [r["rt"] for r in rows] == [1, 4]
                and len(marks) == 1
                and marks[0]["reason"] == "disk_reserve"
                and marks[0]["dropped"] == {"liquidations/um": 2},
                f"rows {rows} marks {marks}",
            )

        check(
            "the reserve guard pauses below 10 % + 20 GB, resumes above + 30 GB, "
            "one disk_reserve row",
            reserve_check,
        )

        def age_check() -> tuple[bool, str]:
            folder = ROOT / "age"
            files = DayFiles(folder)
            for day in range(40):  # 40 days of rows: every day is kept, the finished ones gzipped
                files.write(json.dumps({"rt": day}), 1_700_000_000_000 + day * 86_400_000)
            files.close()
            names = sorted(p.name for p in folder.iterdir())
            return (
                len(names) == 40 and sum(n.endswith(".jsonl.gz") for n in names) == 39,  # noqa: PLR2004 -- Fixed offline sample.
                str(names[:3]),
            )

        check("no file is deleted by age: 40 days written, 40 days kept", age_check)
        check(
            "the Kraken ready rule: a trade or trade_snapshot closes a gap, "
            "the info frame does not",
            lambda: (
                kraken_ready({"feed": "trade"})
                and kraken_ready({"feed": "trade_snapshot"})
                and not kraken_ready({"event": "info", "version": 1})
                and not kraken_ready({"feed": "heartbeat"})
            ),
        )

        def snapshot_check() -> bool:
            kraken = KrakenTrades()
            kraken.observe({"feed": "trade", "product_id": "PF_XBTUSD", "time": 1000}, 1)
            reach = kraken.observe(
                {
                    "feed": "trade_snapshot",
                    "product_id": "PF_XBTUSD",
                    "trades": [{"time": 1500}, {"time": 1000}],
                },
                1,
            )
            short = kraken.observe(
                {
                    "feed": "trade_snapshot",
                    "product_id": "PF_XBTUSD",
                    "trades": [{"time": 2500}, {"time": 2000}],
                },
                1,
            )
            new = kraken.observe(
                {"feed": "trade_snapshot", "product_id": "PF_ETHUSD", "trades": [{"time": 9}]}, 1
            )
            return (
                reach is None
                and new is None
                and short == [{"product": "PF_XBTUSD", "from": 1500, "to": 2000}]
            )

        check(
            "a per-product gap only when its trade_snapshot does not reach back to its last trade",
            snapshot_check,
        )

        def diff_check() -> tuple[bool, str]:
            class Ws:
                sent: ClassVar[list[tuple[str, list[str]]]] = []

                async def send(self, text: str) -> None:
                    self.sent.append((json.loads(text)["event"], json.loads(text)["product_ids"]))

            async def scenario() -> list[tuple[str, list[str]]]:
                kraken = KrakenTrades()
                kraken.update({"PF_XBTUSD", "PF_OLDUSD"})
                ws = Ws()
                task = asyncio.create_task(kraken.subscribe(ws))
                for _ in range(5):
                    await asyncio.sleep(0)
                kraken.update({"PF_XBTUSD", "PF_NEWUSD"})
                for _ in range(5):
                    await asyncio.sleep(0)
                task.cancel()
                return ws.sent

            sent = asyncio.run(scenario())
            return (
                sent
                == [
                    ("subscribe", ["PF_OLDUSD", "PF_XBTUSD"]),
                    ("subscribe", ["PF_NEWUSD"]),
                    ("unsubscribe", ["PF_OLDUSD"]),
                ],
                str(sent),
            )

        check(
            "the hourly listing diff: subscribe new and unsubscribe gone products "
            "on the open socket",
            diff_check,
        )

        def stream_check() -> tuple[bool, str]:
            global now_ms  # noqa: PLW0603 -- Offline selftest restores these original module bindings in finally.
            t = 1_792_200_000_000
            clock = [t]
            info, fill = (
                {"event": "info", "version": 1},
                {"feed": "trade", "product_id": "PF_XBTUSD", "time": t, "uid": "u"},
            )

            async def scenario() -> None:
                stop = asyncio.Event()
                sockets = iter(
                    [
                        _SelftestSocket(
                            clock, t + 1000, [(t + 1100, info), (t + 1200, fill)], t + 2000
                        ),
                        _SelftestSocket(
                            clock, t + 9000, [(t + 9100, info), (t + 9200, fill)], t + 9500, stop
                        ),
                    ]
                )
                kraken = KrakenTrades()
                kraken.update({"PF_XBTUSD"})

                def connect(_url: str, **_kwargs: object) -> _SelftestSocket:
                    return next(sockets)

                setattr(websockets, "connect", connect)  # noqa: B010 -- Offline selftest replaces the connect class with a factory and restores it.

                async def no_wait(_seconds: float, *_args: object) -> None:
                    await saved[6](0)

                asyncio.__dict__["sleep"] = no_wait
                try:
                    await asyncio.wait_for(
                        record_stream(
                            "trades",
                            lambda: KRAKEN_WS,
                            stop,
                            kraken.subscribe,
                            base="kraken",
                            observe=kraken.observe,
                            files_class=BackgroundDayFiles,
                            ready=kraken_ready,
                        ),
                        20,
                    )
                finally:
                    asyncio.sleep = saved[6]
                    setattr(websockets, "connect", refused_connect)  # noqa: B010 -- Offline selftest replaces the connect class with a factory and restores it.

            now_ms = lambda: clock[0]  # noqa: E731
            try:
                asyncio.run(scenario())
            finally:
                now_ms = saved[5]
            join_gzip_workers(30)
            gaps = _read_rows(ROOT / "kraken" / "trades-gaps")
            rows = _read_rows(ROOT / "kraken" / "trades")
            return (
                gaps == [{"from": t, "to": t + 1200}, {"from": t + 2000, "to": t + 9200}]
                and len(rows) == 4,  # noqa: PLR2004 -- Existing protocol/sample limit; preserve literal behavior and offline oracle.
                f"gaps {gaps} rows {len(rows)}",
            )

        check(
            "the Kraken trade stream: every message kept, gaps close at the first trade",
            stream_check,
        )

        def schedule_check() -> tuple[bool, str]:
            settle = 1_792_224_000_000  # an 8-hour boundary
            schedule = FundingSchedule()
            now = settle - 400_000
            schedule.learn(
                settlement_times(
                    "by", [{"nextFundingTime": str(settle)}, {"nextFundingTime": ""}], now
                ),
                now,
            )
            got = []
            for _ in range(6):
                slot, tags, grid = schedule.next_slot(now)
                got.append(((slot - settle) // 1000, [o for _, o in tags], grid))
                now = slot
            want = [
                (-300, [-300], True),
                (-120, [-120], False),
                (0, [], True),
                (30, [30], False),
                (120, [120], False),
                (300, [], True),
            ]
            return got == want, str(got)

        check(
            "funding snapshots on UTC 300 s plus T - 300, T - 120, T + 30 and T + 120 s",
            schedule_check,
        )
        check(
            "settlement times: Binance and Bybit nextFundingTime, OKX fundingTime",
            lambda: (
                settlement_times("bn", [{"nextFundingTime": 5000}], 0) == {5000}
                and settlement_times("ok", [{"fundingTime": "7000", "nextFundingTime": "9000"}], 0)
                == {7000}
            ),
        )

        def rest_check() -> bool:
            calls = []

            def fake_get(url: str) -> tuple[int, object, dict[str, str]]:
                calls.append(url)
                return 429, "<html>error code: 1015</html>", {"Retry-After": "30"}

            global http_get_json  # noqa: PLW0603 -- Offline selftest restores these original module bindings in finally.
            previous = http_get_json
            http_get_json = fake_get
            try:
                rest = KrakenRest()
                first = asyncio.run(rest.get("/tickers"))
                second = asyncio.run(rest.get("/tickers"))
            finally:
                http_get_json = previous
            paused = rest.paused_until - time.monotonic()  # noqa: TID251 -- Archival receive/pacing/fsync metadata; never trading clock authority.
            return first is None and second is None and len(calls) == 1 and 590 < paused <= 600  # noqa: PLR2004 -- Existing protocol/sample limit; preserve literal behavior and offline oracle.

        check(
            "a Kraken 429 or Cloudflare 1015 stops all of the recorder's Kraken REST for 600 s",
            rest_check,
        )
        check(
            "the live PF_ perpetuals: PF_<X>USD, tradeable, not expired",
            lambda: (
                live_perpetuals(
                    [
                        {"symbol": "PF_XBTUSD"},
                        {"symbol": "PF_GONEUSD", "isExpired": True},
                        {"symbol": "PI_XBTUSD"},
                        {"symbol": "PF_HALTUSD", "tradeable": False},
                    ]
                )
                == {"PF_XBTUSD"}
            ),
        )
        check("no network request was made", lambda: (not network, f"attempted: {network}"))
    finally:
        join_gzip_workers(30)
        ROOT, GUARD, urllib.request.urlopen, saved_connect, log.disabled = saved[:5]
        setattr(websockets, "connect", saved_connect)  # noqa: B010 -- Offline selftest replaces the connect class with a factory and restores it.
        tmp.cleanup()

    for name, ok, detail in results:
        print(f"{'PASS' if ok else 'FAIL'}  {name}" + ("" if ok or not detail else f"  ({detail})"))  # noqa: T201 -- Standalone CLI usage and offline selftest result output.
    failed = sum(1 for _, ok, _ in results if not ok)
    print(  # noqa: T201 -- Standalone CLI usage and offline selftest result output.
        f"SELFTEST: {'PASS' if not failed else 'FAIL'} "
        f"({len(results) - failed} of {len(results)} checks passed;"
        " no network was used)"
    )
    return 0 if not failed else 1


def cli(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if args in (["--help"], ["-h"]):
        print(USAGE)  # noqa: T201 -- Standalone CLI usage and offline selftest result output.
        return 0
    if args == ["--selftest"]:
        return selftest()
    if args:
        print(USAGE, file=sys.stderr)  # noqa: T201 -- Standalone CLI usage and offline selftest result output.
        return 2
    asyncio.run(main())
    return 0


if __name__ == "__main__":
    sys.exit(cli())
