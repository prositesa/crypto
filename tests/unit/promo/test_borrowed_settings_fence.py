"""Shared native reducing-owner constructor controls; no promotion/H grant."""

import asyncio

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from trader.sys.service.promotion_revocation import (
    PromotionDrainHeldError,
    PromotionRevocationFence,
)
from trader.sys.service.promotion_runtime import PromotionReadAllocation, PromotionServiceOwner
from trader.sys.service.shared_fence_retirement import RootSharedFenceRetirement
from trader_domain.clock import ManualClock


def _allocation() -> PromotionReadAllocation:
    # Explicit constructor DATA only; H5 Root never constructs this runtime/allocation.
    return PromotionReadAllocation(
        max_definition_bytes=1, max_audit_rows=1, max_origin_records=0, max_origin_bytes=1
    )


@pytest.mark.asyncio
async def test_borrower_close_holds_without_cancelling_settings_then_observes_full_root() -> None:
    clock = ManualClock(1_800_000_000_000_000_000)
    fence = PromotionRevocationFence(clock)
    # No API/socket is created in this reducing-only unit control. The actual
    # CoreSettingsLifetime supplies its original Core/Admin withdrawal guard.
    retirement = RootSharedFenceRetirement(fence, lambda: None)
    owner = PromotionServiceOwner(
        clock,
        lambda: None,
        allocation=_allocation(),
        revocations=fence,
        revocation_retirement=retirement,
    )
    entered, held = asyncio.Event(), asyncio.Event()

    async def settings_effect() -> None:
        lease = fence.admit("unit-settings-lifetime", custody_revision=1)
        try:
            entered.set()
            await held.wait()
        finally:
            lease.close()

    settings = asyncio.create_task(settings_effect())
    try:
        async with asyncio.timeout(FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
            await entered.wait()
        with pytest.raises(PromotionDrainHeldError) as early:
            await owner.close()
        assert not settings.done()
        assert not fence.physically_retired
        assert not owner.terminal_retirement_error(early.value)
        confirmation = fence.admit("unit-new-confirmation-lifetime", custody_revision=1)
        confirmation.require_current()
        confirmation.close()
        retirement.begin_full_root_retirement()
        await retirement.join_retirement()
        assert settings.done()
        assert fence.physically_retired
        with pytest.raises(PromotionDrainHeldError) as observed:
            await owner.close()
        assert observed.value is early.value
        assert owner.terminal_retirement_error(observed.value)
        assert owner.revocations is fence
        assert owner.handler.revocations is fence
        assert owner.runtime is None
    finally:
        held.set()
        await asyncio.gather(settings, return_exceptions=True)


@pytest.mark.asyncio
async def test_legacy_owner_still_initiates_its_original_fence_close() -> None:
    clock = ManualClock(1_800_000_000_000_000_000)
    owner = PromotionServiceOwner(clock, lambda: None, allocation=_allocation())
    await owner.close()
    assert owner.revocations.physically_retired


@pytest.mark.asyncio
async def test_foreign_clock_cannot_replace_the_original_root_fence() -> None:
    clock = ManualClock(1_800_000_000_000_000_000)
    fence = PromotionRevocationFence(clock)
    with pytest.raises(ValueError, match="ORIGINAL_CLOCK_REQUIRED"):
        PromotionServiceOwner(
            ManualClock(clock.now_utc_ns()),
            lambda: None,
            allocation=_allocation(),
            revocations=fence,
        )
    assert not fence.physically_retired
    await fence.close()
    assert fence.physically_retired
