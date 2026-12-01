"""Real service/FD/market composition with declared DATA, no native charter claim."""

from __future__ import annotations

import asyncio
import os
from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import TYPE_CHECKING

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.brain.short_paths import tmp_path as tmp_path  # noqa: PLC0414 -- Actual private short Unix-socket fixture.
from tests.unit.brain.test_pack_builder import COUNTS
from tests.unit.config.support import valid_bootstrap
from tests.unit.marketdata.hubrig import make_hub
from trader.agent.brain.journal import BrainJournal
from trader.agent.brain.pack import PackPolicy
from trader.agent.brain.providers_state import provider_state_digest
from trader.agent.brain.runtime import BrainRuntime
from trader.config.secret_scan import looks_like_prompt_secret
from trader.config.settings import build_settings
from trader.marketdata.events import MarketEvent, MarketEventKind
from trader.sys.service.brain import BrainService
from trader.sys.service.brain_admin import SettingsFile, snapshot
from trader.sys.service.brain_packs import PackStore, PackStoreError
from trader.sys.service.server import BRAIN_PARENT_MODE, BrainServer

if TYPE_CHECKING:
    from collections.abc import AsyncIterator
    from pathlib import Path

    from tests.unit.marketdata.hubrig import HubRig


WAIT_S = FUNCTIONAL_JOURNAL_WAIT_MS / 1000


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


def test_owned_market_task_io_failure_survives_service_close_and_all_cleanup(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def run() -> None:
        async with service_world(tmp_path) as given:
            service = given.service
            service.bind_market(
                given.hub.hub, PackPolicy(COUNTS), given.hub.parts.clock_service.exchange_time
            )
            cycle = service._cycle
            assert cycle is not None
            failure = OSError("declared market notification IO failure")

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
            with pytest.raises(OSError, match="declared market notification IO failure") as closed:
                await service.close()
            assert closed.value is failure
            assert service.server.closing
            assert service.runtime._closed
            assert service._packs is not None
            with pytest.raises(PackStoreError):
                service._packs.get("f" * 64)

    asyncio.run(run())
