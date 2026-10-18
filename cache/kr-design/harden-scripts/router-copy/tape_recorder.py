"""Temporary market-tape recorder for trader-vps (the user's approval of 2026-10-15).

Binance keeps no history of liquidations and only about 30 days of the futures statistics, so this
records them from today until the program's own Phase 3 hub runs on the router and takes over:

* liquidations: USD-M from the all-market stream ``!forceOrder@arr`` on fstream's routed ``/market/ws``
  path (the legacy ``/ws`` path went silent when Binance decommissioned it on 2026-04-23); COIN-M from
  the per-symbol ``<symbol>@forceOrder`` streams of every TRADING COIN-M contract, combined on one
  dstream connection (measured on 2026-10-15: dstream's all-market ``!`` streams now carry USD-M data,
  so they cannot be used for COIN-M). Binance pushes at most one liquidation per symbol per second,
  so counts are lower bounds.
  One JSON line per message: {"rt": local receive time in ms, "m": the raw message}.
* futures statistics for every TRADING USD-M perpetual: openInterestHist, takerlongshortRatio and
  basis at period 5m. The first pass backfills the 30 days Binance still has; afterwards each
  symbol is refreshed every hour. Rows are appended once each (deduplicated by timestamp).

* spreads: the best bid and ask of every USD-M and COIN-M contract every 5 minutes (books/um, books/cm);
* depth: a 20-level book snapshot of every TRADING USD-M contract once per 30 minutes, evenly spaced
  (depth/um), added on 2026-10-15 under the Phase 12 default Q11 (lost book history cannot be recovered).

Public data only, no key. Requests to /futures/data/* are paced to at most 300 per 5 minutes (the
documented IP limit is 1000 per 5 minutes); a 418 or 429 stops all polling for the time Binance
asks. Files live under /data/tape (the persistent NVMe); finished days are gzipped. One instance
only (flock on /data/tape/.lock). Stdlib plus websockets 17.2 (the project's own pin).

Crash safety (LA-2 of .cache/p17-design/PLAN.md): a day is gzipped to .jsonl.gz.tmp, fsynced, read back
and compared, renamed, and only then is the .jsonl deleted; a torn last line (bytes after the last
newline) is cut when a day file is opened; writes are flushed at once and fsynced at most once a second;
each liquidation stream starts with a gap row from the last record of the previous run to its first
new message.
"""

import asyncio
import contextlib
import datetime as dt
import fcntl
import gzip
import hashlib
import json
import logging
import logging.handlers
import os
import time
import urllib.error
import urllib.parse
import urllib.request
import zlib
from collections import deque
from pathlib import Path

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


def utc_day(ms: int) -> str:
    return dt.datetime.fromtimestamp(ms / 1000, dt.UTC).strftime("%Y-%m-%d")


def now_ms() -> int:
    return time.time_ns() // 1_000_000


def fsync_dir(folder: Path) -> None:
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


def gzip_day(path: Path) -> bool:
    """X.jsonl -> X.jsonl.gz with no window of loss: write X.jsonl.gz.tmp, fsync, read it back and compare,
    rename, fsync the folder, and only then delete X.jsonl. False (X.jsonl kept) when the read-back differs."""
    trim_torn_tail(path)
    target = path.with_name(path.name + ".gz")
    tmp = path.with_name(path.name + ".gz.tmp")
    plain, packed = hashlib.sha256(), hashlib.sha256()
    with open(path, "rb") as src, open(tmp, "wb") as raw:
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
        log.error("gzip of %s does not read back (%s: %s); the plain file is kept", path, type(exc).__name__, exc)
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


def last_record_ms(folder: Path) -> int | None:
    """The "rt" of the last complete record in the newest day file (.jsonl or .jsonl.gz) of a folder;
    an older file is read when the newest has none. None when there is no record at all."""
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
                return int(json.loads(raw)["rt"])
    return None


