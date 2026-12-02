"""Closed browser selection, public artifact staging and receipt metadata boundaries."""

from __future__ import annotations

import hashlib
import json
import os
import sys
from argparse import Namespace
from pathlib import Path
from typing import Any

import pytest
from scripts import linux_gate as gate


def test_browser_profile_accepts_real_debian_basenames_and_pinned_inputs() -> None:
    artifact = gate._BrowserArtifact.from_row(
        "payloads",
        {"file": "chromium_1.2-1_amd64.deb", "bytes": 12, "sha256": "a" * 64},
        ".deb",
    )
    assert artifact.name == "chromium_1.2-1_amd64.deb"
    profile = gate._browser_profile()
    assert profile.parent_tag == "trader-linux-test:fdb408989ec3"
    assert "chromium" in profile.packages
    assert "libnss3-tools" in profile.packages


def test_browser_selection_keeps_ordinary_legs_and_accepts_only_its_closed_case() -> None:
    assert gate._browser_case_selected((gate.PORTAL_BROWSER_NODE,), leg="B")
    for leg in ("A", "B"):
        for selection in ("tests/unit/config", "tests/browser", "tests/browser/cdp.py"):
            assert not gate._browser_case_selected((selection,), leg=leg)


@pytest.mark.parametrize(
    ("selection", "leg", "target"),
    [
        (("tests/browser/portal_claude.py",), "B", "x86"),
        ((gate.PORTAL_BROWSER_NODE, "tests/unit/config"), "B", "x86"),
        ((gate.PORTAL_BROWSER_NODE,), "A", "x86"),
        ((gate.PORTAL_BROWSER_NODE,), "B", "test2"),
        ((gate.PORTAL_BROWSER_NODE.replace("/", "\\"),), "B", "x86"),
        (("./" + gate.PORTAL_BROWSER_NODE,), "B", "x86"),
    ],
)
def test_browser_rejects_mixed_alias_native_or_wrong_leg_before_build(
    selection: tuple[str, ...], leg: str, target: str
) -> None:
    with pytest.raises(gate.UsageError, match="exact single x86 leg B"):
        gate._browser_case_selected(selection, leg=leg, target=target)


def test_staged_public_artifact_is_the_hash_checked_file(tmp_path: Path) -> None:
    body = b"public package fixture"
    source = tmp_path / "package_1_all.deb"
    source.write_bytes(body)
    artifact = gate._BrowserArtifact.from_row(
        "payloads",
        {"file": source.name, "bytes": len(body), "sha256": hashlib.sha256(body).hexdigest()},
        ".deb",
    )
    destination = tmp_path / "captured.deb"
    gate._stage_browser_artifact(source, destination, artifact)
    assert destination.read_bytes() == body


@pytest.mark.parametrize("fault", ["digest", "symlink"])
def test_staging_refuses_different_or_linked_public_input(tmp_path: Path, fault: str) -> None:
    body = b"public package fixture"
    original = tmp_path / "original.deb"
    original.write_bytes(body)
    source = original
    digest = hashlib.sha256(body).hexdigest()
    if fault == "digest":
        digest = "0" * 64
    else:
        source = tmp_path / "linked.deb"
        source.symlink_to(original)
    artifact = gate._BrowserArtifact.from_row(
        "payloads", {"file": source.name, "bytes": len(body), "sha256": digest}, ".deb"
    )
    with pytest.raises(gate.InfraError):
        gate._stage_browser_artifact(source, tmp_path / "capture.deb", artifact)


def _stat_metadata(info: os.stat_result, *, ctime: int = 0, mtime: int = 0) -> os.stat_result:
    """DATA: model independent path/handle timestamps, not measured OS facts."""
    return os.stat_result(
        tuple(info),
        {
            "st_atime_ns": info.st_atime_ns,
            "st_mtime_ns": info.st_mtime_ns + mtime,
            "st_ctime_ns": info.st_ctime_ns + ctime,
        },
    )


def _public_artifact(source: Path, body: bytes) -> gate._BrowserArtifact:
    source.write_bytes(body)
    return gate._BrowserArtifact.from_row(
        "payloads",
        {"file": source.name, "bytes": len(body), "sha256": hashlib.sha256(body).hexdigest()},
        ".deb",
    )


