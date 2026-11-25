"""Read current scoped component facts; Root custody permission remains external.

This metadata adapter does not certify whole B/A, a phase, the retained failed
namespace, or permission to execute. The original fresh native guards still run.
"""

from __future__ import annotations

# ruff: noqa: INP001, S603, S607 -- Fixed Git metadata and existing workflow archives only.
import hashlib
import json
import subprocess
import zipfile
from pathlib import Path
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from collections.abc import Mapping

C = Path("C:/Users/NSDAA/CRYPTO")
A = Path(__file__).resolve().parent
HEAD = "33136aab3f86001f19f55d2a451760b37acb85ef"
SOURCE_ROWS = 7
BUILD_INPUTS = 174
MANIFEST_CLOSURE = 343
BASE = "66488808ed24257d6cdec9c03cad1c82d576f023"
PARENT_HEAD = "75f70492a4fe21768fa00b2080537e80cb7cf160"
EXPECTED_ARCHIVE = "9fe64c3532ef0bfbd864f45ee41818f052dc38fcb32efa6677438ee935dfe745"
LABEL = "DIAG-P6-CORE-PORTAL-CURRENT-33136-X86-B-20261125"
SELECTORS = (
    "tests/unit/service/test_trade_portal_native_controls.py",
    "tests/unit/service/test_default_ca_native_controls.py",
    "tests/unit/scaffold/test_linux_trade_portal_control.py",
)
RESULT = A / "X86-COMPONENT-RESULT.json"
RECEIPT = C / ".cache/integration/receipts" / (LABEL + ".json")
CURRENT = C / ".cache/integration/p6-source7-current-union-01a20b61/v1"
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


def _pinned(path: Path, digest: str) -> dict[str, Any]:
    _require(
        hashlib.sha256(path.read_bytes()).hexdigest() == digest, "Actual workflow record changed"
    )
    return _object(path)


def _git(source: Path, *arguments: str) -> bytes:
    return subprocess.check_output(["git", "-C", str(source), *arguments])


def _tree(source: Path) -> dict[str, list[str]]:
    return {
        row.split(b"\t", 1)[1].decode(): row.split(b"\t", 1)[0].decode().split()
        for row in _git(source, "ls-tree", "-rz", HEAD).split(b"\0")
        if row
    }


def verify_ready(source: Path, before: Mapping[str, Any]) -> None:
    """Component facts only; this callback grants no target custody permission."""
    _require(
        before["head"] == HEAD and not before["status_porcelain"], "Current clean source required"
    )
    review = _pinned(
        CURRENT / "independent-composition-review-33136.json",
        "91529f2474eb3269b1242ed55f3d2461205eb5bb19283aaaafb90d876b0e8bea",
    )
    _require(
        review["status"] == "ACTUAL_33136_SOURCE7_SCOPED_COMPOSITION_CLOSED0"
        and review["actual_scoped_composition_source_closed0"] is True
        and review["findings"] == []
        and review["open_composition_findings_in_stated_scope"] == 0,
        "Actual seven-path composition review is incomplete",
    )
    actual = review["actual"]
    _require(
        actual["head"] == HEAD and actual["tree"] == before["tree"],
        "Reviewed current source differs",
    )
    rows = actual["source7"]
    paths = {row["path"] for row in rows}
    changed = _git(source, "diff", "--name-only", BASE, HEAD).decode().splitlines()
    _require(
        len(rows) == SOURCE_ROWS
        and {name for name in changed if not name.startswith("docs/")} == paths,
        "Actual source changed outside reviewed seven-path delta",
    )
    tree = _tree(source)
    for row in rows:
        name = row["path"]
        _require(
            not name.lower().endswith(".toml") and "bootstrap" not in Path(name).name.lower(),
            "Protected configuration name cannot be read by preparation",
        )
        _require(
            tree[name] == [row["mode"], "blob", row["git_blob"]]
            and hashlib.sha256((source / name).read_bytes()).hexdigest() == row["sha256"],
            "Actual reviewed source input differs",
        )
    _verify_retained_foundation(source, review)
    _verify_build_metadata(tree)
    pg = CURRENT / "current-bounded-pregate"
    process = _object(pg / "process.json")
    _require(
        process["terminal"] is True
        and process["exit"] == 0
        and process["head"] == HEAD
        and process["base"] == PARENT_HEAD
        and process["source_and_tool_held"] is True,
        "Original current bounded preGate is not terminal GREEN",
    )
    _require(
        "PREGATE GREEN (static)." in (pg / "stdout.txt").read_text(encoding="utf-8"),
        "Original current preGate marker missing",
    )
    _verify_current_pregate_archive(pg)
    _verify_current_x86(before)
    # Actual target disposition/Root execution permission remains external.
    # Whole current B/A, Source17 budgets and phase acceptance are not synthesized.


