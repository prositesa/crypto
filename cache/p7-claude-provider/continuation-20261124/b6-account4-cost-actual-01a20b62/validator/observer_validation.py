# ruff: noqa: INP001
"""Strict metadata-only reader for the frozen R7 observer's pytest log frame."""

from __future__ import annotations

import json
import math
import unicodedata
from typing import Final, cast

_FORMAT: Final = "p7.account-property-cost-observation.v1"
_PHASES: Final = frozenset({"collection", "account-sequence", "runner-sequence"})
_ROW_LIMIT: Final = 12
_MAX_ROWS: Final = 72
_FILE_LIMIT: Final = 48
_FUNCTION_LIMIT: Final = 96
# cProfile maps inlinetime to exclusive tottime and totaltime to inclusive
# cumtime (also for recursion). Only comparison roundoff is tolerated: 1 ps
# absolute or 1e-12 relative; no times are altered or synthesized.
# https://docs.python.org/3.14/library/profile.html
_TIME_REL_TOL: Final = 1e-12
_TIME_ABS_TOL: Final = 1e-12
_FIXED: Final = {
    "format": _FORMAT,
    "clock": "cProfile default elapsed timer; current thread only, includes blocking",
    "window": "collection; selected whole setup/call/teardown protocol",
    "excluded": "startup before sessionstart; other threads/processes",
    "profiling_overhead": "NOT_ISOLATED; no speed credit from profiled wall time",
}
_TOP_KEYS: Final = frozenset(
    {
        *_FIXED,
        "observer_complete",
        "errors",
        "profile_override",
        "cumulative_is_inclusive_not_additive",
        "row_limit_per_sort_per_window",
        "observations",
    }
)
_WINDOW_KEYS: Final = frozenset(
    {
        "phase",
        "unique_functions",
        "calls",
        "profiled_inline_seconds_total",
        "top_self",
        "top_cumulative",
    }
)
_COST_KEYS: Final = frozenset(
    {
        "file",
        "function",
        "line",
        "primitive_calls",
        "total_calls",
        "self_seconds",
        "cumulative_seconds",
    }
)
_NONFINITE = object()


class _Object:
    """Keep every JSON key until the target frame is identified, including escapes."""

    __slots__ = ("pairs",)

    def __init__(self, pairs: list[tuple[str, object]]) -> None:
        self.pairs = pairs


def _nonfinite(_token: str) -> object:
    return _NONFINITE


def _plain(value: object) -> object:
    if value is _NONFINITE or (type(value) is float and not math.isfinite(value)):
        raise ValueError("json-number")
    if isinstance(value, _Object):
        result: dict[str, object] = {}
        for key, item in value.pairs:
            if key in result:
                raise ValueError("json-key")
            result[key] = _plain(item)
        return result
    if isinstance(value, list):
        return [_plain(item) for item in value]
    return value


def _mapping(value: object, keys: frozenset[str], label: str) -> dict[str, object]:
    if type(value) is not dict:
        raise ValueError(label)
    result = cast("dict[str, object]", value)
    if result.keys() != keys:
        raise ValueError(label)
    return result


def _count(value: object, label: str) -> int:
    if type(value) is not int or value < 0:
        raise ValueError(label)
    return value


def _seconds(value: object) -> float:
    if type(value) not in {int, float}:
        raise ValueError("seconds")
    try:
        number = float(cast("int | float", value))
    except OverflowError:
        raise ValueError("seconds") from None
    if not math.isfinite(number) or number < 0:
        raise ValueError("seconds")
    return number


def _label(value: object, limit: int) -> None:
    if type(value) is not str or len(value) > limit:
        raise ValueError("label")
    if any(
        unicodedata.category(character) in {"Cc", "Cf", "Cs", "Zl", "Zp"} for character in value
    ):
        raise ValueError("label")


def _exceeds(left: float, right: float) -> bool:
    return left > right and not math.isclose(
        left, right, rel_tol=_TIME_REL_TOL, abs_tol=_TIME_ABS_TOL
    )


