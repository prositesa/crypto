"""Closed witness controls only; synthetic report DATA is never native server evidence."""

from __future__ import annotations

import hashlib
import os
from copy import deepcopy
from types import ModuleType, SimpleNamespace
from typing import TYPE_CHECKING, cast

import pytest
from scripts import linux_cli_install_control as control
from scripts import linux_gate as gate

if TYPE_CHECKING:
    from ctypes import CDLL
    from pathlib import Path


def _report() -> tuple[dict[str, object], dict[str, object], dict[str, str]]:
    inputs: dict[str, object] = {"head": "a" * 40, "source_sha256": "b" * 64, "source_files": 9}
    pins = {
        "linux_gate.py": "c" * 64,
        "linux_si9_root_control.py": "d" * 64,
        "linux_cli_install_control.py": "e" * 64,
    }
    report: dict[str, object] = {
        "format": "linux-gate.root-control.ollama-private-server.v1",
        "case": "ollama-private-server-0.40.3",
        "source_head": "a" * 40,
        "source_sha256": "b" * 64,
        "source_files": 9,
        "bundle_sha256": "2c745dec4cd7f325c838023d439f2037a5fe74bd008e510cbca0fc68e362d8ce",
        "bundle_bytes": 18631274,
        "tar_sha256": "bee5b1475bf3e136600444a54dc5fc52c3422fd5fa45eb65317ddf612a1796ef",
        "private_tree_sha256": "7ca8fb9c124681eaa3f44aefe5bec647e63b32682c619f40179bc22c5a81f5bb",
        "observed_server_version": "0.40.3",
        "server_uid": 1109,
        "server_executed": True,
        "cli_version_observation": {
            "format": "ollama.private-cli-version.v1",
            "pid": 701,
            "start_ticks": 12345,
            "uid": 1109,
            "observed_cli_version": "0.40.3",
            "validated_version_line_sha256": hashlib.sha256(
                b"Warning: client version is 0.40.3\n"
            ).hexdigest(),
            "wait_status": 0,
            "pidfd_terminal": True,
            "reaped": True,
        },
        "same_owned_process_socket_version": True,
        "mount_namespace_changed": True,
        "parent_mount_and_data_unchanged": True,
        "server_and_descendants_reaped": True,
        "private_mounts_unmounted": True,
        "cleanup": "COMPLETE",
        "machine": "aarch64",
        "python_version": "3.14.8",
        "installed": False,
        "activated": False,
        "models_loaded": False,
        "model_executed": False,
        "ai_available": False,
        "phase_accepted": False,
        "observation": {
            "pid": 500,
            "start_ticks": 1000,
            "uid": 1109,
            "binary_identity": [1, 2, 33005, 0, 0, 1, 27537032, 4, 5],
            "tree_sha256": "7ca8fb9c124681eaa3f44aefe5bec647e63b32682c619f40179bc22c5a81f5bb",
            "expected_installed_version": "0.40.3",
            "observed_server_version": "0.40.3",
            "listener_inode": 200,
            "connection_inode": 201,
            "cgroup_membership": [],
            "cgroup_identity": [1, 3, 16749, 0, 0],
            "measured_mono_ns": 1000000000,
        },
    }
    return (
        {
            "complete": True,
            "machine": "aarch64",
            "root_control": report,
            "root_control_source": pins,
            "steps": {name: {"exit": 0} for name in ("snapshot", "root-control", "snapshot-after")},
        },
        inputs,
        pins,
    )


def _payload() -> dict[str, object]:
    source = dict.fromkeys(control.OLLAMA_SERVER_MODULES.values(), "a" * 64)
    return {
        "format": "linux-gate.ollama-private-server-payload.v1",
        "head": "b" * 40,
        "source_archive_sha256": "c" * 64,
        "source_files": source,
        "source_sha256": hashlib.sha256(control.canonical(source)).hexdigest(),
        "artifacts": {
            "ollama-0.40.3-cpu.bundle.tar.gz": {
                "sha256": "2c745dec4cd7f325c838023d439f2037a5fe74bd008e510cbca0fc68e362d8ce",
                "size": 18631274,
            }
        },
    }


