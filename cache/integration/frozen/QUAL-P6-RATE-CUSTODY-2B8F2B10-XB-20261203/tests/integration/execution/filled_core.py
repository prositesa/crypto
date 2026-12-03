"""Original RC CP4: actual parent fill committed FULL, before any protection.

No donor fill, protection image, SQL state write or successful Guard receipt is
manufactured. This is the filled persistence slice. The adopted E12 stop CP4/4s
and repair still require the real native channel and protection replay producer.
"""

import asyncio
import hashlib
import json
import os
import sys
import threading
import traceback
from pathlib import Path
from typing import TYPE_CHECKING, cast

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT / "src"), str(ROOT)]

from tests.integration.execution.child_core import (  # noqa: E402
    BODY_CAP,
    WATCHDOG_S,
    Hold,
    LoopbackGate,
    QueryAcknowledgedWrites,
    emit,
    open_risk,
)
from tests.unit.adapters.binance.test_recon_reads import LISTING  # noqa: E402
from tests.unit.adapters.binance.test_trade_face import PIN, RegistryData  # noqa: E402
from tests.unit.execution.e11_support import RowOrders, Vacant  # noqa: E402
from tests.unit.execution.test_engine import (  # noqa: E402
    BOUNDS,
    DEADLINE,
    TIMING,
    NativeAdmission,
    NativePlans,
    Uncertainty,
)
from tests.unit.execution.test_reservations_handoff import HandoffRig  # noqa: E402
from trader.adapters.base.face_context import RegistryBinding, RegistryInput  # noqa: E402
from trader.adapters.binance.budget import WeightBudget  # noqa: E402
from trader.adapters.binance.recon_reads import BinanceReconReads  # noqa: E402
from trader.adapters.binance.trade_endpoints import WRITE_TABLE, row_for  # noqa: E402
from trader.adapters.binance.user_stream import Attribution, decode_user_frame  # noqa: E402
from trader.execution.engine import ExecEngine, ExecStatus  # noqa: E402
from trader.execution.intake import IntentIntake, OccupiedInstruments  # noqa: E402
from trader.execution.oms import OMS, OrderOutcomeTransition, OrderTransition  # noqa: E402
from trader.execution.rate import RateGovernor, VenueRatePolicy  # noqa: E402
from trader.store.audit_db import AuditLog  # noqa: E402
from trader.store.connection import WriterConnection  # noqa: E402
from trader.store.repos.base import load_row  # noqa: E402
from trader.store.repos.models import OrderRow  # noqa: E402
from trader.sys.power.boot import read_boot_id  # noqa: E402
from trader.sys.service.exec_wiring import compose_trade_face  # noqa: E402
from trader.sys.service.oms_publication import NativeOmsPublication  # noqa: E402
from trader.sys.service.production_ports import StoreDispatchContexts  # noqa: E402
from trader_domain.clock import NS_PER_MS, NS_PER_S  # noqa: E402
from trader_domain.exec_ids import DispatchKey, DispatchPurpose  # noqa: E402
from trader_domain.exec_machine import (  # noqa: E402
    EffectKind,
    EvidenceSource,
    LocalEvidence,
    OrderEvidence,
    OrderRecord,
    OrderState,
)
from trader_domain.risk_intent import RiskBook  # noqa: E402
from trader_domain.user_events import OrderEvent  # noqa: E402
from trader_domain.venue_models import VenueScope  # noqa: E402
from trader_domain.venue_write_binding import WriteOperation  # noqa: E402
from trader_domain.venues import VenueId  # noqa: E402

if TYPE_CHECKING:
    from trader_domain.clock import ManualClock


def digest(value: object) -> str:
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()


class ObservedOms:
    """Observe the original native ACK once; every original return/error is retained."""

    def __init__(self, oms: OMS, publication: NativeOmsPublication) -> None:
        self.oms, self.publication = oms, publication
        self.latest: OrderRecord | None = None

    def acknowledge(
        self, key: DispatchKey, order: OrderRecord, evidence: OrderEvidence
    ) -> OrderTransition:
        result = self.oms.acknowledge(key, order, evidence)
        self.latest = result.order
        return result

    def outcome(
        self, key: DispatchKey, order: OrderRecord, evidence: OrderEvidence | LocalEvidence
    ) -> OrderOutcomeTransition:
        return self.publication.outcome(key, order, evidence)


