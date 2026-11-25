"""NEVER MERGE: bounded function-cost observation of the original B6 properties.

Load only through an authorized original pytest diagnostic with ``-p``. This
module does not import product code, alter a property or change Hypothesis.
It emits aggregate function statistics; no arguments, locals or raw profile file.
"""

import cProfile
import json
from collections import deque
from collections.abc import Generator
from dataclasses import asdict, dataclass
from pathlib import PurePath
from types import CodeType

import pytest
from _pytest.terminal import TerminalReporter

ROW_LIMIT = 12
NAME_LIMIT = 96
FILE_LIMIT = 48
PRODUCT_PREFIX = "/work/src/"
EDGE_LIMIT = 8
ANCESTOR_LIMIT = 4
ANCESTOR_DEPTH = 8
ANCESTOR_STATES = 256
ANCESTOR_PARENTS = 16
TARGET_NAMES = (
    "posix-fsync",
    "inspect-getattr-static",
    "inspect-shadowed-dict",
    "inspect-check-class",
    "typing-instancecheck",
    "builtin-isinstance",
)
SUBJECT_FILE = "tests/unit/brain/test_account_properties.py"
HUMAN_PROPERTY = "test_only_human_commands_authorize_immediate_or_deferred_account_changes"
RUNNER_PROPERTY = "test_runner_never_selects_another_account_from_results_or_requested_accounts"
SUBJECTS = {
    f"{SUBJECT_FILE}::{HUMAN_PROPERTY}": "account-sequence",
    f"{SUBJECT_FILE}::{RUNNER_PROPERTY}": "runner-sequence",
}


@dataclass(frozen=True)
class FunctionCost:
    file: str
    function: str
    line: int
    primitive_calls: int
    total_calls: int
    self_seconds: float
    cumulative_seconds: float


@dataclass(frozen=True)
class FunctionLabel:
    file: str
    function: str
    line: int


@dataclass(frozen=True)
class DirectEdge:
    caller: FunctionLabel
    callee: FunctionLabel
    primitive_calls: int
    total_calls: int
    self_seconds: float
    cumulative_seconds: float


@dataclass(frozen=True)
class ReachabilityPath:
    kind: str
    nodes: tuple[FunctionLabel, ...]


@dataclass(frozen=True)
class TargetObservation:
    target: str
    observed_functions: int
    incoming_edge_count: int
    direct_edges: tuple[DirectEdge, ...]
    direct_edges_truncated: bool
    reachability_paths: tuple[ReachabilityPath, ...]
    search_states_examined: int
    search_truncated: bool


@dataclass(frozen=True)
class Observation:
    phase: str
    unique_functions: int
    calls: int
    profiled_inline_seconds_total: float
    top_self: tuple[FunctionCost, ...]
    top_cumulative: tuple[FunctionCost, ...]
    product_function_count: int
    product_top_self: tuple[FunctionCost, ...]
    product_top_cumulative: tuple[FunctionCost, ...]
    native_direct_edge_count: int
    native_unresolved_subentries: int
    native_graph_complete: bool
    targets: tuple[TargetObservation, ...]


@dataclass(frozen=True)
class _NativeEdge:
    caller: int
    callee: int
    measured: DirectEdge


_observations: list[Observation] = []
_errors: list[dict[str, str]] = []
_collection: cProfile.Profile | None = None


def _begin(phase: str) -> cProfile.Profile | None:
    profile: cProfile.Profile | None = None
    try:
        profile = cProfile.Profile()
        profile.enable()
    except Exception as error:  # noqa: BLE001 -- Observer-only failure is explicit metadata; original test still runs.
        _errors.append({"phase": phase, "observer_error_type": type(error).__name__})
        if profile is not None:
            _finish(phase + "-start-error", profile)
        return None
    return profile


def _label(code: CodeType | str) -> FunctionLabel:
    if isinstance(code, str):
        return FunctionLabel("<builtin>", code[:NAME_LIMIT], 0)
    return FunctionLabel(
        PurePath(code.co_filename).name[:FILE_LIMIT], code.co_name[:NAME_LIMIT], code.co_firstlineno
    )


