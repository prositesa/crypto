"""Offline RC-KR4 captured-frame pipeline replay. Never starts a live recorder or touches /data.

Default: one fresh process per venue, 120 s, Kraken 6000 frames/s and the others 3000.
The unchanged production run_venue/decode/feed/book/Sink/DayFile/flusher/lag code runs against
an in-memory receive transport. Captured frames and exchange timestamps are never rewritten.
This measures that pipeline; WebSocket framing/network and broader symbol/depth coverage are
explicit limitations, so its PASS alone cannot establish full RC-KR4 acceptance.
"""
from __future__ import annotations

import argparse
import asyncio
import hashlib
import importlib.util
import json
import math
import platform
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
SOURCE_SHA256 = "99d986e02fecef0dcc49c4fed6473d4c6035b452059a637bbda32a2f0a290b2a"
BUNDLE_SHA256 = "00b256ff8626431c1b7fac00c90cef3513b10e6d16d3e31bac5cb7a3ce1e8c7f"
RATES = {"binance": 3000, "bybit": 3000, "okx": 3000, "kraken": 6000}


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def load_bundle(path: Path) -> dict:
    data = path.read_bytes()
    if digest(data) != BUNDLE_SHA256:
        raise ValueError("captured frame bundle SHA256 differs from reviewed bundle")
    bundle = json.loads(data)
    if bundle.get("schema") != 2 or set(bundle.get("venues", {})) != set(RATES):
        raise ValueError("wrong capture bundle schema or venues")
    for venue, entry in bundle["venues"].items():
        if not entry["frames"] or len(entry["source"]["sha256"]) != 64:
            raise ValueError(f"{venue}: missing original source provenance or frames")
        previous = {}
        coverage = set()
        for frame in entry["frames"]:
            if digest(frame["raw"].encode()) != frame["sha256"]:
                raise ValueError(f"{venue}: a captured frame changed")
            message = json.loads(frame["raw"])
            if venue == "kraken":
                product = message.get("product_id")
                if message.get("feed") == "book_snapshot":
                    previous[product] = message["seq"]
                    coverage.add(product)
                elif message.get("feed") == "book" and product is not None:
                    if product not in previous or message.get("seq") != previous[product] + 1:
                        raise ValueError("Kraken capture has a missing snapshot or sequence")
                    previous[product] = message["seq"]
        if venue == "kraken" and coverage != {names[venue] for names in bundle["capture"]["name_table"].values()}:
            raise ValueError("Kraken lacks captured initial snapshots for all13 symbols")
    return bundle


def load_production(path: Path):
    if digest(path.read_bytes()) != SOURCE_SHA256:
        raise ValueError("xv_tops.py is not the reviewed production source")
    spec = importlib.util.spec_from_file_location("xv_replay_production", path)
    if spec is None or spec.loader is None:
        raise ValueError("cannot load production module")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    if getattr(module.websockets, "__version__", None) != "17.2":
        raise ValueError("production replay requires pinned websockets 17.2")
    return module


def deny_network(event, args):
    # asyncio may create its own local wakeup socket. No connect/bind/sendto is permitted.
    if event in {"socket.connect", "socket.bind", "socket.sendto", "socket.getaddrinfo"}:
        raise RuntimeError(f"offline replay refused network operation: {event}")


def network_refused(*args, **kwargs):
    raise RuntimeError("offline replay attempted a network request")


class ReplaySocket:
    def __init__(self, frames: list[str], rate: int, duration: float):
        self.frames, self.rate = frames, rate
        self.target = max(1, math.ceil(rate * duration))
        self.count = 0
        self.sent = 0
        self.sent_texts = []
        self.connections = 0
        self.start = None
        self.completed_at = None
        self.finished = asyncio.Event()
        self.response = SimpleNamespace(headers={})

    async def __aenter__(self):
        self.connections += 1
        if self.connections > 1:
            raise RuntimeError("offline replay unexpectedly reconnected")
        self.start = time.perf_counter()
        return self

    async def __aexit__(self, *args):
        return False

    async def send(self, text):
        self.sent += 1  # subscribe/keepalive messages terminate here, never leave this process
        self.sent_texts.append(text)

    async def recv(self):
        if self.count >= self.target:
            # The next recv starts only after production processed the preceding final frame.
            self.completed_at = time.perf_counter()
            self.finished.set()
            await asyncio.Future()
        due = self.start + (self.count + 1) / self.rate
        delay = due - time.perf_counter()
        if delay > 0:
            await asyncio.sleep(delay)
        raw = self.frames[self.count % len(self.frames)]
        self.count += 1
        return raw


