"""One-off edit helper of the 2026-10-17 revision (RC-KR4): brings .cache/recorder/xv_tops.py to the revised plan
(one process per venue, compression=None, lag rows, heap book, reserve guard, no age prune, 1 s summaries, silent
rows, --selftest). Each replacement must match exactly once."""

from pathlib import Path

p = Path(__file__).resolve().parents[3] / "recorder" / "xv_tops.py"
s = p.read_text(encoding="utf-8")


def rep(old: str, new: str) -> None:
    global s
    assert s.count(old) == 1, (old[:100], s.count(old))
    s = s.replace(old, new)


def cut(start: str, end: str, new: str) -> None:
    """Replace from the line starting with `start` up to (not including) `end`."""
    global s
    a = s.index(start)
    b = s.index(end, a)
    s = s[:a] + new + s[b:]


# 1. the docstring
cut('"""Cross-venue top-of-book recorder', "\nimport asyncio\n", '''"""Cross-venue top-of-book recorder for trader-vps (RC-KR4 of .cache/kr-design/PLAN.md section 6.4, 2026-10-16; revised
2026-10-17 to the plan as hardened in its rounds 1 and 2).

The seconds scale of the price differences between the four exchanges was never measured (PLAN 4.10,
U-KR-23). From now on this records the best bid and ask of the 13 Kraken-floor coins on Binance USD-M,
Bybit linear, OKX swaps and Kraken PF_ perpetuals, for the Lab (SL-C10 arm A, the SL-C7 Kraken arm, SL-C12).
Public data only, no key. Stdlib plus websockets 17.2 (the recorder's pin).

* ONE PROCESS PER VENUE (PLAT-05): xv_tops.py --venue binance|bybit|okx|kraken, each with its own flock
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
''')

# 2. imports
rep("import hashlib\nimport json\n", "import hashlib\nimport heapq\nimport json\n")
rep("import logging.handlers\nimport os\n", "import logging.handlers\nimport math\nimport os\n")
rep("import statistics\nimport threading\nimport time\nimport urllib.request\nimport zlib\n",
    "import statistics\nimport sys\nimport tempfile\nimport threading\nimport time\nimport urllib.request\nimport zlib\n")

# 3. constants
rep('''ROOT = Path(os.environ.get("TAPE_ROOT", "/data/tape"))
FOLDER = "xv"
LOCK_NAME = ".xv.lock"
LOG_NAME = "xv.log"

KEEP_DAYS = 90
TOP_EVERY_NS''', '''ROOT = Path(os.environ.get("TAPE_ROOT", "/data/tape"))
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


TOP_EVERY_NS''')
rep('''REPORT_EVERY_S = 600.0
GZIP_LEVEL = 6
''', '''REPORT_EVERY_S = 600.0  # the traffic line, and the silent check of the venue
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
''')
rep('''WS_OPTIONS = {"open_timeout": 20, "close_timeout": 5, "max_size": 2**22, "ping_interval": 20, "ping_timeout": 20}''',
    '''WS_OPTIONS = {"open_timeout": 20, "close_timeout": 5, "max_size": 2**22, "ping_interval": 20, "ping_timeout": 20,
              "compression": None}  # no permessage-deflate on any venue (P10 AMENDMENT 1; U-KR-22)
WEBSOCKETS_VERSION = "17.2"''')

# 4. module state
rep('''# again; gzipping it would replace the whole archived day with those few rows. Both files are kept instead (the
# reader takes both, the prune removes both), logged once per run.
KEPT_BESIDE_ARCHIVE: set[Path] = set()
COUNTS: dict[str, list[int]] = {venue: [0, 0] for venue in VENUES}  # venue -> [frames, bytes] since the last report
''', '''# again; gzipping it would replace the whole archived day with those few rows. Both files are kept instead (the
# reader takes both), logged once per run.
KEPT_BESIDE_ARCHIVE: set[Path] = set()
COUNTS: dict[str, list[int]] = {venue: [0, 0] for venue in VENUES}  # venue -> [frames, bytes] since the last report
LAG_FRAMES: dict[str, int] = {venue: 0 for venue in VENUES}  # venue -> frames since the last lag row
''')

# 5. prune and maintain -> maintain (gzip only) and the 1 s summaries
rep("# Day files, gzip and prune\n", "# Day files, gzip, the 1 s summaries and the reserve guard\n")
cut("def prune(folder: Path, today: dt.date, keep_days: int = KEEP_DAYS) -> list[str]:", "def last_record_ms(folder: Path)", '''def maintain(folder: Path, current_day: str, summaries: Path | None = None, guard=None) -> None:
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
    return {"s": second, "venue": last.get("venue"), "symbol": last.get("symbol"), "bid": last.get("bid"),
            "ask": last.get("ask"), "bid_qty": last.get("bid_qty"), "ask_qty": last.get("ask_qty"),
            "max_bid": entry["max_bid"], "min_ask": entry["min_ask"], "rows": entry["rows"],
            "age_ms": (second + 1) * 1000 - seen_ms}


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
                        data = line.encode() + b"\\n"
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


''')

