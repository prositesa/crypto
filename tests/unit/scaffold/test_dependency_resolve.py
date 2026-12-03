"""Closed BUILD dispatch and real owned resolver-process controls; no package install."""

from __future__ import annotations

import base64
import copy
import hashlib
import json
import os
import shutil
import subprocess
import sys
from pathlib import PurePosixPath, PureWindowsPath
from types import MappingProxyType
from typing import TYPE_CHECKING, Any

import pytest
from scripts import linux_gate as gate

if TYPE_CHECKING:
    from pathlib import Path


_IMAGE = "sha256:" + "a" * 64
_NATIVE_IMAGE = "routeros-config-sha256:" + "b" * 64
_CUTOFF = "2026-11-09T00:00:00Z"


def _plan() -> dict[str, Any]:
    return {
        "format": "linux-gate.dependency-plan.v1",
        "source_head": "1" * 40,
        "source_tree": "2" * 40,
        "arch": "x86_64",
        "target": "x86",
        "image": _IMAGE,
        "cutoff": _CUTOFF,
        "names": list(gate.DEPENDENCY_INPUTS),
        "inputs": dict.fromkeys(gate.DEPENDENCY_INPUTS, "3" * 64),
    }


@pytest.mark.parametrize("path_type", [PurePosixPath, PureWindowsPath])
def test_dependency_argv_preserves_fixed_linux_paths_on_each_host_path_type(
    path_type: type[PurePosixPath | PureWindowsPath],
) -> None:
    original = _plan()
    argv = gate._dependency_argv(
        path_type("/input"),
        path_type(gate.DEPENDENCY_CONTAINER_TMP),
        original,
        gate.CONTAINER_PATHS.python,
        keep_fds=(3,),
    )
    assert argv[5:7] == ["/input", gate.DEPENDENCY_CONTAINER_TMP]
    assert json.loads(argv[7]) == original
    assert json.loads(argv[8]) == [3]


def _result() -> dict[str, Any]:
    """Public codec fixture; physical acceptance is covered separately below."""
    locks = {
        "requirements.lock",
        "requirements-dev.lock",
        *(f"deps/locks/{name}.lock" for name in ("core", "dash", "shim", "harness", "ctl", "lab")),
    }
    document = {
        "format": 1,
        "arch": "x86_64",
        "python": "3.14.8",
        "pip": "26.2.1",
        "glibc": "2.41",
        "image": _IMAGE,
        "uploaded_prior_to": _CUTOFF,
        "group_extension": {"group": "lab"},
        "wheel_sources": [gate.DEPENDENCY_CPU_SOURCE],
        "locks": {name: {"pins": {"public-fixture": {"version": "1"}}} for name in locks},
    }
    raw = json.dumps(document).encode()
    return {
        "format": "linux-gate.dependency-resolve.v1",
        "qualification": "BUILD_DATA_ONLY",
        "pytest_leg_accepted": False,
        "phase_accepted": False,
        "plan": _plan(),
        "runtime": {"system": "linux", "machine": "x86_64", "python": "3.14.8", "glibc": "2.41"},
        "complete": True,
        "source_unchanged": True,
        "resolver": {
            **dict.fromkeys(
                (
                    "session_verified",
                    "reaped",
                    "group_empty",
                    "pipes_eof",
                    "pipes_closed",
                    "pidfd_closed",
                ),
                True,
            ),
            "exit": 0,
            "output_limit_hit": False,
            "stdout_b64": base64.b64encode(raw).decode(),
            "stdout_sha256": hashlib.sha256(raw).hexdigest(),
        },
    }


