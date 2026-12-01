"""Real service/FD/market composition with declared DATA, no native charter claim."""

from __future__ import annotations

import asyncio
import os
from contextlib import asynccontextmanager
from dataclasses import dataclass
from decimal import Decimal
from typing import TYPE_CHECKING

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.brain.short_paths import tmp_path as tmp_path  # noqa: PLC0414 -- Actual private short Unix-socket fixture.
from tests.unit.brain.test_admin import request
from tests.unit.brain.test_original_timing_runtime import Observations
from tests.unit.brain.test_pack_builder import COUNTS
from tests.unit.config.support import valid_bootstrap
from tests.unit.marketdata.hubrig import make_hub
from trader.agent.brain.journal import BrainJournal
from trader.agent.brain.pack import PackPolicy
from trader.agent.brain.providers_state import provider_state_digest
from trader.agent.brain.runtime import BrainRuntime
from trader.agent.brain.scores import ScorePolicy
from trader.config.secret_scan import looks_like_prompt_secret
from trader.config.settings import build_settings
from trader.marketdata.events import MarketEvent, MarketEventKind
from trader.sys.service.brain import BrainService
from trader.sys.service.brain_account_context import AccountContextPublisher, ContextIdentity
from trader.sys.service.brain_admin import BrainAdmin, SettingsFile, SettingsRefusedError, snapshot
from trader.sys.service.brain_packs import PackStore, PackStoreError
from trader.sys.service.brain_snapshots import daily_score_policy, production_daily_snapshots
from trader.sys.service.brain_status_listener import BrainStatusListener
from trader.sys.service.server import BRAIN_PARENT_MODE, REQUEST_TIMEOUT_S, BrainServer
from trader_domain import brain_adminwire as aw
from trader_domain.brain_records import DailySnapshotPlannedRecord
from trader_domain.brain_weights import DEFAULT_PARENT, WeightPolicy
from trader_domain.clock import NS_PER_MS, NS_PER_S, ClockOffsetUnavailableError

if TYPE_CHECKING:
    from collections.abc import AsyncIterator
    from pathlib import Path

    from tests.unit.marketdata.hubrig import HubRig
    from trader_domain.clock import OffsetEstimate


WAIT_S = FUNCTIONAL_JOURNAL_WAIT_MS / 1000
DAY_NS = 86_400 * NS_PER_S


class Log:
    def emit(self, event: str, **fields: str | int | None) -> None:
        del event, fields


@dataclass
class ServiceWorld:
    service: BrainService
    hub: HubRig


@asynccontextmanager
async def service_world(tmp_path: Path) -> AsyncIterator[ServiceWorld]:
    hub = make_hub()
    base = build_settings(valid_bootstrap())
    policy, models = snapshot(base)
    journal_dir, settings_dir, pack_dir, endpoint = (
        tmp_path / "journal",
        tmp_path / "settings",
        tmp_path / "packs",
        tmp_path / "endpoint",
    )
    for path in (journal_dir, settings_dir, pack_dir):
        path.mkdir(mode=0o700)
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
        packs = PackStore(pack_dir)
        files = SettingsFile(settings_dir, journal, base)
        service = BrainService(
            runtime,
            BrainServer(runtime, path=endpoint / "brain.sock", socket_gid=os.getegid()),
            journal,
            Log(),
            packs=packs,
            settings_file=files,
        )
        try:
            yield ServiceWorld(service, hub)
        finally:
            try:
                await service.close()
            finally:
                files.close()  # This fixture supplies no BrainAdmin owner to close its file.


def test_start_then_actual_market_bind_while_idle_retains_the_same_owned_clock(
    tmp_path: Path,
) -> None:
    async def run() -> None:
        async with service_world(tmp_path) as given:
            service = given.service
            await service.start()
            assert service.runtime.forecast_routes() == ()  # No invented charter or provider owner.
            assert service.runtime.journal.replay() == ()
            service.bind_market(
                given.hub.hub, PackPolicy(COUNTS), given.hub.parts.clock_service.exchange_time
            )
            assert service.runtime.observe_timing().observation is not None
            assert service._event_task is not None

    asyncio.run(run())


