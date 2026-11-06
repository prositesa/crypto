"""Closed-control DATA grammar oracles, not a native Root/Role acceptance receipt."""

import copy
import hashlib
from pathlib import Path
from typing import Any

import pytest
from scripts import linux_gate as gate
from scripts import linux_si9_root_control as control


def _report() -> dict[str, Any]:
    """Synthetic report for the judge only; it never grants an execution capability."""
    pins = {
        name: hashlib.sha256((gate.ROOT / "scripts" / name).read_bytes()).hexdigest()
        for name in ("linux_si9_root_control.py", "linux_gate.py")
    }
    return {
        "machine": "aarch64",
        "steps": {name: {"exit": 0} for name in ("snapshot", "root-control", "snapshot-after")},
        "root_control_source": pins,
        "root_control": {
            "format": control.FORMAT,
            "case": control.CASE,
            "source": dict(pins),
            "root_uid": [0, 0, 0],
            "child_pid": 1234,
            "child": {
                "pid": 1234,
                "uid": [1010] * 3,
                "gid": [1010] * 3,
                "groups": [],
                "caps": dict.fromkeys(("CapInh", "CapPrm", "CapEff", "CapBnd", "CapAmb"), 0),
                "nnp": 1,
                "fd3_fifo": True,
                "kat_sha256": hashlib.sha256(control.KAT).hexdigest(),
            },
            "wait_status": 0,
            "reaped": True,
            "fifo_writer_closed": True,
        },
    }


def test_closed_native_judge_has_no_pytest_count_or_skip_waiver() -> None:
    value = _report()
    job = gate.RouterJob("pytest", "A", root_control="si9-fd3")
    assert gate.router_findings(job, value) == []
    assert "outcomes" not in value
    value["machine"] = "x86_64"
    assert gate.router_findings(job, value)


@pytest.mark.parametrize(
    ("field", "bad"),
    [
        ("format", "linux-gate.root-control.si9-fd3.v2"),
        ("case", "arbitrary-exec"),
        ("root_uid", [1000] * 3),
        ("wait_status", 256),
        ("wait_status", False),
        ("reaped", False),
        ("fifo_writer_closed", False),
        ("child_pid", True),
        ("child_pid", 0),
        ("source", {"linux_gate.py": "b" * 64}),
    ],
)
def test_native_report_refuses_changed_outer_fact(field: str, bad: object) -> None:
    value = _report()
    value["root_control"][field] = bad
    assert gate.root_control_findings(value)


@pytest.mark.parametrize(
    ("field", "bad"),
    [
        ("pid", 1235),
        ("uid", [0] * 3),
        ("gid", [1000] * 3),
        ("groups", [1010]),
        ("nnp", True),
        ("nnp", 0),
        ("fd3_fifo", False),
        ("kat_sha256", "0" * 64),
        ("caps", dict.fromkeys(("CapInh", "CapPrm", "CapEff", "CapBnd", "CapAmb"), 1)),
    ],
)
def test_native_report_refuses_changed_child_fact(field: str, bad: object) -> None:
    value = _report()
    value["root_control"]["child"][field] = bad
    assert gate.root_control_findings(value)


@pytest.mark.parametrize("step", ["snapshot", "root-control", "snapshot-after"])
def test_each_source_and_native_step_must_exist_and_succeed(step: str) -> None:
    value = _report()
    value["steps"][step]["exit"] = 1
    assert gate.root_control_findings(value)
    value["steps"].pop(step)
    assert gate.root_control_findings(value)


def test_source_and_extra_report_fields_are_not_ignored() -> None:
    value = _report()
    value["root_control"]["source"]["linux_gate.py"] = "c" * 64
    assert gate.root_control_findings(value)
    value = _report()
    value["root_control"]["approved"] = True
    assert gate.root_control_findings(value)
    value = _report()
    value["steps"]["pytest-A"] = {"exit": 0, "outcomes": {"passed": 1}}
    assert gate.root_control_findings(value)


def test_fixed_native_entry_refuses_foreign_uid_before_fork(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("scripts.linux_si9_root_control.os.getresuid", lambda: (1000, 1000, 1000))
    with pytest.raises(control.ControlError, match="SI9_ROOT_CONTROL_REFUSED"):
        control.run()


def test_fixed_native_entry_has_no_command_path_or_fd_grammar(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        "scripts.linux_si9_root_control.sys.argv", ["control", "si9-fd3", "/data/arbitrary"]
    )
    with pytest.raises(control.ControlError, match="SI9_ROOT_CONTROL_REFUSED"):
        control.main()


def test_protected_entry_rejects_symlink_without_reading_target(tmp_path: Path) -> None:
    target = tmp_path / "target"
    target.write_bytes(b"public fixture")
    alias = tmp_path / "alias"
    alias.symlink_to(target)
    before = target.read_bytes()
    with pytest.raises(OSError, match="Too many levels of symbolic links"):
        control.protected_hash(alias)
    assert target.read_bytes() == before


def test_judge_does_not_mutate_its_source_report() -> None:
    value = _report()
    original = copy.deepcopy(value)
    assert gate.root_control_findings(value) == []
    assert value == original
