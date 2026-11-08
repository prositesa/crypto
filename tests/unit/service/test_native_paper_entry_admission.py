"""Original PAPER admission origin controls; genuine approved actor remains separate."""

from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING, cast

import pytest

from tests.unit.risk import test_native_paper_prepared_entry as prepared_cases
from trader.risk.memory_store import EvaluationRequest, InvalidCommit
from trader.sys.service.paper_entry import NativePaperAdmittedEntry, NativePaperEntryAdmission
from trader.sys.service.paper_entry_publication import NativePaperEntryPublication

if TYPE_CHECKING:
    from trader.execution.engine import ExecEngine
    from trader_domain.exec_journal import DispatchRecord
    from trader_domain.risk_intent import TradeIntent

native_financial_case = prepared_cases.financial_case


def test_admitted_entry_cannot_be_constructed_from_answer_data() -> None:
    with pytest.raises(InvalidCommit, match="ORIGINAL_CONTEXT_REQUIRED"):
        NativePaperAdmittedEntry()


def test_unissued_admission_rejects_before_reading_the_supplied_intent() -> None:
    reads: list[str] = []

    class Foreign:
        @property
        def book(self) -> None:
            reads.append("book")

    async def scenario() -> None:
        admission = object.__new__(NativePaperEntryAdmission)
        with pytest.raises(InvalidCommit, match="UNISSUED_OR_CLOSED_OWNER"):
            async with admission.admit(cast("TradeIntent", Foreign())):
                pytest.fail("an unissued admission yielded a context")
        assert reads == []

    asyncio.run(scenario())


@pytest.mark.parametrize("operation", ["approval", "refusal", "commit", "commit_async"])
def test_unissued_admitted_context_cannot_read_or_publish(operation: str) -> None:
    async def scenario() -> None:
        admitted = object.__new__(NativePaperAdmittedEntry)
        if operation in {"approval", "refusal"}:
            with pytest.raises(InvalidCommit, match="UNISSUED_OR_RETIRED_CONTEXT"):
                getattr(admitted, operation)
        elif operation == "commit":
            with pytest.raises(InvalidCommit, match="UNISSUED_OR_RETIRED_CONTEXT"):
                admitted.commit(cast("DispatchRecord", object()))
        else:
            with pytest.raises(InvalidCommit, match="UNISSUED_OR_RETIRED_CONTEXT"):
                await admitted.commit_async(
                    cast("ExecEngine", object()),
                    cast("DispatchRecord", object()),
                    deadline_ns=0,
                )

    asyncio.run(scenario())


def test_actual_runtime_and_prepared_lease_cannot_substitute_for_completed_publication(
    native_financial_case: prepared_cases._FinancialCase,
) -> None:
    async def scenario() -> None:
        async with prepared_cases._native_case(native_financial_case) as (
            runtime,
            repository,
            risk,
            intent,
        ):
            answer = await risk.evaluate(intent)
            assert answer.approval is None
            before, digest = repository._capture_root(), repository._digest
            receipt = repository.lookup(EvaluationRequest(intent))
            async with risk.prepare_paper_entry(intent) as prepared:
                prepared.check_current()
                with pytest.raises(InvalidCommit, match="COMPLETED_PUBLICATION_REQUIRED"):
                    NativePaperEntryAdmission(
                        runtime=runtime,
                        risk=risk,
                        publication=object.__new__(NativePaperEntryPublication),
                    )
                prepared.check_current()
            assert repository.lookup(EvaluationRequest(intent)) == receipt
            assert repository._capture_root() is before
            assert repository._digest == digest
            assert not repository._works
            assert not repository._closed

    asyncio.run(scenario())