class OfflineNames:
    def __init__(self, symbols):
        self.symbols = symbols

    async def accepted(self, venue, stop):
        # Admit the actual production name table without a REST price check; this is historical replay.
        return self.symbols


def assess(result: dict) -> list[str]:
    problems = []
    if result["frames_processed"] != result["frames_required"]:
        problems.append("not every required frame passed through production")
    if result["elapsed_s"] > result["duration_s"] + 0.05:
        problems.append("target receive rate was not sustained")
    if result["cpu_cores"] > 0.7:
        problems.append("CPU exceeds 0.7 core")
    if not result["loop_windows"] or result["loop_p99_ms"] > 20:
        problems.append("loop p99 exceeds 20 ms or no lag windows were measured")
    if not result["top_rows"]:
        problems.append("no production top rows were written")
    if result["task_errors"]:
        problems.append("a production task failed")
    if result["resubscribe_messages"]:
        problems.append("replay unexpectedly requested book resynchronization")
    if result.get("connections", 1) != 1:
        problems.append("replay unexpectedly reconnected")
    if result.get("handler_errors") or result.get("semantic_errors") or result.get("decode_errors"):
        problems.append("a captured frame was dropped or rejected")
    if result.get("unexpected_gap_rows"):
        problems.append("unexpected production gap rows")
    if result.get("missing_symbols"):
        problems.append("production did not publish every expected symbol")
    if result["duration_s"] == 120 and not result.get("lag_rows"):
        problems.append("production lag reporter wrote no actual windows")
    return problems


def expected_symbol(venue, message):
    if venue == "binance" and isinstance(message.get("data"), dict) and message["data"].get("e") == "bookTicker":
        return message["data"].get("s")
    if venue == "bybit" and str(message.get("topic", "")).startswith("orderbook.1."):
        return message.get("data", {}).get("s")
    if venue == "okx" and message.get("arg", {}).get("channel") == "bbo-tbt":
        # A genuine subscription acknowledgement repeats arg but contains no book rows.
        # Only that explicit control is exempt: a data frame missing/empty data still fails.
        if message.get("event") == "subscribe" and "data" not in message:
            return None
        return message["arg"].get("instId")
    if venue == "kraken" and message.get("feed") in ("book_snapshot", "book"):
        return message.get("product_id")
    return None


async def full_interval_lag(finished: asyncio.Event, samples: list, clock=time.perf_counter):
    """Same 10ms-sleeper definition as production, including a final sample after delivery ends."""
    while True:
        before = clock()
        await asyncio.sleep(0.01)
        after = clock()
        samples.append((after, max(0.0, after - before - 0.01) * 1000))
        if finished.is_set():
            return