def _verify_retained_foundation(source: Path, composition: Mapping[str, Any]) -> None:
    public = _pinned(
        PUBLIC / "independent-context-review-1d32-public4.json",
        "36b39f3cbe4e62d80635a3b6297dd35683113345df43b1cdafb84341b9f09d20",
    )
    _require(
        public["status"] == "ACTUAL_1D32_PUBLIC4_SCOPED_CONTEXT_CLOSED0"
        and public["actual_scoped_context_source_closed0"] is True
        and public["findings"] == [],
        "Retained public component review differs",
    )
    parent = "e6da23e7697c4a26d212c474536696e50880c976"
    docs = (
        _git(source, "diff", "--name-only", public["actual"]["head"], parent).decode().splitlines()
    )
    _require(all(name.startswith("docs/") for name in docs), "Retained public inputs drifted")
    host = _pinned(
        REPAIR / "independent-source-review.json",
        "d237295e5aa33ce9e69f9ea8bc7c0c42c04b07c6aca144dbabe573546b8c9401",
    )
    _require(
        host["status"] == "ACTUAL_66488808_HOST_NATIVE_IMPORT_DELTA_SOURCE_CLOSED0"
        and host["actual_source_closed0_in_stated_scope"] is True
        and host["findings"] == []
        and host["actual"]["head"] == BASE
        and host["actual"]["base"] == parent,
        "Retained host-import source review differs",
    )
    expected = {
        "d128d0bf986941529546e552175d86e443a6c9ef14f5d4e18e2a5de251622c6e",
        "41584d4a3cb944370315a9b5bcb824a72a95f1caa8375eeefd98cb6768b8356b",
        "d237295e5aa33ce9e69f9ea8bc7c0c42c04b07c6aca144dbabe573546b8c9401",
    }
    records = composition["retained_review_records"]
    _require({row["sha256"] for row in records} == expected, "Retained review links differ")
    for row in records:
        _pinned(Path(row["path"]), row["sha256"])
    _require(
        composition["independent_context_matching"]["outside_source7_non_doc_mismatches"] == [],
        "Actual composition retained an outside source mismatch",
    )
    helper = (source / "scripts/linux_trade_portal_control.py").read_bytes()
    new = b"70af1795fed2b3c1589daeb11081b0a36be3e0d148d2275e2ff6578c73918e92"
    old = b"e1404051c647ea78e55da6815c0434544b3003e67251c6bfaf9c068c68cdee6c"
    _require(
        helper.count(new) == 1
        and hashlib.sha256(helper.replace(new, old, 1)).hexdigest()
        == "55847bb45d7cee0fa50a9f073d007a3f87928dd068ab1bd4102df544f6bbe7e2",
        "Current Graph pin changed the retained host/native helper body",
    )


