"""Mirror of Bybit's and OKX's public market history on trader-vps, kept up to date by itself.

The user asked for it on 2026-10-16 ("Bybit وOKX حملها وخلها تتحدث اوتوماتيك"). The data serves ONLY to
check whether patterns found on Binance also hold on two other venues (a pattern that holds on three
venues is less likely to be luck). No account, no key, no trading: public keyless reads only, paced far
below each venue's documented limit. Research: .cache/venues/bybit-research.md and okx-research.md.

    python -I venues.py list  <venue>             refresh the venue's listing and write its manifests
    python -I venues.py fetch <venue> [<venue>]   download what the manifests list (resumable, verified)
    python -I venues.py sync                      both venues: refresh, then fetch only what is new
    python -I venues.py loop                      sync every day at 16:00 UTC (survives a failed night)

Bybit has no bulk archive of 1-minute candles, so they come from its public REST API v5 (api.bybit.com):
the symbol universe from instruments-info (live AND status=Closed, so delisted contracts are included),
1m klines, funding history and 1h open interest of every USDT linear perpetual. They are written as
gzip CSV files per symbol: one file per complete month, one per complete day of the current month; on the
first sync of a new month the days are sealed into the month's file (from the daily files, REST only for a
missing day) and the daily files go. Every file is complete when it lands (written whole, then renamed)
and is never appended to later.

OKX publishes an official daily all-swap archive found through a JSON listing API
(/api/v5/public/market-data-history): one zip per UTC+8 day with the 1m candles of every perpetual swap,
delisted ones included, and one with the funding rates, from 2021-09-01. The zips are kept as published
and verified against the MD5 the CDN sends (Content-MD5, else a plain ETag). Days without a daily funding
file (2022-01 and around) are patched with the monthly per-family funding files. Open interest has no
archive: daily values since 2024-01-01 and hourly values from the first sync on come from the REST
endpoint rubik/stat/contracts/open-interest-history (it keeps 1H values for about 60 days only).

Layout: <ROOT>/<venue>/<dataset>/<SYMBOL>/<file> (ROOT = $VENUES_ROOT, default /data/archive; OKX's
all-swap files use the folder ALLSWAP, raw instrument snapshots go to <venue>/instruments/ALL/).
Manifests under <ROOT>/manifests/: <venue>-<dataset>.jsonl (every file to have, written atomically before
any download) with a .summary.json (row count, sha256), and <venue>-<dataset>.done.jsonl (one row per
verified file, appended with fsync as each file lands). <venue>.complete is written when a whole pass over
every dataset of the venue ended without a failure. Log: <ROOT>/venues.log. One instance: an fcntl flock on
<ROOT>/.venues.lock (the loop keeps <ROOT>/.venues-loop.lock and takes .venues.lock only while it syncs);
both are separate from the Binance mirror's locks. Keys or paths that would leave ROOT are refused.

Pacing: Bybit 10 requests/s over at most 4 kept-alive connections (documented limit 120/s; HTTP 403 means
over the limit: every Bybit request pauses 15 minutes, a third 403 in a row stops Bybit until the next
run). OKX listing API one call per 1.5 s (limit 2.5/s), OKX REST 4/s (limit 5-10/s), OKX files one at a
time with 0.5 s between them. Backoff with retries on 429, 5xx, timeouts and the venues' rate-limit
codes (Bybit 10006/10018, OKX 50011/50061). All bytes share one cap: $VENUES_MBIT (default 60 Mbit/s).
Stdlib only.
"""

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
import threading
import time
import urllib.parse
import zipfile
import zlib
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(os.environ.get("VENUES_ROOT", "/data/archive"))
RATE_BYTES_S = max(float(os.environ.get("VENUES_MBIT", "60")), 0.1) * 1_000_000 / 8
BYBIT_RPS = float(os.environ.get("VENUES_BYBIT_RPS", "3"))  # gentle: the user chose the slow pace (2026-10-16)
BYBIT_WORKERS = int(os.environ.get("VENUES_BYBIT_WORKERS", "2"))
OKX_RPS = float(os.environ.get("VENUES_OKX_RPS", "4"))
OKX_LIST_PER_S = 1 / 1.5
OKX_FILES_PER_S = 2.0  # one file at a time, 0.5 s between files

VENUES = ("bybit", "okx")


def enabled_venues() -> list[str]:
    """The venues the daily sync and the start script handle: <ROOT>/venues.enabled (one name per line
    or comma separated); OKX only when the file is missing, because Bybit's general terms forbid
    automated downloading (2026-10-16 research) until the user decides."""
    try:
        text = (ROOT / "venues.enabled").read_text(encoding="utf-8")
    except OSError:
        return ["okx"]
    names = [n.strip().lower() for n in text.replace(",", " ").split()]
    return [v for v in VENUES if v in names]


SYNC_AT_UTC = (16, 0)  # Bybit's REST day is final at 00:00 UTC, OKX's day file appears about 23:05 UTC
USER_AGENT = "trader-vps-venues/1 (personal research; python stdlib)"
BYBIT_API = "https://api.bybit.com"
OKX_API = "https://www.okx.com"
API_HEADERS = {"User-Agent": USER_AGENT, "Accept": "application/json", "Accept-Encoding": "gzip"}
FILE_HEADERS = {"User-Agent": USER_AGENT}

MIN = 60_000
HOUR = 3_600_000
DAY = 86_400_000
UTC8 = 8 * HOUR

API_TRIES = 6
FILE_TRIES = 3
BAN_STRIKES = 2  # a third 403/418 in a row stops the venue's run
RECHECK_DAYS = 30  # OKX re-publishes old files (backfill): HEAD every kept file this often, compare ETags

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
    r"https://static\.okx\.com/cdn/okex/traderecords/(?:candlesticks|swaprates)/(?:daily|monthly)/\d{6,8}/"
    r"([A-Za-z0-9._-]+)(?:\?v=\d{1,6})?"
)
OKX_FUNDING_MONTHLY_RE = re.compile(r"([A-Z0-9]{1,30}-USDT-SWAP)-fundingrates-(\d{4}-\d{2})\.zip")

PART_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._#-]{0,150}")
NUM_RE = re.compile(r"-?\d+(?:\.\d+)?(?:[eE][-+]?\d+)?")

log = logging.getLogger("venues")


class DataError(Exception):
    """An answer or a file that does not have the expected shape."""


class ApiError(Exception):
    """A request that failed for good (an error code, retries exhausted)."""

    def __init__(self, message: str, code: str = "") -> None:
        super().__init__(message)
        self.code = code


class NoData(Exception):
    """The venue says the instrument does not exist (any more): nothing can ever be fetched for it."""


class Blocked(Exception):
    """The venue refuses this IP (403/418 again and again): its run stops; the next run tries again."""