class UnitObservedTime(Observations):
    """Declared offset DATA on the same actual ManualClock, no native time authority."""

    def estimate(self) -> OffsetEstimate:
        return self.observe().point.estimate

    def corrected_utc_ns(self) -> int:
        point = self.observe().point
        if not point.estimate.usable_for_signing or point.estimate.offset_ns is None:
            raise ClockOffsetUnavailableError
        return point.host_utc_ns + point.estimate.offset_ns

    def signing_timestamp_ms(self) -> int:
        return self.corrected_utc_ns() // NS_PER_MS


def configured_policy(given: ServiceWorld) -> ScorePolicy:
    files = given.service._settings_file
    assert files is not None
    controller = BrainAdmin(files._base, given.service.runtime, files)
    reply = controller.handle(
        request(
            files,
            changes=(
                aw.SettingChangeV2(key="ai.early.cadence_s", value=1200),
                aw.SettingChangeV2(key="ensemble.weights.min_n_eff", value=200),
                aw.SettingChangeV2(key="ensemble.weights.shrink_n0", value=400),
                aw.SettingChangeV2(key="ensemble.weights.half_life_days", value=42),
                aw.SettingChangeV2(key="ensemble.weights.step_cap", value="0.12"),
                aw.SettingChangeV2(key="ensemble.local.weight_cap", value="0.20"),
                aw.SettingChangeV2(key="ensemble.pool.w_clim_initial", value="0.35"),
            ),
        )
    )
    assert isinstance(reply, aw.AdminStateV2)
    return ScorePolicy(
        1200,
        WeightPolicy(200, 400, 42, Decimal("0.12"), Decimal("0.20"), Decimal("0.35")),
        DEFAULT_PARENT,
    )


def test_actual_human_settings_supply_the_full_daily_factory_policy(tmp_path: Path) -> None:
    async def run() -> None:
        async with service_world(tmp_path) as given:
            expected = configured_policy(given)
            files, packs = given.service._settings_file, given.service._packs
            assert files is not None
            assert packs is not None
            assert daily_score_policy(files) == expected
            daily = production_daily_snapshots(
                given.service.runtime, files, packs, UnitObservedTime(given.hub.clock)
            )
            result = daily.tick()
            assert result.state == "COMPLETE"
            plan = next(
                entry.record
                for entry in given.service.runtime.journal.replay()
                if isinstance(entry.record, DailySnapshotPlannedRecord)
            )
            assert plan.policy.cadence_s == expected.cadence_s
            assert plan.policy.parent == expected.parent
            assert plan.policy.weights.to_policy() == expected.weights
            files.close()
            with pytest.raises(SettingsRefusedError):
                daily_score_policy(files)

    asyncio.run(run())


@pytest.mark.parametrize("late_bind", [False, True])
def test_service_daily_tick_precedes_cycle_start_and_wake_and_runs_once_per_due_day(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, late_bind: bool
) -> None:
    async def run() -> None:
        async with service_world(tmp_path) as given:
            service = given.service
            exchange = UnitObservedTime(given.hub.clock, offset_ns=17 * NS_PER_MS)
            if late_bind:
                await service.start()
            service.bind_market(given.hub.hub, PackPolicy(COUNTS), exchange)
            cycle = service._cycle
            assert cycle is not None
            started, woke = asyncio.Event(), asyncio.Event()
            original_start, original_wake = cycle.start, cycle.wake

            async def traced_start() -> None:
                assert service.daily_snapshot_result is not None
                assert service.daily_snapshot_result.state == "COMPLETE"
                await original_start()
                started.set()

            def traced_wake() -> None:
                assert service.daily_snapshot_result is not None
                assert (
                    service.daily_snapshot_result.utc_day == given.hub.clock.now_utc_ns() // DAY_NS
                )
                original_wake()
                woke.set()

            monkeypatch.setattr(cycle, "start", traced_start)
            monkeypatch.setattr(cycle, "wake", traced_wake)
            if not late_bind:
                await service.start()
            await asyncio.wait_for(started.wait(), WAIT_S)
            task = service._event_task
            first = service.daily_snapshot_result
            assert first is not None
            publish_notification(given)
            await asyncio.wait_for(woke.wait(), WAIT_S)
            assert service.daily_snapshot_result == first
            assert (
                sum(
                    isinstance(entry.record, DailySnapshotPlannedRecord)
                    for entry in service.runtime.journal.replay()
                )
                == 1
            )
            woke.clear()
            given.hub.clock.advance_ns(DAY_NS)
            publish_notification(given)
            await asyncio.wait_for(woke.wait(), WAIT_S)
            assert service.daily_snapshot_result is not None
            assert service.daily_snapshot_result.plan_record_hash != first.plan_record_hash
            assert (
                sum(
                    isinstance(entry.record, DailySnapshotPlannedRecord)
                    for entry in service.runtime.journal.replay()
                )
                == 2
            )
            assert service._event_task is task

    asyncio.run(run())


