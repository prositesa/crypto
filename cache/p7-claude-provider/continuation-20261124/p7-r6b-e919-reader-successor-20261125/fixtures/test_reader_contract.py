"""Faithful historical receipt boundaries; prepared for Linux, never a current grant.

The positive receipt is the archived CBB99 B result at its own historical HEAD.
Only its local archive path is relocated. Every other clone is explicitly a
negative input. No Source0, new qualification, selected-A receipt or installed
vendor authority is manufactured here. Reader imports occur inside fixtures.
"""

from __future__ import annotations

import copy
import hashlib
import importlib.util
import json
import sys
import zipfile
from contextlib import contextmanager
from pathlib import Path
from types import ModuleType
from typing import TYPE_CHECKING, Any, cast

import pytest

if TYPE_CHECKING:
    from collections.abc import Iterator

AREA = Path(__file__).resolve().parent
DATA = AREA / "data"
HISTORICAL_HEAD = "cbb989809095b26db73045fee5e2ad928f3392a9"
HISTORICAL_BASE = "15d5739f67721c04a11de77e535f5246e5df84fb"
REVIEW_SHA = "85860e4da35a17abff45a3796133b8e802f0545482200f9d53d1313f00ab973b"
RECEIPT_MEMBER = "receipts/P6-R8-PRIMARY-CBB-B-20261125.json"
PREGATE_MEMBER = "workflow/pregate.stdout.txt"
HISTORICAL_B_SCOPE = [
    "tests/unit/deploy/test_brain_process_control_errors.py",
    "tests/unit/deploy/test_brain_spawn_helper.py",
]


class _ReceiptOnlyQualifier(ModuleType):
    receipt: ModuleType


@contextmanager
def _loaded(path: Path, name: str) -> Iterator[ModuleType]:
    """Load only on fixture invocation and restore this temporary binding."""
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        pytest.fail("prepared reader/tool cannot be loaded")
    module = importlib.util.module_from_spec(spec)
    previous = sys.modules.get(name)
    sys.modules[name] = module
    try:
        spec.loader.exec_module(module)
        yield module
    finally:
        if previous is None:
            sys.modules.pop(name, None)
        else:
            sys.modules[name] = previous


@pytest.fixture
def reader() -> Iterator[ModuleType]:
    with _loaded(AREA.parent / "run_approved_native.py", "r6b_successor_fixture_reader") as module:
        yield module


@pytest.fixture
def official_q() -> Iterator[ModuleType]:
    """Use the actual archived selector, without invoking any process method."""
    with _loaded(DATA / "original_receipt_tool.py", "r6b_fixture_receipt_tool") as receipt:
        q = _ReceiptOnlyQualifier("r6b_fixture_q")
        q.receipt = receipt
        yield q


@pytest.fixture
def relocated_context(reader: ModuleType, monkeypatch: pytest.MonkeyPatch) -> ModuleType:
    """Relocate only paths to the unchanged existing scoped owner records."""
    specs = cast("dict[str, dict[str, Any]]", copy.deepcopy(reader.E919_REVIEWS))
    for name, spec in specs.items():
        spec["artifact"]["path"] = str(DATA / (name + "-review.json"))
    adoption = dict(reader.E919_ADOPTION_SPEC)
    adoption["path"] = str(DATA / "e919-source-delivery.json")
    monkeypatch.setattr(reader, "AREA", DATA)
    monkeypatch.setattr(reader, "E919_REVIEWS", specs)
    monkeypatch.setattr(reader, "E919_ADOPTION_SPEC", adoption)
    return reader


def _read(path: Path) -> dict[str, Any]:
    return cast("dict[str, Any]", json.loads(path.read_bytes()))


def _digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _result() -> dict[str, Any]:
    body = _read(DATA / "cbb-result.json")
    body["archive"] = str(DATA / "cbb-original.zip")
    return body


def _record(tmp_path: Path, body: dict[str, Any]) -> dict[str, str]:
    path = tmp_path / "boundary-result.json"
    path.write_text(json.dumps(body, indent=2) + "\n", encoding="utf-8")
    return {"path": str(path), "sha256": _digest(path)}


def _archive_clone(tmp_path: Path, member: str, replacement: bytes) -> Path:
    """Corrupt one genuine archive member; retain every other member's bytes."""
    path = tmp_path / "negative-archive.zip"
    with (
        zipfile.ZipFile(DATA / "cbb-original.zip") as original,
        zipfile.ZipFile(path, "w") as clone,
    ):
        for info in original.infolist():
            raw = replacement if info.filename == member else original.read(info.filename)
            clone.writestr(info, raw)
    return path


