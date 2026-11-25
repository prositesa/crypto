"""V9 actual4aec scoped context; target custody stays HELD and execution is external."""

from __future__ import annotations

# ruff: noqa: INP001, S603, S607 -- Original local metadata readers and Git only.
import hashlib
import importlib.util
import json
import subprocess
import sys
from pathlib import Path
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from collections.abc import Mapping
    from types import ModuleType

C = Path("C:/Users/NSDAA/CRYPTO")
A = Path(__file__).resolve().parent
HEAD = "4aecf462bc1aef844a47586f43a1084f41abb5dc"
V8 = A.parent / "v8-current-1c6c-preparation"
PRIOR = "1c6ce335f957223713717f71166d114ab99835e5"
PRIOR_SOURCE = C / ".cache/integration/frozen/PREP-P6-CORE-PORTAL-1C6C-V8-20261125"
CLEANUP = C / ".cache/integration/p6-closed-hardlink-source-01a20b61/v1"
CLEANUP_SOURCE = C / ".claude/worktrees/p6-closed-hardlinks-01a20b61"
CLEANUP_HEAD = "bb119ed808a243481708d6c01690be1dcbb799bf"
PREGATE_BASE = "dd5b00d725712447edc6f3834208ada9f68d7805"
W_REVIEW = (
    C
    / ".cache/p7-claude-provider/continuation-20261124"
    / "p7-test2-6404-public-read-20261125/source2-admission-r1"
    / "independent-source-review-53273bd3.json"
)
W_HEAD = "53273bd3d0af12ccabe84f97cc61ba5d7d422948"


def _require(ok: object, reason: str) -> None:
    if not ok:
        raise RuntimeError(reason)


def _object(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_bytes())
    if not isinstance(value, dict):
        raise TypeError("Actual published metadata object required")
    return value


def _pinned(path: Path, pin: str) -> dict[str, Any]:
    _require(hashlib.sha256(path.read_bytes()).hexdigest() == pin, "Actual metadata changed")
    return _object(path)


def _load(path: Path, name: str) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise RuntimeError("Original metadata reader unavailable")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def _git(source: Path, *arguments: str) -> bytes:
    return subprocess.check_output(["git", "-C", str(source), *arguments])


def _tree(source: Path, head: str) -> dict[str, list[str]]:
    return {
        row.split(b"\t", 1)[1].decode(): row.split(b"\t", 1)[0].decode().split()
        for row in _git(source, "ls-tree", "-rz", head).split(b"\0")
        if row
    }


def _binding() -> dict[str, Any]:
    binding = _object(A / "BINDINGS.json")
    _require(HEAD != "UNBOUND" and binding["head"] == HEAD, "V9_FUTURE_HEAD_UNBOUND_HOLD")
    _require(
        not binding["pregate_actual_schema_binding_pending"], "Actual PG producer binding pending"
    )
    return binding


def verify_ready(source: Path, before: Mapping[str, Any]) -> None:
    """Reuse retained facts and actual changed inputs; never promote old91/current whole GREEN."""
    binding = _binding()
    _require(
        before["head"] == HEAD
        and not before["status_porcelain"]
        and before["tree"] == binding["tree"]
        and source.resolve() == Path(binding["source"]).resolve(),
        "Exact actual future clean carrier required",
    )
    _verify_retained_v8()
    tree = _tree(source, HEAD)
    reviewed = _tree(CLEANUP_SOURCE, CLEANUP_HEAD)
    _require(
        {path: row for path, row in tree.items() if not path.startswith("docs/")}
        == {path: row for path, row in reviewed.items() if not path.startswith("docs/")},
        "Carrier has source outside the actual returned W2 plus cleanup2 context",
    )
    _verify_cleanup_and_default_witness(source, tree, binding)
    _verify_reviewed_build_rows(tree)
    _verify_current_pregate(before, binding)
    # Namespace custody and Root one-invocation decision stay external. Whole
    # B/HYG/PAPER/production None budgets/phase/installed defaults stay OPEN.


def _verify_retained_v8() -> None:
    _require(
        hashlib.sha256((V8 / "component_ready.py").read_bytes()).hexdigest()
        == "679cf1d8f40194ce1e92dbef2e977803981cb81dcda360c6d99fd779e6e5e7fc",
        "Reviewed original V8 metadata reader changed",
    )
    q = _load(C / "_wf/claude-85437152/qualify.py", "p6_v9_original_qualify_metadata")
    before = q.receipt.ident(PRIOR_SOURCE)
    _require(before["head"] == PRIOR and not before["status_porcelain"], "Retained1c6 changed")
    prior = _load(V8 / "component_ready.py", "p6_v9_retained_original_v8")
    prior.verify_ready(PRIOR_SOURCE, before)
    _require(q.receipt.unchanged(before, q.receipt.ident(PRIOR_SOURCE)), "Retained1c6 changed")


