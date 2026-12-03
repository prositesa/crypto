"""Closed browser dispatch/report DATA; these controls launch no image or browser."""

from __future__ import annotations

import json
from argparse import Namespace
from typing import TYPE_CHECKING, Any

import pytest
from scripts import linux_gate as gate

if TYPE_CHECKING:
    from pathlib import Path

_P7 = "tests/browser/portal_claude.py::test_real_chromium_claude_callbacks"
_P17 = "tests/browser/portal_v2.py::test_real_chromium_portal_v2"


def test_closed_browser_nodes_keep_original_profile_and_separate_selection() -> None:
    assert gate.PORTAL_BROWSER_NODE == _P7
    assert gate.PORTAL_V2_BROWSER_NODE == _P17
    assert gate.PORTAL_BROWSER_PROFILE == "deps/profiles/portal-browser-amd64.json"
    assert gate.PORTAL_BROWSER_DOCKERFILE == "scripts/linux-browser-runner.Dockerfile"
    assert gate._browser_case_selected((_P7,), leg="B", target="x86")
    assert gate._browser_case_selected((_P17,), leg="B", target="x86")
    assert not gate._browser_case_selected(("tests/unit/config",), leg="B", target="x86")


@pytest.mark.parametrize(
    ("args", "leg", "target"),
    [
        ((_P17,), "A", "x86"),
        ((_P17,), "B", "test7"),
        ((_P7, _P17), "B", "x86"),
        ((_P17, "tests/unit/config"), "B", "x86"),
        (("tests/browser/portal_v2.py",), "B", "x86"),
        (("./" + _P17,), "B", "x86"),
        ((_P17.replace("/", "\\"),), "B", "x86"),
        (("/held/source/" + _P17,), "B", "x86"),
    ],
)
def test_p17_browser_cannot_mix_alias_or_borrow_native(
    args: tuple[str, ...],
    leg: str,
    target: str,
) -> None:
    with pytest.raises(gate.UsageError, match="exact single x86 leg B"):
        gate._browser_case_selected(args, leg=leg, target=target)


@pytest.mark.parametrize("node", [_P7, _P17])
def test_infrastructure_marker_stays_with_the_selected_browser_node(node: str) -> None:
    other = _P17 if node == _P7 else _P7
    failures: list[dict[str, object]] = [
        {
            "id": node,
            "lines": ["BrowserInfrastructureError: PORTAL_BROWSER_INFRA fixed-public-stage"],
        }
    ]
    result = {"steps": {"pytest-B": {"report": {"failures": failures}}}}
    assert gate._browser_infrastructure(result, node=node)
    assert not gate._browser_infrastructure(result, node=other)
    failures[0]["lines"] = ["AssertionError: product"]
    assert not gate._browser_infrastructure(result, node=node)


