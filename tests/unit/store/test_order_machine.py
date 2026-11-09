"""Actual native Store/Risk/TX1/TX2/OMS; synthetic business/clock/exchange DATA.

No native SafeBox UID, live exchange, installed factory, or runtime acceptance
is asserted. No signing receipt is fabricated for these Store API controls.
"""

from __future__ import annotations

import asyncio
import gc
import weakref
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING, Literal, cast

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.execution.test_journal_model import make_key, make_record
from tests.unit.execution.test_native_oms_outcome import NativeFillRig, native_created_rig, partial
from tests.unit.execution.test_native_tx1 import dispatch_data, publication
from tests.unit.execution.test_oms import audit_head, outbox, stored_order
from tests.unit.execution.test_oms_fills import FillRig
from tests.unit.execution.test_order_table import native
from tests.unit.execution.test_reservations_handoff import (
    HandoffRig,
    HandoffSource,
    clock_config,
    live_world,
)
from trader.execution.oms import OMS
from trader.risk.prepared import EntryCommitted
from trader.store import core_database_settings
from trader.store.journal_db import DbJournal, key_text
from trader.store.repos import order_machine as module
from trader.store.repos.base import load_row, replace_pending
from trader.store.repos.models import DispatchRow, OrderMachineRow, OrderRow
from trader.store.repos.order_machine import OrderMachineError, OrderMachineRepository
from trader.store.repos.risk_publication import RiskPublicationRepository
from trader.store.runtime import ExecutionStoreRuntime
from trader.sys.power.boot import read_boot_id
from trader.sys.service.oms_publication import NativeOmsPublication
from trader_domain.clock import ManualClock, SystemClock
from trader_domain.exchange_models import OrderStatus
from trader_domain.exec_ids import DispatchPurpose
from trader_domain.exec_journal import DispatchRecord, JournalConflictError, SinkFailureError
from trader_domain.exec_machine import (
    EvidenceSource,
    LocalAction,
    LocalEvidence,
    OrderRecord,
    OrderState,
)
from trader_domain.guard_wire import GateOrigin
from trader_domain.risk_intent import RiskBook, parse_intent_json
from trader_domain.risk_reservations import ReservationPhase, empty_ledger

if TYPE_CHECKING:
    from collections.abc import Iterator
    from pathlib import Path

    from trader.store.audit_db import AuditContext
    from trader.store.connection import WriterConnection
    from trader.store.repos.models import Record
    from trader_domain.clock import Clock

from tests.unit.risk.test_engine_evaluate import RELEASE, World
from trader.risk.engine import RiskEngine
from trader.risk.memory_store import PreparedStateEvents, StateEventsCommitted
from trader.store.repos.native import intent_copy
from trader.sys.service.risk_wiring import DurableRiskPublication
from trader_domain.risk_records import canonical_json, plain_object
from trader_domain.risk_state import establish_restored, transition_records

SETTLE_NS = 1_000_000_000