def test_explicit_case_is_test3_b_and_not_an_old_family_default() -> None:
    job = gate.RouterJob("pytest", leg="B", target="test3", root_control=control.OLLAMA_SERVER_CASE)
    assert job.step == "root-control-ollama-private-server-0.40.3"
    assert control.OLLAMA_SERVER_CASE not in gate._PUBLIC_NATIVE_CASES
    assert (
        gate.RouterJob("pytest", leg="B", target="test", root_control="cli-installed").root_control
        == "cli-installed"
    )
    assert (
        gate.RouterJob(
            "pytest", leg="B", target="test3", root_control="grok-private-tree-1.0.52"
        ).root_control
        == "grok-private-tree-1.0.52"
    )


@pytest.mark.parametrize(
    ("leg", "target", "args"),
    [
        ("A", "test3", ()),
        ("B", "test", ()),
        ("B", "test2", ()),
        ("B", "test4", ()),
        ("B", "test5", ()),
        ("B", "test6", ()),
        ("B", "test7", ()),
        ("B", "test3", ("tests/unit/example.py",)),
    ],
)
def test_case_rejects_other_legs_targets_and_any_selector(
    leg: str, target: str, args: tuple[str, ...]
) -> None:
    with pytest.raises(gate.UsageError):
        gate.RouterJob(
            "pytest", leg=leg, target=target, args=args, root_control=control.OLLAMA_SERVER_CASE
        )


def test_fixed_courier_reads_only_the_original_cpu_bundle(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    data = b"unit CPU bundle"
    monkeypatch.setattr(control, "OLLAMA_SERVER_BUNDLE_BYTES", len(data))
    monkeypatch.setattr(control, "OLLAMA_SERVER_BUNDLE_SHA256", hashlib.sha256(data).hexdigest())
    calls: list[tuple[Path, int]] = []

    def read(path: Path, maximum: int) -> bytes:
        calls.append((path, maximum))
        return data

    source = dict.fromkeys(control.OLLAMA_SERVER_MODULES.values(), b"unit source")
    assert control.ollama_server_fresh_artifacts(source, tmp_path, read=read) == {
        "ollama-0.40.3-cpu.bundle.tar.gz": data
    }
    assert calls == [
        (tmp_path / "p8-cli-artifacts/ollama-0.40.3/cpu-bundles-22787/build-1.tar.gz", len(data))
    ]
    with pytest.raises(RuntimeError, match=r"^CLI_NATIVE_CONTROL_REFUSED$"):
        control.ollama_server_fresh_artifacts(source, tmp_path, read=lambda _path, _limit: b"bad")


def test_payload_has_one_closed_cpu_artifact_and_original_source_binding() -> None:
    document = _payload()
    assert control._ollama_server_payload(control.canonical(document)) == document


@pytest.mark.parametrize(
    "change", ["extra", "wrong_hash", "wrong_size", "float_size", "source", "format"]
)
def test_payload_refuses_unbound_or_extra_data(change: str) -> None:
    document = _payload()
    artifact = cast("dict[str, dict[str, object]]", document["artifacts"])
    row = artifact["ollama-0.40.3-cpu.bundle.tar.gz"]
    if change == "extra":
        artifact["other.tar.gz"] = dict(row)
    elif change == "wrong_hash":
        row["sha256"] = "f" * 64
    elif change == "wrong_size":
        row["size"] = 1
    elif change == "float_size":
        row["size"] = 18631274.0
    elif change == "source":
        document["source_sha256"] = "f" * 64
    else:
        document["format"] = "linux-gate.grok-private-tree-payload.v1"
    with pytest.raises(RuntimeError, match=r"^CLI_NATIVE_CONTROL_REFUSED$"):
        control._ollama_server_payload(control.canonical(document))


def test_finite_report_grammar_accepts_only_the_component_contract() -> None:
    result, inputs, pins = _report()
    assert control.ollama_server_findings(result, inputs, pins) == []


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("installed", True),
        ("activated", True),
        ("models_loaded", True),
        ("model_executed", True),
        ("ai_available", True),
        ("phase_accepted", True),
        ("private_mounts_unmounted", False),
        ("parent_mount_and_data_unchanged", False),
        ("server_uid", 1109.0),
        ("observed_server_version", "0.40.2"),
    ],
)
def test_finite_report_refuses_any_promotion_or_missing_retirement(
    name: str, value: object
) -> None:
    result, inputs, pins = _report()
    cast("dict[str, object]", result["root_control"])[name] = value
    assert control.ollama_server_findings(result, inputs, pins)


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("pid", True),
        ("uid", 0),
        ("start_ticks", 0),
        ("listener_inode", 0),
        ("observed_server_version", "0.40.2"),
        ("cgroup_identity", None),
        ("cgroup_membership", [".."]),
        ("binary_identity", [True, 1]),
    ],
)
def test_pair_requires_all_process_socket_version_and_cgroup_observations(
    name: str, value: object
) -> None:
    result, inputs, pins = _report()
    report = cast("dict[str, object]", result["root_control"])
    cast("dict[str, object]", report["observation"])[name] = value
    assert control.ollama_server_findings(result, inputs, pins)


