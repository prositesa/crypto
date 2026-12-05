"""Original capital SYSTEM/FULL custody; controlled market/review DATA is no LIVE permission."""

from __future__ import annotations

import asyncio
import sqlite3
from dataclasses import dataclass, replace
from decimal import Decimal
from threading import Event, get_ident
from typing import TYPE_CHECKING

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.execution.test_native_tx1 import dispatch_data, publication
from tests.unit.execution.test_reservations_handoff import approve, clock_config
from tests.unit.risk.fakes import (
    FakeLiveAuthorization,
    FakeOperatingReader,
    StaticGuard,
    venue_sources_of,
)
from tests.unit.risk.test_collector import _bounds, _stage_a, _terms
from tests.unit.store.test_order_machine import native_machine_risk
from trader.adapters.paper.ladder import (
    CapitalBand,
    LadderAction,
    LadderCoordinator,
    LadderSwitch,
)
from trader.adapters.paper.ladder_store import LadderFacts
from trader.risk.durable_repository import CapitalCommitted, CapitalValues
from trader.risk.durable_state import decode_state
from trader.risk.inputs import GuardSources, RepositoryClock, RiskCollector
from trader.risk.memory_store import InvalidCommit, Stale
from trader.store import core_database_settings
from trader.store.connection import WriterConnection
from trader.store.repos.risk_publication import RiskPublicationRepository
from trader.store.runtime import ExecutionStoreRuntime
from trader.store.writer_thread import WriterThread
from trader.sys.service.risk_wiring import DurableRiskPublication
from trader_domain.clock import NS_PER_MS, ManualClock
from trader_domain.guard_wire import GuardFacts
from trader_domain.live_ladder import LadderThresholds
from trader_domain.risk_evaluate import evaluate
from trader_domain.risk_intent import RiskBook, TradeIntent
from trader_domain.risk_ports import AuditWriteError
from trader_domain.risk_records import CapitalAllocationChanged, RiskEventRecord
from trader_domain.risk_reservations import empty_ledger
from trader_domain.risk_verify import verify_approval
from trader_domain.venues import VenueId

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable
    from concurrent.futures import Future
    from pathlib import Path

    from tests.unit.execution.test_reservations_handoff import HandoffRig
    from tests.unit.risk.family_support import FamilyCase
    from trader.adapters.paper.ladder import StoredLadder
    from trader.store.connection import Params, WriteResult
    from trader_domain.risk_state import RiskState

WAIT_SECONDS = FUNCTIONAL_JOURNAL_WAIT_MS / 1000
THRESHOLDS = LadderThresholds(
    (Decimal("0.10"), Decimal("0.25"), Decimal("0.50"), Decimal(1)),
    45,
    100,
    Decimal("0.10"),
    Decimal("0.25"),
)
BAND = CapitalBand(Decimal(1_000), Decimal(950))


async def _bounded[T](operation: Awaitable[T]) -> T:
    async with asyncio.timeout(WAIT_SECONDS):
        return await operation


def _deadline(current: HandoffRig) -> int:
    return current.runtime.clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS


@dataclass(frozen=True, slots=True)
class _ControlledFacts:
    exchange_ms: int

    async def read(
        self,
        *,
        venue: VenueId,
        risk_state: RiskState,
        current: StoredLadder | None,
        deadline_ns: int,
    ) -> LadderFacts:
        del venue, risk_state, current, deadline_ns
        # There is deliberately no LE1 bound, live step sample or brain review.
        return LadderFacts(
            "controlled-original-observation-window",
            self.exchange_ms,
            None,
            None,
            None,
            LadderSwitch.FROZEN,
            None,
            None,
        )


def _values(*, ai_share: Decimal | None = None) -> CapitalValues:
    return CapitalValues(
        mode="LADDER",
        rung=Decimal("0.10"),
        ai_share=ai_share,
        ai_source_ref=None if ai_share is None else "controlled-ai-tightening",
        step_started_exchange_ms=1_700_000_000_000,
        drawdown_trip_id=None,
        drawdown_resume_ref=None,
        step_facts_ref=None,
    )


