"""Closed P6 capability diagnostic controls; these do not perform native mounts."""

import ctypes
import errno
import hashlib
from pathlib import Path

import pytest
from scripts import linux_gate as gate
from scripts import linux_p6_capabilities as capability


@pytest.mark.parametrize(
    ("leg", "target"), [("A", "test"), ("B", "test2"), ("B", "test3"), ("B", "x86")]
)
def test_capability_case_refuses_other_targets(leg: str, target: str) -> None:
    with pytest.raises(gate.UsageError):
        gate.RouterJob("pytest", leg=leg, target=target, root_control="p6-native-capabilities")


def test_capability_case_is_a_closed_b_test_job() -> None:
    job = gate.RouterJob("pytest", leg="B", target="test", root_control="p6-native-capabilities")
    assert job.step == "root-control-p6-native-capabilities"
    with pytest.raises(gate.UsageError):
        gate.RouterJob(
            "pytest", leg="B", target="test", root_control="p6-native-capabilities", args=("tests",)
        )


def test_unshare_refusal_preserves_errno() -> None:
    class Denied:
        def unshare(self, _flag: int) -> int:
            ctypes.set_errno(errno.EPERM)
            return -1

    assert capability._unshare(Denied(), 1) == {
        "status": "REFUSED",
        "errno": errno.EPERM,
        "name": "EPERM",
    }


def test_owner_cleanup_failure_keeps_primary(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    class Owner:
        def retire(self, _timer: int) -> None:
            raise OSError(errno.EIO, "retirement")

    class Control:
        _RoleChildren = Owner

    class Signals:
        retiring = False

    def fail(*_args: object, **_kwargs: object) -> None:
        raise FileExistsError(errno.EEXIST, "fixture")

    signals = Signals()
    with monkeypatch.context() as patch:
        patch.setattr(
            capability, "__file__", str(tmp_path / "source/work/scripts/linux_p6_capabilities.py")
        )
        patch.setattr(capability.os, "mkdir", fail)
        with pytest.raises(BaseExceptionGroup) as captured:
            capability.run(Control, 3, signals)
    assert signals.retiring
    assert any(isinstance(error, FileExistsError) for error in captured.value.exceptions)
    assert any(
        isinstance(error, OSError) and error.errno == errno.EIO
        for error in captured.value.exceptions
    )


def test_uncertain_child_retirement_preserves_mountpoint(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    class Owner:
        def retire(self, _timer: int) -> None:
            raise OSError(errno.EIO, "retirement")

    class Control:
        _RoleChildren = Owner

    class Signals:
        retiring = False

    def fail_pipe(_flags: int) -> None:
        raise OSError(errno.EMFILE, "pipe")

    monkeypatch.setattr(
        capability, "__file__", str(tmp_path / "source/work/scripts/linux_p6_capabilities.py")
    )
    monkeypatch.setattr(capability.os, "pipe2", fail_pipe, raising=False)
    with pytest.raises(BaseExceptionGroup):
        capability.run(Control, 3, Signals())
    assert (tmp_path / "p6-capabilities-mount").is_dir()


def test_findings_refuse_partial_and_cleanup_debt(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    scripts = tmp_path / "scripts"
    scripts.mkdir()
    for name in ("linux_gate.py", "linux_si9_root_control.py", "linux_p6_capabilities.py"):
        (scripts / name).write_bytes(name.encode("ascii"))
    monkeypatch.setattr(gate, "ROOT", tmp_path)
    pins = {
        name: hashlib.sha256((scripts / name).read_bytes()).hexdigest()
        for name in ("linux_gate.py", "linux_si9_root_control.py")
    }
    facts = {
        "mount_namespace": {"status": "OK", "identity_changed": True},
        "pid_namespace": {"status": "OK", "child_pid": 1},
        "tmpfs": {"status": "OK", "sentinel": "RW"},
        "unmount": {"status": "OK"},
        "cleanup": "COMPLETE",
    }
    report = {
        "format": "linux-gate.root-control.p6-native-capabilities.v1",
        "case": "p6-native-capabilities",
        "source_sha256": hashlib.sha256(
            (scripts / "linux_p6_capabilities.py").read_bytes()
        ).hexdigest(),
        "root_uid": [0, 0, 0],
        "root_gid": [0, 0, 0],
        "machine": "aarch64",
        "python_version": "3.14.8",
        "pid_namespace": [1, 2],
        "mount_namespace": [1, 3],
        "cap_eff": "0",
        "observations": facts,
    }
    result = {
        "machine": "aarch64",
        "complete": True,
        "root_control": report,
        "root_control_source": pins,
        "steps": {name: {"exit": 0} for name in ("snapshot", "root-control", "snapshot-after")},
    }
    assert gate.p6_native_capabilities_findings(result) == []
    facts["mount_namespace"] = {"status": "REFUSED", "errno": errno.EPERM, "name": "EPERM"}
    assert gate.p6_native_capabilities_findings(result)
    facts["cleanup"] = "DEBT"
    assert gate.p6_native_capabilities_findings(result)
