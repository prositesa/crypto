"""RC-FT01..FT05, FT17 and FT20 of the Phase 5 gate, E11 part, on SimExchange (RC 9.1).

The real ExecEngine and the real FULL DbJournal of the Store; the venue is the E10 SimExchange
with its FakeBinance fault statuses, and its request log is the oracle (no second POST). What
these faults need from components that do not exist yet stays theirs and is named per test:
reconciliation's lookup, ABSENT and unfreeze (E13), protection after a fill and the reduce-only
retries (E12). The real SIGKILL form of FT01 is E19's.
"""

import asyncio
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.execution.e11_support import (
    CrashPoint,
    SimRig,
    SimulatedCrash,
    fault,
    sim_clock,
    sim_entry,
    sim_venue,
)
from trader.adapters.binance.trade_endpoints import WRITE_TABLE
from trader.adapters.sim.exchange import SimWriteStatus
from trader.adapters.sim.scripts import Fault, FaultKind, FaultScript
from trader.execution.engine import ExecStatus
from trader.store import core_database_settings
from trader.store.runtime import ExecutionStoreRuntime
from trader_domain.exec_ids import DispatchKey, DispatchPurpose
from trader_domain.exec_journal import DispatchRecord
from trader_domain.exec_machine import OrderState
from trader_domain.outcomes import OutcomeClass
from trader_domain.risk_codes import RiskCode
from trader_domain.venue_models import OrderRequest, OrderStatus, VenueOrder, VenueResult
from trader_domain.venue_ports import DispatchToken