def publish_notification(given: ServiceWorld) -> None:
    assert (
        given.hub.hub._broker.publish(
            MarketEvent(
                kind=MarketEventKind.INVALIDATED,
                as_of_mono_ns=given.hub.clock.monotonic_ns(),
                detail="public-daily-service-control",
            )
        )
        == 1
    )


def test_service_unknown_clock_holds_without_host_fallback_then_fresh_event_publishes(
    tmp_path: Path,
) -> None:
    async def run() -> None:
        async with service_world(tmp_path) as given:
            service = given.service
            exchange = UnitObservedTime(given.hub.clock, unavailable=True)
            service.bind_market(given.hub.hub, PackPolicy(COUNTS), exchange)
            await service.start()
            assert service.daily_snapshot_result is not None
            assert service.daily_snapshot_result.reason == "DAILY_EXCHANGE_TIME_UNAVAILABLE"
            assert service.runtime.journal.replay() == ()
            cycle = service._cycle
            assert cycle is not None
            woke = asyncio.Event()
            original_wake = cycle.wake

            def traced_wake() -> None:
                original_wake()
                woke.set()

            monkeypatch = pytest.MonkeyPatch()
            try:
                monkeypatch.setattr(cycle, "wake", traced_wake)
                exchange.unavailable = False
                publish_notification(given)
                await asyncio.wait_for(woke.wait(), WAIT_S)
            finally:
                monkeypatch.undo()
            assert service.daily_snapshot_result is not None
            assert service.daily_snapshot_result.state == "COMPLETE"
            assert (
                service.daily_snapshot_result.as_of_ms == given.hub.clock.now_utc_ns() // NS_PER_MS
            )

    asyncio.run(run())