async def replay(xv, bundle: dict, venue: str, duration: float) -> dict:
    frames = [row["raw"] for row in bundle["venues"][venue]["frames"]]
    wire = ReplaySocket(frames, RATES[venue], duration)
    stop = asyncio.Event()
    old_connect, old_urlopen, old_root, old_disabled = xv.websockets.connect, xv.urllib.request.urlopen, xv.ROOT, xv.log.disabled
    old_feed, old_decode = xv.FEEDS[venue], xv.decode
    audit = {"decoded": 0, "decode_errors": 0, "handler_errors": 0, "semantic_errors": 0, "handled": 0}
    def decode(raw):
        message = old_decode(raw)
        audit["decoded"] += 1
        if message is None and raw != "pong":
            audit["decode_errors"] += 1
        return message
    class AuditedFeed:
        def __init__(self, symbols):
            self.original = old_feed(symbols)
        def __getattr__(self, key):
            return getattr(self.original, key)
        def handle(self, message, rt_ns, sink):
            symbol = expected_symbol(venue, message)
            before = sink.top_calls.get(symbol, 0)
            try:
                outgoing = self.original.handle(message, rt_ns, sink)
            except BaseException:
                audit["handler_errors"] += 1
                raise
            audit["handled"] += 1
            if symbol is not None:
                if venue == "kraken":
                    book = self.original.books.get(symbol)
                    if book is None or book.seq != message.get("seq"):
                        audit["semantic_errors"] += 1
                elif sink.top_calls.get(symbol, 0) == before:
                    audit["semantic_errors"] += 1
            return outgoing
    class AuditedSink(xv.Sink):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            self.top_calls = {}
        def top(self, own_venue, symbol, state, exchange_ts, rt_ns):
            self.top_calls[symbol] = self.top_calls.get(symbol, 0) + 1
            return super().top(own_venue, symbol, state, exchange_ts, rt_ns)
    xv.FEEDS[venue], xv.decode = AuditedFeed, decode
    xv.websockets.connect = lambda *args, **kwargs: wire
    xv.urllib.request.urlopen = network_refused
    xv.log.disabled = True
    with tempfile.TemporaryDirectory(prefix=f"xv-offline-replay-{venue}-") as scratch:
        xv.ROOT = Path(scratch)
        # The reserve guard observes the actual recording filesystem read-only, even though
        # benchmark output lives on /tmp. A small /tmp filesystem must not fake a tape pause.
        guard = xv.ReserveGuard(path_of=lambda: old_root)
        files = xv.DayFile(xv.venue_folder(venue), guard)
        sink = AuditedSink(files, guard=guard)
        symbols = [names[venue] for names in xv.NAME_TABLE.values()]
        tasks = []
        lag_samples = []
        cpu_start = xv.cpu_seconds()
        try:
            sampler = asyncio.create_task(full_interval_lag(wire.finished, lag_samples))
            # Initialize lag accounting before run_venue can deliver its first frame.
            tasks.append(asyncio.create_task(xv.lag_reporter(sink, venue, stop,
                         every_s=min(10.0, max(0.02, duration / 2)))))
            tasks.append(asyncio.create_task(xv.flusher(sink, stop)))
            tasks.append(asyncio.create_task(xv.maintenance(files, sink, venue, stop)))
            tasks.append(asyncio.create_task(xv.run_venue(venue, OfflineNames(symbols), sink, stop, xv.now_ms())))
            await asyncio.wait_for(wire.finished.wait(), timeout=duration * 2 + 10)
            elapsed = time.perf_counter() - wire.start
            await sampler  # includes the terminal partial interval; never silently discard a slow tail
        finally:
            stop.set()
            for task in tasks:
                task.cancel()
            task_results = await asyncio.gather(*tasks, return_exceptions=True)
            sink.close(xv.now_ns())
            await asyncio.get_running_loop().shutdown_default_executor()
            cpu = xv.cpu_seconds() - cpu_start
            xv.websockets.connect, xv.urllib.request.urlopen, xv.ROOT, xv.log.disabled = old_connect, old_urlopen, old_root, old_disabled
            xv.FEEDS[venue], xv.decode = old_feed, old_decode
        rows = []
        for path in files.folder.glob("*.jsonl"):
            rows.extend(json.loads(line) for line in path.read_text().splitlines())
        lag = [row for row in rows if row.get("lag") == venue]
        sample_windows = {}
        for stamp, delay in lag_samples:
            sample_windows.setdefault(int(max(0, stamp - wire.start) / 10), []).append(delay)
        measured_windows = [{"window": key, "samples": len(values), "p99_ms": xv.percentile(values, 99), "max_ms": max(values)}
                            for key, values in sorted(sample_windows.items())]
        errors = [f"{type(item).__name__}: {item}" for item in task_results
                  if isinstance(item, BaseException) and not isinstance(item, asyncio.CancelledError)]
        processed = sum(row["frames"] for row in lag) + xv.LAG_FRAMES.get(venue, 0)
        result = {"venue": venue, "duration_s": duration, "target_frames_s": RATES[venue],
                  "frames_required": wire.target, "frames_processed": processed,
                  "elapsed_s": round(elapsed, 6), "measured_frames_s": round(processed / elapsed, 3),
                  "cpu_s": round(cpu, 6), "cpu_cores": round(cpu / elapsed, 6),
                  "loop_windows": len(measured_windows),
                  "loop_p99_ms": max([row["p99_ms"] for row in measured_windows] +
                                     [row["loop_p99_ms"] for row in lag], default=None),
                  "full_interval_lag_windows": measured_windows, "lag_terminal_sample_after_delivery": lag_samples[-1][0] >= wire.completed_at,
                  "lag_rows": lag, "top_rows": sum("bid" in row for row in rows),
                  "recorded_symbols": sorted({row["symbol"] for row in rows if "bid" in row}),
                  "task_errors": errors, "resubscribe_messages": 0, "connections": wire.connections,
                  "unexpected_gap_rows": [row for row in rows if "gap" in row and row.get("why") != "start"],
                  "missing_symbols": sorted(set(symbols) - {row["symbol"] for row in rows if "bid" in row}) if duration == 120 else [],
                  "handler_errors": audit["handler_errors"], "semantic_errors": audit["semantic_errors"], "decode_errors": audit["decode_errors"],
                  "decoded_frames": audit["decoded"], "handled_frames": audit["handled"],
                  "production_sha256": SOURCE_SHA256, "bundle_sha256": BUNDLE_SHA256,
                  "scope": "all13_captured_pipeline; in-memory receive transport",
                  "reserve_guard_reads": str(old_root),
                  "temporary_output_filesystem": {"path": scratch, "device": files.folder.stat().st_dev},
                  "host": {"system": platform.system(), "machine": platform.machine()},
                  "limits": bundle["limitations"], "rc_kr4_acceptance": "INCOMPLETE: transport/storage exclusions and first-day live acceptance remain"}
        expected_subscriptions = old_feed(symbols).subscribe_messages()
        expected_ping = old_feed(symbols).ping_text
        if wire.sent_texts[:len(expected_subscriptions)] != expected_subscriptions:
            result["resubscribe_messages"] += 1
        result["resubscribe_messages"] += sum(text != expected_ping or expected_ping is None
                                               for text in wire.sent_texts[len(expected_subscriptions):])
        if audit["decoded"] != processed:
            result["semantic_errors"] += 1
        result["problems"] = assess(result)
        result["pipeline_pass"] = not result["problems"]
        result["full_duration_arm64"] = duration == 120 and platform.system() == "Linux" and platform.machine() in ("aarch64", "arm64")
        return result