@contextmanager
def native_machine_risk(
    tmp_path: Path,
    *,
    requested_leverage: Literal[1] | None = None,
    journal_timeout_ms: int = FUNCTIONAL_JOURNAL_WAIT_MS,
    fixture_clock: SystemClock | None = None,
    fixture_world: World | None = None,
) -> Iterator[HandoffRig]:
    if (fixture_clock is None) != (fixture_world is None):
        raise ValueError("the real-clock fixture supplies its paired fresh World")
    if fixture_clock is not None:
        assert type(fixture_clock) is SystemClock
    world = live_world() if fixture_world is None else fixture_world
    if requested_leverage is not None:
        if type(requested_leverage) is not int or requested_leverage != 1:
            raise ValueError("fixture request is exactly leverage one")
        original = world.intents[0]
        document = plain_object(intent_copy(original))
        document["leverage_request"] = requested_leverage
        world = replace(world, intents=(parse_intent_json(canonical_json(document)),))
    runtime = ExecutionStoreRuntime(
        ManualClock(world.inputs.now_utc_ns) if fixture_clock is None else fixture_clock,
        journal_timeout_ms=journal_timeout_ms,
    )
    try:
        runtime.open_writer(
            core_database_settings(tmp_path, busy_timeout_ms=500), wait_for_dead_holder=True
        )
        fixture_config = clock_config(world)
        if fixture_clock is not None:
            from tests.support.recon_real_clock import SystemClockTimeData  # noqa: PLC0415

            fixture_config = replace(fixture_config, time_source=SystemClockTimeData(fixture_clock))
        durable = DurableRiskPublication(
            runtime.journal.owner,
            states=(world.state,),
            ledgers=(empty_ledger(RiskBook.LIVE),),
            clock_config=replace(fixture_config, clock=runtime.clock),
        )
        repository = durable.repository
        before = repository.read(RiskBook.LIVE)
        assert before is not None
        # A declared clean fixture baseline through the original native transition.
        transition = establish_restored(
            world.state,
            ledger=world.state.ledger,
            day=world.state.day,
            now_ns=world.inputs.now_utc_ns,
            reconciled=True,
        )
        unit = PreparedStateEvents(
            before.stamp,
            (transition.state,),
            transition_records(
                transition, at_utc_ns=world.inputs.now_utc_ns, prev_hash=before.stamp.audit_head
            ),
        )
        result = repository.commit_state_events(unit)
        assert isinstance(result, StateEventsCommitted)
        asyncio.run(repository.clock_source().probe_once())
        engine = RiskEngine(repository, HandoffSource(world, repository), release_sha256=RELEASE)
        yield HandoffRig(runtime, durable, engine, world)
    finally:
        runtime.close()


@dataclass(frozen=True)
class MachineRig:
    risk: HandoffRig
    machine: OrderMachineRepository
    record: DispatchRecord
    initial: OrderRecord
    oms: OMS


def baseline(record: DispatchRecord) -> OrderRecord:
    assert record.client_id is not None
    assert record.quantity is not None
    return OrderRecord(
        scope=record.scope,
        key=record.instrument,
        family=record.family,
        client_id=record.client_id,
        quantity=record.quantity,
        settle_window_ns=SETTLE_NS,
        fills_cursor=None,
        pre_dispatch_position=None,
        state=OrderState.CREATED,
    )


@contextmanager
def machine_rig(tmp_path: Path) -> Iterator[MachineRig]:
    with native_machine_risk(tmp_path, requested_leverage=1) as risk:
        journal = risk.runtime.journal
        actual_boot = read_boot_id()
        machine = OrderMachineRepository(
            journal.owner,
            boot_id=actual_boot,
            timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
            settle_window_ns=SETTLE_NS,
        )
        # Explicit original-engine test DATA bounds, not a registered timing producer.
        machine.bind_bounds(500_000_000, 1_000_000_000, 6_000_000_000)
        risk.durable._store.bind_order_machine(machine)
        journal.bind_order_machine(machine)
        entry = publication(risk)

        async def commit() -> tuple[DispatchRecord, OrderRecord]:
            async with risk.engine.prepare_entry(risk.world.intents[0]) as prepared:
                record = replace(dispatch_data(prepared), tx2_boot_id=actual_boot)
                seed = baseline(record)
                result = entry.commit(prepared, record, seed)
                assert isinstance(result, EntryCommitted)
                assert result.dispatch == record
                return record, seed

        record, seed = asyncio.run(commit())
        oms = OMS(journal)
        oms.bind_order_machine(machine)
        yield MachineRig(risk, machine, record, seed, oms)


def machine_row(current: MachineRig) -> OrderMachineRow:
    row = current.risk.runtime.core_writer.call(
        lambda writer: load_row(
            writer, OrderMachineRow, (key_text(current.record.key),), current.risk.runtime.clock
        )
    )
    assert row is not None
    return row


