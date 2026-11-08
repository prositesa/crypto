"""Real-owner ENTRY refusal custody; no operational G1/S9/ACTIVE/actor positive."""

import asyncio
from typing import TYPE_CHECKING, cast

import pytest

from tests.unit.risk import test_native_paper_prepared_entry as prepared_cases
from trader.risk.memory_store import EvaluationRequest, InvalidCommit
from trader.risk.paper_prepared import (
    _check_native_paper_entry,
    _claim_native_paper_entry,
    _EntryLoan,
)
from trader.sys.service.paper_entry_publication import NativePaperEntryPublication
from trader.sys.service.paper_plans import NativePaperPlans, NativePaperPlanUnavailableError

if TYPE_CHECKING:
    from trader.execution.engine import ExecEngine
    from trader_domain.exec_journal import DispatchRecord

native_financial_case = prepared_cases.financial_case


def test_entry_publication_requires_a_completed_original_plan_owner(
    native_financial_case: prepared_cases._FinancialCase,
) -> None:
    async def scenario() -> None:
        async with prepared_cases._native_case(native_financial_case) as (
            runtime,
            repository,
            risk,
            _intent,
        ):
            before = repository._capture_root()
            with pytest.raises(NativePaperPlanUnavailableError, match="PAPER_PLAN"):
                NativePaperEntryPublication(
                    runtime=runtime, risk=risk, plans=object.__new__(NativePaperPlans)
                )
            assert repository._capture_root() is before
            assert not repository._works

    asyncio.run(scenario())


def test_entry_receiver_refuses_unissued_publication_before_engine_or_record_access(
    native_financial_case: prepared_cases._FinancialCase,
) -> None:
    async def scenario() -> None:
        async with prepared_cases._native_case(native_financial_case) as (
            _runtime,
            repository,
            risk,
            intent,
        ):
            answer = await risk.evaluate(intent)
            assert answer.approval is None
            receipt = repository.lookup(EvaluationRequest(intent))
            before = repository._capture_root()
            async with risk.prepare_paper_entry(intent) as prepared:
                shell = object.__new__(NativePaperEntryPublication)
                with pytest.raises(InvalidCommit, match="UNISSUED_PUBLICATION"):
                    await shell.commit_async(
                        prepared,
                        cast("ExecEngine", object()),
                        cast("DispatchRecord", object()),
                        deadline_ns=0,
                    )
            assert repository.lookup(EvaluationRequest(intent)) == receipt
            assert repository._capture_root() is before
            assert not repository._works

    asyncio.run(scenario())


def test_actual_prepared_refusal_cannot_supply_an_unissued_final_stage(
    native_financial_case: prepared_cases._FinancialCase,
) -> None:
    async def scenario() -> None:
        async with prepared_cases._native_case(native_financial_case) as (
            _runtime,
            repository,
            risk,
            intent,
        ):
            answer = await risk.evaluate(intent)
            assert answer.approval is None
            before = repository._capture_root()
            async with risk.prepare_paper_entry(intent) as prepared:
                with pytest.raises(NativePaperPlanUnavailableError, match="UNISSUED_FINAL_STAGE"):
                    _claim_native_paper_entry(prepared, object())
            assert repository._capture_root() is before
            assert not repository._works

    asyncio.run(scenario())


def test_actual_native_owner_rejects_unissued_entry_loan_before_writer_work(
    native_financial_case: prepared_cases._FinancialCase,
) -> None:
    async def scenario() -> None:
        async with prepared_cases._native_case(native_financial_case) as (
            _runtime,
            repository,
            _risk,
            _intent,
        ):
            before, digest = repository._capture_root(), repository._digest
            shell = object.__new__(_EntryLoan)
            with pytest.raises(InvalidCommit, match="UNISSUED_OR_RETIRED_LOAN"):
                _check_native_paper_entry(shell, caller=False)
            with pytest.raises(InvalidCommit, match="UNISSUED_OR_RETIRED_LOAN"):
                await repository.commit_entry_async(shell)
            assert repository._capture_root() is before
            assert repository._digest == digest
            assert not repository._works
            assert not repository._closed

    asyncio.run(scenario())
