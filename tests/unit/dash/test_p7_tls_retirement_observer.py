"""NEVERMERGE isolated observer for the first P7 TLS child-retirement failure."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import TYPE_CHECKING

from tests.unit.dash import test_inherited_tls_process_lifetime as lifetime
from tests.unit.dash import test_server_inherited_tls as subject

if TYPE_CHECKING:
    import subprocess

    import pytest


_FIXED_REASONS = frozenset(
    {
        "TLS child anchor consumed before retirement",
        "TLS child group anchor changed",
        "TLS child group retirement expired",
        "TLS child reap expired",
        "TLS child session ownership unconfirmed",
        "helper group proc directory changed",
        "helper group proc file changed",
        "helper group proc identity unavailable",
        "helper group proc read changed",
        "helper group process identity refused",
        "helper group process record incomplete",
        "helper group process record refused",
        "helper group requires native procfs",
    }
)
_CLEANUP_NOTE = "TLS child cleanup: "
_DEBT_NOTE = "TLS child/resource custody retained; further helper launches refused"
_TRACE_LIMIT = 12
_PROC_LIMIT = 4096


def _failure_data(failure: BaseException) -> dict[str, object]:
    trace: list[tuple[str, int]] = []
    current = failure.__traceback__
    while current is not None and len(trace) < _TRACE_LIMIT:
        trace.append((current.tb_frame.f_code.co_name, current.tb_lineno))
        current = current.tb_next
    argument: object = failure.args[0] if failure.args else None
    notes = [
        note
        for note in getattr(failure, "__notes__", [])
        if note == _DEBT_NOTE
        or (note.startswith(_CLEANUP_NOTE) and note[len(_CLEANUP_NOTE) :].isidentifier())
    ]
    return {
        "type": type(failure).__name__,
        "errno": failure.errno if isinstance(failure, OSError) else None,
        "fixed_reason": argument if type(argument) is str and argument in _FIXED_REASONS else None,
        "trace": trace,
        "notes": notes,
    }


def _leader_state(process: subprocess.Popen[bytes]) -> dict[str, object]:
    if process.returncode is not None:
        return {"proc": "reaped"}
    pid = process.pid
    try:
        with Path(f"/proc/{pid}/stat").open("rb") as stream:
            raw = stream.read(_PROC_LIMIT)
        prefix, tail = raw.rsplit(b") ", 1)
        state, parent, group, session, *_remaining = tail.split()
        if not prefix.startswith(str(pid).encode("ascii") + b" (") or len(state) != 1:
            return {"proc": "identity_unavailable"}
        return {
            "proc": "observed",
            "state": state.decode("ascii"),
            "ppid": int(parent),
            "pgid": int(group),
            "sid": int(session),
            "start_ticks": int(tail.split()[19]),
        }
    except FileNotFoundError:
        return {"proc": "absent"}
    except OSError as failure:
        return {"proc": "unavailable", "errno": failure.errno}
    except (ValueError, IndexError):
        return {"proc": "malformed"}


def _debt_kind(owner: object, process: subprocess.Popen[bytes]) -> str:
    if owner is process:
        return "leader"
    if owner is process.stdout:
        return "stdout"
    if owner is process.stderr:
        return "stderr"
    return "other"


def test_observe_original_tls_stdout_holding_descendant_retirement(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    original_capture = subject._capture
    original_retire = subject._retire_process
    outcomes: list[tuple[subprocess.Popen[bytes], list[BaseException]]] = []
    primaries: list[BaseException] = []

    def observe(process: subprocess.Popen[bytes]) -> list[BaseException]:
        failures = original_retire(process)
        outcomes.append((process, failures))
        return failures

    def compile_then_capture(
        arguments: list[str], *, pass_fds: tuple[int, ...], timeout_s: float = subject.WAIT_S
    ) -> subprocess.CompletedProcess[bytes]:
        compile(arguments[arguments.index("-c") + 1], "<original-tls-lifetime-child>", "exec")
        try:
            return original_capture(arguments, pass_fds=pass_fds, timeout_s=timeout_s)
        except BaseException as failure:
            primaries.append(failure)
            raise

    try:
        with monkeypatch.context() as witness:
            witness.setattr(subject, "_retire_process", observe)
            witness.setattr(subject, "_capture", compile_then_capture)
            lifetime.test_timeout_retires_stdout_holding_descendant_before_external_release()
    finally:
        # The original assertion chooses the result; metadata errors stay visible as notes.
        primary = sys.exception()
        try:
            report: dict[str, object] = {
                "retirement_calls": len(outcomes),
                "capture": [_failure_data(failure) for failure in primaries[:1]],
            }
            if outcomes:
                process, failures = outcomes[0]
                report["retirement"] = {
                    "pid": process.pid,
                    "returncode": process.returncode,
                    "failures": [_failure_data(failure) for failure in failures[:3]],
                    "debt": [
                        _debt_kind(owner, process) for owner in subject._PROCESS_CLEANUP_DEBT[:3]
                    ],
                    "leader": _leader_state(process),
                }
            print("P7_TLS_RETIREMENT_OBSERVER " + json.dumps(report, sort_keys=True))  # noqa: T201
        except BaseException as failure:
            if primary is None:
                raise
            primary.add_note("TLS retirement observer metadata failure: " + type(failure).__name__)
