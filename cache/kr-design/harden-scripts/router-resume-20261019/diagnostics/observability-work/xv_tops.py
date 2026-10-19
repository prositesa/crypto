"""Cross-venue top-of-book recorder for trader-vps (RC-KR4 of .cache/kr-design/PLAN.md section 6.4, 2026-10-16; revised
2026-10-17 to the plan as hardened in its rounds 1 and 2).

The seconds scale of the price differences between the four exchanges was never measured (PLAN 4.10,
U-KR-23). From now on this records the best bid and ask of the 13 Kraken-floor coins on Binance USD-M,
Bybit linear, OKX swaps and Kraken PF_ perpetuals, for the Lab (SL-C10 arm A, the SL-C7 Kraken arm, SL-C12).
Public data only, no key. Stdlib plus websockets 17.2 (the recorder's pin).

* Separate Binance, Bybit and OKX processes; Kraken is split into BTC/ETH and the remaining eleven products.
  Split worker rows add an explicit worker field; their files, logs, summaries and locks are disjoint.
* Legacy ownership model (historical): xv_tops.py --venue binance|bybit|okx|kraken, each with its own flock
  /data/tape/.xv-<venue>.lock (holding its pid), its own folder /data/tape/xv/<venue>/, its own gzip, gap rows and
  log /data/tape/xv/<venue>.log. start-recorder.sh starts the four, each unless its lock is held. rt_ns comes from
  the same CLOCK_REALTIME in every process, so the files join by rt_ns, and a slow venue can no longer delay another
  venue's rt_ns. xv_tops.py --selftest runs offline checks (no network, no lock, nothing under /data).
* Names: the FX-free table NAME_TABLE gives each coin's symbol on each venue. At start each process checks its venue's
  names against one public REST snapshot of each of the four venues (4 GETs per process, 16 per restart in all): a
  symbol is recorded only when its mid, divided by its 1000x unit (MULTIPLIERS; 1 for all 13 today), is within 2 %
  of the median of the other venues' mids. USD (Kraken) against USDT (the others) is about 0.1 %, so this check needs
  no FX. A symbol that fails is logged and left out until the next start.
* Streams (reconnect with a doubling pause, 1 s to 60 s; every websockets.connect passes compression=None: deflate
  costs 40-70 % CPU per message (P10 AMENDMENT 1) and traffic is not a constraint (readme :153), so the connect log
  line shows the Sec-WebSocket-Extensions answer, which must be none):
  - Binance <sym>@bookTicker, combined, on fstream's ROUTED path /public/stream. bookTicker is served on the
    public route only: on the market route it is acknowledged and silent (LIVE 2026-10-10; src/trader/adapters/binance/
    stream_names.py ROUTE_RULES; docs/research/binance.md BX-ENV-02). tape_recorder.py's !forceOrder@arr is a
    market-route stream, which is why it uses that route;
  - Bybit orderbook.1.<sym> on wss://stream.bybit.com/v5/public/linear (level-1 frames are snapshots; the
    application ping {"op":"ping"} every 20 s);
  - OKX bbo-tbt on wss://ws.okx.com:443/ws/v5/public (never 8443; the text ping "ping" every 25 s);
  - Kraken book for the 13 PF_ on wss://futures.kraken.com/ws/v1: a local full-depth book per product from
    book_snapshot plus deltas whose seq must step by exactly 1 (no checksum exists). The best price is kept without
    an O(depth) rescan when the best level leaves: a heapq per side with lazy deletion. A seq jump drops that book,
    opens a gap for that symbol and resubscribes that product alone (unsubscribe, subscribe, new snapshot); no
    snapshot within 30 s reconnects the socket. The kraken process also takes Kraken's ticker for PF_USDTUSD on the
    same socket (no extra request): its index, USD per USDT, at most once a second.
  Every connection also pings at the WebSocket level every 20 s, and 90 s without any frame reconnects it.
* Rows: one JSON object per line in /data/tape/xv/<venue>/YYYY-MM-DD.jsonl (UTC days of the receive time), in write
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
    book seq jump, from the last good frame of that book to its new snapshot; "silent": a venue with zero top rows
    in a 10-minute window (also an ERROR line); "disk_reserve": the interim reserve guard paused the writes. A gap
    still open at a clean stop is written with "to" = the stop time. After a gap the next top of each symbol it
    covers is written even if unchanged.
  - lag, every 10 s: {"lag": venue, "loop_p99_ms", "loop_max_ms", "frames", "cpu_s", "symbols": {symbol: {"p50",
    "p99"}}, "rt_ns"}. Loop delay = how late a 10 ms asyncio sleeper wakes; frames = frames received in the 10 s;
    cpu_s = this process's CPU seconds in the 10 s (/proc/self/stat); per symbol the p50 and p99 of
    (rt_ns / 1e6 - exchange_ts) in ms. The Lab FLAGS (never drops) windows with loop_p99 > 50 ms.
  A top row is written only when (bid, ask, bid_qty, ask_qty) changed, and at most once per 100 ms per (venue,
  symbol): the first change is written at once, later changes inside the 100 ms are merged and the latest one
  is written when the 100 ms are over (with its own rt_ns). The index row: on change, at most once a second.
  Reading rule for the Lab: a top row's state holds until the next top row of that (venue, symbol); it is UNKNOWN
  inside any gap row that covers it, and after a gap until that symbol's first new top row.
* Files: buffered writes, flushed every 50 ms and fsynced at most once a second; a torn last line is cut when
  a day file is opened. Days before the current one are gzipped in a worker thread (.gz.tmp, fsync, read back
  and compared, rename, folder fsync, then the .jsonl goes; the method of tape_recorder.py's LA-2 fix; a .jsonl
  found beside its own .gz is kept, never gzipped over it). NOTHING IS DELETED BY AGE (readme :169 "record
  everything"): the folder is raw high-volume tape under the storage governor, drop rank LAST among raw streams;
  until the governor exists this deletes nothing and runs the interim reserve guard (PLAN 6.4 head): before each
  new day or summary file, and at most once a minute, it reads os.statvfs; below 10 % of the filesystem + 20 GB free
  it pauses the writes (a gap row why "disk_reserve", ERROR once an hour) and resumes by itself above 10 % + 30 GB;
  below 10 % + 60 GB it logs ERROR once a day that the storage governor is not built, with the days left.
* 1 s summaries: from each finished day, at nice 19, /data/tape/xv-1s/<venue>/YYYY-MM-DD.jsonl.gz with one row
  per (second, symbol): {"s", "venue", "symbol", the last "bid", "ask", "bid_qty", "ask_qty", "max_bid", "min_ask",
  "rows", "age_ms" = the second's end minus the exchange_ts (else the receive time) of its last top row}, plus the
  day's gap rows as they are; written to a .tmp, read back and compared, then renamed. Summaries are never deleted.
  Log: /data/tape/xv/<venue>.log, with a traffic line every 10 minutes (frames, kB and top rows of the venue).
"""

import asyncio
import contextlib
import datetime as dt
import gzip
import hashlib
import heapq
import json
import logging
import logging.handlers
import math
import os
import re
import signal
import statistics
import sys
import tempfile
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
SUMMARY_FOLDER = "xv-1s"


def lock_name(venue: str) -> str:
    return f".xv-{venue}.lock"


def venue_folder(venue: str) -> Path:
    return ROOT / FOLDER / venue


def summary_folder(venue: str) -> Path:
    return ROOT / SUMMARY_FOLDER / venue


def log_path(venue: str) -> Path:
    return ROOT / FOLDER / f"{venue}.log"


TOP_EVERY_NS = 100_000_000  # at most one top row per 100 ms per (venue, symbol)
INDEX_EVERY_NS = 1_000_000_000  # at most one PF_USDTUSD index row per second
FLUSH_EVERY_S = 0.05
FSYNC_EVERY_S = 1.0
MAINTAIN_EVERY_S = 60.0
REPORT_EVERY_S = 600.0  # the traffic line, and the silent check of the venue
GZIP_LEVEL = 6
LAG_EVERY_S = 10.0  # one lag row per 10 s per process
LAG_TICK_S = 0.010  # the asyncio sleeper whose late wake-up is the loop delay
SUMMARY_FLUSH_S = 3  # a 1 s summary row is written once the reader is this many seconds past it

