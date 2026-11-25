# ruff: noqa: INP001 -- Standalone router payload, deployed without a package.
"""Mirror of Bybit's, OKX's and Kraken's public market history on trader-vps, kept up to date by
itself.

The user asked for it on 2026-10-16 ("Bybit وOKX حملها وخلها تتحدث اوتوماتيك"); Kraken
Derivatives was
added the same day as the fourth exchange (.cache/kr-design/PLAN.md 6.4 RC-KR2). The data serves
ONLY to
check whether patterns found on Binance also hold on other venues (a pattern that holds on
several
venues is less likely to be luck). No account, no key, no trading: public keyless reads only,
paced far
below each venue's documented limit. Research: .cache/venues/bybit-research.md and
okx-research.md.

    python -I venues.py list  <venue>             refresh the venue's listing and write its
manifests
    python -I venues.py fetch <venue> [<venue>]   download what the manifests list (resumable,
verified)
    python -I venues.py sync                      every enabled venue: refresh, then fetch only
what is new
    python -I venues.py loop                      sync now, then throughout the day (survives a
failed pass)
    python -I venues.py --selftest                offline self-check (no network, no lock,
nothing under ROOT)

Bybit has no bulk archive of 1-minute candles, so they come from its public REST API v5
(api.bybit.com):
the symbol universe from instruments-info (live AND status=Closed, so delisted contracts are
included),
1m klines, funding history and 1h open interest of every USDT linear perpetual. They are written
as
gzip CSV files per symbol: one file per complete month, one per complete day of the current
month; on the
first sync of a new month the days are sealed into the month's file (from the daily files, REST
only for a
missing day) and the daily files go. Every file is complete when it lands (written whole, then
renamed)
and is never appended to later.

OKX publishes an official daily all-swap archive found through a JSON listing API
(/api/v5/public/market-data-history): one zip per UTC+8 day with the 1m candles of every
perpetual swap,
delisted ones included, and one with the funding rates, from 2021-09-01. The zips are kept as
published
and verified against the MD5 the CDN sends (Content-MD5, else a plain ETag). Days without a
daily funding
file (2022-01 and around) are patched with the monthly per-family funding files. Open interest
has no
archive: daily values since 2024-01-01 and hourly values from the first sync on come from the
REST
endpoint rubik/stat/contracts/open-interest-history (it keeps 1H values for about 60 days only).

Kraken (futures.kraken.com, linear perpetuals PF_<COIN>USD, quoted in USD) has no bulk archive
either:
the universe is /derivatives/api/v3/instruments, live and ?expired=true (delisted PF_ kept),
"crypto" by
a closed allow-list of 13 categories. Datasets, written like Bybit's (gzip CSV per symbol, the
same
month and day sealing): klines_1m (charts trade, every crypto PF_), mark_1m and index_1m (charts
mark and
spot, the top 40 by 24 h volume, index also for PF_USDTUSD and PF_USDCUSD), funding_1h (every
PF_; one
call answers all served rows), oi_5m (analytics, every crypto PF_, from 2023-03-07), liqvol_1m
and
liqvol_1h (analytics liquidation volume: 1m for the top 40, 1h for the rest, and every crypto
PF_ at 1m
from the first sync on). Analytics times are epoch SECONDS, funding times ISO: every file holds
epoch ms.
Live symbols are fetched first; delisted ones after them, each cut at its last funding row + 1
h, else
after its last minute with volume (Kraken keeps serving flat zero-volume candles after a
delisting).

Layout: <ROOT>/<venue>/<dataset>/<SYMBOL>/<file> (ROOT = $VENUES_ROOT, default /data/archive;
OKX's
all-swap files use the folder ALLSWAP, raw instrument snapshots go to <venue>/instruments/ALL/).
Manifests under <ROOT>/manifests/: <venue>-<dataset>.jsonl (every file to have, written
atomically before
any download) with a .summary.json (row count, sha256), and <venue>-<dataset>.done.jsonl (one
row per
verified file, appended with fsync as each file lands). <venue>.complete is written when a whole
pass over
every dataset of the venue ended without a failure. Log: <ROOT>/venues.log. One instance: an
fcntl flock on
<ROOT>/.venues.lock (the loop keeps <ROOT>/.venues-loop.lock and takes .venues.lock only while
it syncs);
both are separate from the Binance mirror's locks. Whoever takes a lock writes its pid into that
file (the
file truncated first), so a stop step can read the pids (kr-design LA-KR6). Keys or paths that
would leave
ROOT are refused.

Pacing: Bybit 3 requests/s over at most 2 kept-alive connections (documented limit 120/s; HTTP
403 means
over the limit: every Bybit request pauses 15 minutes, a third 403 in a row stops Bybit until
the next
run). OKX listing API one call per 1.5 s (limit 2.5/s), OKX REST 4/s (limit 5-10/s), OKX files
one at a
time with 0.5 s between them. Backoff with retries on 429, 5xx, timeouts and the venues'
rate-limit
codes (Bybit 10006/10018, OKX 50011/50061). Kraken 1 request/s on one kept-alive connection
($VENUES_KRAKEN_RPS; the lead raises it to 2 only after a clean first 24 h); HTTP 429 or 403,
Cloudflare's
error 1015 and apiLimitExceeded are strikes: the first pauses Kraken 10 minutes, a second in a
row stops
Kraken until the next run, and any of them writes kraken_rps_cap = 1 into
manifests/kraken-state.json,
which caps every later run at 1 request/s. Bytes are uncapped by default; a positive
$VENUES_MBIT sets one shared optional cap. Zero disables only byte pacing.
Which venues the sync and the start script handle: <ROOT>/venues.enabled. Stdlib only.

Budget and disk: each sync pass takes no new file after SYNC_BUDGET_S (20 h); the next
pass resumes the rest. The loop starts immediately, waits one hour after complete passes,
and waits at least 15 minutes after incomplete or failed passes.
The interim reserve guard (kr-design 6.4) reads statvfs of ROOT before each new data
file: below
10 % of the filesystem + 20 GB free no data file is written (one gap row {reason: disk_reserve}
in
<ROOT>/venues-gaps.jsonl, ERROR in the log once an hour) until free space is back above 10 % +
30 GB.
Below 10 % + 60 GB, with no storage governor, it logs ERROR once a day with the days left at the
measured
fill rate. Nothing is ever deleted by age.
"""

from __future__ import annotations

import base64
import calendar
import contextlib
import datetime as dt
import fcntl
import gzip
import hashlib
import http.client
import io
import json
import logging
import math
import os
import random
import re
import sys
import tempfile
import threading
import time
import urllib.parse
import zipfile
import zlib
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any, BinaryIO, Protocol, TextIO, cast

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator

ROOT = Path(os.environ.get("VENUES_ROOT", "/data/archive"))
_mbit_limit = float(os.environ.get("VENUES_MBIT", "0"))
RATE_BYTES_S = 0.0 if _mbit_limit == 0 else max(_mbit_limit, 0.1) * 1_000_000 / 8
SYNC_POLL_S = 3600.0
SYNC_RETRY_S = 900.0
BYBIT_RPS = float(
    os.environ.get("VENUES_BYBIT_RPS", "3")
)  # gentle: the user chose the slow pace (2026-10-16)
BYBIT_WORKERS = int(os.environ.get("VENUES_BYBIT_WORKERS", "2"))
OKX_RPS = float(os.environ.get("VENUES_OKX_RPS", "4"))
OKX_LIST_PER_S = 1 / 1.5
OKX_FILES_PER_S = 2.0  # one file at a time, 0.5 s between files
KRAKEN_RPS = float(
    os.environ.get("VENUES_KRAKEN_RPS", "1")
)  # kr-design RC-KR2, U-KR-12: 1/s, one connection
KRAKEN_RPS_CAP = (
    1  # kr-design KC17: after any refusal, every later run paces Kraken at most this fast
)
KRAKEN_WORKERS = 1
SYNC_BUDGET_S = 20 * 3600  # kr-design RC-KR2: a venue's sync pass takes no new file after this
RESERVE_SHARE = 0.10  # readme :169: 10 % of the disk stays free
RESERVE_PAUSE_EXTRA = 20 * 10**9  # kr-design 6.4: below 10 % + 20 GB free no data file is written
RESERVE_RESUME_EXTRA = 30 * 10**9  # ... until free space is back above 10 % + 30 GB
RESERVE_ERROR_EVERY_S = 3600.0
RESERVE_WARN_EXTRA = (
    60 * 10**9
)  # below 10 % + 60 GB with no governor: ERROR once a day, with the days left
RESERVE_WARN_EVERY_S = 86_400.0
RESERVE_RATE_MIN_S = (
    3600.0  # the fill rate is measured over at least an hour; before that the days left are unknown
)

VENUES = ("bybit", "okx", "kraken")


def enabled_venues() -> list[str]:
    """The venues the daily sync and the start script handle: <ROOT>/venues.enabled (one name per
    line
    or comma separated); OKX only when the file is missing, because Bybit's general terms forbid
    automated downloading (2026-10-16 research) until the user decides. Kraken runs only when
    the file
    names it (its terms carry the same class of risk; kr-design 6.4).
    """
    try:
        text = (ROOT / "venues.enabled").read_text(encoding="utf-8")
    except OSError:
        return ["okx"]
    names = [n.strip().lower() for n in text.replace(",", " ").split()]
    return [v for v in VENUES if v in names]


SYNC_AT_UTC = (
    16,
    0,
)  # Bybit's and Kraken's days are UTC (final at 00:00), OKX's day file appears about 23:05 UTC
USER_AGENT = "trader-vps-venues/1 (personal research; python stdlib)"
BYBIT_API = "https://api.bybit.com"
OKX_API = "https://www.okx.com"
KRAKEN_API = "https://futures.kraken.com"
API_HEADERS = {"User-Agent": USER_AGENT, "Accept": "application/json", "Accept-Encoding": "gzip"}
FILE_HEADERS = {"User-Agent": USER_AGENT}

MIN = 60_000
HOUR = 3_600_000
DAY = 86_400_000
UTC8 = 8 * HOUR

API_TRIES = 6
FILE_TRIES = 3
BAN_STRIKES = 2  # a third 403/418 in a row stops the venue's run
RECHECK_DAYS = (
    30  # OKX re-publishes old files (backfill): HEAD every kept file this often, compare ETags
)

BYBIT_EARLIEST = 1_585_094_400_000  # 2020-03-25 00:00 UTC, Bybit's first USDT perpetual minute
BYBIT_PROBE_FROM = 1_514_764_800_000  # 2018-01-01, the placeholder launchTime of old contracts
BYBIT_KEEP_STATUS = {"Trading", "Closed", "Settling", "Delivering"}
BYBIT_SYMBOL_RE = re.compile(r"[A-Z0-9]{1,40}USDT")

OKX_FIRST_DAY = dt.date(2021, 9, 1)  # first day of the all-swap archive (UTC+8)
OKX_RECENT_DAYS = 20  # sync re-lists this many recent days (late files fill themselves in)
OKX_PUBLISH_LAG_DAYS = 3  # a day younger than this without a funding file is not a gap yet
OKX_OI_1D_FROM = 1_704_067_200_000  # 2024-01-01 00:00 UTC, the oldest daily open interest OKX keeps
OKX_OI_1H_BACK_DAYS = 55  # first sync of an instrument: hourly open interest this far back
OKX_OI_1H_REACH_DAYS = 58  # OKX keeps 1440 hourly values (60 days); older hours cannot be fetched
OKX_INST_RE = re.compile(r"[A-Z0-9]{1,30}-USDT-SWAP")
OKX_FAMILY_RE = re.compile(r"([A-Z0-9]{1,30}-USDT)-SWAP(?:#OLD#\d+)?")
OKX_URL_RE = re.compile(
    "https://static\\.okx\\.com/cdn/okex/traderecords/(?:candlesticks|sw"
    "aprates)/(?:daily|monthly)/\\d{6,8}/([A-Za-z0-9._-]+)(?:\\?v=\\d{1,6"
    "})?"
)
OKX_FUNDING_MONTHLY_RE = re.compile(r"([A-Z0-9]{1,30}-USDT-SWAP)-fundingrates-(\d{4}-\d{2})\.zip")

KRAKEN_SYMBOL_RE = re.compile(r"PF_[A-Z0-9]{1,30}USD")
KRAKEN_CRYPTO = frozenset(
    {  # kr-design KC4: the closed allow-list; any other category is not crypto
        "DeFi",
        "Layer 1",
        "Layer 2",
        "Meme",
        "Community",
        "Gaming",
        "AI",
        "Web3",
        "Privacy",
        "Utility",
        "DePIN",
        "DEX",
        "Infrastructure",
    }
)
# mark, index and 1m liquidation volume from the listing on: the top 40 crypto PF_ by 24 h volume
KRAKEN_TOP = 40
KRAKEN_INDEX_EXTRA = (
    "PF_USDTUSD",
    "PF_USDCUSD",
)  # their index is the USDT/USD and USDC/USD history
KRAKEN_PAGE = 2000  # candles and analytics buckets a call
KRAKEN_OI_FROM = (
    1_678_147_200_000  # 2023-03-07 00:00 UTC: Kraken's open-interest analytics start that day
)
KRAKEN_FUNDING_FROM = (
    1_760_486_400_000  # 2025-10-15 00:00 UTC: the oldest funding row served (08:00, 2026-10-16)
)
KRAKEN_STOP_AFTER = (
    2  # a second refusal in a row (429, 403, 1015, apiLimitExceeded) stops Kraken's run
)
KRAKEN_BAN_S = 600.0  # the first refusal pauses every Kraken request this long
KRAKEN_STAGES = ("live", "delisted")  # live symbols first, delisted ones after them
KRAKEN_1015_RE = re.compile(rb"\b1015\b")  # Cloudflare's "error code: 1015" (rate limited) page
SECONDS_MAX = (
    10**11
)  # an epoch below this is in seconds (until the year 5138), at or above it in ms
ISO_RE = re.compile(r"(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2}):(\d{2})(?:\.(\d{1,9}))?Z")

PART_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._#-]{0,150}")
NUM_RE = re.compile(r"-?\d+(?:\.\d+)?(?:[eE][-+]?\d+)?")

BYBIT_FUNDING_PAGE = 200
BYBIT_KLINE_FIELDS = 7
HTTP_NOT_FOUND = 404
HTTP_OK = 200
HTTP_SERVER_ERROR = 500
HTTP_TOO_MANY_REQUESTS = 429
KEY_PARTS = 4
KRAKEN_FUNDING_CACHE = 2
MAX_TIMESTAMP_DIGITS = 15
MD5_BYTES = 16
MONTHS_PER_YEAR = 12
OHLC_FIELDS = 4
OKX_OI_FIELDS = 4
PARENT_CACHE_MAX = 100000
PROGRESS_EVERY_S = 120

log = logging.getLogger("venues")


class DataError(Exception):
    """An answer or a file that does not have the expected shape."""


class ApiError(Exception):
    """A request that failed for good (an error code, retries exhausted)."""

    def __init__(self, message: str, code: str = "") -> None:
        super().__init__(message)
        self.code = code


class NoData(Exception):  # noqa: N818 -- Keep the deployed public exception ABI.
    """The venue says the instrument no longer exists.

    Nothing can ever be fetched for it.
    """


class Blocked(Exception):  # noqa: N818 -- Keep the deployed public exception ABI.
    """The venue refuses this IP (403/418 again and again): its run stops; the next run tries
    again.
    """


class NetError(OSError):
    """A connection or protocol failure (retried)."""


class HttpStatus(Exception):  # noqa: N818 -- Keep the deployed public exception ABI.
    def __init__(self, status: int) -> None:
        super().__init__(f"HTTP {status}")
        self.status = status


# ---------------------------------------------------------------- time


class Clock:
    """Wall time, monotonic time and sleep in one place (the tests replace it)."""

    def now(self) -> float:
        return time.time()  # noqa: TID251 -- Standalone archive scheduling clock; no trading clock authority.

    def mono(self) -> float:
        return time.monotonic()  # noqa: TID251 -- Standalone archive scheduling clock; no trading clock authority.

    def sleep(self, seconds: float) -> None:
        if seconds > 0:
            time.sleep(seconds)  # noqa: TID251 -- Standalone archive scheduling clock; no trading clock authority.


CLOCK = Clock()


def now_ms() -> int:
    return int(CLOCK.now() * 1000)


def utc_now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(CLOCK.now()))


def day_start(ms: int) -> int:
    return ms - ms % DAY