def filled_engine(
    risk: HandoffRig, gate: LoopbackGate, *, boot_id: str | None = None
) -> tuple[ExecEngine, ObservedOms]:
    actual_boot = read_boot_id() if boot_id is None else boot_id
    journal = risk.runtime.journal
    clock = cast("ManualClock", journal.clock)
    intent = risk.world.intents[0]
    scope = VenueScope(book=intent.book, venue_id=VenueId.BINANCE, segment=intent.venue)
    row = row_for(intent.venue, WriteOperation.ORDER_NEW)
    face = compose_trade_face(
        scope,
        clock,
        gate=gate,
        registry=RegistryInput(RegistryData(RegistryBinding(row, PIN)), PIN),
        contexts=StoreDispatchContexts(journal, boot_id=actual_boot, bounds=BOUNDS),
        governor=RateGovernor(
            {VenueId.BINANCE: VenueRatePolicy(2400, 0.5, 1200, 0.5)}, clock, WeightBudget
        ),
    )
    oms = OMS(journal)
    observed = ObservedOms(oms, NativeOmsPublication(oms, risk.durable))

    async def after_ack(transition: OrderTransition, deadline_ns: int) -> None:
        try:
            await commit_actual_fill(risk, observed, transition, deadline_ns)
        except Exception:  # Observer errors precede actual write normalization.
            traceback.print_exc(file=sys.stderr)
            raise

    writes = QueryAcknowledgedWrites(face, gate, risk, after_ack)
    return ExecEngine(
        clock=clock,
        journal=journal,
        writes=writes,
        rows=WRITE_TABLE,
        admission=NativeAdmission(risk),
        plans=NativePlans(risk),
        uncertainty=Uncertainty(),
        orders=RowOrders(journal),
        oms=observed,
        outcomes=observed,
        occupancy=Vacant(),
        intake=IntentIntake(risk.engine),
        timing=TIMING,
        boot_id=actual_boot,
    ), observed


def census(risk: HandoffRig) -> dict[str, object]:
    journal = risk.runtime.journal
    keys = journal.load_keys()
    assert len(keys) == 1
    record = journal.record(keys[0])
    assert record is not None
    assert record.client_id is not None

    def read(writer: WriterConnection) -> dict[str, object]:
        head = AuditLog(writer, journal.clock).verify()
        order = load_row(writer, OrderRow, (record.client_id,), journal.clock)
        assert order is not None
        tables = {
            "dispatch": "SELECT * FROM dispatch ORDER BY dk",
            "order": 'SELECT * FROM "order" ORDER BY client_id',
            "fill": "SELECT * FROM fill ORDER BY venue_id,venue,symbol,trade_id",
            "order_event": "SELECT * FROM order_event ORDER BY event_id",
            "outbox": "SELECT * FROM event_outbox ORDER BY seq",
            "financial": "SELECT * FROM risk_publication ORDER BY seq",
        }
        return {
            "tables": {name: digest(writer.query(sql)) for name, sql in tables.items()},
            "audit_prefix": writer.query(
                "SELECT seq,row_hash,prev_hash,action FROM audit_log ORDER BY seq"
            ),
            "audit_sequence": head.sequence,
            "audit_hash": head.row_hash,
            "order_state": order.state,
            "cumulative": str(order.cum_qty),
            "fill_rows": writer.query(
                "SELECT trade_id,order_id,client_id,qty,price FROM fill ORDER BY trade_id"
            ),
            "pragmas": [
                writer.query("PRAGMA synchronous"),
                writer.query("PRAGMA journal_mode"),
                writer.query("PRAGMA integrity_check"),
            ],
        }

    physical = journal.owner.call(read)
    financial = risk.durable.repository.read(RiskBook.LIVE)
    assert financial is not None
    assert len(financial.ledger.items) == 1
    item = financial.ledger.items[0]
    return dict(
        physical,
        pid=os.getpid(),
        session=os.getsid(0),
        boot=read_boot_id(),
        client_id=record.client_id,
        quantity=str(record.quantity),
        dispatch_state=journal.dispatch_state(record.key),
        financial_sha256=hashlib.sha256(risk.durable.repository.financial_snapshot()).hexdigest(),
        retained=str(item.retained_units),
        reservation_phase=item.phase.value,
    )