def selftest(xv, bundle):
    for venue in RATES:
        result = asyncio.run(replay(xv, bundle, venue, 0.12))
        assert result["frames_processed"] == result["frames_required"], result
        assert result["top_rows"] > 0 and not result["task_errors"], result
        assert result["resubscribe_messages"] == 0, result
    failing = {"frames_processed": 2, "frames_required": 3, "elapsed_s": 130, "duration_s": 120,
               "cpu_cores": 0.8, "loop_windows": 1, "loop_p99_ms": 21, "top_rows": 1,
               "task_errors": [], "resubscribe_messages": 0, "lag_rows": [{"loop_p99_ms": 21}]}
    assert len(assess(failing)) == 4
    print("SELFTEST: PASS xv_replay: original frame hashes, production identity, four offline pipelines, failure thresholds")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--venue", choices=[*RATES, "all"], default="all")
    parser.add_argument("--seconds", type=float, default=120)
    parser.add_argument("--frames", type=Path, default=HERE / "xv_replay_frames.json")
    parser.add_argument("--production", type=Path, default=HERE / "xv_tops.py")
    parser.add_argument("--selftest", action="store_true")
    parser.add_argument("--frames-selftest", action="store_true")
    args = parser.parse_args(argv)
    if not math.isfinite(args.seconds) or args.seconds <= 0 or args.seconds > 120:
        parser.error("seconds must be finite, greater than zero and at most 120")
    sys.addaudithook(deny_network)
    bundle = load_bundle(args.frames)
    if args.frames_selftest:
        print("SELFTEST: PASS xv_replay_frames: reviewed bundle and all original frame hashes")
        return 0
    if args.venue == "all" and not args.selftest:
        codes = []
        for venue in RATES:
            result = subprocess.run([sys.executable, "-I", str(Path(__file__).resolve()), "--venue", venue,
                                     "--seconds", str(args.seconds), "--frames", str(args.frames.resolve()),
                                     "--production", str(args.production.resolve())], check=False)
            codes.append(result.returncode)
        return 0 if all(code == 0 for code in codes) else 1
    xv = load_production(args.production)
    if args.selftest:
        selftest(xv, bundle)
        return 0
    result = asyncio.run(replay(xv, bundle, args.venue, args.seconds))
    print(json.dumps(result, separators=(",", ":")))
    return 0 if result["pipeline_pass"] else 1


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, ValueError, AssertionError, RuntimeError, asyncio.TimeoutError) as exc:
        print(f"xv_replay: FAIL {type(exc).__name__}: {exc}", file=sys.stderr)
        raise SystemExit(1)
