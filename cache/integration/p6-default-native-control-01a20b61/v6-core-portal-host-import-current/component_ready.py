"""Read actual component evidence, never whole-phase approval fields."""

from __future__ import annotations

# ruff: noqa: INP001, S603, S607 -- Fixed Git argv reads local committed workflow inputs.
import hashlib
import json
import subprocess
import zipfile
from pathlib import Path
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from collections.abc import Mapping

C = Path("C:/Users/NSDAA/CRYPTO")
HEAD = "66488808ed24257d6cdec9c03cad1c82d576f023"
PARENT_HEAD = "e6da23e7697c4a26d212c474536696e50880c976"
EXPECTED_ARCHIVE = "3214b1e92edfe8b7b056367313b2e41efe89e9995a0b828364ede9277cb7ab0c"
LABEL = "DIAG-P6-CORE-PORTAL-HOSTFIX-6648-X86-B-20261125"
RESULT = C / ".cache/integration/p6-core-portal-host-import-01a20b61/v1/X86-COMPONENT-RESULT.json"
RECEIPT = C / ".cache/integration/receipts" / (LABEL + ".json")
PUBLIC = C / ".cache/integration/p6-public-okx-main-01a20b61/v1"
REPAIR = C / ".cache/integration/p6-core-portal-host-import-01a20b61/v1"


def _object(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_bytes())
    if not isinstance(value, dict):
        raise TypeError("Expected original workflow JSON object")
    return value


def _require(ok: object, message: str) -> None:
    if not ok:
        raise RuntimeError(message)


def verify_ready(source: Path, before: Mapping[str, Any]) -> None:
    """Before effects: actual source, scoped review, static and current x86 facts."""
    _require(
        EXPECTED_ARCHIVE != "UNBOUND_CURRENT_X86",
        "HOLD: actual current x86 evidence is not yet bound",
    )
    _require(
        before["head"] == HEAD and not before["status_porcelain"], "Current clean source required"
    )
    review_path = PUBLIC / "independent-context-review-1d32-public4.json"
    _require(
        hashlib.sha256(review_path.read_bytes()).hexdigest()
        == "36b39f3cbe4e62d80635a3b6297dd35683113345df43b1cdafb84341b9f09d20",
        "Actual scoped review changed",
    )
    review = _object(review_path)
    _require(
        review["status"] == "ACTUAL_1D32_PUBLIC4_SCOPED_CONTEXT_CLOSED0"
        and review["actual_scoped_context_source_closed0"] is True
        and review["findings"] == [],
        "Actual component context review is incomplete",
    )
    pg = REPAIR / "bounded-static"
    process = _object(pg / "PROCESS.json")
    _require(
        process["terminal"] is True
        and process["exit"] == 0
        and process["head"] == HEAD
        and process["base"] == PARENT_HEAD
        and process["source_unchanged"] is True
        and process["tool_unchanged"] is True,
        "Actual bounded preGate did not finish GREEN",
    )
    _require(
        "PREGATE GREEN (static)." in (pg / "stdout.txt").read_text(encoding="utf-8"),
        "Original preGate GREEN marker missing",
    )
    for old in (review["actual"]["head"],):
        changed = (
            subprocess.check_output(
                ["git", "-C", str(source), "diff", "--name-only", old, PARENT_HEAD]
            )
            .decode()
            .splitlines()
        )
        _require(all(n.startswith("docs/") for n in changed), "Scoped evidence input changed")
    _verify_repair_delta(source, before)
    result = _object(RESULT)
    archive = Path(result["archive"])
    digest = hashlib.sha256(archive.read_bytes()).hexdigest()
    _require(
        digest == result["archive_sha256"] == EXPECTED_ARCHIVE,
        "Actual x86 archive changed",
    )
    receipt = _object(RECEIPT)
    with zipfile.ZipFile(archive) as saved:
        _require(
            saved.testzip() is None and len(saved.namelist()) == len(set(saved.namelist())),
            "Actual x86 archive CRC/member mismatch",
        )
        _require(
            json.loads(saved.read(result["archived_receipt_member"])) == receipt,
            "Raw original receipt differs from archive",
        )
        summary = json.loads(saved.read(result["archived_summary_member"]))
    expected = json.loads(
        (
            C
            / ".cache/integration/p6-independent-core-portal-diag-01a20b61/v1"
            / "X86-INPUT-PREFLIGHT.json"
        ).read_bytes()
    )["selectors"]
    command = ["scripts/linux_gate.py", "pytest", "--leg", "B", "--label", LABEL, "--", *expected]
    _require(
        receipt["command"] == command and receipt["scope"] == "DIAGNOSTIC_NOT_QUALIFYING",
        "Actual component x86 scope differs",
    )
    _require(
        receipt["state"] == "TERMINAL"
        and receipt["identity"] == "PROVEN_CLEAN_AND_UNCHANGED"
        and receipt["exit"] == 0,
        "Actual x86 receipt is not clean terminal GREEN",
    )
    for value in (receipt["before"], receipt["after"]):
        _require(
            value["head"] == HEAD
            and value["tree"] == before["tree"]
            and value["detached"] is True
            and not value["status_porcelain"],
            "Actual x86 source differs",
        )
    _require(
        receipt["before"]["tracked_index_sha256"] == receipt["after"]["tracked_index_sha256"],
        "Actual x86 index changed",
    )
    _require(
        summary["head"] == HEAD and summary["verdict"] == "GREEN" and summary["findings"] == [],
        "Original x86 Gate did not judge GREEN",
    )
    # B180/A141, HYG, PAPER, whole phases and Source17 budgets are not read here.