class NetError(OSError):
    """A connection or protocol failure (retried)."""


class HttpStatus(Exception):
    def __init__(self, status: int) -> None:
        super().__init__(f"HTTP {status}")
        self.status = status


# ---------------------------------------------------------------- time


class Clock:
    """Wall time, monotonic time and sleep in one place (the tests replace it)."""

    def now(self) -> float:
        return time.time()

    def mono(self) -> float:
        return time.monotonic()

    def sleep(self, seconds: float) -> None:
        if seconds > 0:
            time.sleep(seconds)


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
    year, month = (t.tm_year, t.tm_mon + 1) if t.tm_mon < 12 else (t.tm_year + 1, 1)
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


def day_windows(start: int, end: int):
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
    """A crash leaves the old or the new file, never a torn one: .tmp, fsync, rename, folder fsync."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    with open(tmp, "wb") as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)
    fsync_dir(path.parent)


def file_size(path: Path | None) -> int:
    try:
        return path.stat().st_size if path is not None else -1
    except OSError:
        return -1


def load_json(path: Path):
    try:
        return json.loads(path.read_bytes())
    except (OSError, ValueError):
        return None


def dump_json(obj) -> bytes:
    return json.dumps(obj, sort_keys=True, indent=1).encode()


_PARENTS_OK: dict[Path, bool] = {}


def safe_path(key: str, quiet: bool = False) -> Path | None:
    """The local path of a key <venue>/<dataset>/<SYMBOL>/<file>; None (with a warning) for a key of
    another shape or one whose path would resolve outside ROOT."""
    parts = key.split("/") if isinstance(key, str) else []
    if len(parts) != 4 or parts[0] not in VENUES or not all(PART_RE.fullmatch(p) and ".." not in p for p in parts):
        if not quiet:
            log.warning("refused key %r: not <venue>/<dataset>/<SYMBOL>/<file> with plain names", key)
        return None
    dest = ROOT.joinpath(*parts)
    ok = _PARENTS_OK.get(dest.parent)
    if ok is None:
        ok = dest.parent.resolve().is_relative_to(ROOT.resolve())
        if ok and len(_PARENTS_OK) < 100_000 and dest.parent.is_dir():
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


def rows_bytes(rows: list[dict]) -> bytes:
    return "".join(json.dumps(r, sort_keys=True, separators=(",", ":")) + "\n" for r in rows).encode()


def write_manifest(venue: str, dataset: str, rows: list[dict], extra: dict | None = None) -> None:
    """The manifest (every file the dataset should have) and its summary, each written atomically. A
    crash between the two leaves a summary that does not match: the manifest is then built again."""
    data = rows_bytes(rows)
    write_atomic(mfile(venue, dataset, ".jsonl"), data)
    summary = {"venue": venue, "dataset": dataset, "rows": len(rows), "sha256": hashlib.sha256(data).hexdigest(), "built_at": utc_now()}
    summary |= extra or {}
    write_atomic(mfile(venue, dataset, ".summary.json"), dump_json(summary))


def read_manifest(venue: str, dataset: str) -> list[dict] | None:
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
        not isinstance(summary, dict) or rows is None or summary.get("rows") != len(rows)
        or summary.get("sha256") != hashlib.sha256(data).hexdigest() or not all(isinstance(r, dict) and "key" in r for r in rows)
    ):
        log.warning("%s does not match its summary; building it again", path.name)
        return None
    return rows


class Ledger:
    """manifests/<venue>-<dataset>.done.jsonl: one row per verified file, appended with fsync as each
    file lands (the last row of a key wins). A torn last line (a crash while appending) is cut off on
    load; compact() keeps only the rows whose file still exists."""

    def __init__(self, venue: str, dataset: str) -> None:
        self.path = mfile(venue, dataset, ".done.jsonl")
        self.rows: dict[str, dict] = {}
        self.lock = threading.Lock()
        self.fh = None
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

    def get(self, key: str) -> dict | None:
        return self.rows.get(key)

    def add(self, rec: dict) -> None:
        line = (json.dumps(rec, sort_keys=True, separators=(",", ":")) + "\n").encode()
        with self.lock:
            if self.fh is None:
                self.path.parent.mkdir(parents=True, exist_ok=True)
                self.fh = open(self.path, "ab")  # noqa: SIM115 - kept open for the pass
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


def transport(method: str, url: str, headers: dict, timeout: float, sink=None) -> tuple[int, dict, bytes]:
    """One HTTPS request on this thread's kept-alive connection to the host: (status, lower-case
    headers, body). With sink, a 200 body is handed to sink(chunk) piece by piece instead (body b"").
    A kept connection that the server closed meanwhile is opened again once."""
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
            elif sink is not None and resp.status == 200:
                while chunk := resp.read(256 * 1024):
                    sink(chunk)
            else:
                body = resp.read()
            if resp.will_close:
                conn.close()
                conns.pop(parts.netloc, None)
            return resp.status, got, body
        except (OSError, http.client.HTTPException) as exc:
            conn.close()
            conns.pop(parts.netloc, None)
            if reused and isinstance(exc, (http.client.RemoteDisconnected, ConnectionResetError, BrokenPipeError)):
                continue
            raise NetError(f"{type(exc).__name__}: {exc}") from None
    raise NetError(f"connection lost twice: {url}")


class Bucket:
    """One byte-rate cap shared by every download of both venues (debt-based, so any chunk size works)."""

    def __init__(self, rate: float) -> None:
        self.rate = max(rate, 1.0)
        self.tokens = self.rate
        self.t: float | None = None
        self.lock = threading.Lock()

    def take(self, n: int) -> None:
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
    """Requests to one host family spaced at least 1/per_second apart, across threads. ban() pauses them
    all; a ban while one is in force counts once; more than BAN_STRIKES bans in a row block the venue."""

    def __init__(self, name: str, per_second: float) -> None:
        self.name = name
        self.gap = 1.0 / per_second
        self.next = 0.0
        self.pause_until = 0.0
        self.strikes = 0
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
            if self.strikes > BAN_STRIKES:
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
    rate_codes: frozenset
    ban_s: float
    backoff_s: float


class Ctx:
    """What one run shares: the byte cap, the pacers and the request counters."""

    def __init__(self) -> None:
        self.bucket = Bucket(RATE_BYTES_S)
        self.bybit = Api("bybit", BYBIT_API, Pacer("bybit", BYBIT_RPS), "retCode", "retMsg", frozenset({"10006", "10018"}), 900.0, 2.0)
        self.okx_list = Api("okx", OKX_API, Pacer("okx-listing", OKX_LIST_PER_S), "code", "msg", frozenset({"50011", "50061"}), 300.0, 10.0)
        self.okx_rest = Api("okx", OKX_API, Pacer("okx-rest", OKX_RPS), "code", "msg", frozenset({"50011", "50061"}), 300.0, 10.0)
        self.okx_files = Pacer("okx-files", OKX_FILES_PER_S)
        self.lock = threading.Lock()
        self.requests: dict[str, int] = {}
        self.bytes: dict[str, int] = {}

    def count(self, venue: str, nbytes: int = 0, request: bool = True) -> None:
        with self.lock:
            self.requests[venue] = self.requests.get(venue, 0) + int(request)
            self.bytes[venue] = self.bytes.get(venue, 0) + nbytes


def backoff(attempt: int, base: float) -> None:
    CLOCK.sleep(min(600.0, base * 2**attempt) * random.uniform(1.0, 1.25))


def api_get(ctx: Ctx, api: Api, path: str, params: dict) -> dict:
    """GET a public JSON endpoint: paced, retried with backoff on timeouts, 429, 5xx and rate-limit codes;
    403/418 pause every request of the venue (Blocked after BAN_STRIKES). Raises ApiError when the venue
    answers with an error code (not retried) or every try failed."""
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
            log.warning("%s: HTTP %d (over the limit or this IP refused); %s requests pause %.0f min", api.venue, status, api.pacer.name, api.ban_s / 60)
            api.pacer.ban(api.ban_s)
            continue
        if status == 429 or status >= 500:
            problem = f"HTTP {status}"
            backoff(attempt, api.backoff_s)
            continue
        if status != 200:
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


def num(value) -> str:
    text = str(value)
    if not NUM_RE.fullmatch(text):
        raise DataError(f"not a number: {text[:40]!r}")
    return text


def stamp_of(value) -> int:
    text = str(value)
    if not text.isascii() or not text.isdigit() or len(text) > 15:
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
    fetch: object  # fetch(ctx, symbol, start, end) -> csv lines, ascending, inside [start, end)
    api: str  # Ctx attribute of the API it uses
    reach_days: int = 0  # the venue keeps only this many days (0: everything)


def unit_key(ds: RestDs, symbol: str, ms: int, monthly: bool) -> str:
    return f"{ds.venue}/{ds.name}/{symbol}/{symbol}-{ds.tag}-{ym(ms) if monthly else ymd(ms)}.csv.gz"


def plan_units(ds: RestDs, symbol: str, first: int, end: int, today: int) -> list[dict]:
    """The files of one symbol: a file per complete month of [first, end), and (when the dataset keeps
    them) a file per day of the current month. end is at most today 00:00 UTC (complete days only)."""
    units = []
    end = min(end, today)
    current = month_start(today)
    m = month_start(first)
    while m < end:
        m_end = next_month(m)
        s, e = max(first, m), min(end, m_end)
        if s < e:
            if m_end <= current:
                units.append({"key": unit_key(ds, symbol, m, True), "symbol": symbol, "start": s, "end": e, "kind": "m"})
            elif ds.daily_units:
                units += [
                    {"key": unit_key(ds, symbol, d, False), "symbol": symbol, "start": ws, "end": we, "kind": "d"}
                    for d, ws, we in day_windows(s, e)
                ]
        m = m_end
    return units


def read_unit(path: Path, header: str, start: int, end: int) -> list[str]:
    """Every data line of a unit file, checked: the gzip stream, the header, the column count and the
    timestamps (strictly increasing, inside [start, end)); this covers the parse check of the first and
    the last line."""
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


def write_unit(ds: RestDs, ledger: Ledger, row: dict, dest: Path, lines: list[str], note: str = "") -> None:
    """Write a unit file whole (atomically), read it back through the parse check, then record it."""
    data = gzip.compress((ds.header + "\n" + "".join(line + "\n" for line in lines)).encode("ascii"), 6, mtime=0)
    write_atomic(dest, data)
    back = read_unit(dest, ds.header, row["start"], row["end"])
    if len(back) != len(lines):
        raise DataError(f"{dest.name}: read back {len(back)} rows, wrote {len(lines)}")
    record_unit(ledger, row, data, lines, note)


def record_unit(ledger: Ledger, row: dict, data: bytes, lines: list[str], note: str = "") -> None:
    rec = {
        "key": row["key"], "start": row["start"], "end": row["end"], "rows": len(lines), "bytes": len(data),
        "first": int(lines[0].split(",", 1)[0]) if lines else None,
        "last": int(lines[-1].split(",", 1)[0]) if lines else None,
        "sha256": hashlib.sha256(data).hexdigest(), "at": utc_now(),
    }
    if note:
        rec["note"] = note
    ledger.add(rec)


def drop_dailies(ds: RestDs, row: dict) -> int:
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


def month_lines(ctx: Ctx, ds: RestDs, ledger: Ledger, row: dict) -> tuple[list[str], int]:
    """The lines of a month: from the verified daily files of that month where they exist, from REST for
    the other days; the whole month from REST in one walk when no daily file exists. Returns the lines and
    the number of daily files used."""
    days = list(day_windows(row["start"], row["end"])) if ds.daily_units else []
    held: dict[int, list[str]] = {}
    for d, s, e in days:
        key = unit_key(ds, row["symbol"], d, False)
        rec, path = ledger.get(key), safe_path(key, quiet=True)
        if rec and rec.get("start") == s and rec.get("end") == e and file_size(path) == rec.get("bytes"):
            with contextlib.suppress(DataError):
                held[d] = read_unit(path, ds.header, s, e)
    if not held:
        return ds.fetch(ctx, row["symbol"], row["start"], row["end"]), 0
    lines: list[str] = []
    for d, s, e in days:
        lines += held[d] if d in held else ds.fetch(ctx, row["symbol"], s, e)
    return lines, len(held)


def rest_unit(ctx: Ctx, ds: RestDs, ledger: Ledger, row: dict) -> str:
    """One unit file: "skip" (recorded, same window, same size), "adopted" (on disk but not recorded,
    e.g. after a crash, and it passes the parse check), "ok", "sealed" (a month built from its daily
    files), "nodata" (the venue says the instrument does not exist), "unreachable" (older than the venue
    keeps), "blocked", "invalid" or "failed"."""
    key, start, end = row.get("key"), row.get("start"), row.get("end")
    dest = safe_path(key)
    if dest is None or not isinstance(start, int) or not isinstance(end, int) or start >= end:
        return "invalid"
    rec = ledger.get(key)
    if rec and rec.get("start") == start and rec.get("end") == end and file_size(dest) == rec.get("bytes"):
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
    """Daily files whose month's file is recorded (left by a crash between the two): deleted; compact()
    then drops their rows."""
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


def tally(counts: dict, result: str) -> None:
    counts[result] = counts.get(result, 0) + 1


def run_rest(ctx: Ctx, ds: RestDs, rows: list[dict], workers: int) -> dict[str, int]:
    ledger = Ledger(ds.venue, ds.name)
    counts: dict[str, int] = {}
    began = last_note = CLOCK.mono()
    try:
        with ThreadPoolExecutor(max(1, workers)) as pool:
            for i, result in enumerate(pool.map(lambda r: rest_unit(ctx, ds, ledger, r), rows), 1):
                tally(counts, result)
                if i == len(rows) or CLOCK.mono() - last_note > 120:
                    last_note = CLOCK.mono()
                    log.info("%s %s: %d/%d files %s, %d requests, %.0f s", ds.venue, ds.name, i, len(rows), counts, ctx.requests.get(ds.venue, 0), last_note - began)
    finally:
        if ds.daily_units:
            drop_sealed_dailies(ledger)
        ledger.compact()
    if counts.get("blocked"):
        raise Blocked(f"{ds.venue} {ds.name}: {counts['blocked']} files not fetched")
    return counts


def result_list(data: dict) -> list:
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
        params = {"category": "linear", "symbol": symbol, "interval": "1", "start": t, "end": we - 1, "limit": 1000}
        for r in result_list(api_get(ctx, ctx.bybit, "/v5/market/kline", params)):
            if not isinstance(r, list) or len(r) != 7:
                raise DataError(f"kline row {str(r)[:80]}")
            ts = stamp_of(r[0])
            if ts % MIN:
                raise DataError(f"kline time {ts} is not a whole minute")
            if t <= ts < we:
                found[ts] = ",".join([str(ts)] + [num(v) for v in r[1:]])
        t = we
    return lines_of(found)


def bybit_funding(ctx: Ctx, symbol: str, start: int, end: int) -> list[str]:
    """Funding of [start, end), paged backwards with endTime only (200 rows a page, newest first)."""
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
        if len(page) < 200 or oldest is None or oldest <= start:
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
        params = {"category": "linear", "symbol": symbol, "intervalTime": "1h", "startTime": t, "endTime": we - 1, "limit": 200}
        for r in result_list(api_get(ctx, ctx.bybit, "/v5/market/open-interest", params)):
            if not isinstance(r, dict):
                raise DataError(f"open-interest row {str(r)[:80]}")
            ts = stamp_of(r.get("timestamp"))
            single = r.get("singleOpenInterest")
            if t <= ts < we:
                found[ts] = f"{ts},{num(r.get('openInterest'))},{num(single) if single not in (None, '') else ''}"
        t = we
    return lines_of(found)


BYBIT_DATASETS = (
    RestDs("bybit", "klines_1m", "1m", "open_time_ms,open,high,low,close,volume,turnover", True, bybit_klines, "bybit"),
    RestDs("bybit", "funding", "funding", "funding_time_ms,funding_rate", True, bybit_funding, "bybit"),
    RestDs("bybit", "open_interest_1h", "oi-1h", "timestamp_ms,open_interest,single_open_interest", True, bybit_oi, "bybit"),
)


def save_snapshot(venue: str, label: str, rows: list) -> None:
    """The raw instrument list of the day (delistings and renames stay reproducible)."""
    key = f"{venue}/instruments/ALL/instruments-{label}-{ymd(now_ms())}.json.gz"
    dest = safe_path(key)
    if dest is not None:
        body = json.dumps({"fetched_at": utc_now(), "status": label, "list": rows}, sort_keys=True).encode()
        write_atomic(dest, gzip.compress(body, 6, mtime=0))


def bybit_instruments(ctx: Ctx, status: str) -> list:
    rows: list = []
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


def int_or_zero(value) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return 0


def bybit_probe(ctx: Ctx, symbol: str, entry: dict) -> int | None:
    """The first 1m kline of a symbol (old contracts carry a placeholder launchTime). kline with only
    start returns the first rows from start on; a second call checks that nothing older exists. None: no
    candle yet (asked again next run); -1: a delisted symbol without any candle."""
    launch = entry.get("launch") or 0
    start = launch if launch >= BYBIT_EARLIEST else BYBIT_PROBE_FROM
    try:
        base = {"category": "linear", "symbol": symbol, "interval": "1"}
        rows = result_list(api_get(ctx, ctx.bybit, "/v5/market/kline", base | {"start": start, "limit": 1}))
        if not rows:
            return -1 if entry["status"] == "Closed" else None
        first = min(stamp_of(r[0]) for r in rows)
        older = result_list(api_get(ctx, ctx.bybit, "/v5/market/kline", base | {"start": first - 1000 * MIN, "end": first - 1, "limit": 1000}))
        if older:
            fallback = month_start(max(start, BYBIT_EARLIEST))
            log.warning("bybit %s: first-candle probe not confirmed (older rows exist); starting at %s", symbol, ymd(fallback))
            return fallback
        if entry["status"] == "Closed" and entry.get("delivery") and first >= entry["delivery"]:
            return -1
        return first
    except (ApiError, DataError, IndexError, TypeError) as exc:
        log.warning("bybit %s: first-candle probe failed: %s", symbol, exc)
        return None


def bybit_universe(ctx: Ctx) -> dict:
    """Every USDT linear perpetual, live (Trading) and delisted (status=Closed), with its first candle.
    A live contract wins over an old closed one of the same name. Kept in manifests/bybit-universe.json."""
    path = mfile("bybit", "universe", ".json")
    old = load_json(path)
    old = old if isinstance(old, dict) else {}
    found: dict[str, dict] = {}
    for label, status in (("Trading", ""), ("Closed", "Closed"), ("PreLaunch", "PreLaunch")):
        rows = bybit_instruments(ctx, status)
        save_snapshot("bybit", label, rows)
        for r in rows:
            if not isinstance(r, dict) or r.get("contractType") != "LinearPerpetual" or r.get("quoteCoin") != "USDT":
                continue
            if r.get("status") not in BYBIT_KEEP_STATUS:
                continue
            symbol = r.get("symbol")
            if not isinstance(symbol, str) or not BYBIT_SYMBOL_RE.fullmatch(symbol):
                log.warning("bybit: symbol %r refused (unexpected shape)", symbol)
                continue
            closed = r.get("status") == "Closed"
            entry = {
                "status": "Closed" if closed else "Trading", "launch": int_or_zero(r.get("launchTime")),
                "delivery": int_or_zero(r.get("deliveryTime")) if closed else 0, "symbolType": str(r.get("symbolType") or ""),
            }
            prev = found.get(symbol)
            if prev is None or (prev["status"] == "Closed" and not closed):
                found[symbol] = entry
            elif closed and prev["status"] == "Closed":
                prev["delivery"] = max(prev["delivery"], entry["delivery"])
    today = day_start(now_ms())
    universe: dict[str, dict] = {}
    for symbol, entry in found.items():
        prev = old.get(symbol) if isinstance(old.get(symbol), dict) else {}
        entry["first"] = prev.get("first")
        universe[symbol] = entry
    for symbol, prev in old.items():
        if symbol not in universe and isinstance(prev, dict) and BYBIT_SYMBOL_RE.fullmatch(symbol):
            prev = dict(prev)
            if prev.get("status") == "Trading":
                prev |= {"status": "Closed", "delivery": today}
                log.warning("bybit %s: no longer listed; treated as delisted today", symbol)
            universe[symbol] = prev
    need = sorted(s for s, e in universe.items() if not isinstance(e.get("first"), int))
    with ThreadPoolExecutor(max(1, BYBIT_WORKERS)) as pool:
        for symbol, first in zip(need, pool.map(lambda s: bybit_probe(ctx, s, universe[s]), need)):
            universe[symbol]["first"] = first
    write_atomic(path, dump_json(universe))
    live = sum(e["status"] == "Trading" for e in universe.values())
    log.info("bybit universe: %d USDT perpetuals (%d live, %d delisted), %d probed", len(universe), live, len(universe) - live, len(need))
    return universe


def bybit_plans(universe: dict, now: int) -> dict[str, list[dict]]:
    """Every file of every dataset; delisted symbols first (they never change), then live ones."""
    today = day_start(now)
    plans: dict[str, list[dict]] = {ds.name: [] for ds in BYBIT_DATASETS}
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


def rest_estimate(ds: RestDs, rows: list[dict], ledger: Ledger, rps: float) -> dict:
    """Rough totals for `list`: requests by the windows the fetch walks, disk by rows (20 B a 1m row)."""
    per = {"1m": (1000 * MIN, 20), "funding": (0, 25), "oi-1h": (200 * HOUR, 12), "oi-1d": (99 * DAY, 15)}.get(ds.tag, (99 * HOUR, 15))
    step = {"1m": MIN, "funding": 8 * HOUR, "oi-1h": HOUR, "oi-1d": DAY}.get(ds.tag, HOUR)
    todo = [r for r in rows if not ledger.get(r["key"])]

    def requests(units: list[dict]) -> int:
        return sum(max(1, math.ceil((r["end"] - r["start"]) / per[0])) if per[0] else 1 for r in units)

    est_rows = sum((r["end"] - r["start"]) // step for r in rows)
    return {
        "files": len(rows), "files_to_do": len(todo), "requests_to_do": requests(todo),
        "hours_to_do": round(requests(todo) / rps / 3600, 1), "est_gb": round(est_rows * per[1] / 1e9, 2),
    }


def last_manifests(venue: str, names: list[str]) -> dict[str, list[dict]] | None:
    plans = {name: read_manifest(venue, name) for name in names}
    return None if any(rows is None for rows in plans.values()) else plans


def bybit_run(ctx: Ctx, mode: str) -> dict:
    names = [ds.name for ds in BYBIT_DATASETS]
    plans = last_manifests("bybit", names) if mode == "fetch" else None
    if plans is None:
        try:
            universe = bybit_universe(ctx)
        except (ApiError, DataError) as exc:
            plans = last_manifests("bybit", names) if mode == "sync" else None
            if plans is None:
                raise
            log.warning("bybit: universe refresh failed (%s); this sync works from the last manifests", exc)
        else:
            plans = bybit_plans(universe, now_ms())
            for ds in BYBIT_DATASETS:
                ledger = Ledger("bybit", ds.name)
                write_manifest("bybit", ds.name, plans[ds.name], {"estimate": rest_estimate(ds, plans[ds.name], ledger, BYBIT_RPS)})
    if mode == "list":
        return {ds.name: load_json(mfile("bybit", ds.name, ".summary.json")) for ds in BYBIT_DATASETS}
    return {ds.name: run_rest(ctx, ds, plans[ds.name], BYBIT_WORKERS) for ds in BYBIT_DATASETS}


# ---------------------------------------------------------------- OKX


@dataclass(frozen=True)
class ArchiveDs:
    name: str
    module: str  # listing module: 2 = 1m candles, 3 = funding rates
    file_re: re.Pattern
    ncol: int  # csv columns
    time_col: int  # column of the epoch-ms time


OKX_CANDLES = ArchiveDs("candles_1m", "2", re.compile(r"allswap-candlesticks-(\d{4}-\d{2}-\d{2})\.zip"), 10, 8)
OKX_FUNDING = ArchiveDs("funding", "3", re.compile(r"allswap-fundingrates-(\d{4}-\d{2}-\d{2})\.zip"), 3, 2)
OKX_ARCHIVES = (OKX_CANDLES, OKX_FUNDING)


def okx_url_ok(url, filename: str) -> bool:
    found = OKX_URL_RE.fullmatch(url) if isinstance(url, str) else None
    return found is not None and found.group(1) == filename


def okx_parse_listing(data: dict, dataset: str, monthly: bool) -> list[dict]:
    """Rows {key, url, size_mib, period} of a market-data-history answer; entries of another shape, or
    whose URL is not an OKX archive URL ending in the listed file name, are refused."""
    rows = []
    for block in data.get("data") or []:
        for detail in (block.get("details") or []) if isinstance(block, dict) else []:
            for g in (detail.get("groupDetails") or []) if isinstance(detail, dict) else []:
                name, url = (g.get("filename"), g.get("url")) if isinstance(g, dict) else (None, None)
                if monthly:
                    found = OKX_FUNDING_MONTHLY_RE.fullmatch(name or "")
                    folder, period = (found.group(1), found.group(2)) if found else ("", "")
                else:
                    found = (OKX_CANDLES if dataset == "candles_1m" else OKX_FUNDING).file_re.fullmatch(name or "")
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


def okx_list_days(ctx: Ctx, ads: ArchiveDs, first: dt.date, last: dt.date) -> list[dict]:
    """The daily all-swap files of [first, last] (UTC+8 dates), listed 10 days a call."""
    rows: list[dict] = []
    d = first
    while d <= last:
        e = min(d + dt.timedelta(days=9), last)
        params = {"module": ads.module, "instType": "SWAP", "instFamilyList": "ANY", "dateAggrType": "daily", "begin": utc8_ms(d), "end": utc8_ms(e)}
        rows += okx_parse_listing(api_get(ctx, ctx.okx_list, "/api/v5/public/market-data-history", params), ads.name, False)
        d = e + dt.timedelta(days=1)
    return merge_rows([], rows)


def merge_rows(old: list[dict], new: list[dict]) -> list[dict]:
    """Union by key (a new listing wins: its URL may carry a new version), sorted by key."""
    merged = {r["key"]: r for r in old}
    merged |= {r["key"]: r for r in new}
    return [merged[k] for k in sorted(merged)]


def missing_days(rows: list[dict], first: dt.date, last: dt.date) -> list[str]:
    have = {r["period"] for r in rows}
    out, d = [], first
    while d <= last:
        if d.isoformat() not in have:
            out.append(d.isoformat())
        d += dt.timedelta(days=1)
    return out


def md5_wanted(headers: dict) -> tuple[str, str]:
    """(hex md5, source) from Content-MD5 (base64) or else a plain ETag; ("", "none") without either."""
    cm = headers.get("content-md5", "")
    if cm:
        with contextlib.suppress(ValueError):
            raw = base64.b64decode(cm, validate=True)
            if len(raw) == 16:
                return raw.hex(), "content-md5"
    etag = headers.get("etag", "").strip().strip('"')
    if re.fullmatch(r"[0-9A-Fa-f]{32}", etag):
        return etag.lower(), "etag"
    return "", "none"


def check_zip(path: Path, ncol: int, time_col: int) -> int:
    """The zip holds one CSV whose first and last lines have the expected columns (the last one a time
    in epoch ms); reading the member to its end makes zipfile check its CRC. Returns the line count."""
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


def download(ctx: Ctx, url: str, dest: Path, ads_check: tuple[int, int]) -> dict:
    """One archive file to <dest>.part, through the byte cap; verified (Content-Length, the MD5 the CDN
    sends, the zip parse check), then renamed into place. Raises HttpStatus, NetError or DataError."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    part = dest.with_name(dest.name + ".part")
    md5 = hashlib.md5()
    got = [0]
    try:
        with open(part, "wb") as f:

            def sink(chunk: bytes) -> None:
                ctx.bucket.take(len(chunk))
                f.write(chunk)
                md5.update(chunk)
                got[0] += len(chunk)

            status, headers, _ = transport("GET", url, FILE_HEADERS, 120.0, sink)
            ctx.count("okx", got[0])
            if status != 200:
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
            raise DataError(f"{dest.name}: neither a checksum nor a Content-Length to check against")
        check_zip(part, *ads_check)
        os.replace(part, dest)
        fsync_dir(dest.parent)
    finally:
        part.unlink(missing_ok=True)
    return {
        "url": url, "bytes": got[0], "md5": md5.hexdigest(), "checksum": source, "etag": headers.get("etag", "").strip('"'),
        "last_modified": headers.get("last-modified", ""), "at": utc_now(),
    }


