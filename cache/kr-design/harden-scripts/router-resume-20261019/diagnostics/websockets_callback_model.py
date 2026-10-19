#!/usr/bin/env python3
"""Offline, read-only model of websockets 17.2 incoming callback batches.

Run from repository root on Linux; --layout router supports reviewed SSH stdin.
No transport, TLS, JSON/feed/Sink processing, live locks, or output files are used.
Chunk sizes are models, not observations of the router's received socket chunks.
"""
from __future__ import annotations

import argparse
import ast
import asyncio
import hashlib
import importlib
import json
import logging
import math
import os
from pathlib import Path
import platform
import statistics
import sys
import time

sys.dont_write_bytecode = True
SOURCE_SHA = "11fcb86edca074988715b1220c178aac3abe9f1ad88d878cbeb4aa7d50a5001a"
FRAME_SHA = "00b256ff8626431c1b7fac00c90cef3513b10e6d16d3e31bac5cb7a3ce1e8c7f"
PACKAGE_PINS = {}  # filled from actual installed 17.2 Python source files
CHUNK_SIZES = (4096, 16384, 65536)
MAX_INPUT_BYTES = 25 * 1024 * 1024


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def deny_mutation(event: str, args: tuple) -> None:
    if event in {"socket.connect", "socket.connect_ex", "socket.bind", "socket.getaddrinfo",
                 "socket.sendto", "subprocess.Popen", "os.system", "os.remove", "os.rename",
                 "os.rmdir", "os.mkdir", "os.link", "os.symlink", "os.truncate"}:
        raise RuntimeError(f"offline/read-only guard refused {event}")
    if event == "open":
        mode, flags = args[1], args[2]
        if (isinstance(mode, str) and any(c in mode for c in "wax+")) or (
            isinstance(flags, int) and flags & (os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND)
        ):
            raise RuntimeError("offline/read-only guard refused writable open")


def read_pinned(path: Path, expected: str) -> bytes:
    size = path.stat().st_size
    if not 0 < size <= MAX_INPUT_BYTES:
        raise ValueError(f"input size outside bound: {path}")
    raw = path.read_bytes()
    if sha(raw) != expected:
        raise ValueError(f"pinned bytes differ: {path}")
    return raw


def source_options(source: bytes) -> dict:
    tree = ast.parse(source)
    matches = [n.value for n in tree.body if isinstance(n, ast.Assign)
               and any(isinstance(t, ast.Name) and t.id == "WS_OPTIONS" for t in n.targets)]
    if len(matches) != 1:
        raise ValueError("WS_OPTIONS assignment ambiguous")
    options = eval(compile(ast.Expression(matches[0]), "<pinned WS_OPTIONS>", "eval"), {"__builtins__": {}})
    expected = {"open_timeout": 20, "close_timeout": 5, "max_size": 2**22,
                "ping_interval": 20, "ping_timeout": 20, "compression": None}
    if options != expected:
        raise ValueError("reviewed connection configuration changed")
    return options


def load_package() -> dict:
    # Docker mounts the real installed Python sources at /vendor. On Windows,
    # the existing project environment supplies them; native uses its install.
    candidates = [Path("/vendor"), Path.cwd() / ".venv/Lib/site-packages"]
    for root in candidates:
        if (root / "websockets/version.py").is_file():
            sys.path.insert(0, str(root))
            break
    import websockets
    if websockets.__version__ != "17.2":
        raise ValueError("requires installed websockets 17.2")
    root = Path(websockets.__file__).resolve().parent
    # Validate every pinned Python module, including modules imported later.
    for rel, expected in PACKAGE_PINS.items():
        if sha((root / rel).read_bytes()) != expected:
            raise ValueError(f"websockets Python source differs: {rel}")
    from websockets.asyncio.client import ClientConnection
    from websockets.client import ClientProtocol
    from websockets.datastructures import Headers
    from websockets.frames import Frame, TEXT
    from websockets.http11 import Response
    from websockets.protocol import OPEN
    from websockets.uri import parse_uri
    return dict(ClientConnection=ClientConnection, ClientProtocol=ClientProtocol,
                Headers=Headers, Frame=Frame, TEXT=TEXT, Response=Response, OPEN=OPEN,
                parse_uri=parse_uri, package_root=root)


def loaded_modules() -> dict:
    result = {}
    for name, mod in sorted(sys.modules.items()):
        if name == "websockets" or name.startswith("websockets."):
            path = getattr(mod, "__file__", None)
            if path:
                p = Path(path)
                result[name] = {"file": str(p), "bytes": p.stat().st_size, "sha256": sha(p.read_bytes())}
    return result


