"""Actual Core socket/Store/fence lifetime mechanics; no native HUMAN grant."""

from __future__ import annotations

import asyncio
import os
from contextlib import contextmanager
from typing import TYPE_CHECKING

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.service.test_execution_store import configured
from tests.unit.service.test_server import FakePublicHub, health
from trader.store import core_database_settings
from trader.store.runtime import ExecutionStoreRuntime
from trader.sys.service.admin_composition import AdminServerFactory
from trader.sys.service.ollama_settings_root import CoreSettingsLifetime
from trader.sys.service.promotion_revocation import PromotionDrainHeldError
from trader.sys.service.server import CoreServer
from trader_domain.clock import ManualClock

if TYPE_CHECKING:
    from collections.abc import Iterator
    from pathlib import Path

    from trader.config.settings import Settings


@contextmanager
def _opened(tmp_path: Path) -> Iterator[tuple[ExecutionStoreRuntime, Settings]]:
    settings = configured(tmp_path)
    store = ExecutionStoreRuntime(
        ManualClock(1_800_000_000_000_000_000), journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS
    )
    try:
        store.open_writer(
            core_database_settings(settings.bootstrap.data_path()), wait_for_dead_holder=True
        )
        yield store, settings
    finally:
        store.close()


@pytest.mark.asyncio
async def test_factory_lends_one_original_root_owner_and_borrows_store(tmp_path: Path) -> None:
    with _opened(tmp_path) as (store, settings):
        writer = store.outbox.owner
        before = writer.call(lambda connection: connection.query("SELECT COUNT(*) FROM config"))
        factory = AdminServerFactory(store, settings=settings)
        owner = factory.settings_owner
        assert owner is not None
        assert factory.settings_owner is owner
        assert owner.revocations.clock is store.clock
        assert owner.capture is None  # Presence of the Root owner authenticates no settings.
        assert (
            writer.call(lambda connection: connection.query("SELECT COUNT(*) FROM config"))
            == before
        )
        await factory.reap()
        assert owner.revocations.physically_retired
        assert store.outbox.owner is writer
        assert writer.call(lambda connection: connection.query("SELECT 1")) == [(1,)]


@pytest.mark.asyncio
async def test_shared_fence_cannot_retire_before_original_core_socket_channels(
    tmp_path: Path,
) -> None:
    with _opened(tmp_path) as (store, settings):
        owner = CoreSettingsLifetime(store, settings.bootstrap)
        await asyncio.to_thread(owner.attach_native)
        core = CoreServer(
            FakePublicHub(), health, path=tmp_path / "core.sock", socket_gid=os.getgid()
        )
        owner.bind_core(core)
        try:
            await core.start()
            with pytest.raises(RuntimeError, match="CORE_CHANNELS_NOT_RETIRED"):
                await owner.reap()
            assert not owner.revocations.physically_retired
            assert (tmp_path / "core.sock").is_socket()
            await core.close()
            await owner.reap()
            assert owner.revocations.physically_retired
            assert not (tmp_path / "core.sock").exists()
            assert store.outbox.owner.call(lambda writer: writer.query("SELECT 1")) == [(1,)]
        finally:
            await core.close()
            await owner.reap()


@pytest.mark.asyncio
async def test_actual_fence_failure_is_retained_after_all_owned_effects_join(
    tmp_path: Path,
) -> None:
    with _opened(tmp_path) as (store, settings):
        owner = CoreSettingsLifetime(store, settings.bootstrap)
        entered, held = asyncio.Event(), asyncio.Event()
        original = OSError("unit-native-effect-cleanup")

        async def actual_effect() -> None:
            lease = owner.revocations.admit("unit-reducing-lifetime", custody_revision=1)
            try:
                entered.set()
                await held.wait()
            except asyncio.CancelledError:
                raise original from None
            finally:
                lease.close()

        effect = asyncio.create_task(actual_effect())
        try:
            async with asyncio.timeout(FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
                await entered.wait()
            with pytest.raises(PromotionDrainHeldError) as closed:
                await owner.reap()
            assert effect.done()
            assert owner.revocations.physically_retired
            assert owner.terminal_retirement_error(closed.value)
            assert closed.value.__cause__ is original
            assert not owner.terminal_retirement_error(OSError("other-owner"))
            with pytest.raises(PromotionDrainHeldError) as joined:
                await owner.reap()
            assert joined.value is closed.value
            assert store.outbox.owner.call(lambda writer: writer.query("SELECT 1")) == [(1,)]
        finally:
            held.set()
            outcomes = await asyncio.gather(effect, return_exceptions=True)
            assert outcomes == [original]
