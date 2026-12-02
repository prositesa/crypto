"""Closed Gate DATA controls; these fixtures establish no native execution fact."""

from __future__ import annotations

import ast
import copy
import errno
import hashlib
import os
from types import SimpleNamespace
from typing import Any

import pytest
from scripts import linux_gate as gate

CASE = "p6-native-activation-calibration"
RUN = "calibration--role-" + "a" * 32
BOOT = "12345678-1234-1234-1234-123456789abc"


def _timing(cycle: str, *, setup: bool = False) -> dict[str, Any]:
    stages = (
        ["TLS_INIT", "EXPORT_APPROVAL_INITIALIZE"]
        if setup
        else [
            *(["BUILD_INITIAL", "RETIRE_BUILD_INITIAL"] if cycle == "COLD" else []),
            "BUILD_CHECK_SLOT",
            "RETIRE_BUILD_CHECK_SLOT",
            "START_CHECK",
            "EXPORT_SERVICE",
            "EXPORT_SERVICE",
            "EXPORT_PUBLISH",
            "RETIRE_EXPORT_PUBLISH",
            "RETIRE_EXPORT_FDS",
            "RETIRE_WEB",
        ]
    )
    began = (50 if setup else 10) + (0 if cycle == "COLD" else 200)
    operation = ("b" if cycle == "COLD" else "d") * 32
    return {
        "format": "trader.sbox.timing-observations.v1",
        "source_reference": "1" * 40,
        "run_reference": RUN,
        "load_reference": RUN + ":" + cycle + (":setup-load" if setup else ":activation-load"),
        "boot_reference": BOOT,
        "records": [
            {
                "operation": ("c" * 32 if setup and ordinal else operation),
                "ordinal": ordinal,
                "stage": stage,
                "start_ns": began + ordinal,
                "end_ns": began + ordinal + 10,
                "elapsed_ns": 10,
                "completed": setup or stage != "EXPORT_SERVICE" or ordinal != stages.index(stage),
                "error_category": None,
            }
            for ordinal, stage in enumerate(stages)
        ],
        "faults": [],
        "dropped": 0,
        "next_ordinal": len(stages),
    }


def _cycle(cycle: str) -> dict[str, Any]:
    return {
        "cycle": cycle,
        "activation": {
            "format": "trader.sbox.calibration-observation.v1",
            "source_head": "1" * 40,
            "run": RUN,
            "operation": ("b" if cycle == "COLD" else "d") * 32,
            "root_pid": 321,
            "root_uid": [0, 0, 0],
            "root_gid": [0, 0, 0],
            "child_pid": 441 if cycle == "COLD" else 442,
            "child_start_ticks": 12345,
            "machine": "aarch64",
            "clock": "CLOCK_MONOTONIC",
            "boot_before": BOOT,
            "boot_after": BOOT,
            "window_started_ns": 1,
            "started_ns": 1 if cycle == "COLD" else 201,
            "deadline_ns": 400,
            "ended_ns": 100 if cycle == "COLD" else 300,
            "load_scope": "kernel_getloadavg",
            "load_before": [0.1, 0.2, 0.3],
            "load_after": [0.2, 0.3, 0.4],
            "load_reference": RUN + ":" + cycle + ":activation-load",
            "timing": _timing(cycle),
            "native_exit": 0,
            "operation_failed": False,
            "keys_closed": True,
            "activation_resources_retired": True,
            "production_timing_accepted": False,
        },
        "setup_timing": _timing(cycle, setup=True),
        "setup_loads": [
            {"operation": operation, "before": [0.1, 0.2, 0.3], "after": [0.2, 0.3, 0.4]}
            for operation in ("TLS_INIT", "EXPORT_APPROVAL_INITIALIZE")
        ],
        "completed_operations": [
            "INIT" if cycle == "COLD" else "FINALIZED_WARM",
            "TLS",
            "APPROVAL",
        ],
        "controller_retired": True,
    }


