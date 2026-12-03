"""VALIDATE-SOURCE-ONCE-PER-JOB-20261120 applied to the PAPER Writer read jobs.

Measured DIAG-PERSIST-3993f00c-B / DIAG-PERSIST-ab4037cc-B (x86): the Stage A source read
(``_capture_native_work``) and the observation's history read (``native_flat_history``) ran
without a job scope, so the same immutable cut was fully encoded and checked at each use.
Inside one read job each object is encoded once; every check still runs on its first use.
"""

from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING

from tests.unit.risk.test_native_paper_prepared_entry import _native_case, financial_case
from trader.store.repos import paper as paper_repo
from trader_domain import paper_financial
from trader_domain.financial_job_scope import once_by_identity
from trader_domain.risk_intent import RiskBook

if TYPE_CHECKING:
    import pytest

    from tests.unit.risk.test_native_paper_prepared_entry import _FinancialCase
    from trader_domain.paper_financial import PaperFinancialCut, PaperFinancialPolicy

# The imported fixture retains the original audited Core rows and functional waits.
__all__ = ["financial_case"]


def test_the_source_read_job_encodes_each_immutable_cut_once(
    financial_case: _FinancialCase, monkeypatch: pytest.MonkeyPatch
) -> None:
    """One Stage A source read: at least one full encode ran (the check is never skipped) and
    no live object was fully encoded twice in that job (RED without the job scope)."""
    encoded: list[PaperFinancialCut | PaperFinancialPolicy] = []
    full = paper_financial._encode_financial_full

    def counted(value: PaperFinancialCut | PaperFinancialPolicy) -> bytes:
        encoded.append(value)  # Kept alive, so distinct objects keep distinct ids.
        return full(value)

    async def scenario() -> None:
        async with _native_case(financial_case) as (_, repository, _, _):
            snapshot = repository.read(RiskBook.PAPER)
            assert snapshot is not None
            monkeypatch.setattr(paper_financial, "_encode_financial_full", counted)
            source = await repository.capture_source_async(snapshot.stamp)
            monkeypatch.setattr(paper_financial, "_encode_financial_full", full)
            assert source.reservation_ledger == snapshot.ledger

    asyncio.run(scenario())
    assert encoded
    assert len({id(value) for value in encoded}) == len(encoded)


def test_a_read_job_scope_ends_with_its_job() -> None:
    """The wrapper opens the publish-job scope only for its own job: inside it a second use of
    the same object reuses the first result; outside it every use builds again."""

    def read(_writer: object) -> str:
        first = once_by_identity("probe", read, object)
        assert once_by_identity("probe", read, object) is first
        return "done"

    assert paper_repo._in_job_scope(read)(object()) == "done"  # type: ignore[arg-type]
    outside = once_by_identity("probe", read, object)
    assert once_by_identity("probe", read, object) is not outside
