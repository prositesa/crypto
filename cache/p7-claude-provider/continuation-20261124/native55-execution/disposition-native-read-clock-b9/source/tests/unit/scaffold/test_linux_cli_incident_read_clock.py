"""External clock wire and real FD/error mechanics, never native Root acceptance.

The small extracted native functions run only against declared DATA and owned
Linux descriptors. They never enter the real namespace/census/cleanup controller.
"""

from __future__ import annotations

import ast
import errno
import io
import os
import sys
from contextlib import redirect_stdout
from copy import deepcopy
from typing import TYPE_CHECKING, cast

import pytest
from scripts import linux_cli_incident_retire as incident

if TYPE_CHECKING:
    from collections.abc import Callable


def wire(
    *,
    phase: str = "census",
    started: int = 1_700_000_000_123_456_789,
    ended: int = 1_700_000_000_987_654_321,
    count: int = 1,
) -> dict[str, object]:
    return {
        "format": incident.READ_CLOCK_FORMAT,
        "run": incident.RUN,
        "target": incident.TARGET,
        "phase": phase,
        "clock_domain": "NATIVE_OS_CLOCK_REALTIME_NS",
        "reads": [
            {"read_started_utc_ns": started, "read_ended_utc_ns": ended} for _ in range(count)
        ],
    }


def line(body: object) -> str:
    return incident.READ_CLOCK_PREFIX + incident.canonical(body).decode("ascii")


def test_actual_integer_metadata_is_preserved_and_formatted_only_from_supplied_values() -> None:
    body = wire()
    result = incident.parse_read_clock("unrelated public progress\n" + line(body), "census")
    reads = cast("list[dict[str, object]]", result["reads"])
    assert reads[0] == {
        "read_started_utc_ns": 1_700_000_000_123_456_789,
        "read_ended_utc_ns": 1_700_000_000_987_654_321,
        "read_started_utc": "2023-11-14T22:13:20.123456+00:00",
        "read_ended_utc": "2023-11-14T22:13:20.987654+00:00",
    }
    assert result["clock_scope"] == incident.READ_CLOCK_SCOPE


@pytest.mark.parametrize(("started", "ended"), [(100, -100), (-1, -2), (10**100, -(10**100))])
def test_wall_clock_movement_and_unformattable_dates_never_become_authority(
    started: int, ended: int
) -> None:
    result = incident.parse_read_clock(line(wire(started=started, ended=ended)), "census")
    row = cast("list[dict[str, object]]", result["reads"])[0]
    assert (row["read_started_utc_ns"], row["read_ended_utc_ns"]) == (started, ended)
    if abs(started) == 10**100:
        assert row["read_started_utc"] is row["read_ended_utc"] is None


@pytest.mark.parametrize(
    "change",
    [
        "missing",
        "duplicate_marker",
        "duplicate_key",
        "pretty",
        "unknown",
        "bool",
        "float",
        "string",
        "too_many",
        "wrong_phase",
        "oversize",
    ],
)
def test_malformed_or_ambiguous_external_wire_is_refused(change: str) -> None:
    body = wire()
    output = line(body)
    if change == "missing":
        output = "unrelated output"
    elif change == "duplicate_marker":
        output += "\n" + output
    elif change == "duplicate_key":
        output = output[:-1] + ',"phase":"census"}'
    elif change == "pretty":
        output = incident.READ_CLOCK_PREFIX + " " + incident.canonical(body).decode()
    elif change == "unknown":
        output = line({**body, "approved": True})
    elif change in {"bool", "float", "string"}:
        value: object = {"bool": True, "float": 1.0, "string": "1"}[change]
        body["reads"] = [{"read_started_utc_ns": value, "read_ended_utc_ns": 2}]
        output = line(body)
    elif change == "too_many":
        output = line(wire(count=2))
    elif change == "wrong_phase":
        output = line(wire(phase="retire"))
    else:
        output = incident.READ_CLOCK_PREFIX + "0" * (incident.READ_CLOCK_LIMIT + 1)
    with pytest.raises(ValueError, match="READ_CLOCK"):
        incident.parse_read_clock(output, "census")


