"""The native lock probe uses the same POSIX path when built on Windows."""

import ast
from pathlib import PureWindowsPath

import pytest
from scripts import linux_gate as gate


@pytest.mark.parametrize("metadata", [False, True])
def test_original_lock_probe_keeps_the_posix_target_on_a_windows_builder(
    monkeypatch: pytest.MonkeyPatch, metadata: bool
) -> None:
    monkeypatch.setattr(gate, "Path", PureWindowsPath)
    source = gate._p6_role_lock_metadata_source() if metadata else gate._p6_role_lock_probe_source()
    tree = ast.parse(source)
    assignment = next(
        node
        for node in tree.body
        if isinstance(node, ast.Assign)
        and any(isinstance(target, ast.Name) and target.id == "path" for target in node.targets)
    )
    assert isinstance(assignment.value, ast.Call)
    assert isinstance(assignment.value.args[0], ast.Constant)
    assert assignment.value.args[0].value == f"{gate.ROUTER_RUNS}/{gate.ROUTER_LOCK_NAME}"