# The interim reserve guard (PLAN 6.4 head; readme :169 "keep 10 % free"), until the storage governor lands.
RESERVE_FRACTION = 0.10
RESERVE_PAUSE_BYTES = 20 * 10**9
RESERVE_RESUME_BYTES = 30 * 10**9
RESERVE_WARN_BYTES = 60 * 10**9
RESERVE_CHECK_EVERY_S = 60.0
RESERVE_COMPLAIN_EVERY_S = 3600.0
RESERVE_WARN_EVERY_S = 86_400.0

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
WS_OPTIONS = {"open_timeout": 20, "close_timeout": 5, "max_size": 2**22, "ping_interval": 20, "ping_timeout": 20,
              "compression": None}  # no permessage-deflate on any venue (P10 AMENDMENT 1; U-KR-22)
WEBSOCKETS_VERSION = "17.2"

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
KRAKEN_WORKERS = {
    "kraken-btc-eth": ("PF_XBTUSD", "PF_ETHUSD"),
    "kraken-other": tuple(names["kraken"] for coin, names in NAME_TABLE.items() if coin not in ("BTC", "ETH")),
}
WORKERS = ("binance", "bybit", "okx", *KRAKEN_WORKERS)


def worker_layout() -> dict:
    """Offline ownership/reader contract. Legacy Kraken history remains an immutable read input."""
    return {"schema": 1, "split_row_field": "worker", "legacy_kraken_history": {
                "raw": str(venue_folder("kraken")), "summary": str(summary_folder("kraken")),
                "log": str(log_path("kraken")), "active_writer": False,
                "finished_day_maintainer": "kraken-btc-eth"},
            "workers": [{"worker": owner, "venue": "kraken" if owner in KRAKEN_WORKERS else owner,
                         "products": list(KRAKEN_WORKERS[owner]) if owner in KRAKEN_WORKERS else
                                     [names[owner] for names in NAME_TABLE.values()],
                         "index_symbol": KRAKEN_USDT_INDEX if owner == "kraken-btc-eth" else None,
                         "raw": str(venue_folder(owner)), "summary": str(summary_folder(owner)),
                         "log": str(log_path(owner)), "lock": str(ROOT / lock_name(owner)),
                         "legacy_shared_gate": str(ROOT / lock_name("kraken")) if owner in KRAKEN_WORKERS else None}
                        for owner in WORKERS]}

STOPPING = threading.Event()  # set at shutdown: a gzip in the worker thread stops and keeps the plain file
# Plain day files found beside their own .gz. A new run whose wall clock starts behind the last rollover (a power
# cut just after midnight, the clock restored from an earlier save, the first rows before NTP) writes that day
# again; gzipping it would replace the whole archived day with those few rows. Both files are kept instead (the
# reader takes both), logged once per run.
KEPT_BESIDE_ARCHIVE: set[Path] = set()
COUNTS: dict[str, list[int]] = {venue: [0, 0] for venue in VENUES}  # venue -> [frames, bytes] since the last report
LAG_FRAMES: dict[str, int] = {venue: 0 for venue in VENUES}  # venue -> frames since the last lag row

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
# Day files, gzip, the 1 s summaries and the reserve guard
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


def maintain(folder: Path, current_day: str, summaries: Path | None = None, guard=None) -> None:
    """A gzip of every plain day file older than ``current_day`` (the day the writer has open, which only ever moves
    forward, so no file gzipped here is written again), then the 1 s summary of every finished day that has none.
    Nothing is deleted by age (readme :169): deletion is the storage governor's job."""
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
    if summaries is not None and not STOPPING.is_set():
        run_niced(summarise, folder, summaries, current_day, guard)


def run_niced(fn, *args):
    """fn(*args) in a thread of its own at nice 19 (on Linux the nice value is per thread), so a summary never takes
    CPU from the event loop; the calling thread waits for it."""
    result = []

    def body() -> None:
        with contextlib.suppress(OSError, AttributeError):
            os.nice(19)
        try:
            result.append(fn(*args))
        except (OSError, ValueError, EOFError, zlib.error) as exc:
            log.error("%s failed: %s: %s", getattr(fn, "__name__", fn), type(exc).__name__, exc)

    worker = threading.Thread(target=body, name="xv summary")
    worker.start()
    worker.join()
    return result[0] if result else None


