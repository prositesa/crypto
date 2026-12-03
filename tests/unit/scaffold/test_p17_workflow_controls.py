"""Expose the existing composed workflow lifecycle matrix to official pytest scope."""

from __future__ import annotations

import ast
import contextlib
import json
import sys
from pathlib import Path

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.support.owned_subprocess import DescendantOwner, run_owned

FIXTURES = Path(__file__).resolve().parents[2] / "fixtures/p17_workflow_controls"


def _stage(offer: Path) -> None:
    manifest = json.loads((FIXTURES / "provenance.json").read_bytes())
    for name, row in manifest["files"].items():
        relative = Path(name)
        assert not relative.is_absolute()
        assert ".." not in relative.parts
        target = offer / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        captured = Path(row["fixture"])
        assert not captured.is_absolute()
        assert ".." not in captured.parts
        raw = (FIXTURES / captured).read_bytes()
        if target.suffix == ".py":
            compile(raw, name, "exec", dont_inherit=True)
        target.write_bytes(raw)
    node_source = offer / "controllers/node_flow_controls.py"
    for statement in ast.parse(node_source.read_bytes()).body:
        if (
            isinstance(statement, ast.Assign)
            and isinstance(statement.targets[0], ast.Name)
            and statement.targets[0].id == "PREGATE_CODE"
        ):
            compile(
                ast.literal_eval(statement.value),
                "original-controller-pregate",
                "exec",
                dont_inherit=True,
            )
            break
    else:
        raise AssertionError("original Node controller embedded source is absent")


def test_existing_composed_workflow_lifecycle(tmp_path: Path) -> None:
    offer = tmp_path / "offer"
    _stage(offer)
    command = [
        sys.executable,
        "-I",
        "-B",
        str(offer / "controllers/composed_flow_controls.py"),
        str(offer),
        str(offer / "original/browser_workflow_harness.py"),
    ]
    with contextlib.closing(DescendantOwner()) as owner:
        result = run_owned(
            command,
            cwd=offer,
            timeout_s=FUNCTIONAL_JOURNAL_WAIT_MS / 1000,
            owner=owner,
        )
    assert result.returncode == 0, result.stdout + "\n" + result.stderr
