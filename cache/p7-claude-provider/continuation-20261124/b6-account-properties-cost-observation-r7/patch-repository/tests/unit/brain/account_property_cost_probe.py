"""NEVER MERGE: bounded function-cost observation of the original B6 properties.

Load only through an authorized original pytest diagnostic with ``-p``. This
module does not import product code, alter a property or change Hypothesis.
It emits aggregate function statistics; no arguments, locals or raw profile file.
"""

import cProfile
import json
from collections.abc import Generator
from dataclasses import asdict, dataclass
from pathlib import PurePath

import pytest
from _pytest.terminal import TerminalReporter

ROW_LIMIT = 12
NAME_LIMIT = 96
FILE_LIMIT = 48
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
class Observation:
    phase: str
    unique_functions: int
    calls: int
    profiled_inline_seconds_total: float
    top_self: tuple[FunctionCost, ...]
    top_cumulative: tuple[FunctionCost, ...]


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


def _finish(phase: str, profile: cProfile.Profile | None) -> None:
    if profile is None:
        return
    try:
        profile.disable()
        rows = []
        for entry in profile.getstats():
            location = entry.code
            if isinstance(location, str):
                file, line, function = "<builtin>", 0, location
            else:
                file = PurePath(location.co_filename).name
                line, function = location.co_firstlineno, location.co_name
            rows.append(
                FunctionCost(
                    file[:FILE_LIMIT],
                    function[:NAME_LIMIT],
                    line,
                    entry.callcount - entry.reccallcount,
                    entry.callcount,
                    entry.inlinetime,
                    entry.totaltime,
                )
            )
        _observations.append(
            Observation(
                phase,
                len(rows),
                sum(row.total_calls for row in rows),
                sum(row.self_seconds for row in rows),
                tuple(sorted(rows, key=lambda row: row.self_seconds, reverse=True)[:ROW_LIMIT]),
                tuple(
                    sorted(rows, key=lambda row: row.cumulative_seconds, reverse=True)[:ROW_LIMIT]
                ),
            )
        )
    except Exception as error:  # noqa: BLE001 -- Never replace a property exception with a statistics error.
        _errors.append({"phase": phase, "observer_error_type": type(error).__name__})
    finally:
        try:
            profile.clear()
        except Exception as error:  # noqa: BLE001 -- The metadata marks this observation unusable; no false complete result.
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
                "format": "p7.account-property-cost-observation.v1",
                "observer_complete": complete,
                "errors": _errors,
                "profile_override": False,
                "clock": "cProfile default elapsed timer; current thread only, includes blocking",
                "window": "collection; selected whole setup/call/teardown protocol",
                "excluded": "startup before sessionstart; other threads/processes",
                "cumulative_is_inclusive_not_additive": True,
                "profiling_overhead": "NOT_ISOLATED; no speed credit from profiled wall time",
                "row_limit_per_sort_per_window": ROW_LIMIT,
                "observations": [asdict(row) for row in _observations],
            },
            sort_keys=True,
        )
    )
