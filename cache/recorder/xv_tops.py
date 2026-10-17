"""Cross-venue top-of-book recorder for trader-vps (RC-KR4 of .cache/kr-design/PLAN.md section 6.4, 2026-10-16).

The seconds scale of the price differences between the four exchanges was never measured (PLAN 4.10,
U-KR-23). From now on this records the best bid and ask of the 13 Kraken-floor coins on Binance USD-M,
Bybit linear, OKX swaps and Kraken PF_ perpetuals, for the Lab (SL-C10 arm A, the SL-C7 Kraken arm, SL-C12).
Public data only, no key. Stdlib plus websockets 17.2 (the recorder's pin). It runs beside tape_recorder.py
as its own process with its own lock, and is started by start-recorder.sh.

* Names: the FX-free table NAME_TABLE gives each coin's symbol on each venue. At start every venue's names are
  checked against one public REST snapshot per venue (4 GETs): a symbol is recorded only when its mid, divided
  by its 1000x unit (MULTIPLIERS; 1 for all 13 today), is within 2 % of the median of the other venues' mids.
  USD (Kraken) against USDT (the others) is about 0.1 %, so this check needs no FX. A symbol that fails is
  logged and left out until the next start.
* Streams (each venue on its own connection; reconnect with a doubling pause, 1 s to 60 s):
  - Binance <sym>@bookTicker, combined, on fstream's ROUTED path /public/stream. bookTicker is served on the
    public route only: on /market it is acknowledged and silent (LIVE 2026-10-10; src/trader/adapters/binance/
    stream_names.py ROUTE_RULES; docs/research/binance.md BX-ENV-02). tape_recorder.py's !forceOrder@arr is a
    market-route stream, which is why it uses /market;
  - Bybit orderbook.1.<sym> on wss://stream.bybit.com/v5/public/linear (level-1 frames are snapshots; the
    application ping {"op":"ping"} every 20 s);
  - OKX bbo-tbt on wss://ws.okx.com:443/ws/v5/public (never 8443; the text ping "ping" every 25 s);
  - Kraken book for the 13 PF_ on wss://futures.kraken.com/ws/v1: a local full-depth book per product from
    book_snapshot plus deltas whose seq must step by exactly 1 (no checksum exists). A jump drops that book,
    opens a gap for that symbol and resubscribes that product alone (unsubscribe, subscribe, new snapshot);
    no snapshot within 30 s reconnects the socket. Also Kraken's ticker for PF_USDTUSD on the same socket (no
    extra request): its index, USD per USDT, at most once a second, for the USD/USDT join in later analysis.
  Every connection also pings at the WebSocket level every 20 s, and 90 s without any frame reconnects it.
* Rows: one JSON object per line in /data/tape/xv/YYYY-MM-DD.jsonl (UTC days of the receive time), in write
  order (sort by rt_ns when the exact order matters):
  - top: {"venue", "symbol", "bid", "ask", "bid_qty", "ask_qty", "exchange_ts", "rt_ns"}. Prices and sizes are
    strings: the venue's own text on Binance, Bybit and OKX, Kraken's JSON numbers as Python prints them;
    null for an empty side. Sizes are in the venue's unit: coins on Binance, Bybit and Kraken, CONTRACTS on OKX
    (ctVal coins each, for example 0.01 BTC on BTC-USDT-SWAP). exchange_ts (ms): Binance T, Bybit cts, OKX ts,
    Kraken timestamp. rt_ns: local receive time (time.time_ns) of the message that made the row.
  - index: {"venue": "kraken", "symbol": "PF_USDTUSD", "index", "exchange_ts", "rt_ns"}.
  - gap: {"gap": venue, "symbol": null (the whole venue) or one symbol, "from": ms, "to": ms, "why", "rt_ns"}.
    why "start": from the last record of the previous run (or this start) to the venue's first data;
    "reconnect": from the last frame of the lost connection to the first data of the next one; "seq": a Kraken
    book seq jump, from the last good frame of that book to its new snapshot. A gap still open at a clean stop
    is written with "to" = the stop time. After a gap the next top of each symbol is written even if unchanged.
  A top row is written only when (bid, ask, bid_qty, ask_qty) changed, and at most once per 100 ms per (venue,
  symbol): the first change is written at once, later changes inside the 100 ms are merged and the latest one
  is written when the 100 ms are over (with its own rt_ns). The index row: on change, at most once a second.
* Files: buffered writes, flushed every 50 ms and fsynced at most once a second; a torn last line is cut when
  a day file is opened. Days before the current one are gzipped in a worker thread (.gz.tmp, fsync, read back
  and compared, rename, folder fsync, then the .jsonl goes; the method of tape_recorder.py's LA-2 fix; a .jsonl
  found beside its own .gz is kept, never gzipped over it) and day files older than 90 days are deleted. One instance only: flock on /data/tape/.xv.lock (holds the pid).
  Log: /data/tape/xv.log, with a traffic line every 10 minutes.
"""

import asyncio
import contextlib
import datetime as dt
import gzip
import hashlib
import json
import logging
import logging.handlers
import os
import re
import signal
import statistics
import threading
import time
import urllib.request
import zlib
from collections import deque
from pathlib import Path

try:
    import fcntl
except ImportError:  # the offline tests also run on Windows; the router is Linux
    fcntl = None

import websockets

ROOT = Path(os.environ.get("TAPE_ROOT", "/data/tape"))
FOLDER = "xv"
LOCK_NAME = ".xv.lock"
LOG_NAME = "xv.log"

KEEP_DAYS = 90
TOP_EVERY_NS = 100_000_000  # at most one top row per 100 ms per (venue, symbol)
INDEX_EVERY_NS = 1_000_000_000  # at most one PF_USDTUSD index row per second
FLUSH_EVERY_S = 0.05
FSYNC_EVERY_S = 1.0
MAINTAIN_EVERY_S = 60.0
REPORT_EVERY_S = 600.0
GZIP_LEVEL = 6

