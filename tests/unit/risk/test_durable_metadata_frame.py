"""Actual FULL financial owners and real-clock read liveness.

Economic state, RESTORED transition and audit payloads are explicit synthetic DATA.
The real Store/Writer/Clock and physical barriers are not replaced. These controls
grant no reconciliation, transport, PAPER, LIVE or full-runtime authority.
"""

from __future__ import annotations

import asyncio
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from dataclasses import dataclass
from threading import Event
from typing import TYPE_CHECKING

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.execution.test_reservations_handoff import FixtureTime, live_world
from trader.risk.clock_source import OwnedClockConfig
from trader.risk.memory_store import PreparedStateEvents, Stale, StateEventsCommitted
from trader.store import core_database_settings
from trader.store.audit_db import AuditContext, AuditLog
from trader.store.runtime import ExecutionStoreRuntime
from trader.sys.service.risk_wiring import DurableRiskPublication
from trader_domain.clock import ClockOffsetPolicy, SystemClock
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_ports import AuditWriteError
from trader_domain.risk_reservations import empty_ledger
from trader_domain.risk_state import RiskState, StateStatus, establish_restored, transition_records
from trader_domain.venues import VenueId

if TYPE_CHECKING:
    from collections.abc import Iterator
    from pathlib import Path

    from trader.store.connection import WriterConnection


@dataclass(frozen=True)
class NativeCase:
    clock: SystemClock
    runtime: ExecutionStoreRuntime
    publication: DurableRiskPublication
    state: RiskState
    configuration: OwnedClockConfig


