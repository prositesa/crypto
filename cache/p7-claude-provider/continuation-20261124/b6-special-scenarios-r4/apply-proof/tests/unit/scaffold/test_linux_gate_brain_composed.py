"""Closed B6 courier controls; synthetic receipt DATA is never native execution proof."""

from __future__ import annotations

import copy
import hashlib
import stat
from typing import Any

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
                    "stdin_sha256": "5" * 64,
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
        "format": "linux-gate.root-control.brain-b6-composed.v3",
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


def test_receipt_grammar_distinguishes_the_twenty_six_original_paths() -> None:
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
