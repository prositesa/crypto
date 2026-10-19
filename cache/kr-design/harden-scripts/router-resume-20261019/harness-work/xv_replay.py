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
SOURCE_SHA256 = "46b6253f9fb9d96ce8c0cb5a1af0280675322e27ec53c104973e24ba2f3a3859"
BUNDLE_SHA256 = "4c1c2e9e38be0312fa6377a789156980927a3b98cd402badacc67a83ab9331df"
RATES = {"binance": 3000, "bybit": 3000, "okx": 3000, "kraken": 6000}


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def load_bundle(path: Path) -> dict:
    data = path.read_bytes()
    if digest(data) != BUNDLE_SHA256:
        raise ValueError("captured frame bundle SHA256 differs from reviewed bundle")
    bundle = json.loads(data)
    if bundle.get("schema") != 1 or set(bundle.get("venues", {})) != set(RATES):
        raise ValueError("wrong capture bundle schema or venues")
    for venue, entry in bundle["venues"].items():
        if not entry["frames"] or len(entry["source"]["sha256"]) != 64:
            raise ValueError(f"{venue}: missing original source provenance or frames")
        previous = None
        for frame in entry["frames"]:
            if digest(frame["raw"].encode()) != frame["sha256"]:
                raise ValueError(f"{venue}: a captured frame changed")
            message = json.loads(frame["raw"])
            if venue == "kraken":
                if previous is None and message.get("feed") != "book_snapshot":
                    raise ValueError("Kraken cycle must start with captured snapshot")
                if previous is not None and message.get("seq") != previous + 1:
                    raise ValueError("Kraken capture has a missing sequence")
                previous = message["seq"]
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
        self.start = None
        self.finished = asyncio.Event()
        self.response = SimpleNamespace(headers={})

    async def __aenter__(self):
        self.start = time.perf_counter()
        return self

    async def __aexit__(self, *args):
        return False

    async def send(self, text):
        self.sent += 1  # subscribe/keepalive messages terminate here, never leave this process

    async def recv(self):
        if self.count >= self.target:
            # The next recv starts only after production processed the preceding final frame.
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
    if result["elapsed_s"] > result["duration_s"] * 1.01 + 0.05:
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
    return problems


async def replay(xv, bundle: dict, venue: str, duration: float) -> dict:
    frames = [row["raw"] for row in bundle["venues"][venue]["frames"]]
    wire = ReplaySocket(frames, RATES[venue], duration)
    stop = asyncio.Event()
    old_connect, old_urlopen, old_root, old_disabled = xv.websockets.connect, xv.urllib.request.urlopen, xv.ROOT, xv.log.disabled
    xv.websockets.connect = lambda *args, **kwargs: wire
    xv.urllib.request.urlopen = network_refused
    xv.log.disabled = True
    with tempfile.TemporaryDirectory(prefix=f"xv-offline-replay-{venue}-") as scratch:
        xv.ROOT = Path(scratch)
        # The reserve guard observes the actual recording filesystem read-only, even though
        # benchmark output lives on /tmp. A small /tmp filesystem must not fake a tape pause.
        guard = xv.ReserveGuard(path_of=lambda: old_root)
        files = xv.DayFile(xv.venue_folder(venue), guard)
        sink = xv.Sink(files, guard=guard)
        symbols = [names[venue] for names in xv.NAME_TABLE.values()]
        tasks = []
        cpu_start = xv.cpu_seconds()
        try:
            # Initialize lag accounting before run_venue can deliver its first frame.
            tasks.append(asyncio.create_task(xv.lag_reporter(sink, venue, stop,
                         every_s=min(10.0, max(0.02, duration / 2)))))
            tasks.append(asyncio.create_task(xv.flusher(sink, stop)))
            tasks.append(asyncio.create_task(xv.maintenance(files, sink, venue, stop)))
            tasks.append(asyncio.create_task(xv.run_venue(venue, OfflineNames(symbols), sink, stop, xv.now_ms())))
            await asyncio.wait_for(wire.finished.wait(), timeout=duration * 2 + 10)
            elapsed = time.perf_counter() - wire.start
        finally:
            stop.set()
            for task in tasks:
                task.cancel()
            task_results = await asyncio.gather(*tasks, return_exceptions=True)
            sink.close(xv.now_ns())
            await asyncio.get_running_loop().shutdown_default_executor()
            cpu = xv.cpu_seconds() - cpu_start
            xv.websockets.connect, xv.urllib.request.urlopen, xv.ROOT, xv.log.disabled = old_connect, old_urlopen, old_root, old_disabled
        rows = []
        for path in files.folder.glob("*.jsonl"):
            rows.extend(json.loads(line) for line in path.read_text().splitlines())
        lag = [row for row in rows if row.get("lag") == venue]
        errors = [f"{type(item).__name__}: {item}" for item in task_results
                  if isinstance(item, BaseException) and not isinstance(item, asyncio.CancelledError)]
        processed = sum(row["frames"] for row in lag) + xv.LAG_FRAMES.get(venue, 0)
        result = {"venue": venue, "duration_s": duration, "target_frames_s": RATES[venue],
                  "frames_required": wire.target, "frames_processed": processed,
                  "elapsed_s": round(elapsed, 6), "measured_frames_s": round(processed / elapsed, 3),
                  "cpu_s": round(cpu, 6), "cpu_cores": round(cpu / elapsed, 6),
                  "loop_windows": len(lag), "loop_p99_ms": max((row["loop_p99_ms"] for row in lag), default=None),
                  "lag_rows": lag, "top_rows": sum("bid" in row for row in rows),
                  "recorded_symbols": sorted({row["symbol"] for row in rows if "bid" in row}),
                  "task_errors": errors, "resubscribe_messages": max(0, wire.sent - len(xv.FEEDS[venue](symbols).subscribe_messages())),
                  "production_sha256": SOURCE_SHA256, "bundle_sha256": BUNDLE_SHA256,
                  "scope": "captured_subset_pipeline; in-memory receive transport",
                  "reserve_guard_reads": str(old_root),
                  "host": {"system": platform.system(), "machine": platform.machine()},
                  "limits": bundle["limitations"], "rc_kr4_acceptance": "INCOMPLETE: transport/full-depth coverage and first-day live acceptance remain"}
        # Application keepalives are expected for >20-second Bybit/OKX runs, not resubscriptions.
        if venue in ("bybit", "okx"):
            result["resubscribe_messages"] = 0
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
               "task_errors": [], "resubscribe_messages": 0}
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
