"""Actual Store/Hub/owned-clock partial facts; no AAL, PAPER authority or ENTRY grant.

ManualClock here qualifies original binding/projection only. The separate Store
control holds a real SystemClock Writer; no performance acceptance is inferred.
"""

import asyncio
import sqlite3
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, replace
from pathlib import Path

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.binance_read.scripted import ScriptedTransport
from tests.unit.ctl.market_source_support import native_world
from tests.unit.execution.test_reservations_handoff import clock_config, live_world
from tests.unit.marketdata.hubkit import LoggingTransport, VirtualWaiter
from tests.unit.marketdata.support import run_async
from tests.unit.service.test_app import settings_at
from trader.adapters.binance.adapter import default_budgets
from trader.admin.ctl.clock_service import DurableBinanceClockBundle
from trader.admin.ctl.market_source import BinanceMarketSource, build_binance_market_source
from trader.config.settings import Settings
from trader.marketdata.session import MarketHub
from trader.risk.inputs import RiskCollector
from trader.store import core_database_settings
from trader.store.audit_db import AuditContext, AuditLog
from trader.store.connection import WriterConnection
from trader.store.migrate import paper_database_settings
from trader.store.runtime import ExecutionStoreRuntime
from trader.store.writer_thread import WriterThread
from trader.sys.service.execution_bootstrap import (
    ProductionExecutionBootstrap,
    restore_durable_binance_clock_bundle,
)
from trader.sys.service.operating_reader import NativeOperatingReader
from trader.sys.service.risk_wiring import DurableRiskPublication
from trader_domain.ai_health import UNKNOWN_AI_HEALTH, AiHealthFacts
from trader_domain.clock import ManualClock
from trader_domain.clock_service import ClockRefreshResult
from trader_domain.risk_inputs import OperatingFacts
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_reservations import empty_ledger

WAIT = FUNCTIONAL_JOURNAL_WAIT_MS / 1000


@dataclass
class _Case:
    settings: Settings
    store: ExecutionStoreRuntime
    owner: WriterThread
    bundle: DurableBinanceClockBundle
    hub: MarketHub
    clock: ManualClock