def db_state(current: MachineRig) -> tuple[object, ...]:
    def read(writer: WriterConnection) -> tuple[object, ...]:
        clock = current.risk.runtime.clock
        return (
            load_row(writer, DispatchRow, (key_text(current.record.key),), clock),
            load_row(writer, OrderRow, (current.initial.client_id,), clock),
            load_row(writer, OrderMachineRow, (key_text(current.record.key),), clock),
            writer.query("SELECT seq FROM audit_log"),
            writer.query("SELECT seq FROM event_outbox"),
            writer.query("SELECT seq FROM risk_publication"),
        )

    return current.risk.runtime.core_writer.call(read)


def test_native_tx1_owns_complete_created_snapshot_and_detaches_nested_return(
    tmp_path: Path,
) -> None:
    with machine_rig(tmp_path) as current:
        row = machine_row(current)
        first = current.machine.read(current.record.key)
        assert first == current.initial
        assert (row.stage, row.revision, row.boot_id) == ("CREATED", 1, current.record.tx2_boot_id)
        assert row.current_json == row.baseline_json
        assert row.financial_head == row.baseline_financial_head
        assert row.claim_mono_ns is None
        assert row.claim_utc_ns is None
        assert row.signed_ts_ms is None
        assert row.horizon_mono_ns is None
        assert first.fills_cursor is None
        assert first.pre_dispatch_position is None
        original_symbol = first.key.symbol
        object.__setattr__(first.key, "symbol", "CALLER-MUTATED-DATA")
        second = current.machine.read(current.record.key)
        assert second == current.initial
        assert second.key.symbol == original_symbol
        assert second.key is not first.key
        assert machine_row(current) == row


def test_original_native_claim_is_one_atomic_winner_and_direct_mark_sent_cannot_bypass(
    tmp_path: Path,
) -> None:
    with machine_rig(tmp_path) as current:
        journal = current.risk.runtime.journal
        before = db_state(current)
        with pytest.raises(JournalConflictError, match="DB_NATIVE_MACHINE_CLAIM_REQUIRED"):
            journal.mark_sent(current.record.key)
        assert db_state(current) == before
        with ThreadPoolExecutor(max_workers=8) as pool:
            claimed = list(pool.map(journal.claim_sent, [current.record] * 20))
        assert sum(claimed) == 1
        row = machine_row(current)
        sent = current.machine.read(current.record.key)
        clock = cast("ManualClock", current.risk.runtime.clock)
        assert (row.stage, row.revision) == ("CLAIMED", 2)
        assert sent.state is OrderState.SENT
        assert sent.sent_mono_ns == clock.monotonic_ns()
        assert sent.sent_exchange_ms is None
        assert sent.acceptance_horizon_mono_ns == current.record.horizon_local_ns
        after = db_state(current)
        assert journal.claim_sent(current.record) is False
        assert db_state(current) == after


