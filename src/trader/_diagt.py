"""DIAG (temporary, to be reverted): bounded scalar timers of the runtime reopen."""

import sys
import threading
import time

_ACC: dict[str, list[int]] = {}
_KEYS: dict[str, int] = {}
_MARKS = [0]


def now() -> int:
    return time.monotonic_ns()


def mark(name: str, extra: str = "") -> None:
    if _MARKS[0] >= 400:
        return
    _MARKS[0] += 1
    sys.stderr.write(
        f"DIAGT {name} {time.monotonic_ns() // 1_000_000} th={threading.get_ident() % 10000} {extra[:200]}\n"
    )


def acc(name: str, started: int) -> None:
    row = _ACC.setdefault(name, [0, 0])
    row[0] += 1
    row[1] += time.monotonic_ns() - started


def key(name: str) -> None:
    _KEYS[name] = _KEYS.get(name, 0) + 1


def dump(tag: str) -> None:
    rows = " ".join(f"{k}={v[0]}/{v[1] // 1_000_000}" for k, v in sorted(_ACC.items()))
    keys = sorted(_KEYS.values(), reverse=True)
    sys.stderr.write(
        f"DIAGA {tag} {time.monotonic_ns() // 1_000_000} distinct={len(keys)} counts={keys[:20]} {rows[:3000]}\n"
    )