def captured_texts(bundle: bytes, limit: int | None = None) -> list[str]:
    rows = json.loads(bundle)["venues"]["binance"]["frames"]
    if len(rows) != 13781:
        raise ValueError("unexpected genuine Binance capture count")
    for i, row in enumerate(rows):
        if row["source_index"] != i or sha(row["raw"].encode()) != row["sha256"]:
            raise ValueError("capture order/payload checksum differs")
    return [r["raw"] for r in rows[:limit]]


class FakeTransport:
    """Only flow control and empty protocol writes; never a socket."""
    def __init__(self):
        self.paused = False
        self.pauses = self.resumes = 0
        self.writes = []
        self.limits = None

    def pause_reading(self):
        if self.paused:
            raise AssertionError("duplicate pause")
        self.paused = True
        self.pauses += 1

    def resume_reading(self):
        if not self.paused:
            raise AssertionError("resume without pause")
        self.paused = False
        self.resumes += 1

    def set_write_buffer_limits(self, high, low):
        self.limits = (high, low)

    def write(self, data):
        self.writes.append(bytes(data))

    def is_closing(self):
        return False


def connection(api: dict, options: dict):
    # The HTTP upgrade is intentionally bypassed with initial OPEN state and a
    # response marker. The real post-handshake parser/callback/queue/recv remain.
    protocol = api["ClientProtocol"](
        api["parse_uri"]("wss://fstream.binance.com/public/stream?streams=model"),
        state=api["OPEN"], max_size=options["max_size"], extensions=None,
        logger=logging.getLogger("callback-model"))
    conn = api["ClientConnection"](protocol, ping_interval=options["ping_interval"],
                                   ping_timeout=options["ping_timeout"], close_timeout=options["close_timeout"])
    conn.response = api["Response"](101, "Switching Protocols", api["Headers"]())
    transport = FakeTransport()
    conn.connection_made(transport)
    if (conn.recv_messages.high, conn.recv_messages.low) != (16, 4):
        raise AssertionError("default production queue watermarks changed")
    if protocol.extensions:
        raise AssertionError("compression unexpectedly enabled")
    return conn, transport


def describe(values: list[float]) -> dict:
    seq = sorted(values)
    return {"n": len(seq), "median": statistics.median(seq),
            "p99": seq[max(0, math.ceil(len(seq) * .99) - 1)], "max": seq[-1]}


async def timed_callback(conn, data: bytes) -> tuple[dict, int]:
    loop = asyncio.get_running_loop()
    done = loop.create_future()
    armed = time.perf_counter_ns()

    def due():
        done.set_result(time.perf_counter_ns())

    loop.call_at(loop.time(), due)
    cpu = time.process_time_ns()
    start = time.perf_counter_ns()
    conn.data_received(data)
    finish = time.perf_counter_ns()
    cpu_elapsed = time.process_time_ns() - cpu
    queued = len(conn.recv_messages.frames)
    dispatched = await done
    resumed = time.perf_counter_ns()
    return {"callback_wall_ms": (finish - start) / 1e6,
            "callback_cpu_ms": cpu_elapsed / 1e6,
            "due_timer_dispatch_ms": (dispatched - armed) / 1e6,
            "due_timer_task_wake_ms": (resumed - armed) / 1e6}, queued


async def case(api: dict, options: dict, texts: list[str], chunk_bytes: int, repeat: int) -> dict:
    if chunk_bytes not in CHUNK_SIZES or not 1 <= repeat <= 3:
        raise ValueError("unreviewed workload bound")
    stream = b"".join(api["Frame"](api["TEXT"], text.encode()).serialize(mask=False) for text in texts)
    metrics = {k: [] for k in ("callback_wall_ms", "callback_cpu_ms", "due_timer_dispatch_ms", "due_timer_task_wake_ms")}
    records = []
    for iteration in range(repeat):
        conn, transport = connection(api, options)
        got = []
        queue_max = 0
        callbacks = 0
        max_bytes = 0
        run_cpu = time.process_time_ns()
        run_start = time.perf_counter_ns()
        for offset in range(0, len(stream), chunk_bytes):
            if transport.paused:
                raise AssertionError("model fed data while paused")
            chunk = stream[offset:offset + chunk_bytes]
            stat, queued = await timed_callback(conn, chunk)
            queue_max = max(queue_max, queued)
            callbacks += 1
            max_bytes = max(max_bytes, len(chunk))
            for key, value in stat.items():
                metrics[key].append(value)
            # Drain only complete messages already queued by this callback.
            # Partial wire frames remain in the real protocol reader.
            for _ in range(queued):
                got.append(await conn.recv())
        elapsed = (time.perf_counter_ns() - run_start) / 1e9
        cpu_s = (time.process_time_ns() - run_cpu) / 1e9
        if got != texts or conn.protocol.parser_exc or conn.recv_exc or transport.writes:
            raise AssertionError("payload/order/count/parser/output audit failed")
        if conn.protocol.reader.buffer or len(conn.recv_messages.frames) or transport.paused:
            raise AssertionError("unconsumed input/frames or unbalanced flow control")
        if transport.pauses != transport.resumes:
            raise AssertionError("flow control counts differ")
        records.append({"iteration": iteration, "frames_expected": len(texts), "frames_received": len(got),
                        "payload_order_exact": True, "callbacks": callbacks, "largest_callback_bytes": max_bytes,
                        "max_queued_frames_after_callback": queue_max, "queue_high": 16, "queue_low": 4,
                        "pause_reading_calls": transport.pauses, "resume_reading_calls": transport.resumes,
                        "unexpected_writes": len(transport.writes), "elapsed_s": elapsed, "cpu_s": cpu_s})
    return {"model_chunk_bytes": chunk_bytes, "wire_bytes": len(stream), "wire_sha256": sha(stream),
            "payload_sequence_sha256": sha(b"\n".join(t.encode() for t in texts)),
            "trials": records, "statistics_ms": {k: describe(v) for k, v in metrics.items()}}


