"""Offline simultaneous Kraken split replay; original aggregate6000frames/s, never6000 per worker.

Two spawned processes use reviewed production run_venue/WorkerSink/DayFile/flusher/maintenance/
lag code. Only receive transport and offline name admission are substituted. Raw captured strings,
exchange timestamps and sequence numbers are unchanged. No network, live locks or /data writes.
Storage output is temporary; WebSocket framing/network/storage-device and traffic-mix limits remain.
"""
from __future__ import annotations

import argparse
import asyncio
import hashlib
import importlib.util
import json
import math
import multiprocessing
import platform
import struct
import sys
import tempfile
import time
from pathlib import Path
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
SOURCE_SHA256 = "99d986e02fecef0dcc49c4fed6473d4c6035b452059a637bbda32a2f0a290b2a"
BUNDLE_SHA256 = "00b256ff8626431c1b7fac00c90cef3513b10e6d16d3e31bac5cb7a3ce1e8c7f"
RATE = 6000
SELFTEST_SECONDS = 10
MAJORS = "kraken-btc-eth"
OTHER = "kraken-other"
WORKERS = (MAJORS, OTHER)
INDEX = "PF_USDTUSD"
EXPECTED_PRODUCTS = frozenset({"PF_XBTUSD", "PF_ETHUSD", "PF_ZECUSD", "PF_SOLUSD", "PF_XRPUSD",
                              "PF_NEARUSD", "PF_HYPEUSD", "PF_DOGEUSD", "PF_STRKUSD", "PF_LINKUSD",
                              "PF_BNBUSD", "PF_TAOUSD", "PF_ADAUSD"})


def require_products(found):
    if set(found) != EXPECTED_PRODUCTS:
        raise ValueError("coverage differs from the literal original13 Kraken products")


def digest(data):
    return hashlib.sha256(data).hexdigest()


def refused(*args, **kwargs):
    raise RuntimeError("offline split replay refused network or live lock")


def deny_network(event, args):
    if event in {"socket.connect", "socket.bind", "socket.sendto", "socket.getaddrinfo"}:
        refused()