class DayFiles:
    """Append-only JSONL files per UTC day; earlier days are gzipped once a newer day starts.
    Every write is flushed; the file is fsynced at most once a second (and on close)."""

    def __init__(self, folder: Path) -> None:
        self.folder = folder
        folder.mkdir(parents=True, exist_ok=True)
        self.day = ""
        self.handle = None
        self.synced = 0.0

    def write(self, line: str, at_ms: int) -> None:
        day = utc_day(at_ms)
        if day != self.day:
            self.close()
            self.day = day
            path = self.folder / f"{day}.jsonl"
            trim_torn_tail(path)
            self.handle = open(path, "a", encoding="utf-8")  # noqa: SIM115
            self.compress_old()
        assert self.handle is not None
        self.handle.write(line + "\n")
        self.handle.flush()
        now = time.monotonic()
        if now - self.synced >= 1.0:
            os.fsync(self.handle.fileno())
            self.synced = now

    def compress_old(self) -> None:
        for path in sorted(self.folder.glob("*.jsonl")):
            if path.stem < self.day:
                try:
                    gzip_day(path)
                except OSError as exc:
                    log.error("gzip of %s failed (%s: %s); the plain file is kept", path, type(exc).__name__, exc)
                    path.with_name(path.name + ".gz.tmp").unlink(missing_ok=True)

    def close(self) -> None:
        if self.handle is not None:
            self.handle.flush()
            os.fsync(self.handle.fileno())
            self.handle.close()
            self.handle = None


def coinm_url() -> str:
    """One combined dstream URL with <symbol>@forceOrder for every TRADING COIN-M contract."""
    request = urllib.request.Request(f"{DAPI}/dapi/v1/exchangeInfo", headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=HTTP_TIMEOUT_S) as response:  # noqa: S310 - fixed https host
        body = json.loads(response.read())
    symbols = sorted(s["symbol"].lower() for s in body.get("symbols", []) if s.get("contractStatus") == "TRADING")
    if not symbols:
        raise OSError("no TRADING COIN-M symbols")
    return CM_COMBINED + "/".join(f"{s}@forceOrder" for s in symbols[:200])


async def record_stream(name: str, url_of, stop: asyncio.Event) -> None:
    files = DayFiles(ROOT / "liquidations" / name)
    gaps = DayFiles(ROOT / "liquidations" / f"{name}-gaps")
    backoff = 1.0
    # The first gap runs from the last record of the previous run (or from this start, when there is
    # none) to the first new message; reconnects before that message lie inside it.
    start_gap: int | None = await asyncio.to_thread(last_record_ms, files.folder) or now_ms()
    down_since: int | None = None
    try:
        while not stop.is_set():
            try:
                url = await asyncio.to_thread(url_of)
                async with websockets.connect(url, open_timeout=20, close_timeout=5, max_size=2**22) as ws:
                    log.info("%s: connected (%d streams)", name, url.count("@"))
                    if down_since is not None:
                        up = now_ms()
                        gaps.write(json.dumps({"from": down_since, "to": up}), up)
                        down_since = None
                    backoff = 1.0
                    async for message in ws:
                        received = now_ms()
                        row = json.dumps({"rt": received, "m": json.loads(message)}, separators=(",", ":"))
                        if start_gap is not None:
                            gaps.write(json.dumps({"from": start_gap, "to": received}), received)
                            start_gap = None
                        files.write(row, received)
                        if stop.is_set():
                            break
            except (OSError, ValueError, websockets.WebSocketException, asyncio.TimeoutError, json.JSONDecodeError) as exc:
                log.warning("%s: %s: %s", name, type(exc).__name__, exc)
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
            now = time.monotonic()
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
        self.paused_until = max(self.paused_until, time.monotonic() + seconds)


def http_get(path: str, params: dict[str, str]) -> tuple[int, object, dict[str, str]]:
    url = f"{FAPI}{path}?{urllib.parse.urlencode(params)}"
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(request, timeout=HTTP_TIMEOUT_S) as response:  # noqa: S310 - fixed https host
            return response.status, json.loads(response.read()), dict(response.headers)
    except urllib.error.HTTPError as exc:
        return exc.code, None, dict(exc.headers or {})


async def fetch(pacer: Pacer, path: str, params: dict[str, str]) -> object | None:
    await pacer.wait()
    status, body, headers = await asyncio.to_thread(http_get, path, params)
    if status in (418, 429):
        retry = float(headers.get("Retry-After") or 120)
        log.warning("rate limited (%s) on %s; pausing %.0f s", status, path, retry)
        pacer.pause(retry)
        return None
    if status != 200:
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
            with open(self.path, "rb") as handle:
                with contextlib.suppress(OSError):
                    handle.seek(-4096, os.SEEK_END)
                for raw in handle.read().splitlines()[-5:]:
                    with contextlib.suppress(ValueError, KeyError, TypeError):
                        self.last = max(self.last, int(json.loads(raw)["timestamp"]))

    def append(self, rows: list[dict[str, object]]) -> int:
        fresh = sorted((r for r in rows if int(r.get("timestamp", 0)) > self.last), key=lambda r: int(r["timestamp"]))
        if fresh:
            with open(self.path, "a", encoding="utf-8") as handle:
                for row in fresh:
                    handle.write(json.dumps(row, separators=(",", ":")) + "\n")
            self.last = int(fresh[-1]["timestamp"])
        return len(fresh)