def _target(label: FunctionLabel) -> str | None:
    if label.file == "<builtin>":
        return {
            "<built-in method posix.fsync>": "posix-fsync",
            "<built-in method builtins.isinstance>": "builtin-isinstance",
        }.get(label.function)
    if label.file == "inspect.py":
        return {
            "getattr_static": "inspect-getattr-static",
            "_shadowed_dict": "inspect-shadowed-dict",
            "_check_class": "inspect-check-class",
        }.get(label.function)
    if (
        label.file in {"typing.py", "typing_extensions.py"}
        and label.function == "__instancecheck__"
    ):
        return "typing-instancecheck"
    return None


def _ancestors(
    targets: list[int],
    labels: dict[int, FunctionLabel],
    product: set[int],
    incoming: dict[int, list[_NativeEdge]],
) -> tuple[tuple[ReachabilityPath, ...], int, bool]:
    # Every adjacency is an actual native subentry. Paths express reachability,
    # never inherited/distributed edge time or a summed cumulative cost.
    queue: deque[tuple[int, ...]] = deque((node,) for node in targets)
    paths: list[ReachabilityPath] = []
    states = 0
    truncated = False
    while queue:
        if states >= ANCESTOR_STATES or len(paths) >= ANCESTOR_LIMIT:
            truncated = True
            break
        path = queue.popleft()
        states += 1
        node = path[-1]
        if node in product and len(path) > 1:
            paths.append(
                ReachabilityPath(
                    "observed-edge reachability only",
                    tuple(labels[step] for step in reversed(path)),
                )
            )
            continue
        parents = [edge for edge in incoming.get(node, ()) if edge.caller not in path]
        if len(path) - 1 >= ANCESTOR_DEPTH:
            truncated = truncated or bool(parents)
            continue
        if len(parents) > ANCESTOR_PARENTS:
            truncated = True
        for edge in parents[:ANCESTOR_PARENTS]:
            queue.append((*path, edge.caller))
    return tuple(paths), states, truncated


def _target_observation(
    name: str,
    labels: dict[int, FunctionLabel],
    product: set[int],
    incoming: dict[int, list[_NativeEdge]],
) -> TargetObservation:
    nodes = [node for node, label in labels.items() if _target(label) == name]
    direct = [edge for node in nodes for edge in incoming.get(node, ())]
    direct.sort(key=lambda edge: edge.measured.cumulative_seconds, reverse=True)
    paths, states, truncated = _ancestors(nodes, labels, product, incoming)
    return TargetObservation(
        name,
        len(nodes),
        len(direct),
        tuple(edge.measured for edge in direct[:EDGE_LIMIT]),
        len(direct) > EDGE_LIMIT,
        paths,
        states,
        truncated,
    )


def _snapshot(phase: str, profile: cProfile.Profile) -> Observation:
    entries = profile.getstats()
    labels: dict[int, FunctionLabel] = {}
    costs: dict[int, FunctionCost] = {}
    product: set[int] = set()
    for entry in entries:
        # Same per-getstats reference association used by stdlib cProfile's
        # snapshot_stats. Native IDs are not emitted or used as authority.
        key = id(entry.code)
        label = _label(entry.code)
        labels[key] = label
        costs[key] = FunctionCost(
            label.file,
            label.function,
            label.line,
            entry.callcount - entry.reccallcount,
            entry.callcount,
            entry.inlinetime,
            entry.totaltime,
        )
        if not isinstance(entry.code, str) and entry.code.co_filename.startswith(PRODUCT_PREFIX):
            product.add(key)
    incoming: dict[int, list[_NativeEdge]] = {}
    unresolved = 0
    edge_count = 0
    for entry in entries:
        caller = id(entry.code)
        for child in entry.calls or ():
            callee = id(child.code)
            if callee not in labels:
                unresolved += 1
                continue
            measured = DirectEdge(
                labels[caller],
                labels[callee],
                child.callcount - child.reccallcount,
                child.callcount,
                child.inlinetime,
                child.totaltime,
            )
            incoming.setdefault(callee, []).append(_NativeEdge(caller, callee, measured))
            edge_count += 1
    for edges in incoming.values():
        edges.sort(key=lambda edge: edge.measured.cumulative_seconds, reverse=True)
    rows = list(costs.values())
    product_rows = [costs[node] for node in product]
    return Observation(
        phase,
        len(rows),
        sum(row.total_calls for row in rows),
        sum(row.self_seconds for row in rows),
        tuple(sorted(rows, key=lambda row: row.self_seconds, reverse=True)[:ROW_LIMIT]),
        tuple(sorted(rows, key=lambda row: row.cumulative_seconds, reverse=True)[:ROW_LIMIT]),
        len(product_rows),
        tuple(sorted(product_rows, key=lambda row: row.self_seconds, reverse=True)[:ROW_LIMIT]),
        tuple(
            sorted(product_rows, key=lambda row: row.cumulative_seconds, reverse=True)[:ROW_LIMIT]
        ),
        edge_count,
        unresolved,
        unresolved == 0,
        tuple(_target_observation(name, labels, product, incoming) for name in TARGET_NAMES),
    )