def load_production(path):
    if digest(path.read_bytes()) != SOURCE_SHA256:
        raise ValueError("split production source SHA256 differs from reviewed pin")
    spec = importlib.util.spec_from_file_location("xv_split_production", path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    if module.websockets.__version__ != "17.2":
        raise ValueError("websockets17.2 is required")
    expected = {row["kraken"] for row in module.NAME_TABLE.values()}
    require_products(expected)
    if module.KRAKEN_USDT_INDEX != INDEX:
        raise ValueError("production FX index differs from literal PF_USDTUSD")
    groups = module.KRAKEN_WORKERS
    if set(groups) != set(WORKERS) or set(groups[MAJORS]) != {"PF_XBTUSD", "PF_ETHUSD"}:
        raise ValueError("wrong reviewed worker layout")
    if set(groups[MAJORS]) & set(groups[OTHER]) or set().union(*map(set, groups.values())) != expected:
        raise ValueError("worker coverage must be disjoint and complete")
    return module


def load_bundle(path):
    raw = path.read_bytes()
    if digest(raw) != BUNDLE_SHA256:
        raise ValueError("capture bundle SHA256 differs from reviewed pin")
    bundle = json.loads(raw)
    if bundle.get("schema") != 2 or len(bundle["venues"]["kraken"]["frames"]) != 15528:
        raise ValueError("wrong full capture bundle")
    require_products(row["kraken"] for row in bundle["capture"]["name_table"].values())
    previous, snapshots, tickers = {}, set(), set()
    for frame in bundle["venues"]["kraken"]["frames"]:
        if digest(frame["raw"].encode()) != frame["sha256"]:
            raise ValueError("a genuine captured raw frame changed")
        message = json.loads(frame["raw"])
        product, feed = message.get("product_id"), message.get("feed")
        if feed == "ticker" and product is not None:
            tickers.add(product)
        if product is not None and feed in {"book", "book_snapshot"}:
            if not isinstance(message.get("seq"), int):
                raise ValueError("book sequence missing")
            if feed == "book_snapshot":
                snapshots.add(product)
            elif product not in previous or message["seq"] != previous[product] + 1:
                raise ValueError("genuine clip contains a book sequence gap")
            previous[product] = message["seq"]
    require_products(snapshots)
    if tickers != {INDEX}:
        raise ValueError("capture FX coverage differs from literal PF_USDTUSD")
    return bundle


def owner(message, groups):
    products = {symbol: worker for worker, symbols in groups.items() for symbol in symbols}
    product, feed, event = message.get("product_id"), message.get("feed"), message.get("event")
    if product is not None:
        if feed in {"book", "book_snapshot"} and product in products:
            return products[product]
        if feed == "ticker" and product == INDEX:
            return MAJORS
        raise ValueError("unknown public data product/feed")
    if event == "subscribed" and feed == "book":
        ids = message.get("product_ids")
        if not isinstance(ids, list) or len(ids) != 1 or ids[0] not in products:
            raise ValueError("ambiguous or unknown subscription control")
        return products[ids[0]]
    if event == "subscribed" and feed == "ticker" and message.get("product_ids") == [INDEX]:
        return MAJORS
    if feed == "heartbeat" and event in {None, "subscribed"}:
        return MAJORS
    if event == "info" and feed is None:
        return MAJORS
    raise ValueError("unknown public control frame")


def plan(bundle, groups, seconds):
    count = round(RATE * seconds)
    if count < 1 or abs(count - RATE * seconds) > 1e-8:
        raise ValueError("duration must represent an exact integer aggregate workload")
    frames = bundle["venues"]["kraken"]["frames"]
    routes = [owner(json.loads(frame["raw"]), groups) for frame in frames]
    indices = {worker: [i for i in range(count) if routes[i % len(routes)] == worker] for worker in WORKERS}
    if any(not values for values in indices.values()):
        raise ValueError("interval does not exercise both workers")
    hashes = {w: digest(b"".join(struct.pack(">Q", i) for i in values)) for w, values in indices.items()}
    return {"target": count, "routes": routes, "indices": indices, "index_sha256": hashes, "groups": groups,
            "route_sha256": digest(json.dumps(routes, separators=(",", ":")).encode())}


class OfflineNames:
    def __init__(self, symbols):
        self.symbols = symbols

    async def accepted(self, venue, stop):
        return self.symbols


class RoutedSocket:
    def __init__(self, frames, indices, epoch_ns, deadline_ns):
        self.frames, self.indices = frames, indices
        self.epoch_ns, self.deadline_ns = epoch_ns, deadline_ns
        self.count = self.connections = 0
        self.sent = []
        self.finished = asyncio.Event()
        self.completed_ns = None
        self.current_index = None
        self.index_digest = hashlib.sha256()
        self.response = SimpleNamespace(headers={})

    async def __aenter__(self):
        self.connections += 1
        if self.connections != 1:
            raise RuntimeError("unexpected reconnect")
        return self

    async def __aexit__(self, *args):
        return False

    async def send(self, text):
        self.sent.append(text)

    async def recv(self):
        if self.count == len(self.indices):
            # recv follows complete production processing of the last delivered frame.
            self.completed_ns = time.perf_counter_ns()
            self.finished.set()
            await asyncio.Future()
        index = self.indices[self.count]
        due_ns = self.epoch_ns + (index + 1) * 1_000_000_000 // RATE
        left = (due_ns - time.perf_counter_ns()) / 1_000_000_000
        if left > 0:
            await asyncio.sleep(left)
        self.current_index = index
        self.index_digest.update(struct.pack(">Q", index))
        self.count += 1
        return self.frames[index % len(self.frames)]["raw"]


async def wait_until(epoch_ns):
    while (left := (epoch_ns - time.perf_counter_ns()) / 1_000_000_000) > 0:
        await asyncio.sleep(left)


async def full_interval_lag(finished, samples):
    while True:
        before = time.perf_counter_ns()
        await asyncio.sleep(0.01)
        after = time.perf_counter_ns()
        samples.append((after, max(0, after - before - 10_000_000) / 1_000_000))
        if finished.is_set():
            return


def assess_worker(result):
    failures = []
    expected = result["frames_required"]
    if any(result[key] != expected for key in ("received", "decoded", "handled", "production_count")):
        failures.append("missing/dropped/duplicated required frame")
    if result["index_sha256"] != result["expected_index_sha256"]:
        failures.append("original global-index routing proof mismatch")
    if result["connections"] != 1 or result["outgoing_mismatch"]:
        failures.append("control/reconnect/resynchronization mismatch")
    if any(result[key] for key in ("decode_errors", "handler_errors", "semantic_errors", "task_errors")):
        failures.append("production semantic/drop/task error")
    if result["unexpected_gaps"] or result["missing_symbols"] or result["foreign_symbols"]:
        failures.append("gap or worker coverage failure")
    if result["foreign_worker_rows"] or not result["top_rows"]:
        failures.append("worker storage ownership or missing actual output")
    if result["cpu_cores"] > 0.7:
        failures.append("CPU exceeds0.7core")
    if not result["lag_windows"] or result["loop_p99_ms"] is None or result["loop_p99_ms"] > 20:
        failures.append("full-interval or production p99 exceeds20ms")
    if not result["terminal_sample_after_interval_and_delivery"]:
        failures.append("terminal partial interval was omitted")
    if result["completed_ns"] > result["deadline_ns"] + 50_000_000 or result["started_ns"] > result["epoch_ns"] + 50_000_000:
        failures.append("common120s interval/rate not sustained")
    if result["seconds"] >= SELFTEST_SECONDS and not result["lag_rows"]:
        failures.append("actual production10s lag window missing")
    if result["seconds"] == 120 and (len(result["lag_rows"]) < 11 or not result["full_duration_arm64"]):
        failures.append("native arm64 production lag evidence missing")
    if result["worker"] == MAJORS and not result["index_rows"]:
        failures.append("FX owner wrote no index")
    if result["worker"] != MAJORS and result["index_rows"]:
        failures.append("duplicate FX owner")
    return failures


async def replay_worker(xv, bundle, worker, seconds, channel, control, supplied_plan=None):
    layout = xv.KRAKEN_WORKERS
    route = supplied_plan or plan(bundle, layout, seconds)
    audit = {"decoded": 0, "handled": 0, "decode_errors": 0, "handler_errors": 0, "semantic_errors": 0}
    original_feed, original_decode = xv.KrakenFeed, xv.decode
    original_connect, original_urlopen, original_root, original_disabled = xv.websockets.connect, xv.urllib.request.urlopen, xv.ROOT, xv.log.disabled
    original_lock, original_legacy = xv.take_lock, xv.take_legacy_guard
    wire = None

    def decode(raw):
        audit["decoded"] += 1
        message = original_decode(raw)
        if message is None:
            audit["decode_errors"] += 1
        return message

    class AuditedFeed(original_feed):
        def handle(self, message, rt_ns, sink):
            product, feed = message.get("product_id"), message.get("feed")
            before_index = sink.index_calls
            try:
                outgoing = super().handle(message, rt_ns, sink)
            except BaseException:
                audit["handler_errors"] += 1
                raise
            audit["handled"] += 1
            if product is not None and feed in {"book", "book_snapshot"}:
                book = self.books.get(product)
                if book is None or book.seq != message.get("seq"):
                    audit["semantic_errors"] += 1
            if product == INDEX and feed == "ticker" and sink.index_calls != before_index + 1:
                audit["semantic_errors"] += 1
            return outgoing

    class AuditedSink(xv.WorkerSink):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            self.index_calls = 0

        def index(self, *args, **kwargs):
            value = super().index(*args, **kwargs)
            self.index_calls += 1
            return value

    scratch_parent = HERE if sys.platform == "win32" else Path("/tmp")
    with tempfile.TemporaryDirectory(prefix=f"xv-split-replay-{worker}-", dir=scratch_parent) as scratch:
        xv.ROOT = Path(scratch)
        xv.log.disabled = True
        xv.decode, xv.KrakenFeed = decode, AuditedFeed
        xv.urllib.request.urlopen = xv.take_lock = xv.take_legacy_guard = refused
        guard = xv.ReserveGuard(path_of=lambda: original_root)
        files = xv.DayFile(xv.venue_folder(worker), guard, worker=worker)
        sink = AuditedSink(files, worker, guard=guard)
        symbols = [names["kraken"] for names in xv.NAME_TABLE.values()]
        channel.send({"kind": "ready", "worker": worker, "pid": __import__("os").getpid(),
                      "frames_required": len(route["indices"][worker]), "index_sha256": route["index_sha256"][worker]})
        timing = control.recv()  # no tasks are launched until the parent observed BOTH ready messages
        epoch_ns, deadline_ns = timing["epoch_ns"], timing["deadline_ns"]
        if deadline_ns - epoch_ns != round(seconds * 1_000_000_000):
            raise ValueError("wrong shared interval")
        wire = RoutedSocket(bundle["venues"]["kraken"]["frames"], route["indices"][worker], epoch_ns, deadline_ns)
        def connect(url, **kwargs):
            if url != xv.KRAKEN_WS or kwargs != xv.WS_OPTIONS or kwargs.get("compression") is not None:
                raise ValueError("unexpected public WebSocket URL/options")
            return wire
        xv.websockets.connect = connect
        tasks, samples = [], []
        sampler_finished = asyncio.Event()
        try:
            await wait_until(epoch_ns)
            started_ns = time.perf_counter_ns()
            cpu_start = xv.cpu_seconds()  # after the common-epoch wait; no startup/preparation CPU hidden in rate
            sampler = asyncio.create_task(full_interval_lag(sampler_finished, samples))
            tasks = [asyncio.create_task(xv.lag_reporter(sink, "kraken", stop := asyncio.Event()), name="production-lag"),
                     asyncio.create_task(xv.flusher(sink, stop), name="production-flusher"),
                     asyncio.create_task(xv.maintenance(files, sink, "kraken", stop, worker=worker), name="production-maintenance"),
                     asyncio.create_task(xv.run_venue("kraken", OfflineNames(symbols), sink, stop, xv.now_ms(), worker=worker), name="production-run")]
            await asyncio.wait_for(wire.finished.wait(), timeout=seconds + 15)
            await wait_until(deadline_ns)
            sampler_finished.set()
            await sampler
            early_tasks = [task.get_name() for task in tasks if task.done()]
        finally:
            if tasks:
                stop.set()
                for task in tasks:
                    task.cancel()
                task_results = await asyncio.gather(*tasks, return_exceptions=True)
            else:
                task_results = []
            sink.close(xv.now_ns())
            await asyncio.get_running_loop().shutdown_default_executor()
            cpu = xv.cpu_seconds() - cpu_start
            xv.decode, xv.KrakenFeed = original_decode, original_feed
            xv.websockets.connect, xv.urllib.request.urlopen, xv.ROOT, xv.log.disabled = original_connect, original_urlopen, original_root, original_disabled
            xv.take_lock, xv.take_legacy_guard = original_lock, original_legacy
        rows = [json.loads(line) for path in files.folder.glob("*.jsonl") for line in path.read_text().splitlines()]
        lag = [row for row in rows if row.get("lag") == "kraken"]
        windows = {}
        for stamp, delay in samples:
            windows.setdefault(max(0, (stamp - epoch_ns) // 10_000_000_000), []).append(delay)
        measured = [{"window": key, "samples": len(values), "p99_ms": xv.percentile(values, 99), "max_ms": max(values)} for key, values in sorted(windows.items())]
        recorded = {row["symbol"] for row in rows if "bid" in row}
        errors = [f"{type(item).__name__}: {item}" for item in task_results if isinstance(item, BaseException) and not isinstance(item, asyncio.CancelledError)]
        errors.extend(f"{name}: completed before replay stop" for name in early_tasks)
        processed = sum(row["frames"] for row in lag) + xv.LAG_FRAMES.get("kraken", 0)
        expected_subs = original_feed(sorted(layout[worker]), index_symbol=INDEX if worker == MAJORS else None).subscribe_messages()
        result = {"worker": worker, "pid": __import__("os").getpid(), "seconds": seconds,
                  "epoch_ns": epoch_ns, "deadline_ns": deadline_ns, "started_ns": started_ns,
                  "completed_ns": wire.completed_ns, "frames_required": len(wire.indices),
                  "received": wire.count, "decoded": audit["decoded"], "handled": audit["handled"],
                  "production_count": processed, "index_sha256": wire.index_digest.hexdigest(),
                  "expected_index_sha256": route["index_sha256"][worker], "connections": wire.connections,
                  "outgoing_mismatch": wire.sent != expected_subs, "cpu_s": cpu, "cpu_cores": cpu / seconds,
                  "task_errors": errors, "decode_errors": audit["decode_errors"], "handler_errors": audit["handler_errors"], "semantic_errors": audit["semantic_errors"],
                  "recorded_symbols": sorted(recorded), "missing_symbols": sorted(set(layout[worker]) - recorded),
                  "foreign_symbols": sorted(recorded - set(layout[worker])), "top_rows": sum("bid" in r for r in rows),
                  "index_rows": sum(r.get("symbol") == INDEX and "index" in r for r in rows),
                  "foreign_worker_rows": sum(r.get("worker") != worker for r in rows),
                  "unexpected_gaps": [r for r in rows if "gap" in r and (r.get("why") != "start" or r.get("symbol") not in set(layout[worker]) | ({INDEX} if worker == MAJORS else set()))],
                  "lag_rows": lag, "lag_windows": measured,
                  "loop_p99_ms": max([r["p99_ms"] for r in measured] + [r["loop_p99_ms"] for r in lag], default=None),
                  "terminal_sample_after_interval_and_delivery": bool(samples) and samples[-1][0] >= max(deadline_ns, wire.completed_ns),
                  "full_duration_arm64": seconds == 120 and platform.system() == "Linux" and platform.machine() in {"aarch64", "arm64"},
                  "storage_device": files.folder.stat().st_dev, "temporary_root": scratch,
                  "transport_options": dict(xv.WS_OPTIONS), "reserve_guard_reads": str(original_root)}
        result["problems"] = assess_worker(result)
        result["pipeline_pass"] = not result["problems"]
        return result


def child(production, frames, worker, seconds, report, control):
    try:
        # Windows asyncio creates a loopback wakeup socket during loop construction.
        # Create that runtime primitive before the deny hook; all production loading,
        # readiness, transport replacement and replay execute with network denied.
        with asyncio.Runner() as runner:
            runner.get_loop()
            sys.addaudithook(deny_network)
            xv, bundle = load_production(Path(production)), load_bundle(Path(frames))
            value = runner.run(replay_worker(xv, bundle, worker, seconds, report, control))
        report.send({"kind": "result", "worker": worker, "result": value})
    except BaseException as exc:
        report.send({"kind": "error", "worker": worker, "type": type(exc).__name__, "text": str(exc)})
    finally:
        report.close()
        control.close()


def assess_group(result, route):
    failures = []
    records = result.get("workers", {})
    if set(records) != set(WORKERS) or result.get("errors"):
        return ["missing worker or child failure"]
    if result.get("child_exit_codes") != dict.fromkeys(WORKERS, 0):
        failures.append("a child exited unsuccessfully after reporting")
    for worker, record in records.items():
        if assess_worker(record) or record["problems"] or not record["pipeline_pass"]:
            failures.append(f"{worker}: worker failed")
        if record["worker"] != worker or set(record["recorded_symbols"]) != set(route["groups"][worker]):
            failures.append("worker identity or expected product partition mismatch")
        if record["epoch_ns"] != result["epoch_ns"] or record["deadline_ns"] != result["deadline_ns"]:
            failures.append("worker common-clock interval mismatch")
        if record["frames_required"] != len(route["indices"][worker]) or record["index_sha256"] != route["index_sha256"][worker]:
            failures.append("independent original-index route proof mismatch")
    if sum(r["received"] for r in records.values()) != route["target"]:
        failures.append("aggregate original workload has omissions/duplicates")
    symbols = [set(r["recorded_symbols"]) for r in records.values()]
    if symbols[0] & symbols[1] or len(set.union(*symbols)) != 13:
        failures.append("book output is not a disjoint13-product partition")
    if records[MAJORS]["index_rows"] < 1 or records[OTHER]["index_rows"] != 0:
        failures.append("FX does not have exactly one owner")
    return failures


def run_group(production, frames, seconds=120):
    # Parse layout without executing startup: the two ready children independently recheck this pin.
    xv, bundle = load_production(Path(production)), load_bundle(Path(frames))
    route = plan(bundle, xv.KRAKEN_WORKERS, seconds)
    ctx = multiprocessing.get_context("spawn")
    children, reports, controls, ready, results, errors = {}, {}, {}, {}, {}, []
    epoch_ns = deadline_ns = None
    exit_codes = {}
    try:
        for worker in WORKERS:
            receiver, sender = ctx.Pipe(duplex=False)
            start_receiver, start_sender = ctx.Pipe(duplex=False)
            proc = ctx.Process(target=child, args=(str(production), str(frames), worker, seconds, sender, start_receiver))
            proc.start()
            sender.close()
            start_receiver.close()
            children[worker], reports[worker], controls[worker] = proc, receiver, start_sender
        for worker, channel in reports.items():
            if not channel.poll(30):
                raise RuntimeError(f"{worker}: readiness timeout")
            message = channel.recv()
            if message.get("kind") != "ready" or message.get("worker") != worker or message["index_sha256"] != route["index_sha256"][worker] or message["frames_required"] != len(route["indices"][worker]):
                raise ValueError(f"{worker}: wrong readiness/routing proof: {message}")
            ready[worker] = message
        epoch_ns = time.perf_counter_ns() + 500_000_000
        deadline_ns = epoch_ns + round(seconds * 1_000_000_000)
        for channel in controls.values():
            channel.send({"epoch_ns": epoch_ns, "deadline_ns": deadline_ns})
        for worker, channel in reports.items():
            if not channel.poll(seconds + 30):
                errors.append(f"{worker}: result timeout")
                continue
            message = channel.recv()
            if message.get("kind") != "result":
                errors.append(message)
            else:
                results[worker] = message["result"]
    except (RuntimeError, ValueError, EOFError) as exc:
        errors.append({"phase": "readiness-or-result", "type": type(exc).__name__, "text": str(exc)})
    finally:
        for worker, proc in children.items():
            proc.join(timeout=2)
            if proc.is_alive():
                proc.terminate()
                proc.join()
            exit_codes[worker] = proc.exitcode
            if proc.exitcode != 0:
                errors.append({"worker": worker, "exit_code": proc.exitcode})
        for channel in [*reports.values(), *controls.values()]:
            channel.close()
    result = {"schema": 1, "seconds": seconds, "aggregate_rate": RATE, "aggregate_required": route["target"],
              "epoch_ns": epoch_ns, "deadline_ns": deadline_ns, "clock": "shared host perf_counter_ns",
              "ready": ready, "workers": results, "errors": errors,
              "child_exit_codes": exit_codes,
              "routing": {"cycle_length": len(route["routes"]), "cycle_route_sha256": route["route_sha256"],
                          "algorithm": "global index i selects original clip[i%cycle]; due=epoch+(i+1)/6000; owner(product), non-product controls=majors",
                          "products": {w: list(v) for w, v in xv.KRAKEN_WORKERS.items()},
                          "indices_sha256": route["index_sha256"], "counts": {w: len(v) for w, v in route["indices"].items()},
                          "index_hash_format": "SHA256 of concatenated unsigned big-endian uint64 original global indices"},
              "aggregate_received": sum(r["received"] for r in results.values()),
              "aggregate_cpu_s": sum(r["cpu_s"] for r in results.values()),
              "aggregate_cpu_cores": sum(r["cpu_s"] for r in results.values()) / seconds,
              "source_sha256": SOURCE_SHA256, "bundle_sha256": BUNDLE_SHA256,
              "limitations": [*bundle["limitations"], "in-memory receive transport; WS framing/network excluded",
                              "temporary output device; production storage throughput/durability excluded",
                              "captured quiet-market13-product mix repeated unmodified; different cascade mix/depth not established",
                              "read-only offline name admission; startup REST/locks not exercised;24h live lag/first-day checks remain"]}
    result["problems"] = assess_group(result, route)
    result["pipeline_pass"] = not result["problems"]
    result["rc_kr4_acceptance"] = "INCOMPLETE: pipeline scope and production first-day/24h requirements remain"
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--production", type=Path, default=HERE / "xv_tops.py")
    parser.add_argument("--frames", type=Path, default=HERE / "xv_replay_frames.json")
    parser.add_argument("--seconds", type=float, default=120)
    parser.add_argument("--selftest", action="store_true")
    args = parser.parse_args(argv)
    if not math.isfinite(args.seconds) or not 0 < args.seconds <= 120:
        parser.error("duration must be finite in(0,120]")
    sys.addaudithook(deny_network)
    # Match the production lag metric's10s window. Cold startup, first snapshots,
    # every sample and all CPU/rate/p99/deadline guards remain inside the interval.
    result = run_group(args.production.resolve(), args.frames.resolve(), SELFTEST_SECONDS if args.selftest else args.seconds)
    print(json.dumps(result, separators=(",", ":")))
    if args.selftest:
        print("SELFTEST: " + ("PASS" if result["pipeline_pass"] else "FAIL") + " split replay: simultaneous10-second pipeline smoke; native120s acceptance not established")
    return 0 if result["pipeline_pass"] else 1


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, ValueError, RuntimeError, EOFError) as exc:
        print(f"split replay: FAIL {type(exc).__name__}: {exc}", file=sys.stderr)
        raise SystemExit(1)
