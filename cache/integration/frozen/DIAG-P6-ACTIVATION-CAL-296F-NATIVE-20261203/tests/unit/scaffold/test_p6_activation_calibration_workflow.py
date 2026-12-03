"""Captured workflow DATA controllers; no router or product process is launched."""

from __future__ import annotations

import copy
import hashlib
import importlib.util
import json
import sys
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from scripts import linux_gate as gate

from tests.unit.scaffold.test_p6_activation_calibration_gate import CASE, RUN, _result

ASSETS = Path(__file__).parents[2] / "fixtures/workflow/p6_activation_calibration"
LABEL = "DIAG-P6-CALIBRATION-CONTROLLER"


@pytest.fixture
def workflow(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Any:
    manifest = json.loads((ASSETS / "manifest.json").read_bytes())
    directory = tmp_path / "workflow"
    directory.mkdir()
    for name in ("qualify.py", "run_with_receipt.py"):
        row = manifest["candidate"][name]
        raw = (ASSETS / row["name"]).read_bytes()
        assert len(raw) == row["bytes"]
        assert hashlib.sha256(raw).hexdigest() == row["sha256"]
        compile(raw, name, "exec", dont_inherit=True)
        (directory / name).write_bytes(raw)
    spec = importlib.util.spec_from_file_location(
        "_p6_calibration_workflow", directory / "qualify.py"
    )
    assert spec is not None
    assert spec.loader is not None
    module: Any = importlib.util.module_from_spec(spec)
    monkeypatch.setitem(sys.modules, spec.name, module)
    spec.loader.exec_module(module)
    module.CANON = tmp_path / "canonical"
    module.receipt.CANON = module.CANON
    return module


def _identity() -> dict[str, Any]:
    return {
        "head": "1" * 40,
        "tree": "3" * 40,
        "detached": True,
        "status_porcelain": [],
        "tracked_index_sha256": "4" * 64,
    }


def _evidence(directory: Path) -> tuple[dict[str, Any], dict[str, Any]]:
    summary, inputs = _result()
    summary.update(
        verdict="GREEN",
        qualification="DIAGNOSTIC_NOT_QUALIFYING",
        namespace_removed=True,
        native_case=CASE,
        head=inputs["head"],
        phase_accepted=False,
        pytest_leg_accepted=False,
        target={"name": "test", "hostname": "trader-test", "host": "root@172.31.0.3"},
        pack={"role_inputs": inputs},
        router={"run": RUN},
    )
    identity = _identity()
    run = {
        "state": "TERMINAL",
        "identity": "PROVEN_CLEAN_AND_UNCHANGED",
        "before": identity,
        "after": copy.deepcopy(identity),
        "exit": 0,
        "result_lines": [f"GREEN {LABEL}: {CASE} component only; synthetic DATA controller"],
    }
    directory.mkdir(parents=True, exist_ok=True)
    (directory / "summary.json").write_text(json.dumps(summary), encoding="utf-8")
    return summary, run


def _write_summary(directory: Path, summary: dict[str, Any]) -> None:
    (directory / "summary.json").write_text(json.dumps(summary), encoding="utf-8")


def test_closed_case_registration_and_options(workflow: Any) -> None:
    receipt = workflow.receipt
    assert receipt.native_case_target(CASE) == "test"
    assert receipt.NATIVE_CASE_QUALIFICATIONS[CASE] == "DIAGNOSTIC_NOT_QUALIFYING"
    assert receipt.native_case_args(LABEL, CASE) == [
        "router-pytest",
        "--leg",
        "B",
        "--label",
        LABEL,
        "--target",
        "test",
        "--root-control",
        CASE,
    ]
    args = workflow.options(
        [
            "source",
            LABEL,
            "--leg",
            "B",
            "--target",
            "test",
            "--native-case",
            CASE,
            "--diagnostic",
            "--router-reason",
            "actual native mount and retirement subject",
        ]
    )
    assert args.native_case == CASE
    assert args.diagnostic is True


@pytest.mark.parametrize(
    "changed",
    [
        ["--leg", "A"],
        ["--target", "x86"],
        ["--target", "test2"],
        ["--base", "a" * 40],
        ["--", "tests/unit"],
        ["--show-passing-output"],
    ],
)
def test_invalid_case_options_refuse_before_dispatch(workflow: Any, changed: list[str]) -> None:
    options = [
        "source",
        LABEL,
        "--leg",
        "B",
        "--target",
        "test",
        "--native-case",
        CASE,
        "--diagnostic",
        "--router-reason",
        "native subject",
    ]
    if changed[0] in {"--leg", "--target"}:
        options[options.index(changed[0]) + 1] = changed[1]
    else:
        options.extend(changed)
    with pytest.raises(SystemExit):
        workflow.options(options)


@pytest.mark.parametrize("omitted", ["--diagnostic", "--router-reason"])
def test_diagnostic_and_router_reason_are_mandatory(workflow: Any, omitted: str) -> None:
    options = [
        "source",
        LABEL,
        "--leg",
        "B",
        "--target",
        "test",
        "--native-case",
        CASE,
        "--diagnostic",
        "--router-reason",
        "native subject",
    ]
    index = options.index(omitted)
    del options[index : index + (2 if omitted == "--router-reason" else 1)]
    with pytest.raises(SystemExit):
        workflow.options(options)


def test_real_native_case_dispatch_and_strict_terminal_rejudge(
    workflow: Any,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    logs = tmp_path / "logs"
    run_dir = logs / "run-1"
    _, run = _evidence(run_dir)
    captured: list[dict[str, Any]] = []

    def receipted(
        frozen: Path, label: str, arguments: list[str], **kwargs: Any
    ) -> tuple[int, dict[str, Any]]:
        captured.append({"frozen": frozen, "label": label, "arguments": arguments, **kwargs})
        return 0, run

    monkeypatch.setattr(workflow.receipt, "run_receipted", receipted)
    args = SimpleNamespace(native_case=CASE, label=LABEL)
    data: dict[str, Any] = {}
    code, removable = workflow.native_case(
        gate.ROOT,
        args,
        run["before"],
        None,
        None,
        tmp_path / "output",
        logs,
        data,
    )
    assert code == 0
    assert removable is True
    assert data["status"] == "DIAGNOSTIC_COMPLETE"
    assert data["diagnostic"]["phase_accepted"] is False
    assert data["diagnostic"]["pytest_leg_accepted"] is False
    assert captured == [
        {
            "frozen": gate.ROOT,
            "label": LABEL,
            "arguments": workflow.receipt.native_case_args(LABEL, CASE),
            "delta": None,
            "pre": None,
            "expected": run["before"],
            "native_case": CASE,
            "diagnostic": True,
        }
    ]
    assert "_p6_activation_calibration_terminal_gate" not in sys.modules


@pytest.mark.parametrize(
    "fault",
    [
        "running",
        "identity",
        "target",
        "namespace",
        "snapshot",
        "storage",
        "key_intake",
        "clock_fault",
        "storage_mismatch",
        "source_pin",
        "renewed_warm",
        "phase_acceptance",
    ],
)
def test_incomplete_or_conflicting_native_summary_stays_unknown(
    workflow: Any,
    tmp_path: Path,
    fault: str,
) -> None:
    run_dir = tmp_path / "run"
    summary, run = _evidence(run_dir)
    calibration = summary["root_control"]["calibration"]
    if fault == "running":
        run["state"] = "RUNNING"
    elif fault == "identity":
        run["identity"] = "IDENTITY_UNPROVEN"
    elif fault == "target":
        summary["target"]["name"] = "test2"
    elif fault == "namespace":
        summary["namespace_removed"] = False
    elif fault == "snapshot":
        summary["steps"]["snapshot-after"]["exit"] = 1
    elif fault == "storage":
        summary["root_control"]["calibration_storage_retired"] = False
    elif fault == "key_intake":
        calibration["key_intake_closed"] = False
    elif fault == "clock_fault":
        calibration["cycles"][0]["activation"]["timing"]["faults"] = ["CLOCK_FAILED"]
    elif fault == "storage_mismatch":
        calibration["namespace"]["storage_context"]["owned_data"]["fsid"] = 92
    elif fault == "source_pin":
        summary["root_control_source"]["linux_gate.py"] = "0" * 64
    elif fault == "renewed_warm":
        calibration["cycles"][1]["activation"]["deadline_ns"] = 401
    else:
        summary["phase_accepted"] = True
    _write_summary(run_dir, summary)
    terminal = workflow.p6_diagnostic_terminal(run_dir, LABEL, run, CASE, frozen=gate.ROOT)
    assert terminal["observation"] == "UNKNOWN"
    assert terminal["exit"] == 3


def test_current_source_head_must_bind_paired_role_inputs(workflow: Any, tmp_path: Path) -> None:
    run_dir = tmp_path / "run"
    summary, run = _evidence(run_dir)
    summary["pack"]["role_inputs"]["head"] = "9" * 40
    summary["root_control"]["source_head"] = "9" * 40
    for cycle in summary["root_control"]["calibration"]["cycles"]:
        cycle["activation"]["source_head"] = "9" * 40
        cycle["activation"]["timing"]["source_reference"] = "9" * 40
        cycle["setup_timing"]["source_reference"] = "9" * 40
    assert (
        gate.root_role_findings(summary, summary["pack"]["role_inputs"], calibration=True, run=RUN)
        == []
    )
    _write_summary(run_dir, summary)
    terminal = workflow.p6_diagnostic_terminal(run_dir, LABEL, run, CASE, frozen=gate.ROOT)
    assert terminal["observation"] == "UNKNOWN"
    assert terminal["exit"] == 3


def test_red_timing_sample_preserves_red_and_never_qualifies(
    workflow: Any,
    tmp_path: Path,
) -> None:
    run_dir = tmp_path / "run"
    summary, run = _evidence(run_dir)
    summary["verdict"], summary["qualification"] = "RED", "UNQUALIFIED"
    summary["root_control"]["calibration"]["cycles"][0]["activation"]["timing"]["faults"] = [
        "CLOCK_FAILED"
    ]
    run["exit"] = 1
    run["result_lines"] = [f"RED {LABEL}: {CASE} component only; invalid timing DATA"]
    _write_summary(run_dir, summary)
    terminal = workflow.p6_diagnostic_terminal(run_dir, LABEL, run, CASE, frozen=gate.ROOT)
    assert terminal["observation"] == "RED"
    assert terminal["exit"] == 1
    assert terminal["phase_accepted"] is False
    assert terminal["pytest_leg_accepted"] is False


@pytest.mark.parametrize(
    "case",
    [
        CASE,
        "p6-native-capabilities",
        "p6-native-engine-prerequisite",
        "p6-native-image-build",
    ],
)
@pytest.mark.parametrize("interrupted", [False, True])
def test_actual_receipt_dispatch_uses_existing_diagnostic_lifetime(
    workflow: Any,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    case: str,
    interrupted: bool,
) -> None:
    receipt = workflow.receipt
    wt, gitdir = tmp_path / "worktree", tmp_path / "gitdir"
    wt.mkdir()
    gitdir.mkdir()
    before = _identity()
    calls: list[list[str]] = []
    monkeypatch.setattr(receipt, "ident", lambda _: copy.deepcopy(before))

    def git(_path: Path, *args: str, **_kwargs: object) -> Any:
        if args == ("rev-parse", "--absolute-git-dir"):
            return SimpleNamespace(stdout=str(gitdir), stderr="", returncode=0)
        if args[:2] == ("worktree", "lock"):
            (gitdir / "locked").write_text(args[3], encoding="utf-8")
        elif args[:2] == ("worktree", "unlock"):
            (gitdir / "locked").unlink()
        else:
            raise AssertionError(args)
        return SimpleNamespace(stdout="", stderr="", returncode=0)

    class Child:
        pid = 123456

        def __init__(self, args: list[str], **kwargs: Any) -> None:
            calls.append(args)
            kwargs["stdout"].write(f"GREEN {LABEL}: {case} component only; fixture\n".encode())

        def wait(self) -> int:
            if interrupted:
                raise KeyboardInterrupt
            return 0

    monkeypatch.setattr(receipt, "git", git)
    monkeypatch.setattr(receipt.subprocess, "Popen", Child)
    arguments = receipt.native_case_args(LABEL, case)
    if interrupted:
        with pytest.raises(KeyboardInterrupt):
            receipt.run_receipted(
                wt,
                LABEL,
                arguments,
                diagnostic=True,
                expected=before,
                native_case=case,
            )
        assert (gitdir / "locked").is_file()
        assert len(list((gitdir / "receipt-runs").iterdir())) == 1
        record = json.loads(
            (receipt.CANON / ".cache/integration/receipts" / f"{LABEL}.json").read_bytes()
        )
        assert record["state"] == "RUNNING"
        assert record["identity"] == "IDENTITY_UNPROVEN"
        assert calls == [[sys.executable, "-I", "scripts/linux_gate.py", *arguments]]
        return
    code, record = receipt.run_receipted(
        wt,
        LABEL,
        arguments,
        diagnostic=True,
        expected=before,
        native_case=case,
    )
    assert code == 0
    assert record["state"] == "TERMINAL"
    assert record["scope"] == "DIAGNOSTIC_NOT_QUALIFYING"
    assert record["identity"] == "PROVEN_CLEAN_AND_UNCHANGED"
    assert calls == [[sys.executable, "-I", "scripts/linux_gate.py", *arguments]]
    assert not (gitdir / "locked").exists()
    assert list((gitdir / "receipt-runs").iterdir()) == []


@pytest.mark.parametrize("fault", ["target", "diagnostic"])
def test_receipt_rejects_malformed_direct_dispatch_before_child(
    workflow: Any,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    fault: str,
) -> None:
    receipt = workflow.receipt
    before = _identity()
    monkeypatch.setattr(receipt, "ident", lambda _: copy.deepcopy(before))

    def forbidden(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("a rejected dispatch cannot start a child")

    monkeypatch.setattr(receipt.subprocess, "Popen", forbidden)
    arguments = receipt.native_case_args(LABEL, CASE)
    if fault == "target":
        arguments[arguments.index("--target") + 1] = "test2"
    with pytest.raises(receipt.ReceiptRefusedError, match="NATIVE_CASE"):
        receipt.run_receipted(
            tmp_path,
            LABEL,
            arguments,
            diagnostic=fault != "diagnostic",
            expected=before,
            native_case=CASE,
        )