def archive_unit(ctx: Ctx, ledger: Ledger, row: dict, check: tuple[int, int], force: bool = False) -> str:
    """One OKX archive file: "skip" (recorded with the same URL and size), "ok", "missing" (listed but
    404), "invalid" or "failed"."""
    key, url = row.get("key"), row.get("url")
    dest = safe_path(key)
    if dest is None or not okx_url_ok(url, dest.name):
        return "invalid"
    rec = ledger.get(key)
    if not force and rec and rec.get("url") == url and file_size(dest) == rec.get("bytes"):
        return "skip"
    problem = ""
    for attempt in range(FILE_TRIES):
        ctx.okx_files.wait()
        try:
            got = download(ctx, url, dest, check)
        except HttpStatus as exc:
            problem = str(exc)
            if exc.status == 404:
                log.warning("okx: %s listed but HTTP 404; asked again next run", key)
                return "missing"
            if exc.status not in (403, 418, 429) and exc.status < 500:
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


def run_archive(ctx: Ctx, dataset: str, rows: list[dict], check: tuple[int, int]) -> dict[str, int]:
    ledger = Ledger("okx", dataset)
    counts: dict[str, int] = {}
    began = last_note = CLOCK.mono()
    try:
        for i, row in enumerate(rows, 1):
            tally(counts, archive_unit(ctx, ledger, row, check))
            if i == len(rows) or CLOCK.mono() - last_note > 120:
                last_note = CLOCK.mono()
                log.info("okx %s: %d/%d files %s, %.2f GB so far, %.0f s", dataset, i, len(rows), counts, ctx.bytes.get("okx", 0) / 1e9, last_note - began)
    finally:
        ledger.compact()
    return counts


