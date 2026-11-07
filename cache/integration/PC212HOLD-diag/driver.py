"""PC2-12 hold diagnosis (scratch, never committed): what is in a wall interval between two
decoder yields: thread CPU time, run-queue wait (schedstat run_delay), context switches, faults."""

import ctypes
import gc
import json
import os
import platform
import resource
import subprocess
import sys
import time
from pathlib import Path

WORK = os.getcwd()
sys.path[:0] = [os.path.join(WORK, "src"), WORK]
from trader_safebox.gate import bench, decoder  # noqa: E402

FD = os.open("/proc/thread-self/schedstat", os.O_RDONLY)
FIELDS = ("wall", "cpu", "runq", "sumexec", "slices", "nivcsw", "nvcsw", "minflt", "majflt")
TEST = (
    "tests/safebox/gate/test_web_pins_leaf.py::"
    "test_the_longest_hold_of_a_reload_stays_far_below_a_whole_document_load"
)


def sample() -> tuple[int, ...]:
    ru = resource.getrusage(resource.RUSAGE_THREAD)
    run, wait, slices = os.pread(FD, 128, 0).split()
    return (
        time.monotonic_ns(), time.thread_time_ns(), int(wait), int(run), int(slices),
        ru.ru_nivcsw, ru.ru_nvcsw, ru.ru_minflt, ru.ru_majflt,
    )


def one_reload(data: bytes) -> list[list[int]]:
    rows: list[list[int]] = []
    last = [sample()]

    def pause() -> None:
        now = sample()
        rows.append([n - p for n, p in zip(now, last[0])])
        last[0] = now

    decoder.decode_array(data, ("symbols",), frozenset({"symbol"}), pause=pause, reload=True)
    return rows[1:]


def pct(values: list[int], q: float) -> int:
    s = sorted(values)
    return s[min(len(s) - 1, int(q * len(s)))]


def phase(name: str, reloads: int) -> dict[str, object]:
    data = bench.exchange_info_document()
    rows: list[list[int]] = []
    fail = {"wall": 0, "cpu": 0, "wall_minus_runq": 0}
    for _ in range(reloads):
        gc.collect()
        got = one_reload(data)
        rows += got
        fail["wall"] += max(r[0] for r in got) >= 5_000_000
        fail["cpu"] += max(r[1] for r in got) >= 5_000_000
        fail["wall_minus_runq"] += max(r[0] - r[2] for r in got) >= 5_000_000
    wall = [r[0] for r in rows]
    cpu = [r[1] for r in rows]
    hold = [r[0] - r[2] for r in rows]
    off = [r[0] - r[2] - r[1] for r in rows]  # neither on CPU nor on a run queue
    outliers = [dict(zip(FIELDS, r)) for r in rows if r[0] >= 5_000_000]
    return {
        "phase": name,
        "reloads": reloads,
        "intervals": len(rows),
        "reloads_failing_bound_by": fail,
        "wall_p50_p99_max": [pct(wall, 0.5), pct(wall, 0.99), max(wall)],
        "cpu_p50_p99_max": [pct(cpu, 0.5), pct(cpu, 0.99), max(cpu)],
        "wall_minus_runq_p50_p99_max": [pct(hold, 0.5), pct(hold, 0.99), max(hold)],
        "wall_minus_runq_minus_cpu_max": max(off),
        "wall_ge_1ms": sum(w >= 1_000_000 for w in wall),
        "wall_ge_5ms": len(outliers),
        "outliers_with_cpu_lt_1ms": sum(o["cpu"] < 1_000_000 for o in outliers),
        "outliers_with_hold_lt_1ms": sum(o["wall"] - o["runq"] < 1_000_000 for o in outliers),
        "outliers_with_involuntary_switch": sum(o["nivcsw"] > 0 for o in outliers),
        "outliers_with_major_fault": sum(o["majflt"] > 0 for o in outliers),
        "outlier_examples": outliers[:12],
    }


def fixed_test_in_process(calls: int) -> dict[str, object]:
    import tests.safebox.gate.test_web_pins_leaf as leaf

    failures: list[str] = []
    for _ in range(calls):
        gc.collect()
        try:
            leaf.test_the_longest_hold_of_a_reload_stays_far_below_a_whole_document_load()
        except AssertionError as exc:
            failures.append(str(exc)[:200])
    return {"calls": calls, "failed": len(failures), "messages": failures[:5]}


def gil_sleep_in_process(reloads: int) -> dict[str, object]:
    """A decoder that sleeps 6 ms every 50th value WITH THE GIL HELD (ctypes.PyDLL): thread CPU
    time misses that hold, wall minus run-queue wait keeps it."""
    original = decoder._Cursor.value
    libc = ctypes.PyDLL(None)
    count = [0]

    def value(self: object) -> object:
        found = original(self)  # type: ignore[arg-type]
        count[0] += 1
        if count[0] % 50 == 0:
            libc.usleep(6000)
        return found

    decoder._Cursor.value = value  # type: ignore[method-assign]
    try:
        return phase("gil_sleep_mutant_in_process", reloads)
    finally:
        decoder._Cursor.value = original  # type: ignore[method-assign]


