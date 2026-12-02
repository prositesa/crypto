"""Closed BUILD dispatch and real owned resolver-process controls; no package install."""

from __future__ import annotations

import base64
import copy
import hashlib
import json
import os
import sys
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
        "locks": dict.fromkeys(locks, {"pins": {"public-fixture": {"version": "1"}}}),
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
