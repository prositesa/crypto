"""VALIDATE-AT-BOUNDARY-20261121: a native PAPER source is validated once where it enters."""

from __future__ import annotations

from traceback import extract_stack

import pytest
from pydantic import TypeAdapter, ValidationError

from tests.unit.risk.test_paper_native_context import paper_native_case
from tests.unit.risk.test_paper_native_inputs import native_source
from trader_domain import paper_financial, risk_inputs
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.paper_financial import PaperFinancialCut, native_paper_projection
from trader_domain.risk_ceilings import native_paper_guard_facts
from trader_domain.risk_evaluate import evaluate
from trader_domain.risk_inputs import NativePaperSource, NativePaperSourceV2
from trader_domain.risk_reservations import ReservationLedger

SITES: list[str] = []


def _counted(monkeypatch: pytest.MonkeyPatch) -> list[bytes]:
    calls: list[bytes] = []
    original = paper_financial._decode_financial_full

    def counted(data: bytes) -> PaperFinancialCut:
        calls.append(data)
        SITES.append(" < ".join(f"{f.name}:{f.lineno}" for f in extract_stack(limit=9)[-9:-1]))
        return original(data)

    monkeypatch.setattr(paper_financial, "_decode_financial_full", counted)
    return calls


def test_the_entry_validation_still_refuses_noncanonical_cut_bytes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """New bytes are always validated where they enter: a non-canonical cut is refused, and a
    canonical one is decoded exactly once by the source's own validator (RED if skipped)."""
    good = native_source()
    calls = _counted(monkeypatch)
    entered = NativePaperSource.model_validate_json(good.model_dump_json(), strict=True)
    assert calls == [good.cut_json.encode("utf-8")]
    cut, _policy = entered.validated_originals()
    assert paper_financial.encode_financial(cut).decode("utf-8") == good.cut_json
    with pytest.raises(ValidationError, match="CANONICAL_BYTES_REQUIRED"):
        NativePaperSource.model_validate(
            {"version": 1, "cut_json": good.cut_json + " ", "policy_json": good.policy_json}
        )


def test_in_process_consumers_never_decode_a_validated_source_again(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The projection, the native guard facts and one complete risk evaluation of a native
    PAPER case use the validated source: zero further cut decodes (RED if re-validation creeps
    back into an in-process consumer)."""
    source = native_source()
    case = paper_native_case()
    calls = _counted(monkeypatch)
    projection = native_paper_projection(source)
    assert projection.cut is source.validated_originals()[0]
    native_paper_guard_facts(source, None)
    answer = evaluate(*case)
    assert answer.verdict.intent_id == case[0].intent_id
    assert calls == [], SITES[-len(calls) :]


def test_the_risk_ledger_text_is_validated_once_and_a_changed_text_again(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The V2 source's ledger is validated when the source enters; later reads of the same
    text reuse that ledger (RED if every read decodes it again), and a copy whose text changed
    is validated again and refused when it is not the canonical ledger."""
    economic = native_source()
    ledger = native_paper_projection(economic).reservation_ledger
    raw = canonical_bytes(loads_strict(TypeAdapter(ReservationLedger).dump_json(ledger)))
    built = NativePaperSourceV2(
        version=2,
        economic_source=economic,
        economic_event_id="a" * 64,
        economic_audit_sequence=1,
        risk_publication_id="b" * 64,
        risk_revision=0,
        risk_audit_head="0" * 64,
        risk_ledger_json=raw.decode("ascii"),
    )
    validations: list[object] = []
    adapter = TypeAdapter(ReservationLedger)

    class _Counted:
        """ADAPTER-ONCE-20261121: the one cached adapter; each ledger validation is counted."""

        def validate_json(self, data: bytes, *, strict: bool) -> ReservationLedger:
            validations.append(data)
            return adapter.validate_json(data, strict=strict)

        def dump_json(self, value: ReservationLedger, *, warnings: str) -> bytes:
            return adapter.dump_json(value, warnings=warnings)  # type: ignore[arg-type]

    monkeypatch.setattr(risk_inputs, "_reservation_ledger_adapter", _Counted)
    entered = NativePaperSourceV2.model_validate_json(built.model_dump_json(), strict=True)
    assert len(validations) == 1
    first = entered.reservation_ledger
    assert entered.reservation_ledger is first
    assert entered.evaluation_ledger is first
    assert first == ledger
    assert len(validations) == 1
    changed = entered.model_copy(update={"risk_ledger_json": entered.risk_ledger_json + " "})
    with pytest.raises(ValueError, match="canonical original PAPER ledger"):
        _ = changed.reservation_ledger
    assert len(validations) == 2
