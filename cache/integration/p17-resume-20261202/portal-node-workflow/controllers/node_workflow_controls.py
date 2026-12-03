"""UNRUN owner-controller proposal; load the real candidate, never launch qualification.

P6 may call run_controls from its existing Linux workflow-controller harness after
binding this file/candidate/base hashes. Simulated telemetry is controller DATA only.
"""

from __future__ import annotations

import importlib.util
import sys
from typing import TYPE_CHECKING, Any

import pytest

if TYPE_CHECKING:
    from pathlib import Path


def load(path: Path, name: str) -> Any:
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise RuntimeError("actual candidate workflow unavailable")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def run_controls(candidate: Path, parent: Path) -> None:
    """Parser/argv controls against actual candidate APIs; no child/image is launched."""
    if sys.platform != "linux":
        raise RuntimeError("owner-controlled Linux workflow tests only")
    q = load(candidate / "qualify.py", "p17_actual_node_qualify_candidate")
    baseline = load(parent / "qualify.py", "p17_actual_node_qualify_parent")
    r = q.receipt
    assert r.node_case_args("NODE", "portal-v2-contracts") == [
        "portal-node-contracts",
        "--label",
        "NODE",
    ]
    for value in ("portal-claude", "portal-v2", "run", "", "portal-v2-contracts --eval"):
        try:
            r.node_case_args("NODE", value)
        except r.ReceiptRefusedError:
            pass
        else:
            raise AssertionError("arbitrary case/command was accepted")
    common = ["/actual/frozen/source", "NODE", "--leg", "B", "--target", "x86"]
    for suffix in ([], ["--browser-case", "portal-claude"]):
        assert vars(q.options([*common, *suffix])) == vars(baseline.options([*common, *suffix]))
    accepted = q.options([*common, "--node-case", "portal-v2-contracts"])
    assert accepted.node_case == "portal-v2-contracts"
    assert accepted.selectors == []
    for rest in (
        ["--", "tests/unit"],
        ["--diagnostic"],
        ["--native-case", "brain-cli-approved-installed"],
        ["--browser-case", "portal-claude"],
        ["--final-delta", "/not-used/not-a-manifest.json"],
        ["--router-reason", "not admitted"],
        ["--show-passing-output"],
    ):
        with pytest.raises(SystemExit) as refused:
            q.options([*common, "--node-case", "portal-v2-contracts", *rest])
        assert refused.value.code == 2
    for leg, target in (("A", "x86"), ("B", "test7"), ("B", "test3")):
        with pytest.raises(SystemExit) as refused:
            q.options(
                [
                    "/actual/frozen/source",
                    "NODE",
                    "--leg",
                    leg,
                    "--target",
                    target,
                    "--node-case",
                    "portal-v2-contracts",
                ]
            )
        assert refused.value.code == 2
    # Original browser/default choices remain exactly the original API.
    assert r.browser_case_args("OLD", "portal-claude") == [
        "pytest",
        "--leg",
        "B",
        "--label",
        "OLD",
        "--",
        "tests/browser/portal_claude.py::test_real_chromium_claude_callbacks",
    ]