def okx_recheck(ctx: Ctx, dataset: str, rows: list[dict], check: tuple[int, int]) -> int:
    """OKX regenerates old files (backfill): every RECHECK_DAYS a HEAD of every kept file; a changed ETag
    gets the file again (verified). Returns the number of files fetched again."""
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
            if not rec or not rec.get("etag") or not okx_url_ok(row.get("url"), row["key"].rsplit("/", 1)[-1]):
                continue
            ctx.okx_files.wait()
            try:
                status, headers, _ = transport("HEAD", row["url"], FILE_HEADERS, 30.0)
            except NetError:
                continue
            ctx.count("okx")
            etag = headers.get("etag", "").strip().strip('"')
            if status == 200 and etag and etag.lower() != rec["etag"].lower():
                log.info("okx: %s re-published (ETag %s, kept %s); fetching it again", row["key"], etag, rec["etag"])
                changed += archive_unit(ctx, ledger, row, check, force=True) == "ok"
    finally:
        ledger.compact()
    state[dataset] = now
    write_atomic(path, dump_json(state))
    log.info("okx %s: ETag re-check done, %d files fetched again", dataset, changed)
    return changed


def okx_families(rows: list[dict]) -> set[str] | None:
    """USDT swap families (BTC-USDT) named in the given verified candle files; None while one of them is
    not fetched yet."""
    ledger = Ledger("okx", OKX_CANDLES.name)
    families: set[str] = set()
    for row in rows:
        rec, path = ledger.get(row["key"]), safe_path(row["key"], quiet=True)
        if not rec or file_size(path) != rec.get("bytes"):
            return None
        try:
            with zipfile.ZipFile(path) as z, z.open(z.infolist()[0]) as raw:
                for line in io.TextIOWrapper(raw, encoding="utf-8", errors="replace", newline=""):
                    found = OKX_FAMILY_RE.fullmatch(line.split(",", 1)[0])
                    if found:
                        families.add(found.group(1))
        except (zipfile.BadZipFile, OSError, IndexError, zlib.error) as exc:
            log.warning("okx: %s unreadable for the funding patch: %s", row["key"], exc)
            return None
    return families


