"""Actual Store/Writer registration controls; no HUMAN or native peer is fabricated."""

from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from trader.store.runtime import ExecutionStoreRuntime
from trader.sys.service.ollama_settings_registration import NativeOllamaSettingsRegistration
from trader.sys.service.ollama_settings_session import SettingsSessionRefusedError
from trader.sys.service.promotion_revocation import PromotionRevocationFence
from trader_domain.clock import ManualClock

if TYPE_CHECKING:
    from collections.abc import Iterator

    from trader.store import DatabaseSettings


@pytest.fixture
def settings_runtime(
    clock: ManualClock, core_settings: DatabaseSettings
) -> Iterator[ExecutionStoreRuntime]:
    runtime = ExecutionStoreRuntime(clock, journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    try:
        runtime.open_writer(core_settings, wait_for_dead_holder=True)
        yield runtime
    finally:
        runtime.close()


def test_registration_uses_existing_writer_without_creating_configuration(
    settings_runtime: ExecutionStoreRuntime,
) -> None:
    native = settings_runtime.outbox.owner
    fence = PromotionRevocationFence(settings_runtime.clock)
    registration = NativeOllamaSettingsRegistration.open(settings_runtime, fence)
    registration.require_current()
    assert registration.owner is native
    assert registration.revocations is fence
    assert native.call(lambda writer: writer.query("SELECT COUNT(*) FROM config")) == [(0,)]
    registration.stop_admission()
    registration.require_quiescent()
    with pytest.raises(SettingsSessionRefusedError):
        registration.require_current()
    assert settings_runtime.outbox.owner is native
    assert native.call(lambda writer: writer.query("SELECT 1")) == [(1,)]


def test_registration_requires_same_original_clock(settings_runtime: ExecutionStoreRuntime) -> None:
    different = PromotionRevocationFence(ManualClock(settings_runtime.clock.now_utc_ns()))
    with pytest.raises(SettingsSessionRefusedError):
        NativeOllamaSettingsRegistration.open(settings_runtime, different)
    assert settings_runtime.outbox.owner.call(
        lambda writer: writer.query("SELECT COUNT(*) FROM config")
    ) == [(0,)]


def test_original_store_retirement_revokes_registration(
    settings_runtime: ExecutionStoreRuntime,
) -> None:
    registration = NativeOllamaSettingsRegistration.open(
        settings_runtime, PromotionRevocationFence(settings_runtime.clock)
    )
    settings_runtime.close()
    with pytest.raises(SettingsSessionRefusedError):
        registration.require_current()


@pytest.mark.asyncio
async def test_registration_constructor_never_blocks_event_loop_with_startup_io(
    settings_runtime: ExecutionStoreRuntime,
) -> None:
    with pytest.raises(SettingsSessionRefusedError):
        NativeOllamaSettingsRegistration.open(
            settings_runtime, PromotionRevocationFence(settings_runtime.clock)
        )


@pytest.mark.asyncio
async def test_registration_retirement_never_closes_borrowed_reducing_fence(
    settings_runtime: ExecutionStoreRuntime,
) -> None:
    fence = PromotionRevocationFence(settings_runtime.clock)
    registration = await asyncio.to_thread(
        NativeOllamaSettingsRegistration.open, settings_runtime, fence
    )
    registration.stop_admission()
    registration.require_quiescent()
    lease = fence.admit("unit-reducing-scope-only", custody_revision=1)
    try:
        lease.require_current()
    finally:
        lease.close()
        await fence.close()
    assert fence.physically_retired
