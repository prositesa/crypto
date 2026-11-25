"""Strict metadata-only reader for the frozen R7 observer's pytest log frame."""

from __future__ import annotations

import json
import math
import unicodedata
from typing import Final, cast

_FORMAT: Final = "p7.account-property-cost-attribution.v1"
_PHASES: Final = frozenset({"collection", "account-sequence", "runner-sequence"})
_ROW_LIMIT: Final = 12
_MAX_ROWS: Final = 144
_FILE_LIMIT: Final = 48
_FUNCTION_LIMIT: Final = 96
_EDGE_LIMIT: Final = 8
_PATH_LIMIT: Final = 4
_DEPTH_LIMIT: Final = 8
_PATH_MIN_NODES: Final = 2
_STATE_LIMIT: Final = 256
_PARENT_LIMIT: Final = 16
_TARGETS: Final = frozenset(
    {
        "posix-fsync",
        "inspect-getattr-static",
        "inspect-shadowed-dict",
        "inspect-check-class",
        "typing-instancecheck",
        "builtin-isinstance",
    }
)
_LIMITS: Final = {
    "row_limit_per_sort_per_window": _ROW_LIMIT,
    "product_row_limit_per_sort_per_window": _ROW_LIMIT,
    "direct_edge_limit_per_target_per_window": _EDGE_LIMIT,
    "ancestor_path_limit_per_target_per_window": _PATH_LIMIT,
    "ancestor_depth_limit": _DEPTH_LIMIT,
    "ancestor_state_limit_per_target_per_window": _STATE_LIMIT,
    "ancestor_parent_limit_per_state": _PARENT_LIMIT,
}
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
    "product_scope": (
        "native cProfile code location under /work/src; labels basename/function/line only"
    ),
    "direct_edge_times": (
        "native cProfile subentry measurements; cumulative inclusive and nonadditive"
    ),
    "ancestor_paths": (
        "nearest product-src predecessor paths; reachability only, no timing allocation"
    ),
}
_TOP_KEYS: Final = frozenset(
    {
        *_FIXED,
        *_LIMITS,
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
        "product_function_count",
        "product_top_self",
        "product_top_cumulative",
        "native_direct_edge_count",
        "native_unresolved_subentries",
        "native_graph_complete",
        "targets",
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
_LABEL_KEYS: Final = frozenset({"file", "function", "line"})
_EDGE_KEYS: Final = frozenset(
    {
        "caller",
        "callee",
        "primitive_calls",
        "total_calls",
        "self_seconds",
        "cumulative_seconds",
    }
)
_TARGET_KEYS: Final = frozenset(
    {
        "target",
        "observed_functions",
        "incoming_edge_count",
        "direct_edges",
        "direct_edges_truncated",
        "reachability_paths",
        "search_states_examined",
        "search_truncated",
    }
)
_PATH_KEYS: Final = frozenset({"kind", "nodes"})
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


def _function_label(value: object) -> dict[str, object]:
    label = _mapping(value, _LABEL_KEYS, "function-label")
    _label(label["file"], _FILE_LIMIT)
    _label(label["function"], _FUNCTION_LIMIT)
    _count(label["line"], "line")
    return label


def _matches_target(label: dict[str, object], target: str) -> bool:
    file, function = label["file"], label["function"]
    if target == "posix-fsync":
        return file == "<builtin>" and function == "<built-in method posix.fsync>"
    if target == "builtin-isinstance":
        return file == "<builtin>" and function == "<built-in method builtins.isinstance>"
    if target == "typing-instancecheck":
        return file in {"typing.py", "typing_extensions.py"} and function == "__instancecheck__"
    expected = {
        "inspect-getattr-static": "getattr_static",
        "inspect-shadowed-dict": "_shadowed_dict",
        "inspect-check-class": "_check_class",
    }
    return file == "inspect.py" and function == expected.get(target)


def _edges(value: object, target: str, incoming: int, calls: int) -> int:
    if type(value) is not list or len(value) != min(incoming, _EDGE_LIMIT):
        raise ValueError("direct-edges")
    previous = math.inf
    for item in value:
        edge = _mapping(item, _EDGE_KEYS, "edge-schema")
        _function_label(edge["caller"])
        callee = _function_label(edge["callee"])
        if not _matches_target(callee, target):
            raise ValueError("edge-target")
        primitive = _count(edge["primitive_calls"], "edge-primitive-calls")
        total = _count(edge["total_calls"], "edge-total-calls")
        if primitive > total or total > calls:
            raise ValueError("edge-calls")
        own = _seconds(edge["self_seconds"])
        cumulative = _seconds(edge["cumulative_seconds"])
        if _exceeds(own, cumulative):
            raise ValueError("edge-time-order")
        if cumulative > previous:
            raise ValueError("edge-sort")
        previous = cumulative
    return len(value)


def _paths(value: object, target: str) -> int:
    if type(value) is not list or len(value) > _PATH_LIMIT:
        raise ValueError("paths")
    for item in value:
        path = _mapping(item, _PATH_KEYS, "path-schema")
        if type(path["kind"]) is not str or path["kind"] != "observed-edge reachability only":
            raise ValueError("path-kind")
        nodes = path["nodes"]
        if type(nodes) is not list or not _PATH_MIN_NODES <= len(nodes) <= _DEPTH_LIMIT + 1:
            raise ValueError("path-depth")
        labels = [_function_label(node) for node in nodes]
        if not _matches_target(labels[-1], target):
            raise ValueError("path-target")
    return len(value)


def _target(value: object, unique: int, calls: int, edge_count: int) -> tuple[str, int, int]:
    target = _mapping(value, _TARGET_KEYS, "target-schema")
    name = target["target"]
    if type(name) is not str or name not in _TARGETS:
        raise ValueError("target-name")
    observed = _count(target["observed_functions"], "target-observed")
    incoming = _count(target["incoming_edge_count"], "incoming-edges")
    states = _count(target["search_states_examined"], "search-states")
    if observed > unique or incoming > edge_count or states > _STATE_LIMIT:
        raise ValueError("target-counts")
    if type(target["direct_edges_truncated"]) is not bool or target["direct_edges_truncated"] != (
        incoming > _EDGE_LIMIT
    ):
        raise ValueError("edge-truncation")
    if type(target["search_truncated"]) is not bool:
        raise ValueError("search-truncation")
    edges = _edges(target["direct_edges"], name, incoming, calls)
    paths = _paths(target["reachability_paths"], name)
    if observed == 0:
        if incoming != 0 or paths != 0 or states != 0 or target["search_truncated"]:
            raise ValueError("absent-target")
    elif states == 0:
        raise ValueError("unsearched-target")
    if incoming == 0 and paths != 0:
        raise ValueError("unreachable-path")
    return name, edges, paths


def _window(value: object) -> tuple[str, int, int, int]:
    window = _mapping(value, _WINDOW_KEYS, "window-schema")
    phase = window["phase"]
    if type(phase) is not str or phase not in _PHASES:
        raise ValueError("phase")
    unique = _count(window["unique_functions"], "unique-functions")
    calls = _count(window["calls"], "calls")
    inline = _seconds(window["profiled_inline_seconds_total"])
    if unique == 0 and (calls != 0 or inline != 0):
        raise ValueError("empty-window")
    product = _count(window["product_function_count"], "product-function-count")
    if product > unique:
        raise ValueError("product-function-count")
    rows = 0
    for key, metric, count in (
        ("top_self", "self_seconds", unique),
        ("top_cumulative", "cumulative_seconds", unique),
        ("product_top_self", "self_seconds", product),
        ("product_top_cumulative", "cumulative_seconds", product),
    ):
        rows += _costs(window[key], metric, count, calls, inline)
    edge_count = _count(window["native_direct_edge_count"], "native-edges")
    unresolved = _count(window["native_unresolved_subentries"], "native-unresolved")
    if type(window["native_graph_complete"]) is not bool or window["native_graph_complete"] != (
        unresolved == 0
    ):
        raise ValueError("native-graph")
    targets = window["targets"]
    if type(targets) is not list or len(targets) != len(_TARGETS):
        raise ValueError("target-count")
    names: set[str] = set()
    edges = paths = 0
    for item in targets:
        name, edge_rows, path_rows = _target(item, unique, calls, edge_count)
        if name in names:
            raise ValueError("duplicate-target")
        names.add(name)
        edges += edge_rows
        paths += path_rows
    if names != _TARGETS:
        raise ValueError("targets")
    return phase, rows, edges, paths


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
    for key, limit in _LIMITS.items():
        if _count(frame[key], "limit") != limit:
            raise ValueError("limit")
    observations = frame["observations"]
    if type(observations) is not list or len(observations) != len(_PHASES):
        raise ValueError("windows")
    phases: set[str] = set()
    row_count = edge_count = path_count = 0
    for item in observations:
        phase, rows, edges, paths = _window(item)
        if phase in phases:
            raise ValueError("duplicate-phase")
        phases.add(phase)
        row_count += rows
        edge_count += edges
        path_count += paths
    if phases != _PHASES or row_count > _MAX_ROWS:
        raise ValueError("windows")
    if edge_count > len(_PHASES) * len(_TARGETS) * _EDGE_LIMIT:
        raise ValueError("edge-bound")
    if path_count > len(_PHASES) * len(_TARGETS) * _PATH_LIMIT:
        raise ValueError("path-bound")
    return frame


def validate_attribution_log(raw: str) -> dict[str, object]:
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