def _verify_cleanup_and_default_witness(
    source: Path, tree: Mapping[str, list[str]], binding: Mapping[str, Any]
) -> None:
    delivery = _pinned(
        CLEANUP / "SOURCE-DELIVERY.json",
        "5dc18b533e0d07fe05b49b9c377d3d50f1f686cac6169a8a920dc6b7635df271",
    )
    guard = _pinned(CLEANUP / "SOURCE-GUARD.json", delivery["source_guard_sha256"])
    _require(
        guard["actual_head"] == CLEANUP_HEAD and guard["production_exact_627"] is True,
        "Actual closed-link source context changed",
    )
    review = _pinned(Path(binding["cleanup_review_path"]), binding["cleanup_review_sha256"])
    # Consume the actual SAME final producer fields and scoped conclusion;
    # no whole-source or phase status is derived from the scoped C0.
    _require(
        review["status"] == binding["cleanup_review_status"]
        and review["actual_source_closed0_in_stated_scope"] is True
        and review["findings"] == []
        and review["actual_head"] == CLEANUP_HEAD
        and review["actual_source_sha256"] == guard["source2"],
        "Actual cleanup scoped review not closed on returned source2",
    )
    for path, pin in guard["source2"].items():
        _require(
            hashlib.sha256((source / path).read_bytes()).hexdigest() == pin, "Cleanup input changed"
        )
    witness = _pinned(W_REVIEW, "689d9d324e33772e875b393f6f70b2734ceae1a401df41912f99841d2f9640da")
    _require(
        witness["actual_head"] == W_HEAD
        and witness["status"] == "ACTUAL_SOURCE_CLOSED0_IN_STATED_SCOPE"
        and witness["actual_source_closed0_in_stated_scope"] is True
        and witness["findings"] == [],
        "Actual optional target witness review changed",
    )
    for path, pin in witness["source_sha256"].items():
        _require(hashlib.sha256((source / path).read_bytes()).hexdigest() == pin, "W input changed")
    _require(
        tree["scripts/linux_trade_portal_control.py"]
        == _tree(source, PRIOR)["scripts/linux_trade_portal_control.py"],
        "Original CorePortal caller changed",
    )
    # Actual real-world cleanup mechanics59A/9DIAG and cache1 support the changed
    # retirement branch only. Original91/130 remain their original source facts.


def _verify_reviewed_build_rows(tree: Mapping[str, list[str]]) -> None:
    """Reuse the original174/MF343 row proof by actual Git mode/blob, never rebuild here."""
    original = _object(A.parent / "v7-current-33136-preparation/BUILD-INPUT-APPLICABILITY.json")
    for name, row in original["rows"].items():
        _require(
            tree[name] == [row["mode"], "blob", row["git_blob"]],
            "Future actual build/manifest input changed; retain existing honest limit",
        )


def _verify_current_pregate(before: Mapping[str, Any], binding: Mapping[str, Any]) -> None:
    """Consume the actual original PG command/exit/scopes and post-source metadata."""
    process = _pinned(Path(binding["pregate_process_path"]), binding["pregate_process_sha256"])
    initial = _pinned(Path(process["source_before_record"]), process["source_before_record_sha256"])
    final = _pinned(
        Path(binding["pregate_source_after_path"]), binding["pregate_source_after_sha256"]
    )
    stdout_path = Path(process["stdout"])
    _require(
        hashlib.sha256(stdout_path.read_bytes()).hexdigest() == binding["pregate_stdout_sha256"],
        "Actual original PG output changed",
    )
    exit_path = Path(process["exit"])
    _require(
        hashlib.sha256(exit_path.read_bytes()).hexdigest() == binding["pregate_exit_sha256"],
        "Actual original PG exit record changed",
    )
    stdout = stdout_path.read_text(encoding="utf-8")
    command = process["argv"]
    # The actual executor after-record uses these original ident keys; do not
    # normalize authority/status or fabricate an earlier tool/source snapshot.
    _require(
        int(exit_path.read_text(encoding="utf-8").strip()) == 0
        and process["expected_source_head"] == HEAD
        and initial["head"] == HEAD
        and initial["tree"] == before["tree"]
        and final["head"] == HEAD
        and final["tree"] == before["tree"]
        and not final["status_porcelain"]
        and final["before_head_tree_status_held"] is True
        and final["all_non_doc_objects_modes_exact_returned_bb119"] is True
        and Path(command[2]).resolve() == (C / "_wf/claude-85437152/pregate.py").resolve()
        and command[-2:] == ["--base", PREGATE_BASE]
        and "PREGATE GREEN (static)." in stdout,
        "Actual current original PG/source not GREEN static",
    )
    q = _load(C / "_wf/claude-85437152/qualify.py", "p6_v9_original_pg_metadata")
    q.receipt.selected_scope(stdout, "B", native=False)
    q.receipt.selected_scope(stdout, "A", native=False)