async def poll_symbol(pacer: Pacer, symbol: str, files: dict[tuple[str, str], MetricFile]) -> int:
    added = 0
    for metric, (path, key, extra) in METRICS.items():
        mf = files.setdefault((metric, symbol), MetricFile(metric, symbol))
        start = mf.last + 1 if mf.last else now_ms() - BACKFILL_DAYS * 86_400_000
        end_all = now_ms() - PERIOD_MS
        while start < end_all:
            # basis refuses startTime without endTime (-1102); a window of PAGE periods is one page.
            end = min(start + PAGE * PERIOD_MS - 1, end_all)
            params = {key: symbol, "period": PERIOD, "limit": str(PAGE), "startTime": str(start), "endTime": str(end)} | extra
            body = await fetch(pacer, path, params)
            if not isinstance(body, list):
                break  # an error or a rate-limit pause: the next pass retries from mf.last
            added += mf.append([r for r in body if isinstance(r, dict)])
            start = end + 1  # an empty window (no data yet, for example before a listing) is skipped
    return added


async def poll_statistics(stop: asyncio.Event) -> None:
    pacer = Pacer()
    files: dict[tuple[str, str], MetricFile] = {}
    while not stop.is_set():
        began = time.monotonic()
        symbols = await perpetual_symbols(pacer)
        added = 0
        for symbol in symbols:
            if stop.is_set():
                break
            try:
                added += await poll_symbol(pacer, symbol, files)
            except (OSError, ValueError, TypeError) as exc:
                log.warning("statistics %s: %s: %s", symbol, type(exc).__name__, exc)
        log.info("statistics pass: %d symbols, %d new rows, %.0f s", len(symbols), added, time.monotonic() - began)
        with contextlib.suppress(asyncio.TimeoutError):
            await asyncio.wait_for(stop.wait(), timeout=max(60.0, REFRESH_S - (time.monotonic() - began)))


BOOK_EVERY_S = 300.0
DEPTH_EVERY_S = 1800.0
DEPTH_LIMIT = 20


async def get_json(url: str) -> object | None:
    """One public GET on fapi or dapi (request weight, not the /futures/data limit); None on any error."""
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})

    def call() -> tuple[int, object, dict[str, str]]:
        try:
            with urllib.request.urlopen(request, timeout=HTTP_TIMEOUT_S) as response:  # noqa: S310 - fixed https hosts
                return response.status, json.loads(response.read()), dict(response.headers)
        except urllib.error.HTTPError as exc:
            return exc.code, None, dict(exc.headers or {})

    status, body, headers = await asyncio.to_thread(call)
    if status in (418, 429):
        retry = float(headers.get("Retry-After") or 120)
        log.warning("rate limited (%s) on %s; pausing %.0f s", status, url.split("?")[0], retry)
        await asyncio.sleep(retry)
        return None
    if status != 200:
        log.warning("HTTP %s on %s", status, url)
        return None
    return body


async def wait_until(stop: asyncio.Event, deadline: float) -> None:
    with contextlib.suppress(asyncio.TimeoutError):
        await asyncio.wait_for(stop.wait(), timeout=max(0.0, deadline - time.monotonic()))


async def poll_books(stop: asyncio.Event) -> None:
    """Best bid and ask of EVERY contract, USD-M and COIN-M, every 5 minutes (spreads; weight 5 + 2)."""
    files = {"um": DayFiles(ROOT / "books" / "um"), "cm": DayFiles(ROOT / "books" / "cm")}
    urls = {"um": f"{FAPI}/fapi/v1/ticker/bookTicker", "cm": f"{DAPI}/dapi/v1/ticker/bookTicker"}
    while not stop.is_set():
        began = time.monotonic()
        for venue, url in urls.items():
            try:
                body = await get_json(url)
            except (OSError, ValueError) as exc:
                log.warning("books %s: %s: %s", venue, type(exc).__name__, exc)
                continue
            if isinstance(body, list):
                received = now_ms()
                files[venue].write(json.dumps({"rt": received, "rows": body}, separators=(",", ":")), received)
        await wait_until(stop, began + BOOK_EVERY_S)


