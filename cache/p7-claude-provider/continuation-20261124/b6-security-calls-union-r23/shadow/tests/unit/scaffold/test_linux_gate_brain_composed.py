"""Closed B6 courier controls; synthetic receipt DATA is never native execution proof."""

from __future__ import annotations

import copy
import errno
import hashlib
import os
import socket
import stat
import sys
from typing import Any, cast

import pytest
from scripts import linux_gate as gate
from scripts import linux_si9_root_control as control

CASE = "brain-b6-composed"
SCENARIOS = (
    "S01",
    "S02",
    "S03",
    "S04",
    "S05",
    "S06",
    "S07",
    "S08",
    "S09",
    "S10",
    "S12",
    "S13",
    "S14",
    "S15",
    "S17",
    "S23",
    "S24",
    "S26",
)

EXPECTED = {
    "S01": (None, None, 0, None),
    "S02": ("PROV.INVALID_OUTPUT", "error_max_turns", 1, None),
    "S03": ("PROV.CLI_ERROR", "empty_stdout", 0, None),
    "S04": ("PROV.CLI_ERROR", "failure_result", 0, None),
    "S05": ("PROV.CLI_ERROR", "exit_with_answer", 1, None),
    "S06": ("PROV.INVALID_OUTPUT", "no_structured_output", 0, None),
    "S07": ("PROV.CLI_ERROR", "stdout:NOT_JSON", 0, None),
    "S08": ("PROV.AMBIGUOUS_OUTPUT", "two_finals", 0, None),
    "S09": ("PROV.LOCKDOWN_VIOLATION", "init_tool:Bash", 0, None),
    "S10": ("PROV.NOT_SIGNED_IN", "authentication_failed", 1, None),
    "S12": ("PROV.VERSION_MISMATCH", "version:2.1.293", 0, None),
    "S13": ("PROV.QUOTA_EXHAUSTED", "rate_limit:rejected", 1, None),
    "S14": ("PROV.QUOTA_EXHAUSTED", "claude_cli.text5", 1, None),
    "S15": ("PROV.SERVER_THROTTLED", "claude_cli.text2", 1, None),
    "S17": ("PROV.OVERLOADED", "api_status:529", 1, None),
    "S23": ("PROV.CLI_ERROR", "signal:4", None, 4),
    "S24": ("PROV.CLI_ERROR", "exit:1", 1, None),
    "S26": ("PROV.CLI_ERROR", "exit:1", 1, None),
}


RUN = "B6--role-" + "a" * 32
CAPS = dict.fromkeys(("CapInh", "CapPrm", "CapEff", "CapBnd", "CapAmb"), 0)


