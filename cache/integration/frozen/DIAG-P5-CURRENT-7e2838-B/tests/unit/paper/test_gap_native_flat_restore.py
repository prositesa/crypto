"""Original inherited gap restoration preserves legacy and native allocation DATA."""

from decimal import Decimal

import pytest

from tests.unit.paper import profile
from trader_domain.clock import ManualClock
from trader_domain.venue_gap import GapReplayCore


@pytest.mark.parametrize("native_flat_pool", [False, True])
def test_original_gap_snapshot_restores_allocation_variant(native_flat_pool: bool) -> None:
    clock = ManualClock(1_800_000_000_000_000_000)
    wallet = Decimal(10000)
    collateral = Decimal(0) if native_flat_pool else Decimal(1000)
    leverage = 1 if native_flat_pool else 10
    if native_flat_pool:
        core = GapReplayCore(
            profile(),
            clock,
            wallet=wallet,
            isolated_collateral=collateral,
            leverage=leverage,
            native_flat_pool=True,
        )
    else:
        core = GapReplayCore(
            profile(), clock, wallet=wallet, isolated_collateral=collateral, leverage=leverage
        )
    snapshot = core.export_state()
    restored = GapReplayCore.restore_snapshot(
        snapshot,
        clock,
        initial_wallet=wallet,
        initial_collateral=collateral,
        initial_leverage=leverage,
    )
    assert type(restored) is GapReplayCore
    assert restored is not core
    assert restored.export_state() == snapshot
    assert core.export_state() == snapshot
    assert (restored.native_allocation is not None) is native_flat_pool
    if native_flat_pool:
        allocation = restored.native_allocation
        assert allocation is not None
        assert allocation.principal == 0
        assert allocation.selected_leverage is None
