"""Real FULL audit payload/restart controls, without claiming venue or intake authority."""

import asyncio
from pathlib import Path

import pytest
from pydantic import ValidationError

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.execution.test_reservations_handoff import approve, handoff_rig
from tests.unit.risk.test_recovered_management import make_request
from trader.risk.memory_store import EvaluationRequest
from trader.store import core_database_settings
from trader.store.audit_db import AuditLog
from trader.store.connection import WriterConnection
from trader.store.runtime import ExecutionStoreRuntime
from trader.sys.service.recovered_management_execution import (
    RecoveredManagementPendingV1,
    append_recovered_management_pending,
    recovered_management_pending,
)
from trader_domain.clock import ManualClock
from trader_domain.risk_intent import RiskBook


def pending() -> RecoveredManagementPendingV1:
    request = make_request(book=RiskBook.LIVE)
    return RecoveredManagementPendingV1(delivery_ref=request.delivery_ref, requests=(request,))


def test_pending_payload_survives_actual_full_and_a_new_store_owner(tmp_path: Path) -> None:
    original = pending()
    with handoff_rig(tmp_path) as current:
        owner, clock = current.runtime.core_writer, current.runtime.clock

        def write(writer: WriterConnection) -> None:
            with writer.transaction():
                append_recovered_management_pending(writer, clock, original)

        owner.call(write)
        assert owner.call(lambda writer: recovered_management_pending(AuditLog(writer, clock))) == (
            original,
        )
        current.runtime.close()
        later = ExecutionStoreRuntime(
            ManualClock(clock.now_utc_ns()), journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS
        )
        try:
            later.open_writer(
                core_database_settings(tmp_path, busy_timeout_ms=500),
                wait_for_dead_holder=True,
            )
            restored = later.core_writer.call(
                lambda writer: recovered_management_pending(AuditLog(writer, later.clock))
            )
            assert restored == (original,)
            assert restored[0].requests[0].horizon == original.requests[0].horizon
        finally:
            later.close()


def test_aborted_full_does_not_leave_a_pending_command(tmp_path: Path) -> None:
    with handoff_rig(tmp_path) as current:
        owner, clock = current.runtime.core_writer, current.runtime.clock

        def aborted(writer: WriterConnection) -> None:
            with writer.transaction():
                append_recovered_management_pending(writer, clock, pending())
                raise RuntimeError("actual transaction abort")

        with pytest.raises(RuntimeError, match="actual transaction abort"):
            owner.call(aborted)
        assert (
            owner.call(lambda writer: recovered_management_pending(AuditLog(writer, clock))) == ()
        )
        with pytest.raises(ValueError, match="FULL transaction"):
            owner.call(lambda writer: append_recovered_management_pending(writer, clock, pending()))


def test_metadata_append_alone_preserves_actual_retained_entry_facts(tmp_path: Path) -> None:
    with handoff_rig(tmp_path) as current:
        before = approve(current)
        repository = current.durable.repository
        intent = current.world.intents[0]
        receipt = repository.lookup(EvaluationRequest(intent))
        assert receipt is not None
        digest = repository.financial_digest()

        def write(writer: WriterConnection) -> None:
            with writer.transaction():
                append_recovered_management_pending(writer, current.runtime.clock, pending())

        current.runtime.core_writer.call(write)
        assert repository.financial_snapshot() == before
        assert repository.financial_digest() == digest
        assert repository.lookup(EvaluationRequest(intent)) == receipt

        async def retained_entry() -> None:
            async with current.engine.prepare_entry(intent) as prepared:
                assert prepared.intent == intent
                assert prepared.answer == receipt.answer

        asyncio.run(retained_entry())


def test_missing_historical_horizon_cannot_become_a_pending_order() -> None:
    legacy = make_request(book=RiskBook.LIVE, horizon=False)
    with pytest.raises(ValidationError, match="original executable delivery"):
        RecoveredManagementPendingV1(delivery_ref=legacy.delivery_ref, requests=(legacy,))
