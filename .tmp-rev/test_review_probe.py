"""Review-only probe (never committed): the intended production order of E11-b, an intent
first answered by IntentIntake over the REAL RiskEngine, then submitted to the ExecEngine whose
admission is the REAL RiskEngine.prepare_entry (test_engine's NativeAdmission)."""

import asyncio
from pathlib import Path
from typing import Any, cast

from tests.unit.execution.e11_support import Crash, CrashJournal, Events, RowOrders, Vacant
from tests.unit.execution.test_crash_points import CrashingOms, CrashingWrites
from tests.unit.execution.test_engine import (
    DEADLINE,
    START_MONO,
    TIMING,
    AnsweringWrites,
    NativeAdmission,
    NativePlans,
    Uncertainty,
    snapshot_of,
)
from tests.unit.execution.test_reservations_handoff import handoff_rig
from trader.adapters.binance.trade_endpoints import WRITE_TABLE
from trader.execution.engine import ExecEngine, ExecStatus
from trader.execution.intake import IntentIntake, OccupiedInstruments
from trader.execution.oms import OMS
from trader.sys.service.oms_publication import NativeOmsPublication
from trader_domain.exchange_models import OrderStatus
from trader_domain.outcomes import OutcomeClass
from trader_domain.venue_models import VenueScope
from trader_domain.venues import venue_of


def test_probe_intake_answered_intent_on_the_native_risk_engine(tmp_path: Path) -> None:
    with handoff_rig(tmp_path, requested_leverage=1) as risk:
        journal = risk.runtime.journal
        clock: Any = journal.clock
        clock.advance_ns(START_MONO)
        clock.step_utc_ns(-START_MONO)
        intent = risk.world.intents[0]
        scope = VenueScope(book=intent.book, venue_id=venue_of(intent.venue), segment=intent.venue)
        orders = RowOrders(journal)
        venue = AnsweringWrites(
            scope,
            OutcomeClass.ACCEPTED,
            snapshot_of(orders, OrderStatus.NEW),  # type: ignore[arg-type]
        )
        intake = IntentIntake(risk.engine)
        first = asyncio.run(intake.evaluate(intent, OccupiedInstruments({})))
        crash = Crash()
        oms = OMS(journal)
        publish = CrashingOms(oms, NativeOmsPublication(oms, risk.durable), crash)
        engine = ExecEngine(
            clock=clock,
            journal=cast("Any", CrashJournal(journal, crash, Events(), clock, "boot-1")),
            writes=cast("Any", CrashingWrites(venue, crash)),
            rows=WRITE_TABLE,
            admission=NativeAdmission(risk),
            plans=NativePlans(risk),
            uncertainty=Uncertainty(),
            orders=orders,
            oms=publish,
            outcomes=publish,
            occupancy=Vacant(),
            intake=intake,
            timing=TIMING,
            boot_id="boot-1",
        )
        report = asyncio.run(engine.submit(intent, deadline_ns=DEADLINE))
        prior = first.answer.approval if first.answer is not None else None
        detail = (
            f"PROBE first={first.refusal or (prior and prior.approval_hash)} "
            f"report={report} calls={len(venue.calls)}"
        )
        print(detail, flush=True)
        assert first.answer is not None and prior is not None, detail
        assert report.status is not ExecStatus.REFUSED, detail
        assert len(venue.calls) == 1, detail
