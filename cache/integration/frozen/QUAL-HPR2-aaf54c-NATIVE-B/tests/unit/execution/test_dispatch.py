"""E8/E11 actual Store context data; no token, exchange, or LIVE admission fixture."""

import asyncio
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, replace
from pathlib import Path
from threading import Event

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.execution.test_journal_model import make_key, make_record
from trader.execution.dispatch import AcceptanceBounds, send_window
from trader.store import core_database_settings
from trader.store.audit_db import AuditContext, AuditIntegrityError, AuditLog
from trader.store.connection import WriterConnection
from trader.store.journal_db import DbJournal, key_text
from trader.store.repos.base import effect_hash, load_row
from trader.store.repos.models import DispatchRow
from trader.store.runtime import ExecutionStoreRuntime
from trader.store.writer_thread import WriterClosedError
from trader.sys.service.production_ports import DispatchContextError, StoreDispatchContexts
from trader_domain.clock import ManualClock
from trader_domain.exec_journal import DispatchRecord
from trader_domain.guard_wire import WriteRequest, decode
from trader_domain.risk_records import plain_object

BOUNDS = AcceptanceBounds(
    clock_uncertainty_ns=500_000_000,
    acceptance_margin_ns=1_000_000_000,
    gate_timeout_ns=2_000_000_000,
)
"""Synthetic service bounds: the record's 9 s horizon and 3 s recvWindow leave a 2.5 s cutoff."""


@dataclass(frozen=True, slots=True)
class ContextRig:
    runtime: ExecutionStoreRuntime
    journal: DbJournal
    clock: ManualClock
    record: DispatchRecord
    source: StoreDispatchContexts