async def commit_actual_fill(
    risk: HandoffRig,
    observed: ObservedOms,
    transition: OrderTransition,
    deadline_ns: int,
) -> None:
    # The original accepted/None write result is still held, not rewritten or consumed.
    intent = risk.world.intents[0]
    observed.latest = transition.order
    assert observed.latest.state is OrderState.ACKED
    assert risk.runtime.clock.monotonic_ns() < deadline_ns
    before = census(risk)
    emit({"boundary": "ENTRY_ACKED", "facts": before})
    wire = await asyncio.to_thread(sys.stdin.readline)
    assert 0 < len(wire.encode("utf-8")) <= BODY_CAP
    clock = cast("ManualClock", risk.runtime.journal.clock)
    clock.advance_ns(NS_PER_MS)
    decoded = decode_user_frame(
        wire,
        scope=observed.latest.scope,
        attribution=Attribution.from_listing(LISTING),
        received_mono_ns=clock.monotonic_ns(),
        received_utc_ns=clock.now_utc_ns(),
    )
    event = decoded.event
    assert isinstance(event, OrderEvent)
    assert event.status.value == "FILLED"
    assert event.client_id == observed.latest.client_id
    assert event.last_quantity == event.cumulative_quantity == observed.latest.quantity
    evidence = OrderEvidence(
        source=EvidenceSource.STREAM,
        scope=event.stamp.scope,
        key=event.key,
        family=observed.latest.family,
        client_id=observed.latest.client_id,
        observed_mono_ns=event.stamp.received_mono_ns,
        event=event,
    )
    key = DispatchKey(intent.intent_id, DispatchPurpose.PRIMARY, 0, 0)
    filled = observed.publication.fill(key, observed.latest, evidence)
    assert filled.order.state is OrderState.FILLED
    assert not filled.duplicate
    assert tuple(effect.kind for effect in filled.effects) == (
        EffectKind.PROTECT_FILL,
        EffectKind.VERIFY_ORDER,
    )
    assert risk.runtime.clock.monotonic_ns() < deadline_ns
    after = census(risk)
    assert after["financial_sha256"] != before["financial_sha256"]
    assert after["order_state"] == "FILLED"
    emit(
        {
            "boundary": "RC_CP4_FILL_COMMITTED_BEFORE_PROTECTION",
            "wire_sha256": hashlib.sha256(wire.encode("utf-8")).hexdigest(),
            "facts": after,
        }
    )
    sys.stdout.write(f"REACHED RC-CP-4\nREADY {os.getpid()}\n")
    sys.stdout.flush()
    await asyncio.to_thread(sys.stdin.read)
    raise AssertionError("parent released a filled child that must be SIGKILLed")


async def recover_actual_fill(risk: HandoffRig, engine: ExecEngine, gate: LoopbackGate) -> None:
    before = census(risk)
    assert before["order_state"] == "FILLED"
    assert before["dispatch_state"] == "OUTCOME"
    assert await engine.resume() == ()
    assert await engine.resume() == ()
    repeated = await engine.submit(risk.world.intents[0], deadline_ns=DEADLINE)
    assert repeated.status is ExecStatus.DUPLICATE
    key = DispatchKey(risk.world.intents[0].intent_id, DispatchPurpose.PRIMARY, 0, 0)
    record = risk.runtime.journal.record(key)
    assert record is not None
    assert record.client_id is not None
    reader = BinanceReconReads(record.scope, reader=gate, clock=gate.clock, listing=LISTING)
    queried = await reader.order_by_client_id(
        record.instrument, record.client_id, deadline_ns=DEADLINE
    )
    assert queried.outcome.data_trustworthy
    assert queried.snapshot is not None
    assert queried.snapshot.status.value == "FILLED"
    assert queried.snapshot.client_id == record.client_id
    assert queried.snapshot.executed_quantity == record.quantity
    assert queried.snapshot.quantity == record.quantity
    after = census(risk)
    assert after == before  # query, double resume and duplicate cannot change durable economics
    emit({"boundary": "REOPENED_FILLED_STORE_QUERY_CONFIRMED", "facts": after})


async def run_entry(risk: HandoffRig, engine: ExecEngine) -> None:
    intent = risk.world.intents[0]
    answer = await engine._intake.evaluate(intent, OccupiedInstruments({}))
    assert answer.answer is not None
    assert answer.answer.approval is not None
    await engine.submit(intent, deadline_ns=DEADLINE)
    raise AssertionError("the held original write result escaped the filled kill boundary")


POWER_OUTAGE_NS = 7 * 60 * NS_PER_S
"""The existing H2 host-reboot model: the venue keeps its actual fill during the outage."""


def power_facts(risk: HandoffRig, engine: ExecEngine) -> dict[str, object]:
    facts = census(risk)
    record = risk.runtime.journal.record(
        DispatchKey(risk.world.intents[0].intent_id, DispatchPurpose.PRIMARY, 0, 0)
    )
    assert record is not None
    return dict(
        facts,
        execution_boot=engine._boot_id,
        tx2_boot=record.tx2_boot_id,
        wall_ns=risk.runtime.clock.now_utc_ns(),
        mono_ns=risk.runtime.clock.monotonic_ns(),
    )


def main() -> None:
    directory, port, ca_file, mode, serial = sys.argv[1:]
    watchdog = threading.Timer(WATCHDOG_S, os._exit, args=(3,))
    watchdog.daemon = True
    watchdog.start()
    try:
        with open_risk(
            Path(directory),
            int(serial),
            restore=mode == "recover",
            clock_step_ns=NS_PER_MS if mode == "recover" else 0,
        ) as risk:
            gate = LoopbackGate(
                cast("ManualClock", risk.runtime.clock), int(port), Path(ca_file), Hold(risk, None)
            )
            engine, _observed = filled_engine(risk, gate)
            if mode == "recover":
                asyncio.run(recover_actual_fill(risk, engine, gate))
            else:
                assert mode == "fill"
                asyncio.run(run_entry(risk, engine))
    finally:
        watchdog.cancel()


if __name__ == "__main__":
    main()