def test_owned_market_task_io_failure_survives_service_close_and_all_cleanup(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def run() -> None:
        failure = OSError("declared market notification IO failure")
        completed = False
        repeated: OSError | None = None
        try:
            async with service_world(tmp_path) as given:
                service = given.service
                service.bind_market(
                    given.hub.hub, PackPolicy(COUNTS), given.hub.parts.clock_service.exchange_time
                )
                cycle = service._cycle
                assert cycle is not None

                def failed_notification() -> None:
                    raise failure

                # Actual task/broker/lifetimes; only the notification's error is injected.
                monkeypatch.setattr(cycle, "wake", failed_notification)
                await service.start()
                task = service._event_task
                assert task is not None
                assert (
                    given.hub.hub._broker.publish(
                        MarketEvent(
                            kind=MarketEventKind.INVALIDATED,
                            as_of_mono_ns=given.hub.clock.monotonic_ns(),
                            detail="public-daily-service-control",
                        )
                    )
                    == 1
                )
                with pytest.raises(
                    OSError, match="declared market notification IO failure"
                ) as observed:
                    await asyncio.wait_for(asyncio.shield(task), WAIT_S)
                assert observed.value is failure
                with pytest.raises(
                    OSError, match="declared market notification IO failure"
                ) as closed:
                    await service.close()
                assert closed.value is failure
                assert service.server.closing
                assert service.runtime._closed
                assert service._packs is not None
                with pytest.raises(PackStoreError):
                    service._packs.get("f" * 64)
                completed = True
        except OSError as retired:
            if not completed or retired is not failure:
                raise
            repeated = retired
        assert completed
        assert repeated is failure

    asyncio.run(run())


@asynccontextmanager
async def market_failure_world(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> AsyncIterator[tuple[ServiceWorld, OSError]]:
    """Observe one real owned task fault before testing its service-close callers."""
    manager = service_world(tmp_path)
    given = await manager.__aenter__()
    service = given.service
    failure = OSError("declared retained market notification IO failure")
    try:
        service.bind_market(
            given.hub.hub, PackPolicy(COUNTS), given.hub.parts.clock_service.exchange_time
        )
        cycle = service._cycle
        assert cycle is not None

        def failed_notification() -> None:
            raise failure

        monkeypatch.setattr(cycle, "wake", failed_notification)
        await service.start()
        task = service._event_task
        assert task is not None
        publish_notification(given)
        with pytest.raises(
            OSError, match="declared retained market notification IO failure"
        ) as observed:
            await asyncio.wait_for(asyncio.shield(task), WAIT_S)
        assert observed.value is failure
        yield given, failure
    finally:
        try:
            await manager.__aexit__(None, None, None)
        except OSError as retired:
            # The controls observe this exact task error first. Fixture retirement
            # acknowledges only its duplicate, never an unrelated cleanup error.
            if retired is not failure:
                raise


def test_repeated_service_close_retains_the_same_observed_market_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def run() -> None:
        async with market_failure_world(tmp_path, monkeypatch) as (given, failure):
            for _ in range(2):
                with pytest.raises(
                    OSError, match="declared retained market notification IO failure"
                ) as retired:
                    await given.service.close()
                assert retired.value is failure
            assert given.service.server.closing
            assert given.service.runtime._closed

    asyncio.run(run())


@dataclass
class CleanupGate:
    entered: asyncio.Event
    release: asyncio.Event
    finished: asyncio.Event
    interrupted: asyncio.Event
    calls: int = 0


def gate_runtime_cleanup(service: BrainService, monkeypatch: pytest.MonkeyPatch) -> CleanupGate:
    gate = CleanupGate(asyncio.Event(), asyncio.Event(), asyncio.Event(), asyncio.Event())
    original_close = service.runtime.close

    async def gated_close() -> None:
        gate.calls += 1
        gate.entered.set()
        try:
            await gate.release.wait()
        except asyncio.CancelledError:
            gate.interrupted.set()
            raise
        await original_close()
        gate.finished.set()

    monkeypatch.setattr(service.runtime, "close", gated_close)
    return gate


async def retire_close_callers(
    service: BrainService,
    gate: CleanupGate,
    callers: list[asyncio.Task[None]],
    cancelled: asyncio.Task[None] | None,
    failure: OSError,
) -> None:
    gate.release.set()
    for caller in callers:
        try:
            await asyncio.wait_for(asyncio.shield(caller), WAIT_S)
        except OSError as retired:
            if retired is not failure:
                raise
        except asyncio.CancelledError:
            if caller is not cancelled:
                raise
        except BaseExceptionGroup as retired_group:
            if (
                caller is not cancelled
                or len(retired_group.exceptions) != 2
                or retired_group.exceptions[0] is not failure
                or not isinstance(retired_group.exceptions[1], asyncio.CancelledError)
            ):
                raise
    if not service.runtime._closed:
        # The original subject can lose admission ownership. Retire the actual
        # Runtime port only after the causal assertion has already failed.
        await asyncio.wait_for(service.runtime.close(), WAIT_S)


async def observe_cancelled_close(caller: asyncio.Task[None], failure: OSError) -> None:
    with pytest.raises(BaseExceptionGroup, match="CLEANUP_AND_CANCELLATION") as retired:
        await asyncio.wait_for(asyncio.shield(caller), WAIT_S)
    original_error, cancellation = retired.value.exceptions
    assert original_error is failure
    assert isinstance(cancellation, asyncio.CancelledError)


@pytest.mark.parametrize("cancel_caller", ["none", "initiator", "joiner"])
def test_service_close_joiners_retain_owned_cleanup_and_its_original_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, cancel_caller: str
) -> None:
    async def run() -> None:
        async with market_failure_world(tmp_path, monkeypatch) as (given, failure):
            service = given.service
            gate = gate_runtime_cleanup(service, monkeypatch)
            cancelled: asyncio.Task[None] | None = None
            first = asyncio.create_task(service.close())
            callers = [first]
            try:
                await asyncio.wait_for(gate.entered.wait(), WAIT_S)
                assert service._closed  # Admission is revoked before the blocked cleanup await.
                assert service.pack_builder is None
                server_before, runtime_before = service.server.closing, service.runtime._closed
                assert not server_before
                assert not runtime_before
                if cancel_caller == "initiator":
                    cancelled = first
                    first.cancel()
                joining = asyncio.Event()

                async def join_close() -> None:
                    joining.set()
                    await service.close()

                second = asyncio.create_task(join_close())
                callers.append(second)
                await asyncio.wait_for(joining.wait(), WAIT_S)
                assert not second.done()  # Acknowledgement cannot precede owned cleanup.
                if cancel_caller == "joiner":
                    cancelled = second
                    second.cancel()
                assert not gate.interrupted.is_set()
                assert not gate.finished.is_set()
                assert gate.calls == 1
                gate.release.set()
                for caller in callers:
                    if caller is cancelled:
                        continue
                    with pytest.raises(
                        OSError, match="declared retained market notification IO failure"
                    ) as retired:
                        await asyncio.wait_for(asyncio.shield(caller), WAIT_S)
                    assert retired.value is failure
                if cancelled is not None:
                    await observe_cancelled_close(cancelled, failure)
                assert gate.finished.is_set()
                assert not gate.interrupted.is_set()
                assert gate.calls == 1
                assert service.server.closing
                assert service.runtime._closed
            finally:
                await retire_close_callers(service, gate, callers, cancelled, failure)

    asyncio.run(run())


class IdentityReadData:
    """Declared read-port DATA, never native identity or charter approval."""

    def __init__(self) -> None:
        self.calls = 0

    def measure(self) -> ContextIdentity:
        self.calls += 1
        return ContextIdentity("01234567-0123-4567-89ab-0123456789ab", "kernel-global")


def test_context_identity_port_returns_same_publisher_reader_without_measuring(
    tmp_path: Path,
) -> None:
    async def run() -> None:
        absent = tmp_path / "absent"
        absent.mkdir(mode=0o700)
        async with service_world(absent) as given:
            assert given.service.context_identity_reader is None
        base = build_settings(valid_bootstrap())
        policy, models = snapshot(base)
        clock = make_hub().clock
        directory = tmp_path / "identity-journal"
        directory.mkdir(mode=0o700)
        with BrainJournal.open(directory, clock, state_digest=provider_state_digest) as journal:
            runtime = BrainRuntime(
                journal,
                clock,
                policy,
                {},
                models,
                prompt_guard=looks_like_prompt_secret,
                charter_hash=None,
            )
            identity = IdentityReadData()
            contexts = AccountContextPublisher(journal, clock, identity)
            runtime.bind_status_contexts(contexts)
            listener = BrainStatusListener(runtime, contexts, timeout_ms=REQUEST_TIMEOUT_S * 1000)
            service = BrainService(
                runtime,
                BrainServer(runtime, path=tmp_path / "identity.sock", socket_gid=os.getegid()),
                journal,
                Log(),
                status_listener=listener,
            )
            try:
                first, second = service.context_identity_reader, service.context_identity_reader
                assert first is identity
                assert second is first
                assert identity.calls == 0
                assert journal.replay() == ()
            finally:
                await service.close()

    asyncio.run(run())