@contextmanager
def native_case(tmp_path: Path) -> Iterator[NativeCase]:
    clock = SystemClock()
    data = live_world().state
    state = RiskState.start(
        book=RiskBook.LIVE,
        scope=data.scope,
        equity=data.ledger.equity,
        durable=True,
        now_ns=clock.now_utc_ns(),
    )
    config = OwnedClockConfig(
        source=VenueId.BINANCE,
        policy=ClockOffsetPolicy(sample_count=1),
        clock=clock,
        time_source=FixtureTime(state.last_observed_ns // 1_000_000),
    )
    runtime = ExecutionStoreRuntime(clock, journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    try:
        runtime.open_writer(core_database_settings(tmp_path), wait_for_dead_holder=True)
        publication = DurableRiskPublication(
            runtime.journal.owner,
            states=(state,),
            ledgers=(empty_ledger(RiskBook.LIVE),),
            clock_config=config,
        )
        yield NativeCase(clock, runtime, publication, state, config)
    finally:
        runtime.close()


def restored_data(current: NativeCase, publication: DurableRiskPublication) -> PreparedStateEvents:
    repository = publication.repository
    before = repository.read(RiskBook.LIVE)
    assert before is not None
    transition = establish_restored(
        current.state,
        ledger=current.state.ledger,
        day=current.state.day,
        now_ns=current.state.last_observed_ns,
        reconciled=True,
    )
    return PreparedStateEvents(
        before.stamp,
        (transition.state,),
        transition_records(
            transition,
            at_utc_ns=current.state.last_observed_ns,
            prev_hash=before.stamp.audit_head,
        ),
    )


def test_real_clock_metadata_stays_responsive_during_full_publication_after_20000_audit_rows(  # noqa: PLR0915 - Retain actual barrier, read, heartbeat, physical completion and CAS controls together.
    tmp_path: Path,
) -> None:
    with native_case(tmp_path) as current:
        repository = current.publication.repository
        owner = current.runtime.journal.owner

        def seed(writer: WriterConnection) -> int:
            audit = AuditLog(writer, current.clock)
            with writer.transaction():
                for index in range(20_000):
                    audit.append_pending(
                        "PUBLIC_METADATA_FIXTURE",
                        {"index": index},
                        AuditContext("test", "metadata"),
                    )
            return audit.verify().sequence

        assert owner.call(seed, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS) >= 20_000
        unit = restored_data(current, current.publication)
        before = repository._capture_published()
        snapshot = repository.read(RiskBook.LIVE)
        assert snapshot is not None
        entered, release, completed = Event(), Event(), Event()

        def hold(_writer: WriterConnection) -> None:
            entered.set()
            if not release.wait(FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
                raise TimeoutError("fixture writer was not physically released")

        def watchdog() -> None:
            # Only a deadlock escape; a release by this observer fails the liveness oracle.
            if not completed.wait(5):
                release.set()

        async def inspect() -> None:
            start = current.clock.monotonic_ns()
            while True:
                if not repository._publication.acquire(blocking=False):
                    break
                repository._publication.release()
                assert current.clock.monotonic_ns() - start < 5_000_000_000
                await asyncio.sleep(0.001)
            ticks: list[int] = []

            async def heartbeat() -> None:
                ticks.append(current.clock.monotonic_ns())

            task = asyncio.create_task(heartbeat())
            started = current.clock.monotonic_ns()
            assert repository._capture_published() == before
            assert repository.financial_digest() == before[1]
            assert repository.read(RiskBook.LIVE) == snapshot
            clock_view = repository.clock_source().capture()
            assert clock_view.snapshot == before[0].clock.snapshot
            assert clock_view.snapshot is not before[0].clock.snapshot
            await task
            elapsed = current.clock.monotonic_ns() - started
            assert ticks
            assert elapsed < 500_000_000
            assert not release.is_set(), "metadata capture waited for physical publication"

        with ThreadPoolExecutor(max_workers=3) as pool:
            held = pool.submit(owner.call, hold)
            assert entered.wait(FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
            guard = pool.submit(watchdog)
            published = pool.submit(repository.commit_state_events, unit)
            try:
                asyncio.run(inspect())
            finally:
                completed.set()
                release.set()
                held.result(timeout=FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
                guard.result(timeout=FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
                result = published.result(timeout=FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
        assert isinstance(result, StateEventsCommitted)
        after = repository._capture_published()
        assert after[0] is not before[0]
        assert after[1] != before[1]
        assert repository.financial_digest() == current.publication._store.head_digest()
        latest = repository.read(RiskBook.LIVE)
        assert latest is not None
        assert latest.stamp == result.after
        assert isinstance(repository.commit_state_events(unit), Stale)
        assert repository.is_durable()


def test_failed_actual_full_transaction_does_not_publish_candidate_metadata(tmp_path: Path) -> None:
    with native_case(tmp_path) as current:
        repository = current.publication.repository
        owner = current.runtime.journal.owner
        unit = restored_data(current, current.publication)
        before = repository._capture_published()
        snapshot = repository.financial_snapshot()
        owner.call(
            lambda writer: writer.execute(
                "CREATE TRIGGER synthetic_metadata_failure BEFORE INSERT ON risk_publication "
                "BEGIN SELECT RAISE(ABORT,'synthetic metadata failure'); END"
            )
        )
        try:
            with pytest.raises(AuditWriteError):
                repository.commit_state_events(unit)
            assert repository._capture_published() == before
            assert repository.financial_snapshot() == snapshot
            assert repository.is_durable()
        finally:
            owner.call(lambda writer: writer.execute("DROP TRIGGER synthetic_metadata_failure"))


def test_actual_clock_invalidation_installs_new_root_with_same_finalized_financial_digest(
    tmp_path: Path,
) -> None:
    with native_case(tmp_path) as current:
        repository = current.publication.repository
        before, digest = repository._capture_published()
        invalidated = repository.clock_source().invalidate()
        after, retained = repository._capture_published()
        assert after is not before
        assert after.clock is not before.clock
        assert after.books is before.books
        assert after.market is before.market
        assert repository.clock_source().capture() == invalidated
        assert invalidated.snapshot.invalidated is True
        assert retained == digest == current.publication._store.head_digest()


def test_metadata_is_detached_and_external_real_full_winner_still_refuses_stale_owner(
    tmp_path: Path,
) -> None:
    with native_case(tmp_path) as current:
        repository = current.publication.repository
        before = repository._capture_published()
        detached = repository.read(RiskBook.LIVE)
        assert detached is not None
        detached.states[0].__dict__["status"] = StateStatus.RESTORED
        latest = repository.read(RiskBook.LIVE)
        assert latest is not None
        assert latest.states[0].status is StateStatus.UNRESTORED
        unit = restored_data(current, current.publication)
        other = DurableRiskPublication(
            current.runtime.journal.owner,
            states=(current.state,),
            ledgers=(empty_ledger(RiskBook.LIVE),),
            clock_config=current.configuration,
        )
        assert isinstance(
            other.repository.commit_state_events(restored_data(current, other)),
            StateEventsCommitted,
        )
        assert repository._capture_published() == before
        assert repository.financial_digest() != other.repository.financial_digest()
        with pytest.raises(AuditWriteError, match="not current"):
            repository.is_durable()
        with pytest.raises(AuditWriteError):
            repository.commit_state_events(unit)
        assert repository._capture_published() == before
