"""Diagnostic only: first default-executor setup versus its warm second invocation.

No market frames, production state, REST, locks or network are used. This produces
timing evidence, never an acceptance verdict. Can run from stdin on native Linux.
"""
import argparse
import asyncio
import hashlib
import importlib.util
import json
import multiprocessing
import platform
import struct
import sys
import tempfile
import time
from pathlib import Path
from types import SimpleNamespace

SOURCE = "99d986e02fecef0dcc49c4fed6473d4c6035b452059a637bbda32a2f0a290b2a"


async def profile():
    loop = asyncio.get_running_loop()
    original = loop.run_in_executor
    executor_calls = []

    def timed_executor(*args, **kwargs):
        start = time.perf_counter_ns()
        value = original(*args, **kwargs)
        executor_calls.append((time.perf_counter_ns() - start) / 1e6)
        return value

    loop.run_in_executor = timed_executor
    phases = []
    for label in ("first_to_thread", "second_to_thread"):
        started, finished = asyncio.Event(), asyncio.Event()
        samples = []

        async def sampler():
            while True:
                before = time.perf_counter_ns()
                started.set()
                await asyncio.sleep(.01)
                samples.append(max(0, time.perf_counter_ns() - before - 10_000_000) / 1e6)
                if finished.is_set():
                    return

        task = asyncio.create_task(sampler())
        await started.wait()
        before = time.perf_counter_ns()
        cpu = time.process_time_ns()
        await asyncio.to_thread(lambda: None)
        phases.append({"phase": label,
                       "to_thread_wall_ms": (time.perf_counter_ns() - before) / 1e6,
                       "to_thread_cpu_ms": (time.process_time_ns() - cpu) / 1e6,
                       "run_in_executor_sync_ms": executor_calls[-1]})
        finished.set()
        await task
        phases[-1]["sampler_delays_ms"] = samples
    loop.run_in_executor = original
    return phases


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--production", type=Path, required=True)
    args = parser.parse_args()
    raw = args.production.read_bytes()
    assert hashlib.sha256(raw).hexdigest() == SOURCE
    spec = importlib.util.spec_from_file_location("xv_executor_profile_production", args.production)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    before = "concurrent.futures.thread" in sys.modules
    result = asyncio.run(profile())
    print(json.dumps({"scope": "runtime initialization diagnostic only; no replay acceptance",
                      "system": platform.system(), "machine": platform.machine(),
                      "python": sys.version, "source_sha256": SOURCE,
                      "thread_executor_module_loaded_before": before,
                      "thread_executor_module_loaded_after": "concurrent.futures.thread" in sys.modules,
                      "phases": result}, separators=(",", ":")))


if __name__ == "__main__":
    main()
