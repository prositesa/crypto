"""The native lock probe uses the same POSIX path when built on Windows."""

import ast
from pathlib import Path, PureWindowsPath
from types import SimpleNamespace
from typing import cast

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


@pytest.mark.parametrize(
    ("code", "output", "expected"),
    [
        (0, "ROOT-ROLE-LOCK-BUSY\n", "P6 router lock metadata busy"),
        (0, "ROOT-ROLE-LOCK-ABSENT\n", "P6 router lock metadata absent"),
        (
            3,
            'Traceback:\n  File "<string>", line 42\nNameError: withheld detail\n',
            "P6 router lock metadata probe exit 3; type NameError; source line 42",
        ),
    ],
)
def test_lock_metadata_reports_bounded_failure_without_raw_output(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, code: int, output: str, expected: str
) -> None:
    target = SimpleNamespace(name="test")

    class Link:
        def __init__(self) -> None:
            self.target = target

        def remote(self, command: str, *, cwd: Path) -> tuple[int, str]:
            assert "ROOT-ROLE-LOCK-METADATA" in command
            assert cwd == tmp_path
            return code, output

    monkeypatch.setattr(gate, "router_target", lambda **_kwargs: target)
    monkeypatch.setattr(gate, "check_target", lambda _link, _cwd: None)
    with pytest.raises(gate.InfraError) as caught:
        gate.observe_p6_original_lock(cast("gate.RouterLink", Link()), cwd=tmp_path)
    assert str(caught.value) == expected
