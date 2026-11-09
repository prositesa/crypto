"""Actual native owner/origin controls; approved ENTRY/TX2 integration stays OPEN."""

from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING, cast

import pytest

from tests.unit.risk import test_native_paper_prepared_entry as prepared_cases
from trader.risk import native_paper as native_module
from trader.risk.memory_store import InvalidCommit
from trader.sys.service import paper_order_records as records_module
from trader.sys.service.paper_entry import NativePaperEntryAdmission
from trader.sys.service.paper_order_records import NativePaperOrderRecords
from trader_domain.risk_intent import RiskBook

if TYPE_CHECKING:
    from trader.execution.engine import AdmittedEntry
    from trader_domain.exec_journal import DispatchRecord

native_financial_case = prepared_cases.financial_case


def test_original_restore_and_retained_read_install_the_complete_machine(
    native_financial_case: prepared_cases._FinancialCase,
) -> None:
    async def scenario() -> None:
        async with prepared_cases._native_case(native_financial_case) as (
            _runtime,
            repository,
            _risk,
            _intent,
        ):
            before = repository.machine_snapshot()
            assert before.risk_digest == repository._digest
            snapshot = repository.read(RiskBook.PAPER)
            assert snapshot is not None
            source = await repository.capture_source_async(snapshot.stamp)
            current = repository.machine_snapshot()
            assert current.publication_id == source.risk_publication_id
            assert current.risk_digest == repository._digest
            assert current.dispatches == before.dispatches
            assert current.orders == before.orders
            assert current.dispatch_states == before.dispatch_states
            assert not repository._works
            assert not repository._closed

    asyncio.run(scenario())


def test_actual_runtime_cannot_substitute_an_unissued_admission(
    native_financial_case: prepared_cases._FinancialCase,
) -> None:
    async def scenario() -> None:
        async with prepared_cases._native_case(native_financial_case) as (
            runtime,
            repository,
            _risk,
            _intent,
        ):
            root, digest = repository._capture_root(), repository._digest
            with pytest.raises(InvalidCommit, match="PAPER_ADMISSION_UNISSUED_OR_CLOSED_OWNER"):
                NativePaperOrderRecords(runtime, object.__new__(NativePaperEntryAdmission))
            assert repository._capture_root() is root
            assert repository._digest == digest
            assert not repository._works

    asyncio.run(scenario())


@pytest.mark.parametrize("operation", ["claim_sent_async", "never_sent", "commit_async"])
def test_unissued_actor_refuses_before_donated_record_access(operation: str) -> None:
    reads: list[str] = []

    class ForeignRecord:
        @property
        def key(self) -> object:
            reads.append("key")
            return object()

    async def scenario() -> None:
        actor = object.__new__(NativePaperOrderRecords)
        record = cast("DispatchRecord", ForeignRecord())
        if operation == "claim_sent_async":
            with pytest.raises(InvalidCommit, match="PAPER_RECORDS_UNISSUED_OWNER"):
                await actor.claim_sent_async(record, deadline_ns=0)
        elif operation == "never_sent":
            with pytest.raises(InvalidCommit, match="PAPER_RECORDS_UNISSUED_OWNER"):
                await actor.never_sent(record, 0)
        else:
            with pytest.raises(InvalidCommit, match="PAPER_RECORDS_UNISSUED_OWNER"):
                await actor.commit_async(cast("AdmittedEntry", object()), record, deadline_ns=0)
        assert reads == []

    asyncio.run(scenario())


def test_actual_repository_rejects_an_unissued_journal_before_capture_getters(
    native_financial_case: prepared_cases._FinancialCase,
) -> None:
    reads: list[str] = []

    class ForeignLoan:
        @property
        def captured(self) -> object:
            reads.append("captured")
            return object()

    async def scenario() -> None:
        async with prepared_cases._native_case(native_financial_case) as (
            _runtime,
            repository,
            _risk,
            _intent,
        ):
            root, digest = repository._capture_root(), repository._digest
            with pytest.raises(InvalidCommit, match="PAPER_JOURNAL_UNISSUED_LOAN"):
                await repository.commit_journal_async(ForeignLoan())
            assert reads == []
            assert repository._capture_root() is root
            assert repository._digest == digest
            assert not repository._works
            assert not repository._closed

    asyncio.run(scenario())


def test_original_repository_guard_refuses_descriptor_before_getter_and_restores(
    native_financial_case: prepared_cases._FinancialCase,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    reads: list[str] = []

    def donated(_self: object) -> object:
        reads.append("machine_snapshot")
        return object()

    async def scenario() -> None:
        async with prepared_cases._native_case(native_financial_case) as (
            _runtime,
            repository,
            _risk,
            _intent,
        ):
            before = repository.machine_snapshot()
            with monkeypatch.context() as patch:
                patch.setattr(type(repository), "machine_snapshot", property(donated))
                with pytest.raises(
                    InvalidCommit, match="PAPER_JOURNAL_ORIGINAL_REPOSITORY_LAYOUT_CHANGED"
                ):
                    records_module._repository_originals(repository)
                assert reads == []
            records_module._repository_originals(repository)
            assert repository.machine_snapshot() is before
            assert not repository._works

    asyncio.run(scenario())


def test_an_exact_capsule_copy_is_not_a_completed_concrete_issuer(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    original = records_module._NATIVE_PAPER_JOURNAL_ISSUER
    original.check()
    copied = native_module._NativePaperJournalIssuer(
        original.module, original.actor, original.namespace, original.operations
    )
    with monkeypatch.context() as patch:
        patch.setattr(records_module, "_NATIVE_PAPER_JOURNAL_ISSUER", copied)
        with pytest.raises(InvalidCommit, match="PAPER_JOURNAL_UNISSUED_CONCRETE_ISSUER"):
            copied.check()
    original.check()
