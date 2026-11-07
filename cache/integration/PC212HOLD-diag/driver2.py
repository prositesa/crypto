"""PC2-12 hold diagnosis 2 (scratch, never committed): by load level, how often the old wall
criterion and the fixed criterion (wall less run-queue wait) fail, and what the residual is."""

import gc
import json
import os
import resource
import subprocess
import sys
import time

WORK = os.getcwd()
sys.path[:0] = [os.path.join(WORK, "src"), WORK]
from trader_safebox.gate import bench, decoder  # noqa: E402
import tests.safebox.gate.test_web_pins_leaf as leaf  # noqa: E402

FD = os.open("/proc/thread-self/schedstat", os.O_RDONLY)
STAT = ("user", "nice", "system", "idle", "iowait", "irq", "softirq", "steal")


def stat_totals() -> dict[str, int]:
    with open("/proc/stat", encoding="ascii") as f:
        parts = f.readline().split()
    return dict(zip(STAT, map(int, parts[1:9])))


def sample() -> tuple[int, ...]:
    ru = resource.getrusage(resource.RUSAGE_THREAD)
    wait = int(os.pread(FD, 128, 0).split()[1])
    return (time.monotonic_ns(), time.thread_time_ns(), wait, ru.ru_nivcsw, ru.ru_nvcsw,
            ru.ru_minflt)


def one_reload(data: bytes) -> list[list[int]]:
    rows: list[list[int]] = []
    last = [sample()]

    def pause() -> None:
        now = sample()
        rows.append([n - p for n, p in zip(now, last[0])])
        last[0] = now

    decoder.decode_array(data, ("symbols",), frozenset({"symbol"}), pause=pause, reload=True)
    return rows[1:]


def level(busy: int, reloads: int, calls: int) -> dict[str, object]:
    procs = [subprocess.Popen([sys.executable, "-I", "-c", "while True: pass"])
             for _ in range(busy)]
    try:
        time.sleep(1.0)
        data = bench.exchange_info_document()
        before = stat_totals()
        fail = {"wall": 0, "wall_minus_runq": 0, "cpu": 0}
        residual: list[dict[str, int]] = []
        intervals = 0
        for _ in range(reloads):
            gc.collect()
            rows = one_reload(data)
            intervals += len(rows)
            fail["wall"] += max(r[0] for r in rows) >= 5_000_000
            fail["wall_minus_runq"] += max(r[0] - r[2] for r in rows) >= 5_000_000
            fail["cpu"] += max(r[1] for r in rows) >= 5_000_000
            for r in rows:
                if r[0] - r[2] >= 5_000_000:
                    residual.append({"wall": r[0], "runq": r[2], "cpu": r[1],
                                     "off": r[0] - r[2] - r[1], "nivcsw": r[3],
                                     "nvcsw": r[4], "minflt": r[5]})
        after = stat_totals()
        failures: list[str] = []
        for _ in range(calls):
            gc.collect()
            try:
                leaf.test_the_longest_hold_of_a_reload_stays_far_below_a_whole_document_load()
            except AssertionError as exc:
                failures.append(str(exc).splitlines()[0][:60])
        return {
            "busy_procs": busy, "reloads": reloads, "intervals": intervals,
            "reloads_failing_by": fail,
            "fixed_test_calls": calls, "fixed_test_failed": len(failures),
            "fixed_test_messages": failures[:4],
            "proc_stat_delta_ticks": {k: after[k] - before[k] for k in STAT},
            "residual_count": len(residual),
            "residual_with_voluntary_switch": sum(r["nvcsw"] > 0 for r in residual),
            "residual_cpu_ge_4ms": sum(r["cpu"] >= 4_000_000 for r in residual),
            "residual_off_ge_4ms": sum(r["off"] >= 4_000_000 for r in residual),
            "residual_examples": residual[:8],
        }
    finally:
        for proc in procs:
            proc.kill()
        for proc in procs:
            proc.wait()


print("ENV", json.dumps({"cpus": os.cpu_count(), "proc_stat": stat_totals()}), flush=True)
for busy in (0, 10, 18, 24, 30, 40):
    print("LEVEL", json.dumps(level(busy, 40, 30)), flush=True)
