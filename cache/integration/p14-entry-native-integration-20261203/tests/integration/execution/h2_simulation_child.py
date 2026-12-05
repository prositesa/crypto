"""One actual H2 SIMULATION ExecEngine process over the campaign's SAME FULL DB.

E11's controlled risk/plans/order fixtures are deliberate: no LIVE order row,
native financial ledger, SafeBox or production admission is manufactured. The
parent's SimExchange, request log and model clock survive this interpreter.
"""

import asyncio
import hashlib
import json
import os
import sys
import threading
from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING, NoReturn, cast

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT / "src"), str(ROOT)]

from tests.hardening.h2.test_kill_loop import SERIAL_BASE  # noqa: E402
from tests.integration.execution.h2_simulation_venue import RemoteSimulationWrites  # noqa: E402
from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS  # noqa: E402
from tests.unit.execution.e11_support import (  # noqa: E402
    HANDOFF_NS,
    TIMING,
    AnsweringGate,
    Crash,
    CrashJournal,
    CrashPoint,
    CrashWrites,
    Events,
    Publisher,
    RowOrders,
    SimAdmission,
    SimPlans,
    Uncertainty,
    Vacant,
    sim_entry,
)
from trader.adapters.binance.trade_endpoints import WRITE_TABLE  # noqa: E402
from trader.execution.engine import ExecEngine, ExecJournal  # noqa: E402
from trader.execution.intake import IntentIntake, OccupiedInstruments  # noqa: E402
from trader.execution.oms import OrderOutcomeTransition, OrderTransition  # noqa: E402
from trader.store import core_database_settings  # noqa: E402
from trader.store.audit_db import AuditLog  # noqa: E402
from trader.store.connection import WriterConnection  # noqa: E402
from trader.store.journal_db import DbJournal  # noqa: E402
from trader.store.repos.base import load_row  # noqa: E402
from trader.store.repos.models import OrderRow  # noqa: E402
from trader.store.runtime import ExecutionStoreRuntime  # noqa: E402
from trader.sys.power.boot import read_boot_id  # noqa: E402
from trader_domain.clock import ManualClock  # noqa: E402
from trader_domain.exec_ids import DispatchKey  # noqa: E402
from trader_domain.exec_journal import record_payload  # noqa: E402
from trader_domain.exec_machine import (  # noqa: E402
    LocalEvidence,
    OrderEvidence,
    OrderRecord,
    apply_evidence,
)
from trader_domain.risk_intent import RiskBook  # noqa: E402

if TYPE_CHECKING:
    from trader_domain.venue_ports import VenueWrites

WATCHDOG_S = FUNCTIONAL_JOURNAL_WAIT_MS * 3 / 1000


def emit(document: object) -> None:
    sys.stdout.write(json.dumps(document, sort_keys=True) + "\n")
    sys.stdout.flush()


def ready() -> None:
    sys.stdout.write(f"READY {os.getpid()}\n")
    sys.stdout.flush()


def snapshot(journal: DbJournal) -> dict[str, object]:
    rows = []
    for key in journal.load_keys():
        record = journal.record(key)
        assert record is not None
        assert record.scope.book is RiskBook.SIMULATION
        assert record.client_id is not None
        client_id = record.client_id

        def read_order(writer: WriterConnection, client_id: str = client_id) -> OrderRow | None:
            return load_row(writer, OrderRow, (client_id,), journal.clock)

        order = journal.owner.call(read_order)
        assert order is None, "SIMULATION stress must not leave a LIVE PRIMARY OrderRow"
        rows.append(
            {
                "intent_id": key.intent_id,
                "client_id": record.client_id,
                "record_sha256": hashlib.sha256(record_payload(record)).hexdigest(),
                "state": journal.dispatch_state(key),
                "tx2_boot_id": record.tx2_boot_id,
            }
        )

    def inspect(writer: WriterConnection) -> dict[str, object]:
        assert writer.query("PRAGMA synchronous") == [(2,)]
        assert writer.query("PRAGMA journal_mode") == [("wal",)]
        assert writer.query("PRAGMA integrity_check") == [("ok",)]
        head = AuditLog(writer, journal.clock).verify()
        return {"audit_sequence": head.sequence, "audit_head": head.row_hash}

    return {
        "pid": os.getpid(),
        "session": os.getsid(0),
        "actual_kernel_boot": read_boot_id(),
        "rows": rows,
        "full_wal_integrity": True,
        **journal.owner.call(inspect),
    }


class Hold(Crash):
    def __init__(self, point: CrashPoint | None, facts: Callable[[], dict[str, object]]) -> None:
        super().__init__(point=point)
        self.facts = facts

    def pause(self, boundary: str) -> NoReturn:
        emit({"boundary": boundary, "snapshot": self.facts()})
        ready()
        sys.stdin.read()
        os._exit(5)

    def hit(self, point: CrashPoint) -> None:
        if point is self.point:
            self.pause(point.value)