# 6. the day file reads the guard before it opens a new day
rep('''    def __init__(self, folder: Path) -> None:
        self.folder = folder
        folder.mkdir(parents=True, exist_ok=True)
        self.day = ""
        self.day_end_ms = 0''', '''    def __init__(self, folder: Path, guard=None) -> None:
        self.folder = folder
        folder.mkdir(parents=True, exist_ok=True)
        self.guard = guard
        self.day = ""
        self.day_end_ms = 0''')
rep('''    def _open(self, day: str) -> None:
        self.close()
        self.day = day''', '''    def _open(self, day: str) -> None:
        if self.guard is not None:
            self.guard.allow(force=True)  # statvfs before a new day file; the sink acts on a pause at its next row
        self.close()
        self.day = day''')

# 7. the sink: guard, lag rows, latency samples, top-row counts
rep('''    def __init__(self, files, top_every_ns: int = TOP_EVERY_NS, index_every_ns: int = INDEX_EVERY_NS) -> None:
        self.files = files
        self.every = {"top": top_every_ns, "index": index_every_ns}
        self.written: dict[tuple, tuple] = {}  # key -> (state, the clock of that write in ns)
        self.pending: dict[tuple, tuple] = {}  # key -> (state, exchange_ts, rt_ns): merged, not yet written
        self.gaps: dict[tuple, tuple] = {}  # (venue, symbol or None) -> (from_ms, why)
        self.rows = 0

    def top(self, venue: str, symbol: str, state: tuple, exchange_ts: int | None, rt_ns: int) -> None:
        """``state`` = (bid, ask, bid_qty, ask_qty) as strings (None for an empty side)."""
        self._offer((venue, symbol, "top"), state, exchange_ts, rt_ns)''', '''    def __init__(self, files, top_every_ns: int = TOP_EVERY_NS, index_every_ns: int = INDEX_EVERY_NS, guard=None) -> None:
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
        self._offer((venue, symbol, "top"), state, exchange_ts, rt_ns)''')
rep('''    def _offer(self, key: tuple, state: tuple, exchange_ts: int | None, rt_ns: int) -> None:
        if self.gaps:''', '''    def lag(self, row: dict) -> None:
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
        if self.gaps:''')
rep('''        """Write every merged row whose 100 ms (or 1 s) are over, then flush the file."""
        due = []''', '''        """Write every merged row whose 100 ms (or 1 s) are over, then flush the file."""
        if self.guard is not None and self.pending and not self.guard.allow():
            for venue in {k[0] for k in self.pending}:
                self._reserve_pause(venue)
        due = []''')
rep('''        self.files.write(json.dumps(row, separators=(",", ":")), rt_ns // 1_000_000)
        self.written[key] = (state, clock_ns)
        self.rows += 1''', '''        self.files.write(json.dumps(row, separators=(",", ":")), rt_ns // 1_000_000)
        self.written[key] = (state, clock_ns)
        self.rows += 1
        if kind == "top":
            self.top_rows[venue] = self.top_rows.get(venue, 0) + 1''')
rep('''    def _gap_row(self, scope: tuple, gap: tuple, to_ms: int, rt_ns: int) -> None:
        venue, symbol = scope
        from_ms, why = gap
        row = {"gap": venue, "symbol": symbol, "from": from_ms, "to": to_ms, "why": why, "rt_ns": rt_ns}
        self.files.write(json.dumps(row, separators=(",", ":")), to_ms)
        self.rows += 1''', '''    def _gap_row(self, scope: tuple, gap: tuple, to_ms: int, rt_ns: int) -> None:
        venue, symbol = scope
        from_ms, why = gap
        row = {"gap": venue, "symbol": symbol, "from": from_ms, "to": to_ms, "why": why, "rt_ns": rt_ns}
        self.files.write(json.dumps(row, separators=(",", ":")), to_ms)
        self.rows += 1

    def silent(self, venue: str, from_ms: int, rt_ns: int) -> None:
        """A closed gap row why "silent" over a window with no top row; the next top of each symbol is written."""
        self._gap_row((venue, None), (from_ms, "silent"), rt_ns // 1_000_000, rt_ns)
        for key in [k for k in self.written if k[0] == venue]:
            del self.written[key]''')

