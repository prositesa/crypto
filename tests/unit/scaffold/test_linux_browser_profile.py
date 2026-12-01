"""Closed browser selection, public artifact staging and receipt metadata boundaries."""

from __future__ import annotations

import hashlib
import json
from argparse import Namespace
from typing import TYPE_CHECKING, Any

import pytest
from scripts import linux_gate as gate

if TYPE_CHECKING:
    from pathlib import Path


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