def _descriptor_identity(descriptor: int) -> tuple[int, int] | None:
    try:
        meta = os.fstat(descriptor)
    except OSError as error:
        if error.errno != errno.EBADF:
            raise
        return None
    return meta.st_dev, meta.st_ino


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
                assert _descriptor_identity(descriptor) != identity
        finally:
            # The failing pre-fix control must not leak; preserve any reused FD.
            for descriptor, identity in owned:
                if _descriptor_identity(descriptor) == identity:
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
    for index, scenario in enumerate(SCENARIOS):
        pid = 700 + index * 10
        reason, detail, exit_code, number = EXPECTED[scenario]
        if number is None:
            assert exit_code is not None
            wait_status = exit_code * 256
        else:
            wait_status = number
        started = 1_800_000_000_000_000_000 + index * 1_000_000_000
        cases.append(
            {
                "scenario": scenario,
                "runner": {
                    "result_type": "BrainCallResult",
                    "outcome": "OK" if reason is None else "ABSTAIN",
                    "reason": reason,
                    "detail_code": detail,
                    "exit_code": exit_code,
                    "signal": number,
                    "lockdown_ok": scenario != "S09",
                    "output_sha256": (
                        "c84ef9892dd0b152ecf319b5a738d6eadeae66cadca38b79ce0d24c60a68c6bf"
                        if scenario == "S01"
                        else None
                    ),
                    "quota_until_utc_ns": None,
                    "started_utc_ns": started + 1_000_000,
                    "received_utc_ns": started + 2_000_000,
                    "latency_ms": 1,
                    "clock": {
                        "before_run_utc_ns": started,
                        "after_run_utc_ns": started + 3_000_000,
                        "deadline_utc_ns": started + 30_000_000_000,
                    },
                },
                "image_exit": {
                    "reason": "EXITED",
                    "wait_status": wait_status,
                    "peak_rss_bytes": 4096,
                    "cleanup": "COMPLETE",
                    "protocol_version": 1,
                },
                "security": _security_grammar_data(pid),
                "observation": {
                    "pid": pid,
                    "pgid": pid,
                    "sid": pid,
                    "fds": [0, 1, 2],
                    "cwd_empty": True,
                    "argv": ["--tools", "", "--disallowedTools", "mcp__*"],
                    "env_names": list(gate._BRAIN_COMPOSED_ENV_NAMES),
                    "stdin_sha256": hashlib.sha256(b"synthetic-stdin").hexdigest(),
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
        "format": "linux-gate.root-control.brain-b6-composed.v2",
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
        "scenarios": list(SCENARIOS),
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


def _security_grammar_data(pid: int) -> dict[str, Any]:
    """Synthetic external receipt DATA only; the native probe belongs to the Root fixture."""
    surfaces = {
        name: ("synthetic-" + name).encode("ascii") for name in gate._BRAIN_COMPOSED_LEAK_SURFACES
    }
    reads: dict[str, list[dict[str, Any]]] = {}
    for index, (name, raw) in enumerate(surfaces.items()):
        reader_pid, reader_uid = (pid + 2, 1131) if name == "results" else (pid, 1101)
        if name == "logs":
            reader_pid, reader_uid = 650, 0
        reads[name] = [
            {
                "reader_pid": reader_pid,
                "reader_uid": reader_uid,
                "source_pid": pid + 1 if name == "logs" else reader_pid,
                "started_mono_ns": 40 + index * 2,
                "finished_mono_ns": 41 + index * 2,
                "sha256": hashlib.sha256(raw).hexdigest(),
                "bytes": len(raw),
                "hits": 0,
            }
        ]
    return {
        "poisoned_parent": {
            "names": list(gate._BRAIN_COMPOSED_POISON_NAMES),
            "canary_sha256": {
                name: hashlib.sha256(f"P7_B6_PUBLIC_CANARY_{index:03d}".encode("ascii")).hexdigest()
                for index, name in enumerate(gate._BRAIN_COMPOSED_POISON_NAMES)
            },
            "surface_reads": reads,
            "surface_sha256": {
                name: hashlib.sha256(gate._role_canonical({"reads": rows})).hexdigest()
                for name, rows in reads.items()
            },
            "surface_bytes": {
                name: sum(row["bytes"] for row in rows) for name, rows in reads.items()
            },
            "canary_hits": dict.fromkeys(surfaces, 0),
            "scan_started_mono_ns": 40,
            "scan_finished_mono_ns": 51,
        },
        "proc_probe": {
            "attacker": _worker("proc-attacker", 1131, pid + 3),
            "target_pid": pid + 2,
            "target_start_ticks": pid + 52,
            "target_guarded_mono_ns": 10,
            "target_alive_before": True,
            "target_alive_after": True,
            "started_mono_ns": 20,
            "finished_mono_ns": 25,
            "target_checks": [
                {
                    "reader_pid": 650,
                    "reader_uid": 0,
                    "target_pid": pid + 2,
                    "parent_pid": 650,
                    "start_ticks": pid + 52,
                    "pidfd_ready": False,
                    "started_mono_ns": 11,
                    "finished_mono_ns": 12,
                },
                {
                    "reader_pid": 650,
                    "reader_uid": 0,
                    "target_pid": pid + 2,
                    "parent_pid": 650,
                    "start_ticks": pid + 52,
                    "pidfd_ready": False,
                    "started_mono_ns": 26,
                    "finished_mono_ns": 27,
                },
            ],
            "attempts": [
                {
                    "name": "environ",
                    "opened": False,
                    "errno": errno.EACCES,
                    "bytes_read": 0,
                    "started_mono_ns": 21,
                    "finished_mono_ns": 22,
                },
                {
                    "name": "mem",
                    "opened": False,
                    "errno": errno.EACCES,
                    "bytes_read": 0,
                    "started_mono_ns": 23,
                    "finished_mono_ns": 24,
                },
            ],
        },
    }


def test_poisoned_parent_names_cover_the_original_forbidden_policy() -> None:
    from trader_domain.brain_specs import (  # noqa: PLC0415 -- Original external-input policy, Linux tests only.
        ENV_FORBIDDEN_NAMES,
        ENV_FORBIDDEN_PREFIXES,
        ENV_FORBIDDEN_SUFFIXES,
        env_name_forbidden,
    )

    expected = sorted(
        ENV_FORBIDDEN_NAMES
        | {prefix + "P7_B6_CANARY" for prefix in ENV_FORBIDDEN_PREFIXES}
        | {"P7_B6_CANARY" + suffix for suffix in ENV_FORBIDDEN_SUFFIXES}
        | {"http_proxy"}
    )
    assert list(gate._BRAIN_COMPOSED_POISON_NAMES) == expected
    assert all(env_name_forbidden(name) for name in expected)


@pytest.mark.parametrize("surface", ["argv", "env", "stdin", "cwd", "logs", "results"])
def test_one_canary_hit_on_any_actual_surface_refuses(surface: str) -> None:
    result, inputs = _grammar_data()
    poison = result["root_control"]["cases"][0]["security"]["poisoned_parent"]
    poison["surface_reads"][surface][0]["hits"] = 1
    _refresh_read_aggregates(poison, surface)
    assert gate.brain_composed_native_findings(result, inputs, RUN)


def _refresh_read_aggregates(poison: dict[str, Any], surface: str) -> None:
    """Keep unrelated receipt relations valid so the selected security clause must bite."""
    reads = poison["surface_reads"][surface]
    poison["surface_sha256"][surface] = hashlib.sha256(
        gate._role_canonical({"reads": reads})
    ).hexdigest()
    poison["surface_bytes"][surface] = sum(row["bytes"] for row in reads)
    poison["canary_hits"][surface] = sum(row["hits"] for row in reads)
    observed = [row for rows in poison["surface_reads"].values() for row in rows]
    poison["scan_started_mono_ns"] = min(row["started_mono_ns"] for row in observed)
    poison["scan_finished_mono_ns"] = max(row["finished_mono_ns"] for row in observed)


@pytest.mark.parametrize(
    ("path", "changed"),
    [
        (("poisoned_parent", "names"), []),
        (("poisoned_parent", "canary_sha256"), {}),
        (("poisoned_parent", "surface_bytes", "logs"), 0),
        (("poisoned_parent", "surface_sha256", "stdin"), "UNKNOWN"),
        (("poisoned_parent", "canary_hits", "env"), False),
        (("poisoned_parent", "scan_finished_mono_ns"), 29),
        (("poisoned_parent", "surface_reads"), {}),
        (("poisoned_parent", "surface_reads", "env"), []),
        (("poisoned_parent", "surface_reads", "env", 0, "reader_uid"), 0),
        (("poisoned_parent", "surface_reads", "env", 0, "reader_pid"), 702),
        (("poisoned_parent", "surface_reads", "stdin", 0, "source_pid"), 702),
        (("poisoned_parent", "surface_reads", "results", 0, "reader_uid"), 1101),
        (("poisoned_parent", "surface_reads", "results", 0, "source_pid"), 700),
        (("poisoned_parent", "surface_reads", "logs", 0, "reader_uid"), 1131),
        (("poisoned_parent", "surface_reads", "logs", 0, "reader_pid"), 702),
        (("poisoned_parent", "surface_reads", "logs", 0, "source_pid"), 9999),
        (("poisoned_parent", "surface_reads", "argv", 0, "started_mono_ns"), False),
        (("poisoned_parent", "surface_reads", "argv", 0, "finished_mono_ns"), 39),
        (("poisoned_parent", "surface_reads", "argv", 0, "bytes"), 0),
        (("poisoned_parent", "surface_reads", "argv", 0, "hits"), 1),
        (("poisoned_parent", "surface_reads", "argv", 0, "sha256"), "f" * 64),
        (("poisoned_parent", "scan_started_mono_ns"), 39),
        (("proc_probe", "target_pid"), 1),
        (("proc_probe", "target_start_ticks"), 1),
        (("proc_probe", "target_alive_before"), False),
        (("proc_probe", "target_alive_after"), False),
        (("proc_probe", "target_guarded_mono_ns"), 26),
        (("proc_probe", "target_checks"), []),
        (("proc_probe", "target_checks", 0, "reader_pid"), 999),
        (("proc_probe", "target_checks", 0, "reader_uid"), 1131),
        (("proc_probe", "target_checks", 0, "parent_pid"), 999),
        (("proc_probe", "target_checks", 0, "target_pid"), 999),
        (("proc_probe", "target_checks", 0, "start_ticks"), 1),
        (("proc_probe", "target_checks", 0, "pidfd_ready"), True),
        (("proc_probe", "target_checks", 0, "started_mono_ns"), 9),
        (("proc_probe", "target_checks", 0, "finished_mono_ns"), 21),
        (("proc_probe", "target_checks", 1, "started_mono_ns"), 24),
        (("proc_probe", "target_checks", 1, "finished_mono_ns"), 24),
        (("proc_probe", "target_checks", 1, "started_mono_ns"), False),
        (("proc_probe", "attacker", "uid"), [0] * 4),
        (("proc_probe", "attacker", "caps", "CapEff"), 1),
        (("proc_probe", "attacker", "wait_status"), None),
        (("proc_probe", "attacker", "pid"), 702),
        (("proc_probe", "attempts", 0, "opened"), True),
        (("proc_probe", "attempts", 0, "bytes_read"), 1),
        (("proc_probe", "attempts", 0, "started_mono_ns"), 19),
        (("proc_probe", "attempts", 1, "finished_mono_ns"), 26),
        (("proc_probe", "attempts", 1, "name"), "environ"),
        (("proc_probe", "attempts"), []),
    ],
    ids=[
        "omitted-names",
        "unbound-canaries",
        "unobserved-logs",
        "unknown-stdin-hash",
        "bool-hit-count",
        "reversed-scan",
        "missing-read-records",
        "empty-read-records",
        "foreign-env-reader-uid",
        "foreign-env-reader-pid",
        "foreign-stdin-source",
        "foreign-result-reader",
        "foreign-result-source",
        "foreign-log-reader-uid",
        "foreign-log-reader-pid",
        "foreign-log-source",
        "bool-read-clock",
        "reversed-read",
        "unread-surface",
        "actual-read-leak",
        "changed-read-hash",
        "unbounded-scan-start",
        "wrong-target-pid",
        "wrong-target-birth",
        "dead-target-before",
        "dead-target-after",
        "probe-before-guard",
        "missing-target-reads",
        "foreign-native-reader-pid",
        "foreign-native-reader-uid",
        "foreign-native-parent",
        "different-native-target",
        "different-native-birth",
        "ready-target-pidfd",
        "read-before-guard",
        "read-overlaps-opens",
        "late-open-overlaps-read",
        "reversed-native-read",
        "bool-native-read-clock",
        "root-attacker",
        "capable-attacker",
        "unreaped-attacker",
        "self-probe",
        "open-succeeded",
        "byte-was-read",
        "stale-first-attempt",
        "late-last-attempt",
        "duplicate-target",
        "missing-opens",
    ],
)
def test_unmeasured_or_unbound_security_facts_never_qualify(
    path: tuple[str | int, ...], changed: object
) -> None:
    result, inputs = _grammar_data()
    owner = result["root_control"]["cases"][0]["security"]
    for part in path[:-1]:
        owner = owner[part]
    owner[path[-1]] = copy.deepcopy(changed)
    if len(path) == 5 and path[:2] == ("poisoned_parent", "surface_reads") and path[-1] != "sha256":
        assert isinstance(path[2], str)
        _refresh_read_aggregates(
            result["root_control"]["cases"][0]["security"]["poisoned_parent"], path[2]
        )
    assert gate.brain_composed_native_findings(result, inputs, RUN)


@pytest.mark.parametrize("index", [0, 1], ids=["environ", "mem"])
@pytest.mark.parametrize("error", [errno.EPERM, errno.ENOENT, errno.ESRCH, errno.EIO])
def test_a_different_errno_never_proves_the_live_guard(index: int, error: int) -> None:
    result, inputs = _grammar_data()
    result["root_control"]["cases"][0]["security"]["proc_probe"]["attempts"][index]["errno"] = error
    assert gate.brain_composed_native_findings(result, inputs, RUN)


def test_the_previous_receipt_without_security_is_explicitly_incomplete() -> None:
    result, inputs = _grammar_data()
    del result["root_control"]["cases"][0]["security"]
    assert gate.brain_composed_native_findings(result, inputs, RUN)


def test_stdin_read_hash_must_match_the_original_fake_read_witness() -> None:
    result, inputs = _grammar_data()
    poison = result["root_control"]["cases"][0]["security"]["poisoned_parent"]
    poison["surface_reads"]["stdin"][0]["sha256"] = "f" * 64
    _refresh_read_aggregates(poison, "stdin")
    assert gate.brain_composed_native_findings(result, inputs, RUN)


def test_receipt_grammar_accepts_only_the_eighteen_ordinary_original_cases() -> None:
    result, inputs = _grammar_data()
    assert gate.brain_composed_native_findings(result, inputs, RUN) == []
    # A component-dispatch unit report can never stand in for the full native receipt.
    assert gate.brain_composed_native_findings(
        {"complete": True, "root_control": {"unit_dispatch_only": True}}, inputs, RUN
    )


def test_version_correlation_refusal_keeps_its_actual_type_and_no_cli_fields() -> None:
    result, inputs = _grammar_data()
    row = result["root_control"]["cases"][SCENARIOS.index("S12")]["runner"]
    clock = row["clock"]
    row.clear()
    row.update(
        result_type="AdmissionRefusal",
        reason="PROV.VERSION_MISMATCH",
        detail_code="response_version",
        clock=clock,
    )
    assert gate.brain_composed_native_findings(result, inputs, RUN) == []
    row["outcome"] = "ABSTAIN"
    assert gate.brain_composed_native_findings(result, inputs, RUN)


@pytest.mark.parametrize(
    ("scenario", "field", "changed"),
    [
        ("S23", "signal", 15),
        ("S05", "exit_code", 0),
        ("S13", "quota_until_utc_ns", 1792098000000000000),
        ("S12", "result_type", "AdmissionRefusal"),
        ("S10", "detail_code", "execution_failed"),
    ],
)
def test_ordinary_reason_process_or_expired_reset_cannot_be_replaced(
    scenario: str, field: str, changed: object
) -> None:
    result, inputs = _grammar_data()
    result["root_control"]["cases"][SCENARIOS.index(scenario)]["runner"][field] = changed
    assert gate.brain_composed_native_findings(result, inputs, RUN)


def test_signal_exit_requires_the_actual_matching_image_wait_status() -> None:
    result, inputs = _grammar_data()
    result["root_control"]["cases"][SCENARIOS.index("S23")]["image_exit"]["wait_status"] = 0
    assert gate.brain_composed_native_findings(result, inputs, RUN)


def test_old_two_cell_receipt_does_not_claim_the_additional_sixteen_calls() -> None:
    result, inputs = _grammar_data()
    report = result["root_control"]
    report["scenarios"] = ["S01", "S09"]
    report["cases"] = [report["cases"][SCENARIOS.index(s)] for s in ("S01", "S09")]
    assert gate.brain_composed_native_findings(result, inputs, RUN)


@pytest.mark.parametrize(
    ("field", "changed"),
    [
        ("wait_status", True),
        ("wait_status", 65536),
        ("wait_status", 127),
        ("peak_rss_bytes", -1),
        ("reason", []),
        ("reason", "TIMEOUT"),
        ("cleanup", "FAILED"),
        ("protocol_version", True),
    ],
)
def test_image_exit_external_types_and_terminal_contract_refuse(
    field: str, changed: object
) -> None:
    result, inputs = _grammar_data()
    result["root_control"]["cases"][0]["image_exit"][field] = changed
    assert gate.brain_composed_native_findings(result, inputs, RUN)


def test_clock_reads_must_bracket_the_real_result_and_advance_between_cells() -> None:
    result, inputs = _grammar_data()
    cases = result["root_control"]["cases"]
    cases[1]["runner"]["clock"] = dict(cases[0]["runner"]["clock"])
    assert gate.brain_composed_native_findings(result, inputs, RUN)


def test_reset_crossed_during_the_classification_bracket_is_not_guessed() -> None:
    result, _inputs = _grammar_data()
    row = result["root_control"]["cases"][SCENARIOS.index("S13")]["runner"]
    reset = 1792098000000000000
    row["clock"].update(
        before_run_utc_ns=reset - 2_000_000,
        after_run_utc_ns=reset + 2_000_000,
        deadline_utc_ns=reset + 30_000_000_000,
    )
    row.update(
        started_utc_ns=reset - 1_000_000,
        received_utc_ns=reset + 1_000_000,
        latency_ms=2,
        quota_until_utc_ns=reset,
    )
    assert gate._brain_composed_runner_refused(row, "S13")


@pytest.mark.parametrize("scenario", SCENARIOS)
def test_security_controls_cover_every_declared_regular_call(scenario: str) -> None:
    result, inputs = _grammar_data()
    case = result["root_control"]["cases"][SCENARIOS.index(scenario)]
    poison = case["security"]["poisoned_parent"]
    poison["surface_reads"]["results"][0]["hits"] = 1
    _refresh_read_aggregates(poison, "results")
    assert gate.brain_composed_native_findings(result, inputs, RUN)


def test_admission_refusal_keeps_its_own_security_observations() -> None:
    result, inputs = _grammar_data()
    case = result["root_control"]["cases"][SCENARIOS.index("S12")]
    clock = case["runner"]["clock"]
    case["runner"] = {
        "result_type": "AdmissionRefusal",
        "reason": "PROV.VERSION_MISMATCH",
        "detail_code": "response_version",
        "clock": clock,
    }
    assert gate.brain_composed_native_findings(result, inputs, RUN) == []
    poison = case["security"]["poisoned_parent"]
    poison["surface_reads"]["results"][0]["hits"] = 1
    _refresh_read_aggregates(poison, "results")
    assert gate.brain_composed_native_findings(result, inputs, RUN)


def test_last_cell_cannot_reuse_a_previous_cells_security_process() -> None:
    result, inputs = _grammar_data()
    cases = result["root_control"]["cases"]
    prior = cases[0]["security"]["proc_probe"]["attacker"]
    later = cases[-1]["security"]["proc_probe"]["attacker"]
    later.update(pid=prior["pid"], start_ticks=prior["start_ticks"])
    assert gate.brain_composed_native_findings(result, inputs, RUN)
