"""Closed B6 courier controls; synthetic receipt DATA is never native execution proof."""

from __future__ import annotations

import copy
import errno
import os
import socket
import stat
import sys
from typing import Any, cast

import pytest
from scripts import linux_gate as gate
from scripts import linux_si9_root_control as control

CASE = "brain-b6-composed"
RUN = "B6--role-" + "a" * 32
CAPS = dict.fromkeys(("CapInh", "CapPrm", "CapEff", "CapBnd", "CapAmb"), 0)


def test_partial_worker_pipe_acquisition_retires_the_first_owned_pair(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A genuine second pipe failure happens before any Root role or fork."""
    from tests.unit.deploy import test_brain_spawn_helper as spawn_fixture  # noqa: PLC0415 -- The exact original consumer, no native entry.

    pipe2 = os.pipe2
    owned: list[tuple[int, tuple[int, int]]] = []

    def fail_second_pipe(flags: int) -> tuple[int, int]:
        if owned:
            raise OSError(errno.EMFILE, "second worker pipe unavailable")
        pair = pipe2(flags)
        for descriptor in pair:
            meta = os.fstat(descriptor)
            owned.append((descriptor, (meta.st_dev, meta.st_ino)))
        return pair

    def refuse_fork() -> int:
        raise AssertionError("failed pipe acquisition must not fork")

    monkeypatch.setitem(sys.modules, "_governed_installed_role_control", control)
    monkeypatch.setattr(os, "pipe2", fail_second_pipe)
    monkeypatch.setattr(os, "fork", refuse_fork)
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as listener:
        try:
            with pytest.raises(OSError, match="second worker pipe unavailable") as failure:
                # No call/profile field is reached on this external constructor fault.
                spawn_fixture._b6_start_worker("runner", cast("Any", None), listener, -1)
            assert failure.value.errno == errno.EMFILE
            assert len(owned) == 2
            for descriptor, identity in owned:
                try:
                    meta = os.fstat(descriptor)
                except OSError as error:
                    if error.errno != errno.EBADF:
                        raise
                else:
                    assert (meta.st_dev, meta.st_ino) != identity
        finally:
            # The failing pre-fix control must not leak; preserve any reused FD.
            for descriptor, identity in owned:
                try:
                    meta = os.fstat(descriptor)
                except OSError as error:
                    if error.errno != errno.EBADF:
                        raise
                else:
                    if (meta.st_dev, meta.st_ino) == identity:
                        os.close(descriptor)


def test_composed_selector_is_closed_to_phase7_b_without_arguments() -> None:
    job = gate.RouterJob("pytest", "B", (), CASE, "test2")
    assert job.step == "root-control-brain-b6-composed"
    for mode, leg, selectors, case, target in (
        ("pytest", "A", (), CASE, "test2"),
        ("legs", "", (), CASE, "test2"),
        ("pytest", "B", ("tests/unit",), CASE, "test2"),
        ("pytest", "B", (), CASE, "test"),
        ("pytest", "B", (), CASE, "test3"),
        ("pytest", "B", (), CASE + "-shell", "test2"),
    ):
        with pytest.raises(gate.UsageError):
            gate.RouterJob(mode, leg, selectors, case, target)


def test_composed_case_has_the_same_packed_and_loaded_declaration() -> None:
    from pathlib import Path  # noqa: PLC0415 -- Fixed source DATA read only.

    loaded = gate._precondition_table(control.ROLE_PRECONDITIONS)
    packed = gate._precondition_declaration(Path(control.__file__).read_bytes())
    assert loaded == packed
    assert loaded[CASE] == {
        "caps_drop": frozenset({"PRESENT"}),
        "caps_required": frozenset({"PRESENT"}),
        "container": frozenset({"TRADER_TEST"}),
        "credentials": frozenset({"ROOT"}),
        "prefix_parents": frozenset({"ROOT_SAFE"}),
    }


def test_missing_original_composition_input_refuses_before_artifacts() -> None:
    source = set(gate._BRAIN_COMPOSED_REQUIRED_SOURCE)
    gate._brain_composed_source_closure(source)
    source.remove("src/trader_safebox/attestd/helper_client.py")
    with pytest.raises(gate.InfraError, match="source closure unavailable"):
        gate._brain_composed_source_closure(source)


def _worker(role: str, uid: int, pid: int) -> dict[str, Any]:
    return {
        "role": role,
        "pid": pid,
        "start_ticks": pid + 50,
        "uid": [uid] * 4,
        "gid": [uid] * 4,
        "groups": [1110],
        "caps": dict(CAPS),
        "no_new_privs": True,
        "wait_status": 0,
    }


def _grammar_data() -> tuple[dict[str, Any], dict[str, Any]]:
    """Only the external receipt grammar; no measured state or native process is supplied."""
    inputs = {
        "head": "1" * 40,
        "source_sha256": "2" * 64,
        "source_files": 900,
        "root_control_source": {"linux_gate.py": "3" * 64, "linux_si9_root_control.py": "4" * 64},
    }
    cases = []
    for index, scenario in enumerate(("S01", "S09")):
        pid = 700 + index * 10
        cases.append(
            {
                "scenario": scenario,
                "runner": {
                    "outcome": "OK" if index == 0 else "ABSTAIN",
                    "reason": None if index == 0 else "PROV.LOCKDOWN_VIOLATION",
                    "detail_code": None if index == 0 else "init_tool:Bash",
                },
                "observation": {
                    "pid": pid,
                    "pgid": pid,
                    "sid": pid,
                    "fds": [0, 1, 2],
                    "cwd_empty": True,
                    "argv": ["--tools", "", "--disallowedTools", "mcp__*"],
                    "env_names": list(gate._BRAIN_COMPOSED_ENV_NAMES),
                    "stdin_sha256": "5" * 64,
                },
                "workers": [
                    _worker("attestd", 1120, pid + 1),
                    _worker("runner", 1131, pid + 2),
                ],
            }
        )
    before = {"dev": 1, "ino": 2, "uid": 0, "gid": 0, "mode": stat.S_IFDIR | 0o755, "ctime_ns": 3}
    window = {
        "before": {
            "stat": before,
            "disposition": "ROOT_SAFE",
            "xattr_names": [],
            "entry_count": 0,
            "entry_metadata_sha256": "6" * 64,
            "reader_witness": None,
        },
        "after": dict(before),
        "ownership_window_applied": False,
        "entries_preserved": True,
        "restored": True,
        "ctime_changed": False,
    }
    report = {
        "format": "linux-gate.root-control.brain-b6-composed.v1",
        "case": CASE,
        "root_uid": [0, 0, 0],
        "root_gid": [0, 0, 0],
        "root_pid": 650,
        "machine": "aarch64",
        "python_version": "3.14.8",
        "source_head": inputs["head"],
        "source_sha256": inputs["source_sha256"],
        "source_files": inputs["source_files"],
        "source_before_after_held": True,
        "scenarios": ["S01", "S09"],
        "cases": cases,
        "data_window": window,
        "fake_cli_only": True,
        "vendor_executed": False,
        "attestation_submissions": 0,
        "cleanup": "COMPLETE",
        "removed_prefixes": ["/home/ai", "/data/bin", "/run/brain"],
        "phase_accepted": False,
    }
    return {
        "complete": True,
        "machine": "aarch64",
        "root_control": report,
        "root_control_source": inputs["root_control_source"],
        "steps": {
            name: {
                "exit": 0,
                **({"files": inputs["source_files"]} if name != "root-control" else {}),
            }
            for name in ("snapshot", "root-control", "snapshot-after")
        },
    }, inputs


def test_receipt_grammar_accepts_only_the_two_bounded_original_cases() -> None:
    result, inputs = _grammar_data()
    assert gate.brain_composed_native_findings(result, inputs, RUN) == []
    # A component-dispatch unit report can never stand in for the full native receipt.
    assert gate.brain_composed_native_findings(
        {"complete": True, "root_control": {"unit_dispatch_only": True}}, inputs, RUN
    )


@pytest.mark.parametrize(
    ("path", "changed"),
    [
        (("cases", 1, "runner", "outcome"), "OK"),
        (("cases", 0, "observation", "argv", 1), "Bash"),
        (("cases", 0, "observation", "fds"), [0, 1, 2, 3]),
        (("cases", 0, "observation", "env_names"), ["ANTHROPIC_API_KEY"]),
        (("cases", 0, "workers", 0, "caps", "CapEff"), 1),
        (("cases", 0, "workers", 1, "uid"), [0] * 4),
        (("cases", 0, "workers", 0, "wait_status"), None),
        (("cases", 1, "workers"), [_worker("attestd", 1120, 701), _worker("runner", 1131, 702)]),
        (("data_window", "restored"), False),
        (("cleanup",), "FAILED"),
        (("attestation_submissions",), 1),
        (("phase_accepted",), True),
        (("cases",), []),
        (("source_head",), "f" * 40),
    ],
    ids=[
        "wrong-result",
        "enabled-tool",
        "extra-fd",
        "foreign-env",
        "worker-caps",
        "worker-uid",
        "unreaped-worker",
        "reused-process",
        "window-unrestored",
        "cleanup-failed",
        "attestation-ack",
        "phase-claim",
        "missing-case",
        "source-unbound",
    ],
)
def test_changed_process_result_or_cleanup_fact_cannot_qualify(
    path: tuple[str | int, ...], changed: object
) -> None:
    original, inputs = _grammar_data()
    result = copy.deepcopy(original)
    report = result["root_control"]
    owner = report
    for part in path[:-1]:
        owner = owner[part]
    owner[path[-1]] = copy.deepcopy(changed)
    assert gate.brain_composed_native_findings(result, inputs, RUN)
