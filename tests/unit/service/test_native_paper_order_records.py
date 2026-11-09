"""Actual native owner/origin controls; approved ENTRY/TX2 integration stays OPEN."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from typing import TYPE_CHECKING, cast

import pytest

from tests.unit.risk import test_native_paper_prepared_entry as prepared_cases
from tests.unit.risk.engine_support import entry_case, on_book
from tests.unit.service import test_native_paper_read_data as read_cases
from trader.admin.ctl import market_source as original_market_source
from trader.risk import native_paper as native_module
from trader.risk.inputs import NativeStageAUnavailable, RepositoryClock
from trader.risk.memory_store import EvaluationRequest, InvalidCommit
from trader.store.audit_db import AuditLog
from trader.sys.service import paper_order_records as records_module
from trader.sys.service.paper_entry import NativePaperEntryAdmission
from trader.sys.service.paper_order_records import NativePaperOrderRecords
from trader_domain.canonical_json import canonical_bytes
from trader_domain.risk_inputs import OperatingFacts
from trader_domain.risk_intent import RiskBook, TradeIntent
from trader_domain.risk_records import plain_object

if TYPE_CHECKING:
    from tests.unit.service.test_native_paper_initial_state import InitialInputs
    from trader.execution.engine import AdmittedEntry
    from trader_domain.exec_journal import DispatchRecord

native_financial_case = prepared_cases.financial_case
initial_inputs = read_cases.initial_inputs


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


@dataclass
class _ScriptedM78Cycle:
    """Controlled TOOL lifecycle DATA; no provider, approval or production AAL."""

    phases: tuple[str, ...] = ("CREATED",)
    intent: TradeIntent | None = None
    malformed: bool = False

    def parse(self, document: bytes) -> TradeIntent:
        assert self.phases == ("CREATED",)
        try:
            parsed = TradeIntent.model_validate_json(document, strict=True)
        except ValueError:
            self.malformed = True
            self.phases += ("INVALID",)
            raise
        self.intent = parsed
        self.phases += ("VALIDATED",)
        return parsed

    def begin(self) -> None:
        assert self.phases == ("CREATED", "VALIDATED")
        assert self.intent is not None
        assert not self.malformed
        self.phases += ("RUNNING",)

    def finish(self) -> None:
        assert self.phases == ("CREATED", "VALIDATED", "RUNNING")
        self.phases += ("COMPLETED",)

    def operating(self, now: int, *, db_ok: bool, audit_ok: bool) -> OperatingFacts:
        # This describes the actually parsed/running scripted cycle. It does not
        # claim an AI provider, native receipt or production health producer.
        return OperatingFacts(
            as_of_utc_ns=now,
            ai_available=self.phases == ("CREATED", "VALIDATED", "RUNNING"),
            db_ok=db_ok,
            audit_ok=audit_ok,
            malformed_ai_response=self.malformed,
        )


async def _actual_scripted_health(active: read_cases._Active) -> tuple[bool, bool]:
    case = active.case
    publication = case.paper._configuration_publication
    assert publication is not None

    def inspect(writer: object) -> tuple[bool, bool]:
        from trader.store.connection import WriterConnection  # noqa: PLC0415 -- Actual native Writer callback only.

        assert type(writer) is WriterConnection
        assert writer is case.paper.owner._writer
        assert not writer.transaction_active
        checked = writer.query("PRAGMA quick_check")
        audit = AuditLog(writer, case.paper.owner.clock).verify()
        committed = writer.query(
            "SELECT event_id,audit_seq FROM event_outbox WHERE event_id=?",
            (publication.event_id,),
        )
        assert len(committed) == 1
        assert committed[0][0] == publication.event_id
        sequence = committed[0][1]
        assert type(sequence) is int
        assert 0 < sequence <= audit.sequence
        return checked == [("ok",)], audit.sequence > 0

    return await case.paper.owner.run(inspect)


def test_controlled_script_lifecycle_uses_actual_committed_store_health(
    initial_inputs: InitialInputs, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        async with read_cases._active_case(initial_inputs, monkeypatch) as active:
            cycle = _ScriptedM78Cycle()
            intent = on_book(entry_case(), RiskBook.PAPER)[0]
            parsed = cycle.parse(canonical_bytes(plain_object(intent)))
            assert parsed == intent
            cycle.begin()
            db_ok, audit_ok = await _actual_scripted_health(active)
            assert db_ok
            assert audit_ok
            now = RepositoryClock(active.case.owner).now_utc_ns()
            assert now is not None
            observed = cycle.operating(now, db_ok=db_ok, audit_ok=audit_ok)
            assert observed.ai_available is True
            assert observed.db_ok is True
            assert observed.audit_ok is True
            assert observed.malformed_ai_response is False
            assert active.case.owner.lookup(EvaluationRequest(parsed)) is None
            cycle.finish()
            assert cycle.operating(now, db_ok=db_ok, audit_ok=audit_ok).ai_available is False
            assert cycle.phases == ("CREATED", "VALIDATED", "RUNNING", "COMPLETED")

    asyncio.run(scenario())


def test_actual_native_financial_root_cannot_supply_legacy_virtual_stage_a_keys(
    initial_inputs: InitialInputs, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Causal prerequisite control, not approved-entry/StageA acceptance."""

    async def scenario() -> None:
        async with read_cases._active_case(initial_inputs, monkeypatch) as active:
            repository = active.case.owner
            before = repository._capture_root()
            assert before.books[RiskBook.PAPER].virtual is None
            intent = on_book(entry_case(), RiskBook.PAPER)[0]
            with pytest.raises(NativeStageAUnavailable, match="native account is not initialized"):
                original_market_source._required_keys(before, intent)
            assert repository._capture_root() is before
            assert repository.lookup(EvaluationRequest(intent)) is None
            assert not repository._works

    asyncio.run(scenario())