PRICE_TOLERANCE = 0.02  # the start check: within 2 % of the other venues' median, after the 1000x units
CHECK_RETRY_S = 60.0
CHECK_MAX_AGE_S = 120.0  # a cached reference snapshot older than this is fetched again
HTTP_TIMEOUT_S = 15.0
USER_AGENT = "trader-vps-xv-tops/1"

SILENCE_S = 90.0
RESYNC_TIMEOUT_S = 30.0
RECONNECT_FIRST_S = 1.0
RECONNECT_MAX_S = 60.0
STABLE_CONNECTION_S = 30.0
WS_OPTIONS = {"open_timeout": 20, "close_timeout": 5, "max_size": 2**22, "ping_interval": 20, "ping_timeout": 20}

VENUES = ("binance", "bybit", "okx", "kraken")
BINANCE_WS = "wss://fstream.binance.com/public/stream?streams="
BYBIT_WS = "wss://stream.bybit.com/v5/public/linear"
OKX_WS = "wss://ws.okx.com:443/ws/v5/public"
KRAKEN_WS = "wss://futures.kraken.com/ws/v1"
KRAKEN_USDT_INDEX = "PF_USDTUSD"
REFERENCE_URLS = {
    "binance": "https://fapi.binance.com/fapi/v1/ticker/bookTicker",
    "bybit": "https://api.bybit.com/v5/market/tickers?category=linear",
    "okx": "https://www.okx.com/api/v5/market/tickers?instType=SWAP",
    "kraken": "https://futures.kraken.com/derivatives/api/v3/tickers",
}

# The FX-free name table: the 13 Kraken-floor coins (PLAN 6.4 RC-KR4) on Binance USD-M, Bybit linear, OKX swap and
# Kraken PF_. Kraken names BTC "XBT" in the symbol (its instruments field base says BTC); every other name follows
# the venue's grammar. Checked live on 2026-10-16 (.cache/kr-design/integration/live/snap_*.json): all 52 exist.
NAME_TABLE: dict[str, dict[str, str]] = {
    coin: dict(zip(VENUES, names, strict=True))
    for coin, *names in (
        ("BTC", "BTCUSDT", "BTCUSDT", "BTC-USDT-SWAP", "PF_XBTUSD"),
        ("ETH", "ETHUSDT", "ETHUSDT", "ETH-USDT-SWAP", "PF_ETHUSD"),
        ("ZEC", "ZECUSDT", "ZECUSDT", "ZEC-USDT-SWAP", "PF_ZECUSD"),
        ("SOL", "SOLUSDT", "SOLUSDT", "SOL-USDT-SWAP", "PF_SOLUSD"),
        ("XRP", "XRPUSDT", "XRPUSDT", "XRP-USDT-SWAP", "PF_XRPUSD"),
        ("NEAR", "NEARUSDT", "NEARUSDT", "NEAR-USDT-SWAP", "PF_NEARUSD"),
        ("HYPE", "HYPEUSDT", "HYPEUSDT", "HYPE-USDT-SWAP", "PF_HYPEUSD"),
        ("DOGE", "DOGEUSDT", "DOGEUSDT", "DOGE-USDT-SWAP", "PF_DOGEUSD"),
        ("STRK", "STRKUSDT", "STRKUSDT", "STRK-USDT-SWAP", "PF_STRKUSD"),
        ("LINK", "LINKUSDT", "LINKUSDT", "LINK-USDT-SWAP", "PF_LINKUSD"),
        ("BNB", "BNBUSDT", "BNBUSDT", "BNB-USDT-SWAP", "PF_BNBUSD"),
        ("TAO", "TAOUSDT", "TAOUSDT", "TAO-USDT-SWAP", "PF_TAOUSD"),
        ("ADA", "ADAUSDT", "ADAUSDT", "ADA-USDT-SWAP", "PF_ADAUSD"),
    )
}
# The 1000x units: (venue, symbol) -> coins per quoted price unit, for a name like ("binance", "1000PEPEUSDT"): 1000.
# None of the 13 has one on any venue today, so the table is empty and every multiplier is 1.
MULTIPLIERS: dict[tuple[str, str], int] = {}

STOPPING = threading.Event()  # set at shutdown: a gzip in the worker thread stops and keeps the plain file
# Plain day files found beside their own .gz. A new run whose wall clock starts behind the last rollover (a power
# cut just after midnight, the clock restored from an earlier save, the first rows before NTP) writes that day
# again; gzipping it would replace the whole archived day with those few rows. Both files are kept instead (the
# reader takes both, the prune removes both), logged once per run.
KEPT_BESIDE_ARCHIVE: set[Path] = set()
COUNTS: dict[str, list[int]] = {venue: [0, 0] for venue in VENUES}  # venue -> [frames, bytes] since the last report

log = logging.getLogger("xv")


class StreamStale(Exception):
    """A connection that must be replaced (a Kraken book that got no new snapshot in time)."""


def now_ns() -> int:
    return time.time_ns()


def now_ms() -> int:
    return now_ns() // 1_000_000


def utc_day(ms: int) -> str:
    return dt.datetime.fromtimestamp(ms / 1000, dt.UTC).strftime("%Y-%m-%d")


def as_int(value: object) -> int | None:
    """An exchange timestamp as an int (OKX sends it as a string); None when it is missing or not a number."""
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    try:
        return int(str(value))
    except ValueError:
        return None


async def wait_stop(stop: asyncio.Event, seconds: float) -> None:
    with contextlib.suppress(asyncio.TimeoutError):
        await asyncio.wait_for(stop.wait(), timeout=max(0.0, seconds))


# ---------------------------------------------------------------------------------------------------------------
# Day files, gzip and prune
# ---------------------------------------------------------------------------------------------------------------

DAY_FILE_RE = re.compile(r"(\d{4}-\d{2}-\d{2})\.jsonl(?:\.gz(?:\.tmp)?)?")


