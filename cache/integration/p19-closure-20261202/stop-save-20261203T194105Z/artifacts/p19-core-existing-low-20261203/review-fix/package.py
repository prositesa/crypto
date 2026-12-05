"""Package this staged child; no Git/source writes and no runtime import."""

import difflib
import hashlib
import json
from pathlib import Path

STAGE = Path(__file__).resolve().parent
ROOT = Path("C:/Users/NSDAA/.codex/worktrees/phase19-core-existing-source/CRYPTO")
before = json.loads((STAGE / "before-pins.json").read_text(encoding="utf-8"))
pins = []
diff = []
for item in before:
    relative = item["path"]
    old, new = (ROOT / relative).read_bytes(), (STAGE / relative).read_bytes()
    assert hashlib.sha256(old).hexdigest() == item["sha256"], relative
    pins.append({"path": relative, "before_sha256": item["sha256"],
                 "after_sha256": hashlib.sha256(new).hexdigest(), "changed": old != new})
    if old != new:
        diff.extend(difflib.unified_diff(old.decode().splitlines(keepends=True),
                    new.decode().splitlines(keepends=True),
                    fromfile="a/" + relative, tofile="b/" + relative))
patch = STAGE / "core-existing-review-source.patch"
patch.write_text("".join(diff), encoding="utf-8", newline="\n")
control = STAGE / "controls/test_existing_core_terminal_io.py"
control_relative = "tests/unit/store/" + control.name
control_patch = STAGE / "core-existing-review-controls.patch"
control_patch.write_text("".join(difflib.unified_diff([], control.read_text().splitlines(keepends=True),
                         fromfile="/dev/null", tofile="b/" + control_relative)),
                         encoding="utf-8", newline="\n")
proof = {
    "status": "FROZEN_UNAPPLIED_UNRUN",
    "receiver": str(ROOT), "source_pins": pins,
    "source_patch": {"path": str(patch), "sha256": hashlib.sha256(patch.read_bytes()).hexdigest()},
    "control_patch": {"path": str(control_patch), "sha256": hashlib.sha256(control_patch.read_bytes()).hexdigest()},
    "control": {"path": control_relative, "staged_path": str(control),
                "sha256": hashlib.sha256(control.read_bytes()).hexdigest(),
                "direct_functions": 3, "parameter_cases": 12},
    "source_checks": {"AST_compile": "PASS_3", "Ruff": "PASS_3",
                      "strict_actual_shadow_mypy": "PASS_4_including_control"},
    "control_checks": {"AST_compile": "PASS", "embedded_child_compile": "PASS", "Ruff": "PASS"},
    "git_apply_check": "NOT_RUN_PARENT_TO_APPLY",
    "behavior": "UNRUN_NO_IMPORTS_NO_PYTEST_NO_LINUX_NO_SSH_NO_SYNC",
    "unchanged_root_positive": "tests/unit/service/test_existing_core_startup.py::test_existing_core_startup_revocation_before_commit_rolls_back_original_audit",
    "APIs": [
        "WriterConnection.record_existing_core_failure(error: BaseException) -> None",
        "Store.open_existing_core_reader(settings, *, writer, check, deadline_ns) -> ReaderConnection",
        "Store.existing_core_debt: bool (reader Store reports only its own actual raw read custody)",
        "ReaderConnection.existing_core_debt: bool",
        "ReaderConnection.existing_core_retirement_failed: bool (actual uncertain cleanup only)"
    ],
    "repairs": [
        "OPEN1 existing-Core terminal failure dispatch applies outside startup; native fatal error is recorded before transaction-state query/ROLLBACK/close",
        "OPEN2 ordinary rolled-back cancellation is history, not terminal debt; healthy verification/next startup and clean retirement remain usable",
        "OPEN3 bound original reader retains raw before config and reports actual driver/cleanup failure into same parent before native cleanup",
        "Before BEGIN/COMMIT, recheck irreversible terminal state without reusing the expired startup deadline",
        "Actual live/uncertain read raw prevents dependent original writer raw/pin/kernel retirement"
    ],
    "limitations": [
        "Typed driver-fault injection is component coverage, not native disk-failure qualification",
        "The independent integrated review and actual Linux controls remain pending with Root",
        "No high-layer files or original receiver files modified; writer_lock child byte-identical"
    ]
}
(STAGE / "sourceproof.json").write_text(json.dumps(proof, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"pins": pins, "source_patch": proof["source_patch"],
                  "control_patch": proof["control_patch"], "control": proof["control"]}, indent=2))
