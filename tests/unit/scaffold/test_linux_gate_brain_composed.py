"""Closed B6 courier controls; synthetic receipt DATA is never native execution proof."""

from __future__ import annotations

import asyncio
import copy
import errno
import hashlib
import os
import socket
import stat
import sys
from pathlib import Path
from typing import Any, cast

import pytest
from scripts import linux_gate as gate
from scripts import linux_si9_root_control as control

from tests.safebox.attestd.test_slots import profiles
from tests.unit.deploy import brain_signin_controls as signin_controls
from trader_safebox.attestd import signin
from trader_safebox.attestd.execution import AccountBinding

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
    "S11",
    "S12",
    "S13",
    "S14",
    "S15",
    "S16",
    "S17",
    "S18",
    "S19",
    "S20",
    "S21",
    "S22",
    "S23",
    "S24",
    "S25",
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
    "S11": ("PROV.NOT_SIGNED_IN", None, 1, None),
    "S12": ("PROV.VERSION_MISMATCH", "version:2.1.293", 0, None),
    "S13": ("PROV.QUOTA_EXHAUSTED", "rate_limit:rejected", 1, None),
    "S14": ("PROV.QUOTA_EXHAUSTED", "claude_cli.text5", 1, None),
    "S15": ("PROV.SERVER_THROTTLED", "claude_cli.text2", 1, None),
    "S16": ("PROV.MODEL_REJECTED", None, None, None),
    "S17": ("PROV.OVERLOADED", "api_status:529", 1, None),
    "S18": ("PROV.TIMEOUT", "runner:TIMEOUT", None, 15),
    "S19": ("PROV.CANCELLED", "runner:CANCELLED", None, 15),
    "S20": ("PROV.RESOURCE_LIMIT", "runner:RSS_LIMIT", None, 9),
    "S21": ("PROV.OUTPUT_TOO_LARGE", "runner:OUTPUT_LIMIT", None, 15),
    "S22": ("PROV.SPAWN_FAILED", "exit:127", 127, None),
    "S23": ("PROV.CLI_ERROR", "signal:4", None, 4),
    "S24": ("PROV.CLI_ERROR", "exit:1", 1, None),
    "S25": ("PROV.AUTH_METHOD_REFUSED", None, 0, None),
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


def _audit_grammar_data(case: dict[str, Any]) -> list[dict[str, Any]]:
    """Synthetic EXTERNAL receipt grammar only; never native evidence."""
    actors = {
        child["role"]: (child["pid"], child["uid"][0])
        for child in case["workers"]
        if child["role"] in {"attestd", "runner"}
    }
    if case["scenario"] != "S16":
        actors["root"] = (650, 0)
    operation = (
        "SIGN_IN"
        if case["scenario"] in (*gate._B6_SIGNIN_SCENARIOS, "SIGNIN_TTL")
        else ("STATUS" if case["scenario"] in {"S11", "S25"} else "CALL")
    )
    rows = []
    for actor, (pid, uid) in actors.items():
        proofs = []
        for index, form in enumerate(("absolute", "relative", "dir_fd")):
            proofs.append(
                {
                    "form": form,
                    "returned_fd": False,
                    "bytes_read": 0,
                    "event": {
                        "phase": "NEGATIVE_" + form.upper(),
                        "actor": actor,
                        "pid": pid,
                        "uid": uid,
                        "thread_id": pid,
                        "read_mono_ns": index + 1,
                        "read_utc_ns": 1_800_000_000_000_000_000 + index,
                        "credential_name": ".credentials.json",
                        "path_form": "absolute" if form == "absolute" else "relative",
                        "resolution": "ABSOLUTE_LEXICAL"
                        if form == "absolute"
                        else "DIR_FD_NOT_IN_AUDIT_ABI",
                        "path_sha256": "a" * 64,
                        "mode": None,
                        "flags": 655360,
                    },
                }
            )
        rows.append(
            {
                "format": "B6.credential-audit.v1",
                "actor": actor,
                "pid": pid,
                "uid": uid,
                "operation": operation,
                "negative_attempts": proofs,
                "product_open_attempts": [],
                "started_mono_ns": 4,
                "finished_mono_ns": 90,
                "credential_names": [".credentials.json"],
                "relative_resolution": "DIR_FD_NOT_IN_AUDIT_ABI; credential-component matching",
                "provider_CLI_excluded_by_PID_and_exec": True,
            }
        )
    return rows


