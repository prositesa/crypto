"""Independent B4-R04 DATA reference from the card, with no project imports.

Inputs already carry base quantities and explicit bucket/receipt coordinates. The reference
groups sorted visible receipts, uses sets of expected bucket ends for continuity and a closed
geometric-weight formula for EMA (not the product's recurrence). It returns plain strings and
Fractions. Caller-declared windows are not calibrated here. Empirical mid-rank and nearest-rank
q99 are the explicitly recorded engineering readings; no predictive OI rule is implemented.
"""

from bisect import bisect_left, bisect_right
from collections.abc import Sequence
from fractions import Fraction
from itertools import groupby
from typing import Final

STEP: Final = 300_000
HISTORY: Final = 90 * 86_400_000
NEW: Final = 14 * 86_400_000
type Row = tuple[int, int, Fraction]
"""(declared stamp or end, actual receive time, base OI or forceOrder quote amount)."""


def _visible(rows: Sequence[Row], *, offset: int, at: int, close: int) -> dict[int, Fraction]:
    candidates = [(stamp + offset, receive, value) for stamp, receive, value in rows]
    candidates = [row for row in candidates if row[0] <= at and row[1] <= close]
    result: dict[int, Fraction] = {}
    for (end, _received), group in groupby(sorted(candidates), key=lambda row: row[:2]):
        values = {row[2] for row in group}
        if len(values) != 1:
            raise ValueError("conflicting visible receipt")
        # Sorted groups visit every receipt oldest first, so the last group is the
        # final fact available for this bucket at the declared knowledge cutoff.
        result[end] = values.pop()
    return result


def _full(keys: set[int], start: int, at: int) -> bool:
    return bool(keys) and keys == set(range(start, at + STEP, STEP))


def _geometric_ema(values: Sequence[Fraction], period: int) -> tuple[Fraction, Fraction]:
    seed = sum(values[:period], Fraction()) / period
    tail = values[period:]
    decay = Fraction(period - 1, period + 1)
    last = seed * decay ** len(tail) + (1 - decay) * sum(
        (value * decay ** (len(tail) - i - 1) for i, value in enumerate(tail)), Fraction()
    )
    return seed, last


def reference(  # noqa: PLR0913 - plain independent DATA coordinates and outcomes
    rows: Sequence[Row],
    forced_rows: Sequence[Row],
    *,
    at: int,
    close: int,
    stamp: str,
    onboard: int | None,
    window: int,
    period: int,
    slope: int,
    minimum: int,
) -> dict[str, object]:
    empty: dict[str, object] = {
        "state": "NO_TRADE",
        "base_quantity": None,
        "change": None,
        "rank": None,
        "change_class": None,
        "ema_level": None,
        "ema_before": None,
        "ema_sign": None,
        "tags": (),
        "reference_changes": 0,
        "reference_liquidations": 0,
    }
    oi = _visible(rows, offset=STEP if stamp == "START" else 0, at=at, close=close)
    force = _visible(forced_rows, offset=0, at=at, close=close)
    if at not in oi or at not in force or onboard is None or at < onboard:
        return empty
    window_ms = window * STEP
    history_start = at - HISTORY
    left = max(min(oi), min(history_start - window_ms, at - (period + slope - 1) * STEP))
    keys = {time for time in oi if left <= time <= at}
    force_keys = {time for time in force if history_start <= time <= at}
    force_first = max(history_start, min(force))
    if not _full(keys, left, at) or not _full(force_keys, force_first, at):
        return empty
    if at - window_ms not in oi or len(keys) < period + slope:
        return {**empty, "state": "INSUFFICIENT"}
    if oi[at - window_ms] == 0:
        return empty
    current = oi[at] / oi[at - window_ms] - 1
    changes = sorted(
        oi[time] / oi[time - window_ms] - 1
        for time in keys
        if history_start <= time < at and time - window_ms in oi and oi[time - window_ms] > 0
    )
    forced = sorted(force[time] for time in force_keys if time < at)
    if len(changes) < minimum or len(forced) < minimum:
        return {**empty, "state": "INSUFFICIENT"}
    rank = Fraction(
        bisect_left(changes, current) + bisect_right(changes, current), 2 * len(changes)
    )
    change_class = "FLAT"
    if rank >= Fraction(7, 10):
        change_class = "RISING"
    elif rank <= Fraction(3, 10):
        change_class = "FALLING"
    values = [oi[time] for time in sorted(keys)[-(period + slope) :]]
    before, level = _geometric_ema(values, period)
    sign = "UNCHANGED"
    if level > before:
        sign = "UP"
    elif level < before:
        sign = "DOWN"
    tags: list[str] = []
    if at - onboard < NEW:
        tags.append("NEW_LISTING")
    quantile_position, remainder = divmod(99 * len(forced), 100)
    q99 = forced[quantile_position + bool(remainder) - 1]
    if force[at] > q99:
        tags.append("LIQ")
    return {
        "state": "OK",
        "base_quantity": oi[at],
        "change": current,
        "rank": rank,
        "change_class": change_class,
        "ema_level": level,
        "ema_before": before,
        "ema_sign": sign,
        "tags": tuple(sorted(tags)),
        "reference_changes": len(changes),
        "reference_liquidations": len(forced),
    }