@contextmanager
def context_rig(tmp_path: Path, *, wrong_gate_hash: bool = False) -> Iterator[ContextRig]:
    clock = ManualClock(0, 0)
    runtime = ExecutionStoreRuntime(clock, journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    try:
        runtime.open_writer(
            core_database_settings(tmp_path, busy_timeout_ms=500), wait_for_dead_holder=True
        )
        original = make_record()
        record = replace(
            original, gate_request_sha256="b" * 64 if wrong_gate_hash else original.request_hash
        )
        source = StoreDispatchContexts(runtime.journal, boot_id=record.tx2_boot_id, bounds=BOUNDS)
        yield ContextRig(runtime, runtime.journal, clock, record, source)
    finally:
        runtime.close()


def context(current: ContextRig, *, deadline_ns: int = 1_000_000_000) -> object:
    return asyncio.run(current.source.context(current.record.key, deadline_ns=deadline_ns))


def test_actual_sent_context_is_bound_to_canonical_wire_without_any_write(tmp_path: Path) -> None:
    with context_rig(tmp_path) as current:
        current.journal.reserve(current.record)
        current.journal.mark_sent(current.record.key)
        before = current.journal.owner.call(lambda writer: AuditLog(writer, current.clock).verify())
        events = current.runtime.outbox.read(after=0, limit=20)
        result = asyncio.run(current.source.context(current.record.key, deadline_ns=1_000_000_000))
        assert result is not None
        wire = decode(WriteRequest, current.record.canonical_request)
        assert result.key == current.record.key
        assert result.scope == current.record.scope
        assert result.instrument == current.record.instrument
        assert result.request_id == wire.request_id
        assert result.client_id == wire.client_id
        assert result.envelope == wire.envelope
        assert result.gate_request_sha256 == current.record.request_hash
        # The face's frame-write deadline is the dispatcher's send cutoff, not the last
        # signing time (the gate may sign up to its timeout after the frame write).
        cutoff, latest_sign = send_window(current.record, BOUNDS)
        assert result.send_by_ns == cutoff == latest_sign - BOUNDS.gate_timeout_ns
        assert result.amendment is None
        assert current.runtime.outbox.read(after=0, limit=20) == events
        assert (
            current.journal.owner.call(lambda writer: AuditLog(writer, current.clock).verify())
            == before
        )


def test_missing_and_created_dispatch_never_become_sendable_context(tmp_path: Path) -> None:
    with context_rig(tmp_path) as current:
        assert context(current) is None
        current.journal.reserve(current.record)
        assert context(current) is None
        assert asyncio.run(current.source.context(make_key(1), deadline_ns=1_000_000_000)) is None
        row = current.journal.owner.call(
            lambda writer: load_row(
                writer, DispatchRow, (key_text(current.record.key),), current.clock
            )
        )
        assert row is not None
        assert row.state == "CREATED"
        assert row.sent_utc_ns is None


@pytest.mark.parametrize("fault", ["boot", "horizon", "signing", "acceptance", "cutoff"])
def test_old_boot_and_expired_horizon_refuse_committed_sent_data(
    tmp_path: Path, fault: str
) -> None:
    with context_rig(tmp_path) as current:
        current.journal.reserve(current.record)
        current.journal.mark_sent(current.record.key)
        if fault == "boot":
            source = StoreDispatchContexts(current.journal, boot_id="next-boot", bounds=BOUNDS)
        elif fault == "horizon":
            current.clock.advance_ns(current.record.horizon_local_ns)
            source = current.source
        elif fault == "signing":
            # Signed now, it could still be accepted after the stored horizon.
            window = current.record.recv_window_ms * 1_000_000
            current.clock.advance_ns(current.record.horizon_local_ns - window)
            source = current.source
        elif fault == "acceptance":
            # The dispatcher's own last signing time: horizon - recvWindow - clock
            # uncertainty - acceptance margin.
            _, latest_sign = send_window(current.record, BOUNDS)
            current.clock.advance_ns(latest_sign)
            source = current.source
        else:
            # The context already ends at the send cutoff (last signing time minus the gate
            # timeout): a frame written after it could be signed after the covered time.
            cutoff, _ = send_window(current.record, BOUNDS)
            current.clock.advance_ns(cutoff)
            source = current.source
        with pytest.raises(DispatchContextError, match="DISPATCH_CONTEXT_STALE_TX2"):
            asyncio.run(source.context(current.record.key, deadline_ns=10_000_000_000))


def test_context_is_served_up_to_one_nanosecond_before_the_send_cutoff(tmp_path: Path) -> None:
    with context_rig(tmp_path) as current:
        current.journal.reserve(current.record)
        current.journal.mark_sent(current.record.key)
        cutoff, _ = send_window(current.record, BOUNDS)
        current.clock.advance_ns(cutoff - 1)
        served = asyncio.run(
            current.source.context(current.record.key, deadline_ns=cutoff + 1_000_000_000)
        )
        assert served is not None
        assert served.send_by_ns == cutoff


@pytest.mark.parametrize("deadline", [True, 0, -1])
def test_non_native_or_expired_caller_deadline_refuses_before_store_work(
    tmp_path: Path, deadline: int
) -> None:
    with (
        context_rig(tmp_path) as current,
        pytest.raises(DispatchContextError, match="DISPATCH_CONTEXT_DEADLINE_REFUSED"),
    ):
        asyncio.run(current.source.context(current.record.key, deadline_ns=deadline))


def test_gate_hash_must_match_actual_stored_wire_not_only_its_own_column(tmp_path: Path) -> None:
    with context_rig(tmp_path, wrong_gate_hash=True) as current:
        current.journal.reserve(current.record)
        current.journal.mark_sent(current.record.key)
        with pytest.raises(DispatchContextError, match="DISPATCH_CONTEXT_REQUEST_CHANGED"):
            context(current)


def test_unbacked_materialized_row_change_is_rejected_by_actual_audit(tmp_path: Path) -> None:
    with context_rig(tmp_path) as current:
        current.journal.reserve(current.record)
        current.journal.mark_sent(current.record.key)

        def tamper(writer: WriterConnection) -> None:
            with writer.transaction():
                # Model raw-file tampering below the SQL progression guard (0004), so
                # this downstream audit-binding layer is still exercised on its own.
                writer.execute("DROP TRIGGER dispatch_progression_guard")
                writer.execute(
                    "UPDATE dispatch SET symbol=? WHERE dk=?",
                    ("ETHUSDT", key_text(current.record.key)),
                )

        current.journal.owner.call(tamper)
        with pytest.raises(AuditIntegrityError, match="MATERIALIZED_EFFECT_CHANGED"):
            context(current)


def test_even_audited_row_cannot_rebind_original_dispatch_record(tmp_path: Path) -> None:
    with context_rig(tmp_path) as current:
        current.journal.reserve(current.record)
        current.journal.mark_sent(current.record.key)

        def change(writer: WriterConnection) -> None:
            with writer.transaction():
                old = load_row(writer, DispatchRow, (key_text(current.record.key),), current.clock)
                assert old is not None
                changed = DispatchRow.model_validate(
                    {**vars(old), "symbol": "ETHUSDT"}, strict=True
                )
                head = AuditLog(writer, current.clock).append_pending(
                    "SYNTHETIC_CONTEXT_BINDING_CHANGE",
                    {
                        "table": "dispatch",
                        "effect_hash": effect_hash(changed),
                        "after": plain_object(changed),
                    },
                    AuditContext("SYSTEM", "synthetic.dispatch.test", old.book),
                )
                # Below the SQL progression guard (0004): the record binding check stands alone.
                writer.execute("DROP TRIGGER dispatch_progression_guard")
                writer.execute(
                    "UPDATE dispatch SET symbol=?,audit_seq=? WHERE dk=?",
                    (changed.symbol, head.sequence, changed.dk),
                )

        current.journal.owner.call(change)
        with pytest.raises(DispatchContextError, match="DISPATCH_CONTEXT_BINDING_CHANGED"):
            context(current)


def test_committed_data_survives_reopen_but_a_new_boot_cannot_reuse_old_tx2(tmp_path: Path) -> None:
    with context_rig(tmp_path) as current:
        current.journal.reserve(current.record)
        current.journal.mark_sent(current.record.key)
        current.runtime.close()
        later = ExecutionStoreRuntime(current.clock, journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
        try:
            later.open_writer(
                core_database_settings(tmp_path, busy_timeout_ms=500), wait_for_dead_holder=True
            )
            source = StoreDispatchContexts(
                later.journal, boot_id="new-native-owner-boot", bounds=BOUNDS
            )
            with pytest.raises(DispatchContextError, match="DISPATCH_CONTEXT_STALE_TX2"):
                asyncio.run(source.context(current.record.key, deadline_ns=1_000_000_000))
            row = later.journal.owner.call(
                lambda writer: load_row(
                    writer, DispatchRow, (key_text(current.record.key),), current.clock
                )
            )
            assert row is not None
            assert row.state == "SENT"
            assert row.tx2_boot_id == current.record.tx2_boot_id
        finally:
            later.close()


def test_closed_actual_writer_never_yields_cached_context(tmp_path: Path) -> None:
    with context_rig(tmp_path) as current:
        current.journal.reserve(current.record)
        current.journal.mark_sent(current.record.key)
        assert context(current) is not None
        current.runtime.close()
        with pytest.raises(WriterClosedError, match="WRITER_CLOSED"):
            context(current)


def test_deadline_expiring_in_actual_writer_queue_refuses_without_context(tmp_path: Path) -> None:
    with context_rig(tmp_path) as current:
        current.journal.reserve(current.record)
        current.journal.mark_sent(current.record.key)
        entered, release = Event(), Event()

        def occupy(_writer: WriterConnection) -> None:
            entered.set()
            assert release.wait(timeout=2)

        async def exercise() -> None:
            blocked = asyncio.create_task(current.journal.owner.run(occupy))
            try:
                assert await asyncio.to_thread(entered.wait, 2)
                pending = asyncio.create_task(
                    current.source.context(current.record.key, deadline_ns=1_000_000_000)
                )
                # Let the caller capture its deadline while the real writer is occupied.
                await asyncio.sleep(0)
                current.clock.advance_ns(1_000_000_000)
                release.set()
                with pytest.raises(DispatchContextError, match="DISPATCH_CONTEXT_DEADLINE_REFUSED"):
                    await pending
            finally:
                release.set()
                await blocked

        asyncio.run(exercise())


@pytest.mark.parametrize("closed", ["NOT_SENT", "OUTCOME"])
def test_closed_dispatch_row_is_never_handed_to_the_face(tmp_path: Path, closed: str) -> None:
    """A row closed by the OMS outcome (O2 NOT_SENT, or OUTCOME after a terminal answer) is
    no SENT context: the face can never compile or re-send it."""
    with context_rig(tmp_path) as current:
        current.journal.reserve(current.record)
        if closed == "OUTCOME":
            current.journal.mark_sent(current.record.key)

        def close(writer: WriterConnection) -> None:
            with writer.transaction():
                current.journal.close_pending(
                    writer,
                    current.record.key,
                    state=closed,
                    outcome_class="NOT_SENT" if closed == "NOT_SENT" else "REJECTED",
                    exchange_id=None,
                )

        current.journal.owner.call(close)
        assert context(current) is None


def test_stale_signing_window_refuses_before_the_stored_request_is_decoded(
    tmp_path: Path,
) -> None:
    """Past horizon - recvWindow the row is refused as stale first; its request is never
    decoded or compared (mutation M18)."""
    with context_rig(tmp_path, wrong_gate_hash=True) as current:
        current.journal.reserve(current.record)
        current.journal.mark_sent(current.record.key)
        window = current.record.recv_window_ms * 1_000_000
        current.clock.advance_ns(current.record.horizon_local_ns - window)
        with pytest.raises(DispatchContextError, match="DISPATCH_CONTEXT_STALE_TX2"):
            context(current, deadline_ns=current.record.horizon_local_ns)