def _finish(phase: str, profile: cProfile.Profile | None) -> None:
    if profile is None:
        return
    try:
        profile.disable()
        _observations.append(_snapshot(phase, profile))
    except Exception as error:  # noqa: BLE001 -- Observation errors never replace property exceptions.
        _errors.append({"phase": phase, "observer_error_type": type(error).__name__})
    finally:
        try:
            profile.clear()
        except Exception as error:  # noqa: BLE001 -- Unusable observation is explicit; preserve original result.
            _errors.append({"phase": phase, "observer_error_type": type(error).__name__})


@pytest.hookimpl(tryfirst=True)
def pytest_sessionstart() -> None:
    global _collection  # noqa: PLW0603 -- One bounded pytest session owns this diagnostic profiler.
    _collection = _begin("collection")


@pytest.hookimpl(trylast=True)
def pytest_collection_finish() -> None:
    global _collection
    profile, _collection = _collection, None
    _finish("collection", profile)


@pytest.hookimpl(wrapper=True, tryfirst=True)
def pytest_runtest_protocol(item: pytest.Item) -> Generator[None, object, object]:
    phase = SUBJECTS.get(item.nodeid)
    if phase is None:
        return (yield)
    profile = _begin(phase)
    try:
        return (yield)
    finally:
        _finish(phase, profile)


def pytest_sessionfinish() -> None:
    global _collection
    if _collection is not None:
        profile, _collection = _collection, None
        _finish("collection-incomplete", profile)


def pytest_terminal_summary(terminalreporter: TerminalReporter) -> None:
    phases = [row.phase for row in _observations]
    complete = (
        sorted(phases) == ["account-sequence", "collection", "runner-sequence"] and not _errors
    )
    terminalreporter.write_sep("=", "ACCOUNT PROPERTY COST OBSERVATION — NEVER MERGE")
    terminalreporter.write_line(
        json.dumps(
            {
                "format": "p7.account-property-cost-attribution.v1",
                "observer_complete": complete,
                "errors": _errors,
                "profile_override": False,
                "clock": "cProfile default elapsed timer; current thread only, includes blocking",
                "window": "collection; selected whole setup/call/teardown protocol",
                "excluded": "startup before sessionstart; other threads/processes",
                "cumulative_is_inclusive_not_additive": True,
                "profiling_overhead": "NOT_ISOLATED; no speed credit from profiled wall time",
                "row_limit_per_sort_per_window": ROW_LIMIT,
                "product_scope": (
                    "native cProfile code location under /work/src; "
                    "labels basename/function/line only"
                ),
                "direct_edge_times": (
                    "native cProfile subentry measurements; cumulative inclusive and nonadditive"
                ),
                "ancestor_paths": (
                    "nearest product-src predecessor paths; reachability only, no timing allocation"
                ),
                "product_row_limit_per_sort_per_window": ROW_LIMIT,
                "direct_edge_limit_per_target_per_window": EDGE_LIMIT,
                "ancestor_path_limit_per_target_per_window": ANCESTOR_LIMIT,
                "ancestor_depth_limit": ANCESTOR_DEPTH,
                "ancestor_state_limit_per_target_per_window": ANCESTOR_STATES,
                "ancestor_parent_limit_per_state": ANCESTOR_PARENTS,
                "observations": [asdict(row) for row in _observations],
            },
            sort_keys=True,
        )
    )