def okx_funding_patch(ctx: Ctx, candle_rows: list[dict], funding_rows: list[dict]) -> tuple[list[dict], dict]:
    """Days with a candle file but no daily funding file (2022-01 and around): the monthly per-family
    funding files of those months (only months that ended at least OKX_PUBLISH_LAG_DAYS ago), families
    taken from that month's candle files, 10 per call. A month is listed once: returns the rows and the
    months listed, which the caller records in manifests/okx-funding-patch.json after the rows are in
    the funding manifest (a crash in between lists them again)."""
    state = load_json(mfile("okx", "funding-patch", ".json"))
    state = state if isinstance(state, dict) else {}
    settled = (utc8_today() - dt.timedelta(days=OKX_PUBLISH_LAG_DAYS)).isoformat()[:7]
    funded = {r["period"] for r in funding_rows if "/ALLSWAP/" in r["key"]}
    gaps = sorted({r["period"][:7] for r in candle_rows if r["period"] not in funded and r["period"][:7] < settled})
    found: list[dict] = []
    listed: dict[str, dict] = {}
    for month in gaps:
        if month in state:
            continue
        families = okx_families([r for r in candle_rows if r["period"].startswith(month)])
        if families is None:
            log.info("okx funding patch %s: waits for that month's candle files", month)
            continue
        begin = utc8_ms(dt.date(int(month[:4]), int(month[5:7]), 1))
        rows: list[dict] = []
        ordered = sorted(families)
        for i in range(0, len(ordered), 10):
            params = {"module": "3", "instType": "SWAP", "instFamilyList": ",".join(ordered[i:i + 10]), "dateAggrType": "monthly", "begin": begin, "end": begin}
            rows += okx_parse_listing(api_get(ctx, ctx.okx_list, "/api/v5/public/market-data-history", params), OKX_FUNDING.name, True)
        rows = [r for r in rows if r["period"] == month]
        found += rows
        listed[month] = {"families": len(families), "files": len(rows), "listed_at": utc_now()}
        log.info("okx funding patch %s: %d families, %d monthly files", month, len(families), len(rows))
    return found, listed


