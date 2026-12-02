"""Private DATA bridge controls; native Root measurement is a separate actual run."""

from __future__ import annotations

import hashlib
import os
import stat
from copy import deepcopy
from pathlib import Path
from typing import cast

import pytest
from deploy.router import brain_cli_install as install
from scripts import linux_cli_install_control as control
from scripts import linux_gate as gate


def _report() -> tuple[dict[str, object], dict[str, object], dict[str, str]]:
    inputs: dict[str, object] = {"head": "a" * 40, "source_sha256": "b" * 64, "source_files": 7}
    pins = {
        "linux_gate.py": "c" * 64,
        "linux_si9_root_control.py": "d" * 64,
        "linux_cli_install_control.py": "e" * 64,
    }
    report = {
        "format": "linux-gate.root-control.grok-private-tree.v1",
        "case": "grok-private-tree-1.0.52",
        "source_head": "a" * 40,
        "source_sha256": "b" * 64,
        "source_files": 7,
        "bundle_sha256": "592fa0a34bdc3ce654421b2a1c7480110863ebf017b389009dff0e1ab9dd8f3e",
        "bundle_bytes": 117883989,
        "tar_sha256": "7dc2d5cd2921d4c1c92e4b6cd18fe28952ce58e89aa4ea388fcf9a43a8f0d2d0",
        "installed_tree_sha256": "fa75d4060c1a184579518583df244445716711f4f63ca1908de203b6266d3712",
        "data_tree_measured": True,
        "cleanup": "COMPLETE",
        "root_uid": [0, 0, 0],
        "root_gid": [0, 0, 0],
        "machine": "aarch64",
        "python_version": "3.14.8",
        "installable": False,
        "installed": False,
        "executed": False,
        "activated": False,
        "phase_accepted": False,
    }
    result: dict[str, object] = {
        "complete": True,
        "machine": "aarch64",
        "root_control": report,
        "root_control_source": pins,
        "steps": {name: {"exit": 0} for name in ("snapshot", "root-control", "snapshot-after")},
    }
    return result, inputs, pins


def test_closed_case_accepts_only_test3_b_without_pytest_arguments() -> None:
    job = gate.RouterJob("pytest", leg="B", target="test3", root_control=control.GROK_TREE_CASE)
    assert job.root_control == "grok-private-tree-1.0.52"
    for leg, target, args in (
        ("A", "test3", ()),
        ("B", "test", ()),
        ("B", "test2", ()),
        ("B", "test3", ("x.py",)),
    ):
        with pytest.raises(gate.UsageError):
            gate.RouterJob(
                "pytest", leg=leg, target=target, args=args, root_control=control.GROK_TREE_CASE
            )


def test_original_cli_case_keeps_its_existing_target_contract() -> None:
    assert (
        gate.RouterJob("pytest", leg="B", target="test", root_control="cli-installed").root_control
        == "cli-installed"
    )


def test_optional_data_case_does_not_enter_old_native_families() -> None:
    assert control.GROK_TREE_CASE not in gate._PUBLIC_NATIVE_CASES
    assert control.GROK_TREE_CASE not in gate._BRAIN_CLI_NATIVE_CASES
    assert control.GROK_TREE_CASE not in gate._B6_FIXED_NATIVE_CASES


