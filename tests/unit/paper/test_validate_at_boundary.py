"""VALIDATE-AT-BOUNDARY-20261121: a native PAPER source is validated once where it enters."""

from __future__ import annotations

from traceback import extract_stack

import pytest
from pydantic import ValidationError

from tests.unit.risk.test_paper_native_context import paper_native_case
from tests.unit.risk.test_paper_native_inputs import native_source
from trader_domain import paper_financial
from trader_domain.paper_financial import PaperFinancialCut, native_paper_projection
from trader_domain.risk_ceilings import native_paper_guard_facts
from trader_domain.risk_evaluate import evaluate
from trader_domain.risk_inputs import NativePaperSource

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