class Load:
    def __init__(self, count: int) -> None:
        self.count = count
        self.procs: list[subprocess.Popen[bytes]] = []

    def __enter__(self) -> "Load":
        self.procs = [
            subprocess.Popen([sys.executable, "-I", "-c", "while True: pass"])
            for _ in range(self.count)
        ]
        time.sleep(1.0)
        return self

    def __exit__(self, *_: object) -> None:
        for proc in self.procs:
            proc.kill()
        for proc in self.procs:
            proc.wait()


DECODER = Path(WORK, "src/trader_safebox/gate/decoder.py")
ORIGINAL = DECODER.read_text(encoding="utf-8")
ANCHOR = "        self.at = end\n        self.breathe()\n"
assert ORIGINAL.count(ANCHOR) == 1
HEADER_ANCHOR = "_CLOCK: Final = SystemClock()\n"
assert ORIGINAL.count(HEADER_ANCHOR) == 1


def mutant(body: str, header: str) -> str:
    text = ORIGINAL.replace(HEADER_ANCHOR, HEADER_ANCHOR + header)
    return text.replace(ANCHOR, "        self.at = end\n" + body + "        self.breathe()\n")


MUTANTS = {
    # a pure-Python loop that holds the GIL for 5.2 ms of thread CPU every 50th value
    "cpu_hold_5_2ms": mutant(
        "        _MUT[0] += 1\n"
        "        if _MUT[0] % 50 == 0:\n"
        "            _s = _time.thread_time_ns()\n"
        "            while _time.thread_time_ns() - _s < 5_200_000:\n"
        "                pass\n",
        "import time as _time\n_MUT = [0]\n",
    ),
    # a 6 ms sleep with the GIL held (ctypes.PyDLL keeps it) every 50th value
    "gil_held_sleep_6ms": mutant(
        "        _MUT[0] += 1\n"
        "        if _MUT[0] % 50 == 0:\n"
        "            _ctypes.PyDLL(None).usleep(6000)\n",
        "import ctypes as _ctypes\n_MUT = [0]\n",
    ),
}


def run_pytest(tag: str) -> dict[str, object]:
    env = dict(os.environ, PYTHONPATH=os.path.join(WORK, "src"))
    check = subprocess.run(
        [sys.executable, "-c",
         "import trader_safebox.gate.decoder as d; print(d.__file__, hasattr(d, '_MUT'))"],
        cwd=WORK, env=env, capture_output=True, text=True, check=False,
    )
    done = subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider",
         TEST],
        cwd=WORK, env=env, capture_output=True, text=True, check=False,
    )
    tail = [line for line in done.stdout.splitlines() if line.startswith(("E ", "FAILED", "1 "))]
    return {"run": tag, "imported": check.stdout.strip() or check.stderr[-300:],
            "exit": done.returncode, "tail": tail[-6:]}


def main() -> None:
    report: dict[str, object] = {
        "kernel": platform.release(),
        "cpus": os.cpu_count(),
        "schedstat_now": os.pread(FD, 128, 0).decode().strip(),
        "cpu_max": Path("/sys/fs/cgroup/cpu.max").read_text().strip()
        if Path("/sys/fs/cgroup/cpu.max").exists() else None,
        "switchinterval": sys.getswitchinterval(),
        "decoder_file": decoder.__file__,
    }
    print("ENV", json.dumps(report), flush=True)
    print("PHASE", json.dumps(phase("idle", 30)), flush=True)
    load = 2 * (os.cpu_count() or 4)
    with Load(load):
        print("PHASE", json.dumps(phase(f"load_{load}_busy_procs", 60)), flush=True)
        print("FIXED_IN_PROCESS_UNDER_LOAD", json.dumps(fixed_test_in_process(60)), flush=True)
        print("PYTEST", json.dumps(run_pytest("unmutated_under_load")), flush=True)
    print("FIXED_IN_PROCESS_IDLE", json.dumps(fixed_test_in_process(20)), flush=True)
    print("PHASE", json.dumps(gil_sleep_in_process(5)), flush=True)
    print("PYTEST", json.dumps(run_pytest("unmutated_idle")), flush=True)
    try:
        for name, text in MUTANTS.items():
            DECODER.write_text(text, encoding="utf-8")
            print("PYTEST", json.dumps(run_pytest(f"mutant_{name}_idle")), flush=True)
            with Load(load):
                print("PYTEST", json.dumps(run_pytest(f"mutant_{name}_under_load")), flush=True)
    finally:
        DECODER.write_text(ORIGINAL, encoding="utf-8")
    print("PYTEST", json.dumps(run_pytest("restored_idle")), flush=True)


main()
