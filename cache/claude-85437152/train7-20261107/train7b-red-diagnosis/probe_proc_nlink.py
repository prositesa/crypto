"""Measure whether /proc st_nlink tracks process churn and breaks _clock_domain().

Run inside the gate image as uid 1000 with the worktree mounted read-only at /w.
Diagnostic only; nothing here is a fix or a test.
"""

import os
import subprocess
import sys
import threading

sys.path.insert(0, "/w/src")

from trader.sys.service import brain_installation as bi  # noqa: E402

N = int(sys.argv[1]) if len(sys.argv) > 1 else 3000

# (a) Does /proc st_nlink follow the process count?
a = os.lstat("/proc").st_nlink
child = subprocess.Popen(["sleep", "2"])
b = os.lstat("/proc").st_nlink
child.wait()
c = os.lstat("/proc").st_nlink
print(f"A /proc st_nlink before={a} with-child={b} after-exit={c}", flush=True)


def run(label: str, churn: bool) -> dict[str, int]:
    stop = threading.Event()

    def spin() -> None:
        while not stop.is_set():
            subprocess.run(["true"], check=False)

    thread = threading.Thread(target=spin) if churn else None
    if thread is not None:
        thread.start()
    fails: dict[str, int] = {}
    ok = 0
    try:
        for _ in range(N):
            try:
                bi._clock_domain()
                ok += 1
            except Exception as error:  # noqa: BLE001 -- diagnostic count by class
                key = type(error).__name__
                fails[key] = fails.get(key, 0) + 1
    finally:
        stop.set()
        if thread is not None:
            thread.join()
    print(f"{label} N={N} ok={ok} fails={fails}", flush=True)
    return fails


run("B baseline-no-churn", churn=False)
run("C with-process-churn", churn=True)

# (d) Same churn, identity WITHOUT st_nlink: isolates that one field as the cause.
original = bi._clock_identity
bi._clock_identity = lambda info: (  # type: ignore[assignment]
    info.st_dev,
    info.st_ino,
    info.st_mode,
    info.st_uid,
    info.st_gid,
)
try:
    run("D with-churn-identity-minus-nlink", churn=True)
finally:
    bi._clock_identity = original

# (e) Production wrapper class under churn (what the publisher sees).
stop = threading.Event()


def spin2() -> None:
    while not stop.is_set():
        subprocess.run(["true"], check=False)


t = threading.Thread(target=spin2)
t.start()
seen: dict[str, int] = {}
for _ in range(N):
    try:
        bi._time_namespace()
    except Exception as error:  # noqa: BLE001
        key = f"{type(error).__name__}:{error}"
        seen[key] = seen.get(key, 0) + 1
stop.set()
t.join()
print(f"E _time_namespace with-churn N={N} fails={seen}", flush=True)
