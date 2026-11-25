"""Current1c6 metadata extension of reviewed V7; no execution permission."""

from __future__ import annotations

# ruff: noqa: INP001, S603, S607 -- Original local Git/workflow metadata only.
import hashlib
import importlib.util
import json
import subprocess
import sys
import zipfile
from pathlib import Path
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from collections.abc import Mapping
    from types import ModuleType

C = Path("C:/Users/NSDAA/CRYPTO")
A = Path(__file__).resolve().parent
V7 = A.parent / "v7-current-33136-preparation"
HEAD = "1c6ce335f957223713717f71166d114ab99835e5"
PRIOR = "33136aab3f86001f19f55d2a451760b37acb85ef"
PRIOR_SOURCE = C / ".cache/integration/frozen/PREP-P6-CORE-PORTAL-33136-V7-20261125"
SOURCE3 = C / ".cache/integration/p6-b6-startup-diagnostic-adoption-01a20b61/v1"
REVIEW3 = (
    C
    / ".cache/p7-claude-provider/continuation-20261124"
    / "p7-b6-startup-diagnostic-proposal-20261125/independent-source-review.json"
)


def _require(ok: object, message: str) -> None:
    if not ok:
        raise RuntimeError(message)


def _object(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_bytes())
    if not isinstance(value, dict):
        raise TypeError("Expected original published metadata object")
    return value


def _pinned(path: Path, digest: str) -> dict[str, Any]:
    _require(
        hashlib.sha256(path.read_bytes()).hexdigest() == digest, "Actual metadata input changed"
    )
    return _object(path)


def _load(path: Path, name: str) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise RuntimeError("Original workflow metadata reader unavailable")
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


def verify_ready(source: Path, before: Mapping[str, Any]) -> None:
    """Read V7's actual facts and the real source3 extension, never a new grant."""
    _require(
        before["head"] == HEAD and not before["status_porcelain"], "Exact current clean1c6 required"
    )
    delivery = _pinned(
        SOURCE3 / "SOURCE_DELIVERY.json",
        "76284e8896808e79543ab482fa3b25cd20ab3c8a92e2deaf13929a9d2c9f2eb8",
    )
    review = _pinned(REVIEW3, "6485d4432b76645c1bfb3169bbbd5eeaec224a39a40334068eebf51d07fbcc84")
    _require(
        delivery["status"] == "EXPLICIT_SOURCE3_AND_CARRIER_RETURN_TO_ROOT_P6"
        and delivery["code"] == HEAD
        and delivery["base"] == "73768959738008a3ae79e310128c6d67f3198fbf"
        and delivery["source3_all_outside_objects_modes_held"] is True
        and review["status"] == "ACTUAL_F61_SOURCE3_SCOPED_REVIEW_CLOSED_0_OPEN_FINDINGS"
        and review["findings"] == [],
        "Actual source3 return/review differs",
    )
    tree = _tree(source, HEAD)
    rows = delivery["source3"]
    changed = _git(source, "diff", "--name-only", PRIOR, HEAD).decode().splitlines()
    _require(
        {path for path in changed if not path.startswith("docs/")} == set(rows)
        and review["reviewed_source_sha256"] == rows,
        "Current source drifted outside the reviewed source3",
    )
    for path, digest in rows.items():
        _require(
            path.endswith(".py")
            and "bootstrap" not in Path(path).name.lower()
            and tree[path] == ["100644", "blob", review["git_blobs"][path]]
            and hashlib.sha256((source / path).read_bytes()).hexdigest() == digest,
            "Actual returned source3 input changed",
        )
    tested = _tree(source, review["head"])
    _require(
        {p: row for p, row in tree.items() if not p.startswith("docs/")}
        == {p: row for p, row in tested.items() if not p.startswith("docs/")},
        "Actual current non-doc source differs from reviewed/tested P7 source context",
    )
    _require(
        before["tree"] == _git(source, "rev-parse", HEAD + "^{tree}").decode().strip(),
        "Actual current tree differs",
    )
    _verify_original_v7_facts()
    _verify_core_path_applicability(source, tree)
    _verify_current_pregate(delivery)
    # Target custody/retirement and one native invocation remain Root decisions.
    # No Source0 producer, formal phase flag, or future retirement schema is read.