def test_actual_p17_dispatch_passes_exact_node_and_captured_immutable_image(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    image_id = "sha256:" + "b" * 64
    browser: dict[str, object] = {"tag": "owned-browser-data", "id": image_id}
    prepared: list[Path] = []
    seen: list[gate.ContainerSpec] = []

    def prepare(log: Path) -> dict[str, object]:
        prepared.append(log)
        return browser

    def single(
        job: str, spec: gate.ContainerSpec, label: str, timeout: int, **metadata: object
    ) -> int:
        assert job == "pytest-B"
        assert label == "P17-BROWSER-CONTROL"
        assert timeout == gate.PYTEST_TIMEOUT_S
        assert metadata == {
            "run_dir": tmp_path,
            "portal_browser": browser,
            "browser_node": _P17,
        }
        seen.append(spec)
        return gate.EXIT_GREEN

    monkeypatch.setattr(gate, "new_run_directory", lambda _label: tmp_path)
    monkeypatch.setattr(gate, "_ensure_browser_image", prepare)
    monkeypatch.setattr(gate, "_single", single)
    args = Namespace(command="pytest", leg="B", rest=["--", _P17])
    assert gate._dispatch_single(args, "P17-BROWSER-CONTROL") == gate.EXIT_GREEN
    assert prepared == [tmp_path / "browser-image.log"]
    assert len(seen) == 1
    spec = seen[0]
    assert spec.image == image_id
    assert spec.command[-2:] == ("--", _P17)
    assert _P7 not in spec.command
    assert not spec.network
    assert "--privileged" not in gate.create_args(spec, "owned-browser-data")


@pytest.mark.parametrize(
    ("failed_node", "marker", "expected"),
    [
        (_P17, "BrowserInfrastructureError: PORTAL_BROWSER_INFRA", gate.EXIT_INFRA),
        (_P17, "AssertionError: portal product failed", gate.EXIT_RED),
        (_P7, "BrowserInfrastructureError: PORTAL_BROWSER_INFRA", gate.EXIT_RED),
        (
            "tests/unit/dash/test_app.py::test_other",
            "BrowserInfrastructureError: PORTAL_BROWSER_INFRA",
            gate.EXIT_RED,
        ),
    ],
)
def test_actual_single_p17_classification_and_exact_case_summary(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    failed_node: str,
    marker: str,
    expected: int,
) -> None:
    report: dict[str, Any] = {
        "exit_status": 1,
        "outcomes": {"failed": 1},
        "deselected": 0,
        "failures": [{"id": failed_node, "kind": "failed", "lines": ["E   " + marker]}],
    }
    result = {"steps": {"pytest-B": {"exit": 1, "report": report}}}
    outcome = gate.ContainerOutcome("owned-data", 1, tmp_path / "pytest.log", result)
    monkeypatch.setattr(gate, "run_container", lambda *_args, **_kwargs: outcome)
    browser = {"id": "sha256:" + "c" * 64}
    code = gate._single(
        "pytest-B",
        gate.ContainerSpec("unused-image-data", ()),
        "P17-BROWSER-CONTROL",
        gate.PYTEST_TIMEOUT_S,
        run_dir=tmp_path,
        portal_browser=browser,
        browser_node=_P17,
    )
    assert code == expected
    summary = json.loads((tmp_path / "summary.json").read_text(encoding="utf-8"))
    assert summary["steps"]["pytest-B"]["report"] == report
    assert summary["portal_browser"] == browser
    assert summary["portal_browser_case"] == "portal-v2"
    assert summary["portal_browser_node"] == _P17
    assert summary["verdict"] == ("INFRA" if expected == gate.EXIT_INFRA else "RED")
    assert summary["label"] == "P17-BROWSER-CONTROL"
    assert any(
        line.startswith("RED P17-BROWSER-CONTROL:") for line in capsys.readouterr().out.splitlines()
    )


@pytest.mark.parametrize(
    ("failed_node", "expected"), [(_P7, gate.EXIT_INFRA), (_P17, gate.EXIT_RED)]
)
def test_actual_single_preserves_original_p7_default_summary(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, failed_node: str, expected: int
) -> None:
    report: dict[str, Any] = {
        "exit_status": 1,
        "outcomes": {"failed": 1},
        "deselected": 0,
        "failures": [
            {
                "id": failed_node,
                "kind": "failed",
                "lines": ["E   BrowserInfrastructureError: PORTAL_BROWSER_INFRA"],
            }
        ],
    }
    result = {"steps": {"pytest-B": {"exit": 1, "report": report}}}
    outcome = gate.ContainerOutcome("owned-data", 1, tmp_path / "pytest.log", result)
    monkeypatch.setattr(gate, "run_container", lambda *_args, **_kwargs: outcome)
    browser = {"id": "sha256:" + "d" * 64}
    code = gate._single(
        "pytest-B",
        gate.ContainerSpec("unused-image-data", ()),
        "P7-DEFAULT-CONTROL",
        gate.PYTEST_TIMEOUT_S,
        run_dir=tmp_path,
        portal_browser=browser,
    )
    assert code == expected
    summary = json.loads((tmp_path / "summary.json").read_text(encoding="utf-8"))
    assert summary.keys() == {"label", "head", "verdict", "findings", "steps", "portal_browser"}
    assert summary["portal_browser"] == browser
    assert summary["steps"]["pytest-B"]["report"] == report
    assert summary["verdict"] == ("INFRA" if expected == gate.EXIT_INFRA else "RED")