def _install(current: HandoffRig) -> None:
    facts = _ControlledFacts(current.world.inputs.now_utc_ns // NS_PER_MS)
    store = current.durable.capital_ladder(facts=facts)
    coordinator = LadderCoordinator(
        VenueId.BINANCE, THRESHOLDS, BAND, store, store, current.runtime.clock
    )
    outcome = asyncio.run(_bounded(coordinator.advance(deadline_ns=_deadline(current))))
    assert outcome.action is LadderAction.ENTER
    assert outcome.stored is not None
    assert store.last_stored == outcome.stored


def test_actual_full_capital_preserves_native_h1_cash_and_recovers(tmp_path: Path) -> None:
    with native_machine_risk(tmp_path) as current:
        approve(current)
        repository = current.durable.repository
        before = decode_state(repository.financial_snapshot())
        assert before.books[0].ledger.items
        assert before.books[0].cash_holds
        _install(current)
        result = repository.last_capital
        assert isinstance(result, CapitalCommitted)
        after = decode_state(repository.financial_snapshot())
        assert after.books[0].ledger == before.books[0].ledger
        assert after.books[0].cash_holds == before.books[0].cash_holds
        assert after.receipts == before.receipts
        assert after.contexts == before.contexts
        prior, state = before.books[0].states[0], after.books[0].states[0]
        assert state == prior.model_copy(update={"capital_ladder": result.capital})
        assert result.capital.revision == 1
        assert result.capital.source_ref
        assert result.capital.rung == Decimal("0.10")
        event = result.change.records[0]
        assert isinstance(event, RiskEventRecord)
        assert isinstance(event.event, CapitalAllocationChanged)
        assert event.event.actor == "SYSTEM"
        assert event.event.prior_revision == 0
        stored = RiskPublicationRepository(current.runtime.journal.owner).load(
            wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS
        )
        assert stored is not None
        assert stored.snapshot == repository.financial_snapshot()
        assert stored.sequence == result.publication.sequence
        assert stored.audit_sequence == result.publication.audit_sequence
        assert current.durable.is_durable()
        world, source = current.world, repository.financial_snapshot()

    runtime = ExecutionStoreRuntime(
        ManualClock(world.inputs.now_utc_ns), journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS
    )
    try:
        runtime.open_writer(
            core_database_settings(tmp_path, busy_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS),
            wait_for_dead_holder=True,
        )
        restored = DurableRiskPublication(
            runtime.journal.owner,
            states=(world.state,),
            ledgers=(empty_ledger(RiskBook.LIVE),),
            clock_config=replace(clock_config(world), clock=runtime.clock),
        )
        assert restored.repository.financial_snapshot() == source
        assert restored.is_durable()
    finally:
        runtime.close()


def _collector(current: HandoffRig, intent: TradeIntent) -> RiskCollector:
    world, repository = current.world, current.durable.repository
    policy, inputs = world.policy, world.inputs
    case: FamilyCase = (intent, inputs, world.limits, world.state, world.derived, policy)
    assert inputs.live_authorization is not None
    assert policy.guard is None or isinstance(policy.guard, GuardFacts)
    return RiskCollector(
        repository,
        venues={VenueId.BINANCE: venue_sources_of(inputs, VenueId.BINANCE, policy.funding)},
        operating=FakeOperatingReader(inputs.operating, inputs.global_quality),
        clock=RepositoryClock(repository),
        terms=_terms(policy),
        offline_limits=world.limits,
        guards=GuardSources(
            live_ceilings=StaticGuard(view=policy.ceiling, snapshot=policy.guard),
            live_facts=StaticGuard(view=policy.ceiling, snapshot=policy.guard),
            live_leverage=_bounds(case),
        ),
        stage_a=_stage_a(case),
        authorization=FakeLiveAuthorization(
            inputs.live_authorization, {VenueId.BINANCE: inputs.venue_authorizations[0]}
        ),
    )


def test_real_collector_evaluation_and_independent_verifier_consume_the_full_cut(
    tmp_path: Path,
) -> None:
    with native_machine_risk(tmp_path) as current:
        _install(current)
        repository = current.durable.repository
        intent = TradeIntent.model_validate(
            {
                **current.world.intents[0].model_dump(mode="json"),
                "sizing": {"basis": "RISK_FRACTION", "value": "0.0015"},
            }
        )
        snapshot = repository.read(RiskBook.LIVE)
        assert snapshot is not None
        packet = asyncio.run(_bounded(_collector(current, intent).collect(intent, snapshot.stamp)))
        assert packet.policy is not None
        assert packet.limits is not None
        assert packet.stage_a is not None
        (allocation,) = packet.inputs.live_capital_allocations
        capital = snapshot.states[0].capital_ladder
        assert capital is not None
        assert allocation == packet.policy.live_ladder
        assert allocation.source_ref == capital.source_ref
        assert allocation.revision == capital.revision
        assert packet.policy.reference_equity == snapshot.states[0].ledger.reference_capital
        case: FamilyCase = (
            intent,
            packet.inputs,
            packet.limits,
            snapshot.states[0],
            packet.stage_a.derived,
            packet.policy,
        )
        answer = evaluate(*case)
        assert answer.approval is not None, answer.verdict.reason_codes
        assert verify_approval(*case, answer)


def test_original_cas_deadline_and_ai_permission_keep_actual_financial_state(
    tmp_path: Path,
) -> None:
    with native_machine_risk(tmp_path) as current:
        repository = current.durable.repository
        before = repository.read(RiskBook.LIVE)
        assert before is not None
        first = asyncio.run(
            _bounded(
                repository.commit_capital_change(
                    before.stamp,
                    VenueId.BINANCE,
                    _values(ai_share=Decimal("0.10")),
                    deadline_ns=_deadline(current),
                )
            )
        )
        assert isinstance(first, CapitalCommitted)
        source = repository.financial_snapshot()
        stale = asyncio.run(
            _bounded(
                repository.commit_capital_change(
                    before.stamp, VenueId.BINANCE, _values(), deadline_ns=_deadline(current)
                )
            )
        )
        assert isinstance(stale, Stale)
        latest = repository.read(RiskBook.LIVE)
        assert latest is not None
        with pytest.raises(InvalidCommit, match="AI share may only tighten"):
            asyncio.run(
                _bounded(
                    repository.commit_capital_change(
                        latest.stamp,
                        VenueId.BINANCE,
                        _values(ai_share=Decimal("0.20")),
                        deadline_ns=_deadline(current),
                    )
                )
            )
        with pytest.raises(TimeoutError, match="capital change deadline expired"):
            asyncio.run(
                _bounded(
                    repository.commit_capital_change(
                        latest.stamp,
                        VenueId.BINANCE,
                        _values(),
                        deadline_ns=current.runtime.clock.monotonic_ns(),
                    )
                )
            )
        assert repository.financial_snapshot() == source
        assert current.durable.is_durable()


def test_actual_publication_failure_rolls_back_capital_state_and_risk_journal(
    tmp_path: Path,
) -> None:
    with native_machine_risk(tmp_path) as current:
        repository, owner = current.durable.repository, current.runtime.journal.owner
        before = repository.read(RiskBook.LIVE)
        assert before is not None
        source = repository.financial_snapshot()
        audit = owner.call(
            lambda writer: writer.query("SELECT COUNT(*) FROM audit_log"),
            wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
        )
        owner.call(
            lambda writer: writer.execute(
                "CREATE TRIGGER controlled_capital_failure BEFORE INSERT ON risk_publication BEGIN "
                "SELECT RAISE(ABORT,'controlled capital FULL failure'); END;"
            ),
            wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
        )
        with pytest.raises(sqlite3.IntegrityError, match="controlled capital FULL failure"):
            asyncio.run(
                _bounded(
                    repository.commit_capital_change(
                        before.stamp, VenueId.BINANCE, _values(), deadline_ns=_deadline(current)
                    )
                )
            )
        assert repository.read(RiskBook.LIVE) == before
        assert repository.financial_snapshot() == source
        assert repository.last_capital is None
        assert (
            owner.call(
                lambda writer: writer.query("SELECT COUNT(*) FROM audit_log"),
                wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
            )
            == audit
        )
        assert current.durable.is_durable()


@pytest.mark.parametrize("cancel", [False, True])
def test_clock_publication_during_real_full_neither_refuses_nor_drops_completed_capital(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, cancel: bool
) -> None:
    with native_machine_risk(tmp_path) as current:
        repository = current.durable.repository
        before = repository.read(RiskBook.LIVE)
        assert before is not None
        entered, release = Event(), Event()
        native_execute = WriterConnection.execute

        def hold_actual_publication(
            writer: WriterConnection, sql: str, params: Params = ()
        ) -> WriteResult:
            if sql.startswith("INSERT INTO risk_publication("):
                entered.set()
                assert release.wait(WAIT_SECONDS)
            return native_execute(writer, sql, params)

        monkeypatch.setattr(WriterConnection, "execute", hold_actual_publication)

        async def scenario() -> None:
            task = asyncio.create_task(
                repository.commit_capital_change(
                    before.stamp, VenueId.BINANCE, _values(), deadline_ns=_deadline(current)
                )
            )
            try:
                assert await asyncio.to_thread(entered.wait, WAIT_SECONDS)
                clock = current.runtime.clock
                assert isinstance(clock, ManualClock)
                clock.advance_ns(NS_PER_MS)
                await repository.clock_source().probe_once()
                observed_clock = repository.clock_source().capture()
                if cancel:
                    task.cancel()
            finally:
                release.set()
                if cancel:
                    with pytest.raises(asyncio.CancelledError):
                        await task
                else:
                    assert isinstance(await task, CapitalCommitted)
            assert repository.clock_source().capture() == observed_clock
            committed = repository.last_capital
            assert committed is not None
            after = repository.read(RiskBook.LIVE)
            assert after is not None
            assert after.states[0].capital_ladder == committed.capital
            assert after.ledger == before.ledger
            assert after.cash_holds == before.cash_holds
            assert current.durable.is_durable()

        asyncio.run(_bounded(scenario()))


def test_missing_original_ladder_observations_remain_unknown(tmp_path: Path) -> None:
    with native_machine_risk(tmp_path) as current:
        store = current.durable.capital_ladder(facts=None)
        coordinator = LadderCoordinator(
            VenueId.BINANCE, THRESHOLDS, BAND, store, store, current.runtime.clock
        )
        before = current.durable.repository.financial_snapshot()
        outcome = asyncio.run(_bounded(coordinator.advance(deadline_ns=_deadline(current))))
        assert outcome.action is LadderAction.UNKNOWN
        assert outcome.stored is None
        assert store.last_stored is None
        assert current.durable.repository.financial_snapshot() == before


def _observe_entry_queue(
    monkeypatch: pytest.MonkeyPatch, entry_threads: set[int], commit_release: Event
) -> Event:
    queued = Event()
    # Observe the same actual writer queue without changing its result.
    native_submit = WriterThread._submit_work

    def observe_original_queue[T](
        owner: WriterThread, operation: Callable[[WriterConnection], T]
    ) -> Future[T]:
        future = native_submit(owner, operation)
        if commit_release.is_set() and get_ident() in entry_threads:
            queued.set()
        return future

    monkeypatch.setattr(WriterThread, "_submit_work", observe_original_queue)
    return queued


def test_actual_capital_full_overlapping_prepared_entry_retains_result_and_parent_conflict(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with native_machine_risk(tmp_path) as current:
        repository = current.durable.repository
        service = publication(current)
        before = repository.read(RiskBook.LIVE)
        assert before is not None
        entered, release = Event(), Event()
        prepared_ready, commit_release = Event(), Event()
        entry_threads: set[int] = set()
        native_execute = WriterConnection.execute
        entry_queued = _observe_entry_queue(monkeypatch, entry_threads, commit_release)

        def hold_capital_publication(
            writer: WriterConnection, sql: str, params: Params = ()
        ) -> WriteResult:
            if sql.startswith("INSERT INTO risk_publication("):
                entered.set()
                assert release.wait(WAIT_SECONDS)
            return native_execute(writer, sql, params)

        monkeypatch.setattr(WriterConnection, "execute", hold_capital_publication)

        async def original_entry() -> object:
            async with current.engine.prepare_entry(current.world.intents[0]) as prepared:
                record = dispatch_data(prepared)
                prepared_ready.set()
                assert await asyncio.to_thread(commit_release.wait, WAIT_SECONDS)
                # The original prepared lease stays in its SAME task and thread.
                return service.commit(prepared, record)

        def entry_actor() -> object:
            entry_threads.add(get_ident())
            return asyncio.run(_bounded(original_entry()))

        async def scenario() -> None:
            entry_task = asyncio.create_task(asyncio.to_thread(entry_actor))
            capital_task: asyncio.Task[CapitalCommitted | Stale] | None = None
            try:
                assert await asyncio.to_thread(prepared_ready.wait, WAIT_SECONDS)
                capital_task = asyncio.create_task(
                    repository.commit_capital_change(
                        before.stamp, VenueId.BINANCE, _values(), deadline_ns=_deadline(current)
                    )
                )
                assert await asyncio.to_thread(entered.wait, WAIT_SECONDS)
                commit_release.set()
                assert await asyncio.to_thread(entry_queued.wait, WAIT_SECONDS)
            finally:
                commit_release.set()
                release.set()
                if capital_task is None:
                    await entry_task
                else:
                    capital_result, entry_result = await asyncio.gather(
                        capital_task, entry_task, return_exceptions=True
                    )
                    assert isinstance(capital_result, CapitalCommitted), capital_result
                    # The actual original legacy path may surface its physical
                    # parent conflict as AuditWriteError until the owner's
                    # shared Stale mapping is adopted. No ACK is manufactured.
                    assert isinstance(entry_result, Stale | AuditWriteError), entry_result
            committed = repository.last_capital
            assert committed is not None
            after = repository.read(RiskBook.LIVE)
            assert after is not None
            assert after.states[0].capital_ladder == committed.capital
            assert after.ledger == before.ledger
            assert after.cash_holds == before.cash_holds
            assert current.durable.is_durable()

        asyncio.run(_bounded(scenario()))
