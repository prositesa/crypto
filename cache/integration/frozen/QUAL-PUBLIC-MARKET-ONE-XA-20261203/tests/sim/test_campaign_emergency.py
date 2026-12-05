"""E19 EX-T01/03/04 money faults on the existing E12/E13 SIM rigs.

E5 physical sinks, SQL replay, ExecEngine, ProtectionDesk, Guard and Recon run.
Risk approvals are the existing SIM DATA fixture. This is no default bootstrap,
LIVE authority, native startup, hardware power-cut or syscall-durability claim.
The EX-T03 death is the established SimulatedCrash model; real CP-4s is separate.
"""

from __future__ import annotations

import asyncio
import json
import sqlite3
import threading
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from fractions import Fraction
from typing import TYPE_CHECKING, cast

import pytest

from tests.sim.emergency_campaign_support import (
    blocked_database,
    emergency_case,
    failed_emergency_file,
)
from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.execution.e11_support import SimulatedCrash
from tests.unit.execution.e12_support import TRADE_ID, filled_rig
from tests.unit.execution.test_engine import (
    DEADLINE,
    START_MONO,
    AnsweringWrites,
    Orders,
    native_engine,
)
from tests.unit.execution.test_reservations_handoff import handoff_rig
from tests.unit.recon.e13_support import Bindings, recon_rig
from trader.adapters.sim.exchange import SimExchange
from trader.adapters.sim.scripts import FaultKind
from trader.execution.engine import ExecStatus
from trader.execution.protection import CloseRole, ProtectionStatus
from trader.recon.repairs import RepairExecutor
from trader.store.connection import WriterConnection
from trader.store.journal_db import DbJournal, key_text
from trader.store.repos.base import load_row
from trader.store.repos.models import DispatchRow, OrderRow
from trader_domain.exec_ids import DispatchPurpose, Ownership, classify_client_id
from trader_domain.exec_journal import SinkFailureError, ej_replay
from trader_domain.exec_machine import OrderState
from trader_domain.guard_wire import WriteRequest, decode
from trader_domain.outcomes import OutcomeClass
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_reservations import ReservationPhase
from trader_domain.venue_models import VenueScope
from trader_domain.venues import venue_of

if TYPE_CHECKING:
    from concurrent.futures import Future
    from pathlib import Path

    from trader.store.connection import Params, WriteResult
    from trader_domain.clock import ManualClock
    from trader_domain.exec_ids import DispatchKey
    from trader_domain.exec_journal import DispatchRecord
    from trader_domain.venue_models import OrderRequest, VenueOrder, VenueResult
    from trader_domain.venue_ports import DispatchToken


def _close_count(venue: SimExchange) -> int:
    return sum(
        call.operation == "submit_order"
        and call.client_id is not None
        and call.client_id.startswith("emg")
        for call in venue.log
    )