class SimulationPublisher(Publisher):
    """Original E11 transitions, backed by actual simulation evidence/dispatch FULL.

    O2 only uses never_sent for SIMULATION (which has no LIVE OrderRow). SENT
    terminal evidence is noted and closed in the original journal transaction;
    UNKNOWN stays SENT. No reservation or native financial state is created.
    """

    def __init__(self, journal: DbJournal, crash: Crash) -> None:
        super().__init__(journal, crash)
        self.db = journal
        self._pending: OrderEvidence | LocalEvidence | None = None

    def acknowledge(
        self, key: DispatchKey, order: OrderRecord, evidence: OrderEvidence
    ) -> OrderTransition:
        self.crash.hit(CrashPoint.CP3)
        updated, effects = apply_evidence(order, evidence)
        self.db.note(key, evidence)
        self.acknowledged.append(key)
        self.crash.hit(CrashPoint.CPC)
        return OrderTransition(updated, effects)

    def _settle(self, key: DispatchKey, state: str) -> None:
        record = self.db.record(key)
        assert record is not None
        assert record.scope.book is RiskBook.SIMULATION
        if state == "NOT_SENT":
            self.db.never_sent(key)
            return
        evidence = self._pending
        assert isinstance(evidence, OrderEvidence)
        assert evidence.result is not None
        result = evidence.result
        exchange_id = None if result.snapshot is None else result.snapshot.order_id

        def publish(writer: WriterConnection) -> None:
            with writer.transaction():
                self.db.note_pending(writer, key, evidence)
                self.db.close_pending(
                    writer,
                    key,
                    state=state,
                    outcome_class=result.outcome.outcome_class.value,
                    exchange_id=exchange_id,
                )

        self.db.owner.call(publish)

    def outcome(
        self, key: DispatchKey, order: OrderRecord, evidence: OrderEvidence | LocalEvidence
    ) -> OrderOutcomeTransition:
        self._pending = evidence
        try:
            return super().outcome(key, order, evidence)
        finally:
            self._pending = None


async def operate(
    runtime: ExecutionStoreRuntime, clock: ManualClock, port: int, mode: str, serial: int, boot: str
) -> None:
    journal = runtime.journal
    point = None if mode in {"COMPLETE", "recover", "recover-all"} else CrashPoint(mode)
    hold = Hold(point, lambda: snapshot(journal))

    def before_wire() -> None:
        emit({"boundary": "TX2_BEFORE_NETWORK", "snapshot": snapshot(journal)})
        ready()

    before_send = before_wire if point is CrashPoint.CP2B else None
    writes = RemoteSimulationWrites(port, before_send)
    facade = CrashJournal(journal, hold, Events(), clock, boot)
    publisher = SimulationPublisher(journal, hold)
    intake = IntentIntake(AnsweringGate())
    engine = ExecEngine(
        clock=clock,
        journal=cast("ExecJournal", facade),
        writes=cast(
            "VenueWrites", CrashWrites(cast("VenueWrites", writes), hold, Events(), clock, boot)
        ),
        rows=WRITE_TABLE,
        admission=SimAdmission(facade),
        plans=SimPlans(),
        uncertainty=Uncertainty(),
        orders=RowOrders(journal),
        oms=publisher,
        outcomes=publisher,
        occupancy=Vacant(),
        intake=intake,
        timing=TIMING,
        boot_id=boot,
    )
    if mode.startswith("recover"):
        before = snapshot(journal)
        first = await engine.resume()
        after_first = snapshot(journal)
        again = await engine.resume()
        after_second = snapshot(journal)
        assert after_first == after_second
        serials = range(SERIAL_BASE, serial + 1) if mode == "recover-all" else (SERIAL_BASE, serial)
        duplicates = []
        for old_serial in dict.fromkeys(serials):
            intent = sim_entry(old_serial)[0]
            await intake.evaluate(intent, OccupiedInstruments({}))
            report = await engine.submit(intent, deadline_ns=clock.monotonic_ns() + HANDOFF_NS)
            duplicates.append(
                (intent.intent_id, report.status.value, report.code.value if report.code else None)
            )
        after_duplicate = snapshot(journal)
        assert after_duplicate == after_second
        emit(
            {
                "before": before,
                "after": after_duplicate,
                "resume": [(row.intent_id, row.status.value) for row in first],
                "resume_again": [(row.intent_id, row.status.value) for row in again],
                "duplicates": duplicates,
            }
        )
        ready()
        await asyncio.to_thread(sys.stdin.read)
        return
    assert len(await engine.resume()) == sum(
        journal.dispatch_state(key) == "SENT" for key in journal.load_keys()
    )
    intent = sim_entry(serial)[0]
    answered = await intake.evaluate(intent, OccupiedInstruments({}))
    assert answered.answer is not None
    assert answered.answer.approval is not None
    report = await engine.submit(intent, deadline_ns=clock.monotonic_ns() + HANDOFF_NS)
    assert report.status.value == "RECORDED"
    hold.pause("COMPLETE")


def main() -> None:
    timer = threading.Timer(WATCHDOG_S, os._exit, args=(3,))
    timer.daemon = True
    timer.start()
    directory, port, mode, serial, utc, mono, boot = sys.argv[1:]
    clock = ManualClock(int(utc), int(mono))
    runtime = ExecutionStoreRuntime(clock, journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    try:
        runtime.open_writer(
            core_database_settings(Path(directory), busy_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS),
            wait_for_dead_holder=True,
        )
        asyncio.run(operate(runtime, clock, int(port), mode, int(serial), boot))
    finally:
        runtime.close()
        timer.cancel()


if __name__ == "__main__":
    main()
