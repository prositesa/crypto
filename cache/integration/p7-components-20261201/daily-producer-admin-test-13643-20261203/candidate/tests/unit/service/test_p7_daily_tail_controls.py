"""Actual Daily prefix/config/fatal-task controls; no native authority or runtime claim."""

from __future__ import annotations

import asyncio
import os
from contextlib import asynccontextmanager, contextmanager
from dataclasses import dataclass
from typing import TYPE_CHECKING

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.brain import record_builders as source
from tests.unit.brain.short_paths import tmp_path as tmp_path  # noqa: PLC0414 -- Original short Unix-socket fixture.
from tests.unit.brain.test_pack_builder import COUNTS
from tests.unit.config.support import valid_bootstrap
from tests.unit.marketdata.hubrig import make_hub
from tests.unit.service.test_p7_daily_production import (
    DUE_NS,
    ClockData,
    append_later_forecast,
    directories,
    seed_forecast,
)
from trader.agent.brain.journal import BrainJournal
from trader.agent.brain.pack import PackPolicy
from trader.agent.brain.providers_state import provider_state_digest
from trader.agent.brain.runtime import BrainRuntime, CoreInvocationProducer, RuntimeRefusedError
from trader.config.secret_scan import looks_like_prompt_secret
from trader.config.settings import build_settings
from trader.marketdata.events import MarketEvent, MarketEventKind
from trader.marketdata.feeds import FeedClosedError
from trader.sys.service.brain import BrainService
from trader.sys.service.brain_account_context import AccountContextPublisher
from trader.sys.service.brain_admin import BrainAdmin, SettingsFile, SettingsRefusedError, snapshot
from trader.sys.service.brain_canary import HumanCanaryOwner
from trader.sys.service.brain_canary_schedule import AutomaticCanaryOwner
from trader.sys.service.brain_packs import PackStore, PackStoreError
from trader.sys.service.brain_snapshots import production_daily_snapshots
from trader.sys.service.server import BRAIN_PARENT_MODE, BrainServer
from trader_domain.clock import ManualClock

if TYPE_CHECKING:
    from collections.abc import AsyncIterator, Iterator
    from pathlib import Path

    from trader.agent.brain.daily_snapshots import DailySnapshots
    from trader.marketdata.events import EventSubscription
    from trader.sys.service.brain_account_context import ContextIdentity
    from trader_domain.brain_records import JournalEntry


@dataclass
class DailyWorld:
    journal: BrainJournal
    clock: ManualClock
    packs: PackStore
    files: SettingsFile
    daily: DailySnapshots


@contextmanager
def daily_world(tmp_path: Path, *, forecast: bool = False) -> Iterator[DailyWorld]:
    journal_dir, settings_dir, packs_dir = directories(tmp_path)
    clock = ManualClock(source.AT_NS)
    base = build_settings(valid_bootstrap())
    policy, models = snapshot(base)
    with BrainJournal.open(journal_dir, clock, state_digest=provider_state_digest) as journal:
        runtime = BrainRuntime(
            journal,
            clock,
            policy,
            {},
            models,
            prompt_guard=looks_like_prompt_secret,
            charter_hash=None,
        )
        packs, files = PackStore(packs_dir), SettingsFile(settings_dir, journal, base)
        try:
            if forecast:
                seed_forecast(journal, clock, packs)
            clock.advance_ns(DUE_NS - clock.now_utc_ns())
            yield DailyWorld(
                journal,
                clock,
                packs,
                files,
                production_daily_snapshots(runtime, files, packs, ClockData(clock)),
            )
        finally:
            files.close()
            packs.close()