def _verify_original_v7_facts() -> None:
    reviewed = _pinned(
        V7 / "independent-workflow-review.json",
        "70f7c315cb29a64f9b08cf0382a5ddd99c9e596a255c772bfe7ac9c53fb49204",
    )
    _require(
        reviewed["status"]
        == "V7_BOUNDED_METADATA_WORKFLOW_READ_COMPLETE_NO_OPEN_FINDINGS_TARGET_HELD"
        and reviewed["findings"] == [],
        "Actual inherited V7 workflow review changed",
    )
    _require(
        hashlib.sha256((V7 / "component_ready.py").read_bytes()).hexdigest()
        == "d42b14e434d69e69fa93bcd2d8fffbaf6a0a2f9739b710a018ef00d89fe28900",
        "Actual inherited metadata reader changed",
    )
    q = _load(C / "_wf/claude-85437152/qualify.py", "p6_v8_original_metadata_qualify")
    old = q.receipt.ident(PRIOR_SOURCE)
    _require(
        old["head"] == PRIOR and old["detached"] and not old["status_porcelain"],
        "Original immutable prepared331 metadata source differs",
    )
    reader = _load(V7 / "component_ready.py", "p6_v8_inherited_original_ready")
    reader.verify_ready(PRIOR_SOURCE, old)
    _require(
        q.receipt.unchanged(old, q.receipt.ident(PRIOR_SOURCE)), "Prior prepared source changed"
    )


def _verify_core_path_applicability(source: Path, tree: Mapping[str, list[str]]) -> None:
    old = _git(source, "show", PRIOR + ":scripts/linux_si9_root_control.py")
    current = (source / "scripts/linux_si9_root_control.py").read_bytes()
    before_pin = b"e49923fa66b0b7c1c6753b9ed2a4d3fb68a796f6991fae7aeb346d37e25df490"
    after_pin = b"3c29d843d83d5e1c83fd9e933c2c21f139e863c0f77c17ea811b8e5834d19a66"
    _require(
        current.count(after_pin) == 1 and current.replace(after_pin, before_pin, 1) == old,
        "Root control changed beyond the one reviewed B6-only fixture pin",
    )
    prior = _tree(source, PRIOR)
    _require(
        tree["scripts/linux_trade_portal_control.py"]
        == prior["scripts/linux_trade_portal_control.py"],
        "CorePortal courier producer changed",
    )
    build = _object(V7 / "BUILD-INPUT-APPLICABILITY.json")
    for name, row in build["rows"].items():
        _require(
            tree[name] == [row["mode"], "blob", row["git_blob"]],
            "Current build/manifest input changed",
        )
    # The two B6 test files are absent from CorePortal EXPORT_SOURCE; original
    # Core/Portal functions and all130 Root-controller definition ASTs are held.
    # The original91 receipt remains source331 evidence, not a new1c6 test claim.


def _verify_current_pregate(delivery: Mapping[str, Any]) -> None:
    pg = delivery["PG"]
    _require(
        pg["status"] == "ORIGINAL_FULL_BOUNDED_STATIC_GREEN"
        and pg["code"] == HEAD
        and pg["source_and_tool_held"] is True
        and pg["archive_sha256"]
        == "ea07d5eaa55475fe1d8632b63ff21eb8233c4d9f0c94969c74842eb34c61adf0",
        "Actual current source3 preGate not GREEN",
    )
    archive = Path(pg["archive"])
    _require(
        hashlib.sha256(archive.read_bytes()).hexdigest() == pg["archive_sha256"],
        "Actual source3 preGate archive changed",
    )
    with zipfile.ZipFile(archive) as saved:
        _require(
            saved.testzip() is None and len(saved.namelist()) == len(set(saved.namelist())),
            "Source3 preGate archive member/CRC mismatch",
        )
        process = json.loads(saved.read("workflow/process.json"))
        stdout = saved.read("workflow/stdout.txt").decode("utf-8")
    _require(
        process["head"] == HEAD
        and process["base"] == delivery["base"]
        and process["terminal"] is True
        and process["exit"] == 0
        and process["source_and_tool_held"] is True
        and "PREGATE GREEN (static)." in stdout,
        "Original source3 preGate process differs",
    )
    # Original B12/A4 were selected, not run here. Known HYG debt remains open.