@contextmanager
def _case(path: Path) -> Iterator[_Case]:
    path.mkdir(parents=True, exist_ok=True)
    native_path = path / "native"
    native_path.mkdir(mode=0o700)
    world, model = live_world(), native_world(bind=False)
    clock = ManualClock(world.inputs.now_utc_ns)
    store = ExecutionStoreRuntime(clock, journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    try:
        store.open_writer(
            core_database_settings(native_path, busy_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS),
            wait_for_dead_holder=True,
        )
        owner = store.startup_call(lambda actual, _writer: actual)
        # Genuine original native publication, left UNRESTORED: no restore/entry claim.
        DurableRiskPublication(
            owner,
            states=(world.state,),
            ledgers=(empty_ledger(RiskBook.LIVE),),
            clock_config=clock_config(world),
        )
        transport = ScriptedTransport(clock)
        transport.respond_time()
        bundle = restore_durable_binance_clock_bundle(
            settings=model.bundle._settings,
            transport=transport,
            clock=clock,
            budgets=default_budgets(model.bundle._settings, clock),
            store=store,
        )
        source = build_binance_market_source(bundle)
        parts = replace(
            model.parts,
            clock=clock,
            transport=LoggingTransport(clock, []),
            rest=bundle.metered_rest,
            clock_service=bundle.service,
            source_writer=source.writer,
            waiter=VirtualWaiter(clock),
        )
        hub = MarketHub(parts, model.config)
        source.bind(hub)
        yield _Case(settings_at(path / "configuration"), store, owner, bundle, hub, clock)
    finally:
        store.close()


def _reader(case: _Case) -> NativeOperatingReader:
    return NativeOperatingReader(case.hub, case.clock, case.bundle.repository, store=case.store)


def _calibrate(case: _Case) -> None:
    assert asyncio.run(case.bundle.service.refresh_once()) is ClockRefreshResult.INSTALLED


def _facts(reader: NativeOperatingReader) -> OperatingFacts:
    facts = reader.operating()
    assert type(facts) is OperatingFacts
    assert facts.ai_available is None
    assert facts.malformed_ai_response is None
    return facts


def test_real_bootstrap_exposes_only_actual_known_store_facts(tmp_path: Path) -> None:
    with _case(tmp_path) as case:
        owner = ProductionExecutionBootstrap(case.settings, case.store)
        inputs = None
        try:
            source = case.hub._store._source_operations._sink
            assert type(source) is BinanceMarketSource
            inputs = owner._restore_inputs(case.bundle, source, case.hub)
            collector = inputs.risk._source
            assert type(collector) is RiskCollector
            reader = collector._operating
            assert type(reader) is NativeOperatingReader
            assert reader._store is case.store
            assert reader._store_core is case.owner
            assert reader.operating() is None  # Actual corrected clock is not known yet.
            _calibrate(case)
            before = case.owner.call(lambda writer: AuditLog(writer, case.clock).verify())
            facts = _facts(reader)
            assert facts.db_ok is True
            assert facts.audit_ok is True
            assert facts.as_of_utc_ns == reader._owned.now_utc_ns()
            assert case.owner.call(lambda writer: AuditLog(writer, case.clock).verify()) == before
            legacy = NativeOperatingReader(case.hub, case.clock, case.bundle.repository)
            assert legacy.operating() is None  # No optional Store, no supplied health.
        finally:
            if inputs is not None:
                asyncio.run(inputs.quiesce())
            asyncio.run(owner.reap())


class _FixedAiHealth:
    """A stand-in producer with fixed facts; the real producer has its own brain tests."""

    def __init__(self, facts: AiHealthFacts) -> None:
        self.value = facts

    def facts(self) -> AiHealthFacts:
        return self.value


def test_the_bootstrap_ai_health_producer_reaches_the_native_reader_exactly(
    tmp_path: Path,
) -> None:
    with _case(tmp_path) as case:
        owner = ProductionExecutionBootstrap(case.settings, case.store)
        inputs = None
        try:
            source = case.hub._store._source_operations._sink
            assert type(source) is BinanceMarketSource
            # The reader is built before the brain starts; it holds the bootstrap's one slot.
            inputs = owner._restore_inputs(case.bundle, source, case.hub)
            collector = inputs.risk._source
            assert type(collector) is RiskCollector
            reader = collector._operating
            assert type(reader) is NativeOperatingReader
            assert collector._ai_health is reader.ai  # The unknown-facts fallback reads it too.
            _calibrate(case)
            _facts(reader)  # Unbound: both AI facts unknown.
            producer = _FixedAiHealth(UNKNOWN_AI_HEALTH)
            owner.bind_ai_health(producer)
            for produced in (
                AiHealthFacts(ai_available=True, malformed_ai_response=False),
                AiHealthFacts(ai_available=False, malformed_ai_response=True),
            ):
                producer.value = produced
                facts = reader.operating()
                assert facts is not None
                assert (facts.ai_available, facts.malformed_ai_response) == (
                    produced.ai_available,
                    produced.malformed_ai_response,
                )
                assert facts.db_ok is True
            with pytest.raises(RuntimeError, match="AI_HEALTH_PRODUCER_ALREADY_BOUND"):
                owner.bind_ai_health(_FixedAiHealth(UNKNOWN_AI_HEALTH))
        finally:
            if inputs is not None:
                asyncio.run(inputs.quiesce())
            asyncio.run(owner.reap())


def test_synchronous_operating_facts_do_not_wait_for_the_held_original_writer(
    tmp_path: Path,
) -> None:
    with _case(tmp_path) as case:
        reader = _reader(case)
        _calibrate(case)

        async def scenario() -> None:
            loop = asyncio.get_running_loop()
            entered, release = asyncio.Event(), threading.Event()

            def hold(writer: WriterConnection) -> None:
                assert writer is case.owner._writer
                assert not writer.transaction_active
                loop.call_soon_threadsafe(entered.set)
                assert release.wait(WAIT)

            task = asyncio.create_task(case.owner.run(hold))
            try:
                await asyncio.wait_for(entered.wait(), WAIT)
                facts = _facts(reader)
                assert facts.db_ok is True
                assert facts.audit_ok is True
                assert not task.done()
                assert not release.is_set()
            finally:
                release.set()
                await task

        run_async(scenario())


def test_real_foreign_or_missing_store_cannot_supply_a_health_observation(tmp_path: Path) -> None:
    with _case(tmp_path / "original") as case:
        foreign_path = tmp_path / "foreign"
        foreign_path.mkdir(mode=0o700)
        foreign = ExecutionStoreRuntime(case.clock, journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
        try:
            foreign.open_writer(
                core_database_settings(foreign_path, busy_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS),
                wait_for_dead_holder=True,
            )
            with pytest.raises(ValueError, match="STORE_OWNER_CHANGED"):
                NativeOperatingReader(case.hub, case.clock, case.bundle.repository, store=foreign)
            # A genuine Store on the same clock that never opened its Writer has no observation.
            unopened = ExecutionStoreRuntime(
                case.clock, journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS
            )
            try:
                assert unopened.health_snapshot() is None
                with pytest.raises(ValueError, match="STORE_OWNER_CHANGED"):
                    NativeOperatingReader(
                        case.hub, case.clock, case.bundle.repository, store=unopened
                    )
            finally:
                unopened.close()
        finally:
            foreign.close()


def test_original_per_use_guard_refuses_a_later_store_replacement(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with _case(tmp_path) as case:
        owner = ProductionExecutionBootstrap(case.settings, case.store)
        inputs = None
        try:
            source = case.hub._store._source_operations._sink
            assert type(source) is BinanceMarketSource
            inputs = owner._restore_inputs(case.bundle, source, case.hub)
            collector = inputs.risk._source
            assert type(collector) is RiskCollector
            reader, guard = collector._operating, collector._operating_guard
            assert type(reader) is NativeOperatingReader
            assert guard is not None
            guard(reader)
            with monkeypatch.context() as patch:
                patch.setitem(vars(reader), "_store", object())
                with pytest.raises(ValueError, match="STORE_OWNER_CHANGED"):
                    guard(reader)
            guard(reader)
            _calibrate(case)
            assert _facts(reader).db_ok is True
        finally:
            if inputs is not None:
                asyncio.run(inputs.quiesce())
            asyncio.run(owner.reap())


def test_opened_paper_health_is_not_replaced_by_healthy_core(tmp_path: Path) -> None:
    with _case(tmp_path) as case:
        reader = _reader(case)
        _calibrate(case)
        case.store.open_paper(
            paper_database_settings(
                case.owner.settings.path.parent, busy_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS
            )
        )
        snapshot = case.store.health_snapshot()
        assert snapshot is not None
        assert snapshot[3] is not None
        paper = snapshot[3]
        assert _facts(reader).audit_ok is True

        def refuse(writer: WriterConnection) -> None:
            writer.execute(
                "CREATE TRIGGER health_insert_refusal BEFORE INSERT ON audit_log BEGIN "
                "SELECT RAISE(ABORT,'actual audit refused'); END"
            )
            try:
                with pytest.raises(sqlite3.IntegrityError, match="actual audit refused"):
                    AuditLog(writer, case.clock).append(
                        "PAPER_REFUSED", {}, AuditContext("SYSTEM", "test.health", RiskBook.PAPER)
                    )
            finally:
                writer.execute("DROP TRIGGER health_insert_refusal")

        paper.call(refuse)
        assert case.owner.health_snapshot() == (True, True)
        assert _facts(reader).audit_ok is False
        paper.call(
            lambda writer: AuditLog(writer, case.clock).append(
                "PAPER_ACTUAL_RECOVERY", {}, AuditContext("SYSTEM", "test.health", RiskBook.PAPER)
            )
        )
        assert _facts(reader).audit_ok is True
        # This is opened-file health DATA, not PaperRuntime/GR1/S9/ACTIVE authority.


def test_actual_store_close_withdraws_partial_operating_facts(tmp_path: Path) -> None:
    with _case(tmp_path) as case:
        reader = _reader(case)
        _calibrate(case)
        assert _facts(reader).db_ok is True
        case.store.close()
        assert reader.operating() is None