def okx_oi(period: str, step: int):
    def fetch(ctx: Ctx, inst: str, start: int, end: int) -> list[str]:
        """Open interest of [start, end) in windows of 99 periods (limit 100; begin and end exclusive)."""
        found: dict[int, str] = {}
        t = start
        while t < end:
            we = min(t + 99 * step, end)
            params = {"instId": inst, "period": period, "begin": t - 1, "end": we, "limit": 100}
            try:
                data = api_get(ctx, ctx.okx_rest, "/api/v5/rubik/stat/contracts/open-interest-history", params)
            except ApiError as exc:
                if exc.code == "51001":
                    raise NoData(f"{inst} does not exist (code 51001)") from None
                raise
            page = data.get("data")
            if not isinstance(page, list):
                raise DataError("open-interest answer has no data list")
            for r in page:
                if not isinstance(r, list) or len(r) < 4:
                    raise DataError(f"open-interest row {str(r)[:80]}")
                ts = stamp_of(r[0])
                if t <= ts < we:
                    found[ts] = ",".join([str(ts), num(r[1]), num(r[2]), num(r[3])])
            t = we
        return lines_of(found)

    return fetch


OKX_OI_HEADER = "timestamp_ms,oi_contracts,oi_ccy,oi_usd"
OKX_REST_DATASETS = (
    RestDs("okx", "open_interest_1d", "oi-1d", OKX_OI_HEADER, False, okx_oi("1D", DAY), "okx_rest"),
    RestDs("okx", "open_interest_1h", "oi-1h", OKX_OI_HEADER, True, okx_oi("1H", HOUR), "okx_rest", OKX_OI_1H_REACH_DAYS),
)