def test_failed_native_read_can_report_no_or_partial_intervals_without_replacing_refusal() -> None:
    assert incident.parse_read_clock(line(wire(count=0)), "census", complete=False)["reads"] == []
    assert (
        len(
            cast(
                "list[object]",
                incident.parse_read_clock(
                    line(wire(phase="retire", count=1)), "retire", complete=False
                )["reads"],
            )
        )
        == 1
    )
    with pytest.raises(ValueError, match="READ_CLOCK"):
        incident.parse_read_clock(line(wire(count=0)), "census")


def compile_native_mechanics(name: str, namespace: dict[str, object]) -> Callable[[], object]:
    tree = ast.parse(incident._NATIVE)
    if name == "capture":
        node = next(
            node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == name
        )
    else:
        original = next(node for node in tree.body if isinstance(node, ast.Try))
        node = cast("ast.FunctionDef", ast.parse("def finish():\n    pass\n").body[0])
        node.body = deepcopy(original.finalbody)
    module = ast.fix_missing_locations(ast.Module(body=[node], type_ignores=[]))
    exec(compile(module, "<declared-native-error-mechanics>", "exec"), namespace)  # noqa: S102 -- Only the two reviewed function bodies; DATA/owned FDs, no native root facts or authority.
    return cast("Callable[[], object]", namespace[node.name])


class EndClockFailure:
    def __init__(self) -> None:
        self.calls = 0

    def time_ns(self) -> int:
        self.calls += 1
        if self.calls > 1:
            raise OSError("declared metadata clock failure")
        return 1


def test_end_clock_failure_preserves_the_actual_fact_exception() -> None:
    primary = RuntimeError("declared fact failure")

    def failed_facts() -> object:
        raise primary

    capture = compile_native_mechanics(
        "capture", {"time": EndClockFailure(), "capture_facts": failed_facts, "read_clock": []}
    )
    with pytest.raises(RuntimeError, match="declared fact failure") as caught:
        capture()
    assert caught.value is primary
    assert "CLI_INCIDENT_READ_CLOCK_CAPTURE_UNCONFIRMED" in primary.__notes__


def finish_with(descriptor: int) -> Callable[[], object]:
    return compile_native_mechanics(
        "finish",
        {
            "sys": sys,
            "os": os,
            "changed": False,
            "scope": None,
            "owned": [descriptor],
            "read_clock": [],
            "RUN": incident.RUN,
            "phase": "census",
            "canonical": incident.canonical,
        },
    )


def test_clock_output_failure_cannot_skip_a_real_descriptor_retirement() -> None:
    descriptor = os.memfd_create("owned-clock-control", os.MFD_CLOEXEC)
    finish = finish_with(descriptor)
    stream = io.StringIO()
    stream.close()
    with redirect_stdout(stream), pytest.raises(ValueError, match="closed file"):
        finish()
    with pytest.raises(OSError, match=r"\[Errno 9\]") as caught:
        os.fstat(descriptor)
    assert caught.value.errno == errno.EBADF


def test_clock_output_failure_cannot_mask_a_real_cleanup_error() -> None:
    descriptor = os.memfd_create("retired-clock-control", os.MFD_CLOEXEC)
    os.close(descriptor)
    finish = finish_with(descriptor)
    stream = io.StringIO()
    stream.close()
    with (
        redirect_stdout(stream),
        pytest.raises(RuntimeError, match="CLI_INCIDENT_FD_RETIREMENT_UNCONFIRMED") as caught,
    ):
        finish()
    assert isinstance(caught.value.__cause__, OSError)
    assert caught.value.__cause__.errno == errno.EBADF


def test_clock_output_failure_preserves_a_pending_native_exception_after_real_cleanup() -> None:
    descriptor = os.memfd_create("pending-native-control", os.MFD_CLOEXEC)
    finish = finish_with(descriptor)
    stream = io.StringIO()
    stream.close()
    primary = RuntimeError("declared native failure")

    def pending() -> None:
        try:
            raise primary
        except RuntimeError:
            with redirect_stdout(stream):
                finish()
            raise

    with pytest.raises(RuntimeError, match="declared native failure") as caught:
        pending()
    assert caught.value is primary
    assert "CLI_INCIDENT_READ_CLOCK_OUTPUT_UNCONFIRMED" in primary.__notes__
    with pytest.raises(OSError, match=r"\[Errno 9\]"):
        os.fstat(descriptor)
