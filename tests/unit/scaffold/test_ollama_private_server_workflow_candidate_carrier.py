"""Exact proposed workflow transport; no tool adoption or runtime witness."""

from __future__ import annotations

import hashlib
import os
import sys
from pathlib import Path

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.support.owned_subprocess import run_owned

_FIXTURES = Path(__file__).resolve().parents[2] / "support/ollama_private_server_workflow_fixture"
_EXPECTED: dict[str, str] = {
    "qualify.py": "992e9124b8096773020a89fde30d49d0d81cd98855b33abc43342dc983369916",
    "run_with_receipt.py": "652d2312c9087f8b86620ccc3f50e7afef8b8e985a59b3fa4898a837199988e4",
}
_CONTROL_CASES = 47

_INNER_SOURCE = r'''"""Closed new-case workflow controls; no runtime witness."""

from __future__ import annotations

import hashlib
import importlib.util
import json
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

_CASE = "ollama-private-server-0.40.3"
_LABEL = "OLLAMA-WORKFLOW"


def _tools() -> tuple[Any, Any]:
    path = Path(__file__).with_name("candidate") / "qualify.py"
    spec = importlib.util.spec_from_file_location("ollama_workflow_candidate", path)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module, module.receipt


def test_imports_only_the_pinned_sibling_receipt() -> None:
    qualify, receipt = _tools()
    sibling = Path(__file__).with_name("candidate") / "run_with_receipt.py"
    assert Path(qualify.receipt.__file__).resolve() == sibling.resolve()
    assert receipt is qualify.receipt


def test_new_case_has_exact_closed_argv_without_ordinary_leg_acceptance() -> None:
    qualify, receipt = _tools()
    command = receipt.native_case_args(_LABEL, _CASE)
    assert command == [
        "router-pytest",
        "--leg",
        "B",
        "--label",
        _LABEL,
        "--target",
        "test3",
        "--root-control",
        _CASE,
    ]
    parsed = qualify.options(
        ["SOURCE", _LABEL, "--leg", "B", "--target", "test3", "--native-case", _CASE]
    )
    assert parsed.native_case == _CASE
    assert not parsed.diagnostic
    assert not parsed.selectors
    assert receipt.NATIVE_CASE_QUALIFICATIONS[_CASE] == "DIAGNOSTIC_NOT_QUALIFYING"
    with pytest.raises(receipt.ReceiptRefusedError):
        receipt.command_leg(command)


@pytest.mark.parametrize(
    "arguments",
    [
        ["--leg", "A", "--target", "test3"],
        ["--leg", "B", "--target", "x86"],
        ["--leg", "B", "--target", "test"],
        ["--leg", "B", "--target", "test2"],
        ["--leg", "B", "--target", "test3", "--diagnostic"],
        ["--leg", "B", "--target", "test3", "--router-reason", "unbound"],
        ["--leg", "B", "--target", "test3", "--show-passing-output"],
        ["--leg", "B", "--target", "test3", "--browser-case", "portal-claude"],
        ["--leg", "B", "--target", "test3", "--native-batch", "missing.json"],
        ["--leg", "B", "--target", "test3", "--join-native-batch"],
        ["--leg", "B", "--target", "test3", "--focused-proof", "FOCUS"],
        ["--leg", "B", "--target", "test3", "--final-delta", "missing.json"],
        ["--leg", "B", "--target", "test3", "--", "tests/extra.py"],
        ["--leg", "B", "--target", "test3", "--", "--extra"],
        ["--leg", "B", "--target", "test3", "--unlisted"],
        ["--leg", "B", "--target", "test3", "extra-positional"],
    ],
)
def test_new_case_refuses_other_target_leg_selection_or_extra_arguments(
    arguments: list[str],
) -> None:
    qualify, _receipt = _tools()
    with pytest.raises(SystemExit):
        qualify.options(["SOURCE", _LABEL, "--native-case", _CASE, *arguments])


def test_existing_case_choices_keep_their_original_boundary() -> None:
    qualify, receipt = _tools()
    assert receipt.native_case_target("grok-private-tree-1.0.52") == "test3"
    assert receipt.NATIVE_CASE_QUALIFICATIONS["grok-private-tree-1.0.52"] == (
        "DIAGNOSTIC_NOT_QUALIFYING"
    )
    assert (
        qualify.options(
            ["SOURCE", "CLAUDE", "--leg", "B", "--browser-case", "portal-claude"]
        ).browser_case
        == "portal-claude"
    )
    assert (
        qualify.options(
            [
                "SOURCE",
                "P6",
                "--leg",
                "B",
                "--target",
                "test",
                "--native-case",
                "p6-native-capabilities",
                "--diagnostic",
                "--router-reason",
                "OS capability",
            ]
        ).native_case
        == "p6-native-capabilities"
    )


def _native(code: int = 0) -> tuple[Any, Any, dict[str, Any], dict[str, Any]]:
    qualify, receipt = _tools()
    before = {
        "head": "a" * 40,
        "tree": "b" * 40,
        "tracked_index_sha256": "c" * 64,
        "detached": True,
        "status_porcelain": [],
    }
    verdict = "GREEN" if code == 0 else "RED"
    summary = {
        "target": {"name": "test3", "hostname": "trader-test3", "host": "root@172.31.0.5"},
        "pytest_leg_accepted": False,
        "phase_accepted": False,
        "namespace_removed": True,
        "complete": True,
        "verdict": verdict,
        "qualification": "DIAGNOSTIC_NOT_QUALIFYING" if code == 0 else "UNQUALIFIED",
        "steps": {"snapshot-after": {"exit": 0}},
        "root_control": {
            "case": _CASE,
            "source_head": before["head"],
            "source_sha256": "d" * 64,
            "source_files": 9,
        },
        "pack": {
            "role_inputs": {
                "head": before["head"],
                "source_sha256": "d" * 64,
                "source_files": 9,
            }
        },
    }
    run = {
        "state": "TERMINAL",
        "identity": "PROVEN_CLEAN_AND_UNCHANGED",
        "exit": code,
        "before": before,
        "after": dict(before),
        "result_lines": [f"{verdict} {_LABEL}: {_CASE} component only; retained"],
    }
    return qualify, receipt, summary, run


@pytest.mark.parametrize("code", [0, 1])
def test_new_terminal_binds_only_the_actual_protected_snapshot(tmp_path: Path, code: int) -> None:
    qualify, _receipt, summary, run = _native(code)
    raw = json.dumps(summary).encode("utf-8")
    (tmp_path / "summary.json").write_bytes(raw)
    assert qualify.native_case_terminal(
        tmp_path, SimpleNamespace(native_case=_CASE, label=_LABEL), run
    ) == (
        "NATIVE_CASE_GREEN" if code == 0 else "NATIVE_CASE_RED",
        True,
        hashlib.sha256(raw).hexdigest(),
    )
    assert "current_producer" not in summary["pack"]["role_inputs"]
    assert summary["phase_accepted"] is False
    assert summary["pytest_leg_accepted"] is False


@pytest.mark.parametrize(
    ("scope", "path", "value", "remove"),
    [
        ("summary", ("root_control", "source_head"), "0" * 40, False),
        ("summary", ("pack", "role_inputs", "head"), "0" * 40, False),
        ("summary", ("pack", "role_inputs", "source_sha256"), None, True),
        ("summary", ("pack", "role_inputs", "source_sha256"), "not-a-sha", False),
        ("summary", ("pack", "role_inputs", "source_sha256"), True, False),
        ("summary", ("root_control", "source_sha256"), "0" * 64, False),
        ("summary", ("pack", "role_inputs", "source_files"), None, True),
        ("summary", ("pack", "role_inputs", "source_files"), True, False),
        ("summary", ("pack", "role_inputs", "source_files"), 0, False),
        ("summary", ("root_control", "source_files"), 8, False),
        ("summary", ("steps",), {}, False),
        ("summary", ("steps", "snapshot-after", "exit"), False, False),
        ("summary", ("steps", "snapshot-after", "exit"), 1, False),
        ("summary", ("namespace_removed",), False, False),
        ("summary", ("namespace_removed",), 1, False),
        ("run", ("after", "tree"), "0" * 40, False),
        ("summary", ("phase_accepted",), True, False),
        ("summary", ("pytest_leg_accepted",), True, False),
        ("summary", ("target", "name"), "test2", False),
        ("summary", ("qualification",), "NATIVE_OLLAMA_MODEL_STORE_COMPONENT_ONLY", False),
        ("summary", ("root_control", "case"), "grok-private-tree-1.0.52", False),
        ("summary", ("complete",), False, False),
        ("run", ("result_lines",), ["GREEN foreign case"], False),
        ("run", ("state",), "RUNNING", False),
        ("run", ("identity",), "IDENTITY_UNPROVEN", False),
    ],
    ids=[
        "control-head",
        "input-head",
        "sha-missing",
        "sha-invalid",
        "sha-type",
        "control-sha",
        "count-missing",
        "count-bool",
        "count-zero",
        "control-count",
        "snapshot-missing",
        "snapshot-bool",
        "snapshot-nonzero",
        "namespace-false",
        "namespace-integer",
        "after",
        "phase",
        "pytest",
        "target",
        "qualification",
        "case",
        "complete",
        "result",
        "state",
        "identity",
    ],
)
def test_new_terminal_keeps_changed_or_missing_source_facts_unproven(
    tmp_path: Path,
    scope: str,
    path: tuple[str, ...],
    value: object,
    *,
    remove: bool,
) -> None:
    qualify, _receipt, summary, run = _native()
    assert scope in {"summary", "run"}
    assert path
    target = summary if scope == "summary" else run
    for segment in path[:-1]:
        target = target[segment]
    if remove:
        target.pop(path[-1])
    else:
        target[path[-1]] = value
    (tmp_path / "summary.json").write_text(json.dumps(summary), encoding="utf-8")
    assert qualify.native_case_terminal(
        tmp_path, SimpleNamespace(native_case=_CASE, label=_LABEL), run
    ) == ("NATIVE_CASE_TERMINALITY_OR_IDENTITY_UNPROVEN", False, None)


def test_new_case_requires_frozen_pregate_before_any_child(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _qualify, receipt, _summary, run = _native()
    monkeypatch.setattr(receipt, "CANON", tmp_path)
    monkeypatch.setattr(receipt, "ident", lambda _path: run["before"])

    def forbidden(*_args: object, **_kwargs: object) -> None:
        pytest.fail("workflow validation launched a child")

    monkeypatch.setattr(receipt.subprocess, "Popen", forbidden)
    with pytest.raises(receipt.ReceiptRefusedError, match="NATIVE_CASE"):
        receipt.run_receipted(
            tmp_path,
            _LABEL,
            receipt.native_case_args(_LABEL, _CASE),
            native_case=_CASE,
            expected=run["before"],
            pre=None,
        )
'''