def test_failure_after_actual_machine_update_rolls_back_original_tx2_and_all_audits(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with machine_rig(tmp_path) as current:
        before = db_state(current)
        original = replace_pending
        observed = []

        def fail_after_real_update(
            writer: WriterConnection,
            record: Record,
            previous: Record,
            clock: Clock,
            context: AuditContext,
            action: str,
        ) -> int:
            result = original(writer, record, previous, clock, context, action)
            observed.append(result)
            raise OSError("DATA_AFTER_NATIVE_MACHINE_UPDATE")

        with monkeypatch.context() as fault:
            fault.setattr(module, "replace_pending", fail_after_real_update)
            with pytest.raises(SinkFailureError, match="DB_WRITE_FAILED"):
                current.risk.runtime.journal.claim_sent(current.record)
        assert len(observed) == 1
        assert db_state(current) == before
        assert current.machine.read(current.record.key) == current.initial
        assert current.risk.runtime.journal.claim_sent(current.record) is True


def test_real_ack_and_financial_fill_preserve_full_machine_state_and_duplicate_identity(
    tmp_path: Path,
) -> None:
    with machine_rig(tmp_path) as current:
        journal = current.risk.runtime.journal
        assert journal.claim_sent(current.record)
        sent = current.machine.read(current.record.key)
        accepted = current.oms.acknowledge(
            current.record.key,
            sent,
            native(sent, OrderStatus.NEW, source=EvidenceSource.QUERY, exchange_ms=1000),
        )
        assert accepted.order.state is OrderState.ACKED
        assert current.machine.read(current.record.key) == accepted.order
        retained = current.risk.durable.repository.read(RiskBook.LIVE)
        assert retained is not None
        fill = FillRig(
            current.risk.runtime,
            journal,
            current.oms,
            current.record,
            accepted.order,
            retained.ledger,
        )
        publisher = NativeOmsPublication(current.oms, current.risk.durable)
        rig = NativeFillRig(current.risk, fill, publisher)
        evidence = partial(rig)
        result = publisher.fill(current.record.key, accepted.order, evidence)
        assert result.order.state is OrderState.PARTIALLY_FILLED
        assert current.machine.read(current.record.key) == result.order
        row = machine_row(current)
        after = stored_order(fill), audit_head(fill), outbox(fill), db_state(current)
        assert publisher.fill(current.record.key, result.order, evidence).duplicate
        assert machine_row(current) == row
        assert (stored_order(fill), audit_head(fill), outbox(fill), db_state(current)) == after


def test_native_o2_snapshot_and_reservation_release_share_original_financial_transaction(
    tmp_path: Path,
) -> None:
    with machine_rig(tmp_path) as current:
        publisher = NativeOmsPublication(current.oms, current.risk.durable)
        evidence = LocalEvidence(LocalAction.NOT_SENT, 0)
        result = publisher.outcome(current.record.key, current.initial, evidence)
        assert result.order.state is OrderState.REJECTED
        assert current.machine.read(current.record.key) == result.order
        assert result.ledger.items[0].phase is ReservationPhase.RELEASED
        assert result.ledger.items[0].retained_units == 0
        row = machine_row(current)
        assert row.stage == "SETTLED"
        assert row.claim_mono_ns is None
        assert row.signed_ts_ms is None
        assert row.financial_head != row.baseline_financial_head
        before = db_state(current)
        assert publisher.outcome(current.record.key, current.initial, evidence).duplicate
        assert db_state(current) == before


@pytest.mark.parametrize("claimed", [False, True])
def test_foreign_boot_default_reader_holds_created_and_claimed_without_reinterpretation(
    tmp_path: Path, *, claimed: bool
) -> None:
    with machine_rig(tmp_path) as current:
        if claimed:
            assert current.risk.runtime.journal.claim_sent(current.record)
        original = machine_row(current)
        current.risk.runtime.close()
        later = ExecutionStoreRuntime(
            ManualClock(current.risk.world.inputs.now_utc_ns),
            journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
        )
        try:
            later.open_writer(
                core_database_settings(tmp_path, busy_timeout_ms=500), wait_for_dead_holder=True
            )
            foreign = OrderMachineRepository(
                later.core_writer,
                boot_id="different-kernel-DATA",
                timeout_ms=500,
                settle_window_ns=SETTLE_NS,
            )
            source = RiskPublicationRepository(later.core_writer)
            source.bind_order_machine(foreign)
            with pytest.raises(OrderMachineError, match="ORDER_MACHINE_FOREIGN_BOOT_HELD"):
                foreign.read(current.record.key)
            row = later.core_writer.call(
                lambda writer: load_row(
                    writer, OrderMachineRow, (key_text(current.record.key),), later.clock
                )
            )
            assert row == original
        finally:
            later.close()


def test_second_actual_journal_and_oms_inherit_binding_instead_of_bypassing_snapshot(
    tmp_path: Path,
) -> None:
    with machine_rig(tmp_path) as current:
        journal = DbJournal(current.risk.runtime.core_writer, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
        oms = OMS(journal)
        assert journal.claim_sent(current.record)
        sent = current.machine.read(current.record.key)
        evidence = native(sent, OrderStatus.NEW, source=EvidenceSource.QUERY, exchange_ms=1000)
        accepted = oms.acknowledge(current.record.key, sent, evidence)
        assert current.machine.read(current.record.key) == accepted.order
        assert machine_row(current).stage == "SETTLED"
        before = db_state(current)
        assert oms.acknowledge(current.record.key, sent, evidence).duplicate
        assert db_state(current) == before


def test_bound_writer_does_not_backfill_or_fall_back_for_a_real_legacy_tx1_without_snapshot(
    tmp_path: Path,
) -> None:
    with native_created_rig(tmp_path) as current:
        journal = current.risk.runtime.journal
        machine = OrderMachineRepository(
            journal.owner,
            boot_id=current.fill.dispatch.tx2_boot_id,
            timeout_ms=500,
            settle_window_ns=SETTLE_NS,
        )
        current.risk.durable._store.bind_order_machine(machine)
        journal.bind_order_machine(machine)
        before = stored_order(current.fill), audit_head(current.fill), outbox(current.fill)
        with pytest.raises(OrderMachineError, match="ORDER_MACHINE_PRIMARY_SNAPSHOT_MISSING"):
            journal.claim_sent(current.fill.dispatch)
        assert (
            stored_order(current.fill),
            audit_head(current.fill),
            outbox(current.fill),
        ) == before
        assert journal.dispatch_state(current.fill.dispatch.key) == "CREATED"
        assert journal.owner.call(lambda writer: writer.query("SELECT dk FROM order_machine")) == []


def test_lost_native_owner_keeps_writer_tombstone_and_does_not_gate_system_metadata(
    tmp_path: Path,
) -> None:
    with native_created_rig(tmp_path) as current:
        writer = current.risk.runtime.core_writer

        def bind_ephemeral_owner() -> weakref.ReferenceType[OrderMachineRepository]:
            machine = OrderMachineRepository(
                writer,
                boot_id=current.fill.dispatch.tx2_boot_id,
                timeout_ms=500,
                settle_window_ns=SETTLE_NS,
            )
            source = RiskPublicationRepository(writer)
            source.bind_order_machine(machine)
            return weakref.ref(machine)

        reference = bind_ephemeral_owner()
        gc.collect()
        assert reference() is None
        journal = DbJournal(writer, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
        with pytest.raises(OrderMachineError, match="ORDER_MACHINE_NATIVE_OWNER_RETIRED"):
            journal.claim_sent(current.fill.dispatch)
        assert journal.dispatch_state(current.fill.dispatch.key) == "CREATED"
        key = replace(make_key(1), purpose=DispatchPurpose.EMERGENCY)
        system = make_record(
            1, key=key, reduce_only=True, safety_exit=True, origin=GateOrigin.SYSTEM
        )
        journal.reserve(system)
        assert journal.claim_sent(system) is True
        assert journal.dispatch_state(key) == "SENT"
        # This is Store metadata only: no gate, exchange, or risk-reduction
        # factory/permission is fabricated by the synthetic SYSTEM record.


def test_native_postcommit_observer_refuses_the_actual_open_sqlite_transaction(
    tmp_path: Path,
) -> None:
    with machine_rig(tmp_path) as current:
        before = db_state(current)

        def observe_inside_actual_transaction(writer: WriterConnection) -> None:
            with (
                writer.transaction(),
                pytest.raises(
                    OrderMachineError, match="ORDER_MACHINE_POSTCOMMIT_OBSERVATION_REQUIRED"
                ),
            ):
                current.machine.before_primary_pending(writer, current.record.key)

        current.risk.runtime.core_writer.call(observe_inside_actual_transaction)
        assert db_state(current) == before
        assert current.machine._gate_slot.empty()
        assert current.machine._sign is None
        assert not current.risk.runtime.journal.handed(current.record.key)


def _predispatch_context_codec_data() -> tuple[DispatchRecord, dict[str, object]]:
    """Public closed DATA only; hashes/boot labels are not native read custody."""
    from tests.unit.execution.test_venue_models import position  # noqa: PLC0415

    record = make_record()
    original = position()
    assert (original.scope, original.key, original.family) == (
        record.scope,
        record.instrument,
        record.family,
    )
    value: dict[str, object] = {
        "format": "trader.native-dispatch-read-context.v1",
        "dispatch_key": key_text(record.key),
        "request_sha256": record.request_hash,
        "boot_id": record.tx2_boot_id,
        "position_json": module._model_origin_json(original),
        "fills_cursor": "1700000000000",
        "fills_until_ms": 1700000000010,
        "pre_fill_ids": ["fixture-trade-1", "fixture-trade-2"],
        "position_received_mono_ns": 10,
        "fills_received_mono_ns": 20,
        "position_result_sha256": "a" * 64,
        "fills_result_sha256": "b" * 64,
    }
    return record, value


def test_closed_predispatch_context_codec_retains_exact_original_position_and_cursor_data() -> None:
    record, value = _predispatch_context_codec_data()
    raw = canonical_json(value)
    actual, cursor = module._validated_dispatch_read_context(raw, record)
    assert module._model_origin_json(actual) == value["position_json"]
    assert cursor == value["fills_cursor"]
    assert canonical_json(value) == raw
    assert set(value) == {
        "format",
        "dispatch_key",
        "request_sha256",
        "boot_id",
        "position_json",
        "fills_cursor",
        "fills_until_ms",
        "pre_fill_ids",
        "position_received_mono_ns",
        "fills_received_mono_ns",
        "position_result_sha256",
        "fills_result_sha256",
    }


@pytest.mark.parametrize(
    ("field", "replacement"),
    [
        ("format", "trader.native-dispatch-read-context.v2"),
        ("dispatch_key", "foreign"),
        ("request_sha256", "c" * 64),
        ("boot_id", "foreign-boot"),
        ("fills_cursor", "01700000000000"),
        ("fills_cursor", True),
        ("fills_until_ms", True),
        ("fills_until_ms", 1),
        ("position_received_mono_ns", True),
        ("fills_received_mono_ns", 9),
        ("pre_fill_ids", ["fixture-trade-1", "fixture-trade-1"]),
        ("pre_fill_ids", ["fixture-trade-2", "fixture-trade-1"]),
        ("position_result_sha256", "A" * 64),
        ("fills_result_sha256", None),
    ],
)
def test_closed_predispatch_context_codec_refuses_foreign_or_noncanonical_field(
    field: str,
    replacement: object,
) -> None:
    record, value = _predispatch_context_codec_data()
    # Qualify the currently valid baseline before changing exactly one field.
    module._validated_dispatch_read_context(canonical_json(value), record)
    value[field] = replacement
    with pytest.raises(OrderMachineError, match="READ_CONTEXT"):
        module._validated_dispatch_read_context(canonical_json(value), record)


@pytest.mark.parametrize("change", ["extra", "missing", "noncanonical", "foreign-position"])
def test_closed_predispatch_context_refuses_shape_or_position_binding(change: str) -> None:
    from trader_domain.canonical_json import loads_strict  # noqa: PLC0415

    record, value = _predispatch_context_codec_data()
    module._validated_dispatch_read_context(canonical_json(value), record)
    if change == "extra":
        value["ready"] = True
    elif change == "missing":
        del value["fills_result_sha256"]
    elif change == "foreign-position":
        assert type(value["position_json"]) is str
        position = loads_strict(value["position_json"].encode("ascii"))
        assert isinstance(position, dict)
        scope = position["scope"]
        assert isinstance(scope, dict)
        scope["book"] = "PAPER"
        value["position_json"] = canonical_json(position)
    raw = canonical_json(value)
    if change == "noncanonical":
        raw += " "
    with pytest.raises(OrderMachineError, match="READ_CONTEXT"):
        module._validated_dispatch_read_context(raw, record)
