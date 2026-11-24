"""VALIDATE-SOURCE-ONCE-PER-JOB-20261120: one publish job validates each distinct cut once."""

from __future__ import annotations

import pytest

from tests.unit.risk.test_paper_native_context import pending_native_source
from tests.unit.risk.test_paper_native_inputs import native_source
from trader_domain import paper_financial
from trader_domain.financial_job_scope import financial_job_scope
from trader_domain.paper_financial import FinancialError, PaperFinancialCut


def _counted(monkeypatch: pytest.MonkeyPatch) -> list[bytes]:
    calls: list[bytes] = []
    original = paper_financial._decode_financial_full

    def counted(data: bytes) -> PaperFinancialCut:
        calls.append(data)
        return original(data)

    monkeypatch.setattr(paper_financial, "_decode_financial_full", counted)
    return calls


def test_a_job_validates_each_cut_once_and_never_skips_the_check(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The first decode of a cut in a job runs the full decode and canonical re-encode check
    (RED if skipped); later decodes of the same bytes in the job reuse that validated cut; a
    non-canonical byte string is still refused; nothing is reused after the job."""
    data = native_source().cut_json.encode("utf-8")
    calls = _counted(monkeypatch)
    with financial_job_scope():
        first = paper_financial.decode_financial(data)
        assert calls == [data]  # The full original decode ran for the first use.
        again = paper_financial.decode_financial(data)
        assert again is first
        assert calls == [data]
        with pytest.raises(FinancialError):
            paper_financial.decode_financial(data + b" ")
        assert len(calls) == 2  # A different byte string is never answered from the entry.
        assert paper_financial.encode_financial(first) == data
    paper_financial.decode_financial(data)
    assert len(calls) == 3  # A closed job's validated cut is never reused.


def test_a_different_cut_in_the_same_job_is_validated_again(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    first_bytes = native_source().cut_json.encode("utf-8")
    second_bytes = pending_native_source()[0].cut_json.encode("utf-8")
    assert first_bytes != second_bytes
    calls = _counted(monkeypatch)
    with financial_job_scope():
        first = paper_financial.decode_financial(first_bytes)
        second = paper_financial.decode_financial(second_bytes)
        assert calls == [first_bytes, second_bytes]  # Each distinct cut validated on its own.
        assert first is not second
        assert paper_financial.decode_financial(second_bytes) is second
        assert len(calls) == 2