@pytest.mark.parametrize("stop_works", [True, False], ids=["replace-stop", "deadline-close"])
def test_ex_t01_locked_core_keeps_original_deadline_and_replays_one_safety_write(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, stop_works: bool
) -> None:
    rig = filled_rig()
    with emergency_case(tmp_path, rig) as case:
        assert asyncio.run(case.protect()).status is ProtectionStatus.VERIFIED
        cover = rig.desk.cover(TRADE_ID)
        assert cover.algo is not None
        original_deadline = cover.trade.protection_deadline_mono_ns
        original_position = rig.position().signed_quantity
        core = rig.venue.cores[rig.binding.trade.key]
        assert cover.algo.algo_id is not None
        core.cancel_conditional(cover.algo.algo_id)
        if not stop_works:
            rig.faults(*((FaultKind.GATE_DOWN, "submit_algo"),) * 20)
        before = len(rig.venue.log)
        with blocked_database(case, monkeypatch) as refused:
            status = asyncio.run(case.protect()).status
            assert refused
            assert "DB_DEGRADED" in case.events
            assert "AUDIT_EXIT_VIA_JOURNAL" in case.events
            assert rig.desk.cover(TRADE_ID).trade.protection_deadline_mono_ns == original_deadline
            if stop_works:
                assert status is ProtectionStatus.VERIFIED
                assert rig.clock.monotonic_ns() <= original_deadline
                assert rig.position().signed_quantity == original_position
                assert _close_count(rig.venue) == 0
            else:
                assert status is ProtectionStatus.MISSING
                rig.advance_ms(rig.keys.verify_deadline_ms)
                assert asyncio.run(case.protect()).status is ProtectionStatus.FLAT
                assert rig.position().signed_quantity == 0
                assert _close_count(rig.venue) == 1
            primary = next(iter(rig.sink.journal.records.values()))
            assert primary.key.purpose is DispatchPurpose.PRIMARY
            with pytest.raises(SinkFailureError):
                case.chain.reserve(primary)
            assert (
                len(
                    [
                        call
                        for call in rig.venue.log
                        if call.operation == "submit_order" and call.client_id == primary.client_id
                    ]
                )
                == 1
            )
        replay = ej_replay(case.emergency.read_bytes())
        assert replay.dispatches
        assert not replay.halted
        assert all(
            row.marked_sent and row.record is not None and row.record.journal_source == "EMERGENCY"
            for row in replay.dispatches
        )
        for row in replay.dispatches:
            assert row.record is not None
            assert row.record.safety_exit
            wire = decode(WriteRequest, row.record.canonical_request)
            if row.key.purpose is DispatchPurpose.EMERGENCY:
                assert row.record.reduce_only
                assert wire.params["reduceOnly"] == "true"
        requests = tuple(rig.venue.log[before:])
        case.merge()
        assert tuple(rig.venue.log[before:]) == requests