def okx_universe(ctx: Ctx) -> dict:
    """Live USDT linear swaps (OKX lists only live ones); an instrument that disappears is kept with the
    day it went. Kept in manifests/okx-universe.json."""
    path = mfile("okx", "universe", ".json")
    old = load_json(path)
    old = old if isinstance(old, dict) else {}
    data = api_get(ctx, ctx.okx_rest, "/api/v5/public/instruments", {"instType": "SWAP"})
    rows = data.get("data") if isinstance(data.get("data"), list) else []
    save_snapshot("okx", "SWAP", rows)
    today = day_start(now_ms())
    universe: dict[str, dict] = {}
    for r in rows:
        if not isinstance(r, dict) or r.get("ctType") != "linear" or r.get("settleCcy") != "USDT" or r.get("state") not in ("live", "suspend"):
            continue
        inst = r.get("instId")
        if not isinstance(inst, str) or not OKX_INST_RE.fullmatch(inst):
            log.warning("okx: instrument %r refused (unexpected shape)", inst)
            continue
        entry = dict(old.get(inst) or {})
        entry.pop("gone", None)
        listed = int_or_zero(r.get("listTime"))
        entry |= {"listTime": listed, "category": str(r.get("instCategory") or ""), "state": r.get("state")}
        entry.setdefault("oi1h_from", max(ceil_to(listed, HOUR), today - OKX_OI_1H_BACK_DAYS * DAY))
        universe[inst] = entry
    for inst, entry in old.items():
        if inst not in universe and isinstance(entry, dict) and OKX_INST_RE.fullmatch(inst):
            universe[inst] = {**entry, "gone": entry.get("gone") or today}
    write_atomic(path, dump_json(universe))
    log.info("okx universe: %d USDT linear swaps (%d no longer listed)", len(universe), sum("gone" in e for e in universe.values()))
    return universe


def okx_oi_plans(universe: dict, now: int) -> dict[str, list[dict]]:
    today = day_start(now)
    plans: dict[str, list[dict]] = {ds.name: [] for ds in OKX_REST_DATASETS}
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