def _result() -> tuple[dict[str, Any], dict[str, Any]]:
    filesystem = {
        "dev": 7,
        "fsid": 91,
        "filesystem": "ext4",
        "backing_source": "/dev/example",
        "super_options": "rw",
        "mount_id": "34",
        "mount_device": "8:1",
        "mount_options": "rw",
        "statvfs_flags": 4096,
    }
    receipt = {
        "format": "trader.sbox.activation-calibration.v1",
        "cycles": [_cycle("COLD"), _cycle("WARM")],
        "key_intake_closed": True,
        "namespace": {
            "before": [4, 10],
            "after": [4, 11],
            "private_mounts": ["/data", "/data/sb", "/run"],
            "storage_context": {
                **{
                    name: dict(filesystem)
                    for name in ("original_data", "owned_data", "original_runtime", "owned_runtime")
                },
                "data_parent": "ROLE_TMP",
                "data_identity": [7, 98],
                "runtime_identity": [7, 99],
                "matching_filesystem": True,
                "nvme_equivalence_claimed": False,
                "foreign_payload_accessed": False,
            },
            "tmp_filesystem_unchanged": True,
            "foreign_payload_accessed": False,
        },
        "namespace_cleanup": "RETIRED_AFTER_OWNED_DESCENDANTS",
        "production_timing_accepted": False,
    }
    inputs = {
        "head": "1" * 40,
        "source_sha256": "2" * 64,
        "source_files": 190,
        "package_files": 30,
    }
    report = {
        "format": "linux-gate.root-control.p6-native-activation-calibration.v1",
        "case": CASE,
        "root_uid": [0, 0, 0],
        "root_gid": [0, 0, 0],
        "root_pid": 123,
        "machine": "aarch64",
        "python_version": "3.14.8",
        "source_head": inputs["head"],
        "source_sha256": inputs["source_sha256"],
        "source_files": 190,
        "package_files": 30,
        "payload_files": 7,
        "source_before_after_held": True,
        "cleanup": "COMPLETE",
        "removed_prefixes": [
            "/run/trader-image-control",
            "/run/sbox-local",
            "/opt/sbox-bootstrap",
            "/opt/bootstrap",
            "/opt/wheels",
            "/usr/local/lib/trader-vps",
        ],
        "runtime_fixture_precreated": True,
        "product_runtime_creation_accepted": False,
        "slot_or_initialization_accepted": False,
        "final_arm_image_accepted": False,
        "calibration": receipt,
        "calibration_storage_retired": True,
    }
    return {
        "machine": "aarch64",
        "complete": True,
        "root_control": report,
        "root_control_source": {
            name: hashlib.sha256((gate.ROOT / "scripts" / name).read_bytes()).hexdigest()
            for name in ("linux_gate.py", "linux_si9_root_control.py")
        },
        "steps": {name: {"exit": 0} for name in ("snapshot", "root-control", "snapshot-after")},
    }, inputs


def test_case_is_closed_b_test_only_and_uses_original_role_timer() -> None:
    job = gate.RouterJob("pytest", leg="B", target="test", root_control=CASE)
    assert job.step == "root-control-p6-native-activation-calibration"
    assert CASE in gate._ROOT_ROLE_CASES
    for changes in (
        {"leg": "A"},
        {"target": "test2"},
        {"target": "test3"},
        {"args": ("tests/unit",)},
        {"mode": "legs"},
    ):
        options: dict[str, Any] = {
            "mode": "pytest",
            "leg": "B",
            "target": "test",
            "root_control": CASE,
            **changes,
        }
        with pytest.raises(gate.UsageError):
            gate.RouterJob(**options)
    arguments = gate._parser().parse_args(
        [
            "router-pytest",
            "--leg",
            "B",
            "--target",
            "test",
            "--root-control",
            CASE,
        ]
    )
    assert arguments.root_control == CASE
    # This case takes the original empty-purpose 180-second branch, not IMAGE/TTL ceilings.
    tree = ast.parse(gate._ROOT_ROLE_START)
    assignment = next(
        node
        for node in tree.body
        if isinstance(node, ast.Assign)
        and any(isinstance(name, ast.Name) and name.id == "role_seconds" for name in node.targets)
    )
    assert isinstance(assignment.value, ast.IfExp)
    assert isinstance(assignment.value.orelse, ast.IfExp)
    assert isinstance(assignment.value.orelse.orelse, ast.Constant)
    assert assignment.value.orelse.orelse.value == 180
    compile(gate._ROOT_ROLE_START, "<original-role-bootstrap>", "exec")


