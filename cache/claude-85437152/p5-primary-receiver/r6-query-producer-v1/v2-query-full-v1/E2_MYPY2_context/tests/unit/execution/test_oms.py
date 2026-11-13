"""Actual Store-backed OMS acknowledgements; synthetic native evidence only."""

from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, replace
from decimal import Decimal
from pathlib import Path
from typing import NoReturn

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.execution.test_journal_model import make_record
from tests.unit.execution.test_order_table import native, order
from trader.execution.oms import OMS, OmsConflictError, OmsEffectError
from trader.store import core_database_settings
from trader.store.audit_db import AuditHead, AuditLog
from trader.store.journal_db import DbJournal
from trader.store.repos.base import load_row
from trader.store.repos.events import OutboxEvent
from trader.store.repos.models import OrderRow
from trader.store.runtime import ExecutionStoreRuntime
from trader_domain.clock import ManualClock
from trader_domain.exchange_models import OrderStatus
from trader_domain.exec_journal import DispatchRecord
from trader_domain.exec_machine import OrderEvidence, OrderRecord, OrderState


@dataclass(frozen=True, slots=True)
class Rig:
    runtime: ExecutionStoreRuntime
    journal: DbJournal
    oms: OMS
    dispatch: DispatchRecord
    order: OrderRecord


@contextmanager
def rig(tmp_path: Path) -> Iterator[Rig]:
    runtime = ExecutionStoreRuntime(
        ManualClock(0, 0), journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS
    )
    try:
        runtime.open_writer(
            core_database_settings(tmp_path, busy_timeout_ms=500),
            wait_for_dead_holder=True,
        )
        journal = runtime.journal
        dispatch = make_record()
        journal.reserve(dispatch)
        journal.mark_sent(dispatch.key)
        yield Rig(runtime, journal, OMS(journal), dispatch, order(quantity=Decimal(1)))
    finally:
        runtime.close()


def stored_order(current: Rig) -> OrderRow:
    row = current.journal.owner.call(
        lambda writer: load_row(writer, OrderRow, (current.order.client_id,), current.journal.clock)
    )
    assert row is not None
    return row


def evidence_count(current: Rig) -> int:
    rows = current.journal.owner.call(
        lambda writer: writer.query("SELECT event_id FROM order_event")
    )
    return len(rows)


def audit_head(current: Rig) -> AuditHead:
    return current.journal.owner.call(
        lambda writer: AuditLog(writer, current.journal.clock).verify()
    )


def outbox(current: Rig) -> tuple[OutboxEvent, ...]:
    return current.runtime.outbox.read(after=0, limit=20)


def test_acknowledgement_commits_state_evidence_audit_and_outbox_together(tmp_path: Path) -> None:
    with rig(tmp_path) as current:
        before_outbox = outbox(current)
        before_audit = audit_head(current)
        result = current.oms.acknowledge(current.dispatch.key, current.order, native(current.order))
        assert result.order.state is OrderState.ACKED
        assert result.effects == ()
        assert not result.duplicate
        row = stored_order(current)
        assert row.state == OrderState.ACKED.value
        assert row.revision == 3
        assert row.order_id == result.order.order_id
        assert row.cum_qty == Decimal(0)
        assert evidence_count(current) == 1
        assert audit_head(current).sequence == before_audit.sequence + 2
        after_outbox = outbox(current)
        assert len(after_outbox) == len(before_outbox) + 1
        assert after_outbox[-1].kind == "ORDER_SUBMITTED"
        after = after_outbox[-1].payload["after"]
        assert isinstance(after, dict)
        assert after["state"] == "ACKED"


def test_duplicate_is_idempotent_and_a_newer_stale_change_rolls_back(tmp_path: Path) -> None:
    with rig(tmp_path) as current:
        evidence = native(current.order)
        first = current.oms.acknowledge(current.dispatch.key, current.order, evidence)
        assert not first.duplicate
        before_revision = stored_order(current).revision
        before_audit = audit_head(current)
        before_outbox = outbox(current)
        duplicate = current.oms.acknowledge(current.dispatch.key, current.order, evidence)
        assert duplicate.duplicate
        assert duplicate.order == first.order
        assert stored_order(current).revision == before_revision
        assert audit_head(current) == before_audit
        assert outbox(current) == before_outbox
        with pytest.raises(OmsConflictError, match="STALE"):
            current.oms.acknowledge(
                current.dispatch.key,
                current.order,
                native(current.order, observed=13_000_000_000),
            )
        assert stored_order(current).revision == before_revision
        assert audit_head(current) == before_audit
        assert outbox(current) == before_outbox
        assert evidence_count(current) == 1


def test_state_failure_rolls_back_evidence_audit_and_outbox(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with rig(tmp_path) as current:
        before_audit = audit_head(current)
        before_outbox = outbox(current)

        def fail(*_args: object, **_kwargs: object) -> NoReturn:
            raise OSError("synthetic OMS state failure")

        monkeypatch.setattr("trader.execution.oms.replace_pending", fail)
        with pytest.raises(OSError, match="synthetic OMS state failure"):
            current.oms.acknowledge(current.dispatch.key, current.order, native(current.order))
        assert stored_order(current).state == OrderState.SENT.value
        assert evidence_count(current) == 0
        assert audit_head(current) == before_audit
        assert outbox(current) == before_outbox


def test_effect_requiring_fill_or_reservation_is_not_silently_written(tmp_path: Path) -> None:
    with rig(tmp_path) as current:
        partial = native(current.order, OrderStatus.PARTIALLY_FILLED, Decimal("0.5"))
        with pytest.raises(OmsEffectError, match="EFFECT_HANDLER_REQUIRED") as refused:
            current.oms.acknowledge(current.dispatch.key, current.order, partial)
        assert refused.value.effects
        assert stored_order(current).state == OrderState.SENT.value
        assert evidence_count(current) == 0


def test_legacy_note_keeps_its_own_transaction_and_is_idempotent(tmp_path: Path) -> None:
    with rig(tmp_path) as current:
        evidence = native(current.order)
        before_audit = audit_head(current)
        before_outbox = outbox(current)
        current.journal.note(current.dispatch.key, evidence)
        assert stored_order(current).state == OrderState.SENT.value
        assert evidence_count(current) == 1
        assert audit_head(current).sequence == before_audit.sequence + 1
        committed = audit_head(current)
        current.journal.note(current.dispatch.key, evidence)
        assert evidence_count(current) == 1
        assert audit_head(current) == committed
        assert outbox(current) == before_outbox


def test_wrong_evidence_binding_cannot_write_to_an_order(tmp_path: Path) -> None:
    with rig(tmp_path) as current:
        evidence: OrderEvidence = native(current.order)
        wrong = replace(evidence, client_id="entL00" + "1" * 26)
        with pytest.raises(ValueError, match="SCOPE_MISMATCH"):
            current.oms.acknowledge(current.dispatch.key, current.order, wrong)
        assert stored_order(current).state == OrderState.SENT.value
        assert evidence_count(current) == 0
