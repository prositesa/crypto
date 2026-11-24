"""Free public market recording for the router; no account or trading requests.

Each published batch is an independently verified gzip file under its UTC day.
History and live recording use the same pinned Binance symbol inventory. Records
retain exchange payloads; overlapping REST pages are intentionally deduplicated
by their source timestamp by downstream readers, never silently discarded here.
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
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import deque
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
from typing import Any, Protocol, TextIO

import websockets

LOG = logging.getLogger("public-market")
HOSTS = {
    "binance": "https://fapi.binance.com",
    "bybit": "https://api.bybit.com",
    "okx": "https://www.okx.com",
}
PERIOD_MS = {
    "5m": 300_000,
    "5min": 300_000,
    "15min": 900_000,
    "30min": 1_800_000,
    "1h": 3_600_000,
    "1H": 3_600_000,
    "4h": 14_400_000,
    "1d": 86_400_000,
    "1D": 86_400_000,
}
NAME = re.compile(r"[A-Za-z0-9_-]+\Z")
FLOOR_EXTRA_BYTES = 20 * 10**9
SYMBOL_COUNT = 50
REST_PAGE_SIZE = 500
ID_WINDOW = 100_000
WS_ARGS_LIMIT = 20_000
HEARTBEAT_S = 20
STABLE_STREAM_S = 60
NIGHT_BEGIN_UTC = 21
NIGHT_END_UTC = 3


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


def publish_bytes(path: Path, body: bytes, *, replace: bool = False) -> None:
    """Durable complete publication; an existing archive is never overwritten."""
    path.parent.mkdir(parents=True, exist_ok=True)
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
        root.mkdir(parents=True, exist_ok=True)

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
            raise ValueError(f"public API refused: {value.get('retCode', value.get('code'))}")
        return value


async def select_symbols(http: PublicGET) -> dict[str, Any]:
    instruments = mapping(await http.get("binance", "/fapi/v1/exchangeInfo"))
    eligible = {
        row["symbol"]
        for row in instruments["symbols"]
        if row["status"] == "TRADING"
        and row["contractType"] == "PERPETUAL"
        and row["quoteAsset"] == "USDT"
    }
    tickers = sequence(await http.get("binance", "/fapi/v1/ticker/24hr"))
    ranked = sorted(
        (row for row in tickers if row["symbol"] in eligible),
        key=lambda row: Decimal(row["quoteVolume"]),
        reverse=True,
    )[:SYMBOL_COUNT]
    if len(ranked) != SYMBOL_COUNT or len({row["symbol"] for row in ranked}) != SYMBOL_COUNT:
        raise ValueError("exactly fifty distinct live USDT perpetuals required")
    return {
        "schema": 1,
        "selected_ms": now_ms(),
        "selection": "24h quoteVolume; TRADING USDT perpetual",
        "symbols": [row["symbol"] for row in ranked],
        "quote_volumes": {row["symbol"]: row["quoteVolume"] for row in ranked},
    }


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
            or self.period not in PERIOD_MS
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
        response = mapping(await http.get("okx", path, params))
        return [{"ts": int(row[0]), "data": row} for row in response["data"]]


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


async def ratio_catalogue(http: PublicGET, *, history: bool) -> list[Ratio]:
    symbols = await bybit_symbols(http)
    by_periods = ("5min", "15min", "30min", "1h", "4h", "1d") if history else ("5min",)
    specs = [
        Ratio("bybit", symbol, "long_short", period)
        for period in by_periods
        for symbol in sorted(symbols)
    ]
    coins = mapping(await http.get("okx", "/api/v5/rubik/stat/trading-data/support-coin"))["data"][
        "contract"
    ]
    ok_periods = ("5m", "1H", "1D") if history else ("5m",)
    # Oldest short-retention OKX data first, then Bybit's broader catalogue.
    return [
        Ratio("okx", coin, metric, period)
        for period in ok_periods
        for coin in sorted(coins)
        for metric in ("long_short", "taker")
    ] + specs


async def ratios(root: Path, *, once: bool, history: bool) -> None:  # noqa: C901, PLR0912 -- One explicit data-write-before-cursor history loop.
    journal, http = Journal(root), PublicHTTP()
    while True:
        specs = await ratio_catalogue(http, history=history)
        failures = 0
        for spec in specs:
            try:
                cursor_path = (
                    root / "progress" / ("history" if history else "latest") / (spec.area + ".json")
                )
                state = json.loads(cursor_path.read_bytes()) if cursor_path.exists() else {}
                catchup = history and state.get("complete", False)
                before = state.get("before") if history and not catchup else None
                while True:
                    hour = dt.datetime.fromtimestamp(now_ms() / 1000, dt.UTC).hour
                    if history and not (hour >= NIGHT_BEGIN_UTC or hour < NIGHT_END_UTC):
                        break
                    rows = await spec.page(http, before=before)
                    if before is not None and any(row["ts"] > before for row in rows):
                        raise ValueError("history endpoint ignored its end boundary")  # noqa: TRY301 -- Item failure is recorded and other instruments continue.
                    # Keep exchange values verbatim, including updates to the current bar.
                    kept = (
                        rows
                        if history and not catchup
                        else [row for row in rows if row["ts"] >= state.get("latest", 0)]
                    )
                    await asyncio.to_thread(journal.publish, spec.area, kept)
                    if catchup:
                        state = {
                            **state,
                            "checked_ms": now_ms(),
                            "latest": max([state.get("latest", 0), *(row["ts"] for row in rows)]),
                        }
                    elif rows:
                        oldest, latest = (
                            min(row["ts"] for row in rows),
                            max(row["ts"] for row in rows),
                        )
                        if before is not None and oldest >= before:
                            raise ValueError("ratio history page did not advance")  # noqa: TRY301 -- Item failure is recorded and other instruments continue.
                        state = {
                            "before": oldest - 1,
                            "latest": max(latest, state.get("latest", 0)),
                            "checked_ms": now_ms(),
                            "complete": False,
                        }
                        before = oldest - 1
                    else:
                        state = {**state, "checked_ms": now_ms(), "complete": history}
                    await asyncio.to_thread(
                        publish_bytes, cursor_path, canonical(state), replace=True
                    )
                    if not history or catchup or not rows:
                        break
            except (OSError, ValueError, KeyError, TypeError):
                failures += 1
                LOG.exception("ratio %s failed", spec.area)
        if once:
            if failures:
                raise RuntimeError(f"{failures} public ratio jobs failed")
            return
        await asyncio.sleep(300 if not history else 3600)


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

    def observe(self, message: dict[str, Any]) -> None:
        for trade in message["data"]:
            symbol, side, stamp = trade["s"], trade["S"], trade["T"]
            if (
                NAME.fullmatch(symbol) is None
                or side not in ("Buy", "Sell")
                or type(stamp) is not int
                or stamp < 0
            ):
                raise ValueError("invalid Bybit public trade")
            identity = (symbol, trade["i"])
            if identity in self.ids:
                continue
            quantity, price = Decimal(trade["v"]), Decimal(trade["p"])
            if not quantity.is_finite() or not price.is_finite() or quantity <= 0 or price <= 0:
                raise ValueError("positive finite public trade values required")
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
    progress = root / "progress" / "streams" / f"{venue}.json"
    previous = mapping(json.loads(progress.read_bytes())) if progress.exists() else {}
    down_since: int | None = previous.get("latest_ms", now_ms())

    def flush(*, final: bool = False) -> None:
        latest = max((row["ts"] for row in batch.rows), default=0)
        batch.flush()
        if takers is not None:
            latest = max(latest, takers.flush(journal, all_rows=final))
        if latest:
            publish_bytes(progress, canonical({"latest_ms": latest}), replace=True)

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
                        value = json.loads(message)
                        if venue == "binance":
                            data = value.get("data", value)
                            ready = data.get("e") == "aggTrade" and data.get("s") in symbols
                        else:
                            ready = str(value.get("topic", "")).startswith("publicTrade.") and bool(
                                value.get("data")
                            )
                            if value.get("success") is False:
                                raise ValueError("Bybit subscription refused")  # noqa: TRY301 -- Reconnect the refused external subscription with backoff.
                        if ready:
                            if down_since is not None:
                                gaps.append({"from_ms": down_since, "to_ms": now_ms()})
                                gaps.flush()
                                down_since = None
                            if takers is None:
                                batch.append(value)
                            else:
                                takers.observe(value)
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
        flush(final=True)
        if down_since is not None:
            gaps.append({"from_ms": down_since, "to_ms": None, "stopped_ms": now_ms()})
            gaps.flush()


async def live(root: Path, symbols: list[str]) -> None:
    async def bybit_stream() -> None:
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

    async with asyncio.TaskGroup() as group:
        group.create_task(stream(root, symbols, "binance"))
        group.create_task(bybit_stream())


def take_lock(root: Path, name: str) -> TextIO:
    root.mkdir(parents=True, exist_ok=True)
    handle = (root / f".{name}.lock").open("a+")
    try:
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BaseException:
        handle.close()
        raise
    return handle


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


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", nargs="?", choices=("select", "ratios", "history", "live"))
    parser.add_argument("--selftest", action="store_true")
    parser.add_argument("--root", type=Path, default=Path("/data/tape/public-market"))
    parser.add_argument(
        "--inventory", type=Path, default=Path("/data/recorder/market-symbols.json")
    )
    parser.add_argument("--once", action="store_true")
    args = parser.parse_args()
    if os.name != "posix":
        parser.error("Linux only")
    if args.selftest:
        selftest()
        return 0
    if args.mode is None:
        parser.error("a recording mode is required")
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    if args.mode == "select":
        publish_bytes(args.inventory, canonical(asyncio.run(select_symbols(PublicHTTP()))))
        print(args.inventory.read_text(encoding="utf-8"))
        return 0
    with take_lock(args.root, args.mode):
        loop = asyncio.SelectorEventLoop()
        try:
            job = (
                live(args.root, inventory(args.inventory))
                if args.mode == "live"
                else ratios(args.root, once=args.once, history=args.mode == "history")
            )
            task = loop.create_task(job)
            for sig in (signal.SIGINT, signal.SIGTERM):
                loop.add_signal_handler(sig, task.cancel)
            with contextlib.suppress(asyncio.CancelledError):
                loop.run_until_complete(task)
            loop.run_until_complete(loop.shutdown_default_executor(timeout=30))
        finally:
            loop.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
