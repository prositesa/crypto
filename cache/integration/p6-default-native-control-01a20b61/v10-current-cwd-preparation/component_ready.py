"""Actual 12ff CWD context only; retained component facts keep their original source scope."""

from __future__ import annotations

# ruff: noqa: INP001, SLF001 -- Reuse retained original metadata-reader APIs; no product/runtime entry.
import hashlib
import json
from pathlib import Path
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from collections.abc import Mapping
    from types import ModuleType

C = Path("C:/Users/NSDAA/CRYPTO")
A = Path(__file__).resolve().parent
HEAD = "12ff07ffcd71791b1d4dc32b4490254f241fb7f4"
BASE = "5dd9b156a62c0e624ffef0687a38d1f55cf83f0c"
V9 = A.parent / "v9-current-hardlink-preparation"
CWD_HEAD = "a24cc8f3db8def1c113cc9bd988cc8fd99e5b1e0"
CWD_PATHS = frozenset(
    {
        "scripts/linux_si9_root_control.py",
        "tests/unit/deploy/test_brain_spawn_helper.py",
        "tests/unit/deploy/test_brain_b6_worker_cwd.py",
    }
)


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


def _retained() -> ModuleType:
    import importlib.util  # noqa: PLC0415 -- Metadata-only original reader, no product import.
    import sys  # noqa: PLC0415 -- Metadata-only original reader, no product import.

    path = V9 / "component_ready.py"
    _require(
        hashlib.sha256(path.read_bytes()).hexdigest()
        == "d28e680903d70c478512057fa24d7d68458565bb65b741dbdc55c4de45678043",
        "Retained V9 metadata reader changed",
    )
    spec = importlib.util.spec_from_file_location("p6_v10_retained_v9_metadata", path)
    if spec is None or spec.loader is None:
        raise RuntimeError("Retained metadata reader unavailable")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def verify_ready(source: Path, before: Mapping[str, Any]) -> None:
    """Source/PG applicability, not whole current runtime or a formal phase conclusion."""
    binding = _object(A / "BINDINGS.json")
    _require(
        before["head"] == HEAD == binding["head"]
        and before["tree"] == binding["tree"]
        and not before["status_porcelain"]
        and source.resolve() == Path(binding["source"]).resolve(),
        "Exact current clean carrier required",
    )
    prior = _retained()
    prior._verify_retained_v8()
    tree = prior._tree(source, HEAD)
    base = prior._tree(source, BASE)
    _require(
        {
            path: row
            for path, row in tree.items()
            if not path.startswith("docs/") and path not in CWD_PATHS
        }
        == {
            path: row
            for path, row in base.items()
            if not path.startswith("docs/") and path not in CWD_PATHS
        },
        "Current source outside returned CWD3 changed",
    )
    prior._verify_cleanup_and_default_witness(source, tree, binding)
    prior._verify_reviewed_build_rows(tree)
    _verify_cwd(source, binding)
    _verify_current_pregate(prior, before, binding)
    _verify_required_a(prior, binding)
    # Old91/130/source3 remain facts on their original inputs. The changed CWD3
    # source review and A1 do not become a whole-source or native acceptance grant.


def _verify_cwd(source: Path, binding: Mapping[str, Any]) -> None:
    review = _pinned(Path(binding["cwd_review_path"]), binding["cwd_review_sha256"])
    _require(
        review["actual_head"] == CWD_HEAD
        and review["status"] == "ACTUAL_SOURCE_CLOSED0_IN_STATED_SCOPE"
        and review["actual_source_closed0_in_stated_scope"] is True
        and review["findings"] == []
        and set(review["source_sha256"]) == CWD_PATHS,
        "Actual SAME CWD source context changed",
    )
    for path, pin in review["source_sha256"].items():
        _require(
            hashlib.sha256((source / path).read_bytes()).hexdigest() == pin, "CWD input changed"
        )


def _verify_current_pregate(
    prior: ModuleType, before: Mapping[str, Any], binding: Mapping[str, Any]
) -> None:
    """Use the current original producer's literal fields, without status normalization."""
    process = _pinned(Path(binding["pregate_process_path"]), binding["pregate_process_sha256"])
    initial = _pinned(Path(process["source_before_record"]), process["source_before_record_sha256"])
    final = _pinned(
        Path(binding["pregate_source_after_path"]), binding["pregate_source_after_sha256"]
    )
    stdout_path, exit_path = Path(process["stdout"]), Path(process["exit"])
    _require(
        hashlib.sha256(stdout_path.read_bytes()).hexdigest() == binding["pregate_stdout_sha256"]
        and hashlib.sha256(exit_path.read_bytes()).hexdigest() == binding["pregate_exit_sha256"],
        "Actual original PG output or exit changed",
    )
    stdout = stdout_path.read_text(encoding="utf-8")
    command = process["argv"]
    _require(
        int(exit_path.read_text(encoding="utf-8").strip()) == 0
        and process["expected_source_head"] == HEAD
        and initial["actual_head"] == HEAD
        and initial["tree"] == before["tree"]
        and initial["source_after_clean"] is True
        and initial["all_outside3_and_docs_held"] is True
        and initial["base"] == BASE
        and final["head"] == HEAD
        and final["tree"] == before["tree"]
        and final["status_porcelain"] == ""
        and Path(command[2]).resolve() == (C / "_wf/claude-85437152/pregate.py").resolve()
        and command[-2:] == ["--base", BASE]
        and "PREGATE GREEN (static)." in stdout,
        "Actual current original PG/source not GREEN static",
    )
    q = prior._load(C / "_wf/claude-85437152/qualify.py", "p6_v10_original_pg_metadata")
    q.receipt.selected_scope(stdout, "B", native=False)
    q.receipt.selected_scope(stdout, "A", native=False)


def _verify_required_a(prior: ModuleType, binding: Mapping[str, Any]) -> None:
    result = _pinned(Path(binding["required_A_result_path"]), binding["required_A_result_sha256"])
    _require(
        result["head"] == HEAD
        and result["base"] == BASE
        and result["leg"] == "A"
        and result["target"] == "x86"
        and result["required"] == ["tests/unit/deploy/test_brain_b6_worker_cwd.py"]
        and result["status"] == "GREEN"
        and result["exit"] == result["gate_exit"] == result["pregate_exit"] == 0
        and result["identity"] == "PROVEN_CLEAN_AND_UNCHANGED",
        "Actual current A1 evidence changed",
    )
    q = prior._load(C / "_wf/claude-85437152/qualify.py", "p6_v10_original_A_metadata")
    _require(q.receipt.unchanged(result["before"], result["after"]), "Actual A1 source changed")