def fsync_dir(folder: Path) -> None:
    if os.name != "posix":  # a folder cannot be opened on Windows (where only the offline tests run)
        return
    fd = os.open(folder, os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def trim_torn_tail(path: Path) -> int:
    """Cut the bytes after the last newline of a day file (a line torn by a crash); returns how many were cut."""
    try:
        size = path.stat().st_size
    except FileNotFoundError:
        return 0
    keep = 0
    with open(path, "r+b") as handle:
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


def gzip_day(path: Path, level: int = GZIP_LEVEL, cancel: threading.Event = STOPPING) -> bool:
    """X.jsonl -> X.jsonl.gz with no window of loss: X.jsonl.gz.tmp, fsync, read back and compare, rename, folder
    fsync, and only then delete X.jsonl. False (X.jsonl kept) when the read-back differs or ``cancel`` is set, and
    when X.jsonl.gz already exists: a finished day is never replaced (see KEPT_BESIDE_ARCHIVE)."""
    target = path.with_name(path.name + ".gz")
    if target.exists():
        if path not in KEPT_BESIDE_ARCHIVE:
            KEPT_BESIDE_ARCHIVE.add(path)
            log.error("%s exists beside %s (written again after its gzip: a start with the clock behind?); both are "
                      "kept, the archive is not replaced", path.name, target.name)
        return False
    trim_torn_tail(path)
    tmp = path.with_name(path.name + ".gz.tmp")
    plain, packed = hashlib.sha256(), hashlib.sha256()
    cancelled = False
    with open(path, "rb") as src, open(tmp, "wb") as raw:
        with gzip.GzipFile(filename=path.name, mode="wb", fileobj=raw, compresslevel=level) as dst:
            while chunk := src.read(1 << 20):
                if cancel.is_set():
                    cancelled = True
                    break
                plain.update(chunk)
                dst.write(chunk)
        raw.flush()
        if not cancelled:
            os.fsync(raw.fileno())
    if cancelled:
        tmp.unlink(missing_ok=True)
        return False
    try:
        with gzip.open(tmp, "rb") as back:
            while chunk := back.read(1 << 20):
                if cancel.is_set():  # the read-back of a large day takes a minute on the router: stop here too
                    cancelled = True
                    break
                packed.update(chunk)
    except (OSError, EOFError, zlib.error) as exc:
        log.error("gzip of %s does not read back (%s: %s); the plain file is kept", path, type(exc).__name__, exc)
        tmp.unlink(missing_ok=True)
        return False
    if cancelled:
        tmp.unlink(missing_ok=True)
        return False
    if packed.digest() != plain.digest():
        log.error("gzip of %s reads back different; the plain file is kept", path)
        tmp.unlink(missing_ok=True)
        return False
    os.replace(tmp, target)
    fsync_dir(path.parent)
    path.unlink()
    return True


def prune(folder: Path, today: dt.date, keep_days: int = KEEP_DAYS) -> list[str]:
    """Delete the day files (.jsonl, .jsonl.gz, .jsonl.gz.tmp) of days more than ``keep_days`` before ``today``;
    any other file is left alone. Returns the names deleted."""
    oldest_kept = (today - dt.timedelta(days=keep_days)).isoformat()
    removed = []
    for path in sorted(folder.iterdir()):
        match = DAY_FILE_RE.fullmatch(path.name)
        if match and match.group(1) < oldest_kept and path.is_file():
            path.unlink()
            removed.append(path.name)
    return removed


def maintain(folder: Path, current_day: str, today: dt.date) -> None:
    """The 90-day prune, then a gzip of every plain day file older than ``current_day`` (the day the writer has
    open, which only ever moves forward, so no file gzipped here is written again)."""
    removed = prune(folder, today)
    if removed:
        log.info("pruned %d day files older than %d days (%s .. %s)", len(removed), KEEP_DAYS, removed[0], removed[-1])
    for path in sorted(folder.glob("*.jsonl")):
        if STOPPING.is_set():
            return
        if DAY_FILE_RE.fullmatch(path.name) and path.stem < current_day:
            try:
                if gzip_day(path):
                    log.info("gzipped %s", path.name)
            except OSError as exc:
                log.error("gzip of %s failed (%s: %s); the plain file is kept", path, type(exc).__name__, exc)
                path.with_name(path.name + ".gz.tmp").unlink(missing_ok=True)


def last_record_ms(folder: Path) -> int | None:
    """The rt_ns (as ms) of the last complete row of the newest day file (.jsonl or .jsonl.gz); an older file is
    read when the newest has none. None when there is no row at all."""
    if not folder.is_dir():
        return None
    for path in sorted(folder.glob("*.jsonl*"), reverse=True):
        if not path.name.endswith((".jsonl", ".jsonl.gz")):
            continue
        try:
            with (gzip.open(path, "rb") if path.name.endswith(".gz") else open(path, "rb")) as handle:
                if not path.name.endswith(".gz"):
                    with contextlib.suppress(OSError):
                        handle.seek(-(1 << 20), os.SEEK_END)
                tail = deque(handle, maxlen=64)
        except (OSError, EOFError, zlib.error) as exc:
            log.warning("%s unreadable: %s: %s", path, type(exc).__name__, exc)
            continue
        for raw in reversed(tail):
            with contextlib.suppress(ValueError, TypeError, KeyError):
                return int(json.loads(raw)["rt_ns"]) // 1_000_000
    return None


class DayFile:
    """The append-only JSONL file of the current UTC day. The day only moves forward: a row stamped with an
    earlier day (a merged row written just after midnight) goes into the current file. Writes are buffered;
    ``sync`` flushes them and fsyncs at most once a second (always on close)."""

    def __init__(self, folder: Path) -> None:
        self.folder = folder
        folder.mkdir(parents=True, exist_ok=True)
        self.day = ""
        self.day_end_ms = 0
        self.handle = None
        self.unflushed = False
        self.unsynced = False
        self.synced = 0.0

    def write(self, line: str, at_ms: int) -> None:
        if self.handle is None or at_ms >= self.day_end_ms:
            self._open(max(utc_day(at_ms), self.day))
        self.handle.write(line + "\n")
        self.unflushed = True

    def _open(self, day: str) -> None:
        self.close()
        self.day = day
        start = dt.datetime.strptime(day, "%Y-%m-%d").replace(tzinfo=dt.UTC)
        self.day_end_ms = int(start.timestamp()) * 1000 + 86_400_000
        path = self.folder / f"{day}.jsonl"
        trim_torn_tail(path)
        self.handle = open(path, "a", encoding="utf-8", newline="")  # noqa: SIM115 - kept open until the day ends

    def sync(self, force: bool = False) -> None:
        if self.handle is None:
            return
        if self.unflushed:
            self.handle.flush()
            self.unflushed = False
            self.unsynced = True
        now = time.monotonic()
        if self.unsynced and (force or now - self.synced >= FSYNC_EVERY_S):
            os.fsync(self.handle.fileno())
            self.synced = now
            self.unsynced = False

    def close(self) -> None:
        if self.handle is not None:
            self.sync(force=True)
            self.handle.close()
            self.handle = None


# ---------------------------------------------------------------------------------------------------------------
# The sink: change filter, conflation and gap rows
# ---------------------------------------------------------------------------------------------------------------


class Sink:
    """Rows in front of the day file. Keys are (venue, symbol, kind) with kind "top" or "index"."""

    def __init__(self, files, top_every_ns: int = TOP_EVERY_NS, index_every_ns: int = INDEX_EVERY_NS) -> None:
        self.files = files
        self.every = {"top": top_every_ns, "index": index_every_ns}
        self.written: dict[tuple, tuple] = {}  # key -> (state, the clock of that write in ns)
        self.pending: dict[tuple, tuple] = {}  # key -> (state, exchange_ts, rt_ns): merged, not yet written
        self.gaps: dict[tuple, tuple] = {}  # (venue, symbol or None) -> (from_ms, why)
        self.rows = 0

    def top(self, venue: str, symbol: str, state: tuple, exchange_ts: int | None, rt_ns: int) -> None:
        """``state`` = (bid, ask, bid_qty, ask_qty) as strings (None for an empty side)."""
        self._offer((venue, symbol, "top"), state, exchange_ts, rt_ns)

    def index(self, venue: str, symbol: str, value: str, exchange_ts: int | None, rt_ns: int) -> None:
        self._offer((venue, symbol, "index"), (value,), exchange_ts, rt_ns)

    def open_gap(self, venue: str, symbol: str | None, from_ms: int, why: str) -> None:
        """The venue (symbol None) or one symbol stopped delivering at ``from_ms``. Merged rows seen before are
        written now; the gap row is written by the next data of that venue or symbol (or at close). The gap is
        registered first, so a failed write of a merged row (a full disk) does not lose it."""
        self.gaps.setdefault((venue, symbol), (from_ms, why))
        for key in [k for k in self.pending if k[0] == venue and (symbol is None or k[1] == symbol)]:
            state, exchange_ts, rt_ns = self.pending.pop(key)
            self._emit(key, state, exchange_ts, rt_ns, rt_ns)

    def _offer(self, key: tuple, state: tuple, exchange_ts: int | None, rt_ns: int) -> None:
        if self.gaps:
            self._close_gaps(key[0], key[1], rt_ns)
        last = self.written.get(key)
        if last is not None and last[0] == state:
            self.pending.pop(key, None)  # back to what is already on disk
            return
        if last is None or not 0 <= rt_ns - last[1] < self.every[key[2]]:  # (a clock stepped back counts as due)
            self.pending.pop(key, None)
            self._emit(key, state, exchange_ts, rt_ns, rt_ns)
        else:
            self.pending[key] = (state, exchange_ts, rt_ns)

    def _close_gaps(self, venue: str, symbol: str, rt_ns: int) -> None:
        for scope in ((venue, None), (venue, symbol)):
            gap = self.gaps.get(scope)
            if gap is None:
                continue
            self._gap_row(scope, gap, rt_ns // 1_000_000, rt_ns)
            del self.gaps[scope]  # only once its row is written: a failed write (a full disk) leaves the gap open
            for key in [k for k in self.written if k[0] == venue and (scope[1] is None or k[1] == scope[1])]:
                del self.written[key]  # the next row of each forgotten key is written even if unchanged

    def flush(self, clock_ns: int) -> None:
        """Write every merged row whose 100 ms (or 1 s) are over, then flush the file."""
        due = []
        for key in self.pending:
            last = self.written.get(key)
            if last is None or not 0 <= clock_ns - last[1] < self.every[key[2]]:
                due.append(key)
        for key in due:
            state, exchange_ts, rt_ns = self.pending.pop(key)
            self._emit(key, state, exchange_ts, rt_ns, clock_ns)
        self.files.sync()

    def close(self, clock_ns: int) -> None:
        """Write what is merged and every gap still open (to = now), then close the file."""
        for key in list(self.pending):
            state, exchange_ts, rt_ns = self.pending.pop(key)
            self._emit(key, state, exchange_ts, rt_ns, clock_ns)
        for scope in list(self.gaps):
            self._gap_row(scope, self.gaps.pop(scope), clock_ns // 1_000_000, clock_ns)
        self.files.close()

    def _emit(self, key: tuple, state: tuple, exchange_ts: int | None, rt_ns: int, clock_ns: int) -> None:
        venue, symbol, kind = key
        if kind == "top":
            bid, ask, bid_qty, ask_qty = state
            row = {"venue": venue, "symbol": symbol, "bid": bid, "ask": ask, "bid_qty": bid_qty, "ask_qty": ask_qty,
                   "exchange_ts": exchange_ts, "rt_ns": rt_ns}
        else:
            row = {"venue": venue, "symbol": symbol, "index": state[0], "exchange_ts": exchange_ts, "rt_ns": rt_ns}
        self.files.write(json.dumps(row, separators=(",", ":")), rt_ns // 1_000_000)
        self.written[key] = (state, clock_ns)
        self.rows += 1

    def _gap_row(self, scope: tuple, gap: tuple, to_ms: int, rt_ns: int) -> None:
        venue, symbol = scope
        from_ms, why = gap
        row = {"gap": venue, "symbol": symbol, "from": from_ms, "to": to_ms, "why": why, "rt_ns": rt_ns}
        self.files.write(json.dumps(row, separators=(",", ":")), to_ms)
        self.rows += 1


# ---------------------------------------------------------------------------------------------------------------
# The four feeds: what to subscribe, and how a frame becomes a top
# ---------------------------------------------------------------------------------------------------------------


def decode(raw: object) -> dict | None:
    """A frame as a JSON object; None for OKX's text "pong" and anything that is not a JSON object."""
    if isinstance(raw, (bytes, bytearray)):
        raw = bytes(raw).decode("utf-8", "replace")
    if not isinstance(raw, str) or raw == "pong":
        return None
    try:
        message = json.loads(raw)
    except ValueError:
        return None
    return message if isinstance(message, dict) else None


def compact(message: dict) -> str:
    return json.dumps(message, separators=(",", ":"))


class BinanceFeed:
    venue = "binance"
    ping_text = None
    ping_every_s = 0.0

    def __init__(self, symbols: list[str]) -> None:
        self.symbols = frozenset(symbols)
        self.url = BINANCE_WS + "/".join(f"{s.lower()}@bookTicker" for s in sorted(self.symbols))

    def subscribe_messages(self) -> list[str]:
        return []  # the streams are named in the URL

    def handle(self, message: dict, rt_ns: int, sink: Sink) -> list[str]:
        data = message.get("data")
        if not isinstance(data, dict) or data.get("e") != "bookTicker" or data.get("s") not in self.symbols:
            return []
        state = (data.get("b"), data.get("a"), data.get("B"), data.get("A"))
        sink.top(self.venue, data["s"], state, as_int(data.get("T") or data.get("E")), rt_ns)
        return []

    def reset(self) -> None:
        pass


class BybitFeed:
    venue = "bybit"
    url = BYBIT_WS
    ping_text = '{"op":"ping"}'
    ping_every_s = 20.0

    def __init__(self, symbols: list[str]) -> None:
        self.symbols = frozenset(symbols)
        self.books: dict[str, tuple[dict, dict]] = {}

    def subscribe_messages(self) -> list[str]:
        topics = [f"orderbook.1.{s}" for s in sorted(self.symbols)]
        return [compact({"op": "subscribe", "req_id": f"xv{i // 10}", "args": topics[i:i + 10]})
                for i in range(0, len(topics), 10)]

    def handle(self, message: dict, rt_ns: int, sink: Sink) -> list[str]:
        topic = message.get("topic")
        if not isinstance(topic, str) or not topic.startswith("orderbook.1."):
            if message.get("success") is False:
                log.warning("bybit: %s refused: %s", message.get("op"), message.get("ret_msg"))
            return []
        data = message.get("data")
        symbol = data.get("s") if isinstance(data, dict) else None
        if symbol not in self.symbols:
            return []
        bids, asks = self.books.setdefault(symbol, ({}, {}))
        if message.get("type") == "snapshot":
            bids.clear()
            asks.clear()
        for side, levels in ((bids, data.get("b")), (asks, data.get("a"))):
            for price, size in levels or ():
                if float(size) == 0:
                    side.pop(price, None)
                else:
                    side[price] = size
        best_bid = max(bids, key=float) if bids else None
        best_ask = min(asks, key=float) if asks else None
        state = (best_bid, best_ask, bids.get(best_bid), asks.get(best_ask))
        sink.top(self.venue, symbol, state, as_int(message.get("cts") or message.get("ts")), rt_ns)
        return []

    def reset(self) -> None:
        self.books.clear()


class OkxFeed:
    venue = "okx"
    url = OKX_WS
    ping_text = "ping"
    ping_every_s = 25.0

    def __init__(self, symbols: list[str]) -> None:
        self.symbols = frozenset(symbols)

    def subscribe_messages(self) -> list[str]:
        args = [{"channel": "bbo-tbt", "instId": s} for s in sorted(self.symbols)]
        return [compact({"id": "xv1", "op": "subscribe", "args": args})]

    def handle(self, message: dict, rt_ns: int, sink: Sink) -> list[str]:
        if message.get("event") in ("error", "notice"):
            log.warning("okx: %s %s: %s", message.get("event"), message.get("code"), message.get("msg"))
            return []
        arg = message.get("arg")
        if not isinstance(arg, dict) or arg.get("channel") != "bbo-tbt" or arg.get("instId") not in self.symbols:
            return []
        for row in message.get("data") or ():
            bids, asks = row.get("bids") or (), row.get("asks") or ()
            state = (bids[0][0] if bids else None, asks[0][0] if asks else None,
                     bids[0][1] if bids else None, asks[0][1] if asks else None)
            sink.top(self.venue, arg["instId"], state, as_int(row.get("ts")), rt_ns)
        return []

    def reset(self) -> None:
        pass


def _number(value: object) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value)


class KrakenBook:
    """One product's full-depth book (price -> qty per side) with its best prices kept up to date."""

    __slots__ = ("bids", "asks", "best_bid", "best_ask", "seq", "last_ms")

    def __init__(self, snapshot: dict, rt_ms: int) -> None:
        self.bids: dict[float, float] = {}
        self.asks: dict[float, float] = {}
        for side, levels in ((self.bids, snapshot.get("bids")), (self.asks, snapshot.get("asks"))):
            for level in levels or ():
                price, qty = _number(level.get("price")), _number(level.get("qty"))
                if price is None or qty is None:
                    raise ValueError("a book_snapshot level is not two numbers")
                if qty > 0:
                    side[price] = qty
        seq = snapshot.get("seq")
        if type(seq) is not int:
            raise ValueError("a book_snapshot without an integer seq")
        self.seq = seq
        self.best_bid = max(self.bids) if self.bids else None
        self.best_ask = min(self.asks) if self.asks else None
        self.last_ms = rt_ms

    def apply(self, side: str, price: float, qty: float) -> None:
        if side == "buy":
            if qty > 0:
                self.bids[price] = qty
                if self.best_bid is None or price > self.best_bid:
                    self.best_bid = price
            elif self.bids.pop(price, None) is not None and price == self.best_bid:
                self.best_bid = max(self.bids) if self.bids else None
        else:
            if qty > 0:
                self.asks[price] = qty
                if self.best_ask is None or price < self.best_ask:
                    self.best_ask = price
            elif self.asks.pop(price, None) is not None and price == self.best_ask:
                self.best_ask = min(self.asks) if self.asks else None

    def top(self) -> tuple:
        bid, ask = self.best_bid, self.best_ask
        return (bid, ask, None if bid is None else self.bids[bid], None if ask is None else self.asks[ask])


class KrakenFeed:
    venue = "kraken"
    url = KRAKEN_WS
    ping_text = None  # WebSocket-level pings (WS_OPTIONS) keep it open; the heartbeat feed proves it alive
    ping_every_s = 0.0

    def __init__(self, symbols: list[str], index_symbol: str | None = KRAKEN_USDT_INDEX, clock=time.monotonic) -> None:
        self.symbols = frozenset(symbols)
        self.index_symbol = index_symbol
        self.clock = clock
        self.books: dict[str, KrakenBook] = {}
        self.tops: dict[str, tuple] = {}
        self.resyncing: dict[str, float] = {}  # product -> clock() when its resubscribe was sent
        self.resyncs = 0
        self.stale = 0

    def subscribe_messages(self) -> list[str]:
        messages = [{"event": "subscribe", "feed": "heartbeat"},
                    {"event": "subscribe", "feed": "book", "product_ids": sorted(self.symbols)}]
        if self.index_symbol:
            messages.append({"event": "subscribe", "feed": "ticker", "product_ids": [self.index_symbol]})
        return [compact(m) for m in messages]

    def handle(self, message: dict, rt_ns: int, sink: Sink) -> list[str]:
        if self.resyncing:
            now = self.clock()
            late = sorted(p for p, sent in self.resyncing.items() if now - sent > RESYNC_TIMEOUT_S)
            if late:
                raise StreamStale(f"no new book_snapshot for {', '.join(late)} within {RESYNC_TIMEOUT_S:.0f} s")
        feed = message.get("feed")
        if feed == "book":
            return self._delta(message, rt_ns, sink)
        if feed == "book_snapshot":
            product = message.get("product_id")
            if product in self.symbols:
                book = KrakenBook(message, rt_ns // 1_000_000)
                self.books[product] = book
                self.resyncing.pop(product, None)
                self.tops.pop(product, None)
                self._publish(product, book, message.get("timestamp"), rt_ns, sink)
            return []
        if feed == "ticker":
            value = _number(message.get("index"))
            if self.index_symbol and message.get("product_id") == self.index_symbol and value is not None:
                sink.index(self.venue, self.index_symbol, str(message["index"]), as_int(message.get("time")), rt_ns)
            return []
        if message.get("event") in ("alert", "error"):  # LIVE answers "alert" where the docs say "error"
            log.warning("kraken: %s: %s", message["event"], message.get("message"))
        return []

    def _delta(self, message: dict, rt_ns: int, sink: Sink) -> list[str]:
        product = message.get("product_id")
        book = self.books.get(product)
        if book is None:
            return []  # not ours, or waiting for its snapshot
        seq = message.get("seq")
        if type(seq) is int and seq <= book.seq:
            self.stale += 1  # a repeat of a frame already applied
            return []
        price, qty, side = _number(message.get("price")), _number(message.get("qty")), message.get("side")
        if type(seq) is not int or seq != book.seq + 1:
            return self._resync(product, book, sink, f"seq {book.seq} then {seq}")
        if price is None or qty is None or side not in ("buy", "sell"):
            return self._resync(product, book, sink, "a malformed delta")
        book.apply(side, price, qty)
        book.seq = seq
        book.last_ms = rt_ns // 1_000_000
        self._publish(product, book, message.get("timestamp"), rt_ns, sink)
        return []

    def _resync(self, product: str, book: KrakenBook, sink: Sink, why: str) -> list[str]:
        del self.books[product]
        self.tops.pop(product, None)
        self.resyncing[product] = self.clock()
        self.resyncs += 1
        log.warning("kraken: %s book: %s; resubscribing it", product, why)
        sink.open_gap(self.venue, product, book.last_ms, "seq")
        return [compact({"event": "unsubscribe", "feed": "book", "product_ids": [product]}),
                compact({"event": "subscribe", "feed": "book", "product_ids": [product]})]

    def _publish(self, product: str, book: KrakenBook, timestamp: object, rt_ns: int, sink: Sink) -> None:
        top = book.top()
        if top != self.tops.get(product):
            self.tops[product] = top
            sink.top(self.venue, product, tuple(None if v is None else str(v) for v in top), as_int(timestamp), rt_ns)

    def reset(self) -> None:
        self.books.clear()
        self.tops.clear()
        self.resyncing.clear()


FEEDS = {"binance": BinanceFeed, "bybit": BybitFeed, "okx": OkxFeed, "kraken": KrakenFeed}


# ---------------------------------------------------------------------------------------------------------------
# The start check of the name table
# ---------------------------------------------------------------------------------------------------------------


def _mid(bid: object, ask: object) -> float | None:
    try:
        b, a = float(bid), float(ask)
    except (TypeError, ValueError):
        return None
    return (b + a) / 2 if b > 0 and a > 0 else None


def reference_mids(venue: str, body: object) -> dict[str, float]:
    """symbol -> mid from one venue's all-symbol REST answer; a ValueError for an error answer."""
    if venue == "binance":
        if not isinstance(body, list):
            raise ValueError("binance bookTicker is not a list")
        rows = [(r.get("symbol"), r.get("bidPrice"), r.get("askPrice")) for r in body]
    elif venue == "bybit":
        if body.get("retCode") != 0:
            raise ValueError(f"bybit retCode {body.get('retCode')}: {body.get('retMsg')}")
        rows = [(r.get("symbol"), r.get("bid1Price"), r.get("ask1Price")) for r in body["result"]["list"]]
    elif venue == "okx":
        if body.get("code") != "0":
            raise ValueError(f"okx code {body.get('code')}: {body.get('msg')}")
        rows = [(r.get("instId"), r.get("bidPx"), r.get("askPx")) for r in body["data"]]
    elif venue == "kraken":
        if body.get("result") != "success":
            raise ValueError(f"kraken result {body.get('result')}: {body.get('error') or body.get('errors')}")
        rows = [(r.get("symbol"), r.get("bid"), r.get("ask")) for r in body["tickers"]]
    else:
        raise ValueError(f"unknown venue {venue}")
    mids = {}
    for symbol, bid, ask in rows:
        mid = _mid(bid, ask)
        if isinstance(symbol, str) and mid is not None:
            mids[symbol] = mid
    return mids


def fetch_reference(venue: str) -> dict[str, float]:
    """One keyless public GET (Binance weight 5; one call each on Bybit, OKX and Kraken)."""
    request = urllib.request.Request(REFERENCE_URLS[venue], headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    with urllib.request.urlopen(request, timeout=HTTP_TIMEOUT_S) as response:  # noqa: S310 - fixed https hosts
        return reference_mids(venue, json.loads(response.read()))


def unit_price(venue: str, symbol: str, price: float | None) -> float | None:
    return None if price is None else price / MULTIPLIERS.get((venue, symbol), 1)


def judge(venue: str, own: dict[str, float], others: dict[str, dict[str, float]]) -> tuple[list[str], list[str]]:
    """(accepted symbols of ``venue``, one problem line per refused symbol). A symbol is accepted when its unit
    price is within PRICE_TOLERANCE of the median unit price of the same coin on the other venues."""
    accepted, problems = [], []
    worst = 0.0
    for coin, names in NAME_TABLE.items():
        symbol = names[venue]
        price = unit_price(venue, symbol, own.get(symbol))
        refs = [p for v, mids in others.items() if (p := unit_price(v, names[v], mids.get(names[v]))) is not None]
        if price is None:
            problems.append(f"{symbol}: no price in the venue's list (not listed?)")
        elif not refs:
            problems.append(f"{symbol}: no price of {coin} on another venue to compare with")
        else:
            ratio = price / statistics.median(refs)
            if abs(ratio - 1) > PRICE_TOLERANCE:
                problems.append(f"{symbol}: price ratio {ratio:.4f} against the other venues is outside 2 %")
            else:
                accepted.append(symbol)
                worst = max(worst, abs(ratio - 1))
    log.info("%s: %d of %d names pass the price check (largest deviation %.2f %%)",
             venue, len(accepted), len(NAME_TABLE), 100 * worst)
    for line in problems:
        log.error("%s: %s; not recorded until the next start", venue, line)
    return accepted, problems


class NameCheck:
    """The start check, shared by the four venue tasks: one snapshot per venue (cached for CHECK_MAX_AGE_S), and a
    venue starts as soon as its own snapshot and at least one other venue's are in hand."""

    def __init__(self, fetch=fetch_reference, clock=time.monotonic) -> None:
        self.fetch = fetch
        self.clock = clock
        self.cache: dict[str, tuple[dict[str, float], float]] = {}
        self.lock = asyncio.Lock()

    async def _mids(self, venue: str) -> dict[str, float] | None:
        cached = self.cache.get(venue)
        if cached is not None and self.clock() - cached[1] <= CHECK_MAX_AGE_S:
            return cached[0]
        try:
            mids = await asyncio.to_thread(self.fetch, venue)
        except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
            log.warning("%s: price check snapshot failed: %s: %s", venue, type(exc).__name__, exc)
            return cached[0] if cached is not None else None
        self.cache[venue] = (mids, self.clock())
        return mids

    async def accepted(self, venue: str, stop: asyncio.Event) -> list[str]:
        while not stop.is_set():
            async with self.lock:
                own = await self._mids(venue)
                others = {}
                if own is not None:
                    for other in VENUES:
                        if other != venue and (mids := await self._mids(other)) is not None:
                            others[other] = mids
            if own is not None and others:
                return judge(venue, own, others)[0]
            log.warning("%s: the price check has no %s yet; retry in %.0f s", venue,
                        "own snapshot" if own is None else "snapshot of another venue", CHECK_RETRY_S)
            await wait_stop(stop, CHECK_RETRY_S)
        return []


# ---------------------------------------------------------------------------------------------------------------
# Running a venue
# ---------------------------------------------------------------------------------------------------------------


async def keepalive(ws, feed) -> None:
    """The venue's application ping (Bybit, OKX) every ping_every_s, until the connection ends."""
    with contextlib.suppress(OSError, websockets.WebSocketException):
        while True:
            await asyncio.sleep(feed.ping_every_s)
            await ws.send(feed.ping_text)


async def run_venue(venue: str, check, sink: Sink, stop: asyncio.Event, start_from_ms: int) -> None:
    symbols = await check.accepted(venue, stop)
    if not symbols:
        if not stop.is_set():
            log.error("%s: no name passed the price check; this venue is not recorded until the next start", venue)
        return
    feed = FEEDS[venue](symbols)
    counts = COUNTS.setdefault(venue, [0, 0])
    sink.open_gap(venue, None, start_from_ms, "start")
    backoff = RECONNECT_FIRST_S
    while not stop.is_set():
        last_ms = None
        opened = None
        bad = 0
        try:
            async with websockets.connect(feed.url, **WS_OPTIONS) as ws:
                opened = time.monotonic()
                extensions = None
                with contextlib.suppress(AttributeError, TypeError):
                    extensions = ws.response.headers.get("Sec-WebSocket-Extensions")
                log.info("%s: connected, %d symbols, extensions %s", venue, len(feed.symbols), extensions)
                for text in feed.subscribe_messages():
                    await ws.send(text)
                pinger = asyncio.create_task(keepalive(ws, feed)) if feed.ping_text else None
                try:
                    while not stop.is_set():
                        raw = await asyncio.wait_for(ws.recv(), timeout=SILENCE_S)
                        rt_ns = now_ns()
                        last_ms = rt_ns // 1_000_000
                        counts[0] += 1
                        counts[1] += len(raw)
                        message = decode(raw)
                        if message is None:
                            continue
                        try:
                            outgoing = feed.handle(message, rt_ns, sink)
                        except (ValueError, TypeError, KeyError, IndexError, AttributeError) as exc:
                            bad += 1
                            if bad <= 5 or bad % 1000 == 0:
                                log.warning("%s: frame %d not understood: %s: %s", venue, bad, type(exc).__name__, exc)
                            continue
                        for text in outgoing:
                            await ws.send(text)
                finally:
                    if pinger is not None:
                        pinger.cancel()
        except (OSError, ValueError, websockets.WebSocketException, asyncio.TimeoutError, StreamStale) as exc:
            log.warning("%s: %s: %s", venue, type(exc).__name__, exc)
        feed.reset()
        if stop.is_set():
            break
        try:
            sink.open_gap(venue, None, last_ms if last_ms is not None else now_ms(), "reconnect")
        except OSError as exc:  # the day file (a full disk): keep the venue alive, it writes again once it can
            log.error("%s: writing the day file failed: %s: %s", venue, type(exc).__name__, exc)
        if opened is not None and time.monotonic() - opened >= STABLE_CONNECTION_S:
            backoff = RECONNECT_FIRST_S
        await wait_stop(stop, backoff)
        backoff = min(backoff * 2, RECONNECT_MAX_S)


async def flusher(sink: Sink, stop: asyncio.Event) -> None:
    complained = -1e9
    while not stop.is_set():
        try:
            sink.flush(now_ns())
        except OSError as exc:
            if time.monotonic() - complained >= 60:
                log.error("writing the day file failed: %s: %s", type(exc).__name__, exc)
                complained = time.monotonic()
        await asyncio.sleep(FLUSH_EVERY_S)


async def maintenance(files: DayFile, sink: Sink, stop: asyncio.Event) -> None:
    """The gzip of finished days and the 90-day prune every minute; a traffic line every 10 minutes."""
    reported = time.monotonic()
    rows = 0
    while not stop.is_set():
        current = files.day or utc_day(now_ms())
        try:
            await asyncio.to_thread(maintain, files.folder, current, dt.datetime.now(dt.UTC).date())
        except OSError as exc:
            log.error("maintenance: %s: %s", type(exc).__name__, exc)
        if time.monotonic() - reported >= REPORT_EVERY_S:
            span = time.monotonic() - reported
            parts = [f"{v} {c[0] / span:.0f} frames/s {c[1] / span / 1000:.1f} kB/s" for v, c in COUNTS.items()]
            log.info("traffic over %.0f s: %s; %d rows written", span, "; ".join(parts), sink.rows - rows)
            for c in COUNTS.values():
                c[0] = c[1] = 0
            reported, rows = time.monotonic(), sink.rows
        await wait_stop(stop, MAINTAIN_EVERY_S)


def take_lock(path: Path):
    """The open lock file with an exclusive flock and this pid written in it; None when another process holds it."""
    if fcntl is None:
        raise OSError("flock needs Linux")
    handle = open(path, "a+", encoding="ascii")  # noqa: SIM115 - held for the life of the process
    try:
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        handle.close()
        return None
    handle.seek(0)
    handle.truncate()
    handle.write(f"{os.getpid()}\n")
    handle.flush()
    return handle


def setup_logging() -> None:
    ROOT.mkdir(parents=True, exist_ok=True)
    handler = logging.handlers.RotatingFileHandler(ROOT / LOG_NAME, maxBytes=5_000_000, backupCount=3)
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    logging.basicConfig(level=logging.INFO, handlers=[handler])


def report_crash(task: asyncio.Task) -> None:
    if not task.cancelled() and task.exception() is not None:
        exc = task.exception()
        log.error("task %s ended: %s: %s", task.get_name(), type(exc).__name__, exc)


async def main() -> None:
    setup_logging()
    lock = take_lock(ROOT / LOCK_NAME)
    if lock is None:
        log.error("another xv tops recorder holds %s; exiting", ROOT / LOCK_NAME)
        return
    stop = asyncio.Event()
    files = DayFile(ROOT / FOLDER)
    start_from = await asyncio.to_thread(last_record_ms, files.folder) or now_ms()
    sink = Sink(files)
    check = NameCheck()
    tasks = [asyncio.create_task(run_venue(v, check, sink, stop, start_from), name=v) for v in VENUES]
    tasks.append(asyncio.create_task(flusher(sink, stop), name="flusher"))
    tasks.append(asyncio.create_task(maintenance(files, sink, stop), name="maintenance"))
    for task in tasks:
        task.add_done_callback(report_crash)

    def shutdown() -> None:
        # A quiet connection would wait for its next frame before seeing ``stop``: cancel instead.
        stop.set()
        STOPPING.set()
        for task in tasks:
            task.cancel()

    loop = asyncio.get_running_loop()
    for sig in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):
        loop.add_signal_handler(sig, shutdown)
    log.info("xv tops recorder started (pid %d, %d coins on %d venues)", os.getpid(), len(NAME_TABLE), len(VENUES))
    await asyncio.gather(*tasks, return_exceptions=True)
    await finish(sink, lock)


async def finish(sink: Sink, lock) -> None:
    """The end of a run: write what is merged and the gaps still open, wait for the worker threads (a gzip that
    STOPPING cuts short, a start-up REST read), and only then let go of the lock, so that a new instance started
    as soon as the lock is free never gzips a day file beside a thread of this one."""
    try:
        sink.close(now_ns())
        log.info("xv tops recorder stopped (%d rows this run)", sink.rows)
    finally:
        await asyncio.get_running_loop().shutdown_default_executor()
        lock.close()


if __name__ == "__main__":
    asyncio.run(main())
