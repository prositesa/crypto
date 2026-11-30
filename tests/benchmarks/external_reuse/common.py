"""Diagnostic measurement only: no trading clocks or acceptance verdicts.

All arms replay the same caller-owned input. Alternate execution order to reduce
warm-cache/order bias. Functional equality must be checked separately before a
timing result can be called a winner. Python allocations exclude native heaps.
"""

from __future__ import annotations

import gc
import hashlib
import json
import math
import os
import platform
import resource
import signal
import statistics
import subprocess
import time
import tracemalloc
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any


def run_child(
    command: list[str], *, log: Path, timeout: float, env: dict[str, str] | None = None
) -> dict[str, Any]:
    """Bound and reap the entire owned session before another measurement starts."""
    with log.open("w", encoding="utf-8") as handle:
        process = subprocess.Popen(command, env=env, stdout=handle, stderr=subprocess.STDOUT,
                                   start_new_session=True)
        try:
            return {"exit": process.wait(timeout=timeout), "timed_out": False}
        except subprocess.TimeoutExpired:
            try:
                os.killpg(process.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            code = process.wait(timeout=30)
            return {"exit": code, "timed_out": True, "timeout_seconds": timeout}
        except BaseException:
            try:
                os.killpg(process.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            process.wait(timeout=30)
            raise


def percentile(values: list[int | float], percent: float) -> float:
    ordered = sorted(values)
    if not ordered:
        return 0.0
    index = (len(ordered) - 1) * percent / 100.0
    lo = math.floor(index)
    hi = math.ceil(index)
    return float(ordered[lo] + (ordered[hi] - ordered[lo]) * (index - lo))


def compare(
    arms: Mapping[str, Callable[[], object]],
    *,
    samples: int = 9,
    loops: int = 100,
    warmup: int = 10,
) -> dict[str, Any]:
    """Time complete calls, with equal warmup/work counts and alternating order."""
    if not arms or samples < 3 or loops < 1 or warmup < 0:
        raise ValueError("nonempty arms, >=3 samples, positive loops and nonnegative warmup required")
    names = list(arms)
    elapsed: dict[str, list[int]] = {name: [] for name in names}
    cpu: dict[str, list[float]] = {name: [] for name in names}
    for name in names:
        for _ in range(warmup):
            arms[name]()
    for sample in range(samples):
        rotation = (sample // 2) % len(names)
        order = names[rotation:] + names[:rotation]
        if sample % 2:
            order.reverse()
        for name in order:
            gc.collect()
            start_cpu = time.process_time_ns()
            for _ in range(loops):
                start = time.perf_counter_ns()
                arms[name]()
                elapsed[name].append(time.perf_counter_ns() - start)
            cpu[name].append((time.process_time_ns() - start_cpu) / loops)
    result: dict[str, Any] = {}
    for name in names:
        gc.collect()
        tracemalloc.start()
        arms[name]()
        _current, peak = tracemalloc.get_traced_memory()
        tracemalloc.stop()
        values = elapsed[name]
        result[name] = {
            "calls": len(values),
            "wall_ns_p50": statistics.median(values),
            "wall_ns_p95": percentile(values, 95),
            "wall_ns_p99": percentile(values, 99),
            "wall_ns_mean": statistics.mean(values),
            "cpu_ns_per_call_median": statistics.median(cpu[name]),
            "calls_per_second_from_mean": 1e9 / statistics.mean(values),
            "python_allocated_peak_bytes_separate_call": peak,
            "raw_wall_ns": values,
            "raw_batch_cpu_ns_per_call": cpu[name],
        }
    return {
        "arms": result,
        "samples": samples,
        "loops": loops,
        "warmup": warmup,
        "timing_boundary": "one complete supplied callable; not necessarily one market event",
        "memory_limit": "tracemalloc is Python allocation only; no native-heap attribution",
        "instrumentation": "same two perf_counter_ns reads per call in every arm",
        "order": "rotated and reversed by sample",
    }


def environment() -> dict[str, Any]:
    return {
        "system": platform.system(),
        "machine": platform.machine(),
        "python": platform.python_version(),
        "cpu_count": os.cpu_count(),
        "loadavg": list(os.getloadavg()),
        "process_maxrss_kib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
        "maxrss_scope": "whole process including all imported libraries; not per-arm",
    }


def digest_json(value: object) -> str:
    raw = json.dumps(value, sort_keys=True, separators=(",", ":"), default=str).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def write_report(path: str | Path, document: object) -> None:
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(document, indent=2, default=str) + "\n", encoding="utf-8")