def test_ex_t03_both_sinks_fail_close_is_adopted_by_prefix_without_another_close(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    recon = recon_rig(protect=False)
    rig = recon.rig
    with emergency_case(tmp_path, rig) as case:
        rig.faults(*((FaultKind.GATE_DOWN, "submit_algo"),) * 20)
        native = SimExchange.submit_order
        closed: list[str] = []

        async def sent_then_dead(
            venue: SimExchange,
            token: DispatchToken,
            request: OrderRequest,
            *,
            deadline_ns: int,
        ) -> VenueResult[VenueOrder]:
            result = await native(venue, token, request, deadline_ns=deadline_ns)
            if request.dispatch_key.purpose is DispatchPurpose.EMERGENCY:
                assert "VOLATILE_SAFETY_EXIT" in case.events
                assert result.outcome.data_trustworthy
                assert request.client_id is not None
                closed.append(request.client_id)
                raise SimulatedCrash("EX-T03 after actual close send")
            return result

        with blocked_database(case, monkeypatch), failed_emergency_file(case, monkeypatch):
            assert asyncio.run(case.protect()).status is ProtectionStatus.MISSING
            primary = next(iter(rig.sink.journal.records.values()))
            with pytest.raises(SinkFailureError):
                case.chain.reserve(primary)
            assert all(
                key.purpose is not DispatchPurpose.PRIMARY for key in case.volatile.load_keys()
            )
            rig.advance_ms(rig.keys.verify_deadline_ms)
            with monkeypatch.context() as death:
                death.setattr(SimExchange, "submit_order", sent_then_dead)
                with pytest.raises(SimulatedCrash, match="EX-T03"):
                    asyncio.run(case.protect())
        assert len(closed) == 1
        (client_id,) = closed
        assert classify_client_id(client_id) is Ownership.OWN
        assert _close_count(rig.venue) == 1
        assert rig.position().signed_quantity == 0
        assert tuple(case.volatile.load_keys())
        assert case.database.load_keys() == ()
        assert ej_replay(case.emergency.read_bytes()).dispatches == ()
        # Lose every volatile row: no donor from the dead process may supply the close.
        case.reopen()
        assert tuple(case.volatile.load_keys()) == ()
        assert not any(
            record.client_id == client_id
            for key in case.rows.load_keys()
            if (record := case.rows.record(key)) is not None
        )
        executor = RepairExecutor(
            clock=rig.clock,
            writer=rig.engine,
            desk=rig.desk,
            bindings=Bindings(rig),
            handoff_ms=rig.keys.handoff_ms,
        )
        recon.executor = executor
        recon.recon._repairs = executor
        first = recon.full(boot=True)
        assert first.closures == ((TRADE_ID, "OWN_CLOSE:emg"),), first
        assert "BELIEF_CORRECTED" in first.changes
        assert any(
            fill.client_id == client_id
            for packet in first.read.segments
            if packet.fills is not None and packet.fills.result.snapshot is not None
            for fill in packet.fills.result.snapshot
        )
        recon.advance_s(1)
        recon.full()
        assert _close_count(rig.venue) == 1
        assert rig.position().signed_quantity == 0


def test_ex_t04_failed_safety_tx2_replays_created_database_and_sent_emergency_once(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    rig = filled_rig()
    with emergency_case(tmp_path, rig) as case:
        with blocked_database(case, monkeypatch, mode="tx2") as refused:
            assert asyncio.run(case.protect()).status is ProtectionStatus.VERIFIED
            assert refused
        replay = ej_replay(case.emergency.read_bytes())
        (entry,) = replay.dispatches
        assert entry.record is not None
        assert entry.key.purpose is DispatchPurpose.PROTECT_STOP
        assert entry.marked_sent
        assert case.database.dispatch_state(entry.key) == "CREATED"
        assert case.database.record(entry.key) == replace(entry.record, journal_source="DB")
        writes = tuple(rig.venue.log)
        case.merge()
        assert case.database.dispatch_state(entry.key) == "SENT"
        assert tuple(rig.venue.log) == writes


def test_ex_t04_late_tx1_merges_after_one_stop_and_next_safety_skips_the_database_wait(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    rig = filled_rig()
    # This case's subject IS the bounded wait; it uses the established deterministic
    # 20 ms queue block, never a short timeout for an ordinary functional FULL.
    with emergency_case(tmp_path, rig, db_timeout_ms=20) as case:
        release = threading.Event()
        started = threading.Event()
        reserve = case.database.reserve
        calls: list[DispatchRecord] = []

        def block(_writer: WriterConnection) -> None:
            started.set()
            if not release.wait(5):
                raise AssertionError("E19 bounded late-commit fixture was not released")

        with ThreadPoolExecutor(max_workers=1) as executor:
            blocker: Future[None] | None = None

            def late(record: DispatchRecord) -> None:
                nonlocal blocker
                calls.append(record)
                assert blocker is None
                blocker = executor.submit(case.owner.call, block)
                assert started.wait(5)
                reserve(record)

            try:
                with monkeypatch.context() as patch:
                    patch.setattr(case.database, "reserve", late)
                    assert asyncio.run(case.protect()).status is ProtectionStatus.VERIFIED
                    assert len(calls) == 1
                    assert blocker is not None
                    assert not blocker.done()
                    assert len(rig.executed("submit_algo")) == 1
                    release.set()
                    blocker.result(timeout=5)
                    record = calls[0]
                    readable = DbJournal(case.owner, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
                    assert readable.record(record.key) == record
                    assert readable.dispatch_state(record.key) == "CREATED"
                    # DB is now healthy, but sticky degraded mode skips its wait.
                    assert asyncio.run(rig.desk.emergency(TRADE_ID, CloseRole.EMERGENCY)) is (
                        ProtectionStatus.FLAT
                    )
                    assert len(calls) == 1
                    assert _close_count(rig.venue) == 1
            finally:
                release.set()
                if blocker is not None:
                    blocker.result(timeout=5)
        writes = tuple(rig.venue.log)
        case.merge()
        assert tuple(rig.venue.log) == writes
        readable = DbJournal(case.owner, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
        assert readable.dispatch_state(calls[0].key) == "SENT"


@pytest.mark.parametrize("failure", ["before-tx2", "committed-sent", "state-unreadable"])
def test_ex_t04_failed_entry_tx2_closes_not_sent_without_releasing_an_unjoined_hold(  # noqa: PLR0915 -- Real FULL/no-byte and uncertain-claim money controls share one fixture.
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, failure: str
) -> None:
    """Actual risk TX1/DbJournal/OMS fixture; writes only the existing fake venue port.

    The LIVE enum is the established sealed-fixture book, never a key, account,
    LIVE authorization, real venue request or native startup grant.
    """
    with handoff_rig(tmp_path, requested_leverage=1) as risk:
        journal = risk.runtime.journal
        clock = cast("ManualClock", journal.clock)
        clock.advance_ns(START_MONO)
        clock.step_utc_ns(-START_MONO)
        intent = risk.world.intents[0]
        orders = Orders(journal, OrderState.CREATED)
        writes = AnsweringWrites(
            VenueScope(book=intent.book, venue_id=venue_of(intent.venue), segment=intent.venue),
            OutcomeClass.ACCEPTED,
        )
        engine, admission = native_engine(risk, writes, orders, intent)
        # runtime.journal creates a new DbJournal facade on every access.
        # Hook the actual facade native_engine captured, on the same Writer.
        captured = engine._journal
        assert isinstance(captured, DbJournal)
        assert captured.owner is journal.owner
        journal = captured
        native = WriterConnection.execute
        failed: list[str] = []

        def fault(writer: WriterConnection, sql: str, params: Params = ()) -> WriteResult:
            normalized = sql.lstrip().upper()
            if writer.settings.path == journal.owner.settings.path and (
                normalized.startswith("UPDATE") and "DISPATCH" in normalized and not failed
            ):
                failed.append(sql)
                error = sqlite3.OperationalError("E19 scripted entry TX2 locked before update")
                error.sqlite_errorcode = sqlite3.SQLITE_BUSY
                raise error
            return native(writer, sql, params)

        native_claim = journal.claim_sent
        native_state = journal.dispatch_state
        committed: list[DispatchRecord] = []
        refused_reads: list[object] = []

        def committed_then_error(record: DispatchRecord) -> bool:
            # An actual FULL SENT survives; lost return is never permission for O2.
            assert native_claim(record)
            committed.append(record)
            raise SinkFailureError("E19 actual TX2 committed but its caller lost the result")

        def unreadable_state(key: DispatchKey) -> str | None:
            if failed:
                refused_reads.append(key)
                raise SinkFailureError("E19 claim failed and the current state is unreadable")
            return native_state(key)

        with monkeypatch.context() as patch:
            if failure == "committed-sent":
                patch.setattr(journal, "claim_sent", committed_then_error)
            else:
                patch.setattr(WriterConnection, "execute", fault)
            if failure == "state-unreadable":
                patch.setattr(journal, "dispatch_state", unreadable_state)
            try:
                report = asyncio.run(engine.submit(intent, deadline_ns=DEADLINE))
            except SinkFailureError as error:
                rows = journal.owner.call(lambda writer: writer.query("SELECT state FROM dispatch"))
                error.add_note(
                    "EX_T04_ENTRY_TX2_OBSERVED "
                    + json.dumps(
                        {
                            "failed_update_count": len(failed),
                            "committed_dispatch_state": rows,
                            "venue_write_count": len(writes.calls),
                            "actual_tx1_count": len(admission.committed),
                        }
                    )
                )
                raise
        assert len(committed) == (1 if failure == "committed-sent" else 0)
        assert len(failed) == (0 if failure == "committed-sent" else 1)
        assert bool(refused_reads) is (failure == "state-unreadable")
        assert writes.calls == []
        expected = ExecStatus.NOT_SENT if failure == "before-tx2" else ExecStatus.UNKNOWN_OUTCOME
        assert report.status is expected
        (record,) = admission.committed
        assert record.client_id is not None
        dispatch = journal.owner.call(
            lambda writer: load_row(writer, DispatchRow, (key_text(record.key),), clock)
        )
        order = journal.owner.call(
            lambda writer: load_row(writer, OrderRow, (record.client_id,), clock)
        )
        assert dispatch is not None
        assert order is not None
        if failure == "before-tx2":
            assert dispatch.state == "NOT_SENT"
            # E2 represents the no-send order as REJECTED, not a made-up enum.
            assert order.state == "REJECTED"
        else:
            current = "SENT" if failure == "committed-sent" else "CREATED"
            assert dispatch.state == order.state == current
        financial = risk.durable.repository.read(RiskBook.LIVE)
        assert financial is not None
        (held,) = (
            item
            for item in financial.ledger.items
            if item.spec.original.intent_id == record.key.intent_id
        )
        if failure == "before-tx2":
            assert held.phase is ReservationPhase.RELEASED
            assert held.retained_units == 0
        else:
            assert held.phase is not ReservationPhase.RELEASED
            assert record.quantity is not None
            assert held.retained_units == Fraction(record.quantity)
