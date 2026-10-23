"""Sharding of the full suite (judge step J3): the shard count from the workshop's memory, the
files of each shard, and each shard's active-time budget (L0).

Owner document: the self-improvement and safe-box plan (.cache/si-design/PLAN.md), task SI11
    ("plan_shards(durations, n); shard_count(memory_high, bench_rss, twin_rss, peak)";
    property: "every file lands in exactly one shard"; mutation: "a file in two shards") and
    section 4.11 J3 (PLAT-10: shard count = min(6, max(2, floor((memory-high of
    trader-workshop - bench RSS - R1 twin RSS if one is live - 256 MiB headroom) / shard peak
    RSS))); "longest-processing-time first over the files, using the last measured durations";
    "Each shard's budget is 1.5 x the SI10-measured sum of its files' durations, with a floor of
    15 min, and an absolute wall cap of 6 h that ends the run VOID_PAUSED, never RED").
Filled in: the self-improvement pipeline, task SI11 (after SI0; worktree-eligible). The bench
    that runs the shards is task SI14.

What is fixed here:

* Memory is in bytes. ``twin_rss`` is 0 when no R1 twin is live. ``peak`` is the largest
  per-shard ru_maxrss of the last 5 J3 runs (the SI10 value until 5 runs exist): the caller's.
* ``plan_shards`` is LPT: files by duration, longest first (ties by path), each to the shard
  with the least load so far (ties to the lowest index). Every file lands in exactly one shard;
  a shard may be empty when there are fewer files than shards. The result is a function of the
  durations alone (no order of the input mapping matters).
* Durations are seconds as ``Decimal`` (a new test file without a measurement gets a value from
  the caller). ``shard_budget_s`` is the active-time budget of one shard; ``WALL_CAP_S`` is the
  absolute wall cap that ends the run VOID_PAUSED.

Fail closed: a malformed value raises ``ValueError`` (a value of the wrong type ``TypeError``).
No I/O, no clock, no randomness, no float.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from decimal import Context, Decimal, localcontext
from typing import Final

MIB: Final = 1024 * 1024
MAX_SHARDS: Final = 6
"""4.11 J3: at most 6 shards."""
MIN_SHARDS: Final = 2
"""4.11 J3: at least 2 shards."""
HEADROOM_BYTES: Final = 256 * MIB
"""4.11 J3: 256 MiB headroom."""
BUDGET_FACTOR: Final = Decimal("1.5")
"""4.11 J3: a shard's budget is 1.5 x the measured sum of its files' durations ..."""
BUDGET_FLOOR_S: Final = Decimal(15 * 60)
"""4.11 J3: ... with a floor of 15 min."""
WALL_CAP_S: Final = Decimal(6 * 60 * 60)
"""4.11 J3 (PLAT-17): the absolute wall cap of 6 h, which ends the run VOID_PAUSED."""
_CONTEXT: Final = Context(prec=34)


def _bytes(value: object, name: str) -> int:
    if type(value) is not int:
        raise TypeError(f"{name} is an int (bytes)")
    if value < 0:
        raise ValueError(f"{name} is not negative")
    return value


def shard_count(memory_high: int, bench_rss: int, twin_rss: int, peak: int) -> int:
    """4.11 J3: min(6, max(2, floor((memory_high - bench_rss - twin_rss - 256 MiB) / peak)))."""
    _bytes(memory_high, "memory_high")
    _bytes(bench_rss, "bench_rss")
    _bytes(twin_rss, "twin_rss")
    if _bytes(peak, "peak") == 0:
        raise ValueError("peak is positive")
    room = memory_high - bench_rss - twin_rss - HEADROOM_BYTES
    return min(MAX_SHARDS, max(MIN_SHARDS, room // peak))


@dataclass(frozen=True, slots=True)
class Shard:
    """One shard: its index, its files (in the order they were placed) and its load in s."""

    index: int
    files: tuple[str, ...]
    load_s: Decimal


def _duration(value: object, name: str) -> Decimal:
    if not isinstance(value, Decimal):
        raise TypeError(f"the duration of {name!r} is a Decimal")
    if not value.is_finite() or value < 0:
        raise ValueError(f"the duration of {name!r} is finite and not negative")
    return value


def plan_shards(durations: Mapping[str, Decimal], n: int) -> tuple[Shard, ...]:
    """4.11 J3: ``n`` shards by longest-processing-time first over ``durations`` (file -> s)."""
    if not isinstance(durations, Mapping):
        raise TypeError("durations maps a file to its seconds")
    if type(n) is not int:
        raise TypeError("n is an int")
    if n < 1:
        raise ValueError("n is at least 1")
    for path, seconds in durations.items():
        if not isinstance(path, str):
            raise TypeError("a file is a string")
        if not path:
            raise ValueError("a file is a non-empty string")
        _duration(seconds, path)
    files: list[list[str]] = [[] for _ in range(n)]
    loads = [Decimal(0)] * n
    with localcontext(_CONTEXT):
        for path in sorted(durations, key=lambda name: (-durations[name], name)):
            target = min(range(n), key=lambda index: (loads[index], index))
            files[target].append(path)
            loads[target] += durations[path]
    return tuple(Shard(index, tuple(files[index]), loads[index]) for index in range(n))


def shard_budget_s(load_s: Decimal) -> Decimal:
    """4.11 J3: the active-time budget of a shard whose files measured ``load_s`` seconds: 1.5 x
    the load, at least 15 min. Only ACTIVE time counts (wall time minus the time held at the
    pause point and any SIGSTOP intervals)."""
    _duration(load_s, "load_s")
    with localcontext(_CONTEXT):
        return max(BUDGET_FLOOR_S, BUDGET_FACTOR * load_s)