def test_ollama_private_server_workflow_candidate_boundary(tmp_path: Path) -> None:
    candidate = tmp_path / "candidate"
    candidate.mkdir(mode=0o700)
    tools = candidate / "candidate"
    tools.mkdir(mode=0o700)
    targets: dict[str, Path] = {}
    for name, expected in _EXPECTED.items():
        source = _FIXTURES / (name + ".txt")
        assert source.is_file()
        assert not source.is_symlink()
        data = source.read_bytes()
        assert hashlib.sha256(data).hexdigest() == expected
        target = tools / name
        with target.open("xb") as stream:
            assert stream.write(data) == len(data)
        target.chmod(0o444)
        assert hashlib.sha256(target.read_bytes()).hexdigest() == expected
        targets[name] = target
    direct = candidate / "test_ollama_private_server_workflow.py"
    controls = _INNER_SOURCE.encode("utf-8")
    compile(controls, str(direct), "exec")
    with direct.open("xb") as stream:
        assert stream.write(controls) == len(controls)
    direct.chmod(0o444)
    environment = {"PATH": os.defpath}
    for name in ("PYTHONUTF8", "LANG", "LC_ALL", "TZ"):
        value = os.environ.get(name)
        if value is not None:
            environment[name] = value
    completed = run_owned(
        [
            sys.executable,
            "-I",
            "-B",
            "-m",
            "pytest",
            "-q",
            "--noconftest",
            "-p",
            "no:cacheprovider",
            str(direct),
        ],
        cwd=candidate,
        env=environment,
        encoding="utf-8",
        timeout_s=FUNCTIONAL_JOURNAL_WAIT_MS / 1000,
    )
    sys.stdout.write(completed.stdout)
    sys.stderr.write(completed.stderr)
    assert completed.returncode == 0, completed.stdout + completed.stderr
    assert f"{_CONTROL_CASES} passed" in completed.stdout
    assert direct.read_bytes() == controls
    for name, expected in _EXPECTED.items():
        assert hashlib.sha256(targets[name].read_bytes()).hexdigest() == expected
        assert hashlib.sha256((_FIXTURES / (name + ".txt")).read_bytes()).hexdigest() == expected