@contextmanager
def store_rig(tmp_path: Path, *, liquid: bool = True) -> Iterator[SimRig]:
    clock = sim_clock()
    runtime = ExecutionStoreRuntime(clock, journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    try:
        runtime.open_writer(
            core_database_settings(tmp_path, busy_timeout_ms=500), wait_for_dead_holder=True
        )
        yield SimRig(clock, sim_venue(clock, liquid=liquid), runtime.journal, WRITE_TABLE)
    finally:
        runtime.close()


def key_of(leg: int = 0) -> DispatchKey:
    return DispatchKey(sim_entry(leg)[0].intent_id, DispatchPurpose.PRIMARY, 0, 0)


def stored(rig: SimRig, leg: int = 0) -> DispatchRecord:
    record = rig.sink.record(key_of(leg))
    assert record is not None
    assert record.client_id is not None
    return record


def posts(rig: SimRig) -> list[str | None]:
    """The venue request log: the client id of every order write that reached the Sim."""
    return [call.client_id for call in rig.venue.log if call.operation == "submit_order"]


def venue_order(rig: SimRig, client_id: str) -> VenueResult[VenueOrder]:
    record = rig.sink.record(key_of())
    assert record is not None
    return asyncio.run(
        rig.venue.order_by_client_id(
            record.instrument, client_id, deadline_ns=rig.clock.monotonic_ns() + 1
        )
    )


def test_m78_crash_after_submit_before_response_does_not_duplicate(tmp_path: Path) -> None:
    """RC-FT01 in-process: the venue accepts and fills, core dies at CP-2 before the answer."""
    with store_rig(tmp_path) as rig:
        intent = sim_entry(0)[0]
        rig.crash.point = CrashPoint.CP2B
        with pytest.raises(SimulatedCrash):
            rig.submit(rig.engine(), intent)
        record = stored(rig)
        cid = record.client_id
        assert cid is not None
        assert rig.sink.dispatch_state(record.key) == "SENT"
        assert posts(rig) == [cid]
        assert rig.events.of(record.key) == ["TX1", "TX2", "WRITE"]
        # Restart: a new engine instance over the same Store (the kernel boot is kept, as in a
        # supervisor restart of core). The SENT row is reconciliation's (found by its client
        # id at the venue); nothing is sent again.
        restarted = rig.engine()
        resumed = asyncio.run(restarted.resume())
        assert [(item.status, item.client_id, item.order_state) for item in resumed] == [
            (ExecStatus.UNKNOWN_OUTCOME, cid, None)
        ]
        again = rig.submit(restarted, intent)
        assert (again.status, again.code) == (ExecStatus.DUPLICATE, RiskCode.DUPLICATE_INTENT)
        assert posts(rig) == [cid]  # exactly one order: no second POST in the request log
        assert rig.venue.write_status(cid) is SimWriteStatus.SENT
        found = venue_order(rig, cid)
        assert found.snapshot is not None
        assert found.snapshot.status is OrderStatus.FILLED
        core = rig.venue.cores[record.instrument]
        assert len(core.fills) == 1  # exactly one fill
        assert rig.sink.dispatch_state(record.key) == "SENT"


class LostWrites:
    """The frame left core but never reached the venue, then core died (FT02 'request lost')."""

    def __init__(self, rig: SimRig) -> None:
        self.rig = rig

    @property
    def scope(self) -> object:
        return self.rig.venue.scope

    async def submit_order(
        self, token: DispatchToken, request: OrderRequest, *, deadline_ns: int
    ) -> VenueResult[VenueOrder]:
        assert token.key == request.dispatch_key
        assert deadline_ns > self.rig.clock.monotonic_ns()
        raise SimulatedCrash("CP-2 request lost")


@pytest.mark.parametrize("variant", ["before_tx2", "after_tx2", "request_lost"])
def test_rc_ft02_crash_before_the_venue_never_resends(tmp_path: Path, variant: str) -> None:
    """RC-FT02: before TX2 the row is NOT_SENT at restart; after TX2 it stays SENT (ABSENT
    after the window is E13's O17); in no variant is anything resent."""
    with store_rig(tmp_path) as rig:
        intent = sim_entry(0)[0]
        engine = rig.engine()
        if variant == "before_tx2":
            rig.crash.point = CrashPoint.CP1
        elif variant == "after_tx2":
            rig.crash.point = CrashPoint.CP2A
        else:
            engine._writes = LostWrites(rig)  # type: ignore[assignment]
        with pytest.raises(SimulatedCrash):
            rig.submit(engine, intent)
        record = stored(rig)
        cid = record.client_id
        assert cid is not None
        assert posts(rig) == []
        assert rig.venue.write_status(cid) is SimWriteStatus.NEVER_SENT
        restarted = rig.engine()
        resumed = asyncio.run(restarted.resume())
        assert rig.publisher is not None
        if variant == "before_tx2":
            assert rig.sink.dispatch_state(record.key) == "CREATED"
            assert [(item.status, item.order_state) for item in resumed] == [
                (ExecStatus.NOT_SENT, OrderState.REJECTED)
            ]
            # O2 ran on the CREATED row only: no TX2, no byte, no quarantine.
            assert rig.publisher.o2_states == [(record.key, "CREATED")]
        else:
            assert rig.sink.dispatch_state(record.key) == "SENT"
            assert [(item.status, item.client_id) for item in resumed] == [
                (ExecStatus.UNKNOWN_OUTCOME, cid)
            ]
            assert rig.publisher.o2_states == []
        again = rig.submit(restarted, intent)
        assert again.status is ExecStatus.DUPLICATE
        assert posts(rig) == []
        assert rig.venue.write_status(cid) is SimWriteStatus.NEVER_SENT


@pytest.mark.parametrize(
    "kind",
    [
        FaultKind.DROP_RESPONSE,
        FaultKind.HTTP_503_UNKNOWN,
        FaultKind.ERROR_1006,
        FaultKind.ERROR_1007,
        FaultKind.HTTP_408,
        FaultKind.WRITE_UNKNOWN,
    ],
)
def test_rc_ft03_indeterminate_answer_is_unknown_with_the_cid_and_never_resent(
    tmp_path: Path, kind: FaultKind
) -> None:
    """RC-FT03 (no crash): UNKNOWN_OUTCOME with the client id; the order exists at the venue
    under that id; no resend. Freeze and unfreeze after the lookup are E13's."""
    with store_rig(tmp_path) as rig:
        rig.venue.faults = fault(kind)
        intent = sim_entry(0)[0]
        engine = rig.engine()
        report = rig.submit(engine, intent)
        record = stored(rig)
        cid = record.client_id
        assert cid is not None
        assert (report.status, report.client_id, report.order_state) == (
            ExecStatus.UNKNOWN_OUTCOME,
            cid,
            None,
        )
        assert posts(rig) == [cid]
        assert [call.executed for call in rig.venue.log] == [True]
        found = venue_order(rig, cid)
        assert found.snapshot is not None
        assert found.snapshot.client_id == cid
        assert rig.submit(engine, intent).status is ExecStatus.DUPLICATE
        assert asyncio.run(rig.engine().resume())[0].status is ExecStatus.UNKNOWN_OUTCOME
        assert posts(rig) == [cid]


@pytest.mark.parametrize("kind", [FaultKind.REFUSE_503, FaultKind.REFUSE_1008])
def test_rc_ft04_retryable_refusal_fails_the_entry_without_a_retry(
    tmp_path: Path, kind: FaultKind
) -> None:
    """RC-FT04 entry half: FAILED, no order, no retry (exec.retry.entry_attempts 0). The
    reduce-only close with backoff retries is the Guard's (E12)."""
    with store_rig(tmp_path) as rig:
        rig.venue.faults = fault(kind)
        intent = sim_entry(0)[0]
        engine = rig.engine()
        report = rig.submit(engine, intent)
        record = stored(rig)
        assert (report.status, report.order_state) == (ExecStatus.RECORDED, OrderState.REJECTED)
        assert [(call.executed, call.outcome) for call in rig.venue.log] == [
            (False, OutcomeClass.RETRYABLE_FAILURE)
        ]
        core = rig.venue.cores[record.instrument]
        assert core.orders == {}
        assert rig.submit(engine, intent).status is ExecStatus.DUPLICATE
        assert len(rig.venue.log) == 1


def test_rc_ft05_query_lag_inside_the_settle_window_gives_no_early_absent_or_resend(
    tmp_path: Path,
) -> None:
    """RC-FT05: an accepted entry whose lookup lags (-2013 although it exists) is never
    declared NOT_SENT, published O2 or resent; the decision is reconciliation's (E13)."""
    with store_rig(tmp_path) as rig:
        intent = sim_entry(0)[0]
        engine = rig.engine()
        report = rig.submit(engine, intent)
        record = stored(rig)
        cid = record.client_id
        assert cid is not None
        # The fill answer needs the OMS fill commit: it stays SENT for reconciliation.
        assert (report.status, report.client_id) == (ExecStatus.UNKNOWN_OUTCOME, cid)
        rig.clock.advance_ns(3_000_000_000)  # 3 s, inside exec.settle_window_ms 5000
        rig.venue.faults = FaultScript((Fault(FaultKind.QUERY_LAG, "order_by_client_id", 0, None),))
        lagging = venue_order(rig, cid)
        assert lagging.outcome.outcome_class is OutcomeClass.STATE_CONFLICT
        assert lagging.snapshot is None
        assert venue_order(rig, cid).snapshot is not None  # the order exists all along
        restarted = rig.engine()
        assert [item.status for item in asyncio.run(restarted.resume())] == [
            ExecStatus.UNKNOWN_OUTCOME
        ]
        assert rig.publisher is not None
        assert rig.publisher.o2_states == []
        assert rig.submit(restarted, intent).status is ExecStatus.DUPLICATE
        assert posts(rig) == [cid]
        assert rig.sink.dispatch_state(record.key) == "SENT"


def test_rc_ft17_clock_skew_is_a_definitive_reject_without_a_resend_loop(tmp_path: Path) -> None:
    """RC-FT17: -1021 is a definitive reject (REJECTED, no retry, no resend); while the clock
    gate reports the skew, entries are refused before TX1; after the resync they pass."""
    with store_rig(tmp_path) as rig:
        rig.venue.faults = fault(FaultKind.CLOCK_SKEW)
        first = sim_entry(0)[0]
        engine = rig.engine()
        report = rig.submit(engine, first)
        assert (report.status, report.order_state) == (ExecStatus.RECORDED, OrderState.REJECTED)
        assert [(call.executed, call.outcome) for call in rig.venue.log] == [
            (False, OutcomeClass.AUTH_OR_CLOCK)
        ]
        assert rig.submit(engine, first).status is ExecStatus.DUPLICATE
        # The clock round marks the exchange clock untrusted: entries are blocked (K3).
        rig.uncertainty.value = None
        second = sim_entry(1)[0]
        blocked = rig.submit(engine, second)
        assert (blocked.status, blocked.code) == (ExecStatus.REFUSED, RiskCode.CLOCK_SKEW)
        assert rig.sink.dispatch_state(key_of(1)) is None
        assert len(rig.venue.log) == 1
        rig.uncertainty.value = 100_000_000  # resynced
        resumed = rig.submit(engine, second)
        assert resumed.status is not ExecStatus.REFUSED
        assert len(rig.venue.log) == 2
        assert posts(rig).count(stored(rig).client_id) == 1


def test_rc_ft20_a_repeat_of_one_ti_id_never_reaches_the_admission(tmp_path: Path) -> None:
    """RC-FT20: a repeated submit of one ti_ id answers RISK.DUPLICATE_INTENT from the durable
    row, before and after a restart, without reaching risk or the venue; one POST."""
    with store_rig(tmp_path) as rig:
        intent = sim_entry(0)[0]
        engine = rig.engine()
        assert rig.submit(engine, intent).status is ExecStatus.UNKNOWN_OUTCOME
        for restart in (False, True):
            current = rig.engine() if restart else engine
            assert rig.admission is not None
            # A re-admission would answer this refusal: the durable row answers first.
            rig.admission.refusal = RiskCode.LIMIT_LEVERAGE
            repeat = rig.submit(current, intent)
            assert (repeat.status, repeat.code) == (
                ExecStatus.DUPLICATE,
                RiskCode.DUPLICATE_INTENT,
            )
            assert rig.admission.admits == ([] if restart else [intent.intent_id])
        assert posts(rig) == [stored(rig).client_id]


def test_rc_ft20_double_dispatch_of_one_intent_is_one_post(tmp_path: Path) -> None:
    """RC-FT20: twenty concurrent submits of one ti_ id give one admission and one POST. The
    leak repair (O11) is reconciliation's."""
    with store_rig(tmp_path) as rig:
        intent = sim_entry(0)[0]
        engine = rig.engine()
        rig.answer(intent)  # the intake answers once; the engine rechecks under its lock

        async def burst() -> list[ExecStatus]:
            reports = await asyncio.gather(
                *(engine.submit(intent, deadline_ns=rig.deadline()) for _ in range(20))
            )
            return [item.status for item in reports]

        statuses = asyncio.run(burst())
        assert statuses.count(ExecStatus.DUPLICATE) == 19
        assert rig.admission is not None
        assert rig.admission.admits == [intent.intent_id]
        assert posts(rig) == [stored(rig).client_id]