def okx_run(ctx: Ctx, mode: str) -> dict:
    kept = load_json(mfile("okx", "universe", ".json"))
    universe = kept if mode == "fetch" else None
    if not isinstance(universe, dict):
        try:
            universe = okx_universe(ctx)
        except (ApiError, DataError) as exc:
            if mode != "sync" or not isinstance(kept, dict):
                raise
            log.warning("okx: instrument refresh failed (%s); this sync works from the last universe", exc)
            universe = kept
    today8 = utc8_today()
    manifests: dict[str, list[dict]] = {}
    for ads in OKX_ARCHIVES:
        rows = read_manifest("okx", ads.name) if mode != "list" else None
        if rows is None:
            rows = okx_list_days(ctx, ads, OKX_FIRST_DAY, today8)
        elif mode == "sync":
            try:
                rows = merge_rows(rows, okx_list_days(ctx, ads, today8 - dt.timedelta(days=OKX_RECENT_DAYS - 1), today8))
            except (ApiError, DataError) as exc:
                log.warning("okx %s: listing of the recent days failed (%s); this sync works from the last manifest", ads.name, exc)
                manifests[ads.name] = rows
                continue
        else:
            manifests[ads.name] = rows
            continue
        gaps = missing_days([r for r in rows if "ALLSWAP" in r["key"]], OKX_FIRST_DAY, today8 - dt.timedelta(days=OKX_PUBLISH_LAG_DAYS))
        if gaps:
            log.info("okx %s: %d days have no daily file (first %s)", ads.name, len(gaps), gaps[:5])
        mib = sum(r.get("size_mib", 0) for r in rows)
        write_manifest("okx", ads.name, rows, {"est_gb": round(mib * 1_048_576 / 1e9, 2), "days_without_file": gaps})
        manifests[ads.name] = rows
    plans = okx_oi_plans(universe, now_ms())
    for ds in OKX_REST_DATASETS:
        ledger = Ledger("okx", ds.name)
        write_manifest("okx", ds.name, plans[ds.name], {"estimate": rest_estimate(ds, plans[ds.name], ledger, OKX_RPS)})
    if mode == "list":
        names = [a.name for a in OKX_ARCHIVES] + [d.name for d in OKX_REST_DATASETS]
        return {name: load_json(mfile("okx", name, ".summary.json")) for name in names}
    counts = {OKX_CANDLES.name: run_archive(ctx, OKX_CANDLES.name, manifests[OKX_CANDLES.name], (OKX_CANDLES.ncol, OKX_CANDLES.time_col))}
    try:
        patch, listed = okx_funding_patch(ctx, manifests[OKX_CANDLES.name], manifests[OKX_FUNDING.name])
    except (ApiError, DataError) as exc:
        log.warning("okx funding patch: %s; tried again next run", exc)
        patch, listed = [], {}
    if patch:
        manifests[OKX_FUNDING.name] = merge_rows(manifests[OKX_FUNDING.name], patch)
        old = load_json(mfile("okx", OKX_FUNDING.name, ".summary.json")) or {}
        write_manifest("okx", OKX_FUNDING.name, manifests[OKX_FUNDING.name], {k: old[k] for k in ("est_gb", "days_without_file") if k in old})
    if listed:
        path = mfile("okx", "funding-patch", ".json")
        state = load_json(path)
        write_atomic(path, dump_json((state if isinstance(state, dict) else {}) | listed))
    counts[OKX_FUNDING.name] = run_archive(ctx, OKX_FUNDING.name, manifests[OKX_FUNDING.name], (OKX_FUNDING.ncol, OKX_FUNDING.time_col))
    for ads in OKX_ARCHIVES:
        okx_recheck(ctx, ads.name, manifests[ads.name], (ads.ncol, ads.time_col))
    for ds in OKX_REST_DATASETS:
        counts[ds.name] = run_rest(ctx, ds, plans[ds.name], 2)
    return counts


# ---------------------------------------------------------------- runs, sync and loop


def run_venue(ctx: Ctx, venue: str, mode: str) -> bool:
    """One venue's list, fetch or sync; True when a fetch or sync pass ended without a failure (then
    manifests/<venue>.complete is written). Errors are logged, never raised: the other venue goes on."""
    began = CLOCK.mono()
    try:
        counts = bybit_run(ctx, mode) if venue == "bybit" else okx_run(ctx, mode)
    except Blocked as exc:
        log.error("%s: the venue refuses requests (%s); stopped until the next run", venue, exc)
        return False
    except Exception as exc:  # noqa: BLE001 - one venue's failure must not stop the other or the loop
        log.exception("%s %s failed: %s: %s", venue, mode, type(exc).__name__, exc)
        return False
    if mode == "list":
        for name, summary in counts.items():
            line = f"{venue} {name}: {json.dumps(summary, sort_keys=True) if summary else 'no summary'}"
            log.info(line)
            print(line)
        return True
    bad = {name: {k: v for k, v in c.items() if k not in GOOD} for name, c in counts.items()}
    bad = {name: c for name, c in bad.items() if c}
    log.info(
        "%s %s finished in %.0f s: %s; %d requests, %.2f GB", venue, mode, CLOCK.mono() - began, counts,
        ctx.requests.get(venue, 0), ctx.bytes.get(venue, 0) / 1e9,
    )
    if bad:
        log.warning("%s %s: not complete: %s (tried again next run)", venue, mode, bad)
        return False
    if not complete_mark(venue).exists():
        write_atomic(complete_mark(venue), f"{utc_now()} {json.dumps(counts, sort_keys=True)}\n".encode())
        log.info("%s: complete (%s)", venue, complete_mark(venue).name)
    return True


def run_venues(venues: list[str], mode: str) -> dict[str, bool]:
    """The venues side by side (one thread each, one shared byte cap)."""
    ctx = Ctx()
    results: dict[str, bool] = {}
    threads = [threading.Thread(target=lambda v=v: results.__setitem__(v, run_venue(ctx, v, mode)), name=f"venue-{v}") for v in venues]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    return results


def sync() -> dict[str, bool]:
    """Both venues: a fresh listing (Bybit universe, the last OKX days), then only the files not yet
    held (new days, a month to seal, anything an earlier run missed)."""
    log.info("sync starts")
    return run_venues(enabled_venues(), "sync")


def next_sync(now: float) -> float:
    """The next SYNC_AT_UTC after now (epoch seconds)."""
    day = int(now // 86_400) * 86_400
    target = day + SYNC_AT_UTC[0] * 3600 + SYNC_AT_UTC[1] * 60
    return target if target > now else target + 86_400


def loop(work_lock) -> None:
    while True:
        now = CLOCK.now()
        CLOCK.sleep(next_sync(now) - now)
        fcntl.flock(work_lock, fcntl.LOCK_EX)  # waits while a fetch holds it
        try:
            sync()
        except Exception as exc:  # noqa: BLE001 - the loop must survive a failed night
            log.error("sync failed: %s: %s", type(exc).__name__, exc)
        finally:
            fcntl.flock(work_lock, fcntl.LOCK_UN)


USAGE = "usage: venues.py list <venue> | fetch <venue> [<venue>] | sync | loop   (venues: bybit, okx)"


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
    cmd, venues = parse_args(sys.argv[1:] if argv is None else argv)
    ROOT.mkdir(parents=True, exist_ok=True)
    handler = logging.FileHandler(ROOT / "venues.log")
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(threadName)s %(message)s"))
    log.addHandler(handler)
    log.setLevel(logging.INFO)
    try:
        if cmd == "loop":
            with open(ROOT / ".venues-loop.lock", "a") as single:
                try:
                    fcntl.flock(single, fcntl.LOCK_EX | fcntl.LOCK_NB)
                except BlockingIOError:
                    log.error("another venues loop runs; exiting")
                    print("another venues loop runs (it holds .venues-loop.lock)")
                    return 0
                log.info("loop started: sync every day at %02d:%02d UTC", *SYNC_AT_UTC)
                with open(ROOT / ".venues.lock", "a") as work:
                    loop(work)
            return 0
        with open(ROOT / ".venues.lock", "a") as lock:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                log.error("another venues process runs (it holds .venues.lock); %s not started", cmd)
                print(f"another venues process runs (it holds {ROOT / '.venues.lock'}); {cmd} not started")
                return 0
            results = sync() if cmd == "sync" else run_venues(venues, cmd)
        print(" ".join(f"{v}: {'complete' if ok else 'NOT complete (see venues.log)'}" for v, ok in results.items()))
        return 0 if all(results.values()) else 1
    finally:
        log.removeHandler(handler)
        handler.close()


if __name__ == "__main__":
    sys.exit(main())