def _verify_build_metadata(tree: Mapping[str, list[str]]) -> None:
    proof = _pinned(
        A / "BUILD-INPUT-APPLICABILITY.json",
        "b3ee7c7d798a1a06c5657098f382f86b2a77634eadf1f0ec5dffa5ec1c94baed",
    )
    _require(
        proof["status"] == "BUILD174_AND_MANIFEST_CLOSURE343_GIT_METADATA_HELD_NO_REBUILD"
        and proof["head"] == HEAD
        and proof["build_inputs"] == BUILD_INPUTS
        and proof["manifest_closure"] == MANIFEST_CLOSURE
        and proof["wheel_sha256"]
        == "67f54f2ae9f1de191e3022801ac14638cc160de23a8b4c97fbf702edc3281647",
        "Original immutable bootstrap applicability is not bound",
    )
    for name, row in proof["rows"].items():
        _require(
            tree[name] == [row["mode"], "blob", row["git_blob"]],
            "Actual build/manifest input changed",
        )
    # Existing Gate fresh_artifacts authenticates the original fixed30 artifacts.
    # This workflow does not re-read/copy/rebuild wheels or claim installation.


def _verify_current_x86(before: Mapping[str, Any]) -> None:
    result = _object(RESULT)
    archive = Path(result["archive"])
    _require(
        hashlib.sha256(archive.read_bytes()).hexdigest()
        == result["archive_sha256"]
        == EXPECTED_ARCHIVE,
        "Actual current helper archive changed",
    )
    receipt = _object(RECEIPT)
    with zipfile.ZipFile(archive) as saved:
        _require(
            saved.testzip() is None and len(saved.namelist()) == len(set(saved.namelist())),
            "Actual helper archive CRC/member mismatch",
        )
        _require(
            json.loads(saved.read(result["archived_receipt_member"])) == receipt,
            "Actual original helper receipt differs from archive",
        )
        summary = json.loads(saved.read(result["archived_summary_member"]))
    selectors = SELECTORS
    command = ["scripts/linux_gate.py", "pytest", "--leg", "B", "--label", LABEL, "--", *selectors]
    _require(
        receipt["command"] == command and receipt["scope"] == "DIAGNOSTIC_NOT_QUALIFYING",
        "Actual helper diagnostic scope differs",
    )
    _require(
        receipt["state"] == "TERMINAL"
        and receipt["identity"] == "PROVEN_CLEAN_AND_UNCHANGED"
        and receipt["exit"] == 0
        and result["head"] == HEAD
        and result["source_clean_unchanged"] is True,
        "Actual helper receipt is not clean terminal GREEN",
    )
    for value in (receipt["before"], receipt["after"]):
        _require(
            value["head"] == HEAD
            and value["tree"] == before["tree"]
            and value["detached"] is True
            and not value["status_porcelain"],
            "Actual helper diagnostic source differs",
        )
    _require(
        receipt["before"]["tracked_index_sha256"] == receipt["after"]["tracked_index_sha256"],
        "Actual helper diagnostic index changed",
    )
    _require(
        summary["head"] == HEAD
        and summary["verdict"] == "GREEN"
        and summary["findings"] == []
        and summary["steps"]["pytest-B"]["report"]["outcomes"] == {"passed": 91},
        "Original helper Gate did not judge the actual91 cases GREEN",
    )


def _verify_current_pregate_archive(pg: Path) -> None:
    """Current original complete static record, not a synthesized ready flag."""
    record = _object(CURRENT / "PREGATE-ARCHIVE.json")
    archive = Path(record["archive"])
    _require(
        record["head"] == HEAD
        and record["sha256"] == "24e6bade4062ce1e0104edb60d17d10b08657dc7d82096b7d9dd848e8f9b11e6"
        and hashlib.sha256(archive.read_bytes()).hexdigest() == record["sha256"],
        "Actual current preGate archive changed",
    )
    with zipfile.ZipFile(archive) as saved:
        _require(
            saved.testzip() is None and len(saved.namelist()) == len(set(saved.namelist())),
            "Actual preGate archive CRC/member mismatch",
        )
        for name in ("process.json", "stdout.txt", "stderr.txt", "command.json"):
            _require(
                saved.read("workflow/" + name) == (pg / name).read_bytes(),
                "Actual preGate raw record differs from archive",
            )