def test_exact_complete_calibration_diagnostic_keeps_all_acceptance_false() -> None:
    result, inputs = _result()
    original = copy.deepcopy(result)
    assert gate.root_role_findings(result, inputs, calibration=True, run=RUN) == []
    assert result == original
    assert result["root_control"]["calibration"]["production_timing_accepted"] is False
    assert gate.root_role_findings(result, inputs)
    assert gate.root_role_findings(result, inputs, metadata=True, calibration=True, run=RUN)
    result["root_control"]["calibration"]["namespace"]["storage_context"]["data_parent"] = (
        "ORIGINAL_DATA"
    )
    assert gate.root_role_findings(result, inputs, calibration=True, run=RUN) == []
    warm = result["root_control"]["calibration"]["cycles"][1]["activation"]
    warm["child_pid"] = 441
    warm["child_start_ticks"] = 12346
    assert gate.root_role_findings(result, inputs, calibration=True, run=RUN) == []


@pytest.mark.parametrize(
    ("path", "bad"),
    [
        (("calibration_storage_retired",), False),
        (("source_before_after_held",), False),
        (("calibration", "cycles", 0, "controller_retired"), False),
        (("calibration", "namespace_cleanup"), "PENDING_OWNED_DESCENDANT_RETIREMENT"),
        (("calibration", "production_timing_accepted"), True),
        (("calibration", "cycles", 0, "activation", "source_head"), "9" * 40),
        (("calibration", "cycles", 0, "activation", "run"), "other--role-" + "a" * 32),
        (
            ("calibration", "cycles", 0, "activation", "boot_after"),
            "87654321-1234-1234-1234-123456789abc",
        ),
        (("calibration", "cycles", 0, "activation", "ended_ns"), 400),
        (("calibration", "cycles", 0, "activation", "native_exit"), True),
        (("calibration", "cycles", 0, "activation", "root_uid"), [False, False, False]),
        (("calibration", "cycles", 0, "activation", "activation_resources_retired"), False),
        (("calibration", "cycles", 0, "activation", "keys_closed"), False),
        (("calibration", "cycles", 0, "activation", "load_before"), [float("nan"), 0, 0]),
        (("calibration", "cycles", 0, "activation", "timing", "faults"), ["CLOCK_FAILED"]),
        (("calibration", "cycles", 0, "activation", "timing", "dropped"), 1),
        (("calibration", "cycles", 0, "activation", "timing", "next_ordinal"), 12),
        (("calibration", "namespace", "after"), [4, 10]),
        (("calibration", "namespace", "tmp_filesystem_unchanged"), False),
        (("calibration", "namespace", "foreign_payload_accessed"), True),
        (("calibration", "namespace", "storage_context", "nvme_equivalence_claimed"), True),
        (("calibration", "namespace", "storage_context", "owned_data", "fsid"), 92),
        (
            ("calibration", "namespace", "storage_context", "owned_runtime", "backing_source"),
            "tmpfs",
        ),
        (("calibration", "namespace", "storage_context", "data_identity"), [8, 98]),
        (("calibration", "cycles", 0, "setup_timing", "boot_reference"), "wrong-boot"),
        (("calibration", "cycles", 0, "setup_loads"), [[0, 0, 0]]),
    ],
)
def test_malformed_or_unretired_native_receipt_is_not_a_calibration(
    path: tuple[str | int, ...],
    bad: object,
) -> None:
    result, inputs = _result()
    target = result["root_control"]
    for name in path[:-1]:
        target = target[name]
    target[path[-1]] = bad
    assert gate.root_role_findings(result, inputs, calibration=True, run=RUN)


@pytest.mark.parametrize(
    ("field", "bad"),
    [
        ("completed", False),
        ("elapsed_ns", 9),
        ("ordinal", True),
        ("operation", "d" * 32),
        ("error_category", "OSError"),
        ("stage", "CALLER_READY"),
    ],
)
def test_actual_completed_stage_and_elapsed_binding_are_required(field: str, bad: object) -> None:
    result, inputs = _result()
    result["root_control"]["calibration"]["cycles"][0]["activation"]["timing"]["records"][0][
        field
    ] = bad
    assert gate.root_role_findings(result, inputs, calibration=True, run=RUN)


def test_missing_stage_and_extra_receipt_field_are_refused() -> None:
    result, inputs = _result()
    timing = result["root_control"]["calibration"]["cycles"][0]["activation"]["timing"]
    timing["records"].pop()
    timing["next_ordinal"] -= 1
    assert gate.root_role_findings(result, inputs, calibration=True, run=RUN)
    result, inputs = _result()
    result["root_control"]["calibration"]["ready"] = True
    assert gate.root_role_findings(result, inputs, calibration=True, run=RUN)


