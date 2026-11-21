"""DIAG (temporary, to be reverted): bounded scalar step timers for the native TX1 path."""

import sys
import threading
import time

_ACC: dict[str, list[int]] = {}
_MARKS = [0]


def now() -> int:
    return time.monotonic_ns()


def mark(name: str, extra: str = "") -> None:
    if _MARKS[0] >= 300:
        return
    _MARKS[0] += 1
    sys.stderr.write(
        f"DIAGT {name} {time.monotonic_ns() // 1_000_000} th={threading.get_ident() % 10000} {extra[:160]}\n"
    )


def acc(name: str, started: int) -> None:
    row = _ACC.setdefault(name, [0, 0])
    row[0] += 1
    row[1] += time.monotonic_ns() - started


def dump(tag: str) -> None:
    rows = " ".join(f"{k}={v[0]}/{v[1] // 1_000_000}ms" for k, v in sorted(_ACC.items()))
    sys.stderr.write(f"DIAGA {tag} {time.monotonic_ns() // 1_000_000} {rows[:3000]}\n")


def reset() -> None:
    _ACC.clear()