def _signin_grammar_data(scenario: str, index: int) -> dict[str, Any]:
    """Synthetic parser input; this does not run or qualify a fake sign-in."""
    pid = 2000 + index * 10
    terminal, reason = {
        "SIGNIN_SUCCESS": ("VERIFYING", None),
        "SIGNIN_DEVICE": ("VERIFYING", None),
        "SIGNIN_PHISH": ("FAILED", "URL_HOST_REFUSED"),
        "SIGNIN_PASSWORD": ("FAILED", "PASSWORD_PROMPT_REFUSED"),
        "SIGNIN_TTL": ("EXPIRED", "TTL"),
    }[scenario]
    parts = (b"1", b"\r", b"B6-public-code\r") if scenario == "SIGNIN_SUCCESS" else ()
    sent = b"".join(parts)
    seen = {
        "scenario": scenario,
        "pid": pid,
        "uid": 1101,
        "pgid": pid,
        "sid": pid,
        "tty": [True] * 3,
        "size": [50, 500],
        "fds": [0, 1, 2],
        "argv": ["auth", "login"],
        "env_names": list(gate._BRAIN_COMPOSED_ENV_NAMES),
        "cwd_empty": True,
        "echo_before": True,
        "echo_after": False,
        "input_bytes": len(sent),
        "input_sha256": hashlib.sha256(sent).hexdigest(),
    }
    if scenario == "SIGNIN_DEVICE":
        latch = b"B6 PUBLIC DEVICE COMPLETION; NO ACCOUNT AUTHORITY\n"
        seen.update(
            device_notice_bytes=len(latch), device_notice_sha256=hashlib.sha256(latch).hexdigest()
        )
    row: dict[str, Any] = {
        "scenario": scenario,
        "workers": [_worker("attestd", 1120, pid + 1), _worker("runner", 1131, pid + 2)],
        "runner": {
            "result_type": "OriginalSignInRelay",
            "states": [
                "STARTING",
                *(["WAITING_USER"] if terminal == "VERIFYING" else []),
                terminal,
            ],
            "terminal_state": terminal,
            "reason": reason,
            "clock": {
                "started_mono_ns": 15,
                "finished_mono_ns": 100,
                "before_run_utc_ns": 1_800_000_100_000_000_000 + index * 1_000_000_000,
                "after_run_utc_ns": 1_800_000_100_100_000_000 + index * 1_000_000_000,
            },
            "second_signin_refused": terminal == "VERIFYING",
            "canary_or_account_ready": False,
        },
        "observation": seen,
        "image_exit": {
            "reason": "EXITED" if terminal == "VERIFYING" else "CANCELLED",
            "wait_status": 0 if terminal == "VERIFYING" else 15,
            "peak_rss_bytes": 4096,
            "cleanup": "COMPLETE",
            "protocol_version": 1,
        },
        "signin_pty": {
            "actual_pty_writes": [
                {"bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()} for data in parts
            ],
            "raw_pty_bytes": 100,
            "public_code_raw_pty_hits": 0,
            "pty_closed": True,
            "wait_exit": 0 if terminal == "VERIFYING" else None,
            "slot_at_start": 1,
            "slot_after": 0,
            "ring_zeroed": True,
            "session_forgotten": True,
            "actual_admission_codes": ["SLOT_BUSY"] if terminal == "VERIFYING" else [],
        },
    }
    if scenario == "SIGNIN_TTL":
        origin = 10_000_000_000
        ttl_ns = 90_000_000_000
        row["runner"]["states"] = ["STARTING", "WAITING_USER", "EXPIRED"]
        row["runner"]["clock"] = {
            "started_mono_ns": origin,
            "finished_mono_ns": origin + ttl_ns + 100_000_000,
            "before_run_utc_ns": 1_800_000_000_000_000_000,
            "after_run_utc_ns": 1_800_000_000_000_000_000 + ttl_ns + 100_000_000,
            "subject_wait_started_mono_ns": origin + 200_000_000,
            "subject_wait_finished_mono_ns": origin + ttl_ns,
        }
        row["observation"].update(
            ttl_child_pid=pid + 8,
            ttl_child_pgid=pid,
            ttl_child_sid=pid,
            heartbeat_writes=14,
            heartbeat_ms=6000,
        )
        row["signin_pty"]["ttl_subject"] = {
            "port_started_mono_ns": origin + 1_000_000,
            "port_returned_mono_ns": origin + 100_000_000,
            "read_windows": [
                {
                    "started_mono_ns": origin + 100_000_000 + index * 6_000_000_000 + 1,
                    "finished_mono_ns": origin + 100_000_000 + index * 6_000_000_000 + 2,
                    "bytes": 3,
                }
                for index in range(15)
            ],
            "close_started_mono_ns": origin + ttl_ns + 1_000_000,
            "closed_mono_ns": origin + ttl_ns + 10_000_000,
            "ttl_ms": 900000,
            "idle_ms": 600000,
            "timing_divisor": 10000,
            "effective_ttl_ms": 90000,
            "effective_idle_ms": 60000,
            "clock": "REAL_MONOTONIC",
        }
        row["ttl_image_clock"] = {
            "started_mono_ns": origin + 2_000_000,
            "finished_mono_ns": origin + ttl_ns + 5_000_000,
        }
        row["uid_group_absent_after"] = True
    row["security"] = _security_grammar_data(row)
    row["credential_audit"] = _audit_grammar_data(row)
    row["public_code_logs"] = row["security"]["poisoned_parent"]["surface_reads"]["logs"]
    row["runner"]["public_code_result"] = row["security"]["poisoned_parent"]["surface_reads"][
        "results"
    ][0]
    return row


def _process_identity_grammar(pid: int, started: int, *, ignored: int = 0) -> dict[str, Any]:
    return {
        "pid": pid,
        "start_ticks": pid + 100,
        "parent_pid": 650,
        "pgid": pid,
        "sid": pid,
        "uid": [1101] * 4,
        "sig_ign": ignored,
        "started_mono_ns": started,
        "finished_mono_ns": started + 1,
    }


def _kernel_process_grammar(case: dict[str, Any]) -> dict[str, Any]:
    """Synthetic external parser data only; never a kernel cleanup/timing witness."""
    pid = case["observation"]["pid"]
    grandchild = case["scenario"] == gate._B6_PROCESS_IDS[0]
    ignored = 0 if grandchild else 1 << 14
    kill_start = 30 if grandchild else 5_000_000_023
    value: dict[str, Any] = {
        "cell": case["scenario"],
        "root_pid": 650,
        "leader": _process_identity_grammar(pid, 10, ignored=ignored),
        "leader_exit": {
            "reason": case["image_exit"]["reason"],
            "wait_status": case["image_exit"]["wait_status"],
            "pidfd_ready": True,
            "read_mono_ns": kill_start + 10,
        },
        "group_signals": [
            {
                "signal": 15,
                "identity": _process_identity_grammar(pid, 21, ignored=ignored),
                "started_mono_ns": 20,
                "completed_mono_ns": 23,
                "original_call_returned": True,
            },
            {
                "signal": 9,
                "identity": _process_identity_grammar(pid, kill_start + 1, ignored=ignored),
                "started_mono_ns": kill_start,
                "completed_mono_ns": kill_start + 3,
                "original_call_returned": True,
            },
        ],
        "observer_pidfds_closed": True,
        "leader_pidfd_ready_before_monitor": False,
    }
    if grandchild:
        orphan = _process_identity_grammar(pid + 8, 50)
        value.update(
            orphan=orphan,
            orphan_pidfd_ready_before_sweep=False,
            final_absence={
                "pid": pid + 8,
                "state": "ABSENT_ENOENT_OR_ESRCH",
                "started_mono_ns": 90,
                "finished_mono_ns": 91,
            },
            orphan_signals=[
                {
                    "pid": pid + 8,
                    "uid": 1101,
                    "start_ticks": pid + 108,
                    "signal": 15,
                    "started_mono_ns": 52,
                    "completed_mono_ns": 53,
                    "original_signal_returned": True,
                }
            ],
            reap={
                "producer": "_reap_uid",
                "before": _process_identity_grammar(pid + 8, 61),
                "started_mono_ns": 60,
                "finished_mono_ns": 70,
                "proc_absence": "ENOENT_OR_ESRCH",
                "pidfd_ready_after": True,
                "wait_status": None,
                "wait_status_observation": "NOT_RETURNED_BY_ORIGINAL_REAP_API",
            },
            sweep={
                "started_mono_ns": 45,
                "finished_mono_ns": 80,
                "original_sweep_returned": True,
                "uid_absence_confirmed": True,
                "proc_absence": "ENOENT_OR_ESRCH",
                "pidfd_ready_after": True,
            },
        )
    else:
        value.update(term_to_kill_ns=5_000_000_000, original_term_grace_ns=5_000_000_000)
    return value


def _process_control_grammar(base: dict[str, Any], index: int) -> dict[str, Any]:
    """Additional control IDs keep fixtureS01 and independent expected-templateS21."""
    row = copy.deepcopy(base)
    control_id = gate._B6_PROCESS_IDS[index]
    pid = 3000 + index * 10
    row.update(
        scenario=control_id,
        control_id=control_id,
        fixture_scenario="S01",
        workers=[_worker("attestd", 1120, pid + 1), _worker("runner", 1131, pid + 2)],
    )
    row["observation"].update(pid=pid, pgid=pid, sid=pid)
    if index == 0:
        row["grandchild_cleanup"] = _kernel_process_grammar(row)
    else:
        digest = hashlib.sha256(b"x" * (256 * 1024)).hexdigest()
        row["runner"]["stderr_sha256"] = digest

        def sealed(actor: int, uid: int) -> dict[str, Any]:
            return {
                "dev": 1,
                "ino": 99,
                "bytes": 256 * 1024,
                "flags": 0,
                "seals": 15,
                "reader_pid": actor,
                "reader_uid": uid,
                "started_mono_ns": 90,
                "finished_mono_ns": 91,
            }

        output = {
            "result_type": "CallOutput",
            "stop": "OUTPUT_LIMIT",
            "stdout_bytes": 0,
            "stdout_sha256": hashlib.sha256(b"").hexdigest(),
            "stderr_bytes": 256 * 1024,
            "stderr_sha256": digest,
            "exit_code": row["runner"]["exit_code"],
            "signal": row["runner"]["signal"],
            "sealed": sealed(pid + 1, 1120),
        }
        row["stderr_flood"] = {
            "configured_attempt_bytes": 10 * 1024 * 1024,
            "writer_total_bytes": None,
            "writer_completion": "UNOBSERVED_NOT_CLAIMED",
            "attestd": {
                "drain": {
                    "actual_stderr_buffer_max": 256 * 1024 + 1,
                    "actual_stdout_buffer_max": 0,
                    "both_pipe_buffers_owned": True,
                    "output_limit_observed": True,
                    "callbacks": 5,
                    "started_mono_ns": 40,
                    "finished_mono_ns": 80,
                },
                "call_output": output,
            },
            "runner_sealed_read": {
                "stdout_bytes": 0,
                "stderr_bytes": 256 * 1024,
                "stderr_sha256": digest,
                "sealed": sealed(pid + 2, 1131),
                "original_read_sealed_returned": True,
            },
        }
    row["security"] = _security_grammar_data(row)
    row["credential_audit"] = _audit_grammar_data(row)
    return row


def _grammar_data() -> tuple[dict[str, Any], dict[str, Any]]:
    """Only the external receipt grammar; no measured state or native process is supplied."""
    inputs = {
        "head": "1" * 40,
        "source_sha256": "2" * 64,
        "source_files": 900,
        "root_control_source": {"linux_gate.py": "3" * 64, "linux_si9_root_control.py": "4" * 64},
    }
    cases: list[dict[str, Any]] = []
    for index, scenario in enumerate(SCENARIOS):
        pid = 700 + index * 10
        reason, detail, exit_code, number = EXPECTED[scenario]
        wait_status = (0 if exit_code is None else exit_code * 256) if number is None else number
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
    # Explicit DATA grammar for the eight distinct native routes, never runtime proof.
    for case in cases:
        scenario = case["scenario"]
        runner = case["runner"]
        if scenario in {"S11", "S25"}:
            started = runner["clock"]["before_run_utc_ns"]
            case["runner"] = {
                "result_type": "AccountStatusReportV1",
                "clock": {"before_run_utc_ns": started, "after_run_utc_ns": started + 3_000_000},
                "report": {
                    "operation_version": 1,
                    "session_id": "sgn_" + "1" * 26,
                    "operation_id": "7" * 64,
                    "context_sha256": "8" * 64,
                    "provider_id": "claude_cli",
                    "account_id": "acc_01JABCDEFGHJKMNPQRSTVWXYZ0",
                    "installed": True,
                    "cli_version": "2.1.292",
                    "tree_sha256": "9" * 64,
                    "version_ok": True,
                    "signed_in": scenario == "S25",
                    "auth_method": "api_key" if scenario == "S25" else "none",
                    "reason": EXPECTED[scenario][0],
                    "observed_utc_ns": started + 2_000_000,
                },
            }
            case["observation"]["argv"] = ["auth", "status"]
            case["observation"]["stdin_sha256"] = hashlib.sha256(b"").hexdigest()
        elif scenario in {"S16", "S22"}:
            case["runner"] = {
                key: runner[key] for key in ("result_type", "reason", "detail_code", "clock")
            }
            case["runner"]["result_type"] = "AdmissionRefusal"
            case["runner"]["detail_code"] = "model_scope" if scenario == "S16" else "spawn_failed"
            if scenario == "S16":
                case["execution_observation"] = dict.fromkeys(
                    (
                        "client_execute_started",
                        "helper_listener_received",
                        "attest_listener_received",
                        "cli_observation_present",
                    ),
                    False,
                )
                case["workers"] = [case["workers"][1]]
            else:
                case["exec_failure"] = {
                    "result_type": "SpawnFailedError",
                    "pid": case["observation"]["pid"],
                    "wait_status": 127 * 256,
                    "peak_rss_bytes": 0,
                    "cleanup": "COMPLETE",
                    "notice_sequence": "READY_THEN_EXEC_FAILED",
                }
            del case["observation"]
            del case["image_exit"]
        elif scenario in {"S18", "S19", "S20", "S21"}:
            case["image_exit"]["reason"] = {
                "S18": "TIMEOUT",
                "S19": "CANCELLED",
                "S20": "RSS_LIMIT",
                "S21": "CANCELLED",
            }[scenario]
            if scenario == "S20":
                case["image_exit"]["peak_rss_bytes"] = 1537 * 1024 * 1024
                case["resource_preflight"] = {
                    "before_mono_ns": 1,
                    "after_mono_ns": 2,
                    "cgroup_limit_bytes": 4 * 1024**3,
                    "cgroup_current_bytes": 256 * 1024**2,
                    "mem_available_bytes": 4 * 1024**3,
                    "declared_test2_budget_bytes": 4 * 1024**3,
                    "allocation_bytes": 1537 * 1024**2,
                    "original_rss_cap_bytes": 1536 * 1024**2,
                    "headroom_bytes": 1024**3,
                    "cgroup_limit_path": "/sys/fs/cgroup/memory.max",
                }
            if scenario == "S19":
                runner.update(detail_code="core_cancelled", exit_code=None, signal=None)
                pid = case["observation"]["pid"]
                case["workers"].insert(1, _worker("core-cancel", 1001, pid + 3))
                full = {
                    key: runner[key]
                    for key in (
                        "outcome",
                        "reason",
                        "detail_code",
                        "exit_code",
                        "signal",
                        "lockdown_ok",
                        "output_sha256",
                        "quota_until_utc_ns",
                        "started_utc_ns",
                        "received_utc_ns",
                        "latency_ms",
                    )
                }
                full.update(
                    request_id="req_" + "1" * 26,
                    provider_id="claude_cli",
                    account_id="acc_01JABCDEFGHJKMNPQRSTVWXYZ0",
                    model="claude-sonnet-4-5",
                    model_reported=None,
                    cli_version="2.1.292",
                    output_json=None,
                    stderr_sha256=None,
                    usage=dict.fromkeys(
                        (
                            "input_tokens",
                            "cached_input_tokens",
                            "output_tokens",
                            "reasoning_tokens",
                            "cost_usd_estimate",
                        )
                    ),
                )
                case["core_cancel"] = {
                    "result": dict(runner),
                    "full_result": full,
                    "runner_peer_pid": case["workers"][-1]["pid"],
                    "runner_peer_uid": 1131,
                    "runner_peer_gid": 1131,
                    "runner_link_peer": {"pid": pid + 3, "uid": 1001, "gid": 1001},
                    "cli_ready_pid": pid,
                    "hello_echo_sha256": "a" * 64,
                    "invoke_sha256": "b" * 64,
                    "cancel_sha256": "c" * 64,
                    "result_frame_sha256": "d" * 64,
                    "synthetic_Core_dispatch_DATA_only": True,
                }
    for case in cases:
        case["security"] = _security_grammar_data(case)
        case["credential_audit"] = _audit_grammar_data(case)
        if case["scenario"] == "S20":
            case["term_escalation"] = _kernel_process_grammar(case)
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
        "format": "linux-gate.root-control.brain-b6-composed.v5",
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
        "process_control_ids": list(gate._B6_PROCESS_IDS),
        "process_controls": [
            _process_control_grammar(cases[0], 0),
            _process_control_grammar(next(row for row in cases if row["scenario"] == "S21"), 1),
        ],
        "signin_scenarios": list(gate._B6_SIGNIN_SCENARIOS),
        "signin_cases": [
            _signin_grammar_data(scenario, index)
            for index, scenario in enumerate(gate._B6_SIGNIN_SCENARIOS)
        ],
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


def _security_grammar_data(case: dict[str, Any]) -> dict[str, Any]:
    """Synthetic external receipt DATA only; the native probe belongs to the Root fixture."""
    runner = next(child for child in case["workers"] if child["role"] == "runner")
    pid = runner["pid"] - 2
    attacker_pid = pid + 4
    unobserved = (
        ["argv", "env", "stdin", "cwd"]
        if case["scenario"] in {"S16", "S22", "SIGNIN_TTL", *gate._B6_SIGNIN_SCENARIOS}
        else []
    )
    surfaces = {
        name: ("synthetic-" + name).encode("ascii")
        for name in gate._BRAIN_COMPOSED_LEAK_SURFACES
        if name not in unobserved
    }
    reads: dict[str, list[dict[str, Any]]] = {}
    for index, (name, raw) in enumerate(surfaces.items()):
        identities = [(case.get("observation", {}).get("pid", pid), 1101, pid)]
        if name == "results":
            identities = [(runner["pid"], 1131, runner["pid"])]
            if case["scenario"] == "S19":
                core = next(child for child in case["workers"] if child["role"] == "core-cancel")
                identities.append((core["pid"], 1001, core["pid"]))
        elif name == "logs":
            sources = [child["pid"] for child in case["workers"]] + [attacker_pid]
            if case["scenario"] != "S16":
                sources.insert(0, 650)
            identities = [(650, 0, source) for source in sources]
        rows = []
        for reader_pid, reader_uid, source_pid in identities:
            rows.append(
                {
                    "reader_pid": reader_pid,
                    "reader_uid": reader_uid,
                    "source_pid": source_pid,
                    "started_mono_ns": 40 + index * 2,
                    "finished_mono_ns": 41 + index * 2,
                    "sha256": hashlib.sha256(raw).hexdigest(),
                    "bytes": len(raw),
                    "hits": 0,
                }
            )
        if name == "stdin":
            rows[0]["sha256"] = case["observation"]["stdin_sha256"]
            if case["scenario"] in {"S11", "S25"}:
                rows[0]["bytes"] = 0
        reads[name] = rows
    observed = [row for rows in reads.values() for row in rows]
    return {
        "poisoned_parent": {
            "names": list(gate._BRAIN_COMPOSED_POISON_NAMES),
            "canary_sha256": {
                name: hashlib.sha256(f"P7_B6_PUBLIC_CANARY_{index:03d}".encode("ascii")).hexdigest()
                for index, name in enumerate(gate._BRAIN_COMPOSED_POISON_NAMES)
            },
            "surface_reads": reads,
            "unobserved_surfaces": unobserved,
            "surface_sha256": {
                name: hashlib.sha256(gate._role_canonical({"reads": rows})).hexdigest()
                for name, rows in reads.items()
            },
            "surface_bytes": {
                name: sum(row["bytes"] for row in rows) for name, rows in reads.items()
            },
            "canary_hits": dict.fromkeys(surfaces, 0),
            "scan_started_mono_ns": min(row["started_mono_ns"] for row in observed),
            "scan_finished_mono_ns": max(row["finished_mono_ns"] for row in observed),
        },
        "proc_probe": {
            "attacker": _worker("proc-attacker", 1131, attacker_pid),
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


def test_receipt_grammar_distinguishes_the_twenty_six_original_paths() -> None:
    result, inputs = _grammar_data()
    assert gate.brain_composed_native_findings(result, inputs, RUN) == []
    # A component-dispatch unit report can never stand in for the full native receipt.
    assert gate.brain_composed_native_findings(
        {"complete": True, "root_control": {"unit_dispatch_only": True}}, inputs, RUN
    )


@pytest.mark.parametrize(
    ("scenario", "field", "changed"),
    [
        ("S16", "execution_observation", {}),
        ("S22", "exec_failure", {"result_type": "Exit", "wait_status": 0}),
        ("S19", "core_cancel", {"task_cancelled": True}),
        ("S20", "resource_preflight", {"rss_from_fixture_stop": True}),
    ],
)
def test_special_routes_require_actual_distinct_receipt_contracts(
    scenario: str, field: str, changed: object
) -> None:
    result, inputs = _grammar_data()
    result["root_control"]["cases"][SCENARIOS.index(scenario)][field] = changed
    assert gate.brain_composed_native_findings(result, inputs, RUN)


def test_model_refusal_never_accepts_a_fabricated_cli_observation() -> None:
    result, inputs = _grammar_data()
    case = result["root_control"]["cases"][SCENARIOS.index("S16")]
    case["observation"] = result["root_control"]["cases"][0]["observation"]
    assert gate.brain_composed_native_findings(result, inputs, RUN)


def test_core_cancel_binds_the_original_runner_peer_read_to_real_core_worker() -> None:
    result, inputs = _grammar_data()
    case = result["root_control"]["cases"][SCENARIOS.index("S19")]
    case["core_cancel"]["runner_link_peer"]["uid"] = 0
    assert gate.brain_composed_native_findings(result, inputs, RUN)


def test_all_twenty_six_paths_keep_their_actual_security_process_roles() -> None:
    result, inputs = _grammar_data()
    cases = result["root_control"]["cases"]
    assert len(cases) == 26
    assert sum("observation" in case for case in cases) == 24
    assert sum(len(case["workers"]) for case in cases) == 52
    assert sum("proc_probe" in case["security"] for case in cases) == 26
    assert gate.brain_composed_native_findings(result, inputs, RUN) == []
    for scenario in ("S16", "S19", "S22"):
        case = cases[SCENARIOS.index(scenario)]
        runner = next(child for child in case["workers"] if child["role"] == "runner")
        assert case["security"]["proc_probe"]["target_pid"] == runner["pid"]


@pytest.mark.parametrize("scenario", ["S16", "S22"])
def test_nonexecuted_cli_surfaces_are_explicitly_unobserved(scenario: str) -> None:
    result, inputs = _grammar_data()
    case = result["root_control"]["cases"][SCENARIOS.index(scenario)]
    poison = case["security"]["poisoned_parent"]
    assert poison["unobserved_surfaces"] == ["argv", "env", "stdin", "cwd"]
    assert "observation" not in case
    assert "image_exit" not in case
    for field in ("surface_reads", "surface_sha256", "surface_bytes", "canary_hits"):
        assert set(poison[field]) == {"logs", "results"}
    assert gate.brain_composed_native_findings(result, inputs, RUN) == []


@pytest.mark.parametrize("scenario", ["S16", "S22"])
@pytest.mark.parametrize("surface", ["argv", "env", "stdin", "cwd"])
@pytest.mark.parametrize(
    ("field", "placeholder"),
    [
        ("surface_reads", []),
        ("surface_sha256", hashlib.sha256(b"").hexdigest()),
        ("surface_bytes", 0),
        ("canary_hits", 0),
    ],
)
def test_unobserved_surface_never_accepts_zero_or_hash_placeholders(
    scenario: str, surface: str, field: str, placeholder: object
) -> None:
    result, inputs = _grammar_data()
    poison = result["root_control"]["cases"][SCENARIOS.index(scenario)]["security"][
        "poisoned_parent"
    ]
    poison[field][surface] = copy.deepcopy(placeholder)
    assert gate.brain_composed_native_findings(result, inputs, RUN)


@pytest.mark.parametrize("scenario", ["S16", "S22"])
@pytest.mark.parametrize("declared", [None, [], ["stdin"], ["cwd", "stdin", "env", "argv"]])
def test_partial_surface_declaration_is_exact_and_mandatory(
    scenario: str, declared: object
) -> None:
    result, inputs = _grammar_data()
    poison = result["root_control"]["cases"][SCENARIOS.index(scenario)]["security"][
        "poisoned_parent"
    ]
    if declared is None:
        del poison["unobserved_surfaces"]
    else:
        poison["unobserved_surfaces"] = declared
    assert gate.brain_composed_native_findings(result, inputs, RUN)


@pytest.mark.parametrize("scenario", ["S01", "S11", "S19", "S25"])
def test_real_cli_routes_cannot_discard_read_surfaces_as_unobserved(scenario: str) -> None:
    result, inputs = _grammar_data()
    poison = result["root_control"]["cases"][SCENARIOS.index(scenario)]["security"][
        "poisoned_parent"
    ]
    poison["unobserved_surfaces"] = ["argv", "env", "stdin", "cwd"]
    for surface in poison["unobserved_surfaces"]:
        for field in ("surface_reads", "surface_sha256", "surface_bytes", "canary_hits"):
            del poison[field][surface]
    _refresh_read_aggregates(poison, "logs")
    assert gate.brain_composed_native_findings(result, inputs, RUN)


@pytest.mark.parametrize("scenario", ["S16", "S22"])
@pytest.mark.parametrize("surface", ["logs", "results"])
def test_partial_routes_still_scan_actual_logs_and_results(scenario: str, surface: str) -> None:
    result, inputs = _grammar_data()
    poison = result["root_control"]["cases"][SCENARIOS.index(scenario)]["security"][
        "poisoned_parent"
    ]
    poison["surface_reads"][surface][0]["hits"] = 1
    _refresh_read_aggregates(poison, surface)
    assert gate.brain_composed_native_findings(result, inputs, RUN)


@pytest.mark.parametrize("scenario", ["S16", "S22"])
@pytest.mark.parametrize("surface", ["logs", "results"])
def test_partial_routes_cannot_omit_their_remaining_actual_surface(
    scenario: str, surface: str
) -> None:
    result, inputs = _grammar_data()
    poison = result["root_control"]["cases"][SCENARIOS.index(scenario)]["security"][
        "poisoned_parent"
    ]
    for field in ("surface_reads", "surface_sha256", "surface_bytes", "canary_hits"):
        del poison[field][surface]
    poison["unobserved_surfaces"].append(surface)
    assert gate.brain_composed_native_findings(result, inputs, RUN)


@pytest.mark.parametrize("row_index", [0, 1], ids=["runner-return", "core-wire-result"])
def test_core_cancel_requires_both_actual_result_readers(row_index: int) -> None:
    result, inputs = _grammar_data()
    poison = result["root_control"]["cases"][SCENARIOS.index("S19")]["security"]["poisoned_parent"]
    del poison["surface_reads"]["results"][row_index]
    _refresh_read_aggregates(poison, "results")
    assert gate.brain_composed_native_findings(result, inputs, RUN)


@pytest.mark.parametrize(
    ("field", "changed"),
    [("reader_uid", 1131), ("reader_uid", 0), ("reader_pid", 9999), ("source_pid", 9999)],
)
def test_core_wire_result_reader_is_bound_to_actual_uid1001_worker(
    field: str, changed: int
) -> None:
    result, inputs = _grammar_data()
    poison = result["root_control"]["cases"][SCENARIOS.index("S19")]["security"]["poisoned_parent"]
    poison["surface_reads"]["results"][1][field] = changed
    _refresh_read_aggregates(poison, "results")
    assert gate.brain_composed_native_findings(result, inputs, RUN)


def test_core_wire_result_cannot_be_replaced_by_a_second_runner_read() -> None:
    result, inputs = _grammar_data()
    poison = result["root_control"]["cases"][SCENARIOS.index("S19")]["security"]["poisoned_parent"]
    poison["surface_reads"]["results"][1] = copy.deepcopy(poison["surface_reads"]["results"][0])
    _refresh_read_aggregates(poison, "results")
    assert gate.brain_composed_native_findings(result, inputs, RUN)


@pytest.mark.parametrize(
    "writer_index", range(5), ids=["root", "attestd", "core", "runner", "attacker"]
)
def test_core_cancel_requires_every_actual_log_writer_once(writer_index: int) -> None:
    result, inputs = _grammar_data()
    poison = result["root_control"]["cases"][SCENARIOS.index("S19")]["security"]["poisoned_parent"]
    del poison["surface_reads"]["logs"][writer_index]
    _refresh_read_aggregates(poison, "logs")
    assert gate.brain_composed_native_findings(result, inputs, RUN)


@pytest.mark.parametrize("scenario", ["S01", "S16", "S19", "S22"])
def test_log_writer_count_cannot_hide_a_missing_source_with_a_duplicate(scenario: str) -> None:
    result, inputs = _grammar_data()
    poison = result["root_control"]["cases"][SCENARIOS.index(scenario)]["security"][
        "poisoned_parent"
    ]
    logs = poison["surface_reads"]["logs"]
    logs[-1] = copy.deepcopy(logs[0])
    _refresh_read_aggregates(poison, "logs")
    assert gate.brain_composed_native_findings(result, inputs, RUN)


@pytest.mark.parametrize("scenario", ["S11", "S25"])
def test_status_stdin_has_a_real_empty_eof_read(scenario: str) -> None:
    result, inputs = _grammar_data()
    case = result["root_control"]["cases"][SCENARIOS.index(scenario)]
    poison = case["security"]["poisoned_parent"]
    row = poison["surface_reads"]["stdin"][0]
    assert row["bytes"] == 0
    assert row["sha256"] == case["observation"]["stdin_sha256"] == hashlib.sha256(b"").hexdigest()
    assert row["reader_uid"] == 1101
    assert row["reader_pid"] == case["observation"]["pid"]
    assert poison["unobserved_surfaces"] == []
    assert gate.brain_composed_native_findings(result, inputs, RUN) == []
    poison["surface_reads"]["stdin"] = []
    # Empty data is a real read; an absent read has no native reader or time witness.
    assert gate.brain_composed_native_findings(result, inputs, RUN)


def test_ordinary_stdin_cannot_borrow_the_status_empty_eof_rule() -> None:
    result, inputs = _grammar_data()
    case = result["root_control"]["cases"][0]
    poison = case["security"]["poisoned_parent"]
    row = poison["surface_reads"]["stdin"][0]
    row.update(bytes=0, sha256=hashlib.sha256(b"").hexdigest())
    case["observation"]["stdin_sha256"] = row["sha256"]
    _refresh_read_aggregates(poison, "stdin")
    assert gate.brain_composed_native_findings(result, inputs, RUN)


@pytest.mark.parametrize("scenario", ["S16", "S22"])
@pytest.mark.parametrize("error", [errno.EPERM, errno.ENOENT, errno.ESRCH])
def test_nonexecuted_cli_routes_still_require_live_runner_open_eacces(
    scenario: str, error: int
) -> None:
    result, inputs = _grammar_data()
    case = result["root_control"]["cases"][SCENARIOS.index(scenario)]
    case["security"]["proc_probe"]["attempts"][0]["errno"] = error
    assert gate.brain_composed_native_findings(result, inputs, RUN)


def test_exec_failure_does_not_accept_an_image_exit_or_cli_observation() -> None:
    result, inputs = _grammar_data()
    cases = result["root_control"]["cases"]
    case = cases[SCENARIOS.index("S22")]
    case["image_exit"] = copy.deepcopy(cases[0]["image_exit"])
    assert gate.brain_composed_native_findings(result, inputs, RUN)
    del case["image_exit"]
    case["observation"] = copy.deepcopy(cases[0]["observation"])
    assert gate.brain_composed_native_findings(result, inputs, RUN)


@pytest.mark.parametrize("scenario", ["S16", "S19", "S22"])
@pytest.mark.parametrize("same_birth", [True, False], ids=["same-birth", "different-birth"])
def test_global_attacker_identity_is_unique_even_with_all_local_reads_rebound(
    scenario: str, same_birth: bool
) -> None:
    result, inputs = _grammar_data()
    cases = result["root_control"]["cases"]
    previous = cases[0]["security"]["proc_probe"]["attacker"]
    case = cases[SCENARIOS.index(scenario)]
    attacker = case["security"]["proc_probe"]["attacker"]
    old_pid = attacker["pid"]
    attacker.update(pid=previous["pid"], start_ticks=previous["start_ticks"] + (not same_birth))
    poison = case["security"]["poisoned_parent"]
    for row in poison["surface_reads"]["logs"]:
        if row["source_pid"] == old_pid:
            row["source_pid"] = attacker["pid"]
    _refresh_read_aggregates(poison, "logs")
    assert gate.brain_composed_native_findings(result, inputs, RUN)


@pytest.mark.parametrize("case_index", range(4))
def test_signin_external_receipt_requires_actual_writes_cleanup_and_no_account_credit(
    case_index: int,
) -> None:
    result, inputs = _grammar_data()
    case = result["root_control"]["signin_cases"][case_index]
    assert gate.brain_composed_native_findings(result, inputs, RUN) == []
    case["runner"]["canary_or_account_ready"] = True
    assert gate.brain_composed_native_findings(result, inputs, RUN)


@pytest.mark.parametrize("form_index", range(3))
def test_audit_external_receipt_requires_real_negative_no_fd_or_bytes(form_index: int) -> None:
    result, inputs = _grammar_data()
    proof = result["root_control"]["cases"][0]["credential_audit"][0]["negative_attempts"][
        form_index
    ]
    proof["returned_fd"] = True
    assert gate.brain_composed_native_findings(result, inputs, RUN)


def _ttl_grammar_data() -> tuple[dict[str, Any], dict[str, Any]]:
    """External parser DATA only; never timer/kill/native evidence."""
    result, inputs = _grammar_data()
    report = result["root_control"]
    report.pop("process_control_ids")
    report.pop("process_controls")
    report.update(
        format="linux-gate.root-control.brain-b6-signin-ttl.v1",
        case=gate.BRAIN_SIGNIN_TTL_NATIVE_CASE,
        scenarios=[],
        cases=[],
        signin_scenarios=["SIGNIN_TTL"],
        signin_cases=[_signin_grammar_data("SIGNIN_TTL", 8)],
        ttl_contract={
            "ttl_ms": 900000,
            "idle_ms": 600000,
            "timing_divisor": 10000,
            "effective_ttl_ms": 90000,
            "effective_idle_ms": 60000,
            "heartbeat_ms": 6000,
            "root_seconds": 1200,
            "default_root_seconds": 180,
            "functional_wait_ms": 90000,
            "clock": "REAL_MONOTONIC",
            "separate_closed_subject": True,
        },
    )
    return result, inputs


def test_separate_ttl_selector_is_only_test2_b_without_args_or_numeric_budget() -> None:
    job = gate.RouterJob(
        "pytest", "B", root_control=gate.BRAIN_SIGNIN_TTL_NATIVE_CASE, target="test2"
    )
    assert job.step == "root-control-brain-b6-signin-ttl"
    with pytest.raises(gate.UsageError):
        gate.RouterJob(
            "pytest", "A", root_control=gate.BRAIN_SIGNIN_TTL_NATIVE_CASE, target="test2"
        )
    with pytest.raises(gate.UsageError):
        gate.RouterJob("pytest", "B", root_control=gate.BRAIN_SIGNIN_TTL_NATIVE_CASE, target="test")
    with pytest.raises(gate.UsageError):
        gate.RouterJob(
            "pytest",
            "B",
            ("tests/unit",),
            root_control=gate.BRAIN_SIGNIN_TTL_NATIVE_CASE,
            target="test2",
        )
    with pytest.raises(gate.UsageError):
        gate.root_role_start_command(RUN, "a" * 64, 1, 2, case="1200")


def test_ttl_external_grammar_distinguishes_actual_subject_from_basic180() -> None:
    result, inputs = _ttl_grammar_data()
    assert gate.brain_signin_ttl_native_findings(result, inputs, RUN) == []
    assert gate.brain_composed_native_findings(result, inputs, RUN)
    result["root_control"]["signin_cases"][0]["signin_pty"]["ttl_subject"]["ttl_ms"] = 1000
    assert gate.brain_signin_ttl_native_findings(result, inputs, RUN)


def test_ttl_external_grammar_requires_subject_cleanup_clocks_not_late_read_only() -> None:
    result, inputs = _ttl_grammar_data()
    subject = result["root_control"]["signin_cases"][0]["signin_pty"]["ttl_subject"]
    subject["close_started_mono_ns"] -= 400_000_000_000
    assert gate.brain_signin_ttl_native_findings(result, inputs, RUN)


def test_external_process_controls_require_real_orphan_reap_and_capped_stderr_facts() -> None:
    result, inputs = _grammar_data()
    assert gate.brain_composed_native_findings(result, inputs, RUN) == []
    result["root_control"]["process_controls"][0]["grandchild_cleanup"]["sweep"]["proc_absence"] = (
        "REFUSED"
    )
    assert gate.brain_composed_native_findings(result, inputs, RUN)


def test_external_stderr_attempt_does_not_claim_ten_mib_written() -> None:
    result, inputs = _grammar_data()
    result["root_control"]["process_controls"][1]["stderr_flood"]["writer_total_bytes"] = (
        10 * 1024 * 1024
    )
    assert gate.brain_composed_native_findings(result, inputs, RUN)


def test_external_s20_requires_original_five_second_escalation() -> None:
    result, inputs = _grammar_data()
    cell = next(row for row in result["root_control"]["cases"] if row["scenario"] == "S20")
    cell["term_escalation"]["term_to_kill_ns"] = 0
    assert gate.brain_composed_native_findings(result, inputs, RUN)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("timing_divisor", 1000),
        ("timing_divisor", True),
        ("effective_ttl_ms", 900000),
        ("effective_idle_ms", 600000),
        ("ttl_ms", 90000),
        ("idle_ms", 60000),
    ],
)
def test_closed_ttl_judge_refuses_mismatched_actual_conversion(field: str, value: object) -> None:
    result, inputs = _ttl_grammar_data()
    subject = result["root_control"]["signin_cases"][0]["signin_pty"]["ttl_subject"]
    subject[field] = value
    assert gate.brain_signin_ttl_native_findings(result, inputs, RUN)


@pytest.mark.parametrize("field", ["heartbeat_ms", "heartbeat_writes"])
def test_closed_ttl_judge_refuses_wrong_fake_heartbeat(field: str) -> None:
    result, inputs = _ttl_grammar_data()
    result["root_control"]["signin_cases"][0]["observation"][field] = 60000
    assert gate.brain_signin_ttl_native_findings(result, inputs, RUN)


def test_closed_ttl_judge_refuses_idle_expiry_disguised_as_ttl() -> None:
    result, inputs = _ttl_grammar_data()
    subject = result["root_control"]["signin_cases"][0]["signin_pty"]["ttl_subject"]
    subject["read_windows"] = subject["read_windows"][:1]
    assert gate.brain_signin_ttl_native_findings(result, inputs, RUN)


@pytest.fixture
def closed_ttl_case() -> signin_controls.SignInCase:
    """Public fixture DATA for conversion restoration, without a process/account operation."""
    table = profiles()
    profile = table.for_peer(1131)
    binding = AccountBinding("public-fixture", profile.provider, profile.cli_uid, "/unused")
    return signin_controls.SignInCase(
        "SIGNIN_TTL", table, binding, Path("/unused-observation"), Path("/unused-tree")
    )


@pytest.mark.parametrize("failure", [None, RuntimeError, asyncio.CancelledError])
def test_closed_ttl_conversion_restores_on_success_setup_error_and_cancellation(
    closed_ttl_case: signin_controls.SignInCase,
    monkeypatch: pytest.MonkeyPatch,
    failure: type[BaseException] | None,
) -> None:
    monkeypatch.setattr(signin_controls.os, "getresuid", lambda: (1120, 1120, 1120))
    original = signin._MILLISECONDS

    def subject() -> None:
        with signin_controls.signin_timing(closed_ttl_case):
            profile = closed_ttl_case.profiles.for_peer(1131)
            assert profile.login is not None
            assert (profile.login.ttl_ms, profile.login.idle_ms) == (900000, 600000)
            assert profile.login.ttl_ms / signin._MILLISECONDS == 90
            assert profile.login.idle_ms / signin._MILLISECONDS == 60
            if failure is not None:
                raise failure()

    if failure is None:
        subject()
    else:
        with pytest.raises(failure):
            subject()
    assert original == signin._MILLISECONDS


def test_other_signin_subjects_cannot_enter_the_short_timing_profile(
    closed_ttl_case: signin_controls.SignInCase, monkeypatch: pytest.MonkeyPatch
) -> None:
    from dataclasses import replace  # noqa: PLC0415 -- Fixture-only scenario variant.

    monkeypatch.setattr(signin_controls.os, "getresuid", lambda: (1131, 1131, 1131))
    for scenario in signin_controls.SIGNIN_SCENARIOS:
        case = replace(closed_ttl_case, scenario=scenario)
        with signin_controls.signin_timing(case):
            assert signin._MILLISECONDS == 1000
            assert signin_controls.signin_ttl_ms(case) == 900000
    with pytest.raises(AssertionError), signin_controls.signin_timing(closed_ttl_case):
        pass
    assert signin._MILLISECONDS == 1000
