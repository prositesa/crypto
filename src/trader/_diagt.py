"""DIAG (temporary, to be reverted): bounded scalar timers of the runtime reopen."""

import sys
import threading
import time

_ACC: dict[str, list[int]] = {}
_KEYS: dict[str, int] = {}
_MARKS = [0]
_LOCK = threading.Lock()
_WATCH = [0]


def now() -> int:
    return time.monotonic_ns()


def mark(name: str, extra: str = "") -> None:
    if _MARKS[0] >= 400:
        return
    _MARKS[0] += 1
    sys.stderr.write(
        f"DIAGT {name} {time.monotonic_ns() // 1_000_000} th={threading.get_ident() % 10000} {extra[:700]}\n"
    )


def acc(name: str, started: int) -> None:
    add(name, time.monotonic_ns() - started)


def add(name: str, elapsed: int) -> None:
    with _LOCK:
        row = _ACC.setdefault(name, [0, 0, 0])
        row[0] += 1
        row[1] += elapsed
        row[2] = max(row[2], elapsed)


class Lap:
    __slots__ = ("p", "t")

    def __init__(self, p: str) -> None:
        self.p = p
        self.t = time.monotonic_ns()

    def step(self, n: str) -> None:
        t = time.monotonic_ns()
        add(self.p + "." + n, t - self.t)
        self.t = t


def L(p: str) -> Lap:  # noqa: N802
    return Lap(p)


def key(name: str) -> None:
    _KEYS[name] = _KEYS.get(name, 0) + 1


def dump(tag: str) -> None:
    with _LOCK:
        items = sorted(_ACC.items())
    rows = [f"{k}={v[0]}/{v[1] // 1_000_000}/{v[2] // 1_000_000}" for k, v in items]
    line = ""
    part = 0
    for row in rows[:400]:
        if len(line) + len(row) > 1500:
            sys.stderr.write(f"DIAGA {tag}#{part} {time.monotonic_ns() // 1_000_000} {line}\n")
            part += 1
            line = ""
        line += row + " "
    sys.stderr.write(f"DIAGA {tag}#{part} {time.monotonic_ns() // 1_000_000} {line}\n")


def reset() -> None:
    with _LOCK:
        _ACC.clear()


def watch(tag: str, after_s: float) -> None:
    _WATCH[0] += 1
    generation = _WATCH[0]

    def run() -> None:
        time.sleep(after_s)
        if _WATCH[0] == generation:
            dump(tag)

    threading.Thread(target=run, name="diag-watch", daemon=True).start()
