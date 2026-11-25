"""One original Linux x86 DIAG for the nine own-workflow controls, then archive."""

from __future__ import annotations

# ruff: noqa: INP001, T201 -- Fixed local original-workflow control coordinator.
import argparse
import hashlib
import importlib.util
import json
import sys
import zipfile
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from types import ModuleType

C = Path("C:/Users/NSDAA/CRYPTO")
A = Path(__file__).resolve().parent
HEAD = "73768959738008a3ae79e310128c6d67f3198fbf"
SOURCE = C / ".cache/integration/frozen/DIAG-P7-SIGNIN-TTL-7376895-TEST2-20261125"
LABEL = "DIAG-P7-DISPOSITION9-7376895-X86-20261125"
FILES = ("disposition_selfcheck.py", "native_disposition.py", "namespace_mechanics.py")


def load(path: Path) -> ModuleType:
    spec = importlib.util.spec_from_file_location("p7_disposition_control_qualify", path)
    if spec is None or spec.loader is None:
        raise RuntimeError("Original qualifying workflow unavailable")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def execute(*, unknown_root_only: bool = False) -> int:
    label = "DIAG-P7-UNKNOWN2-7376895-X86-20261125" if unknown_root_only else LABEL
    q = load(C / "_wf/claude-85437152/qualify.py")
    source_before = q.receipt.ident(SOURCE)
    if source_before["head"] != HEAD or source_before["status_porcelain"]:
        raise RuntimeError("Exact held clean source required")
    output = A / ("linux-unknown-controls" if unknown_root_only else "linux-controls")
    parent = C / ".cache/integration/frozen"
    frozen = parent / label
    if q.receipt.present(frozen) or output.exists():
        raise RuntimeError("Fresh control names required; preserve prior evidence")
    output.mkdir(exist_ok=False)
    q.receipt.git(C, "worktree", "add", "--detach", str(frozen), HEAD)
    fixture = frozen / ".cache/p7-disposition-controls"
    fixture.mkdir(parents=True, exist_ok=False)
    pins = {}
    for name in FILES:
        raw = (A / name).read_bytes()
        (fixture / name).write_bytes(raw)
        pins[name] = hashlib.sha256(raw).hexdigest()
    actual = q.receipt.ident(frozen)
    if actual["head"] != HEAD or not actual["detached"] or actual["status_porcelain"]:
        raise RuntimeError("Fresh frozen source identity refused; preserve it")
    args = [
        "run",
        "--label",
        label,
        "--",
        "/opt/venv/bin/python",
        "-I",
        "-B",
        "/src/.cache/p7-disposition-controls/disposition_selfcheck.py",
    ]
    if unknown_root_only:
        args.append("--unknown-root-only")
    q.receipt.write_json(
        output / "COMMAND.json",
        {
            "scope": "OWN_FD_TIMER_AND_LITERAL_ROOT_PROJECTION_NOT_NATIVE_DISPOSITION",
            "head": HEAD,
            "label": label,
            "source": str(SOURCE),
            "frozen": str(frozen),
            "before": actual,
            "argv": [str(sys.executable), "-I", "scripts/linux_gate.py", *args],
            "explicit_workflow_CACHE_files": pins,
            "tracked_source_delta": [],
        },
    )
    code, receipt = q.receipt.run_receipted(frozen, label, args, diagnostic=True, expected=actual)
    q.receipt.write_json(
        output / "RESULT.json",
        {
            "head": HEAD,
            "label": label,
            "exit": code,
            "receipt": receipt,
            "pins": pins,
            "workflow_only": True,
            "native_or_phase": False,
        },
    )
    # Actual runner leaves live under THIS fresh frozen path, never under C/SOURCE.
    leaves = q.collected_logs(frozen / ".cache/linux-gate" / label, "linux-gate")
    if not any(name.endswith("/summary.json") for name in leaves) or not any(
        name.endswith(".log") for name in leaves
    ):
        raise RuntimeError("Actual Gate summary/log leaves absent; preserve frozen source")
    archive, digest = q.archive_logs(output, frozen, label)
    with zipfile.ZipFile(archive) as saved:
        if any(name not in saved.namelist() for name in leaves):
            raise RuntimeError("Actual Gate leaves missing from archive; preserve frozen source")
    q.receipt.write_json(
        A / ("UNKNOWN_CONTROL_ARCHIVE.json" if unknown_root_only else "CONTROL_ARCHIVE.json"),
        {
            "archive": str(archive),
            "sha256": digest,
            "actual_gate_leaves": sorted(leaves),
            "receipt": str(C / ".cache/integration/receipts" / (label + ".json")),
        },
    )
    args_for_terminal = argparse.Namespace(label=label, target="x86")
    if not q.terminal_summary(frozen, args_for_terminal, receipt):
        raise RuntimeError("Original terminal/identity check refused; preserve frozen source")
    if not q.receipt.unchanged(source_before, q.receipt.ident(SOURCE)):
        raise RuntimeError("Incident held source changed; preserve controls frozen source")
    q.cleanup(frozen, parent, SOURCE, actual)
    q.receipt.write_json(
        A / ("UNKNOWN_CONTROL_CLEANUP.json" if unknown_root_only else "CONTROL_CLEANUP.json"),
        {
            "owned_frozen_removed": not q.receipt.present(frozen),
            "archive_sha256": digest,
            "incident_source_held": True,
            "case_or_native_acceptance": False,
        },
    )
    print(json.dumps({"exit": code, "archive": str(archive), "sha256": digest}))
    return int(code)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--unknown-root-only", action="store_true")
    options = parser.parse_args()
    raise SystemExit(execute(unknown_root_only=options.unknown_root_only))