def test_source_and_snapshot_after_must_be_the_same_completed_run() -> None:
    result, inputs, pins = _report()
    failed = deepcopy(result)
    cast("dict[str, dict[str, int]]", failed["steps"])["snapshot-after"]["exit"] = 1
    assert control.ollama_server_findings(failed, inputs, pins)
    other = dict(pins)
    other["linux_gate.py"] = "f" * 64
    assert control.ollama_server_findings(result, inputs, other)


def test_retirement_failure_keeps_owner_and_mounts_without_a_second_close(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[str] = []
    original = OSError(5, "unit owner close")
    cleanup = os.open("/dev/null", os.O_RDONLY | os.O_CLOEXEC)
    custody = ModuleType("unit_custody")
    monkeypatch.setattr(custody, "_role_containment_timer", lambda: cleanup, raising=False)
    monkeypatch.setattr(
        custody, "_role_close", lambda _fds: calls.append("child-close"), raising=False
    )

    class Descendants:
        def retire(self, _timer: int) -> None:
            calls.append("reaped")

    class Owner:
        def close(self) -> None:
            calls.append("owner-close")
            raise original

    install = ModuleType("unit_install")
    monkeypatch.setattr(
        install,
        "_private_ollama_retire",
        lambda *_args, **_kwargs: calls.append("unexpected-run-close"),
        raising=False,
    )
    mounts = [b"/data", b"/data/bin/ollama/0.40.3"]
    monkeypatch.setattr(
        control, "_ollama_unmount", lambda *_args: calls.append("unexpected-unmount")
    )
    errors = control._ollama_worker_retire(
        custody,
        install=install,
        descendants=Descendants(),
        child=None,
        owner=cast("control._WitnessOwner", Owner()),
        descriptor=object(),
        state=object(),
        library=cast("CDLL", None),
        mounts=mounts,
        primary=None,
    )
    assert errors == [original]
    assert calls == ["reaped", "owner-close"]
    assert mounts == [b"/data", b"/data/bin/ollama/0.40.3"]


def test_retirement_closes_once_after_reap_before_normal_reverse_unmount(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[str] = []
    cleanup = os.open("/dev/null", os.O_RDONLY | os.O_CLOEXEC)
    custody = ModuleType("unit_custody")
    monkeypatch.setattr(custody, "_role_containment_timer", lambda: cleanup, raising=False)
    monkeypatch.setattr(
        custody, "_role_close", lambda _fds: calls.append("child-close"), raising=False
    )
    descendants = SimpleNamespace(retire=lambda _timer: calls.append("reaped"))
    owner = SimpleNamespace(close=lambda: calls.append("owner-close"))
    install = ModuleType("unit_install")
    monkeypatch.setattr(
        install,
        "_private_ollama_retire",
        lambda *_args, **_kwargs: calls.append("unexpected-run-close"),
        raising=False,
    )
    mounts = [b"/data", b"/data/bin/ollama/0.40.3"]
    monkeypatch.setattr(control, "_ollama_unmount", lambda _lib, name: calls.append(name.decode()))
    errors = control._ollama_worker_retire(
        custody,
        install=install,
        descendants=descendants,
        child=None,
        owner=cast("control._WitnessOwner", owner),
        descriptor=object(),
        state=object(),
        library=cast("CDLL", None),
        mounts=mounts,
        primary=None,
    )
    assert errors == []
    assert calls == ["reaped", "owner-close", "/data/bin/ollama/0.40.3", "/data"]
    assert mounts == []


def test_closed_errors_keep_nested_causes_without_raw_vendor_or_home_text() -> None:
    first = RuntimeError("SERVER_SOCKET_OWNER")
    second = OSError(98, "foreign vendor HOME /private/unit-canary")
    encoded = control._ollama_closed_errors(BaseExceptionGroup("unit failures", [first, second]))
    assert encoded["exceptions"] == [
        {"type": "RuntimeError", "code": "SERVER_SOCKET_OWNER", "errno": None, "exceptions": []},
        {"type": "OSError", "code": None, "errno": 98, "exceptions": []},
    ]
    assert b"unit-canary" not in control.canonical(encoded)