async def poll_depth(stop: asyncio.Event) -> None:
    """A 20-level book snapshot of every TRADING USD-M contract once per 30 minutes, evenly spaced
    (weight 2 each: about 53 weight a minute for about 800 contracts, about 2% of the IP limit)."""
    files = DayFiles(ROOT / "depth" / "um")
    while not stop.is_set():
        began = time.monotonic()
        info = await get_json(f"{FAPI}/fapi/v1/exchangeInfo")
        symbols = sorted(s["symbol"] for s in info.get("symbols", []) if s.get("status") == "TRADING") if isinstance(info, dict) else []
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
                row = {"rt": received, "s": symbol, "E": body.get("E"), "T": body.get("T"), "b": body.get("bids"), "a": body.get("asks")}
                files.write(json.dumps(row, separators=(",", ":")), received)
                taken += 1
            await wait_until(stop, began + (i + 1) * gap)
        log.info("depth pass: %d of %d symbols, %.0f s", taken, len(symbols), time.monotonic() - began)
        if not symbols:
            await wait_until(stop, began + 300.0)


IP_WATCH_EVERY_S = 300.0


async def watch_public_ip(stop: asyncio.Event) -> None:
    """How often the home public IP changes (the user's ISP gives no static IP; 2026-10-16). Every 5 minutes
    it reads Cloudflare's trace page and writes a row ONLY when the address changes, keeping a short hash of
    it, never the address itself (ipwatch/<day>.jsonl: rt and h)."""
    files = DayFiles(ROOT / "ipwatch")
    last = ""
    while not stop.is_set():
        began = time.monotonic()
        try:
            def read() -> str:
                req = urllib.request.Request("https://1.1.1.1/cdn-cgi/trace", headers={"User-Agent": USER_AGENT})
                with urllib.request.urlopen(req, timeout=HTTP_TIMEOUT_S) as r:  # noqa: S310 - fixed https host
                    text = r.read().decode("ascii", "replace")
                return next((line[3:].strip() for line in text.splitlines() if line.startswith("ip=")), "")

            ip = await asyncio.to_thread(read)
            if ip:
                digest = hashlib.sha256(ip.encode()).hexdigest()[:12]
                if digest != last:
                    received = now_ms()
                    files.write(json.dumps({"rt": received, "h": digest}, separators=(",", ":")), received)
                    if last:
                        log.info("public IP changed (hash %s)", digest)
                    last = digest
        except (OSError, ValueError) as exc:
            log.warning("ip watch: %s: %s", type(exc).__name__, exc)
        await wait_until(stop, began + IP_WATCH_EVERY_S)


def setup_logging() -> None:
    ROOT.mkdir(parents=True, exist_ok=True)
    handler = logging.handlers.RotatingFileHandler(ROOT / "recorder.log", maxBytes=5_000_000, backupCount=3)
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    logging.basicConfig(level=logging.INFO, handlers=[handler])


async def main() -> None:
    setup_logging()
    lock = open(ROOT / ".lock", "w")  # noqa: SIM115 - held for the life of the process
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        log.error("another recorder holds %s; exiting", ROOT / ".lock")
        return
    lock.write(str(os.getpid()))
    lock.flush()
    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    import signal

    tasks = [
        asyncio.create_task(record_stream("um", lambda: UM_LIQUIDATIONS, stop)),
        asyncio.create_task(record_stream("cm", coinm_url, stop)),
    ]
    tasks.append(asyncio.create_task(poll_statistics(stop)))
    tasks.append(asyncio.create_task(poll_books(stop)))
    tasks.append(asyncio.create_task(poll_depth(stop)))
    tasks.append(asyncio.create_task(watch_public_ip(stop)))

    def shutdown() -> None:
        # A quiet stream would wait for its next message before seeing ``stop``: cancel instead.
        stop.set()
        for task in tasks:
            task.cancel()

    for sig in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):
        loop.add_signal_handler(sig, shutdown)
    log.info("recorder started (pid %d)", os.getpid())
    await asyncio.gather(*tasks, return_exceptions=True)
    log.info("recorder stopped")


if __name__ == "__main__":
    asyncio.run(main())
