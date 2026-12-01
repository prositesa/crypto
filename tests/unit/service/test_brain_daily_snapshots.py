"""Real service/FD/market composition with declared DATA, no native charter claim."""

from __future__ import annotations

import asyncio
import os
from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import TYPE_CHECKING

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
from trader.sys.service.brain import BrainService
from trader.sys.service.brain_admin import SettingsFile, snapshot
from trader.sys.service.brain_packs import PackStore
from trader.sys.service.server import BRAIN_PARENT_MODE, BrainServer

if TYPE_CHECKING:
    from collections.abc import AsyncIterator
    from pathlib import Path

    from tests.unit.marketdata.hubrig import HubRig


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