def month_start(ms: int) -> int:
    t = time.gmtime(ms // 1000)
    return calendar.timegm((t.tm_year, t.tm_mon, 1, 0, 0, 0)) * 1000


def next_month(ms: int) -> int:
    t = time.gmtime(ms // 1000)
    year, month = (t.tm_year, t.tm_mon + 1) if t.tm_mon < MONTHS_PER_YEAR else (t.tm_year + 1, 1)
    return calendar.timegm((year, month, 1, 0, 0, 0)) * 1000


def ceil_to(ms: int, step: int) -> int:
    return -(-ms // step) * step


def ymd(ms: int) -> str:
    return time.strftime("%Y-%m-%d", time.gmtime(ms // 1000))


def ym(ms: int) -> str:
    return time.strftime("%Y-%m", time.gmtime(ms // 1000))


def utc8_ms(day: dt.date) -> int:
    """Epoch ms of 00:00 UTC+8 of a date (OKX's archive days and listing parameters are UTC+8)."""
    return calendar.timegm(day.timetuple()) * 1000 - UTC8


def utc8_today() -> dt.date:
    return dt.datetime.fromtimestamp(now_ms() / 1000 + UTC8 / 1000, dt.UTC).date()


def day_windows(start: int, end: int) -> Iterator[tuple[int, int, int]]:
    """(day, window start, window end) of every UTC day that [start, end) touches."""
    d = day_start(start)
    while d < end:
        yield d, max(start, d), min(end, d + DAY)
        d += DAY


# ---------------------------------------------------------------- files


def fsync_dir(folder: Path) -> None:
    fd = os.open(folder, os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def write_atomic(path: Path, data: bytes) -> None:
    """A crash leaves the old or the new file, never a torn one.

    Uses .tmp, fsync, rename and folder fsync.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    with tmp.open("wb") as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    tmp.replace(path)
    fsync_dir(path.parent)


def file_size(path: Path | None) -> int:
    try:
        return path.stat().st_size if path is not None else -1
    except OSError:
        return -1


def load_json(path: Path) -> object:
    try:
        return json.loads(path.read_bytes())
    except (OSError, ValueError):
        return None


def dump_json(obj: object) -> bytes:
    return json.dumps(obj, sort_keys=True, indent=1).encode()


def write_pid(lock_file: TextIO) -> None:
    """After the flock on lock_file is taken: the file holds this process's pid alone ("<pid>\\n"),
    so a stop
    step can read who holds it (kr-design RC-KR2, LA-KR6). The file is opened for append, so
    opening it never
    truncates a lock another process holds; only the holder truncates it, here. A failed write
    is logged and
    never stops the work (the flock, not the pid line, is what keeps one instance).
    """
    try:
        lock_file.flush()
        os.ftruncate(lock_file.fileno(), 0)
        lock_file.write(f"{os.getpid()}\n")
        lock_file.flush()
    except OSError as exc:
        log.warning("pid not written into %s: %s", getattr(lock_file, "name", "the lock file"), exc)


class StatVFS(Protocol):
    @property
    def f_frsize(self) -> int: ...

    @property
    def f_blocks(self) -> int: ...

    @property
    def f_bavail(self) -> int: ...


class ReserveGuard:
    """The interim reserve guard (kr-design 6.4 head, readme :169), until the storage governor
    lands: ok() is
    asked before each new data file. Free space is what an unprivileged writer may use (f_bavail
    x f_frsize)
    of the filesystem holding ROOT (f_blocks x f_frsize). Below RESERVE_SHARE of it +
    RESERVE_PAUSE_EXTRA,
    ok() is False: no data file is written, one gap row {reason: disk_reserve} goes to
    <ROOT>/venues-gaps.jsonl
    and an ERROR to the log, again once an hour while it lasts. Above RESERVE_SHARE +
    RESERVE_RESUME_EXTRA it
    resumes by itself. Between the reserve + 30 GB and + 60 GB (in fact whenever it is not
    paused and below
    RESERVE_SHARE + RESERVE_WARN_EXTRA), with no storage governor, it logs ERROR once a day:
    "the storage governor
    is not built; raw recording pauses in about N days", N from the fill rate measured since its
    first reading
    (unknown before an hour has passed), as tape_recorder.py and xv_tops.py do. It never deletes
    anything.
    A statvfs that fails does not stop the archive (WARNING).
    """

    def __init__(self, statvfs: Callable[[Path], StatVFS] | None = None) -> None:
        self.statvfs = statvfs  # None: os.statvfs
        self.paused = False
        self.since = 0
        self.last_note: float | None = None
        self.warned: float | None = None
        self.first: tuple[float, int] | None = (
            None  # (mono, free) of the first reading: the fill rate's base
        )
        self.lock = threading.Lock()

    def ok(self) -> bool:  # noqa: C901, PLR0912 -- Keep the original atomic archive/recovery boundary.
        try:
            st = (self.statvfs or os.statvfs)(ROOT)
            total, free = st.f_blocks * st.f_frsize, st.f_bavail * st.f_frsize
        except (OSError, AttributeError, TypeError) as exc:
            with self.lock:
                note = (
                    self.last_note is None or CLOCK.mono() - self.last_note >= RESERVE_ERROR_EVERY_S
                )
                if note:
                    self.last_note = CLOCK.mono()
            if note:
                log.warning(
                    "reserve guard: free space of %s unknown (%s); writing goes on", ROOT, exc
                )
            return True
        pause_below = total * RESERVE_SHARE + RESERVE_PAUSE_EXTRA
        resume_above = total * RESERVE_SHARE + RESERVE_RESUME_EXTRA
        started = noted = resumed = False
        days = None
        with self.lock:
            now = CLOCK.mono()
            if self.first is None:
                self.first = (now, free)
            fine = not self.paused and free >= pause_below
            if fine:
                if free < total * RESERVE_SHARE + RESERVE_WARN_EXTRA and (
                    self.warned is None or now - self.warned >= RESERVE_WARN_EVERY_S
                ):
                    self.warned = now
                    first_at, first_free = self.first
                    rate = (
                        (first_free - free) / (now - first_at)
                        if now - first_at >= RESERVE_RATE_MIN_S
                        else 0.0
                    )
                    days = (
                        f"{(free - pause_below) / rate / 86_400:.1f}"
                        if rate > 0
                        else "an unknown number of"
                    )
            elif not self.paused:
                self.paused, self.since, self.last_note = True, now_ms(), now
                started = True
            elif free > resume_above:
                self.paused, resumed = False, True
            elif now - cast("float", self.last_note) >= RESERVE_ERROR_EVERY_S:
                self.last_note, noted = now, True
            since = self.since
        if days is not None:
            log.error(
                (
                    "disk reserve: %.1f GB free, below the 10 %% reserve + %.0f GB; th"
                    "e storage governor is not built; raw recording pauses in about %s"
                    " days"
                ),
                free / 1e9,
                RESERVE_WARN_EXTRA / 1e9,
                days,
            )
        if fine:
            return True
        gb = f"{free / 1e9:.1f} GB free of {total / 1e9:.1f} GB"
        if resumed:
            log.info(
                (
                    "reserve guard: %s, above 10 %% + 30 GB again; data files are writ"
                    "ten again (paused since %s)"
                ),
                gb,
                ymd(since),
            )
            return True
        if started or noted:
            log.error(
                (
                    "reserve guard (disk_reserve): %s is below 10 %% + 20 GB (%.1f GB)"
                    "; no data file is written until it is above %.1f GB"
                ),
                gb,
                pause_below / 1e9,
                resume_above / 1e9,
            )
        if started:
            row = {
                "reason": "disk_reserve",
                "from": since,
                "to": None,
                "free_bytes": free,
                "fs_bytes": total,
                "pause_below": int(pause_below),
                "resume_above": int(resume_above),
                "at": utc_now(),
            }
            try:
                with (ROOT / "venues-gaps.jsonl").open("ab") as f:
                    f.write(
                        (json.dumps(row, sort_keys=True, separators=(",", ":")) + "\n").encode()
                    )
                    f.flush()
                    os.fsync(f.fileno())
            except OSError as exc:
                log.error("reserve guard: gap row not written: %s", exc)  # noqa: TRY400 -- Preserve the deployed single-line error log contract.
        return False


RESERVE = ReserveGuard()


_PARENTS_OK: dict[Path, bool] = {}


def safe_path(key: object, quiet: bool = False) -> Path | None:  # noqa: FBT001, FBT002 -- Preserve the deployed positional flag ABI.
    """The local path of a key <venue>/<dataset>/<SYMBOL>/<file>; None (with a warning) for a key
    of
    another shape or one whose path would resolve outside ROOT.
    """
    parts = key.split("/") if isinstance(key, str) else []
    if (
        len(parts) != KEY_PARTS
        or parts[0] not in VENUES
        or not all(PART_RE.fullmatch(p) and ".." not in p for p in parts)
    ):
        if not quiet:
            log.warning(
                "refused key %r: not <venue>/<dataset>/<SYMBOL>/<file> with plain names", key
            )
        return None
    dest = ROOT.joinpath(*parts)
    ok = _PARENTS_OK.get(dest.parent)
    if ok is None:
        ok = dest.parent.resolve().is_relative_to(ROOT.resolve())
        if ok and len(_PARENTS_OK) < PARENT_CACHE_MAX and dest.parent.is_dir():
            _PARENTS_OK[dest.parent] = ok
    if not ok or dest.is_symlink():
        if not quiet:
            log.warning("refused key %r: its path would leave %s", key, ROOT)
        return None
    return dest


def mfile(venue: str, name: str, suffix: str) -> Path:
    """manifests/<venue>-<name><suffix>."""
    return ROOT / "manifests" / f"{venue}-{name}{suffix}"


def complete_mark(venue: str) -> Path:
    return ROOT / "manifests" / f"{venue}.complete"


def rows_bytes(rows: list[dict[str, Any]]) -> bytes:
    return "".join(
        json.dumps(r, sort_keys=True, separators=(",", ":")) + "\n" for r in rows
    ).encode()


def write_manifest(
    venue: str, dataset: str, rows: list[dict[str, Any]], extra: dict[str, Any] | None = None
) -> None:
    """The manifest (every file the dataset should have) and its summary, each written atomically.
    A
    crash between the two leaves a summary that does not match: the manifest is then built
    again.
    """
    data = rows_bytes(rows)
    write_atomic(mfile(venue, dataset, ".jsonl"), data)
    summary = {
        "venue": venue,
        "dataset": dataset,
        "rows": len(rows),
        "sha256": hashlib.sha256(data).hexdigest(),
        "built_at": utc_now(),
    }
    summary |= extra or {}
    write_atomic(mfile(venue, dataset, ".summary.json"), dump_json(summary))


def read_manifest(venue: str, dataset: str) -> list[dict[str, Any]] | None:
    """The manifest's rows, or None (logged) when it is missing or does not match its summary."""
    path = mfile(venue, dataset, ".jsonl")
    try:
        data = path.read_bytes()
    except FileNotFoundError:
        return None
    summary = load_json(mfile(venue, dataset, ".summary.json"))
    try:
        rows = [json.loads(line) for line in data.splitlines()]
    except ValueError:
        rows = None
    if (
        not isinstance(summary, dict)
        or rows is None
        or summary.get("rows") != len(rows)
        or summary.get("sha256") != hashlib.sha256(data).hexdigest()
        or not all(isinstance(r, dict) and "key" in r for r in rows)
    ):
        log.warning("%s does not match its summary; building it again", path.name)
        return None
    return rows


class Ledger:
    """manifests/<venue>-<dataset>.done.jsonl: one row per verified file, appended with fsync as
    each
    file lands (the last row of a key wins). A torn last line (a crash while appending) is cut
    off on
    load; compact() keeps only the rows whose file still exists.
    """

    def __init__(self, venue: str, dataset: str) -> None:
        self.path = mfile(venue, dataset, ".done.jsonl")
        self.rows: dict[str, dict[str, Any]] = {}
        self.lock = threading.Lock()
        self.fh: BinaryIO | None = None
        try:
            data = self.path.read_bytes()
        except FileNotFoundError:
            data = b""
        if data and not data.endswith(b"\n"):
            data = data[: data.rfind(b"\n") + 1]
            write_atomic(self.path, data)
            log.warning("%s: torn last line cut off", self.path.name)
        for line in data.splitlines():
            try:
                rec = json.loads(line)
            except ValueError:
                log.warning("%s: unreadable row skipped", self.path.name)
                continue
            if isinstance(rec, dict) and isinstance(rec.get("key"), str):
                self.rows[rec["key"]] = rec

    def get(self, key: object) -> dict[str, Any] | None:
        return self.rows.get(cast("str", key))

    def add(self, rec: dict[str, Any]) -> None:
        line = (json.dumps(rec, sort_keys=True, separators=(",", ":")) + "\n").encode()
        with self.lock:
            if self.fh is None:
                self.path.parent.mkdir(parents=True, exist_ok=True)
                self.fh = self.path.open("ab")  # Kept open for the pass.
            self.fh.write(line)
            self.fh.flush()
            os.fsync(self.fh.fileno())
            self.rows[rec["key"]] = rec

    def compact(self) -> None:
        with self.lock:
            self._close()
            keep = {k: r for k, r in self.rows.items() if file_size(safe_path(k, quiet=True)) >= 0}
            if keep.keys() != self.rows.keys() or self.path.exists():
                write_atomic(self.path, rows_bytes(list(keep.values())))
            self.rows = keep

    def _close(self) -> None:
        if self.fh is not None:
            self.fh.close()
            self.fh = None

    def close(self) -> None:
        with self.lock:
            self._close()


# ---------------------------------------------------------------- network


_LOCAL = threading.local()


def transport(  # noqa: C901, PLR0912 -- Keep the original atomic archive/recovery boundary.
    method: str,
    url: str,
    headers: dict[str, Any],
    timeout: float,
    sink: Callable[[bytes], None] | None = None,
) -> tuple[int, dict[str, Any], bytes]:
    """One HTTPS request on this thread's kept-alive connection to the host: (status, lower-case
    headers, body). With sink, a 200 body is handed to sink(chunk) piece by piece instead (body
    b"").
    A kept connection that the server closed meanwhile is opened again once.
    """
    parts = urllib.parse.urlsplit(url)
    if parts.scheme != "https" or not parts.hostname:
        raise ValueError(f"not an https url: {url!r}")
    conns = getattr(_LOCAL, "conns", None)
    if conns is None:
        conns = _LOCAL.conns = {}
    target = (parts.path or "/") + (f"?{parts.query}" if parts.query else "")
    for fresh in (False, True):
        conn = conns.get(parts.netloc)
        reused = conn is not None and not fresh
        if conn is None or fresh:
            if conn is not None:
                conn.close()
            conn = conns[parts.netloc] = http.client.HTTPSConnection(parts.netloc, timeout=timeout)
        if conn.sock is not None:
            conn.sock.settimeout(timeout)
        try:
            conn.request(method, target, headers=headers)
            resp = conn.getresponse()
            got = {k.lower(): v for k, v in resp.getheaders()}
            body = b""
            if method == "HEAD":
                resp.read()
            elif sink is not None and resp.status == HTTP_OK:
                while chunk := resp.read(256 * 1024):
                    sink(chunk)
            else:
                body = resp.read()
            if resp.will_close:
                conn.close()
                conns.pop(parts.netloc, None)
            return resp.status, got, body  # noqa: TRY300 -- Preserve the original retry/exception scope.
        except (OSError, http.client.HTTPException) as exc:
            conn.close()
            conns.pop(parts.netloc, None)
            if reused and isinstance(
                exc, (http.client.RemoteDisconnected, ConnectionResetError, BrokenPipeError)
            ):
                continue
            raise NetError(f"{type(exc).__name__}: {exc}") from None
    raise NetError(f"connection lost twice: {url}")


class Bucket:
    """An optional shared byte cap; zero permits every chunk without byte-pacing sleeps.
    Positive limits retain the original debt-based pacing for any chunk size.
    """

    def __init__(self, rate: float) -> None:
        self.rate = 0.0 if rate == 0 else max(rate, 1.0)
        self.tokens = self.rate
        self.t: float | None = None
        self.lock = threading.Lock()

    def take(self, n: int) -> None:
        if self.rate == 0:
            return
        with self.lock:
            now = CLOCK.mono()
            if self.t is not None:
                self.tokens = min(self.rate, self.tokens + (now - self.t) * self.rate)
            self.t = now
            self.tokens -= n
            wait = -self.tokens / self.rate if self.tokens < 0 else 0.0
        if wait > 0:
            CLOCK.sleep(wait)


class Pacer:
    """Requests to one host family spaced at least 1/per_second apart, across threads. ban() pauses
    them
    all; a ban while one is in force counts once; the stop_after-th ban in a row (default: more
    than
    BAN_STRIKES) blocks the venue.
    """

    def __init__(self, name: str, per_second: float, stop_after: int = BAN_STRIKES + 1) -> None:
        self.name = name
        self.gap = 1.0 / per_second
        self.next = 0.0
        self.pause_until = 0.0
        self.strikes = 0
        self.stop_after = stop_after
        self.blocked = False
        self.lock = threading.Lock()

    def wait(self) -> None:
        with self.lock:
            if self.blocked:
                raise Blocked(f"{self.name}: refused {self.strikes} times in a row")
            now = CLOCK.mono()
            at = max(now, self.next, self.pause_until)
            self.next = at + self.gap
        if at > now:
            CLOCK.sleep(at - now)

    def ban(self, seconds: float) -> None:
        with self.lock:
            now = CLOCK.mono()
            if now < self.pause_until:
                return
            self.strikes += 1
            if self.strikes >= self.stop_after:
                self.blocked = True
                return
            self.pause_until = now + seconds

    def good(self) -> None:
        self.strikes = 0


@dataclass
class Api:
    venue: str
    base: str
    pacer: Pacer
    code_field: str
    msg_field: str
    rate_codes: frozenset[str]
    ban_s: float
    backoff_s: float


def kraken_state() -> dict[str, Any]:
    """The Kraken archive's own state, manifests/kraken-state.json ({} when missing or unreadable):
    liq1m_from
    (the day of the first plan) and, after a refusal, kraken_rps_cap.
    """
    state = load_json(mfile("kraken", "state", ".json"))
    return state if isinstance(state, dict) else {}


def kraken_rate() -> float:
    """Kraken's pace for this run: $VENUES_KRAKEN_RPS, at most the kraken_rps_cap a refusal left in
    the state.
    """
    cap = kraken_state().get("kraken_rps_cap")
    if isinstance(cap, (int, float)) and not isinstance(cap, bool) and cap > 0 and cap < KRAKEN_RPS:
        log.info(
            (
                "kraken: %g requests/s capped at %g (kraken_rps_cap in kraken-stat"
                "e.json, left by a refusal)"
            ),
            KRAKEN_RPS,
            cap,
        )
        return float(cap)
    return KRAKEN_RPS


class Ctx:
    """What one run shares: the byte cap, the pacers, the request counters and each venue's sync
    deadline.
    """

    def __init__(self) -> None:
        self.bucket = Bucket(RATE_BYTES_S)
        self.bybit = Api(
            "bybit",
            BYBIT_API,
            Pacer("bybit", BYBIT_RPS),
            "retCode",
            "retMsg",
            frozenset({"10006", "10018"}),
            900.0,
            2.0,
        )
        self.okx_list = Api(
            "okx",
            OKX_API,
            Pacer("okx-listing", OKX_LIST_PER_S),
            "code",
            "msg",
            frozenset({"50011", "50061"}),
            300.0,
            10.0,
        )
        self.okx_rest = Api(
            "okx",
            OKX_API,
            Pacer("okx-rest", OKX_RPS),
            "code",
            "msg",
            frozenset({"50011", "50061"}),
            300.0,
            10.0,
        )
        self.okx_files = Pacer("okx-files", OKX_FILES_PER_S)
        self.kraken = Api(
            "kraken",
            KRAKEN_API,
            Pacer("kraken", kraken_rate(), KRAKEN_STOP_AFTER),
            "result",
            "error",
            frozenset({"apiLimitExceeded"}),
            KRAKEN_BAN_S,
            2.0,
        )
        self.kraken_funding: dict[
            str, dict[int, str] | NoData
        ] = {}  # symbol -> its funding rows (or NoData), the last two asked
        self.kraken_capped = False  # kraken_rps_cap written (or found) in this run
        self.deadlines: dict[
            str, float
        ] = {}  # venue -> CLOCK.mono() after which its sync takes no new file
        self.budget_noted: set[str] = set()
        self.lock = threading.Lock()
        self.requests: dict[str, int] = {}
        self.bytes: dict[str, int] = {}

    def count(self, venue: str, nbytes: int = 0, request: bool = True) -> None:  # noqa: FBT001, FBT002 -- Preserve the deployed positional flag ABI.
        with self.lock:
            self.requests[venue] = self.requests.get(venue, 0) + int(request)
            self.bytes[venue] = self.bytes.get(venue, 0) + nbytes


def over_budget(ctx: Ctx, venue: str) -> bool:
    """True when the venue's sync pass has used up SYNC_BUDGET_S: it takes no new file (logged once
    a run).
    """
    deadline = ctx.deadlines.get(venue)
    if deadline is None or CLOCK.mono() < deadline:
        return False
    with ctx.lock:
        first = venue not in ctx.budget_noted
        ctx.budget_noted.add(venue)
    if first:
        log.warning(
            (
                "%s sync: SYNC_BUDGET_S (%.0f h) used up; no new file is taken, th"
                "e next sync takes the rest"
            ),
            venue,
            SYNC_BUDGET_S / 3600,
        )
    return True


def backoff(attempt: int, base: float) -> None:
    CLOCK.sleep(min(600.0, base * 2**attempt) * random.uniform(1.0, 1.25))  # noqa: S311 -- Nonsecurity retry jitter; no secret or identifier.


def api_get(ctx: Ctx, api: Api, path: str, params: dict[str, Any]) -> dict[str, Any]:
    """GET a public JSON endpoint: paced, retried with backoff on timeouts, 429, 5xx and rate-limit
    codes;
    403/418 pause every request of the venue (Blocked after BAN_STRIKES). Raises ApiError when
    the venue
    answers with an error code (not retried) or every try failed.
    """
    url = f"{api.base}{path}?{urllib.parse.urlencode(params)}"
    problem = ""
    for attempt in range(API_TRIES):
        api.pacer.wait()
        try:
            status, headers, body = transport("GET", url, API_HEADERS, 30.0)
        except NetError as exc:
            ctx.count(api.venue)
            problem = str(exc)
            backoff(attempt, 2.0)
            continue
        ctx.count(api.venue, len(body))
        ctx.bucket.take(len(body))
        if status in (403, 418):
            problem = f"HTTP {status}"
            log.warning(
                "%s: HTTP %d (over the limit or this IP refused); %s requests pause %.0f min",
                api.venue,
                status,
                api.pacer.name,
                api.ban_s / 60,
            )
            api.pacer.ban(api.ban_s)
            continue
        if status == HTTP_TOO_MANY_REQUESTS or status >= HTTP_SERVER_ERROR:
            problem = f"HTTP {status}"
            backoff(attempt, api.backoff_s)
            continue
        if status != HTTP_OK:
            raise ApiError(f"HTTP {status} for {url}", str(status))
        try:
            if headers.get("content-encoding", "").lower() == "gzip":
                body = gzip.decompress(body)
            data = json.loads(body)
        except (OSError, EOFError, ValueError, zlib.error) as exc:
            problem = f"unreadable answer ({exc})"
            backoff(attempt, 2.0)
            continue
        if not isinstance(data, dict):
            problem = "answer is not an object"
            backoff(attempt, 2.0)
            continue
        code = str(data.get(api.code_field))
        if code in api.rate_codes:
            problem = f"code {code}"
            backoff(attempt, api.backoff_s)
            continue
        if code != "0":
            raise ApiError(f"{api.venue} code {code} ({data.get(api.msg_field)}) for {url}", code)
        api.pacer.good()
        return data
    raise ApiError(f"gave up after {API_TRIES} tries ({problem}): {url}", "retries")


def num(value: object) -> str:
    text = str(value)
    if not NUM_RE.fullmatch(text):
        raise DataError(f"not a number: {text[:40]!r}")
    return text


def stamp_of(value: object) -> int:
    text = str(value)
    if not text.isascii() or not text.isdigit() or len(text) > MAX_TIMESTAMP_DIGITS:
        raise DataError(f"not a timestamp: {text[:40]!r}")
    return int(text)


def lines_of(found: dict[int, str]) -> list[str]:
    return [found[ts] for ts in sorted(found)]


# ---------------------------------------------------------------- REST datasets (windowed files)


@dataclass(frozen=True)
class RestDs:
    venue: str
    name: str  # dataset folder
    tag: str  # file name part
    header: str
    daily_units: bool  # the current month as daily files (else only complete months)
    fetch: Callable[[Ctx, str, int, int], list[str]]  # ascending CSV lines inside [start,end)
    api: str  # Ctx attribute of the API it uses
    reach_days: int = 0  # the venue keeps only this many days (0: everything)


def unit_key(ds: RestDs, symbol: str, ms: int, monthly: bool) -> str:  # noqa: FBT001 -- Preserve the deployed positional flag ABI.
    return (
        f"{ds.venue}/{ds.name}/{symbol}/{symbol}-{ds.tag}-{ym(ms) if monthly else ymd(ms)}.csv.gz"
    )


def plan_units(ds: RestDs, symbol: str, first: int, end: int, today: int) -> list[dict[str, Any]]:
    """The files of one symbol: a file per complete month of [first, end), and (when the dataset
    keeps
    them) a file per day of the current month. end is at most today 00:00 UTC (complete days
    only).
    """
    units = []
    end = min(end, today)
    current = month_start(today)
    m = month_start(first)
    while m < end:
        m_end = next_month(m)
        s, e = max(first, m), min(end, m_end)
        if s < e:
            if m_end <= current:
                units.append(
                    {
                        "key": unit_key(ds, symbol, m, monthly=True),
                        "symbol": symbol,
                        "start": s,
                        "end": e,
                        "kind": "m",
                    }
                )
            elif ds.daily_units:
                units += [
                    {
                        "key": unit_key(ds, symbol, d, monthly=False),
                        "symbol": symbol,
                        "start": ws,
                        "end": we,
                        "kind": "d",
                    }
                    for d, ws, we in day_windows(s, e)
                ]
        m = m_end
    return units


def read_unit(path: Path, header: str, start: int, end: int) -> list[str]:
    """Every data line of a unit file, checked: the gzip stream, the header, the column count and
    the
    timestamps (strictly increasing, inside [start, end)); this covers the parse check of the
    first and
    the last line.
    """
    ncol = header.count(",") + 1
    try:
        with gzip.open(path, "rb") as f:
            text = f.read().decode("ascii")
    except (OSError, EOFError, UnicodeDecodeError, zlib.error) as exc:
        raise DataError(f"{path.name}: {type(exc).__name__}: {exc}") from None
    if not text.endswith("\n"):
        raise DataError(f"{path.name}: torn last line")
    lines = text[:-1].split("\n")
    if lines[0] != header:
        raise DataError(f"{path.name}: header {lines[0][:80]!r}")
    prev = start - 1
    for line in lines[1:]:
        cells = line.split(",")
        if len(cells) != ncol or not cells[0].isdigit():
            raise DataError(f"{path.name}: bad line {line[:80]!r}")
        ts = int(cells[0])
        if ts <= prev or ts >= end:
            raise DataError(f"{path.name}: timestamp {ts} out of order or outside [{start}, {end})")
        prev = ts
    return lines[1:]


def write_unit(
    ds: RestDs, ledger: Ledger, row: dict[str, Any], dest: Path, lines: list[str], note: str = ""
) -> None:
    """Write a unit file atomically.

    Read it back through the parse check, then record it.
    """
    data = gzip.compress(
        (ds.header + "\n" + "".join(line + "\n" for line in lines)).encode("ascii"), 6, mtime=0
    )
    write_atomic(dest, data)
    back = read_unit(dest, ds.header, row["start"], row["end"])
    if len(back) != len(lines):
        raise DataError(f"{dest.name}: read back {len(back)} rows, wrote {len(lines)}")
    record_unit(ledger, row, data, lines, note)


def record_unit(
    ledger: Ledger, row: dict[str, Any], data: bytes, lines: list[str], note: str = ""
) -> None:
    rec = {
        "key": row["key"],
        "start": row["start"],
        "end": row["end"],
        "rows": len(lines),
        "bytes": len(data),
        "first": int(lines[0].split(",", 1)[0]) if lines else None,
        "last": int(lines[-1].split(",", 1)[0]) if lines else None,
        "sha256": hashlib.sha256(data).hexdigest(),
        "at": utc_now(),
    }
    if note:
        rec["note"] = note
    ledger.add(rec)


def drop_dailies(ds: RestDs, row: dict[str, Any]) -> int:
    """After a month's file landed: delete that month's daily files of the symbol."""
    dest = safe_path(row["key"], quiet=True)
    if dest is None or not ds.daily_units or not dest.parent.is_dir():
        return 0
    stem = dest.name.removesuffix(".csv.gz")
    gone = 0
    for path in dest.parent.glob(f"{stem}-[0-3][0-9].csv.gz"):
        path.unlink(missing_ok=True)
        gone += 1
    return gone


def month_lines(ctx: Ctx, ds: RestDs, ledger: Ledger, row: dict[str, Any]) -> tuple[list[str], int]:
    """The lines of a month: from the verified daily files of that month where they exist, from
    REST for
    the other days; the whole month from REST in one walk when no daily file exists. Returns the
    lines and
    the number of daily files used.
    """
    days = list(day_windows(row["start"], row["end"])) if ds.daily_units else []
    held: dict[int, list[str]] = {}
    for d, s, e in days:
        key = unit_key(ds, row["symbol"], d, monthly=False)
        rec, path = ledger.get(key), safe_path(key, quiet=True)
        if (
            rec
            and rec.get("start") == s
            and rec.get("end") == e
            and file_size(path) == rec.get("bytes")
        ):
            with contextlib.suppress(DataError):
                held[d] = read_unit(cast("Path", path), ds.header, s, e)
    if not held:
        return ds.fetch(ctx, row["symbol"], row["start"], row["end"]), 0
    lines: list[str] = []
    for d, s, e in days:
        lines += held[d] if d in held else ds.fetch(ctx, row["symbol"], s, e)
    return lines, len(held)


def rest_unit(ctx: Ctx, ds: RestDs, ledger: Ledger, row: dict[str, Any]) -> str:  # noqa: C901, PLR0911, PLR0912 -- Keep the original atomic archive/recovery boundary. Keep original per-outcome early returns before external effects.
    """One unit file: "skip" (recorded, same window, same size), "adopted" (on disk but not
    recorded,
    e.g. after a crash, and it passes the parse check), "ok", "sealed" (a month built from its
    daily
    files), "nodata" (the venue says the instrument does not exist), "unreachable" (older than
    the venue
    keeps), "blocked", "budget" (the sync's SYNC_BUDGET_S is used up), "disk_reserve" (the
    reserve guard),
    "invalid" or "failed".
    """
    key, start, end = row.get("key"), row.get("start"), row.get("end")
    dest = safe_path(key)
    if dest is None or not isinstance(start, int) or not isinstance(end, int) or start >= end:
        return "invalid"
    rec = ledger.get(key)
    if (
        rec
        and rec.get("start") == start
        and rec.get("end") == end
        and file_size(dest) == rec.get("bytes")
    ):
        return "skip"
    api: Api = getattr(ctx, ds.api)
    if api.pacer.blocked:
        return "blocked"
    if rec is None and file_size(dest) >= 0:  # landed but never recorded (a crash between the two)
        try:
            lines = read_unit(dest, ds.header, start, end)
            data = dest.read_bytes()
        except (DataError, OSError) as exc:
            log.info("%s: not adopted (%s); fetching it again", key, exc)
        else:
            record_unit(ledger, row, data, lines, "adopted")
            if row.get("kind") == "m":
                drop_dailies(ds, row)
            return "adopted"
    if ds.reach_days and start < now_ms() - ds.reach_days * DAY:
        return "unreachable"
    if over_budget(ctx, ds.venue):
        return "budget"
    if not RESERVE.ok():
        return "disk_reserve"
    try:
        if row.get("kind") == "m":
            lines, used = month_lines(ctx, ds, ledger, row)
        else:
            lines, used = ds.fetch(ctx, row["symbol"], start, end), 0
        write_unit(ds, ledger, row, dest, lines)
    except Blocked:
        return "blocked"
    except NoData as exc:
        write_unit(ds, ledger, row, dest, [], note=f"nodata: {exc}")
        return "nodata"
    except (ApiError, DataError, OSError) as exc:
        log.warning("%s: %s: %s", key, type(exc).__name__, exc)
        return "failed"
    if row.get("kind") == "m":
        gone = drop_dailies(ds, row)
        if used:
            log.info("%s: sealed from %d daily files (%d deleted)", key, used, gone)
            return "sealed"
    return "ok"


GOOD = {"skip", "ok", "adopted", "sealed", "nodata", "unreachable"}
DAILY_UNIT_RE = re.compile(r"(.+-\d{4}-\d{2})-\d{2}\.csv\.gz")


def drop_sealed_dailies(ledger: Ledger) -> int:
    """Daily files whose month's file is recorded (left by a crash between the two): deleted;
    compact()
    then drops their rows.
    """
    gone = 0
    for key in list(ledger.rows):
        found = DAILY_UNIT_RE.fullmatch(key)
        if found and f"{found.group(1)}.csv.gz" in ledger.rows:
            path = safe_path(key, quiet=True)
            if path is not None and file_size(path) >= 0:
                path.unlink()
                gone += 1
    if gone:
        log.info("%s: %d daily files of sealed months deleted", ledger.path.name, gone)
    return gone


def tally(counts: dict[str, Any], result: str) -> None:
    counts[result] = counts.get(result, 0) + 1


def run_rest(ctx: Ctx, ds: RestDs, rows: list[dict[str, Any]], workers: int) -> dict[str, int]:
    ledger = Ledger(ds.venue, ds.name)
    counts: dict[str, int] = {}
    began = last_note = CLOCK.mono()
    try:
        with ThreadPoolExecutor(max(1, workers)) as pool:
            for i, result in enumerate(pool.map(lambda r: rest_unit(ctx, ds, ledger, r), rows), 1):
                tally(counts, result)
                if i == len(rows) or CLOCK.mono() - last_note > PROGRESS_EVERY_S:
                    last_note = CLOCK.mono()
                    log.info(
                        "%s %s: %d/%d files %s, %d requests, %.0f s",
                        ds.venue,
                        ds.name,
                        i,
                        len(rows),
                        counts,
                        ctx.requests.get(ds.venue, 0),
                        last_note - began,
                    )
    finally:
        if ds.daily_units:
            drop_sealed_dailies(ledger)
        ledger.compact()
    if counts.get("blocked"):
        raise Blocked(f"{ds.venue} {ds.name}: {counts['blocked']} files not fetched")
    return counts


def result_list(data: dict[str, Any]) -> list[Any]:
    found = (data.get("result") or {}).get("list") if isinstance(data.get("result"), dict) else None
    if not isinstance(found, list):
        raise DataError("answer has no result.list")
    return found


# ---------------------------------------------------------------- Bybit


def bybit_klines(ctx: Ctx, symbol: str, start: int, end: int) -> list[str]:
    """1m klines of [start, end) in windows of exactly 1000 minutes (one page each, limit 1000)."""
    found: dict[int, str] = {}
    t = start
    while t < end:
        we = min(t + 1000 * MIN, end)
        params = {
            "category": "linear",
            "symbol": symbol,
            "interval": "1",
            "start": t,
            "end": we - 1,
            "limit": 1000,
        }
        for r in result_list(api_get(ctx, ctx.bybit, "/v5/market/kline", params)):
            if not isinstance(r, list) or len(r) != BYBIT_KLINE_FIELDS:
                raise DataError(f"kline row {str(r)[:80]}")
            ts = stamp_of(r[0])
            if ts % MIN:
                raise DataError(f"kline time {ts} is not a whole minute")
            if t <= ts < we:
                found[ts] = ",".join([str(ts)] + [num(v) for v in r[1:]])
        t = we
    return lines_of(found)


def bybit_funding(ctx: Ctx, symbol: str, start: int, end: int) -> list[str]:
    """Funding of [start, end), paged backwards with endTime only.

    Pages have 200 rows, newest first.
    """
    found: dict[int, str] = {}
    cur = end - 1
    while True:
        params = {"category": "linear", "symbol": symbol, "endTime": cur, "limit": 200}
        page = result_list(api_get(ctx, ctx.bybit, "/v5/market/funding/history", params))
        oldest = None
        for r in page:
            if not isinstance(r, dict):
                raise DataError(f"funding row {str(r)[:80]}")
            ts = stamp_of(r.get("fundingRateTimestamp"))
            if start <= ts < end:
                found[ts] = f"{ts},{num(r.get('fundingRate'))}"
            oldest = ts if oldest is None else min(oldest, ts)
        if len(page) < BYBIT_FUNDING_PAGE or oldest is None or oldest <= start:
            return lines_of(found)
        if oldest > cur:
            raise DataError("funding paging made no progress")
        cur = oldest - 1


def bybit_oi(ctx: Ctx, symbol: str, start: int, end: int) -> list[str]:
    """Hourly open interest (both sides and single side) of [start, end) in windows of 200 hours."""
    found: dict[int, str] = {}
    t = start
    while t < end:
        we = min(t + 200 * HOUR, end)
        params = {
            "category": "linear",
            "symbol": symbol,
            "intervalTime": "1h",
            "startTime": t,
            "endTime": we - 1,
            "limit": 200,
        }
        for r in result_list(api_get(ctx, ctx.bybit, "/v5/market/open-interest", params)):
            if not isinstance(r, dict):
                raise DataError(f"open-interest row {str(r)[:80]}")
            ts = stamp_of(r.get("timestamp"))
            single = r.get("singleOpenInterest")
            if t <= ts < we:
                found[ts] = (
                    f"{ts},{num(r.get('openInterest'))},"
                    f"{num(single) if single not in (None, '') else ''}"
                )
        t = we
    return lines_of(found)


BYBIT_DATASETS = (
    RestDs(
        "bybit",
        "klines_1m",
        "1m",
        "open_time_ms,open,high,low,close,volume,turnover",
        daily_units=True,
        fetch=bybit_klines,
        api="bybit",
    ),
    RestDs(
        "bybit",
        "funding",
        "funding",
        "funding_time_ms,funding_rate",
        daily_units=True,
        fetch=bybit_funding,
        api="bybit",
    ),
    RestDs(
        "bybit",
        "open_interest_1h",
        "oi-1h",
        "timestamp_ms,open_interest,single_open_interest",
        daily_units=True,
        fetch=bybit_oi,
        api="bybit",
    ),
)


def save_snapshot(venue: str, label: str, rows: list[Any]) -> None:
    """The raw instrument list of the day (delistings and renames stay reproducible)."""
    key = f"{venue}/instruments/ALL/instruments-{label}-{ymd(now_ms())}.json.gz"
    dest = safe_path(key)
    if dest is not None and RESERVE.ok():
        body = json.dumps(
            {"fetched_at": utc_now(), "status": label, "list": rows}, sort_keys=True
        ).encode()
        write_atomic(dest, gzip.compress(body, 6, mtime=0))


def bybit_instruments(ctx: Ctx, status: str) -> list[Any]:
    rows: list[Any] = []
    cursor, seen = "", set()
    for _ in range(100):
        params = {"category": "linear", "limit": 1000}
        if status:
            params["status"] = status
        if cursor:
            params["cursor"] = cursor
        data = api_get(ctx, ctx.bybit, "/v5/market/instruments-info", params)
        rows += result_list(data)
        cursor = str((data.get("result") or {}).get("nextPageCursor") or "")
        if not cursor or cursor in seen:
            return rows
        seen.add(cursor)
    raise DataError("instruments-info: more than 100 pages")


def int_or_zero(value: object) -> int:
    try:
        return int(cast("Any", value))
    except (TypeError, ValueError):
        return 0


def bybit_probe(ctx: Ctx, symbol: str, entry: dict[str, Any]) -> int | None:
    """The first 1m kline of a symbol (old contracts carry a placeholder launchTime). kline with
    only
    start returns the first rows from start on; a second call checks that nothing older exists.
    None: no
    candle yet (asked again next run); -1: a delisted symbol without any candle.
    """
    launch = entry.get("launch") or 0
    start = launch if launch >= BYBIT_EARLIEST else BYBIT_PROBE_FROM
    try:
        base = {"category": "linear", "symbol": symbol, "interval": "1"}
        rows = result_list(
            api_get(ctx, ctx.bybit, "/v5/market/kline", base | {"start": start, "limit": 1})
        )
        if not rows:
            return -1 if entry["status"] == "Closed" else None
        first = min(stamp_of(r[0]) for r in rows)
        older = result_list(
            api_get(
                ctx,
                ctx.bybit,
                "/v5/market/kline",
                base | {"start": first - 1000 * MIN, "end": first - 1, "limit": 1000},
            )
        )
        if older:
            fallback = month_start(max(start, BYBIT_EARLIEST))
            log.warning(
                "bybit %s: first-candle probe not confirmed (older rows exist); starting at %s",
                symbol,
                ymd(fallback),
            )
            return fallback
        if entry["status"] == "Closed" and entry.get("delivery") and first >= entry["delivery"]:
            return -1
        return first  # noqa: TRY300 -- Preserve the original retry/exception scope.
    except (ApiError, DataError, IndexError, TypeError) as exc:
        log.warning("bybit %s: first-candle probe failed: %s", symbol, exc)
        return None


def bybit_universe(ctx: Ctx) -> dict[str, Any]:  # noqa: C901 -- Keep the original atomic archive/recovery boundary.
    """Every USDT linear perpetual, live (Trading) and delisted (status=Closed), with its first
    candle.
    A live contract wins over an old closed one of the same name. Kept in
    manifests/bybit-universe.json.
    """
    path = mfile("bybit", "universe", ".json")
    old = load_json(path)
    old = old if isinstance(old, dict) else {}
    found: dict[str, dict[str, Any]] = {}
    for label, status in (("Trading", ""), ("Closed", "Closed"), ("PreLaunch", "PreLaunch")):
        rows = bybit_instruments(ctx, status)
        save_snapshot("bybit", label, rows)
        for r in rows:
            if (
                not isinstance(r, dict)
                or r.get("contractType") != "LinearPerpetual"
                or r.get("quoteCoin") != "USDT"
            ):
                continue
            if r.get("status") not in BYBIT_KEEP_STATUS:
                continue
            symbol = r.get("symbol")
            if not isinstance(symbol, str) or not BYBIT_SYMBOL_RE.fullmatch(symbol):
                log.warning("bybit: symbol %r refused (unexpected shape)", symbol)
                continue
            closed = r.get("status") == "Closed"
            entry: dict[str, Any] = {
                "status": "Closed" if closed else "Trading",
                "launch": int_or_zero(r.get("launchTime")),
                "delivery": int_or_zero(r.get("deliveryTime")) if closed else 0,
                "symbolType": str(r.get("symbolType") or ""),
            }
            prev = found.get(symbol)
            if prev is None or (prev["status"] == "Closed" and not closed):
                found[symbol] = entry
            elif closed and prev["status"] == "Closed":
                prev["delivery"] = max(prev["delivery"], entry["delivery"])
    today = day_start(now_ms())
    universe: dict[str, dict[str, Any]] = {}
    for symbol, entry in found.items():
        prev = cast("dict[str, Any]", old.get(symbol)) if isinstance(old.get(symbol), dict) else {}
        entry["first"] = prev.get("first")
        universe[symbol] = entry
    for symbol, old_entry in old.items():
        if (
            symbol not in universe
            and isinstance(old_entry, dict)
            and BYBIT_SYMBOL_RE.fullmatch(symbol)
        ):
            prev = dict(old_entry)
            if prev.get("status") == "Trading":
                prev |= {"status": "Closed", "delivery": today}
                log.warning("bybit %s: no longer listed; treated as delisted today", symbol)
            universe[symbol] = prev
    need = sorted(s for s, e in universe.items() if not isinstance(e.get("first"), int))
    with ThreadPoolExecutor(max(1, BYBIT_WORKERS)) as pool:
        for symbol, first in zip(
            need, pool.map(lambda s: bybit_probe(ctx, s, universe[s]), need), strict=False
        ):
            universe[symbol]["first"] = first
    write_atomic(path, dump_json(universe))
    live = sum(e["status"] == "Trading" for e in universe.values())
    log.info(
        "bybit universe: %d USDT perpetuals (%d live, %d delisted), %d probed",
        len(universe),
        live,
        len(universe) - live,
        len(need),
    )
    return universe


def bybit_plans(universe: dict[str, Any], now: int) -> dict[str, list[dict[str, Any]]]:
    """Every file of every dataset; delisted symbols first (they never change), then live ones."""
    today = day_start(now)
    plans: dict[str, list[dict[str, Any]]] = {ds.name: [] for ds in BYBIT_DATASETS}
    for symbol in sorted(universe, key=lambda s: (universe[s].get("status") != "Closed", s)):
        entry = universe[symbol]
        first = entry.get("first")
        if not isinstance(first, int) or first < 0:
            continue
        end = today
        if entry.get("status") == "Closed" and entry.get("delivery"):
            end = min(today, ceil_to(entry["delivery"], MIN))
        for ds in BYBIT_DATASETS:
            plans[ds.name] += plan_units(ds, symbol, first, end, today)
    return plans


def rest_estimate(
    ds: RestDs, rows: list[dict[str, Any]], ledger: Ledger, rps: float
) -> dict[str, Any]:
    """Rough totals for `list`: requests by the windows the fetch walks, disk by rows (20 B a 1m
    row).
    """
    per = {
        "1m": (1000 * MIN, 20),
        "funding": (0, 25),
        "oi-1h": (200 * HOUR, 12),
        "oi-1d": (99 * DAY, 15),
    }.get(ds.tag, (99 * HOUR, 15))
    step = {"1m": MIN, "funding": 8 * HOUR, "oi-1h": HOUR, "oi-1d": DAY}.get(ds.tag, HOUR)
    todo = [r for r in rows if not ledger.get(r["key"])]

    def requests(units: list[dict[str, Any]]) -> int:
        return sum(
            max(1, math.ceil((r["end"] - r["start"]) / per[0])) if per[0] else 1 for r in units
        )

    est_rows = sum((r["end"] - r["start"]) // step for r in rows)
    return {
        "files": len(rows),
        "files_to_do": len(todo),
        "requests_to_do": requests(todo),
        "hours_to_do": round(requests(todo) / rps / 3600, 1),
        "est_gb": round(est_rows * per[1] / 1e9, 2),
    }


def last_manifests(venue: str, names: list[str]) -> dict[str, list[dict[str, Any]]] | None:
    plans = {name: read_manifest(venue, name) for name in names}
    return (
        None
        if any(rows is None for rows in plans.values())
        else cast("dict[str, list[dict[str, Any]]]", plans)
    )


def bybit_run(ctx: Ctx, mode: str) -> dict[str, Any]:
    names = [ds.name for ds in BYBIT_DATASETS]
    plans = last_manifests("bybit", names) if mode == "fetch" else None
    if plans is None:
        try:
            universe = bybit_universe(ctx)
        except (ApiError, DataError) as exc:
            plans = last_manifests("bybit", names) if mode == "sync" else None
            if plans is None:
                raise
            log.warning(
                "bybit: universe refresh failed (%s); this sync works from the last manifests", exc
            )
        else:
            plans = bybit_plans(universe, now_ms())
            for ds in BYBIT_DATASETS:
                ledger = Ledger("bybit", ds.name)
                write_manifest(
                    "bybit",
                    ds.name,
                    plans[ds.name],
                    {"estimate": rest_estimate(ds, plans[ds.name], ledger, BYBIT_RPS)},
                )
    if mode == "list":
        return {
            ds.name: load_json(mfile("bybit", ds.name, ".summary.json")) for ds in BYBIT_DATASETS
        }
    return {ds.name: run_rest(ctx, ds, plans[ds.name], BYBIT_WORKERS) for ds in BYBIT_DATASETS}


# ---------------------------------------------------------------- OKX


@dataclass(frozen=True)
class ArchiveDs:
    name: str
    module: str  # listing module: 2 = 1m candles, 3 = funding rates
    file_re: re.Pattern[str]
    ncol: int  # csv columns
    time_col: int  # column of the epoch-ms time


OKX_CANDLES = ArchiveDs(
    "candles_1m", "2", re.compile(r"allswap-candlesticks-(\d{4}-\d{2}-\d{2})\.zip"), 10, 8
)
OKX_FUNDING = ArchiveDs(
    "funding", "3", re.compile(r"allswap-fundingrates-(\d{4}-\d{2}-\d{2})\.zip"), 3, 2
)
OKX_ARCHIVES = (OKX_CANDLES, OKX_FUNDING)


def okx_url_ok(url: object, filename: object) -> bool:
    found = OKX_URL_RE.fullmatch(url) if isinstance(url, str) else None
    return found is not None and found.group(1) == filename


def okx_parse_listing(data: dict[str, Any], dataset: str, monthly: bool) -> list[dict[str, Any]]:  # noqa: FBT001 -- Preserve the deployed positional flag ABI.
    """Rows {key, url, size_mib, period} of a market-data-history answer; entries of another shape,
    or
    whose URL is not an OKX archive URL ending in the listed file name, are refused.
    """
    rows = []
    for block in data.get("data") or []:
        for detail in (block.get("details") or []) if isinstance(block, dict) else []:
            for g in (detail.get("groupDetails") or []) if isinstance(detail, dict) else []:
                name, url = (
                    (g.get("filename"), g.get("url")) if isinstance(g, dict) else (None, None)
                )
                if monthly:
                    found = OKX_FUNDING_MONTHLY_RE.fullmatch(name or "")
                    folder, period = (found.group(1), found.group(2)) if found else ("", "")
                else:
                    found = (
                        OKX_CANDLES if dataset == "candles_1m" else OKX_FUNDING
                    ).file_re.fullmatch(name or "")
                    folder, period = "ALLSWAP", found.group(1) if found else ""
                key = f"okx/{dataset}/{folder}/{name}"
                if not found or not okx_url_ok(url, name) or safe_path(key) is None:
                    log.warning("okx: listing entry refused: %r %r", name, url)
                    continue
                try:
                    size = float(g.get("sizeMB") or 0)
                except (TypeError, ValueError):
                    size = 0.0
                rows.append({"key": key, "url": url, "size_mib": size, "period": period})
    return rows


def okx_list_days(ctx: Ctx, ads: ArchiveDs, first: dt.date, last: dt.date) -> list[dict[str, Any]]:
    """The daily all-swap files of [first, last] (UTC+8 dates), listed 10 days a call."""
    rows: list[dict[str, Any]] = []
    d = first
    while d <= last:
        e = min(d + dt.timedelta(days=9), last)
        params = {
            "module": ads.module,
            "instType": "SWAP",
            "instFamilyList": "ANY",
            "dateAggrType": "daily",
            "begin": utc8_ms(d),
            "end": utc8_ms(e),
        }
        rows += okx_parse_listing(
            api_get(ctx, ctx.okx_list, "/api/v5/public/market-data-history", params),
            ads.name,
            monthly=False,
        )
        d = e + dt.timedelta(days=1)
    return merge_rows([], rows)


def merge_rows(old: list[dict[str, Any]], new: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Union by key (a new listing wins: its URL may carry a new version), sorted by key."""
    merged = {r["key"]: r for r in old}
    merged |= {r["key"]: r for r in new}
    return [merged[k] for k in sorted(merged)]


def missing_days(rows: list[dict[str, Any]], first: dt.date, last: dt.date) -> list[str]:
    have = {r["period"] for r in rows}
    out, d = [], first
    while d <= last:
        if d.isoformat() not in have:
            out.append(d.isoformat())
        d += dt.timedelta(days=1)
    return out


def md5_wanted(headers: dict[str, Any]) -> tuple[str, str]:
    """(hex md5, source) from Content-MD5 (base64) or else a plain ETag; ("", "none") without
    either.
    """
    cm = headers.get("content-md5", "")
    if cm:
        with contextlib.suppress(ValueError):
            raw = base64.b64decode(cm, validate=True)
            if len(raw) == MD5_BYTES:
                return raw.hex(), "content-md5"
    etag = headers.get("etag", "").strip().strip('"')
    if re.fullmatch(r"[0-9A-Fa-f]{32}", etag):
        return etag.lower(), "etag"
    return "", "none"


def check_zip(path: Path, ncol: int, time_col: int) -> int:
    """The zip holds one CSV whose first and last lines have the expected columns (the last one a
    time
    in epoch ms); reading the member to its end makes zipfile check its CRC. Returns the line
    count.
    """
    try:
        with zipfile.ZipFile(path) as z:
            members = [i for i in z.infolist() if not i.is_dir()]
            if len(members) != 1:
                raise DataError(f"{path.name}: {len(members)} members, expected 1")
            with z.open(members[0]) as raw:
                text = io.TextIOWrapper(raw, encoding="utf-8", errors="replace", newline="")
                first = text.readline()
                last, n = first, 1 if first else 0
                for line in text:
                    if line.strip():
                        last, n = line, n + 1
    except (zipfile.BadZipFile, OSError, EOFError, ValueError, zlib.error) as exc:
        raise DataError(f"{path.name}: {type(exc).__name__}: {exc}") from None
    head = first.rstrip("\r\n").split(",")
    tail = last.rstrip("\r\n").split(",")
    if len(head) != ncol or len(tail) != ncol or (n > 1 and not tail[time_col].strip().isdigit()):
        raise DataError(f"{path.name}: first or last line has an unexpected shape")
    return n


def download(ctx: Ctx, url: str, dest: Path, ads_check: tuple[int, int]) -> dict[str, Any]:
    """One archive file to <dest>.part, through the byte cap; verified (Content-Length, the MD5 the
    CDN
    sends, the zip parse check), then renamed into place. Raises HttpStatus, NetError or
    DataError.
    """
    dest.parent.mkdir(parents=True, exist_ok=True)
    part = dest.with_name(dest.name + ".part")
    md5 = hashlib.md5(usedforsecurity=False)
    got = [0]
    try:
        with part.open("wb") as f:

            def sink(chunk: bytes) -> None:
                ctx.bucket.take(len(chunk))
                f.write(chunk)
                md5.update(chunk)
                got[0] += len(chunk)

            status, headers, _ = transport("GET", url, FILE_HEADERS, 120.0, sink)
            ctx.count("okx", got[0])
            if status != HTTP_OK:
                raise HttpStatus(status)
            f.flush()
            os.fsync(f.fileno())
        length = headers.get("content-length")
        if length is not None and (not length.isdigit() or int(length) != got[0]):
            raise DataError(f"{dest.name}: {got[0]} bytes, Content-Length {length}")
        want, source = md5_wanted(headers)
        if want and md5.hexdigest() != want:
            raise DataError(f"{dest.name}: md5 {md5.hexdigest()} != {source} {want}")
        if not want and length is None:
            raise DataError(
                f"{dest.name}: neither a checksum nor a Content-Length to check against"
            )
        check_zip(part, *ads_check)
        part.replace(dest)
        fsync_dir(dest.parent)
    finally:
        part.unlink(missing_ok=True)
    return {
        "url": url,
        "bytes": got[0],
        "md5": md5.hexdigest(),
        "checksum": source,
        "etag": headers.get("etag", "").strip('"'),
        "last_modified": headers.get("last-modified", ""),
        "at": utc_now(),
    }


def archive_unit(  # noqa: PLR0911 -- Keep original per-outcome early returns before external effects.
    ctx: Ctx,
    ledger: Ledger,
    row: dict[str, Any],
    check: tuple[int, int],
    force: bool = False,  # noqa: FBT001, FBT002 -- Preserve the deployed positional flag ABI.
) -> str:
    """One OKX archive file: "skip" (recorded with the same URL and size), "ok", "missing" (listed
    but
    404), "budget" (the sync's SYNC_BUDGET_S is used up), "disk_reserve" (the reserve guard),
    "invalid" or
    "failed".
    """
    key, url = row.get("key"), row.get("url")
    dest = safe_path(key)
    if dest is None or not okx_url_ok(url, dest.name):
        return "invalid"
    rec = ledger.get(key)
    if not force and rec and rec.get("url") == url and file_size(dest) == rec.get("bytes"):
        return "skip"
    if over_budget(ctx, "okx"):
        return "budget"
    if not RESERVE.ok():
        return "disk_reserve"
    problem = ""
    for attempt in range(FILE_TRIES):
        ctx.okx_files.wait()
        try:
            got = download(ctx, cast("str", url), dest, check)
        except HttpStatus as exc:
            problem = str(exc)
            if exc.status == HTTP_NOT_FOUND:
                log.warning("okx: %s listed but HTTP 404; asked again next run", key)
                return "missing"
            if exc.status not in (403, 418, 429) and exc.status < HTTP_SERVER_ERROR:
                break
            backoff(attempt, 10.0)
        except (NetError, DataError, OSError) as exc:
            problem = f"{type(exc).__name__}: {exc}"
            log.warning("okx: %s: %s", key, problem)
            backoff(attempt, 5.0)
        else:
            ledger.add({"key": key, **got})
            return "ok"
    log.error("okx: FAILED %s: %s", key, problem)
    return "failed"


def run_archive(
    ctx: Ctx, dataset: str, rows: list[dict[str, Any]], check: tuple[int, int]
) -> dict[str, int]:
    ledger = Ledger("okx", dataset)
    counts: dict[str, int] = {}
    began = last_note = CLOCK.mono()
    try:
        for i, row in enumerate(rows, 1):
            tally(counts, archive_unit(ctx, ledger, row, check))
            if i == len(rows) or CLOCK.mono() - last_note > PROGRESS_EVERY_S:
                last_note = CLOCK.mono()
                log.info(
                    "okx %s: %d/%d files %s, %.2f GB so far, %.0f s",
                    dataset,
                    i,
                    len(rows),
                    counts,
                    ctx.bytes.get("okx", 0) / 1e9,
                    last_note - began,
                )
    finally:
        ledger.compact()
    return counts


def okx_recheck(ctx: Ctx, dataset: str, rows: list[dict[str, Any]], check: tuple[int, int]) -> int:
    """OKX regenerates old files (backfill): every RECHECK_DAYS a HEAD of every kept file; a
    changed ETag
    gets the file again (verified). Returns the number of files fetched again.
    """
    path = mfile("okx", "recheck", ".json")
    state = load_json(path)
    state = state if isinstance(state, dict) else {}
    now = CLOCK.now()
    last = state.get(dataset)
    if not isinstance(last, (int, float)):
        state[dataset] = now
        write_atomic(path, dump_json(state))
        return 0
    if now - last < RECHECK_DAYS * 86_400:
        return 0
    ledger = Ledger("okx", dataset)
    changed = 0
    try:
        for row in rows:
            rec = ledger.get(row["key"])
            if (
                not rec
                or not rec.get("etag")
                or not okx_url_ok(row.get("url"), row["key"].rsplit("/", 1)[-1])
            ):
                continue
            if over_budget(
                ctx, "okx"
            ):  # the re-check is not recorded as done: the next sync makes it again
                log.info(
                    "okx %s: ETag re-check cut short by SYNC_BUDGET_S, %d files fetched again",
                    dataset,
                    changed,
                )
                return changed
            ctx.okx_files.wait()
            try:
                status, headers, _ = transport("HEAD", row["url"], FILE_HEADERS, 30.0)
            except NetError:
                continue
            ctx.count("okx")
            etag = headers.get("etag", "").strip().strip('"')
            if status == HTTP_OK and etag and etag.lower() != rec["etag"].lower():
                log.info(
                    "okx: %s re-published (ETag %s, kept %s); fetching it again",
                    row["key"],
                    etag,
                    rec["etag"],
                )
                changed += archive_unit(ctx, ledger, row, check, force=True) == "ok"
    finally:
        ledger.compact()
    state[dataset] = now
    write_atomic(path, dump_json(state))
    log.info("okx %s: ETag re-check done, %d files fetched again", dataset, changed)
    return changed


def okx_families(rows: list[dict[str, Any]]) -> set[str] | None:
    """USDT swap families (BTC-USDT) named in the given verified candle files; None while one of
    them is
    not fetched yet.
    """
    ledger = Ledger("okx", OKX_CANDLES.name)
    families: set[str] = set()
    for row in rows:
        rec, path = ledger.get(row["key"]), safe_path(row["key"], quiet=True)
        if not rec or file_size(path) != rec.get("bytes"):
            return None
        try:
            with zipfile.ZipFile(cast("Path", path)) as z, z.open(z.infolist()[0]) as raw:
                for line in io.TextIOWrapper(raw, encoding="utf-8", errors="replace", newline=""):
                    found = OKX_FAMILY_RE.fullmatch(line.split(",", 1)[0])
                    if found:
                        families.add(found.group(1))
        except (zipfile.BadZipFile, OSError, IndexError, zlib.error) as exc:
            log.warning("okx: %s unreadable for the funding patch: %s", row["key"], exc)
            return None
    return families


def okx_funding_patch(
    ctx: Ctx, candle_rows: list[dict[str, Any]], funding_rows: list[dict[str, Any]]
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Days with a candle file but no daily funding file (2022-01 and around): the monthly
    per-family
    funding files of those months (only months that ended at least OKX_PUBLISH_LAG_DAYS ago),
    families
    taken from that month's candle files, 5 per call. A month is listed once: returns the rows
    and the
    months listed, which the caller records in manifests/okx-funding-patch.json after the rows
    are in
    the funding manifest (a crash in between lists them again).
    """
    state = load_json(mfile("okx", "funding-patch", ".json"))
    state = state if isinstance(state, dict) else {}
    settled = (utc8_today() - dt.timedelta(days=OKX_PUBLISH_LAG_DAYS)).isoformat()[:7]
    funded = {r["period"] for r in funding_rows if "/ALLSWAP/" in r["key"]}
    gaps = sorted(
        {
            r["period"][:7]
            for r in candle_rows
            if r["period"] not in funded and r["period"][:7] < settled
        }
    )
    found: list[dict[str, Any]] = []
    listed: dict[str, dict[str, Any]] = {}
    for month in gaps:
        if month in state:
            continue
        families = okx_families([r for r in candle_rows if r["period"].startswith(month)])
        if families is None:
            log.info("okx funding patch %s: waits for that month's candle files", month)
            continue
        begin = utc8_ms(dt.date(int(month[:4]), int(month[5:7]), 1))
        rows: list[dict[str, Any]] = []
        ordered = sorted(families)
        # Actual server code50025 rejects more than5; docs still publish10.
        # Keep batches within the stricter observed limit.
        for i in range(0, len(ordered), 5):
            params = {
                "module": "3",
                "instType": "SWAP",
                "instFamilyList": ",".join(ordered[i : i + 5]),
                "dateAggrType": "monthly",
                "begin": begin,
                "end": begin,
            }
            rows += okx_parse_listing(
                api_get(ctx, ctx.okx_list, "/api/v5/public/market-data-history", params),
                OKX_FUNDING.name,
                monthly=True,
            )
        rows = [r for r in rows if r["period"] == month]
        found += rows
        listed[month] = {"families": len(families), "files": len(rows), "listed_at": utc_now()}
        log.info(
            "okx funding patch %s: %d families, %d monthly files", month, len(families), len(rows)
        )
    return found, listed


def okx_oi(period: str, step: int) -> Callable[[Ctx, str, int, int], list[str]]:
    def fetch(ctx: Ctx, inst: str, start: int, end: int) -> list[str]:
        """Open interest of [start, end) in windows of 99 periods (limit 100; begin and end
        exclusive).
        """
        found: dict[int, str] = {}
        t = start
        while t < end:
            we = min(t + 99 * step, end)
            params = {"instId": inst, "period": period, "begin": t - 1, "end": we, "limit": 100}
            try:
                data = api_get(
                    ctx, ctx.okx_rest, "/api/v5/rubik/stat/contracts/open-interest-history", params
                )
            except ApiError as exc:
                if exc.code == "51001":
                    raise NoData(f"{inst} does not exist (code 51001)") from None
                raise
            page = data.get("data")
            if not isinstance(page, list):
                raise DataError("open-interest answer has no data list")
            for r in page:
                if not isinstance(r, list) or len(r) < OKX_OI_FIELDS:
                    raise DataError(f"open-interest row {str(r)[:80]}")
                ts = stamp_of(r[0])
                if t <= ts < we:
                    found[ts] = ",".join([str(ts), num(r[1]), num(r[2]), num(r[3])])
            t = we
        return lines_of(found)

    return fetch


OKX_OI_HEADER = "timestamp_ms,oi_contracts,oi_ccy,oi_usd"
OKX_REST_DATASETS = (
    RestDs(
        "okx",
        "open_interest_1d",
        "oi-1d",
        OKX_OI_HEADER,
        daily_units=False,
        fetch=okx_oi("1D", DAY),
        api="okx_rest",
    ),
    RestDs(
        "okx",
        "open_interest_1h",
        "oi-1h",
        OKX_OI_HEADER,
        daily_units=True,
        fetch=okx_oi("1H", HOUR),
        api="okx_rest",
        reach_days=OKX_OI_1H_REACH_DAYS,
    ),
)


def okx_universe(ctx: Ctx) -> dict[str, Any]:
    """Live USDT linear swaps (OKX lists only live ones); an instrument that disappears is kept
    with the
    day it went. Kept in manifests/okx-universe.json.
    """
    path = mfile("okx", "universe", ".json")
    old = load_json(path)
    old = old if isinstance(old, dict) else {}
    data = api_get(ctx, ctx.okx_rest, "/api/v5/public/instruments", {"instType": "SWAP"})
    rows = cast("list[Any]", data.get("data")) if isinstance(data.get("data"), list) else []
    save_snapshot("okx", "SWAP", rows)
    today = day_start(now_ms())
    universe: dict[str, dict[str, Any]] = {}
    for r in rows:
        if (
            not isinstance(r, dict)
            or r.get("ctType") != "linear"
            or r.get("settleCcy") != "USDT"
            or r.get("state") not in ("live", "suspend")
        ):
            continue
        inst = r.get("instId")
        if not isinstance(inst, str) or not OKX_INST_RE.fullmatch(inst):
            log.warning("okx: instrument %r refused (unexpected shape)", inst)
            continue
        entry = dict(old.get(inst) or {})
        entry.pop("gone", None)
        listed = int_or_zero(r.get("listTime"))
        entry |= {
            "listTime": listed,
            "category": str(r.get("instCategory") or ""),
            "state": r.get("state"),
        }
        entry.setdefault("oi1h_from", max(ceil_to(listed, HOUR), today - OKX_OI_1H_BACK_DAYS * DAY))
        universe[inst] = entry
    for inst, entry in old.items():
        if inst not in universe and isinstance(entry, dict) and OKX_INST_RE.fullmatch(inst):
            universe[inst] = {**entry, "gone": entry.get("gone") or today}
    write_atomic(path, dump_json(universe))
    log.info(
        "okx universe: %d USDT linear swaps (%d no longer listed)",
        len(universe),
        sum("gone" in e for e in universe.values()),
    )
    return universe


def okx_oi_plans(universe: dict[str, Any], now: int) -> dict[str, list[dict[str, Any]]]:
    today = day_start(now)
    plans: dict[str, list[dict[str, Any]]] = {ds.name: [] for ds in OKX_REST_DATASETS}
    for inst in sorted(universe):
        entry = universe[inst]
        end = min(today, entry.get("gone") or today)
        listed = int_or_zero(entry.get("listTime"))
        oi1d, oi1h = OKX_REST_DATASETS
        plans[oi1d.name] += plan_units(oi1d, inst, max(OKX_OI_1D_FROM, listed), end, today)
        start_1h = entry.get("oi1h_from")
        if isinstance(start_1h, int):
            plans[oi1h.name] += plan_units(oi1h, inst, start_1h, end, today)
    return plans


def okx_run(ctx: Ctx, mode: str) -> dict[str, Any]:  # noqa: C901, PLR0912, PLR0915 -- Keep the original atomic archive/recovery boundary.
    kept = load_json(mfile("okx", "universe", ".json"))
    universe = kept if mode == "fetch" else None
    if not isinstance(universe, dict):
        try:
            universe = okx_universe(ctx)
        except (ApiError, DataError) as exc:
            if mode != "sync" or not isinstance(kept, dict):
                raise
            log.warning(
                "okx: instrument refresh failed (%s); this sync works from the last universe", exc
            )
            universe = kept
    today8 = utc8_today()
    manifests: dict[str, list[dict[str, Any]]] = {}
    for ads in OKX_ARCHIVES:
        rows = read_manifest("okx", ads.name) if mode != "list" else None
        if rows is None:
            rows = okx_list_days(ctx, ads, OKX_FIRST_DAY, today8)
        elif mode == "sync":
            try:
                rows = merge_rows(
                    rows,
                    okx_list_days(
                        ctx, ads, today8 - dt.timedelta(days=OKX_RECENT_DAYS - 1), today8
                    ),
                )
            except (ApiError, DataError) as exc:
                log.warning(
                    (
                        "okx %s: listing of the recent days failed (%s); this sync works f"
                        "rom the last manifest"
                    ),
                    ads.name,
                    exc,
                )
                manifests[ads.name] = rows
                continue
        else:
            manifests[ads.name] = rows
            continue
        gaps = missing_days(
            [r for r in rows if "ALLSWAP" in r["key"]],
            OKX_FIRST_DAY,
            today8 - dt.timedelta(days=OKX_PUBLISH_LAG_DAYS),
        )
        if gaps:
            log.info("okx %s: %d days have no daily file (first %s)", ads.name, len(gaps), gaps[:5])
        mib = sum(r.get("size_mib", 0) for r in rows)
        write_manifest(
            "okx",
            ads.name,
            rows,
            {"est_gb": round(mib * 1_048_576 / 1e9, 2), "days_without_file": gaps},
        )
        manifests[ads.name] = rows
    plans = okx_oi_plans(universe, now_ms())
    for ds in OKX_REST_DATASETS:
        ledger = Ledger("okx", ds.name)
        write_manifest(
            "okx",
            ds.name,
            plans[ds.name],
            {"estimate": rest_estimate(ds, plans[ds.name], ledger, OKX_RPS)},
        )
    if mode == "list":
        names = [a.name for a in OKX_ARCHIVES] + [d.name for d in OKX_REST_DATASETS]
        return {name: load_json(mfile("okx", name, ".summary.json")) for name in names}
    counts = {
        OKX_CANDLES.name: run_archive(
            ctx,
            OKX_CANDLES.name,
            manifests[OKX_CANDLES.name],
            (OKX_CANDLES.ncol, OKX_CANDLES.time_col),
        )
    }
    try:
        patch, listed = okx_funding_patch(
            ctx, manifests[OKX_CANDLES.name], manifests[OKX_FUNDING.name]
        )
    except (ApiError, DataError) as exc:
        log.warning("okx funding patch: %s; tried again next run", exc)
        patch, listed = [], {}
    if patch:
        manifests[OKX_FUNDING.name] = merge_rows(manifests[OKX_FUNDING.name], patch)
        old = cast(
            "dict[str, Any]", load_json(mfile("okx", OKX_FUNDING.name, ".summary.json")) or {}
        )
        write_manifest(
            "okx",
            OKX_FUNDING.name,
            manifests[OKX_FUNDING.name],
            {k: old[k] for k in ("est_gb", "days_without_file") if k in old},
        )
    if listed:
        path = mfile("okx", "funding-patch", ".json")
        state = load_json(path)
        write_atomic(path, dump_json((state if isinstance(state, dict) else {}) | listed))
    counts[OKX_FUNDING.name] = run_archive(
        ctx, OKX_FUNDING.name, manifests[OKX_FUNDING.name], (OKX_FUNDING.ncol, OKX_FUNDING.time_col)
    )
    for ads in OKX_ARCHIVES:
        okx_recheck(ctx, ads.name, manifests[ads.name], (ads.ncol, ads.time_col))
    for ds in OKX_REST_DATASETS:
        counts[ds.name] = run_rest(ctx, ds, plans[ds.name], 2)
    return counts


# ---------------------------------------------------------------- Kraken


def iso_ms(value: object) -> int:
    """Epoch ms of a UTC time in Kraken's ISO form (2025-10-15T08:00:00Z, an optional fraction)."""
    found = ISO_RE.fullmatch(value) if isinstance(value, str) else None
    if found is None:
        raise DataError(f"not a UTC time: {str(value)[:40]!r}")
    y, mo, d, h, mi, s, frac = found.groups()
    try:
        when = dt.datetime(int(y), int(mo), int(d), int(h), int(mi), int(s), tzinfo=dt.UTC)
    except ValueError:
        raise DataError(f"not a UTC time: {cast('str', value)[:40]!r}") from None
    return int(when.timestamp()) * 1000 + int((frac or "0").ljust(3, "0")[:3])


def to_float(value: object) -> float:
    try:
        x = float(cast("Any", value))
    except (TypeError, ValueError):
        return 0.0
    return x if math.isfinite(x) else 0.0


def kraken_error(data: object) -> str:
    """The error text of a Kraken JSON answer ("" when it carries none), in any of its shapes:
    {"result": "error", "error": "..."}, {"status": "BAD_REQUEST", "result": "error", "errors":
    [{"code",
    "message"}]}, {"status": "NOT_FOUND"} and the analytics {"result": {...}, "errors": [...]}.
    """
    if not isinstance(data, dict):
        return ""
    parts = [data["error"]] if isinstance(data.get("error"), str) and data["error"] else []
    for e in cast("list[Any]", data.get("errors")) if isinstance(data.get("errors"), list) else []:
        parts.append(f"{e.get('code')}: {e.get('message')}" if isinstance(e, dict) else str(e))  # noqa: PERF401 -- Keep original sequential external-error parsing.
    if not parts and isinstance(data.get("status"), str) and data.get("result") != "success":
        parts.append(data["status"])
    if not parts and data.get("result") == "error":
        parts.append("error")
    return "; ".join(parts)[:300]


def kraken_shape_ok(data: dict[str, Any], shape: str) -> bool:
    """The three answer shapes: "charts" {candles, more_candles}, "analytics" {result: {timestamp,
    data,
    more}, errors} and "rest" {result: "success", ...}.
    """
    if shape == "charts":
        return isinstance(data.get("candles"), list) and isinstance(data.get("more_candles"), bool)
    if shape == "analytics":
        res = data.get("result")
        return (
            isinstance(res, dict)
            and isinstance(res.get("timestamp"), list)
            and isinstance(res.get("data"), (list, dict))
            and isinstance(res.get("more"), bool)
        )
    return data.get("result") == "success"


def kraken_cap_rps(ctx: Ctx, why: str, url: str) -> None:
    """A refusal (kr-design KC17, U-KR-12): write kraken_rps_cap = 1 into the archive's own state,
    with when, why
    and the refused path (for the lead), keeping the state's other keys; every later run then
    paces Kraken at
    most at 1 request/s. Once a run; never rewritten while a cap is already recorded.
    """
    with ctx.lock:
        if ctx.kraken_capped:
            return
        ctx.kraken_capped = True
    state = kraken_state()
    if state.get("kraken_rps_cap") == KRAKEN_RPS_CAP:
        return
    state |= {
        "kraken_rps_cap": KRAKEN_RPS_CAP,
        "kraken_rps_cap_at": utc_now(),
        "kraken_rps_cap_why": why[:200],
        "kraken_rps_cap_path": urllib.parse.urlsplit(url).path,
    }
    try:
        write_atomic(mfile("kraken", "state", ".json"), dump_json(state))
    except OSError as exc:
        log.error("kraken: kraken_rps_cap not written (%s); the next run is not capped", exc)  # noqa: TRY400 -- Preserve the deployed single-line error log contract.
        return
    log.warning(
        (
            "kraken: kraken_rps_cap = 1 written to kraken-state.json; every la"
            "ter run paces Kraken at 1 request/s (refused path %s)"
        ),
        state["kraken_rps_cap_path"],
    )


def kraken_get(  # noqa: C901, PLR0915 -- Keep the original atomic archive/recovery boundary.
    ctx: Ctx,
    path: str,
    params: dict[str, Any],
    shape: str,
    exact: bool = False,  # noqa: FBT001, FBT002 -- Preserve the deployed positional flag ABI.
) -> dict[str, Any]:
    """GET a public futures.kraken.com endpoint and check that the answer has the shape asked for
    (see
    kraken_shape_ok). Paced; retried with backoff on timeouts, 5xx and unreadable answers. HTTP
    429 or 403,
    Cloudflare's error 1015 page and apiLimitExceeded are strikes: the first pauses every Kraken
    request
    KRAKEN_BAN_S, the second in a row stops Kraken until the next run (Blocked). A Kraken error
    (the REST
    error shapes, the analytics errors list, a plain-text charts error) raises ApiError whose
    code is the
    error text; an answer of another shape raises DataError. exact keeps JSON numbers as their
    text.
    """
    api = ctx.kraken
    url = f"{api.base}{path}" + (f"?{urllib.parse.urlencode(params)}" if params else "")
    problem = ""
    for attempt in range(API_TRIES):
        api.pacer.wait()
        try:
            status, headers, body = transport("GET", url, API_HEADERS, 30.0)
        except NetError as exc:
            ctx.count(api.venue)
            problem = str(exc)
            backoff(attempt, 2.0)
            continue
        ctx.count(api.venue, len(body))
        ctx.bucket.take(len(body))
        try:
            if headers.get("content-encoding", "").lower() == "gzip":
                body = gzip.decompress(body)
        except (OSError, EOFError, zlib.error) as exc:
            if status not in (403, 429):
                problem = f"unreadable answer ({exc})"
                backoff(attempt, 2.0)
                continue
            body = b""  # a 403 or 429 is a strike whatever its body
        try:
            data = json.loads(body, parse_float=str) if exact else json.loads(body)
        except ValueError:
            data = None  # plain text (a charts error, a Cloudflare page)
        error = kraken_error(data)
        if (
            status in (403, 429)
            or any(code in error for code in api.rate_codes)
            or (data is None and KRAKEN_1015_RE.search(body[:4096]))
        ):
            problem = f"HTTP {status} {error}".strip()
            log.warning(
                (
                    "kraken: refused (%s); every Kraken request pauses %.0f min, a sec"
                    "ond refusal in a row stops Kraken until the next run"
                ),
                problem,
                api.ban_s / 60,
            )
            kraken_cap_rps(ctx, problem, url)
            api.pacer.ban(api.ban_s)
            continue
        if status >= HTTP_SERVER_ERROR:
            problem = f"HTTP {status}"
            backoff(attempt, api.backoff_s)
            continue
        if status != HTTP_OK:
            text = error or body[:120].decode("utf-8", "replace").strip()
            raise ApiError(f"kraken HTTP {status} ({text}) for {url}", text or str(status))
        if not isinstance(data, dict):
            problem = "answer is not a JSON object"
            backoff(attempt, 2.0)
            continue
        if error:
            raise ApiError(f"kraken error ({error}) for {url}", error)
        if not kraken_shape_ok(data, shape):
            raise DataError(f"kraken answer without the {shape} shape: {url}")
        api.pacer.good()
        return data
    raise ApiError(f"gave up after {API_TRIES} tries ({problem}): {url}", "retries")


def kraken_candles_of(
    ctx: Ctx, tick: str, symbol: str, resolution: str, step: int, start: int, end: int
) -> dict[int, dict[str, Any]]:
    """The candles of [start, end) by time (ms, whole steps). `from` and `to` are epoch seconds,
    `to`
    inclusive; a call answers at most KRAKEN_PAGE candles from `from` on and more_candles says
    that more
    follow: the next call starts after the last candle (an empty page with more_candles steps
    `from`
    forward by KRAKEN_PAGE steps).
    """
    found: dict[int, dict[str, Any]] = {}
    t = start
    while t < end:
        data = kraken_get(
            ctx,
            f"/api/charts/v1/{tick}/{symbol}/{resolution}",
            {"from": t // 1000, "to": (end - 1) // 1000},
            "charts",
        )
        last = None
        for c in data["candles"]:
            if not isinstance(c, dict):
                raise DataError(f"candle {str(c)[:80]}")
            ts = stamp_of(c.get("time"))
            if ts < SECONDS_MAX:
                raise DataError(f"candle time {ts} is not in epoch ms")
            if ts % step:
                raise DataError(f"candle time {ts} is not a whole {resolution}")
            if start <= ts < end:
                found[ts] = c
            last = ts if last is None else max(last, ts)
        if not data["more_candles"]:
            break
        nxt = last + step if last is not None else t + KRAKEN_PAGE * step
        if nxt <= t:
            raise DataError("candle paging made no progress")
        t = nxt
    return found


def kraken_volume(candle: dict[str, Any]) -> float:
    return float(num(candle.get("volume")))


def kraken_candles(tick: str, with_volume: bool) -> Callable[[Ctx, str, int, int], list[str]]:  # noqa: FBT001 -- Preserve the deployed positional flag ABI.
    cols = (
        ("open", "high", "low", "close", "volume")
        if with_volume
        else ("open", "high", "low", "close")
    )

    def fetch(ctx: Ctx, symbol: str, start: int, end: int) -> list[str]:
        """1m candles of [start, end) (trade with volume; mark and spot without: theirs is always
        0).
        """
        found = kraken_candles_of(ctx, tick, symbol, "1m", MIN, start, end)
        return [",".join([str(ts)] + [num(found[ts].get(k)) for k in cols]) for ts in sorted(found)]

    return fetch


def kraken_analytics(
    kind: str,
    interval: int,
    ohlc: bool,  # noqa: FBT001 -- Preserve the deployed positional flag ABI.
) -> Callable[[Ctx, str, int, int], list[str]]:
    step = interval * 1000

    def fetch(ctx: Ctx, symbol: str, start: int, end: int) -> list[str]:
        """Analytics buckets of [start, end). `since` and `to` (inclusive) are epoch SECONDS, and
        so are the
        answer's timestamps (written as ms). A call covers at most KRAKEN_PAGE buckets from
        `since` on and
        more says that buckets follow: the next call starts after the last bucket; an empty
        window with more
        (the time before the data begins) steps `since` forward by KRAKEN_PAGE intervals.
        """
        found: dict[int, str] = {}
        since, to = ceil_to(start, step) // 1000, (end - 1) // 1000
        while since <= to:
            params = {"since": since, "interval": interval, "to": to}
            res = kraken_get(ctx, f"/api/charts/v1/analytics/{symbol}/{kind}", params, "analytics")[
                "result"
            ]
            stamps, values = res["timestamp"], res["data"]
            if not isinstance(values, list) or len(values) != len(stamps):
                raise DataError(f"{kind}: {len(stamps)} timestamps and data of another length")
            last = None
            for raw_sec, value in zip(stamps, values, strict=False):
                sec = stamp_of(raw_sec)
                if sec >= SECONDS_MAX:
                    raise DataError(f"{kind} time {sec} is not in epoch seconds")
                ts = sec * 1000
                if ts % step:
                    raise DataError(f"{kind} time {ts} is not a whole {interval} s")
                if ohlc and (not isinstance(value, list) or len(value) != OHLC_FIELDS):
                    raise DataError(f"{kind} bucket {str(value)[:80]}")
                if start <= ts < end:
                    found[ts] = ",".join([str(ts)] + [num(v) for v in (value if ohlc else [value])])
                last = sec if last is None else max(last, sec)
            if not res["more"]:
                break
            nxt = last + interval if last is not None else since + KRAKEN_PAGE * interval
            if nxt <= since:
                raise DataError(f"{kind} paging made no progress")
            since = nxt
        return lines_of(found)

    return fetch


def kraken_funding_rows(ctx: Ctx, symbol: str) -> dict[int, str]:
    """Every funding row Kraken serves for a symbol, from one call (historical-funding-rates has no
    paging
    and no time filter): {funding_time_ms: csv line}, the rates kept as Kraken wrote them. A
    symbol Kraken
    calls invalid raises NoData.
    """
    try:
        data = kraken_get(
            ctx,
            "/derivatives/api/v3/historical-funding-rates",
            {"symbol": symbol},
            "rest",
            exact=True,
        )
    except ApiError as exc:
        if (
            "symbol" in exc.code.lower()
        ):  # "invalidArgument: symbol", "11: Argument invalid: symbol"
            raise NoData(f"{symbol}: {exc.code}") from None
        raise
    rates = data.get("rates")
    if not isinstance(rates, list):
        raise DataError("funding answer has no rates list")
    found: dict[int, str] = {}
    for r in rates:
        if not isinstance(r, dict):
            raise DataError(f"funding row {str(r)[:80]}")
        ts = iso_ms(r.get("timestamp"))
        if ts % HOUR:
            raise DataError(f"funding time {ts} is not a whole hour")
        found[ts] = f"{ts},{num(r.get('fundingRate'))},{num(r.get('relativeFundingRate'))}"
    return found


def kraken_funding(ctx: Ctx, symbol: str, start: int, end: int) -> list[str]:
    """funding_1h of [start, end): a symbol's rows are read once a run (its files lie side by side
    in the
    manifest; the last two symbols are kept), so its month and day files cost one call together.
    """
    with ctx.lock:
        got = ctx.kraken_funding.get(symbol)
    if got is None:
        try:
            got = kraken_funding_rows(ctx, symbol)
        except NoData as exc:
            got = exc
        with ctx.lock:
            ctx.kraken_funding[symbol] = got
            while len(ctx.kraken_funding) > KRAKEN_FUNDING_CACHE:
                ctx.kraken_funding.pop(next(iter(ctx.kraken_funding)))
    if isinstance(got, NoData):
        raise NoData(str(got))
    return [got[ts] for ts in sorted(got) if start <= ts < end]


KRAKEN_CANDLE_HEADER = "open_time_ms,open,high,low,close"
KRAKEN_DATASETS = (  # funding first: Kraken serves about one year of it (kr-design U-KR-14)
    RestDs(
        "kraken",
        "funding_1h",
        "funding-1h",
        "funding_time_ms,funding_rate_abs,funding_rate_rel",
        daily_units=True,
        fetch=kraken_funding,
        api="kraken",
    ),
    RestDs(
        "kraken",
        "klines_1m",
        "1m",
        KRAKEN_CANDLE_HEADER + ",volume",
        daily_units=True,
        fetch=kraken_candles("trade", with_volume=True),
        api="kraken",
    ),
    RestDs(
        "kraken",
        "oi_5m",
        "oi-5m",
        "timestamp_ms,oi_open,oi_high,oi_low,oi_close",
        daily_units=True,
        fetch=kraken_analytics("open-interest", 300, ohlc=True),
        api="kraken",
    ),
    RestDs(
        "kraken",
        "liqvol_1h",
        "liqvol-1h",
        "timestamp_ms,liquidation_volume",
        daily_units=True,
        fetch=kraken_analytics("liquidation-volume", 3600, ohlc=False),
        api="kraken",
    ),
    RestDs(
        "kraken",
        "liqvol_1m",
        "liqvol-1m",
        "timestamp_ms,liquidation_volume",
        daily_units=True,
        fetch=kraken_analytics("liquidation-volume", 60, ohlc=False),
        api="kraken",
    ),
    RestDs(
        "kraken",
        "mark_1m",
        "mark-1m",
        KRAKEN_CANDLE_HEADER,
        daily_units=True,
        fetch=kraken_candles("mark", with_volume=False),
        api="kraken",
    ),
    RestDs(
        "kraken",
        "index_1m",
        "index-1m",
        KRAKEN_CANDLE_HEADER,
        daily_units=True,
        fetch=kraken_candles("spot", with_volume=False),
        api="kraken",
    ),
)


def kraken_instruments(ctx: Ctx, expired: bool) -> list[Any]:  # noqa: FBT001 -- Preserve the deployed positional flag ABI.
    data = kraken_get(
        ctx, "/derivatives/api/v3/instruments", {"expired": "true"} if expired else {}, "rest"
    )
    rows = data.get("instruments")
    if not isinstance(rows, list):
        raise DataError("instruments answer has no instruments list")
    return rows


def kraken_top(ctx: Ctx, universe: dict[str, Any]) -> list[str]:
    """The KRAKEN_TOP live crypto PF_ with the largest 24 h volume in USD (tickers volumeQuote)."""
    tickers = kraken_get(ctx, "/derivatives/api/v3/tickers", {}, "rest").get("tickers")
    if not isinstance(tickers, list):
        raise DataError("tickers answer has no tickers list")
    volume: dict[str, float] = {}
    for t in tickers:
        symbol = t.get("symbol") if isinstance(t, dict) else None
        entry = universe.get(symbol) if isinstance(symbol, str) else None
        if entry and entry.get("status") == "live" and entry.get("category") in KRAKEN_CRYPTO:
            volume[cast("str", symbol)] = to_float(t.get("volumeQuote"))
    return sorted(volume, key=lambda s: (-volume[s], s))[:KRAKEN_TOP]


def kraken_cut(ctx: Ctx, symbol: str, entry: dict[str, Any]) -> int | None:
    """Where a delisted symbol's data ends (exclusive, ms): its last funding row + 1 h, else the
    minute
    after its last minute with volume (the last daily candle with volume, then that day's
    minutes); -1
    when it never traded; None when the probe failed (asked again next run). Kraken keeps
    serving flat
    zero-volume candles after a delisting, so the end of the candles says nothing.
    """
    try:
        try:
            rows = kraken_funding_rows(ctx, symbol)
        except NoData:
            rows = {}
        if rows:
            return max(rows) + HOUR
        days = kraken_candles_of(
            ctx,
            "trade",
            symbol,
            "1d",
            DAY,
            day_start(int(entry["opening"])),
            day_start(now_ms()) + DAY,
        )
        traded = [ts for ts, c in days.items() if kraken_volume(c) > 0]
        if not traded:
            return -1
        day = max(traded)
        minutes = kraken_candles_of(ctx, "trade", symbol, "1m", MIN, day, day + DAY)
        traded = [ts for ts, c in minutes.items() if kraken_volume(c) > 0]
        return (max(traded) if traded else day + DAY - MIN) + MIN
    except (ApiError, DataError, KeyError, TypeError, ValueError) as exc:
        log.warning("kraken %s: delisting cut not found: %s", symbol, exc)
        return None


def kraken_universe(ctx: Ctx) -> dict[str, Any]:  # noqa: C901, PLR0912, PLR0915 -- Keep the original atomic archive/recovery boundary.
    """Every PF_ linear perpetual, live and delisted (?expired=true), with its listing time,
    category,
    top flag (once set it stays: the symbol's 1m history is then kept up) and, when delisted,
    its cut. A
    live contract wins over an expired one of the same name. Kept in
    manifests/kraken-universe.json; the
    raw instrument lists of the day go to kraken/instruments/ALL/.
    """
    path = mfile("kraken", "universe", ".json")
    old = load_json(path)
    old = old if isinstance(old, dict) else {}
    found: dict[str, dict[str, Any]] = {}
    for label, expired in (("live", False), ("expired", True)):
        rows = kraken_instruments(ctx, expired)
        save_snapshot("kraken", label, rows)
        for r in rows:
            symbol = r.get("symbol") if isinstance(r, dict) else None
            if (
                not isinstance(symbol, str)
                or not symbol.startswith("PF_")
                or r.get("type") != "flexible_futures"
            ):
                continue
            if not KRAKEN_SYMBOL_RE.fullmatch(symbol):
                log.warning("kraken: symbol %r refused (unexpected shape)", symbol)
                continue
            try:
                opening = iso_ms(r.get("openingDate"))
            except DataError as exc:
                log.warning("kraken %s: refused (openingDate %s)", symbol, exc)
                continue
            gone = expired or r.get("isExpired") is True
            entry: dict[str, Any] = {
                "status": "delisted" if gone else "live",
                "opening": opening,
                "category": str(r.get("category") or ""),
            }
            prev = found.get(symbol)
            if prev is None or (prev["status"] == "delisted" and not gone):
                found[symbol] = entry
            elif gone and prev["status"] == "delisted":
                prev["opening"] = min(prev["opening"], opening)
    universe: dict[str, dict[str, Any]] = {}
    for symbol, entry in found.items():
        prev = cast("dict[str, Any]", old.get(symbol)) if isinstance(old.get(symbol), dict) else {}
        entry["top"] = prev.get("top") is True
        if entry["status"] == "delisted":
            cut = prev.get("cut") if prev.get("status") == "delisted" else None
            entry["cut"] = cut if isinstance(cut, int) else None
        universe[symbol] = entry
    for symbol, old_entry in old.items():
        if (
            symbol not in universe
            and isinstance(old_entry, dict)
            and KRAKEN_SYMBOL_RE.fullmatch(symbol)
        ):
            prev = dict(old_entry)
            if prev.get("status") != "delisted":
                prev |= {"status": "delisted", "cut": None}
                log.warning(
                    "kraken %s: in neither instrument list any more; treated as delisted", symbol
                )
            universe[symbol] = prev
    try:
        top = kraken_top(ctx, universe)
    except (ApiError, DataError) as exc:
        if not any(e.get("top") for e in universe.values()):
            raise
        log.warning("kraken: tickers not read (%s); the top set stays as it was", exc)
        top = []
    for symbol in top:
        if not universe[symbol].get("top"):
            universe[symbol]["top"] = True
            log.info(
                (
                    "kraken %s: in the top set (mark, index and 1m liquidation volume "
                    "from its listing on)"
                ),
                symbol,
            )
    need = sorted(
        s
        for s, e in universe.items()
        if e.get("status") == "delisted" and not isinstance(e.get("cut"), int)
    )
    for symbol in need:
        universe[symbol]["cut"] = kraken_cut(ctx, symbol, universe[symbol])
    write_atomic(path, dump_json(universe))
    live = sum(e.get("status") == "live" for e in universe.values())
    log.info(
        (
            "kraken universe: %d PF_ perpetuals (%d live, %d delisted), %d cry"
            "pto, %d in the top set, %d cuts probed"
        ),
        len(universe),
        live,
        len(universe) - live,
        sum(e.get("category") in KRAKEN_CRYPTO for e in universe.values()),
        sum(e.get("top") is True for e in universe.values()),
        len(need),
    )
    return universe


def kraken_since(today: int) -> int:
    """The day of the first Kraken plan (manifests/kraken-state.json, written once): liquidation
    volume at
    1m for crypto PF_ outside the top set starts there, or at the symbol's listing day when that
    is later.
    The state's other keys (kraken_rps_cap) are kept.
    """
    state = kraken_state()
    if isinstance(state.get("liq1m_from"), int):
        return cast("int", state["liq1m_from"])
    write_atomic(
        mfile("kraken", "state", ".json"), dump_json(state | {"liq1m_from": today, "at": utc_now()})
    )
    return today


def kraken_plans(universe: dict[str, Any], now: int, since: int) -> dict[str, list[dict[str, Any]]]:
    """Every file of every dataset, each row tagged with its stage: "live", or "delisted" (fetched
    after
    every live file, and only once its cut is known).
    """
    today = day_start(now)
    plans: dict[str, list[dict[str, Any]]] = {ds.name: [] for ds in KRAKEN_DATASETS}
    for symbol in sorted(universe):
        entry = universe[symbol]
        opening = entry.get("opening")
        if not isinstance(opening, int) or not KRAKEN_SYMBOL_RE.fullmatch(symbol):
            continue
        stage, end = "live", today
        if entry.get("status") != "live":
            cut = entry.get("cut")
            if not isinstance(cut, int) or cut < 0:
                continue
            stage, end = "delisted", min(today, cut)
        first = day_start(opening)
        crypto = entry.get("category") in KRAKEN_CRYPTO
        top = crypto and entry.get("top") is True
        starts = {
            "funding_1h": max(first, KRAKEN_FUNDING_FROM),
            "klines_1m": first if crypto else None,
            "oi_5m": max(first, KRAKEN_OI_FROM) if crypto else None,
            "liqvol_1h": first if crypto and not top else None,
            "liqvol_1m": (first if top else max(first, since)) if crypto else None,
            "mark_1m": first if top else None,
            "index_1m": first if top or symbol in KRAKEN_INDEX_EXTRA else None,
        }
        for ds in KRAKEN_DATASETS:
            if starts[ds.name] is not None:
                plans[ds.name] += [
                    u | {"stage": stage}
                    for u in plan_units(ds, symbol, cast("int", starts[ds.name]), end, today)
                ]
    return plans


# dataset: (time one request covers, 0: one request a symbol; gzip bytes a row; row step)
KRAKEN_ESTIMATE = {
    "funding_1h": (0, 25, HOUR),
    "klines_1m": (KRAKEN_PAGE * MIN, 22, MIN),
    "oi_5m": (KRAKEN_PAGE * 5 * MIN, 22, 5 * MIN),
    "liqvol_1h": (KRAKEN_PAGE * HOUR, 8, HOUR),
    "liqvol_1m": (KRAKEN_PAGE * MIN, 6, MIN),
    "mark_1m": (KRAKEN_PAGE * MIN, 30, MIN),
    "index_1m": (KRAKEN_PAGE * MIN, 22, MIN),
}


def kraken_estimate(ds: RestDs, rows: list[dict[str, Any]], ledger: Ledger) -> dict[str, Any]:
    """Rough totals for `list`: requests by the pages the fetch walks, disk by rows."""
    window, row_bytes, step = KRAKEN_ESTIMATE[ds.name]
    todo = [r for r in rows if not ledger.get(r["key"])]
    if window:
        requests = sum(max(1, math.ceil((r["end"] - r["start"]) / window)) for r in todo)
    else:
        requests = len({r["symbol"] for r in todo})
    return {
        "files": len(rows),
        "files_to_do": len(todo),
        "delisted_files": sum(r.get("stage") == "delisted" for r in rows),
        "requests_to_do": requests,
        "hours_to_do": round(requests / KRAKEN_RPS / 3600, 1),
        "est_gb": round(sum((r["end"] - r["start"]) // step for r in rows) * row_bytes / 1e9, 2),
    }


def kraken_run(ctx: Ctx, mode: str) -> dict[str, Any]:
    names = [ds.name for ds in KRAKEN_DATASETS]
    plans = last_manifests("kraken", names) if mode == "fetch" else None
    if plans is None:
        try:
            universe = kraken_universe(ctx)
        except (ApiError, DataError) as exc:
            plans = last_manifests("kraken", names) if mode == "sync" else None
            if plans is None:
                raise
            log.warning(
                "kraken: universe refresh failed (%s); this sync works from the last manifests", exc
            )
        else:
            now = now_ms()
            plans = kraken_plans(universe, now, kraken_since(day_start(now)))
            for ds in KRAKEN_DATASETS:
                write_manifest(
                    "kraken",
                    ds.name,
                    plans[ds.name],
                    {"estimate": kraken_estimate(ds, plans[ds.name], Ledger("kraken", ds.name))},
                )
    if mode == "list":
        return {
            ds.name: load_json(mfile("kraken", ds.name, ".summary.json")) for ds in KRAKEN_DATASETS
        }
    counts: dict[str, dict[str, int]] = {ds.name: {} for ds in KRAKEN_DATASETS}
    for stage in KRAKEN_STAGES:
        for ds in KRAKEN_DATASETS:
            rows = [r for r in plans[ds.name] if r.get("stage", "live") == stage]
            for result, n in run_rest(ctx, ds, rows, KRAKEN_WORKERS).items():
                counts[ds.name][result] = counts[ds.name].get(result, 0) + n
    return counts


# ---------------------------------------------------------------- runs, sync and loop


VENUE_RUNS = {"bybit": bybit_run, "okx": okx_run, "kraken": kraken_run}


def run_venue(ctx: Ctx, venue: str, mode: str) -> bool:
    """One venue's list, fetch or sync; True when a fetch or sync pass ended without a failure
    (then
    manifests/<venue>.complete is written). Errors are logged, never raised: the other venues go
    on. A sync
    takes no new file after SYNC_BUDGET_S; a list or fetch has no budget.
    """
    began = CLOCK.mono()
    if mode == "sync":
        with ctx.lock:
            ctx.deadlines[venue] = began + SYNC_BUDGET_S
    try:
        counts = VENUE_RUNS[venue](ctx, mode)
    except Blocked as exc:
        log.error("%s: the venue refuses requests (%s); stopped until the next run", venue, exc)  # noqa: TRY400 -- Preserve the deployed single-line error log contract.
        return False
    except Exception as exc:  # One venue failure must not stop the other or the loop.
        log.exception("%s %s failed: %s: %s", venue, mode, type(exc).__name__, exc)  # noqa: TRY401 -- Preserve the deployed exception log fields.
        return False
    if mode == "list":
        for name, summary in counts.items():
            line = (
                f"{venue} {name}: "
                f"{json.dumps(summary, sort_keys=True) if summary else 'no summary'}"
            )
            log.info(line)
            print(line)  # noqa: T201 -- Standalone CLI/self-check output.
        return True
    bad = {name: {k: v for k, v in c.items() if k not in GOOD} for name, c in counts.items()}
    bad = {name: c for name, c in bad.items() if c}
    log.info(
        "%s %s finished in %.0f s: %s; %d requests, %.2f GB",
        venue,
        mode,
        CLOCK.mono() - began,
        counts,
        ctx.requests.get(venue, 0),
        ctx.bytes.get(venue, 0) / 1e9,
    )
    if bad:
        log.warning("%s %s: not complete: %s (tried again next run)", venue, mode, bad)
        return False
    if not complete_mark(venue).exists():
        write_atomic(
            complete_mark(venue), f"{utc_now()} {json.dumps(counts, sort_keys=True)}\n".encode()
        )
        log.info("%s: complete (%s)", venue, complete_mark(venue).name)
    return True


def run_venues(venues: list[str], mode: str) -> dict[str, bool]:
    """The venues side by side (one thread each, one shared byte cap)."""
    ctx = Ctx()
    results: dict[str, bool] = {}
    threads = [
        threading.Thread(
            target=lambda v=v: results.__setitem__(v, run_venue(ctx, v, mode)), name=f"venue-{v}"
        )
        for v in venues
    ]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    return results


def sync() -> dict[str, bool]:
    """Every enabled venue: a fresh listing (Bybit and Kraken universes, the last OKX days), then
    only the
    files not yet held (new days, a month to seal, anything an earlier run missed).
    """
    log.info("sync starts")
    return run_venues(enabled_venues(), "sync")


def next_sync(now: float) -> float:
    """The next SYNC_AT_UTC after now (epoch seconds)."""
    day = int(now // 86_400) * 86_400
    target = day + SYNC_AT_UTC[0] * 3600 + SYNC_AT_UTC[1] * 60
    return target if target > now else target + 86_400


def loop(work_lock: TextIO) -> None:
    while True:
        delay = SYNC_RETRY_S
        fcntl.flock(work_lock, fcntl.LOCK_EX)  # waits while a fetch holds it
        try:
            write_pid(work_lock)
            if all(sync().values()):
                delay = SYNC_POLL_S
        except Exception as exc:  # The loop must survive a failed pass.  # noqa: BLE001 -- Keep the original loop recovery boundary.
            log.error("sync failed: %s: %s", type(exc).__name__, exc)  # noqa: TRY400 -- Preserve the deployed single-line error log contract.
        finally:
            fcntl.flock(work_lock, fcntl.LOCK_UN)
        CLOCK.sleep(delay)


USAGE = (
    "usage: venues.py list <venue> | fetch <venue> [<venue>] | sync | "
    "loop | --selftest   (venues: bybit, okx, kraken)"
)


def parse_args(argv: list[str]) -> tuple[str, list[str]]:
    if not argv:
        raise SystemExit(USAGE)
    cmd, rest = argv[0], argv[1:]
    if cmd in ("sync", "loop") and not rest:
        return cmd, []
    if cmd == "list" and len(rest) == 1 and rest[0] in VENUES:
        return cmd, rest
    if cmd == "fetch" and rest and all(v in VENUES for v in rest):
        return cmd, list(dict.fromkeys(rest))
    raise SystemExit(USAGE)


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if argv == ["--selftest"]:
        return selftest()
    cmd, venues = parse_args(argv)
    ROOT.mkdir(parents=True, exist_ok=True)
    handler = logging.FileHandler(ROOT / "venues.log")
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(threadName)s %(message)s"))
    log.addHandler(handler)
    log.setLevel(logging.INFO)
    try:
        if cmd == "loop":
            with (ROOT / ".venues-loop.lock").open("a", encoding="utf-8") as single:
                try:
                    fcntl.flock(single, fcntl.LOCK_EX | fcntl.LOCK_NB)
                except BlockingIOError:
                    log.error("another venues loop runs; exiting")  # noqa: TRY400 -- Preserve the deployed single-line error log contract.
                    print("another venues loop runs (it holds .venues-loop.lock)")  # noqa: T201 -- Standalone CLI/self-check output.
                    return 0
                write_pid(single)
                log.info(
                    "loop started: sync now; byte cap %.0f B/s (0=unlimited); "
                    "complete poll %.0f s, incomplete retry %.0f s",
                    RATE_BYTES_S,
                    SYNC_POLL_S,
                    SYNC_RETRY_S,
                )
                with (ROOT / ".venues.lock").open("a", encoding="utf-8") as work:
                    loop(work)
            return 0
        with (ROOT / ".venues.lock").open("a", encoding="utf-8") as lock:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                log.error(  # noqa: TRY400 -- Preserve the deployed single-line error log contract.
                    "another venues process runs (it holds .venues.lock); %s not started", cmd
                )
                print(  # noqa: T201 -- Standalone CLI/self-check output.
                    f"another venues process runs (it holds {ROOT / '.venues.lock'}); "
                    f"{cmd} not started"
                )
                return 0
            write_pid(lock)
            results = sync() if cmd == "sync" else run_venues(venues, cmd)
        print(  # noqa: T201 -- Standalone CLI/self-check output.
            " ".join(
                f"{v}: {'complete' if ok else 'NOT complete (see venues.log)'}"
                for v, ok in results.items()
            )
        )
        return 0 if all(results.values()) else 1
    finally:
        log.removeHandler(handler)
        handler.close()


# ---------------------------------------------------------------- --selftest (offline; the router
# deploy's after-check)


class _SelftestClock(Clock):
    """Time moves only when venues.py sleeps (pacing, pauses): the selftest never really waits."""

    def __init__(self) -> None:
        self.t = 1_792_170_000.0  # 2026-10-16 17:00 UTC
        self.slept: list[float] = []

    def now(self) -> float:
        return self.t

    def mono(self) -> float:
        return self.t

    def sleep(self, seconds: float) -> None:
        if seconds > 0:
            self.t += seconds
            self.slept.append(seconds)


class _SelftestNet:
    """An in-memory futures.kraken.com standing in for transport(): each check queues the answers
    it wants, in
    order; an unexpected request gets a 404.
    """

    def __init__(self) -> None:
        self.queue: list[tuple[int, dict[str, Any], bytes]] = []
        self.urls: list[str] = []
        self.all_urls: list[str] = []

    def reset(self) -> None:
        self.queue, self.urls = [], []

    def __call__(
        self,
        method: str,  # noqa: ARG002 -- Keep the original transport callback ABI.
        url: str,
        headers: dict[str, Any],  # noqa: ARG002 -- Keep the original transport callback ABI.
        timeout: float,  # noqa: ARG002 -- Keep the original transport callback ABI.
        sink: Callable[[bytes], None] | None = None,  # noqa: ARG002 -- Keep the original transport callback ABI.
    ) -> tuple[int, dict[str, Any], bytes]:
        self.urls.append(url)
        self.all_urls.append(url)
        return (
            self.queue.pop(0)
            if self.queue
            else (404, {"content-type": "application/json"}, b'{"status":"NOT_FOUND"}')
        )


def _need(ok: object, what: str) -> None:
    if not ok:
        raise AssertionError(what)


def _answer(obj: object, status: int = 200) -> tuple[int, dict[str, Any], bytes]:
    return status, {"content-type": "application/json"}, json.dumps(obj).encode()


def _plenty(path: Path) -> StatVFS:  # noqa: ARG001 -- Uniform embedded self-check callback ABI.
    class Disk:  # 1000 GB, 800 GB free
        f_frsize, f_blocks, f_bavail = 4096, 1000 * 10**9 // 4096, 800 * 10**9 // 4096

    return Disk


def _st_constants(net: _SelftestNet) -> None:  # noqa: ARG001 -- Uniform embedded self-check callback ABI.
    _need(
        VENUES == ("bybit", "okx", "kraken") and KRAKEN_API == "https://futures.kraken.com",
        "VENUES or KRAKEN_API",
    )
    _need(
        KRAKEN_WORKERS == 1
        and KRAKEN_STOP_AFTER == 2  # noqa: PLR2004 -- Independent literal self-check contract.
        and KRAKEN_BAN_S == 600.0  # noqa: PLR2004 -- Independent literal self-check contract.
        and KRAKEN_RPS_CAP == 1,
        "Kraken pacing constants",
    )
    _need(SYNC_BUDGET_S == 20 * 3600, f"SYNC_BUDGET_S is {SYNC_BUDGET_S}")
    _need(
        (
            RESERVE_SHARE,
            RESERVE_PAUSE_EXTRA,
            RESERVE_RESUME_EXTRA,
            RESERVE_WARN_EXTRA,
            RESERVE_WARN_EVERY_S,
        )
        == (0.10, 20 * 10**9, 30 * 10**9, 60 * 10**9, 86_400.0),
        "reserve thresholds",
    )
    _need(
        KRAKEN_SYMBOL_RE.fullmatch("PF_XBTUSD")
        and not KRAKEN_SYMBOL_RE.fullmatch("PF_XBTUSDT")
        and not KRAKEN_SYMBOL_RE.fullmatch("PF_TSLAxUSD"),
        "KRAKEN_SYMBOL_RE",
    )


def _st_safe_path(net: _SelftestNet) -> None:  # noqa: ARG001 -- Uniform embedded self-check callback ABI.
    key = "kraken/klines_1m/PF_XBTUSD/PF_XBTUSD-1m-2026-09.csv.gz"
    _need(safe_path(key, quiet=True) == ROOT / key, "a kraken key refused")
    for bad in (
        "kraken/../x/y.csv.gz",
        "kraken/a/b",
        "krakenx/a/b/c.csv.gz",
        "/etc/passwd",
        "kraken/klines_1m/PF_X/.hidden",
        "kraken/a b/c/d.csv.gz",
    ):
        _need(safe_path(bad, quiet=True) is None, f"{bad!r} accepted")


def _st_command_line(net: _SelftestNet) -> None:  # noqa: ARG001 -- Uniform embedded self-check callback ABI.
    _need(
        parse_args(["fetch", "kraken", "okx", "kraken"]) == ("fetch", ["kraken", "okx"]),
        "fetch kraken okx",
    )
    _need(
        parse_args(["list", "kraken"]) == ("list", ["kraken"])
        and parse_args(["sync"]) == ("sync", [])
        and parse_args(["loop"]) == ("loop", []),
        "list, sync or loop",
    )
    for bad in (["fetch", "Kraken"], ["list"], ["sync", "x"], ["nope"], []):
        try:
            parse_args(bad)
        except SystemExit:
            continue
        raise AssertionError(f"{bad} accepted")


def _st_shapes(net: _SelftestNet) -> None:  # noqa: ARG001 -- Uniform embedded self-check callback ABI.
    _need(
        kraken_shape_ok({"candles": [], "more_candles": False}, "charts")
        and not kraken_shape_ok({"candles": []}, "charts"),
        "charts shape",
    )
    good = {"result": {"timestamp": [], "data": [], "more": False}, "errors": []}
    _need(
        kraken_shape_ok(good, "analytics")
        and not kraken_shape_ok({"result": {"timestamp": []}, "errors": []}, "analytics"),
        "analytics shape",
    )
    _need(
        kraken_shape_ok({"result": "success"}, "rest")
        and not kraken_shape_ok({"instruments": []}, "rest"),
        "rest shape",
    )
    errors = (
        ({"result": "error", "error": "invalidArgument: symbol"}, "invalidArgument: symbol"),
        (
            {
                "status": "BAD_REQUEST",
                "result": "error",
                "errors": [{"code": 11, "message": "Argument invalid: symbol"}],
            },
            "11: Argument invalid: symbol",
        ),
        (
            {
                "status": "NOT_FOUND",
                "result": "error",
                "errors": [{"code": 0, "message": "404 NOT_FOUND"}],
            },
            "0: 404 NOT_FOUND",
        ),
        ({"status": "NOT_FOUND"}, "NOT_FOUND"),
        (
            {"result": {"timestamp": [], "data": [], "more": False}, "errors": ["unknown market"]},
            "unknown market",
        ),
        ({"result": "success", "tickers": []}, ""),
    )
    for data, want in errors:
        _need(kraken_error(data) == want, f"error text of {data}")


def _st_units(net: _SelftestNet) -> None:
    ctx = Ctx()
    since = 1_792_036_500  # epoch SECONDS, a whole 300 s
    net.queue = [
        _answer(
            {"result": {"timestamp": [], "data": [], "more": True}, "errors": []}
        ),  # an empty window before the data
        _answer(
            {
                "result": {
                    "timestamp": [since + 600_000, since + 600_300],
                    "data": [["1", "2", "0.5", "1.5"], ["1.5", "2", "1", "2"]],
                    "more": False,
                },
                "errors": [],
            }
        ),
    ]
    lines = kraken_analytics("open-interest", 300, ohlc=True)(
        ctx, "PF_XBTUSD", since * 1000, (since + 600_600) * 1000
    )
    _need(
        lines
        == [f"{(since + 600_000) * 1000},1,2,0.5,1.5", f"{(since + 600_300) * 1000},1.5,2,1,2"],
        f"analytics lines {lines}",
    )
    sinces = [
        int(urllib.parse.parse_qs(urllib.parse.urlsplit(u).query)["since"][0]) for u in net.urls
    ]
    _need(sinces == [since, since + 2000 * 300], f"analytics pages {sinces}")
    net.reset()
    t = 1_791_517_920_000
    net.queue = [
        _answer(
            {
                "candles": [
                    {
                        "time": t,
                        "open": "82308",
                        "high": "82308",
                        "low": "82279",
                        "close": "82286",
                        "volume": "0.345",
                    }
                ],
                "more_candles": True,
            }
        ),
        _answer(
            {
                "candles": [
                    {
                        "time": t + MIN,
                        "open": "82286",
                        "high": "82327",
                        "low": "82282",
                        "close": "82327",
                        "volume": "0.5",
                    }
                ],
                "more_candles": False,
            }
        ),
    ]
    lines = kraken_candles("trade", with_volume=True)(ctx, "PF_XBTUSD", t, t + 2 * MIN)
    _need(
        lines == [f"{t},82308,82308,82279,82286,0.345", f"{t + MIN},82286,82327,82282,82327,0.5"],
        f"candle lines {lines}",
    )
    _need(len(net.urls) == 2, "more_candles not followed")  # noqa: PLR2004 -- Independent literal self-check contract.


def _st_funding(net: _SelftestNet) -> None:
    ctx = Ctx()
    net.queue = [
        (
            200,
            {"content-type": "application/json"},
            (
                b'{"result":"success","rates":[{"timestamp":"2025-10-15T08:00:00Z","fundingRate":0.7682762934918249,'
                b'"relativeFundingRate":6.820506944444e-06},{"timestamp":"2025-10-15T09:00:00Z","fundingRate":0E-18,"relativeFundingRate":0E-18}]}'
            ),
        )
    ]
    h8 = 1_760_515_200_000  # 2025-10-15 08:00 UTC
    first = kraken_funding(ctx, "PF_XBTUSD", h8 - 8 * HOUR, h8 + HOUR)
    second = kraken_funding(ctx, "PF_XBTUSD", h8 + HOUR, h8 + DAY)
    _need(
        first == [f"{h8},0.7682762934918249,6.820506944444e-06"]
        and second == [f"{h8 + HOUR},0E-18,0E-18"],
        f"funding lines {first} {second}",
    )
    _need(len(net.urls) == 1, f"{len(net.urls)} funding calls for one symbol")


def _st_strike(net: _SelftestNet) -> None:
    ctx = Ctx()
    page = (
        429,
        {"content-type": "text/html"},
        b"<html><title>Access denied</title><body>error code: 1015</body></html>",
    )
    net.queue = [page, page]
    began = len(cast("_SelftestClock", CLOCK).slept)
    try:
        kraken_get(ctx, "/derivatives/api/v3/tickers", {}, "rest")
    except Blocked:
        pass
    else:
        raise AssertionError("two refusals in a row did not stop Kraken")
    _need(len(net.urls) == 2, f"{len(net.urls)} requests for two refusals")  # noqa: PLR2004 -- Independent literal self-check contract.
    long = [s for s in cast("_SelftestClock", CLOCK).slept[began:] if s > 1.0]
    _need(long == [KRAKEN_BAN_S], f"sleeps {long}: the one 600 s pause and no backoff expected")


def _st_cap_written(net: _SelftestNet) -> None:
    path = mfile("kraken", "state", ".json")
    write_atomic(path, dump_json({"liq1m_from": 1_791_331_200_000, "at": "x"}))
    ctx = Ctx()
    net.queue = [
        (403, {"content-type": "text/html"}, b"Forbidden"),
        _answer({"result": "success", "tickers": []}),
    ]
    kraken_get(ctx, "/derivatives/api/v3/tickers", {}, "rest")
    state = cast("dict[str, Any]", load_json(path) or {})
    _need(state.get("kraken_rps_cap") == 1, f"state {state}")
    _need(state.get("liq1m_from") == 1_791_331_200_000, "the state's other keys lost")  # noqa: PLR2004 -- Independent literal self-check contract.
    _need(
        state.get("kraken_rps_cap_path") == "/derivatives/api/v3/tickers",
        "the refused path not recorded",
    )


def _st_later_run(net: _SelftestNet) -> None:  # noqa: ARG001 -- Uniform embedded self-check callback ABI.
    g = globals()
    path = mfile("kraken", "state", ".json")
    saved = g["KRAKEN_RPS"]
    try:
        g["KRAKEN_RPS"] = 2.0
        path.unlink(missing_ok=True)
        _need(
            Ctx().kraken.pacer.gap == 0.5,  # noqa: PLR2004 -- Independent literal self-check contract.
            "VENUES_KRAKEN_RPS 2 not used without a recorded refusal",
        )
        write_atomic(path, dump_json({"kraken_rps_cap": 1}))
        _need(Ctx().kraken.pacer.gap == 1.0, "a recorded refusal did not cap Kraken at 1 request/s")
    finally:
        g["KRAKEN_RPS"] = saved
        path.unlink(missing_ok=True)


def _st_pid(net: _SelftestNet) -> None:  # noqa: ARG001 -- Uniform embedded self-check callback ABI.
    path = ROOT / "pid-check.lock"
    path.write_text("424242\nleft by an older run\n")
    with path.open("a", encoding="utf-8") as f:  # no flock is taken: the selftest takes no lock
        write_pid(f)
    _need(path.read_text() == f"{os.getpid()}\n", f"lock file holds {path.read_text()!r}")


def _selftest_unit(ds: RestDs) -> dict[str, Any]:
    start = 1_760_486_400_000  # 2025-10-15 00:00 UTC
    return {
        "key": unit_key(ds, "PF_XBTUSD", start, monthly=False),
        "symbol": "PF_XBTUSD",
        "start": start,
        "end": start + DAY,
        "kind": "d",
        "stage": "live",
    }


def _st_budget(net: _SelftestNet) -> None:
    ds = KRAKEN_DATASETS[0]
    row = _selftest_unit(ds)
    ledger = Ledger("kraken", ds.name)
    try:
        ctx = Ctx()
        ctx.deadlines["kraken"] = CLOCK.mono() - 1.0  # a sync whose budget is used up
        _need(
            rest_unit(ctx, ds, ledger, row) == "budget" and not net.urls,
            "a file taken after the budget",
        )
        net.queue = [
            _answer(
                {
                    "result": "success",
                    "rates": [
                        {
                            "timestamp": "2025-10-15T08:00:00Z",
                            "fundingRate": 0.5,
                            "relativeFundingRate": 1e-06,
                        }
                    ],
                }
            )
        ]
        _need(
            rest_unit(Ctx(), ds, ledger, row) == "ok", "a fetch (no budget) did not take the file"
        )
    finally:
        ledger.close()


def _st_reserve(net: _SelftestNet) -> None:
    g = globals()
    free = [125.0]

    def disk(path: Path) -> StatVFS:  # noqa: ARG001 -- Uniform embedded self-check callback ABI.
        class Disk:
            f_frsize, f_blocks, f_bavail = 4096, 1000 * 10**9 // 4096, int(free[0] * 10**9) // 4096

        return Disk

    gaps = ROOT / "venues-gaps.jsonl"
    gaps.unlink(missing_ok=True)
    guard = ReserveGuard(statvfs=disk)
    seen = []
    for f in (125.0, 119.0, 125.0, 130.1):
        free[0] = f
        seen.append(guard.ok())
    _need(seen == [True, False, False, True], f"pause and resume {seen}")
    _need(
        guard.warned is not None, "no daily ERROR (storage governor not built) below 10 % + 60 GB"
    )
    above = ReserveGuard(statvfs=disk)
    free[0] = 161.0
    _need(above.ok() and above.warned is None, "a daily ERROR above 10 % + 60 GB")
    rows = [json.loads(line) for line in gaps.read_text().splitlines()] if gaps.exists() else []
    _need([r.get("reason") for r in rows] == ["disk_reserve"], f"gap rows {rows}")
    free[0] = 100.0
    ds = KRAKEN_DATASETS[0]
    ledger = Ledger("kraken", ds.name)
    saved = g["RESERVE"]
    try:
        g["RESERVE"] = ReserveGuard(statvfs=disk)
        _need(
            rest_unit(
                Ctx(),
                ds,
                ledger,
                _selftest_unit(ds)
                | {
                    "key": unit_key(ds, "PF_ETHUSD", 1_760_486_400_000, monthly=False),
                    "symbol": "PF_ETHUSD",
                },
            )
            == "disk_reserve",
            "a file taken below the reserve",
        )
        _need(not net.urls, "a request spent below the reserve")
    finally:
        g["RESERVE"] = saved
        ledger.close()


def _st_unit_file(net: _SelftestNet) -> None:  # noqa: ARG001 -- Uniform embedded self-check callback ABI.
    ds = KRAKEN_DATASETS[1]
    start = 1_791_331_200_000  # 2026-10-07 00:00 UTC
    row: dict[str, Any] = {
        "key": unit_key(ds, "PF_SELFUSD", start, monthly=False),
        "symbol": "PF_SELFUSD",
        "start": start,
        "end": start + DAY,
        "kind": "d",
    }
    lines = [f"{start + i * MIN},1,2,0.5,1.5,{i}" for i in range(3)]
    dest = cast("Path", safe_path(row["key"], quiet=True))
    _need(dest is not None, "unit key refused")
    ledger = Ledger("kraken", ds.name)
    try:
        write_unit(ds, ledger, row, dest, lines)
        _need(
            read_unit(dest, ds.header, row["start"], row["end"]) == lines, "unit read back differs"
        )
        _need((ledger.get(row["key"]) or {}).get("rows") == 3, "unit not recorded")  # noqa: PLR2004 -- Independent literal self-check contract.
        _need(not list(dest.parent.glob("*.tmp")), "a .tmp file left")
    finally:
        ledger.close()


SELFTEST_CHECKS = (
    (
        (
            "constants: VENUES, KRAKEN_API, KRAKEN_SYMBOL_RE, one Kraken worke"
            "r, stop after 2 refusals, SYNC_BUDGET_S 20 h, reserve 10 % + 20/3"
            "0/60 GB"
        ),
        _st_constants,
    ),
    ("safe_path takes kraken keys and refuses keys that leave ROOT", _st_safe_path),
    (
        "command line: list, fetch, sync and loop take kraken; other words are refused",
        _st_command_line,
    ),
    ("the three Kraken answer shapes and the four error shapes", _st_shapes),
    (
        (
            "analytics SECONDS and candle ms are written as ms; pages follow m"
            "ore and more_candles, an empty window steps 2000 buckets"
        ),
        _st_units,
    ),
    (
        "funding_1h: one call per symbol per run, ISO times to ms, Kraken's number text kept",
        _st_funding,
    ),
    (
        (
            "a 429 with Cloudflare's 1015 page pauses Kraken 600 s with no bac"
            "koff; a second refusal in a row stops Kraken"
        ),
        _st_strike,
    ),
    (
        (
            "a refusal writes kraken_rps_cap = 1 (and the refused path) into t"
            "he archive state, keeping its other keys"
        ),
        _st_cap_written,
    ),
    (
        "a later run paces Kraken at 1 request/s after a refusal, even with VENUES_KRAKEN_RPS 2",
        _st_later_run,
    ),
    ("pid line: a lock file holds the pid of its holder alone", _st_pid),
    ("SYNC_BUDGET_S: a sync pass takes no new file after its budget; a fetch has none", _st_budget),
    (
        (
            "reserve guard: no data file below 10 % + 20 GB free, one disk_res"
            "erve gap row, resumes above 10 % + 30 GB, daily ERROR below 10 % "
            "+ 60 GB"
        ),
        _st_reserve,
    ),
    ("a unit file is written whole, read back and recorded in the ledger", _st_unit_file),
)


def selftest() -> int:
    """Offline self-check for the router deploy (kr-design LA-KR6): every check runs on built-in
    answers in a
    temporary folder, with an in-memory futures.kraken.com, a clock that never waits and any
    real HTTPS
    connection refused. No lock is taken and nothing is written under ROOT. Prints one line per
    check and a
    final "SELFTEST: PASS (n of n checks passed; no network was used)"; exit 0 only when every
    check passed.
    """
    g = globals()
    saved = {name: g[name] for name in ("ROOT", "CLOCK", "transport", "RESERVE", "KRAKEN_RPS")}
    real_connection = http.client.HTTPSConnection
    attempts: list[tuple[Any, ...]] = []

    class NoNetwork:
        def __init__(self, *args: object, **kwargs: object) -> None:
            del kwargs
            attempts.append(args)
            raise OSError("selftest: no network")

    quiet = logging.NullHandler()
    log.addHandler(quiet)
    results: list[tuple[str, bool, str]] = []
    net = _SelftestNet()
    try:
        with tempfile.TemporaryDirectory(prefix="venues-selftest-") as tmp:
            g.update(
                ROOT=Path(tmp) / "archive",
                CLOCK=_SelftestClock(),
                transport=net,
                RESERVE=ReserveGuard(statvfs=_plenty),
            )
            vars(http.client)["HTTPSConnection"] = NoNetwork
            _PARENTS_OK.clear()
            g["ROOT"].mkdir()
            for name, check in SELFTEST_CHECKS:
                net.reset()
                try:
                    check(net)
                except (Exception, SystemExit) as exc:  # noqa: BLE001 - a broken check is a FAIL line, never a crash
                    results.append((name, False, f"{type(exc).__name__}: {exc}"))
                else:
                    results.append((name, True, ""))
    finally:
        vars(http.client)["HTTPSConnection"] = real_connection
        g.update(saved)
        _PARENTS_OK.clear()
        log.removeHandler(quiet)
    hosts = {urllib.parse.urlsplit(u).netloc for u in net.all_urls}
    results.append(
        (
            "no network request was attempted (an in-memory futures.kraken.com answered)",
            not attempts and hosts <= {"futures.kraken.com"},
            f"real connections tried: {len(attempts)}; hosts asked: {sorted(hosts)}",
        )
    )
    for name, ok, detail in results:
        print(f"{'PASS' if ok else 'FAIL'}  {name}")  # noqa: T201 -- Standalone CLI/self-check output.
        if not ok and detail:
            print(f"      {detail}")  # noqa: T201 -- Standalone CLI/self-check output.
    failed = sum(1 for _, ok, _ in results if not ok)
    network = (
        "no network was used" if not attempts else "a network request was attempted and refused"
    )
    print(  # noqa: T201 -- Standalone CLI/self-check output.
        f"SELFTEST: {'PASS' if not failed else 'FAIL'} "
        f"({len(results) - failed} of {len(results)} checks passed; {network})"
    )
    return 0 if not failed else 1


if __name__ == "__main__":
    sys.exit(main())