def test_x86_build_dispatch_never_builds_or_installs_the_unresolved_environment(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    observed: list[tuple[str, str, str]] = []

    def build(label: str, image: str, cutoff: str) -> int:
        observed.append((label, image, cutoff))
        return 0

    monkeypatch.setattr(gate, "dependency_x86_main", build)

    def refuse_image(*_args: object, **_kwargs: object) -> str:
        pytest.fail("unresolved dependencies must not enter ensure_image/install")

    monkeypatch.setattr(gate, "ensure_image", refuse_image)
    arguments = gate._parser().parse_args(
        [
            "dependency-resolve",
            "--label",
            "LAB-BUILD-C0",
            "--image",
            _IMAGE,
            "--uploaded-prior-to",
            _CUTOFF,
        ]
    )
    assert gate._dispatch(arguments) == 0
    assert observed == [("LAB-BUILD-C0", _IMAGE, _CUTOFF)]


@pytest.mark.parametrize(
    "extra", [["--arch", "aarch64"], ["--python", "other"], ["--", "pip", "install"]]
)
def test_build_has_no_arbitrary_command_python_or_emulated_arch_options(extra: list[str]) -> None:
    with pytest.raises(SystemExit):
        gate._parser().parse_args(
            [
                "dependency-resolve",
                "--label",
                "C0",
                "--image",
                _IMAGE,
                "--uploaded-prior-to",
                _CUTOFF,
                *extra,
            ]
        )


def test_native_build_retains_target_admission_and_round_trips_only_its_own_fields(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    if "test5" not in gate.ROUTER_TEST_TARGETS:
        with pytest.raises(gate.UsageError):
            gate.RouterJob(
                gate.DEPENDENCY_MODE,
                target="test5",
                dependency_image=_NATIVE_IMAGE,
                dependency_cutoff=_CUTOFF,
            )
    # This is an explicit target-API fixture, not installed test5 readiness.
    monkeypatch.setattr(
        gate,
        "ROUTER_TEST_TARGETS",
        MappingProxyType(
            {**gate.ROUTER_TEST_TARGETS, "test5": ("root@172.31.0.7", "trader-test5")}
        ),
    )
    job = gate.RouterJob(
        gate.DEPENDENCY_MODE,
        target="test5",
        dependency_image=_NATIVE_IMAGE,
        dependency_cutoff=_CUTOFF,
    )
    document = gate.job_document("LAB-C0", job, venv="4" * 64) | {"files": 12}
    assert gate._loaded_job(document)[0] == job
    assert not job.legs
    with pytest.raises(gate.UsageError):
        gate.RouterJob("arm64", dependency_image=_NATIVE_IMAGE, dependency_cutoff=_CUTOFF)


def test_build_verifier_accepts_data_only_and_preserves_exact_original_output_bytes() -> None:
    result = _result()
    assert gate.dependency_findings(result, _plan()) == []
    raw = gate.dependency_resolution_bytes(result)
    assert hashlib.sha256(raw).hexdigest() == result["resolver"]["stdout_sha256"]


@pytest.mark.parametrize("field", ["pipes_eof", "reaped", "group_empty", "pidfd_closed"])
def test_cleanup_uncertainty_cannot_become_successful_build_data(field: str) -> None:
    result = _result()
    result["resolver"][field] = False
    assert gate.dependency_findings(result, _plan())


@pytest.mark.parametrize("field", ["phase_accepted", "pytest_leg_accepted", "source_unchanged"])
def test_build_does_not_gain_test_phase_or_source_acceptance(field: str) -> None:
    result = _result()
    result[field] = field != "source_unchanged"
    assert gate.dependency_findings(result, _plan())


def test_wrong_native_arch_or_changed_plan_and_output_are_refused() -> None:
    result = _result()
    wrong = copy.deepcopy(result)
    wrong["runtime"]["machine"] = "aarch64"
    assert gate.dependency_findings(wrong, _plan())
    wrong = copy.deepcopy(result)
    wrong["plan"]["source_tree"] = "5" * 40
    assert gate.dependency_findings(wrong, _plan())
    wrong = copy.deepcopy(result)
    wrong["resolver"]["stdout_b64"] = base64.b64encode(b"{}").decode()
    assert gate.dependency_findings(wrong, _plan())


@pytest.mark.parametrize("case", ["success", "expired", "overflow"])
def test_actual_original_resolver_owner_reaps_and_closes_real_pipes(
    tmp_path: Path, case: str
) -> None:
    namespace: dict[str, Any] = {"__name__": "dependency_owner_direct_control"}
    exec(compile(gate._DEPENDENCY_RESOLVER_PROGRAM, "<actual dependency owner>", "exec"), namespace)  # noqa: S102 -- Exercise the exact frozen child functions, without their operational main.
    if case == "expired":
        namespace["RESOLVE_SECONDS"] = 0.0  # Inject an already-expired original deadline.
        command = "import signal; signal.pause()"
    elif case == "overflow":
        namespace["LIMIT"] = 64
        command = "import os; os.write(1,b'x'*65)"
    else:
        command = "import os; os.write(1,b'public-build-output')"
    compile(command, "<owned fixture child>", "exec")
    report: dict[str, Any] = {}
    call = namespace["owned"]
    argv = [sys.executable, "-I", "-c", command]
    if case == "success":
        call(argv, {"PATH": os.defpath}, str(tmp_path), report)
    else:
        with pytest.raises(ValueError, match="DEPENDENCY_RESOLUTION_FAILED"):
            call(argv, {"PATH": os.defpath}, str(tmp_path), report)
    state = report["resolver"]
    for field in (
        "session_verified",
        "reaped",
        "group_empty",
        "pipes_eof",
        "pipes_closed",
        "pidfd_closed",
    ):
        assert state[field] is True
    if case == "overflow":
        assert state["output_limit_hit"] is True
        assert len(base64.b64decode(state["stdout_b64"])) <= 64


def test_native_capture_keeps_actual_original_group_and_does_not_claim_outer_cleanup(
    tmp_path: Path,
) -> None:
    import fcntl  # noqa: PLC0415 -- The official owned-process control runs only on Linux.

    namespace: dict[str, Any] = {"__name__": "dependency_native_direct_control"}
    exec(compile(gate._DEPENDENCY_RESOLVER_PROGRAM, "<actual dependency owner>", "exec"), namespace)  # noqa: S102 -- Exact production child functions; operational main is not invoked.
    command = "import os; os.write(1,b'public-native-build-output')"
    compile(command, "<owned native fixture>", "exec")
    report: dict[str, Any] = {}
    with (tmp_path / "original-router.lock").open("w+b") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        namespace["native_owned"](
            [sys.executable, "-I", "-c", command],
            {"PATH": os.defpath},
            str(tmp_path),
            report,
            [lock.fileno()],
        )
    state = report["resolver"]
    assert state["pgid"] == os.getpgrp()
    assert state["sid"] == os.getsid(0)
    assert state["custody"] == "ORIGINAL_ROUTER_GROUP"
    assert state["reaped"] is True
    assert state["pipes_eof"] is True
    assert state["pipes_closed"] is True
    assert state["pidfd_closed"] is True
    assert state["group_empty"] is False
    assert state["requires_outer_cleanup"] is True


def test_native_expiry_leaves_same_group_child_for_the_actual_outer_owner(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    namespace: dict[str, Any] = {"__name__": "dependency_native_expired_control"}
    exec(compile(gate._DEPENDENCY_RESOLVER_PROGRAM, "<actual dependency owner>", "exec"), namespace)  # noqa: S102 -- Exact production child functions; operational main is not invoked.
    namespace["RESOLVE_SECONDS"] = 0.0
    original_popen = subprocess.Popen
    actual: list[subprocess.Popen[bytes]] = []

    def capture(*args: Any, **kwargs: Any) -> subprocess.Popen[bytes]:
        process: subprocess.Popen[bytes] = original_popen(*args, **kwargs)
        actual.append(process)
        return process

    def refuse_self_group(*_args: object) -> None:
        pytest.fail("the native inner child must never signal the original router group")

    monkeypatch.setattr(subprocess, "Popen", capture)
    monkeypatch.setattr(os, "killpg", refuse_self_group)
    command = "import signal; signal.pause()"
    compile(command, "<owned native expiry fixture>", "exec")
    report: dict[str, Any] = {}
    try:
        with (
            (tmp_path / "original-router.lock").open("w+b") as lock,
            pytest.raises(ValueError, match="DEPENDENCY_RESOLUTION_FAILED"),
        ):
            namespace["native_owned"](
                [sys.executable, "-I", "-c", command],
                {"PATH": os.defpath},
                str(tmp_path),
                report,
                [lock.fileno()],
            )
        assert len(actual) == 1
        child = actual[0]
        assert report["resolver"]["pid"] == child.pid
        assert os.getpgid(child.pid) == os.getpgrp()
        assert report["resolver"]["requires_outer_cleanup"] is True
        assert report["resolver"]["reaped"] is False
    finally:
        # This fixture owns the actual Popen, and retires only that exact child.
        for child in actual:
            child.terminate()
            try:
                child.wait(timeout=gate.ROUTER_STOP_GRACE_S)
            except subprocess.TimeoutExpired:
                child.kill()
                child.wait(timeout=gate.ROUTER_STOP_GRACE_S)


def test_original_router_cleanup_preserves_run_if_its_actual_group_remains_live(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    run = "LAB-C0-20261202T000000Z"
    base = tmp_path / run
    base.mkdir()
    owner = {"pgid": 1234, "leader_start": 5678}
    monkeypatch.setattr(gate, "_read_json_object", lambda _path: owner)
    monkeypatch.setattr(gate, "stop_group", lambda _owner, _grace: True)
    monkeypatch.setattr(gate, "group_alive", lambda _owner: True)

    def refuse_remove(*_args: object, **_kwargs: object) -> None:
        pytest.fail("a live original router group must retain its run directory")

    monkeypatch.setattr(shutil, "rmtree", refuse_remove)
    assert (
        gate.router_clean_main(
            run,
            runs=tmp_path,
            scratch=tmp_path / "scratch",
            private=tmp_path / "private",
        )
        == gate.EXIT_INFRA
    )
    assert base.is_dir()


def _public_git_packet(
    monkeypatch: pytest.MonkeyPatch,
    *,
    dirty: bool = False,
    ignored: bool = False,
) -> tuple[dict[str, bytes], list[tuple[str, ...]]]:
    """Git DATA boundary fixture; it is not a runtime/source qualification receipt."""
    data = {name: ("public input: " + name).encode() for name in gate.DEPENDENCY_INPUTS}
    blobs = {
        hashlib.sha1(
            b"blob " + str(len(raw)).encode() + b"\0" + raw, usedforsecurity=False
        ).hexdigest(): raw
        for raw in data.values()
    }
    oids = {
        name: hashlib.sha1(
            b"blob " + str(len(raw)).encode() + b"\0" + raw, usedforsecurity=False
        ).hexdigest()
        for name, raw in data.items()
    }
    calls: list[tuple[str, ...]] = []

    def original_git_reader(*arguments: str) -> bytes:
        calls.append(arguments)
        if arguments[:2] == ("rev-parse", "--verify"):
            return (("2" if arguments[2].endswith("^{tree}") else "1") * 40 + "\n").encode()
        if arguments[0] == "diff-files":
            return b"requirements.lock\0" if dirty else b""
        if arguments[:3] == ("ls-files", "--cached", "--ignored"):
            return b"requirements.lock\0" if ignored else b""
        if arguments[0] == "ls-tree":
            return b"".join(f"100644 blob {oids[name]}\t{name}\0".encode() for name in sorted(data))
        if arguments[:2] == ("ls-files", "--stage"):
            return b"".join(f"100644 {oids[name]} 0\t{name}\0".encode() for name in sorted(data))
        if arguments[:2] == ("cat-file", "blob"):
            return blobs[arguments[2]]
        pytest.fail(f"unexpected public Git API request: {arguments}")

    monkeypatch.setattr(gate, "_role_git_bytes", original_git_reader)
    return data, calls


def test_main_reader_adapter_captures_original_committed_bytes_and_coordinate(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    data, calls = _public_git_packet(monkeypatch)
    captured, plan = gate._dependency_capture(_IMAGE, _CUTOFF, "x86")
    assert captured == data
    assert plan["source_head"] == "1" * 40
    assert plan["source_tree"] == "2" * 40
    assert plan["inputs"] == {name: hashlib.sha256(raw).hexdigest() for name, raw in data.items()}
    assert len([call for call in calls if call[0] == "cat-file"]) == len(data)
    assert len([call for call in calls if call[:2] == ("rev-parse", "--verify")]) == 4


@pytest.mark.parametrize("state", ["dirty", "ignored"])
def test_main_reader_adapter_refuses_ineligible_public_inputs_before_blob_read(
    monkeypatch: pytest.MonkeyPatch,
    state: str,
) -> None:
    _, calls = _public_git_packet(monkeypatch, dirty=state == "dirty", ignored=state == "ignored")
    with pytest.raises(gate.InfraError, match="clean and eligible"):
        gate._dependency_capture(_IMAGE, _CUTOFF, "x86")
    assert not any(call[0] == "cat-file" for call in calls)
