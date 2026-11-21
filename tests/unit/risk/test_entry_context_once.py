"""VALIDATE-AT-BOUNDARY-20261121 for the configuration check of a TX1 ENTRY.

Measured DIAG-ENTRY-b58affa4-B (trader-test): ``check_executable`` replayed the committed
decision's context bytes again inside the TX1 ENTRY Writer job (1.33-1.40 s of its 1.8 s), after
the same bytes had been replayed at the DECISION commit; the ENTRY FULL then found the 15 s
approval expired. An ENTRY now reads the receipt's validated context (zero replays) and a
DECISION still replays at its commit: RED if the replay returns to the ENTRY or leaves the
DECISION, or if a receipt without its context stops refusing.

Measured DIAG-DCOMMIT-8cda3c8d-B: with that replay gone the next reader in the same ENTRY job,
``prepare_native_paper_entry``, paid the full replay (1.06-1.51 s); it now reads the same
validated context (RED if it replays again). The same run measured a decision commit decoding
its immutable unit bytes three times (350-400 ms each): a Work decodes them once (RED if a
second read decodes again).
"""

from __future__ import annotations

from types import SimpleNamespace
from typing import TYPE_CHECKING, cast

import pytest

from tests.unit.risk.test_native_paper_entry_kernel import _entry_data
from trader.risk import memory_store, native_paper, paper_config
from trader.risk.native_paper import (
    NativePaperWork,
    NativePaperWorkKind,
    prepare_native_paper_entry,
)

if TYPE_CHECKING:
    from trader.risk.memory_store import ContextBinding, DecisionReceipt, PreparedDecision


def _counted(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    calls: list[str] = []
    replayed, bound = object(), object()

    def replay(binding: object, final: object, answer: object) -> object:
        calls.append(f"replay:{binding}:{final}:{answer}")
        return replayed

    def decoded(binding: object) -> object:
        calls.append(f"bound:{binding}")
        return bound

    monkeypatch.setattr(memory_store, "_replayed_context", replay)
    monkeypatch.setattr(memory_store, "bound_decision_context", decoded)
    return calls


def _call(kind: NativePaperWorkKind, *, context: object = "B", records: tuple[str, ...]) -> object:
    work = cast("NativePaperWork", SimpleNamespace(_kind=kind))
    unit = cast("DecisionReceipt", SimpleNamespace(context=context, records=records, answer="A"))
    return paper_config._executable_context(work, unit)


def test_an_entry_reads_the_validated_context_and_never_replays(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls = _counted(monkeypatch)
    _call(NativePaperWorkKind.ENTRY, records=("R0", "R1"))
    assert calls == ["bound:B"]


def test_a_decision_still_replays_its_bytes_against_the_final_record(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls = _counted(monkeypatch)
    _call(NativePaperWorkKind.DECISION, records=("R0", "R1"))
    assert calls == ["replay:B:R1:A"]


def _refused(kind: NativePaperWorkKind) -> None:
    with pytest.raises(paper_config.PaperConfigurationUnavailable, match="context unavailable"):
        _call(kind, context=None, records=("R0",))
    with pytest.raises(paper_config.PaperConfigurationUnavailable, match="context unavailable"):
        _call(kind, records=())


def test_a_receipt_without_its_context_or_records_still_refuses(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls = _counted(monkeypatch)
    _refused(NativePaperWorkKind.ENTRY)
    _refused(NativePaperWorkKind.DECISION)
    assert calls == []


def test_a_retained_entry_prepares_with_the_validated_context_and_never_replays(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    before, known, record, event, source, parent = _entry_data()
    replays: list[object] = []
    bound: list[object] = []
    original_bound = memory_store.bound_decision_context

    def replay(binding: object, final: object, answer: object) -> object:
        replays.append((binding, final, answer))
        raise AssertionError

    def decoded(binding: ContextBinding) -> object:
        bound.append(binding)
        return original_bound(binding)

    monkeypatch.setattr(native_paper, "_replayed_context", replay)
    monkeypatch.setattr(native_paper, "bound_decision_context", decoded)
    result = prepare_native_paper_entry(before, known, record, event, source, parent=parent)
    assert replays == []
    assert bound == [known.context]
    assert result.after is not None
    assert result.step is not None


def test_a_decision_work_decodes_its_unit_bytes_once(monkeypatch: pytest.MonkeyPatch) -> None:
    decoded: list[bytes] = []
    unit = object()

    class _Adapter:
        def validate_json(self, data: bytes, *, strict: bool) -> object:
            assert strict
            decoded.append(data)
            return unit

    monkeypatch.setattr(native_paper, "_prepared_decision_adapter", _Adapter)
    monkeypatch.setattr(NativePaperWork, "_issued", lambda _work: None)
    work = object.__new__(NativePaperWork)
    vars(work).update(_kind=NativePaperWorkKind.DECISION, _unit_json=b"U", _unit_decoded=None)
    first: PreparedDecision | DecisionReceipt = work.unit()
    assert work.unit() is first
    assert first is unit
    assert decoded == [b"U"]