def _price(value: object) -> float | None:
    try:
        return float(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None


def _summary_row(second: int, entry: dict) -> dict:
    last = entry["last"]
    stamp = last.get("exchange_ts")
    seen_ms = stamp if isinstance(stamp, int) and not isinstance(stamp, bool) else int(last["rt_ns"]) // 1_000_000
    row = {"s": second, "venue": last.get("venue"), "symbol": last.get("symbol"), "bid": last.get("bid"),
            "ask": last.get("ask"), "bid_qty": last.get("bid_qty"), "ask_qty": last.get("ask_qty"),
            "max_bid": entry["max_bid"], "min_ask": entry["min_ask"], "rows": entry["rows"],
            "age_ms": (second + 1) * 1000 - seen_ms}
    if "worker" in last:
        row["worker"] = last["worker"]
    return row


def summary_lines(paths: list[Path]):
    """The 1 s summary of one day's raw files, as JSON lines: the gap rows as they come, and one row per (second,
    symbol) once the reader is SUMMARY_FLUSH_S seconds past that second (rows are in write order: a merged row is at
    most about 150 ms late). A row later than that starts a second row for the same (second, symbol); merge them."""
    open_seconds: dict[tuple[int, str], dict] = {}
    newest = None
    for path in paths:
        opener = gzip.open if path.name.endswith(".gz") else open
        with opener(path, "rb") as handle:
            for raw in handle:
                if STOPPING.is_set():
                    raise OSError("stopping")
                try:
                    row = json.loads(raw)
                except ValueError:
                    continue
                if not isinstance(row, dict):
                    continue
                if "gap" in row:
                    yield json.dumps(row, separators=(",", ":"))
                    continue
                if "bid" not in row or not isinstance(row.get("rt_ns"), int):
                    continue  # index and lag rows are small and stay in the raw files
                second = row["rt_ns"] // 1_000_000_000
                key = (second, str(row.get("symbol")))
                entry = open_seconds.get(key)
                if entry is None:
                    entry = open_seconds[key] = {"last": row, "max_bid": None, "min_ask": None, "rows": 0, "best": (None, None)}
                if row["rt_ns"] >= entry["last"]["rt_ns"]:
                    entry["last"] = row
                entry["rows"] += 1
                bid, ask = _price(row.get("bid")), _price(row.get("ask"))
                best_bid, best_ask = entry["best"]
                if bid is not None and (best_bid is None or bid > best_bid):
                    best_bid, entry["max_bid"] = bid, row.get("bid")
                if ask is not None and (best_ask is None or ask < best_ask):
                    best_ask, entry["min_ask"] = ask, row.get("ask")
                entry["best"] = (best_bid, best_ask)
                if newest is None or second > newest:
                    newest = second
                    for done in sorted(k for k in open_seconds if k[0] <= newest - SUMMARY_FLUSH_S):
                        yield json.dumps(_summary_row(done[0], open_seconds.pop(done)), separators=(",", ":"))
    for done in sorted(open_seconds):
        yield json.dumps(_summary_row(done[0], open_seconds.pop(done)), separators=(",", ":"))


def summarise(folder: Path, out: Path, current_day: str, guard=None) -> list[str]:
    """Write the 1 s summary of every finished day (before ``current_day``) of ``folder`` that has none in ``out``:
    .tmp, fsync, read back and compared, rename, folder fsync. Returns the names written. A paused reserve guard
    writes none (the next minute tries again)."""
    days: dict[str, list[Path]] = {}
    for path in sorted(folder.glob("*.jsonl*")):
        match = DAY_FILE_RE.fullmatch(path.name)
        if match and not path.name.endswith(".tmp") and match.group(1) < current_day:
            days.setdefault(match.group(1), []).append(path)
    written = []
    for day, paths in sorted(days.items()):
        target = out / f"{day}.jsonl.gz"
        if target.exists() or STOPPING.is_set():
            continue
        if guard is not None and not guard.allow(force=True):
            return written
        out.mkdir(parents=True, exist_ok=True)
        tmp = out / f"{day}.jsonl.gz.tmp"
        plain, packed = hashlib.sha256(), hashlib.sha256()
        try:
            with open(tmp, "wb") as raw:
                with gzip.GzipFile(filename=target.name[:-3], mode="wb", fileobj=raw, compresslevel=GZIP_LEVEL) as dst:
                    for line in summary_lines(sorted(paths, key=lambda p: p.name.endswith(".gz"), reverse=True)):
                        data = line.encode() + b"\n"
                        plain.update(data)
                        dst.write(data)
                raw.flush()
                os.fsync(raw.fileno())
            with gzip.open(tmp, "rb") as back:
                while chunk := back.read(1 << 20):
                    packed.update(chunk)
        except (OSError, EOFError, zlib.error) as exc:
            log.error("1 s summary of %s failed (%s: %s); tried again later", day, type(exc).__name__, exc)
            tmp.unlink(missing_ok=True)
            continue
        if packed.digest() != plain.digest():
            log.error("1 s summary of %s reads back different; not kept", day)
            tmp.unlink(missing_ok=True)
            continue
        os.replace(tmp, target)
        fsync_dir(out)
        written.append(target.name)
        log.info("1 s summary written: %s", target)
    return written


class ReserveGuard:
    """The interim reserve guard of this process (PLAN 6.4 head). allow() is asked before each row (force=True
    before a new day or summary file); it reads os.statvfs of the tape root at most once a minute. Free =
    f_bavail x f_frsize, filesystem = f_blocks x f_frsize. Below 10 % + 20 GB it pauses (allow() False; the sink
    opens a gap why "disk_reserve" from paused_from and drops rows), logs ERROR at once and then once an hour, and
    resumes by itself above 10 % + 30 GB (the next row closes the gap). Between + 30 GB and + 60 GB it logs ERROR
    once a day that the storage governor is not built, with the days left. It never deletes anything. A failing
    statvfs (or none, on Windows) allows the write."""

    def __init__(self, path_of=None, statvfs=None, clock=time.monotonic, wall=None) -> None:
        self.path_of = path_of or (lambda: ROOT)
        self.statvfs = statvfs if statvfs is not None else getattr(os, "statvfs", None)
        self.clock = clock
        self.wall = wall or now_ms
        self.paused = False
        self.paused_from = 0
        self.checked = None
        self.complained = 0.0
        self.warned = None
        self.first = None

    def allow(self, force: bool = False) -> bool:
        now = self.clock()
        if force or self.checked is None or now - self.checked >= RESERVE_CHECK_EVERY_S:
            self.checked = now
            self._read(now)
        if self.paused and now - self.complained >= RESERVE_COMPLAIN_EVERY_S:
            self.complained = now
            log.error("disk reserve: writes are still paused; nothing is deleted")
        return not self.paused

    def _read(self, now: float) -> None:
        if self.statvfs is None:
            return
        try:
            st = self.statvfs(str(self.path_of()))
        except OSError as exc:
            log.warning("disk reserve: statvfs failed (%s: %s); writing on", type(exc).__name__, exc)
            return
        free, total = st.f_bavail * st.f_frsize, st.f_blocks * st.f_frsize
        reserve = RESERVE_FRACTION * total
        if self.first is None:
            self.first = (now, free)
        if not self.paused and free < reserve + RESERVE_PAUSE_BYTES:
            self.paused, self.paused_from, self.complained = True, self.wall(), now
            log.error("disk reserve: %.1f GB free of %.1f GB, below the 10 %% reserve + %.0f GB; writes pause (a gap "
                      "row why disk_reserve) and resume by themselves above the reserve + %.0f GB; nothing is deleted",
                      free / 1e9, total / 1e9, RESERVE_PAUSE_BYTES / 1e9, RESERVE_RESUME_BYTES / 1e9)
        elif self.paused and free > reserve + RESERVE_RESUME_BYTES:
            self.paused = False
            log.info("disk reserve: %.1f GB free; writes resume", free / 1e9)
        elif not self.paused and free < reserve + RESERVE_WARN_BYTES and (
                self.warned is None or now - self.warned >= RESERVE_WARN_EVERY_S):
            self.warned = now
            first_at, first_free = self.first
            rate = (first_free - free) / (now - first_at) if now - first_at >= 3600 else 0.0
            left = free - (reserve + RESERVE_PAUSE_BYTES)
            days = f"{left / rate / 86_400:.1f}" if rate > 0 else "an unknown number of"
            log.error("disk reserve: %.1f GB free, below the 10 %% reserve + %.0f GB; the storage governor is not "
                      "built; raw recording pauses in about %s days", free / 1e9, RESERVE_WARN_BYTES / 1e9, days)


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

    def __init__(self, folder: Path, guard=None, worker: str | None = None) -> None:
        self.folder = folder
        folder.mkdir(parents=True, exist_ok=True)
        self.guard = guard
        self.worker = worker
        self.day = ""
        self.day_end_ms = 0
        self.handle = None
        self.unflushed = False
        self.unsynced = False
        self.synced = 0.0

    def write(self, line: str, at_ms: int) -> None:
        if self.worker is not None:
            row = json.loads(line)
            row["worker"] = self.worker
            line = json.dumps(row, separators=(",", ":"))
        if self.handle is None or at_ms >= self.day_end_ms:
            self._open(max(utc_day(at_ms), self.day))
        self.handle.write(line + "\n")
        self.unflushed = True

    def _open(self, day: str) -> None:
        if self.guard is not None:
            self.guard.allow(force=True)  # statvfs before a new day file; the sink acts on a pause at its next row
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


# Fixed-size, per-process diagnostic counters. They observe the existing Binance
# path; no payload, transport setting, sampler threshold or durability rule changes.
OBS_BYTE_EDGES = (4096, 16384, 65536, 262144)
OBS_WALL_NS_EDGES = (100_000, 250_000, 500_000, 1_000_000, 2_000_000, 5_000_000,
                     10_000_000, 20_000_000, 50_000_000, 100_000_000)


def _observation_bucket(counts: list[int], edges: tuple[int, ...], value: int) -> None:
    for index, edge in enumerate(edges):
        if value <= edge:
            counts[index] += 1
            return
    counts[-1] += 1


class _ObservationCalls:
    def __init__(self, callback: bool) -> None:
        self.callback = callback
        self.wall_hist = [0] * (len(OBS_WALL_NS_EDGES) + 1)
        self.byte_hist = [0] * (len(OBS_BYTE_EDGES) + 1)
        self.reset()

    def reset(self) -> None:
        self.calls = self.errors = self.wall_ns_sum = self.wall_ns_max = 0
        self.bytes_sum = self.bytes_max = self.response_absent_at_entry_calls = 0
        self.slowest_start_ns = self.slowest_end_ns = None
        self.slowest_bytes = 0
        self.slowest_error = False
        self.wall_hist[:] = [0] * len(self.wall_hist)
        self.byte_hist[:] = [0] * len(self.byte_hist)

    def record(self, started: int | None, ended: int | None, failed: bool,
               size: int = 0, response_absent: bool = False) -> bool:
        self.calls += 1
        self.errors += int(failed)
        if self.callback:
            self.bytes_sum += size
            self.bytes_max = max(self.bytes_max, size)
            self.response_absent_at_entry_calls += int(response_absent)
            _observation_bucket(self.byte_hist, OBS_BYTE_EDGES, size)
        if type(started) is not int or type(ended) is not int or ended < started:
            return False
        duration = ended - started
        self.wall_ns_sum += duration
        _observation_bucket(self.wall_hist, OBS_WALL_NS_EDGES, duration)
        if self.slowest_start_ns is None or duration > self.wall_ns_max:
            self.wall_ns_max = duration
            self.slowest_start_ns, self.slowest_end_ns = started, ended
            self.slowest_bytes, self.slowest_error = size, failed
        return True

    def snapshot(self) -> dict:
        row = {"calls": self.calls, "errors": self.errors, "wall_ns_sum": self.wall_ns_sum,
               "wall_ns_max": self.wall_ns_max, "wall_ns_hist_counts": list(self.wall_hist),
               "slowest": {"start_mono_ns": self.slowest_start_ns, "end_mono_ns": self.slowest_end_ns}}
        if self.callback:
            row.update(bytes_sum=self.bytes_sum, bytes_max=self.bytes_max,
                       response_absent_at_entry_calls=self.response_absent_at_entry_calls,
                       bytes_hist_counts=list(self.byte_hist))
            row["slowest"]["bytes"] = self.slowest_bytes
        else:
            row["slowest"]["error"] = self.slowest_error
        return row


class BinanceObservations:
    """Fixed known-symbol/call histograms; all calls run on the event-loop thread.

    Counts mean received Sink.top calls before conflation, not network frames.
    Callback times start after asyncio TLS work. Flusher times cover the whole
    existing flush call, not an isolated fsync syscall. These aggregates omit
    decode/feed/Sink serialization and diagnostic JSON/write costs.
    """
    def __init__(self, clock_ns=time.perf_counter_ns) -> None:
        self.clock_ns = clock_ns
        self.callback = _ObservationCalls(True)
        self.flusher = _ObservationCalls(False)
        self.receivedtops = {row["binance"]: 0 for row in NAME_TABLE.values()}
        self.unexpected_top_symbol_calls = 0
        self.diag_errors = 0
        self.window_index = 0
        self.window_start_ns = _observation_begin(self)

    def fault(self) -> None:
        self.diag_errors += 1

    def record(self, kind: str, started: int | None, ended: int | None, failed: bool,
               size: int = 0, response_absent: bool = False) -> None:
        target = self.callback if kind == "callback" else self.flusher
        if not target.record(started, ended, failed, size, response_absent):
            self.fault()

    def top(self, symbol: str) -> None:
        if symbol in self.receivedtops:
            self.receivedtops[symbol] += 1
        else:
            self.unexpected_top_symbol_calls += 1

    def take(self) -> dict:
        ended = _observation_begin(self)
        if (type(self.window_start_ns) is not int or type(ended) is not int
                or ended < self.window_start_ns):
            self.fault()
        row = {"version": 1, "window_index": self.window_index,
               "window_start_mono_ns": self.window_start_ns, "window_end_mono_ns": ended,
               "first_window_includes_initialization_prefix": self.window_index == 0,
               "valid": self.diag_errors == 0, "diag_errors": self.diag_errors,
               "bytes_hist_upper_edges": list(OBS_BYTE_EDGES), "wall_ns_hist_upper_edges": list(OBS_WALL_NS_EDGES),
               "callback": self.callback.snapshot(), "flusher": self.flusher.snapshot(),
               "receivedtops": dict(self.receivedtops), "unexpected_top_symbol_calls": self.unexpected_top_symbol_calls}
        # Keep the object, category objects, histograms and symbol mapping alive.
        # A receiver holding any of those references must see the next window.
        self.callback.reset()
        self.flusher.reset()
        for symbol in self.receivedtops:
            self.receivedtops[symbol] = 0
        self.unexpected_top_symbol_calls = self.diag_errors = 0
        self.window_index += 1
        self.window_start_ns = ended
        return row


def _observation_begin(observations: BinanceObservations) -> int | None:
    try:
        value = observations.clock_ns()
        if type(value) is not int:
            raise TypeError("observation clock must return integer nanoseconds")
        return value
    except Exception:
        observations.fault()
        return None


def _observation_finish(observations: BinanceObservations, kind: str, started: int | None,
                        failed: bool, data: bytes | None = None, response_absent: bool = False) -> None:
    try:
        ended = observations.clock_ns()
        observations.record(kind, started, ended, failed, len(data) if data is not None else 0, response_absent)
    except Exception:
        observations.fault()


def _observation_snapshot(observations: BinanceObservations) -> dict:
    try:
        return observations.take()
    except Exception:
        observations.fault()
        # Never emit fabricated zero/accepted measurements after an observer fault.
        return {"version": 1, "valid": False, "diag_errors": observations.diag_errors,
                "window_index": observations.window_index, "snapshot_failed": True}


def observed_binance_connection(observations: BinanceObservations):
    """17.2's supported create_connection class hook; pure replay imports stay offline."""
    from websockets.asyncio.client import ClientConnection

    class ObservedBinanceConnection(ClientConnection):
        def data_received(self, data: bytes) -> None:
            started = _observation_begin(observations)
            failed = False
            response_absent = self.response is None
            try:
                return super().data_received(data)
            except BaseException:
                failed = True
                raise
            finally:
                _observation_finish(observations, "callback", started, failed, data, response_absent)

    return ObservedBinanceConnection


class Sink:
    """Rows in front of the day file. Keys are (venue, symbol, kind) with kind "top" or "index"."""

    def __init__(self, files, top_every_ns: int = TOP_EVERY_NS, index_every_ns: int = INDEX_EVERY_NS, guard=None) -> None:
        self.files = files
        self.every = {"top": top_every_ns, "index": index_every_ns}
        self.written: dict[tuple, tuple] = {}  # key -> (state, the clock of that write in ns)
        self.pending: dict[tuple, tuple] = {}  # key -> (state, exchange_ts, rt_ns): merged, not yet written
        self.gaps: dict[tuple, tuple] = {}  # (venue, symbol or None) -> (from_ms, why)
        self.rows = 0
        self.guard = guard  # the interim reserve guard (None: always allowed)
        self.top_rows: dict[str, int] = {}  # venue -> top rows written since the last report
        self.latency: dict[str, list[float]] = {}  # symbol -> (rt_ns / 1e6 - exchange_ts) samples since the last lag row

    def top(self, venue: str, symbol: str, state: tuple, exchange_ts: int | None, rt_ns: int) -> None:
        """``state`` = (bid, ask, bid_qty, ask_qty) as strings (None for an empty side)."""
        if exchange_ts is not None:
            self.latency.setdefault(symbol, []).append(rt_ns / 1e6 - exchange_ts)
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

    def lag(self, row: dict) -> None:
        """A lag row, written as it is (flagged by the Lab, never dropped here) unless the reserve guard pauses."""
        if self.guard is None or self.guard.allow():
            self.files.write(json.dumps(row, separators=(",", ":")), int(row.get("rt_ns", now_ns())) // 1_000_000)
            self.rows += 1

    def take_latency(self) -> dict[str, list[float]]:
        taken, self.latency = self.latency, {}
        return taken

    def _reserve_pause(self, venue: str) -> None:
        """The reserve guard pauses: the venue's gap opens at the pause (unless one is open) and merged rows go."""
        self.gaps.setdefault((venue, None), (self.guard.paused_from, "disk_reserve"))
        for key in [k for k in self.pending if k[0] == venue]:
            del self.pending[key]

    def _offer(self, key: tuple, state: tuple, exchange_ts: int | None, rt_ns: int) -> None:
        if self.guard is not None and not self.guard.allow():
            self._reserve_pause(key[0])
            return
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
        if self.guard is not None and self.pending and not self.guard.allow():
            for venue in {k[0] for k in self.pending}:
                self._reserve_pause(venue)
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
        if kind == "top":
            self.top_rows[venue] = self.top_rows.get(venue, 0) + 1

    def _gap_row(self, scope: tuple, gap: tuple, to_ms: int, rt_ns: int) -> None:
        venue, symbol = scope
        from_ms, why = gap
        row = {"gap": venue, "symbol": symbol, "from": from_ms, "to": to_ms, "why": why, "rt_ns": rt_ns}
        self.files.write(json.dumps(row, separators=(",", ":")), to_ms)
        self.rows += 1

    def silent(self, venue: str, from_ms: int, rt_ns: int) -> None:
        """A closed gap row why "silent" over a window with no top row; the next top of each symbol is written."""
        self._gap_row((venue, None), (from_ms, "silent"), rt_ns // 1_000_000, rt_ns)
        for key in [k for k in self.written if k[0] == venue]:
            del self.written[key]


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


class ObservedBinanceSink(Sink):
    """Count the fixed13semantic top inputs before the unchanged Sink offers them."""
    def __init__(self, files, observations: BinanceObservations, **kwargs) -> None:
        super().__init__(files, **kwargs)
        self.observations = observations

    def top(self, venue: str, symbol: str, state: tuple, exchange_ts: int | None, rt_ns: int) -> None:
        try:
            if venue == "binance":
                self.observations.top(symbol)
        except Exception:
            self.observations.fault()
        super().top(venue, symbol, state, exchange_ts, rt_ns)


class WorkerSink(Sink):
    """A Kraken worker owns only its book symbols and, for majors, the USD index.

    Every venue-wide gap is expanded to these individual symbols, including disk reserve,
    silence and clean stop. A worker's disconnect must never invalidate the other worker.
    """

    def __init__(self, files, worker: str, guard=None):
        super().__init__(files, guard=guard)
        self.worker = worker
        self.products = frozenset(KRAKEN_WORKERS[worker])
        self.scope = tuple(sorted(self.products | ({KRAKEN_USDT_INDEX} if worker == "kraken-btc-eth" else set())))

    def top(self, venue, symbol, state, exchange_ts, rt_ns):
        if venue != "kraken" or symbol not in self.products:
            raise ValueError("a split worker cannot publish another worker's book")
        return super().top(venue, symbol, state, exchange_ts, rt_ns)

    def index(self, venue, symbol, value, exchange_ts, rt_ns):
        if self.worker != "kraken-btc-eth" or venue != "kraken" or symbol != KRAKEN_USDT_INDEX:
            raise ValueError("only kraken-btc-eth owns the USDT index")
        return super().index(venue, symbol, value, exchange_ts, rt_ns)

    def open_gap(self, venue, symbol, from_ms, why):
        if venue != "kraken" or (symbol is not None and symbol not in self.scope):
            raise ValueError("a split worker cannot invalidate another worker's data")
        for owned in self.scope if symbol is None else (symbol,):
            super().open_gap(venue, owned, from_ms, why)

    def _reserve_pause(self, venue):
        for symbol in self.scope:
            self.gaps.setdefault((venue, symbol), (self.guard.paused_from, "disk_reserve"))
        for key in [key for key in self.pending if key[0] == venue]:
            del self.pending[key]

    def _gap_row(self, scope, gap, to_ms, rt_ns):
        for symbol in self.scope if scope[1] is None else (scope[1],):
            super()._gap_row((scope[0], symbol), gap, to_ms, rt_ns)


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
    """One product's full-depth book (price -> qty per side) with its best prices kept up to date. Each side also has
    a heapq of its prices (bids negated) with lazy deletion: a removed level stays in the heap until it reaches the
    top, so the new best after the best level leaves costs O(log n), never an O(depth) rescan (PLAT-05). A heap that
    grows past twice its side plus 64 (levels removed deep in the book) is rebuilt."""

    __slots__ = ("bids", "asks", "bid_heap", "ask_heap", "best_bid", "best_ask", "seq", "last_ms")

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
        self.bid_heap = [-p for p in self.bids]
        self.ask_heap = list(self.asks)
        heapq.heapify(self.bid_heap)
        heapq.heapify(self.ask_heap)
        self.best_bid = -self.bid_heap[0] if self.bid_heap else None
        self.best_ask = self.ask_heap[0] if self.ask_heap else None
        self.last_ms = rt_ms

    def apply(self, side: str, price: float, qty: float) -> None:
        if side == "buy":
            if qty > 0:
                if price not in self.bids:
                    heapq.heappush(self.bid_heap, -price)
                    if len(self.bid_heap) > 2 * len(self.bids) + 64:
                        self.bid_heap = [-p for p in self.bids] + [-price]
                        heapq.heapify(self.bid_heap)
                self.bids[price] = qty
                if self.best_bid is None or price > self.best_bid:
                    self.best_bid = price
            elif self.bids.pop(price, None) is not None and price == self.best_bid:
                heap = self.bid_heap
                while heap and -heap[0] not in self.bids:
                    heapq.heappop(heap)
                self.best_bid = -heap[0] if heap else None
        else:
            if qty > 0:
                if price not in self.asks:
                    heapq.heappush(self.ask_heap, price)
                    if len(self.ask_heap) > 2 * len(self.asks) + 64:
                        self.ask_heap = list(self.asks) + [price]
                        heapq.heapify(self.ask_heap)
                self.asks[price] = qty
                if self.best_ask is None or price < self.best_ask:
                    self.best_ask = price
            elif self.asks.pop(price, None) is not None and price == self.best_ask:
                heap = self.ask_heap
                while heap and heap[0] not in self.asks:
                    heapq.heappop(heap)
                self.best_ask = heap[0] if heap else None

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


def worker_feed(worker: str, symbols: list[str]):
    return KrakenFeed(symbols, index_symbol=KRAKEN_USDT_INDEX if worker == "kraken-btc-eth" else None)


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


async def run_venue(venue: str, check, sink: Sink, stop: asyncio.Event, start_from_ms: int,
                    worker: str | None = None) -> None:
    symbols = await check.accepted(venue, stop)
    if worker is not None:
        symbols = [symbol for symbol in symbols if symbol in KRAKEN_WORKERS[worker]]
    if not symbols:
        if not stop.is_set():
            log.error("%s: no name passed the price check; this venue is not recorded until the next start", venue)
        return
    feed = worker_feed(worker, symbols) if worker is not None else FEEDS[venue](symbols)
    counts = COUNTS.setdefault(venue, [0, 0])
    yield_every = 16 if venue == "binance" else 64
    sink.open_gap(venue, None, start_from_ms, "start")
    backoff = RECONNECT_FIRST_S
    observations = getattr(sink, "observations", None)
    connect_options = dict(WS_OPTIONS)
    if venue == "binance" and observations is not None:
        connect_options["create_connection"] = observed_binance_connection(observations)
    while not stop.is_set():
        last_ms = None
        opened = None
        bad = 0
        try:
            async with websockets.connect(feed.url, **connect_options) as ws:
                opened = time.monotonic()
                extensions = None
                with contextlib.suppress(AttributeError, TypeError):
                    extensions = ws.response.headers.get("Sec-WebSocket-Extensions")
                log.info("%s: connected, %d symbols, extensions %s", venue, len(feed.symbols), extensions)
                for text in feed.subscribe_messages():
                    await ws.send(text)
                pinger = asyncio.create_task(keepalive(ws, feed)) if feed.ping_text else None
                received_since_yield = 0
                try:
                    while not stop.is_set():
                        # recv() can complete synchronously from websockets' ready queue. Bound
                        # that burst so flusher/lag/shutdown tasks progress even for control,
                        # malformed or rejected frames whose continue paths skip feed handling.
                        if received_since_yield >= yield_every:
                            received_since_yield = 0
                            await asyncio.sleep(0)
                            if stop.is_set():
                                break
                        raw = await asyncio.wait_for(ws.recv(), timeout=SILENCE_S)
                        received_since_yield += 1
                        rt_ns = now_ns()
                        last_ms = rt_ns // 1_000_000
                        counts[0] += 1
                        counts[1] += len(raw)
                        LAG_FRAMES[venue] = LAG_FRAMES.get(venue, 0) + 1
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
    observations = getattr(sink, "observations", None)
    while not stop.is_set():
        try:
            at_ns = now_ns()
            started = _observation_begin(observations) if observations is not None else None
            failed = False
            try:
                sink.flush(at_ns)
            except BaseException:
                failed = True
                raise
            finally:
                if observations is not None:
                    _observation_finish(observations, "flusher", started, failed)
        except OSError as exc:
            if time.monotonic() - complained >= 60:
                log.error("writing the day file failed: %s: %s", type(exc).__name__, exc)
                complained = time.monotonic()
        await asyncio.sleep(FLUSH_EVERY_S)


async def maintenance(files: DayFile, sink: Sink, venue: str, stop: asyncio.Event,
                      worker: str | None = None) -> None:
    """The gzip of finished days and their 1 s summaries every minute; the traffic line and the silent check every
    10 minutes. Nothing is deleted."""
    reported = time.monotonic()
    window_from = now_ms()
    while not stop.is_set():
        current = files.day or utc_day(now_ms())
        try:
            await asyncio.to_thread(maintain, files.folder, current, summary_folder(worker or venue), sink.guard)
            if worker == "kraken-btc-eth":
                # Only this worker owns legacy finished-day gzip/summary work. Its lifetime SH gate
                # excludes the old EX writer; the other split worker never maintains these paths.
                await asyncio.to_thread(maintain, venue_folder("kraken"), current, summary_folder("kraken"), sink.guard)
        except OSError as exc:
            log.error("maintenance: %s: %s", type(exc).__name__, exc)
        if time.monotonic() - reported >= REPORT_EVERY_S:
            try:
                report(sink, venue, time.monotonic() - reported, window_from, now_ns())
            except OSError as exc:
                log.error("report: %s: %s", type(exc).__name__, exc)
            reported, window_from = time.monotonic(), now_ms()
        await wait_stop(stop, MAINTAIN_EVERY_S)


def report(sink: Sink, venue: str, span_s: float, window_from_ms: int, clock_ns: int) -> None:
    """The 10-minute traffic line of the venue (frames, kB and top rows); a venue with no top row in the window is
    logged as ERROR and gets a gap row why "silent" (LA-KR7 first-day check), unless the reserve guard paused it."""
    frames, size = COUNTS.get(venue, [0, 0])
    tops = sink.top_rows.get(venue, 0)
    paused = sink.guard is not None and sink.guard.paused
    log.info("traffic over %.0f s: %s %.0f frames/s %.1f kB/s; top rows %d%s", span_s, venue, frames / span_s,
             size / span_s / 1000, tops, " (disk reserve: writes paused)" if paused else "")
    COUNTS.setdefault(venue, [0, 0])[:] = [0, 0]
    sink.top_rows[venue] = 0
    if tops == 0 and not paused:
        log.error("%s: no top row in the last %.0f s; a gap row why silent", venue, span_s)
        sink.silent(venue, window_from_ms, clock_ns)


def percentile(values: list[float], q: float) -> float | None:
    """The nearest-rank percentile (q in 0..100); None for no values."""
    if not values:
        return None
    ordered = sorted(values)
    return ordered[max(0, min(len(ordered), math.ceil(q / 100 * len(ordered))) - 1)]


def _read_proc_stat() -> str:
    with open("/proc/self/stat", encoding="ascii") as handle:
        return handle.read()


def cpu_seconds() -> float:
    """This process's user + system CPU seconds: /proc/self/stat fields 14 and 15, else os.times()."""
    try:
        fields = _read_proc_stat().rsplit(")", 1)[1].split()
        return (int(fields[11]) + int(fields[12])) / os.sysconf("SC_CLK_TCK")
    except (OSError, ValueError, IndexError, AttributeError):
        times = os.times()
        return times.user + times.system


def _ms(value: float | None) -> float | None:
    return None if value is None else round(value, 3)


async def lag_reporter(sink: Sink, venue: str, stop: asyncio.Event, every_s: float = LAG_EVERY_S,
                       tick_s: float = LAG_TICK_S, clock=time.perf_counter) -> None:
    """Every 10 s a lag row: how late a 10 ms asyncio sleeper woke (p99 and max), the frames received, this
    process's CPU seconds and, per symbol, the p50 and p99 of (rt_ns / 1e6 - exchange_ts)."""
    delays: list[float] = []
    start = clock()
    cpu = cpu_seconds()
    LAG_FRAMES[venue] = 0
    observations = getattr(sink, "observations", None)
    while not stop.is_set():
        before = clock()
        await asyncio.sleep(tick_s)
        after = clock()
        delays.append(max(0.0, after - before - tick_s) * 1000)
        if after - start >= every_s:
            used = cpu_seconds()
            diagnostic = _observation_snapshot(observations) if observations is not None else None
            symbols = {s: {"p50": _ms(percentile(v, 50)), "p99": _ms(percentile(v, 99))}
                       for s, v in sorted(sink.take_latency().items()) if v}
            row = {"lag": venue, "loop_p99_ms": _ms(percentile(delays, 99)), "loop_max_ms": _ms(max(delays)),
                   "frames": LAG_FRAMES.get(venue, 0), "cpu_s": round(used - cpu, 3), "symbols": symbols, "rt_ns": now_ns()}
            if diagnostic is not None:
                row["diag_v1"] = diagnostic
            try:
                sink.lag(row)
            except OSError as exc:
                log.error("lag row: %s: %s", type(exc).__name__, exc)
            delays, start, cpu, LAG_FRAMES[venue] = [], after, used, 0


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


def setup_logging(venue: str) -> None:
    log_path(venue).parent.mkdir(parents=True, exist_ok=True)
    handler = logging.handlers.RotatingFileHandler(log_path(venue), maxBytes=5_000_000, backupCount=3)
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    logging.basicConfig(level=logging.INFO, handlers=[handler])


def report_crash(task: asyncio.Task) -> None:
    if not task.cancelled() and task.exception() is not None:
        exc = task.exception()
        log.error("task %s ended: %s: %s", task.get_name(), type(exc).__name__, exc)


def take_legacy_guard():
    """SH compatibility gate: old unsplit EX cannot coexist; never rewrite the legacy pid line."""
    handle = open(ROOT / lock_name("kraken"), "a+", encoding="ascii")  # noqa: SIM115 - lifetime lock
    try:
        fcntl.flock(handle, fcntl.LOCK_SH | fcntl.LOCK_NB)
    except BlockingIOError:
        handle.close()
        return None
    return handle


async def start_record_ms(owner: str) -> int:
    """Latest preserved history, including rollback-to-legacy between two split runs."""
    points = [await asyncio.to_thread(last_record_ms, venue_folder(owner))]
    if owner in KRAKEN_WORKERS:
        points.append(await asyncio.to_thread(last_record_ms, venue_folder("kraken")))
    available = [point for point in points if point is not None]
    return max(available) if available else now_ms()


async def main(venue: str, worker: str | None = None) -> None:
    """One venue's recorder: its lock, folder, log, guard, sink, the venue task, the flusher, maintenance and lag rows."""
    owner = worker or venue
    if worker is None:
        setup_logging(owner)  # retain the other venues' existing startup behavior
    else:
        ROOT.mkdir(parents=True, exist_ok=True)
    lock = take_lock(ROOT / lock_name(owner))
    if lock is None:
        log.error("another xv tops recorder holds %s; exiting", ROOT / lock_name(owner))
        return
    legacy_guard = take_legacy_guard() if worker is not None else None
    if worker is not None and legacy_guard is None:
        lock.close()
        log.error("legacy unsplit Kraken recorder holds its exclusive gate; worker %s refused", worker)
        return
    if worker is not None:
        try:
            setup_logging(owner)  # only the successful owner may open or rotate this worker's log
        except BaseException:
            legacy_guard.close()
            lock.close()
            raise
    stop = asyncio.Event()
    guard = ReserveGuard()
    files = DayFile(venue_folder(owner), guard, **({"worker": worker} if worker is not None else {}))
    start_from = await start_record_ms(owner)
    sink = (WorkerSink(files, worker, guard=guard) if worker is not None else
            ObservedBinanceSink(files, BinanceObservations(), guard=guard) if venue == "binance" else
            Sink(files, guard=guard))
    check = NameCheck()
    options = {"worker": worker} if worker is not None else {}
    tasks = [asyncio.create_task(run_venue(venue, check, sink, stop, start_from, **options), name=owner),
             asyncio.create_task(flusher(sink, stop), name="flusher"),
             asyncio.create_task(maintenance(files, sink, venue, stop, **options), name="maintenance"),
             asyncio.create_task(lag_reporter(sink, venue, stop), name="lag")]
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
    log.info("xv tops recorder started (pid %d, venue %s, worker %s, %d coins)", os.getpid(), venue, owner,
             len(KRAKEN_WORKERS[worker]) if worker is not None else len(NAME_TABLE))
    await asyncio.gather(*tasks, return_exceptions=True)
    try:
        await finish(sink, lock)
    finally:
        if legacy_guard is not None:
            legacy_guard.close()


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


# ---------------------------------------------------------------------------------------------------------------
# The command line and --selftest (offline; the router deploy's self-check, kr PLAN LA-KR7)
# ---------------------------------------------------------------------------------------------------------------

USAGE = ("usage: xv_tops.py --venue binance|bybit|okx           record one venue\n"
         "       xv_tops.py --worker kraken-btc-eth|kraken-other   record a Kraken partition\n"
         "       xv_tops.py --layout                           offline JSON ownership/reader contract\n"
         "       xv_tops.py --selftest                         offline self-test: no network, no lock, nothing under /data")


def cli(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if args == ["--layout"]:
        print(json.dumps(worker_layout(), sort_keys=True))
        return 0
    if args == ["--selftest"]:
        return selftest()
    if len(args) == 2 and args[0] == "--worker" and args[1] in KRAKEN_WORKERS:
        asyncio.run(main("kraken", worker=args[1]))
        return 0
    if len(args) == 2 and args[0] == "--venue" and args[1] in VENUES and args[1] != "kraken":
        asyncio.run(main(args[1]))
        return 0
    print(USAGE, file=sys.stderr)
    return 2


class _SelftestDisk:
    def __init__(self, free_gb: float) -> None:
        self.free = int(free_gb * 10**9)

    def __call__(self, path: str):
        return type("St", (), {"f_frsize": 4096, "f_blocks": 10**12 // 4096, "f_bavail": self.free // 4096})()


class _SelftestFiles:
    def __init__(self) -> None:
        self.lines: list[dict] = []

    def write(self, line: str, at_ms: int) -> None:
        self.lines.append(json.loads(line))

    def sync(self, force: bool = False) -> None:
        pass

    def close(self) -> None:
        pass


class _SelftestSocket:
    def __init__(self, clock: list, frames: list, stop: asyncio.Event) -> None:
        self.clock, self.frames, self.stop, self.sent = clock, list(frames), stop, []

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False

    async def send(self, text: str) -> None:
        self.sent.append(text)

    async def recv(self):
        if not self.frames:
            self.stop.set()
            raise websockets.WebSocketException("closed by the selftest")
        at_ns, frame = self.frames.pop(0)
        self.clock[0] = at_ns
        return json.dumps(frame)


def selftest() -> int:
    """Offline checks on built-in samples in a temporary folder. No network request (urlopen and websockets.connect
    are replaced and every call is counted), no lock, nothing written under /data. One PASS or FAIL line per check,
    then "SELFTEST: PASS (n of n checks passed; no network was used)"."""
    global ROOT, now_ns
    results: list[tuple[str, bool, str]] = []
    network: list[str] = []
    saved = (ROOT, urllib.request.urlopen, websockets.connect, log.disabled, now_ns)
    ms0 = 1_792_200_000_000  # 2026-10-17 UTC
    ns0 = ms0 * 1_000_000

    def refused_urlopen(*args, **kwargs):
        network.append("urlopen")
        raise OSError("selftest: no network")

    def refused_connect(*args, **kwargs):
        network.append("websockets.connect")
        raise OSError("selftest: no network")

    def check(name: str, fn) -> None:
        try:
            outcome = fn()
            ok, detail = (outcome, "") if isinstance(outcome, bool) else outcome
        except Exception as exc:  # noqa: BLE001 - a selftest reports every failure as FAIL, never a traceback
            ok, detail = False, f"{type(exc).__name__}: {exc}"
        results.append((name, bool(ok), detail))

    tmp = tempfile.TemporaryDirectory(prefix="xv-selftest-")
    try:
        ROOT = Path(tmp.name)
        urllib.request.urlopen = refused_urlopen
        websockets.connect = refused_connect
        log.disabled = True

        check(f"websockets is {WEBSOCKETS_VERSION} (the recorder's pin)",
              lambda: (getattr(websockets, "__version__", None) == WEBSOCKETS_VERSION,
                       f"found {getattr(websockets, '__version__', None)}"))
        check("Kraken workers partition all13 products exactly once with disjoint output ownership",
              lambda: set(KRAKEN_WORKERS["kraken-btc-eth"]) == {"PF_XBTUSD", "PF_ETHUSD"}
              and len(KRAKEN_WORKERS["kraken-other"]) == 11
              and not set(KRAKEN_WORKERS["kraken-btc-eth"]) & set(KRAKEN_WORKERS["kraken-other"])
              and set().union(*map(set, KRAKEN_WORKERS.values())) == {n["kraken"] for n in NAME_TABLE.values()}
              and len({venue_folder(worker) for worker in WORKERS}) == len(WORKERS)
              and len({summary_folder(worker) for worker in WORKERS}) == len(WORKERS)
              and len({log_path(worker) for worker in WORKERS}) == len(WORKERS)
              and worker_layout()["legacy_kraken_history"]["finished_day_maintainer"] == "kraken-btc-eth")
        check("exactly one Kraken worker subscribes the PF_USDTUSD index",
              lambda: [json.loads(text)["product_ids"] for worker in KRAKEN_WORKERS
                       for text in worker_feed(worker, list(KRAKEN_WORKERS[worker])).subscribe_messages()
                       if json.loads(text).get("feed") == "ticker"] == [[KRAKEN_USDT_INDEX]])
        def scoped_worker_gaps_check():
            for worker in KRAKEN_WORKERS:
                expected = set(KRAKEN_WORKERS[worker]) | ({KRAKEN_USDT_INDEX} if worker == "kraken-btc-eth" else set())
                for reason in ("start", "reconnect", "disk_reserve", "silent"):
                    files = _SelftestFiles()
                    guard = type("Guard", (), {"paused_from": 1})()
                    sink = WorkerSink(files, worker, guard=guard)
                    if reason == "disk_reserve":
                        sink._reserve_pause("kraken")
                    elif reason == "silent":
                        sink.silent("kraken", 1, 2_000_000)
                    else:
                        sink.open_gap("kraken", None, 1, reason)
                    sink.close(2_000_000)
                    if {row["symbol"] for row in files.lines} != expected:
                        return False
                    if any(row["gap"] != "kraken" or row["why"] != reason for row in files.lines):
                        return False
            return True
        check("split start/reconnect/reserve/silent/stop gaps cover only owned books and the owned FX index", scoped_worker_gaps_check)
        check("legacy venue path compatibility: .xv-<venue>.lock, xv/<venue>/, xv/<venue>.log",
              lambda: [lock_name(v) for v in VENUES] == [".xv-binance.lock", ".xv-bybit.lock", ".xv-okx.lock",
                                                         ".xv-kraken.lock"]
              and venue_folder("okx") == ROOT / "xv" / "okx" and log_path("okx") == ROOT / "xv" / "okx.log")
        check("13 Kraken-floor coins on 4 venues (BTC is PF_XBTUSD)",
              lambda: len(NAME_TABLE) == 13 and all(tuple(n) == VENUES for n in NAME_TABLE.values())
              and NAME_TABLE["BTC"]["kraken"] == "PF_XBTUSD")
        check("Binance bookTicker on /public/stream, OKX on 443",
              lambda: BinanceFeed(["BTCUSDT"]).url == BINANCE_WS + "btcusdt@bookTicker"
              and "/public/stream?streams=" in BINANCE_WS and ":443/" in OKX_WS)

        def connect_check():
            clock = [ns0]
            frames = [(ns0 + 5_000_000, {"arg": {"channel": "bbo-tbt", "instId": "BTC-USDT-SWAP"},
                                         "data": [{"bids": [["1", "2"]], "asks": [["3", "4"]], "ts": str(ms0)}]})]
            options, files = [], _SelftestFiles()
            sink = Sink(files)

            async def scenario():
                stop = asyncio.Event()

                def fake_connect(url, **kwargs):
                    options.append(kwargs)
                    return _SelftestSocket(clock, frames, stop)

                class Check:
                    async def accepted(self, venue, stop_event):
                        return ["BTC-USDT-SWAP"]

                websockets.connect = fake_connect
                try:
                    await asyncio.wait_for(run_venue("okx", Check(), sink, stop, ms0 - 1000), 10)
                finally:
                    websockets.connect = refused_connect

            global now_ns
            now_ns = lambda: clock[0]  # noqa: E731
            try:
                asyncio.run(scenario())
            finally:
                now_ns = saved[4]
            kinds = [("gap", r["why"]) if "gap" in r else ("top", r["bid"]) for r in files.lines]
            return (options and all(o.get("compression", "missing") is None for o in options)
                    and kinds == [("gap", "start"), ("top", "1")], f"{options} {kinds}")

        check("compression=None on every connect; a start gap row, then the first top", connect_check)

        def heap_check():
            import random
            rng = random.Random(7)
            book = KrakenBook({"bids": [{"price": float(p), "qty": 1.0} for p in range(1, 501)],
                               "asks": [{"price": float(p), "qty": 1.0} for p in range(501, 1001)], "seq": 1}, 0)
            bids, asks = {float(p): 1.0 for p in range(1, 501)}, {float(p): 1.0 for p in range(501, 1001)}
            for _ in range(2000):
                if rng.random() < 0.5:
                    best = max(bids)
                    book.apply("buy", best, 0.0)
                    del bids[best]
                    price = best - rng.choice((0.0, 1.0, 600.0)) if len(bids) > 5 else best
                    book.apply("buy", price, 2.0)
                    bids[price] = 2.0
                else:
                    best = min(asks)
                    book.apply("sell", best, 0.0)
                    del asks[best]
                    price = best + rng.choice((0.0, 1.0, 600.0))
                    book.apply("sell", price, 2.0)
                    asks[price] = 2.0
                if book.top() != (max(bids), min(asks), bids[max(bids)], asks[min(asks)]):
                    return False, f"{book.top()}"
            return True

        check("the heap book: 2,000 best-level removals match a brute-force top", heap_check)

        def seq_check():
            files = _SelftestFiles()
            sink = Sink(files, top_every_ns=0)
            feed = KrakenFeed(["PF_SOLUSD"])
            snap = {"feed": "book_snapshot", "product_id": "PF_SOLUSD", "timestamp": ms0, "seq": 10,
                    "bids": [{"price": 105.0, "qty": 1.0}], "asks": [{"price": 105.1, "qty": 1.0}]}
            feed.handle(snap, ns0, sink)
            out = feed.handle({"feed": "book", "product_id": "PF_SOLUSD", "side": "buy", "seq": 12, "price": 104.0,
                               "qty": 1.0, "timestamp": ms0}, ns0 + 1_000_000, sink)
            feed.handle(dict(snap, seq=50), ns0 + 9_000_000, sink)
            sent = [json.loads(m) for m in out]
            gap = [r for r in files.lines if "gap" in r]
            return (sent == [{"event": "unsubscribe", "feed": "book", "product_ids": ["PF_SOLUSD"]},
                             {"event": "subscribe", "feed": "book", "product_ids": ["PF_SOLUSD"]}]
                    and gap == [{"gap": "kraken", "symbol": "PF_SOLUSD", "from": ms0, "to": ms0 + 9, "why": "seq",
                                 "rt_ns": ns0 + 9_000_000}], f"{sent} {gap}")

        check("a Kraken book seq jump resubscribes that product and writes a seq gap row", seq_check)

        def conflation_check():
            files = _SelftestFiles()
            sink = Sink(files)
            for at_ms, bid in ((0, "1"), (30, "1.1"), (60, "1.2")):
                sink.top("binance", "BTCUSDT", (bid, "2", "1", "1"), 1, ns0 + at_ms * 1_000_000)
            sink.flush(ns0 + 99_000_000)
            first = [r["bid"] for r in files.lines]
            sink.flush(ns0 + 100_000_000)
            return first == ["1"] and [(r["bid"], r["rt_ns"]) for r in files.lines] == [
                ("1", ns0), ("1.2", ns0 + 60_000_000)]

        check("top rows: the first change at once, the latest merged one when the 100 ms end", conflation_check)

        def reserve_check():
            disk = _SelftestDisk(500)
            clock = [0.0]
            guard = ReserveGuard(statvfs=disk, clock=lambda: clock[0], wall=lambda: ms0)
            files = _SelftestFiles()
            sink = Sink(files, top_every_ns=0, guard=guard)
            sink.top("okx", "X", ("1", "2", "1", "1"), 1, ns0)
            disk.free, clock[0] = 119 * 10**9, 60.0
            sink.top("okx", "X", ("1.1", "2", "1", "1"), 1, ns0 + 1_000_000)
            disk.free, clock[0] = 125 * 10**9, 120.0
            sink.top("okx", "X", ("1.2", "2", "1", "1"), 1, ns0 + 2_000_000)
            disk.free, clock[0] = 131 * 10**9, 180.0
            sink.top("okx", "X", ("1", "2", "1", "1"), 1, ns0 + 3_000_000)
            kinds = [("gap", r["why"]) if "gap" in r else ("top", r["bid"]) for r in files.lines]
            return kinds == [("top", "1"), ("gap", "disk_reserve"), ("top", "1")], str(kinds)

        check("the reserve guard: below 10 % + 20 GB a disk_reserve gap, above + 30 GB a forced top", reserve_check)

        def age_check():
            folder = ROOT / "xv" / "okx"
            folder.mkdir(parents=True)
            for name in ("2019-01-01.jsonl.gz", "2023-05-05.jsonl", "2026-10-16.jsonl"):
                data = b'{"rt_ns":1}\n'
                (folder / name).write_bytes(gzip.compress(data) if name.endswith(".gz") else data)
            maintain(folder, "2026-10-17")
            names = sorted(p.name for p in folder.iterdir())
            return names == ["2019-01-01.jsonl.gz", "2023-05-05.jsonl.gz", "2026-10-16.jsonl.gz"], str(names)

        check("nothing is deleted by age: days from 2019 on are kept (finished ones gzipped)", age_check)

        def summary_check():
            folder = ROOT / "xv" / "bybit"
            folder.mkdir(parents=True)
            rows = [{"venue": "bybit", "symbol": "BTCUSDT", "bid": b, "ask": a, "bid_qty": "1", "ask_qty": "1",
                     "exchange_ts": ms0 + at, "rt_ns": ns0 + at * 1_000_000}
                    for at, b, a in ((100, "10", "11"), (400, "12", "13"), (800, "11", "12.5"))]
            rows.insert(0, {"gap": "bybit", "symbol": None, "from": 1, "to": 2, "why": "start", "rt_ns": ns0})
            (folder / "2026-10-16.jsonl").write_bytes(b"".join(json.dumps(r).encode() + b"\n" for r in rows))
            out = ROOT / "xv-1s" / "bybit"
            maintain(folder, "2026-10-17", out)
            got = [json.loads(x) for x in gzip.decompress((out / "2026-10-16.jsonl.gz").read_bytes()).splitlines()]
            want = [rows[0], {"s": ms0 // 1000, "venue": "bybit", "symbol": "BTCUSDT", "bid": "11", "ask": "12.5",
                              "bid_qty": "1", "ask_qty": "1", "max_bid": "12", "min_ask": "11", "rows": 3, "age_ms": 200}]
            return got == want, str(got)

        check("the 1 s summary: last, max bid, min ask, rows and age per second, and the gap rows", summary_check)

        def lag_check():
            files = _SelftestFiles()
            sink = Sink(files)
            sink.top("kraken", "PF_XBTUSD", ("1", "2", "1", "1"), ms0 - 25, ns0)

            async def scenario():
                stop = asyncio.Event()
                task = asyncio.create_task(lag_reporter(sink, "kraken", stop, every_s=0.05, tick_s=0.01))
                while not files.lines[1:]:
                    await asyncio.sleep(0.01)
                stop.set()
                await task

            asyncio.run(asyncio.wait_for(scenario(), 10))
            row = files.lines[1]
            return (set(row) == {"lag", "loop_p99_ms", "loop_max_ms", "frames", "cpu_s", "symbols", "rt_ns"}
                    and row["symbols"] == {"PF_XBTUSD": {"p50": 25.0, "p99": 25.0}}
                    and isinstance(row["cpu_s"], float), str(row))

        check("a lag row: loop p99 and max, frames, CPU seconds, per-symbol latency p50 and p99", lag_check)

        def silent_check():
            files = _SelftestFiles()
            sink = Sink(files)
            report(sink, "bybit", 600.0, ms0, ns0 + 600_000_000_000)
            return [r.get("why") for r in files.lines] == ["silent"]

        check("a venue with no top row in 10 minutes gets a gap row why silent", silent_check)

        def observations_check():
            clock = [0]
            observed = BinanceObservations(clock_ns=lambda: clock[0])
            files = _SelftestFiles()
            sink = ObservedBinanceSink(files, observed)
            sink.top("binance", "BTCUSDT", ("1", "2", "1", "1"), None, ns0)
            sink.top("binance", "BTCUSDT", ("1", "2", "1", "1"), None, ns0 + 1)
            observed.record("callback", 0, 20_000_000, False, 65537)
            clock[0] = 30_000_000
            first = observed.take()
            sink.top("binance", "BTCUSDT", ("1", "2", "1", "1"), None, ns0 + 2)
            clock[0] = 40_000_000
            second = observed.take()
            return (first["valid"] and second["valid"] and len(first["receivedtops"]) == 13
                    and first["receivedtops"]["BTCUSDT"] == 2 and second["receivedtops"]["BTCUSDT"] == 1
                    and first["callback"]["bytes_max"] == 65537 and first["callback"]["wall_ns_max"] == 20_000_000
                    and first["callback"]["bytes_hist_counts"] == [0, 0, 0, 1, 0]
                    and second["callback"]["calls"] == 0 and len(files.lines) == 1)

        check("Binance bounded observations preserve receivedtops and two independent windows", observations_check)

        check("no network request was made", lambda: (not network, f"attempted: {network}"))
    finally:
        ROOT, urllib.request.urlopen, websockets.connect, log.disabled, now_ns = saved
        COUNTS.update({v: [0, 0] for v in VENUES})
        tmp.cleanup()

    for name, ok, detail in results:
        print(f"{'PASS' if ok else 'FAIL'}  {name}" + ("" if ok or not detail else f"  ({detail})"))
    failed = sum(1 for _, ok, _ in results if not ok)
    print(f"SELFTEST: {'PASS' if not failed else 'FAIL'} ({len(results) - failed} of {len(results)} checks passed;"
          " no network was used)")
    return 0 if not failed else 1


if __name__ == "__main__":
    sys.exit(cli())