def test_only_explicit_grok_selection_requests_its_payload(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[dict[str, bool]] = []

    def prepare(_staging: Path, _pack: Path, _cache: Path, **purposes: bool) -> dict[str, object]:
        calls.append(purposes)
        return {}

    monkeypatch.setattr(gate, "_role_prepare_courier", prepare)
    monkeypatch.setattr(gate, "_root_role_cache", lambda: tmp_path)
    for case, expected in (
        ("cli-installed", {"cli": True}),
        ("sbox-installed-role", {}),
        ("p6-native-capabilities", {"capabilities": True}),
        ("grok-private-tree-1.0.52", {"grok_tree": True}),
    ):
        job = gate.RouterJob("pytest", leg="B", target="test3", root_control=case)
        gate._role_courier_inputs(
            tmp_path, tmp_path / "pack", job, cast("gate._PublicSource", object()), {}
        )
        assert calls[-1] == expected


def test_data_dispatch_uses_only_its_owned_retirement() -> None:
    calls: list[object] = []

    class Native:
        @staticmethod
        def run_grok_private_tree() -> dict[str, object]:
            calls.append("data")
            return {"case": "grok-private-tree-1.0.52"}

    class Fence:
        @staticmethod
        def retire(scope: object, *, grok_tree: bool) -> None:
            calls.append((scope, grok_tree))

    scope = object()
    result = gate._root_role_case(
        cast("gate._InstalledRoleControl", Native()),
        control.GROK_TREE_CASE,
        cast("gate._RootRoleFence", Fence()),
        cast("gate._RootRoleScope", scope),
    )
    assert result == {"case": "grok-private-tree-1.0.52"}
    assert calls == ["data", (scope, True)]


def _payload() -> dict[str, object]:
    sources = {"deploy/router/brain_cli_install.py": "a" * 64}
    return {
        "format": "linux-gate.grok-private-tree-payload.v1",
        "head": "b" * 40,
        "source_archive_sha256": "c" * 64,
        "source_files": sources,
        "source_sha256": hashlib.sha256(control.canonical(sources)).hexdigest(),
        "artifacts": {
            "grok_cli-1.0.52-linux-x86.bundle.tar.gz": {
                "sha256": "592fa0a34bdc3ce654421b2a1c7480110863ebf017b389009dff0e1ab9dd8f3e",
                "size": 117883989,
            }
        },
    }


def test_payload_has_one_fixed_bundle_and_no_free_flags() -> None:
    document = _payload()
    assert control._grok_tree_payload(control.canonical(document)) == document
    for key, value in (
        ("format", "linux-gate.cli-installed-payload.v1"),
        ("linux_ok", True),
        ("path", "other/unselected"),
        ("artifacts", {}),
    ):
        altered = {**document, key: value}
        with pytest.raises(RuntimeError):
            control._grok_tree_payload(control.canonical(altered))


def test_fixed_public_capture_does_not_consult_the_claude_test_fixture(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = Path(__file__).resolve().parents[3]
    source = {
        name: (root / name).read_bytes()
        for name in control.MODULES.values()
        if name.startswith("deploy/")
    }
    source[control.FIXTURE] = b"unrelated fixture is not a DATA consumer"
    monkeypatch.setattr(control, "GROK_TREE_BUNDLE_BYTES", 3)
    monkeypatch.setattr(control, "GROK_TREE_BUNDLE_SHA256", hashlib.sha256(b"abc").hexdigest())
    seen: list[tuple[Path, int]] = []

    def read(path: Path, limit: int) -> bytes:
        seen.append((path, limit))
        return b"abc"

    assert control.grok_tree_fresh_artifacts(source, tmp_path, read=read) == {
        "grok_cli-1.0.52-linux-x86.bundle.tar.gz": b"abc"
    }
    assert seen == [
        (
            tmp_path
            / "p8-cli-artifacts/linux-cli-build-e0db-20261202/run-0001"
            / "grok_cli-1.0.52-linux-x86.bundle.tar.gz",
            3,
        )
    ]
    with pytest.raises(RuntimeError):
        control.grok_tree_fresh_artifacts(source, tmp_path, read=lambda _path, _limit: b"abcd")


def _codec_seam(monkeypatch: pytest.MonkeyPatch) -> None:
    def decode(data: bytes, provider: str, version: str) -> tuple[str, bytes]:
        assert (data, provider, version) == (b"unit-DATA", "grok_cli", "1.0.52")
        return control.GROK_TREE_TAR_SHA256, b"unit-ELF-DATA"

    monkeypatch.setattr(install, "_private_layout_data", decode)


def test_original_stage_and_cleanup_run_with_only_measurement_as_a_unit_seam(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _codec_seam(monkeypatch)
    approved = install._APPROVED

    def measure(path: Path, _row: object, *, code: str) -> str:
        assert code == "INSTALL_TREE_DIGEST"
        assert (path / "bin/grok").read_bytes() == b"unit-ELF-DATA"
        assert stat.S_IMODE(path.stat().st_mode) == 0o755
        assert stat.S_IMODE((path / "bin").stat().st_mode) == 0o755
        assert stat.S_IMODE((path / "bin/grok").stat().st_mode) == 0o555
        return control.GROK_TREE_SHA256

    monkeypatch.setattr(install, "_measure", measure)
    directory = os.open(tmp_path, os.O_RDONLY | os.O_DIRECTORY)
    try:
        assert (
            control._grok_stage_data(install, tmp_path, directory, b"unit-DATA")
            == control.GROK_TREE_SHA256
        )
        control.prove_grok_tree_removed(directory)
        assert list(tmp_path.iterdir()) == []
        assert install._APPROVED is approved
        assert set(approved) == {("claude_cli", "2.1.292")}
    finally:
        os.close(directory)


def test_stage_failure_preserves_original_and_retires_original_stage(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _codec_seam(monkeypatch)
    original = KeyboardInterrupt("unit cancellation")

    def fail(*_args: object) -> None:
        raise original

    monkeypatch.setattr(install, "_new_file", fail)
    directory = os.open(tmp_path, os.O_RDONLY | os.O_DIRECTORY)
    try:
        with pytest.raises(KeyboardInterrupt) as caught:
            control._grok_stage_data(install, tmp_path, directory, b"unit-DATA")
        assert caught.value is original
        assert list(tmp_path.iterdir()) == []
    finally:
        os.close(directory)


def test_repeated_cleanup_cancellation_attempts_close_and_keeps_measured_fact(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _codec_seam(monkeypatch)
    monkeypatch.setattr(install, "_measure", lambda *_args, **_kwargs: control.GROK_TREE_SHA256)
    removal = KeyboardInterrupt("remove cancellation")
    close = KeyboardInterrupt("close cancellation")
    calls: list[str] = []
    original_close = install._close_all

    def remove(*_args: object) -> bool:
        calls.append("remove")
        raise removal

    def closing(descriptors: tuple[int, ...]) -> None:
        calls.append("close")
        original_close(descriptors)
        raise close

    monkeypatch.setattr(install, "_remove_stage", remove)
    monkeypatch.setattr(install, "_close_all", closing)
    directory = os.open(tmp_path, os.O_RDONLY | os.O_DIRECTORY)
    try:
        with pytest.raises(BaseExceptionGroup) as caught:
            control._grok_stage_data(install, tmp_path, directory, b"unit-DATA")
        assert caught.value.exceptions == (removal, close)
        assert calls == ["remove", "close"]
        assert all(
            "GROK_PRIVATE_TREE_MEASURED sha256=" + control.GROK_TREE_SHA256 in error.__notes__
            for error in (removal, close)
        )
    finally:
        os.close(directory)


def test_existing_stage_is_never_adopted_or_removed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _codec_seam(monkeypatch)
    stage = tmp_path / "grok-data-tree"
    stage.mkdir()
    marker = stage / "foreign"
    marker.write_bytes(b"preserve")
    identity = stage.stat().st_ino
    directory = os.open(tmp_path, os.O_RDONLY | os.O_DIRECTORY)
    try:
        with pytest.raises(FileExistsError):
            control._grok_stage_data(install, tmp_path, directory, b"unit-DATA")
        assert stage.stat().st_ino == identity
        assert marker.read_bytes() == b"preserve"
        with pytest.raises(RuntimeError):
            control.prove_grok_tree_removed(directory)
    finally:
        os.close(directory)


def test_finite_judge_accepts_only_the_complete_data_report() -> None:
    result, inputs, pins = _report()
    assert control.grok_tree_findings(result, inputs, pins) == []


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("installed", True),
        ("executed", True),
        ("activated", True),
        ("phase_accepted", True),
        ("installable", True),
        ("data_tree_measured", 1),
        ("cleanup", "UNKNOWN"),
        ("root_uid", [1000, 1000, 1000]),
        ("bundle_bytes", 117883988),
        ("installed_tree_sha256", "0" * 64),
        ("extra", False),
    ],
)
def test_finite_judge_refuses_partial_or_runtime_claims(field: str, value: object) -> None:
    result, inputs, pins = _report()
    report = cast("dict[str, object]", result["root_control"])
    report[field] = value
    assert control.grok_tree_findings(result, inputs, pins)


def test_finite_judge_requires_actual_step_exits_and_complete_source_pins() -> None:
    result, inputs, pins = _report()
    bad = deepcopy(result)
    cast("dict[str, object]", bad["steps"])["snapshot-after"] = {"exit": False}
    assert control.grok_tree_findings(bad, inputs, pins)
    assert control.grok_tree_findings(result, {**inputs, "source_files": True}, pins)
    assert control.grok_tree_findings(result, inputs, {})