@pytest.mark.parametrize("platform", ["win32", "linux"])
def test_capture_models_stable_cross_api_ctime_only_on_windows(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, platform: str
) -> None:
    source = tmp_path / "package.deb"
    body = b"public package fixture"
    artifact = _public_artifact(source, body)
    native_lstat = Path.lstat

    def lstat(path: Path) -> os.stat_result:
        info = native_lstat(path)
        return _stat_metadata(info, ctime=1_000_000_000) if path == source else info

    monkeypatch.setattr(Path, "lstat", lstat)
    monkeypatch.setattr(sys, "platform", platform)
    destination = tmp_path / "capture.deb"
    if platform == "win32":
        gate._stage_browser_artifact(source, destination, artifact)
        assert destination.read_bytes() == body
    else:
        with pytest.raises(gate.InfraError, match="changed before capture"):
            gate._stage_browser_artifact(source, destination, artifact)


@pytest.mark.parametrize(
    ("surface", "field"),
    [("handle", "ctime"), ("handle", "mtime"), ("path", "ctime"), ("path", "mtime")],
)
def test_windows_capture_rechecks_each_full_timestamp_domain(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, surface: str, field: str
) -> None:
    source = tmp_path / "package.deb"
    artifact = _public_artifact(source, b"public package fixture")
    native_lstat = Path.lstat
    native_fstat = os.fstat
    path_reads = 0
    handle_reads = 0

    def lstat(path: Path) -> os.stat_result:
        nonlocal path_reads
        info = native_lstat(path)
        if path != source:
            return info
        path_reads += 1
        changed = surface == "path" and path_reads == 2
        return _stat_metadata(
            info,
            ctime=1_000_000_000 + int(changed and field == "ctime"),
            mtime=int(changed and field == "mtime"),
        )

    def fstat(fd: int) -> os.stat_result:
        nonlocal handle_reads
        info = native_fstat(fd)
        handle_reads += 1
        changed = surface == "handle" and handle_reads == 2
        return _stat_metadata(
            info,
            ctime=int(changed and field == "ctime"),
            mtime=int(changed and field == "mtime"),
        )

    monkeypatch.setattr(Path, "lstat", lstat)
    monkeypatch.setattr(os, "fstat", fstat)
    monkeypatch.setattr(sys, "platform", "win32")
    with pytest.raises(gate.InfraError, match="digest or identity refused"):
        gate._stage_browser_artifact(source, tmp_path / "capture.deb", artifact)


@pytest.mark.parametrize("mutation", ["replace_same_bytes", "change_bytes"])
def test_capture_refuses_physical_mutation_after_open_before_read(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, mutation: str
) -> None:
    source = tmp_path / "package.deb"
    body = b"public package fixture"
    artifact = _public_artifact(source, body)
    replacement = tmp_path / "replacement.deb"
    replacement.write_bytes(body)
    native_fstat = os.fstat
    mutated = False

    def fstat(fd: int) -> os.stat_result:
        nonlocal mutated
        info = native_fstat(fd)
        if not mutated:
            mutated = True
            if mutation == "replace_same_bytes":
                replacement.replace(source)
            else:
                source.write_bytes(b"changed package bytes!")
        return info

    monkeypatch.setattr(os, "fstat", fstat)
    monkeypatch.setattr(sys, "platform", "win32")
    with pytest.raises(gate.InfraError, match="digest or identity refused"):
        gate._stage_browser_artifact(source, tmp_path / "capture.deb", artifact)
    assert mutated
    if mutation == "replace_same_bytes":
        assert source.read_bytes() == body
    else:
        assert hashlib.sha256(source.read_bytes()).hexdigest() != artifact.sha256


