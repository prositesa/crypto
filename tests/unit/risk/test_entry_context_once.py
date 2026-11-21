"""VALIDATE-AT-BOUNDARY-20261121 for the configuration check of a TX1 ENTRY.

Measured DIAG-ENTRY-b58affa4-B (trader-test): ``check_executable`` replayed the committed
decision's context bytes again inside the TX1 ENTRY Writer job (1.33-1.40 s of its 1.8 s), after
the same bytes had been replayed at the DECISION commit; the ENTRY FULL then found the 15 s
approval expired. An ENTRY now reads the receipt's validated context (zero replays) and a
DECISION still replays at its commit: RED if the replay returns to the ENTRY or leaves the
DECISION, or if a receipt without its context stops refusing.
"""

from __future__ import annotations

from types import SimpleNamespace
from typing import TYPE_CHECKING, cast

import pytest

from trader.risk import memory_store, paper_config
from trader.risk.native_paper import NativePaperWorkKind

if TYPE_CHECKING:
    from trader.risk.memory_store import DecisionReceipt
    from trader.risk.native_paper import NativePaperWork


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