def _costs(value: object, metric: str, unique: int, calls: int, inline: float) -> int:
    if type(value) is not list:
        raise ValueError("rows")
    rows = cast("list[object]", value)
    if len(rows) != min(_ROW_LIMIT, unique):
        raise ValueError("rows")
    previous = math.inf
    displayed_calls = 0
    displayed_self: list[float] = []
    for item in rows:
        row = _mapping(item, _COST_KEYS, "cost-schema")
        _label(row["file"], _FILE_LIMIT)
        _label(row["function"], _FUNCTION_LIMIT)
        _count(row["line"], "line")
        primitive = _count(row["primitive_calls"], "primitive-calls")
        total = _count(row["total_calls"], "total-calls")
        if primitive > total:
            raise ValueError("call-order")
        own = _seconds(row["self_seconds"])
        cumulative = _seconds(row["cumulative_seconds"])
        if _exceeds(own, cumulative):
            raise ValueError("time-order")
        ordered = own if metric == "self_seconds" else cumulative
        # The producer sorts the exact floats; JSON round-trips those floats.
        if ordered > previous:
            raise ValueError("sort-order")
        previous = ordered
        displayed_calls += total
        displayed_self.append(own)
    if displayed_calls > calls:
        raise ValueError("window-calls")
    try:
        visible_inline = math.fsum(displayed_self)
    except OverflowError:
        raise ValueError("window-seconds") from None
    if _exceeds(visible_inline, inline):
        raise ValueError("window-seconds")
    return len(rows)


def _validate_frame(value: object) -> dict[str, object]:
    frame = _mapping(value, _TOP_KEYS, "frame-schema")
    if any(type(frame[key]) is not str or frame[key] != fixed for key, fixed in _FIXED.items()):
        raise ValueError("frame-constant")
    if (
        frame["observer_complete"] is not True
        or frame["profile_override"] is not False
        or frame["cumulative_is_inclusive_not_additive"] is not True
        or type(frame["errors"]) is not list
        or frame["errors"] != []
    ):
        raise ValueError("observer-incomplete")
    if _count(frame["row_limit_per_sort_per_window"], "row-limit") != _ROW_LIMIT:
        raise ValueError("row-limit")
    observations = frame["observations"]
    if type(observations) is not list or len(observations) != len(_PHASES):
        raise ValueError("windows")
    phases: set[str] = set()
    row_count = 0
    for item in observations:
        window = _mapping(item, _WINDOW_KEYS, "window-schema")
        phase = window["phase"]
        if type(phase) is not str or phase not in _PHASES or phase in phases:
            raise ValueError("phase")
        phases.add(phase)
        unique = _count(window["unique_functions"], "unique-functions")
        calls = _count(window["calls"], "calls")
        inline = _seconds(window["profiled_inline_seconds_total"])
        if unique == 0 and (calls != 0 or inline != 0):
            raise ValueError("empty-window")
        row_count += _costs(window["top_self"], "self_seconds", unique, calls, inline)
        row_count += _costs(window["top_cumulative"], "cumulative_seconds", unique, calls, inline)
    if phases != _PHASES or row_count > _MAX_ROWS:
        raise ValueError("windows")
    return frame


def validate_observer_log(raw: str) -> dict[str, object]:
    """Read exactly one original single-line JSON frame; never run a profiler/test.

    Ordinary pytest text and unrelated JSON objects are not observer frames.
    Malformed object-looking lines and marker-bearing nonframes are ambiguous
    and refused. Target objects retain duplicate keys until strict validation.
    Only the genuinely parsed frame is returned, without derived metadata.
    """
    if type(raw) is not str:
        raise ValueError("log-type")
    frames: list[_Object] = []
    for line in raw.splitlines():
        text = line.strip()
        if not text.startswith("{"):
            if _FORMAT in text:
                raise ValueError("frame-line")
            continue
        try:
            decoded: object = json.loads(text, object_pairs_hook=_Object, parse_constant=_nonfinite)
        except (ValueError, RecursionError):
            raise ValueError("frame-json") from None
        if isinstance(decoded, _Object) and any(
            key == "format" and item == _FORMAT for key, item in decoded.pairs
        ):
            frames.append(decoded)
    if len(frames) != 1:
        raise ValueError("frame-count")
    try:
        frame = _plain(frames[0])
    except RecursionError:
        raise ValueError("frame-depth") from None
    return _validate_frame(frame)