@pytest.mark.parametrize("mutation", ["hardlink", "size", "mode"])
def test_capture_refuses_link_count_size_and_cross_api_mode_changes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, mutation: str
) -> None:
    source = tmp_path / "package.deb"
    body = b"public package fixture"
    artifact = _public_artifact(source, body)
    if mutation == "hardlink":
        (tmp_path / "linked.deb").hardlink_to(source)
    elif mutation == "size":
        source.write_bytes(body + b"extra")
    else:
        native_fstat = os.fstat

        def fstat(fd: int) -> os.stat_result:
            info = native_fstat(fd)
            fields = list(info)
            fields[0] = info.st_mode ^ 0o100
            return os.stat_result(
                fields,
                {
                    "st_atime_ns": info.st_atime_ns,
                    "st_mtime_ns": info.st_mtime_ns,
                    "st_ctime_ns": info.st_ctime_ns,
                },
            )

        monkeypatch.setattr(os, "fstat", fstat)
    monkeypatch.setattr(sys, "platform", "win32")
    with pytest.raises(gate.InfraError, match=r"custody refused|changed before capture"):
        gate._stage_browser_artifact(source, tmp_path / "capture.deb", artifact)


def test_browser_dispatch_uses_the_captured_immutable_image(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    image_id = "sha256:" + "b" * 64
    browser: dict[str, object] = {"tag": "owned-browser", "id": image_id}
    seen: list[gate.ContainerSpec] = []

    def prepare(_log: Path) -> dict[str, object]:
        return browser

    def single(
        job: str, spec: gate.ContainerSpec, label: str, timeout: int, **metadata: object
    ) -> int:
        assert job == "pytest-B"
        assert label == "BROWSER-CONTROL"
        assert timeout == gate.PYTEST_TIMEOUT_S
        assert metadata["portal_browser"] == browser
        seen.append(spec)
        return gate.EXIT_GREEN

    monkeypatch.setattr(gate, "new_run_directory", lambda _label: tmp_path)
    monkeypatch.setattr(gate, "_ensure_browser_image", prepare)
    monkeypatch.setattr(gate, "_single", single)
    args = Namespace(command="pytest", leg="B", rest=[gate.PORTAL_BROWSER_NODE])
    assert gate._dispatch_single(args, "BROWSER-CONTROL") == gate.EXIT_GREEN
    assert len(seen) == 1
    assert seen[0].image == image_id
    assert not seen[0].network
    assert "--privileged" not in gate.create_args(seen[0], "owned-browser")


@pytest.mark.parametrize(
    ("node", "marker", "browser", "expected"),
    [
        (
            gate.PORTAL_BROWSER_NODE,
            "BrowserInfrastructureError: PORTAL_BROWSER_INFRA",
            True,
            gate.EXIT_INFRA,
        ),
        (gate.PORTAL_BROWSER_NODE, "AssertionError: callback failed", True, gate.EXIT_RED),
        (
            "tests/unit/dash/test_app.py::test_other",
            "BrowserInfrastructureError: PORTAL_BROWSER_INFRA",
            True,
            gate.EXIT_RED,
        ),
        (
            gate.PORTAL_BROWSER_NODE,
            "BrowserInfrastructureError: PORTAL_BROWSER_INFRA",
            False,
            gate.EXIT_RED,
        ),
    ],
)
def test_only_closed_browser_startup_failure_is_infrastructure(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    node: str,
    marker: str,
    browser: bool,
    expected: int,
) -> None:
    report: dict[str, Any] = {
        "exit_status": 1,
        "outcomes": {"failed": 1},
        "deselected": 0,
        "failures": [{"id": node, "kind": "failed", "lines": ["E   " + marker]}],
    }
    result = {"steps": {"pytest-B": {"exit": 1, "report": report}}}
    outcome = gate.ContainerOutcome("owned", 1, tmp_path / "pytest.log", result)
    monkeypatch.setattr(gate, "run_container", lambda *_args, **_kwargs: outcome)
    spec = gate.ContainerSpec("unused-image", ())
    code = gate._single(
        "pytest-B",
        spec,
        "BROWSER-CONTROL",
        gate.PYTEST_TIMEOUT_S,
        run_dir=tmp_path,
        portal_browser={"id": "owned"} if browser else None,
    )
    assert code == expected
    summary = json.loads((tmp_path / "summary.json").read_text(encoding="utf-8"))
    assert summary["steps"]["pytest-B"]["report"] == report
    assert bool("portal_browser" in summary) is browser
    lines = capsys.readouterr().out.splitlines()
    assert any(line.startswith("RED BROWSER-CONTROL:") for line in lines)
    assert (summary["verdict"] == "INFRA") is (expected == gate.EXIT_INFRA)