# 8. the heap book
cut("class KrakenBook:", "class KrakenFeed:", '''class KrakenBook:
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


''')

# 9. frames for the lag rows
rep('''                        counts[0] += 1
                        counts[1] += len(raw)''', '''                        counts[0] += 1
                        counts[1] += len(raw)
                        LAG_FRAMES[venue] = LAG_FRAMES.get(venue, 0) + 1''')

# 10. maintenance, report, lag rows, logging, main, cli and the selftest
cut("async def maintenance(files: DayFile, sink: Sink, stop: asyncio.Event) -> None:", "def take_lock(path: Path):", '''async def maintenance(files: DayFile, sink: Sink, venue: str, stop: asyncio.Event) -> None:
    """The gzip of finished days and their 1 s summaries every minute; the traffic line and the silent check every
    10 minutes. Nothing is deleted."""
    reported = time.monotonic()
    window_from = now_ms()
    while not stop.is_set():
        current = files.day or utc_day(now_ms())
        try:
            await asyncio.to_thread(maintain, files.folder, current, summary_folder(venue), sink.guard)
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
    COUNTS[venue] = [0, 0]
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
    while not stop.is_set():
        before = clock()
        await asyncio.sleep(tick_s)
        after = clock()
        delays.append(max(0.0, after - before - tick_s) * 1000)
        if after - start >= every_s:
            used = cpu_seconds()
            symbols = {s: {"p50": _ms(percentile(v, 50)), "p99": _ms(percentile(v, 99))}
                       for s, v in sorted(sink.take_latency().items()) if v}
            row = {"lag": venue, "loop_p99_ms": _ms(percentile(delays, 99)), "loop_max_ms": _ms(max(delays)),
                   "frames": LAG_FRAMES.get(venue, 0), "cpu_s": round(used - cpu, 3), "symbols": symbols, "rt_ns": now_ns()}
            try:
                sink.lag(row)
            except OSError as exc:
                log.error("lag row: %s: %s", type(exc).__name__, exc)
            delays, start, cpu, LAG_FRAMES[venue] = [], after, used, 0


''')
rep('''def setup_logging() -> None:
    ROOT.mkdir(parents=True, exist_ok=True)
    handler = logging.handlers.RotatingFileHandler(ROOT / LOG_NAME, maxBytes=5_000_000, backupCount=3)''',
    '''def setup_logging(venue: str) -> None:
    log_path(venue).parent.mkdir(parents=True, exist_ok=True)
    handler = logging.handlers.RotatingFileHandler(log_path(venue), maxBytes=5_000_000, backupCount=3)''')
cut("async def main() -> None:", "async def finish(sink: Sink, lock) -> None:", '''async def main(venue: str) -> None:
    """One venue's recorder: its lock, folder, log, guard, sink, the venue task, the flusher, maintenance and lag rows."""
    setup_logging(venue)
    lock = take_lock(ROOT / lock_name(venue))
    if lock is None:
        log.error("another xv tops recorder holds %s; exiting", ROOT / lock_name(venue))
        return
    stop = asyncio.Event()
    guard = ReserveGuard()
    files = DayFile(venue_folder(venue), guard)
    start_from = await asyncio.to_thread(last_record_ms, files.folder) or now_ms()
    sink = Sink(files, guard=guard)
    check = NameCheck()
    tasks = [asyncio.create_task(run_venue(venue, check, sink, stop, start_from), name=venue),
             asyncio.create_task(flusher(sink, stop), name="flusher"),
             asyncio.create_task(maintenance(files, sink, venue, stop), name="maintenance"),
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
    log.info("xv tops recorder started (pid %d, venue %s, %d coins)", os.getpid(), venue, len(NAME_TABLE))
    await asyncio.gather(*tasks, return_exceptions=True)
    await finish(sink, lock)


''')
rep('''if __name__ == "__main__":
    asyncio.run(main())
''', r'''# ---------------------------------------------------------------------------------------------------------------
# The command line and --selftest (offline; the router deploy's self-check, kr PLAN LA-KR7)
# ---------------------------------------------------------------------------------------------------------------

USAGE = ("usage: xv_tops.py --venue binance|bybit|okx|kraken   record one venue (flock /data/tape/.xv-<venue>.lock)\n"
         "       xv_tops.py --selftest                         offline self-test: no network, no lock, nothing under /data")


def cli(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if args == ["--selftest"]:
        return selftest()
    if len(args) == 2 and args[0] == "--venue" and args[1] in VENUES:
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
        check("one process per venue: --venue, .xv-<venue>.lock, xv/<venue>/, xv/<venue>.log",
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
''')
p.write_text(s, encoding="utf-8", newline="\n")
print("ok")