def _verify_repair_delta(source: Path, before: Mapping[str, Any]) -> None:
    """Read the original actual one-file reviewer schema without normalization."""
    current_review = REPAIR / "independent-source-review.json"
    _require(
        hashlib.sha256(current_review.read_bytes()).hexdigest()
        == "d237295e5aa33ce9e69f9ea8bc7c0c42c04b07c6aca144dbabe573546b8c9401",
        "Actual import-delta review changed",
    )
    review = _object(current_review)
    _require(
        review["status"] == "ACTUAL_66488808_HOST_NATIVE_IMPORT_DELTA_SOURCE_CLOSED0"
        and review["actual_source_closed0_in_stated_scope"] is True
        and review["findings"] == []
        and review["open_source_findings_in_stated_scope"] == 0,
        "Actual scoped source review is incomplete",
    )
    actual = review["actual"]
    path = "scripts/linux_trade_portal_control.py"
    _require(
        actual["head"] == HEAD
        and actual["base"] == PARENT_HEAD
        and actual["tree"] == before["tree"]
        and actual["source_path"] == path,
        "Actual reviewed source differs",
    )
    changed = (
        subprocess.check_output(
            ["git", "-C", str(source), "diff", "--name-only", PARENT_HEAD, HEAD]
        )
        .decode()
        .splitlines()
    )
    _require(
        [n for n in changed if not n.startswith("docs/")] == [path],
        "Repair changed another code input",
    )
    guard_path = REPAIR / "SOURCE-GUARD.json"
    _require(
        hashlib.sha256(guard_path.read_bytes()).hexdigest() == review["source_guard"]["sha256"],
        "Import-only source guard changed",
    )
    guard = _object(guard_path)
    _require(
        guard["status"] == "IMPORT_ONLY_REPAIR_AST_AND_INVERSE_HELD"
        and guard["base"] == PARENT_HEAD
        and guard["path"] == path
        and guard["two_import_hunks"] is True
        and guard["entire_other_ast_held"] is True
        and guard["whole_inverse_exact"] is True,
        "Actual import-only source proof differs",
    )
    _require(
        hashlib.sha256((source / path).read_bytes()).hexdigest()
        == guard["after_sha256"]
        == actual["after_sha256"]
        == "55847bb45d7cee0fa50a9f073d007a3f87928dd068ab1bd4102df544f6bbe7e2",
        "Corrected helper input differs",
    )