def _use_archive(body: dict[str, Any], archive: Path) -> None:
    body["archive"] = str(archive)
    body["archive_sha256"] = _digest(archive)


def test_historical_b_is_read_at_only_its_original_source(
    reader: ModuleType, official_q: ModuleType, tmp_path: Path
) -> None:
    result = reader.x86_leg(
        official_q, _record(tmp_path, _result()), HISTORICAL_HEAD, HISTORICAL_BASE, "B"
    )
    if result["required"] != HISTORICAL_B_SCOPE or result["A_required"] != []:
        pytest.fail("original B scope and its empty original A selection must be retained")


def test_historical_green_cannot_qualify_adopted_e919(
    reader: ModuleType, official_q: ModuleType, tmp_path: Path
) -> None:
    with pytest.raises(RuntimeError, match="actual exact-head official x86 B is not GREEN"):
        reader.x86_leg(
            official_q, _record(tmp_path, _result()), reader.OBSERVED_HEAD, HISTORICAL_BASE, "B"
        )


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("status", "RED"),
        ("leg", "A"),
        ("target", "router"),
        ("head", "0" * 40),
        ("base", "0" * 40),
        ("exit", 1),
        ("gate_exit", 1),
    ],
)
def test_result_admission_corruption_is_rejected(
    reader: ModuleType, official_q: ModuleType, tmp_path: Path, field: str, value: str | int
) -> None:
    body = _result()
    body[field] = value
    with pytest.raises(RuntimeError, match="actual exact-head official x86 B is not GREEN"):
        reader.x86_leg(official_q, _record(tmp_path, body), HISTORICAL_HEAD, HISTORICAL_BASE, "B")


@pytest.mark.parametrize("field", ["identity", "worktree_removed", "before", "after"])
def test_unproven_source_or_cleanup_is_rejected(
    reader: ModuleType, official_q: ModuleType, tmp_path: Path, field: str
) -> None:
    body = _result()
    body[field] = {"head": "0" * 40} if field in {"before", "after"} else None
    with pytest.raises(RuntimeError, match="actual qualification source/cleanup unproven"):
        reader.x86_leg(official_q, _record(tmp_path, body), HISTORICAL_HEAD, HISTORICAL_BASE, "B")


def test_archive_digest_mismatch_is_rejected(
    reader: ModuleType, official_q: ModuleType, tmp_path: Path
) -> None:
    body = _result()
    body["archive_sha256"] = "0" * 64
    with pytest.raises(RuntimeError, match="qualification archive differs"):
        reader.x86_leg(official_q, _record(tmp_path, body), HISTORICAL_HEAD, HISTORICAL_BASE, "B")


def test_required_scope_must_come_from_original_selector(
    reader: ModuleType, official_q: ModuleType, tmp_path: Path
) -> None:
    body = _result()
    body["required"] = []
    with pytest.raises(RuntimeError, match="qualification scope differs from original selector"):
        reader.x86_leg(official_q, _record(tmp_path, body), HISTORICAL_HEAD, HISTORICAL_BASE, "B")


def test_b_record_relabelled_a_is_not_a_selected_a_receipt(
    reader: ModuleType, official_q: ModuleType, tmp_path: Path
) -> None:
    body = _result()
    body["leg"] = "A"
    with pytest.raises(RuntimeError, match="qualification scope differs from original selector"):
        reader.x86_leg(official_q, _record(tmp_path, body), HISTORICAL_HEAD, HISTORICAL_BASE, "A")


def test_full_pregate_green_marker_is_required(
    reader: ModuleType, official_q: ModuleType, tmp_path: Path
) -> None:
    with zipfile.ZipFile(DATA / "cbb-original.zip") as original:
        pre = original.read(PREGATE_MEMBER)
    body = _result()
    _use_archive(
        body,
        _archive_clone(tmp_path, PREGATE_MEMBER, pre.replace(b"PREGATE GREEN ", b"PREGATE RED ")),
    )
    with pytest.raises(RuntimeError, match="official full pre-gate is not GREEN"):
        reader.x86_leg(official_q, _record(tmp_path, body), HISTORICAL_HEAD, HISTORICAL_BASE, "B")