def test_complete_day_reads_only_verified_tail_and_reuses_the_one_index(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with daily_world(tmp_path, forecast=True) as given:
        completed = given.daily.tick()
        assert completed.state == "COMPLETE"
        entries, index = given.daily.books.daily_source()
        initial_count = len(entries)
        initial_tip = entries[-1].record_hash
        tail = given.journal.tail_from
        observed: list[tuple[int, str, int]] = []

        def traced_tail(count: int, tip: str) -> tuple[tuple[JournalEntry, ...], int, str]:
            result = tail(count, tip)
            observed.append((count, tip, len(result[0])))
            return result

        def no_whole_history() -> None:
            raise AssertionError("completed Daily repeated whole-history work")

        monkeypatch.setattr(given.journal, "replay", no_whole_history)
        monkeypatch.setattr(index, "batches", no_whole_history)
        monkeypatch.setattr(given.journal, "tail_from", traced_tail)
        assert given.daily.tick() == completed
        assert observed == [(initial_count, initial_tip, 0)]
        append_later_forecast(given.journal, given.clock, given.packs)
        assert given.daily.tick().plan_record_hash == completed.plan_record_hash
        assert observed[-1][0] == initial_count
        assert observed[-1][2] == len(entries) - initial_count
        assert observed[-1][2] > 0
        same_entries, same_index = given.daily.books.daily_source()
        assert same_entries is entries
        assert same_index is index


@pytest.mark.parametrize("fault", ["closed", "read"])
def test_local_settings_refusal_is_typed_hold_with_its_original_cause(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, fault: str
) -> None:
    with daily_world(tmp_path) as given:
        failure = OSError("declared local settings read failure")
        if fault == "closed":
            given.files.close()
        else:

            def unreadable() -> None:
                raise failure

            monkeypatch.setattr(given.files, "_read", unreadable)
        result = given.daily.tick()
        assert result.state == "HOLD"
        assert result.reason == "DAILY_SETTINGS_UNAVAILABLE"
        refused = given.daily.last_refusal
        assert refused is not None
        if fault == "closed":
            assert isinstance(refused.__cause__, SettingsRefusedError)
        else:
            assert refused.__cause__ is failure
        assert not given.journal.broken
        assert given.journal.replay() == ()


def test_pack_store_debt_is_fatal_and_never_a_local_settings_hold(tmp_path: Path) -> None:
    with daily_world(tmp_path, forecast=True) as given:
        before = given.journal.replay()
        given.packs.close()
        with pytest.raises(PackStoreError):
            given.daily.tick()
        assert given.daily.last_refusal is None
        assert not given.journal.broken
        assert given.journal.replay() == before


class ServiceLog:
    def emit(self, event: str, **fields: str | int | None) -> None:
        del event, fields


@pytest.mark.parametrize("cleanup_failure", [False, True])
def test_completed_market_fault_surfaces_after_all_original_cleanup(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, cleanup_failure: bool
) -> None:
    async def run() -> None:
        hub = make_hub()
        base = build_settings(valid_bootstrap())
        policy, models = snapshot(base)
        journal_dir, settings_dir, packs_dir = directories(tmp_path)
        endpoint = tmp_path / "endpoint"
        endpoint.mkdir(mode=BRAIN_PARENT_MODE)
        endpoint.chmod(BRAIN_PARENT_MODE)
        with BrainJournal.open(
            journal_dir, hub.clock, state_digest=provider_state_digest
        ) as journal:
            runtime = BrainRuntime(
                journal,
                hub.clock,
                policy,
                {},
                models,
                prompt_guard=looks_like_prompt_secret,
                charter_hash=None,
            )
            packs, files = PackStore(packs_dir), SettingsFile(settings_dir, journal, base)
            service = BrainService(
                runtime,
                BrainServer(runtime, path=endpoint / "brain.sock", socket_gid=os.getegid()),
                journal,
                ServiceLog(),
                packs=packs,
                settings_file=files,
            )
            try:
                service.bind_market(
                    hub.hub, PackPolicy(COUNTS), hub.parts.clock_service.exchange_time
                )
                await service.start()
                cycle, task = service._cycle, service._event_task
                assert cycle is not None
                assert task is not None
                failure = OSError("declared original market notification failure")
                cleanup = OSError("declared completed Runtime cleanup failure")

                def failed_wake() -> None:
                    raise failure

                monkeypatch.setattr(cycle, "wake", failed_wake)
                if cleanup_failure:
                    original_close = runtime.close

                    async def completed_then_failed() -> None:
                        await original_close()
                        raise cleanup

                    monkeypatch.setattr(runtime, "close", completed_then_failed)
                hub.hub._broker.publish(
                    MarketEvent(
                        kind=MarketEventKind.INVALIDATED,
                        as_of_mono_ns=hub.clock.monotonic_ns(),
                        detail="public-daily-fault-control",
                    )
                )
                with pytest.raises(
                    OSError, match="declared original market notification failure"
                ) as observed:
                    await asyncio.wait_for(asyncio.shield(task), FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
                assert observed.value is failure
                with pytest.raises(
                    OSError, match="declared original market notification failure"
                ) as retired:
                    await service.close()
                assert retired.value is failure
                if cleanup_failure:
                    assert retired.value.__cause__ is cleanup
                assert runtime._closed
                assert service.server.closing
                with pytest.raises(PackStoreError):
                    packs.get("f" * 64)
            finally:
                await service.close()
                files.close()

    asyncio.run(run())


@asynccontextmanager
async def original_service_world(tmp_path: Path) -> AsyncIterator[BrainService]:
    hub = make_hub()
    base = build_settings(valid_bootstrap())
    policy, models = snapshot(base)
    journal_dir, settings_dir, packs_dir = directories(tmp_path)
    endpoint = tmp_path / "endpoint"
    endpoint.mkdir(mode=BRAIN_PARENT_MODE)
    endpoint.chmod(BRAIN_PARENT_MODE)
    with BrainJournal.open(journal_dir, hub.clock, state_digest=provider_state_digest) as journal:
        runtime = BrainRuntime(
            journal,
            hub.clock,
            policy,
            {},
            models,
            prompt_guard=looks_like_prompt_secret,
            charter_hash=None,
        )
        packs, files = PackStore(packs_dir), SettingsFile(settings_dir, journal, base)
        service = BrainService(
            runtime,
            BrainServer(runtime, path=endpoint / "brain.sock", socket_gid=os.getegid()),
            journal,
            ServiceLog(),
            packs=packs,
            settings_file=files,
        )
        service.bind_market(hub.hub, PackPolicy(COUNTS), hub.parts.clock_service.exchange_time)
        try:
            yield service
        finally:
            try:
                await service.close()
            finally:
                files.close()
                packs.close()


def require_original_failure_and_cancellation(
    group: BaseExceptionGroup[BaseException], failure: OSError
) -> None:
    assert group.message == "CLEANUP_AND_CANCELLATION"
    assert len(group.exceptions) == 2
    actual_failure, cancellation = group.exceptions
    assert actual_failure is failure
    assert isinstance(cancellation, asyncio.CancelledError)


class OriginalMarketRead:
    """Gate the actual subscription read's physical cleanup, never its result facts."""

    def __init__(self, events: EventSubscription) -> None:
        self._get = events.get
        self.reading, self.cleanup_started = asyncio.Event(), asyncio.Event()
        self.release, self.finished = asyncio.Event(), asyncio.Event()
        self.interrupted, self.cancellation_requested = asyncio.Event(), asyncio.Event()
        self.failure = OSError("declared original market read cleanup failure")
        self.waiter: asyncio.Task[None] | None = None

    async def get(self) -> MarketEvent:
        self.reading.set()
        try:
            return await self._get()
        except (asyncio.CancelledError, FeedClosedError):
            self.cleanup_started.set()
            try:
                await self.release.wait()
            except asyncio.CancelledError:
                self.interrupted.set()
                raise
            self.finished.set()
            raise self.failure from None

    def cancel_waiter(self, _completed: asyncio.Task[None]) -> None:
        self.cancellation_requested.set()
        assert self.waiter is not None
        self.waiter.cancel()


def test_caller_cancel_at_market_terminal_delivery_retains_fault_and_full_cleanup(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def run() -> None:
        async with original_service_world(tmp_path) as service:
            events = service._events
            assert events is not None
            gate = OriginalMarketRead(events)
            monkeypatch.setattr(events, "get", gate.get)
            try:
                await service.start()
                task = service._event_task
                assert task is not None
                await asyncio.wait_for(gate.reading.wait(), FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
                # Register before the real join's result callback: the fatal
                # task is done when the original caller cancellation arrives.
                task.add_done_callback(gate.cancel_waiter)
                gate.waiter = asyncio.create_task(service.close())
                await asyncio.wait_for(
                    gate.cleanup_started.wait(), FUNCTIONAL_JOURNAL_WAIT_MS / 1000
                )
                assert not gate.waiter.done()
                gate.release.set()
                with pytest.raises(
                    BaseExceptionGroup, match="CLEANUP_AND_CANCELLATION"
                ) as observed:
                    await asyncio.wait_for(
                        asyncio.shield(gate.waiter), FUNCTIONAL_JOURNAL_WAIT_MS / 1000
                    )
                require_original_failure_and_cancellation(observed.value, gate.failure)
                assert gate.cancellation_requested.is_set()
                assert gate.finished.is_set()
                assert not gate.interrupted.is_set()
                assert task.done()
                assert not task.cancelled()
                assert task.exception() is gate.failure
                assert service.runtime._closed
                assert service.server.closing
                assert service._packs is not None
                with pytest.raises(PackStoreError):
                    service._packs.get("f" * 64)
            finally:
                gate.release.set()
                if gate.waiter is not None and not gate.waiter.done():
                    try:
                        await asyncio.wait_for(
                            asyncio.shield(gate.waiter), FUNCTIONAL_JOURNAL_WAIT_MS / 1000
                        )
                    except BaseExceptionGroup as duplicate:
                        require_original_failure_and_cancellation(duplicate, gate.failure)

    asyncio.run(run())


class UnavailableContextIdentity:
    """The real context read port is unavailable; it supplies no boot/native approval."""

    def measure(self) -> ContextIdentity:
        raise RuntimeRefusedError("ACCOUNT_CONTEXT_UNAVAILABLE")


@asynccontextmanager
async def original_canary_service_world(
    tmp_path: Path,
) -> AsyncIterator[tuple[BrainService, AutomaticCanaryOwner]]:
    hub = make_hub()
    base = build_settings(valid_bootstrap())
    policy, models = snapshot(base)
    journal_dir, settings_dir, packs_dir = directories(tmp_path)
    endpoint = tmp_path / "endpoint"
    endpoint.mkdir(mode=BRAIN_PARENT_MODE)
    endpoint.chmod(BRAIN_PARENT_MODE)
    with BrainJournal.open(journal_dir, hub.clock, state_digest=provider_state_digest) as journal:
        runtime = BrainRuntime(
            journal,
            hub.clock,
            policy,
            {},
            models,
            prompt_guard=looks_like_prompt_secret,
            charter_hash=None,
        )
        packs, files = PackStore(packs_dir), SettingsFile(settings_dir, journal, base)
        contexts = AccountContextPublisher(journal, hub.clock, UnavailableContextIdentity())
        runtime.bind_login_contexts(contexts)
        runtime.bind_status_contexts(contexts)
        producer = CoreInvocationProducer(journal, hub.clock, publisher=contexts)
        runtime.bind_invocations(producer)
        admin = BrainAdmin(base, runtime, files, contexts=contexts)
        human = HumanCanaryOwner(runtime, files, contexts, producer)
        admin.bind_canary(human)
        automatic = AutomaticCanaryOwner(human)
        admin.bind_canary_event(automatic.event)
        service = BrainService(
            runtime,
            BrainServer(runtime, path=endpoint / "brain.sock", socket_gid=os.getegid()),
            journal,
            ServiceLog(),
            packs=packs,
            settings_file=files,
            canary_owner=human,
            canary_schedule=automatic,
            admin=admin,
        )
        service.bind_market(hub.hub, PackPolicy(COUNTS), hub.parts.clock_service.exchange_time)
        try:
            yield service, automatic
        finally:
            try:
                await service.close()
            finally:
                files.close()
                packs.close()


def test_actual_canary_market_and_component_failures_all_survive_original_cleanup(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def run() -> None:
        async with original_canary_service_world(tmp_path) as (service, automatic):
            events = service._events
            assert events is not None
            gate = OriginalMarketRead(events)
            canary = OSError("declared completed original canary close failure")
            component = OSError("declared completed original Runtime close failure")
            canary_finished = asyncio.Event()
            monkeypatch.setattr(events, "get", gate.get)
            try:
                await service.start()
                task = service._event_task
                assert task is not None
                await asyncio.wait_for(gate.reading.wait(), FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
                events.close()
                await asyncio.wait_for(
                    gate.cleanup_started.wait(), FUNCTIONAL_JOURNAL_WAIT_MS / 1000
                )
                gate.release.set()
                with pytest.raises(
                    OSError, match="declared original market read cleanup failure"
                ) as market:
                    await asyncio.wait_for(asyncio.shield(task), FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
                assert market.value is gate.failure
                canary_close = AutomaticCanaryOwner.close
                component_close = service.runtime.close

                async def closed_canary_then_failed(owner: AutomaticCanaryOwner) -> None:
                    await canary_close(owner)
                    canary_finished.set()
                    raise canary

                async def closed_component_then_failed() -> None:
                    await component_close()
                    raise component

                monkeypatch.setattr(AutomaticCanaryOwner, "close", closed_canary_then_failed)
                monkeypatch.setattr(service.runtime, "close", closed_component_then_failed)
                with pytest.raises(BaseExceptionGroup, match="BRAIN_CLOSE_FAILURES") as observed:
                    await service.close()
                assert observed.value.exceptions == (canary, gate.failure)
                assert observed.value.__cause__ is component
                assert canary_finished.is_set()
                assert automatic._task is None
                assert gate.finished.is_set()
                assert service.runtime._closed
                assert service.server.closing
                assert service._packs is not None
                with pytest.raises(PackStoreError):
                    service._packs.get("f" * 64)
            finally:
                gate.release.set()

    asyncio.run(run())
