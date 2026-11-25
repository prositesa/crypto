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
HEAD = "e6da23e7697c4a26d212c474536696e50880c976"
LABEL = "DIAG-P6-CORE-PORTAL-E6DA-X86-B-20261125"
RESULT = (
    C / ".cache/integration/p6-independent-core-portal-diag-01a20b61/v1/X86-COMPONENT-RESULT.json"
)
RECEIPT = C / ".cache/integration/receipts" / (LABEL + ".json")
PUBLIC = C / ".cache/integration/p6-public-okx-main-01a20b61/v1"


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
    pg = PUBLIC / "bounded-static"
    process = _object(pg / "PROCESS.json")
    _require(
        process["terminal"] is True and process["exit"] == 0,
        "Actual bounded preGate did not finish GREEN",
    )
    _require(
        "PREGATE GREEN (static)." in (pg / "stdout.txt").read_text(encoding="utf-8"),
        "Original preGate GREEN marker missing",
    )
    for old in (review["actual"]["head"], process["head"]):
        changed = (
            subprocess.check_output(["git", "-C", str(source), "diff", "--name-only", old, HEAD])
            .decode()
            .splitlines()
        )
        _require(all(n.startswith("docs/") for n in changed), "Scoped evidence input changed")
    result = _object(RESULT)
    archive = Path(result["archive"])
    digest = hashlib.sha256(archive.read_bytes()).hexdigest()
    _require(
        digest
        == result["archive_sha256"]
        == "2672a17857488b3d946c1a063c023a57cef7a862ff8b8cf8f7c5359346e7ff72",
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
    expected = json.loads((RESULT.parent / "X86-INPUT-PREFLIGHT.json").read_bytes())["selectors"]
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