async def run(api: dict, options: dict, texts: list[str], repeat: int) -> dict:
    conn, transport = connection(api, options)
    empty = {k: [] for k in ("callback_wall_ms", "callback_cpu_ms", "due_timer_dispatch_ms", "due_timer_task_wake_ms")}
    for _ in range(100):
        stat, queued = await timed_callback(conn, b"")
        assert queued == 0 and not transport.writes
        for key, value in stat.items():
            empty[key].append(value)
    cases = [await case(api, options, texts, size, repeat) for size in CHUNK_SIZES]
    return {"empty_callback_control_ms": {k: describe(v) for k, v in empty.items()}, "cases": cases}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--layout", choices=("local", "router"), default="local")
    parser.add_argument("--repeat", choices=(1, 3), type=int, default=3)
    parser.add_argument("--smoke", action="store_true", help="only first128 genuine frames")
    args = parser.parse_args()
    sys.addaudithook(deny_mutation)
    root = Path("/data/recorder") if args.layout == "router" else Path.cwd() / ".cache/recorder"
    source = read_pinned(root / "xv_tops.py", SOURCE_SHA)
    bundle = read_pinned(root / "xv_replay_frames.json", FRAME_SHA)
    options = source_options(source)
    texts = captured_texts(bundle, 128 if args.smoke else None)
    api = load_package()
    started = time.time_ns()
    cpu = time.process_time_ns()
    result = asyncio.run(run(api, options, texts, args.repeat))
    result.update({"schema": "websockets17-callback-model-v1", "started_rt_ns": started,
                   "finished_rt_ns": time.time_ns(), "probe_cpu_s": (time.process_time_ns() - cpu) / 1e9,
                   "python": sys.version, "platform": platform.platform(), "machine": platform.machine(),
                   "source_sha256": SOURCE_SHA, "frame_bundle_sha256": FRAME_SHA,
                   "ws_version": "17.2", "ws_python_module_pins": PACKAGE_PINS,
                   "loaded_websockets_modules": loaded_modules(), "source_ws_options": options,
                   "model": {"data": "unchanged genuine captured Binance UTF-8 text messages",
                             "framing": "modelled one unmasked FIN TEXT frame per captured message; no compression",
                             "chunk_sizes_are_live_observations": False, "maximum_chunk_bytes": max(CHUNK_SIZES),
                             "timer": "already-due call_at timer armed immediately before each synchronous callback",
                             "consumer": "actual recv drains all completed messages between callbacks",
                             "http_upgrade": "bypassed by initial OPEN state and response marker",
                             "runtime_guards": "audit denies socket connection/bind/DNS, subprocesses and writable file opens"},
                   "limitations": ["No live socket/TLS chunk distribution, transport scheduling, TLS decryption or network measured.",
                                   "No production JSON parsing, feed logic, Sink/DayFile/fsync or application receive yield16 measured.",
                                   "No per-message wire fragmentation observed; reconstruction is an explicitly modelled framing.",
                                   "Timers are deliberately due before each callback; this models displacement, not live10ms sampler phase.",
                                   "Fake transport models only flowcontrol calls; all complete queued messages drained before next modelled callback.",
                                   "Local architecture and CPU differ from router unless this reviewed script is executed there.",
                                   "No live causality or acceptance result follows from these measurements; all retained live RED evidence remains."]})
    print(json.dumps(result, separators=(",", ":")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