@pytest.mark.parametrize(
    ("field", "bad"),
    [
        ("deadline_ns", 401),
        ("window_started_ns", 2),
        ("root_pid", 322),
        ("child_pid", 441),
        ("started_ns", 90),
    ],
)
def test_warm_cycle_cannot_renew_window_or_reuse_cold_child(field: str, bad: object) -> None:
    result, inputs = _result()
    result["root_control"]["calibration"]["cycles"][1]["activation"][field] = bad
    assert gate.root_role_findings(result, inputs, calibration=True, run=RUN)


def test_both_cycles_tls_and_key_intake_retirement_are_required() -> None:
    result, inputs = _result()
    result["root_control"]["calibration"]["cycles"].pop()
    assert gate.root_role_findings(result, inputs, calibration=True, run=RUN)
    result, inputs = _result()
    result["root_control"]["calibration"]["key_intake_closed"] = False
    assert gate.root_role_findings(result, inputs, calibration=True, run=RUN)
    result, inputs = _result()
    timing = result["root_control"]["calibration"]["cycles"][1]["setup_timing"]
    timing["records"][0]["completed"] = False
    assert gate.root_role_findings(result, inputs, calibration=True, run=RUN)


def test_case_checks_storage_before_retiring_original_fence(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    order: list[str] = []
    module: Any = SimpleNamespace(
        run_p6_native_activation_calibration=lambda: {"calibration_storage_retired": True}
    )
    scope: Any = SimpleNamespace()
    fence: Any = SimpleNamespace(
        retire=lambda actual: order.append("retire") if actual is scope else None
    )
    monkeypatch.setattr(
        gate,
        "_p6_activation_calibration_prefix_absence",
        lambda actual: order.append("absence") if actual is scope else None,
    )
    assert gate._root_role_case(module, CASE, fence, scope) == {"calibration_storage_retired": True}
    assert order == ["absence", "retire"]
    module.run_p6_native_activation_calibration = lambda: {"calibration_storage_retired": False}
    with pytest.raises(gate.InfraError, match="storage retirement"):
        gate._root_role_case(module, CASE, fence, scope)
    assert order == ["absence", "retire"]


@pytest.mark.parametrize("observation", ["present", "denied", "absent"])
def test_nonce_absence_uses_only_nofollow_metadata_and_preserves_denial(
    monkeypatch: pytest.MonkeyPatch,
    observation: str,
) -> None:
    opened: list[tuple[str, int, dict[str, int]]] = []
    closed: list[int] = []
    names: list[tuple[str, int, bool]] = []

    def opening(name: str, flags: int, **kwargs: int) -> int:
        opened.append((name, flags, kwargs))
        return len(opened) + 10

    def metadata(name: str, *, dir_fd: int, follow_symlinks: bool) -> None:
        names.append((name, dir_fd, follow_symlinks))
        if observation == "denied":
            raise PermissionError(errno.EACCES, "public metadata unavailable")
        if observation == "absent":
            raise FileNotFoundError(errno.ENOENT, "absent")

    monkeypatch.setattr(os, "open", opening)
    monkeypatch.setattr(os, "fstat", lambda _: SimpleNamespace(st_mode=0o40700, st_uid=0, st_gid=0))
    monkeypatch.setattr(os, "stat", metadata)
    monkeypatch.setattr(os, "close", closed.append)
    scope: Any = SimpleNamespace(run=RUN, directory=8, verify=lambda: None)
    if observation == "absent":
        gate._p6_activation_calibration_prefix_absence(scope)
        assert [item[0] for item in opened] == ["tmp", "/data", "/run"]
        assert opened[0][2] == {"dir_fd": 8}
    else:
        expected = PermissionError if observation == "denied" else gate.InfraError
        with pytest.raises(expected):
            gate._p6_activation_calibration_prefix_absence(scope)
    assert all(flags & os.O_NOFOLLOW and flags & os.O_DIRECTORY for _, flags, _ in opened)
    assert all(follow is False and name.endswith("a" * 32) for name, _, follow in names)
    assert closed == list(reversed(range(11, 11 + len(opened))))