@pytest.mark.parametrize("field", ["state", "exit", "identity", "before", "after"])
def test_actual_archived_receipt_must_prove_terminal_source(
    reader: ModuleType, official_q: ModuleType, tmp_path: Path, field: str
) -> None:
    with zipfile.ZipFile(DATA / "cbb-original.zip") as original:
        receipt = cast("dict[str, Any]", json.loads(original.read(RECEIPT_MEMBER)))
    receipt[field] = {"head": "0" * 40} if field in {"before", "after"} else None
    body = _result()
    _use_archive(
        body,
        _archive_clone(tmp_path, RECEIPT_MEMBER, json.dumps(receipt).encode("utf-8")),
    )
    with pytest.raises(RuntimeError, match="qualification actual receipt differs"):
        reader.x86_leg(official_q, _record(tmp_path, body), HISTORICAL_HEAD, HISTORICAL_BASE, "B")


def test_published_context_returns_the_original_record(reader: ModuleType) -> None:
    path = DATA / "published-858.json"
    result = reader.current_review_context({"path": str(path), "sha256": REVIEW_SHA})
    if result != _read(path):
        pytest.fail("context must preserve the actual published record without an added grant")


def test_wrong_published_digest_is_rejected_before_context_read(reader: ModuleType) -> None:
    with pytest.raises(RuntimeError, match="unread review bytes differ"):
        reader.current_review_context(
            {"path": str(DATA / "published-858.json"), "sha256": "0" * 64}
        )


def test_tampered_context_cannot_reuse_the_published_digest(
    reader: ModuleType, tmp_path: Path
) -> None:
    path = tmp_path / "negative-context.json"
    body = _read(DATA / "published-858.json")
    body["findings"] = ["explicit negative fixture"]
    path.write_text(json.dumps(body), encoding="utf-8")
    with pytest.raises(RuntimeError, match="external artifact bytes differ"):
        reader.current_review_context({"path": str(path), "sha256": REVIEW_SHA})


@pytest.mark.parametrize("head_kind", ["historical", "wrong_tree"])
def test_previous_head_or_wrong_tree_has_no_current_applicability(
    reader: ModuleType, head_kind: str
) -> None:
    head = reader.HISTORICAL_HEAD if head_kind == "historical" else reader.OBSERVED_HEAD
    tree = reader.HISTORICAL_TREE
    with pytest.raises(RuntimeError, match="prepared source applicability differs"):
        reader.current_cohort_review(
            {"path": str(DATA / "published-858.json"), "sha256": REVIEW_SHA}, head, tree
        )


def test_saved_e919_context_binding_is_validation_only(relocated_context: ModuleType) -> None:
    if relocated_context.e919_context_binding() is not None:
        pytest.fail("context binding must not manufacture a qualification or approval body")


@pytest.mark.parametrize("review_name", ["source7", "device", "host_import", "source3"])
def test_changed_review_cannot_reuse_its_published_context_pin(
    relocated_context: ModuleType, tmp_path: Path, review_name: str
) -> None:
    body = _read(DATA / (review_name + "-review.json"))
    body["findings"] = ["explicit negative fixture"]
    path = tmp_path / "negative-scoped-review.json"
    path.write_text(json.dumps(body), encoding="utf-8")
    relocated_context.E919_REVIEWS[review_name]["artifact"]["path"] = str(path)
    with pytest.raises(RuntimeError, match="external artifact bytes differ"):
        relocated_context.e919_context_binding()


def test_changed_adoption_cannot_reuse_its_published_pin(
    relocated_context: ModuleType, tmp_path: Path
) -> None:
    body = _read(DATA / "e919-source-delivery.json")
    body["head"] = HISTORICAL_HEAD
    path = tmp_path / "negative-adoption.json"
    path.write_text(json.dumps(body), encoding="utf-8")
    relocated_context.E919_ADOPTION_SPEC["path"] = str(path)
    with pytest.raises(RuntimeError, match="external artifact bytes differ"):
        relocated_context.e919_context_binding()


def test_changed_input_delta_cannot_reuse_its_published_pin(
    relocated_context: ModuleType, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    body = _read(DATA / "CURRENT_INPUT_DELTA.json")
    body["current_head"] = HISTORICAL_HEAD
    (tmp_path / "CURRENT_INPUT_DELTA.json").write_text(json.dumps(body), encoding="utf-8")
    monkeypatch.setattr(relocated_context, "AREA", tmp_path)
    with pytest.raises(RuntimeError, match="external artifact bytes differ"):
        relocated_context.e919_context_binding()
