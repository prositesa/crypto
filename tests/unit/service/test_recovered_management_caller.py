"""Actual protected synthetic account enters the default native composition path.

The fake venue and signed frame contain test DATA only; this is not LIVE, provider,
native acceptance, or a claim that a position has an original Core PRIMARY.
"""

import asyncio
import json
from decimal import Decimal
from pathlib import Path

from tests.contract.venue.fixtures import order_request, world
from tests.safebox.gate.fakes import BOOT_A, BOOT_B, FakeClock
from tests.safebox.guard import support
from tests.unit.service.lost_primary_guard_support import GuardExchange, prelisten, signed_baseline
from tests.unit.service.test_native_operating_composition import _actual_case
from trader.sys.service.execution_bootstrap import ProductionExecutionBootstrap
from trader.sys.venues.registry import RegistryPhase
from trader_domain.clock import ManualClock
from trader_safebox.gate.journal import Journal


def test_default_bootstrap_owns_registry_after_real_orphan_protection(tmp_path: Path) -> None:
    """A protected, signed account must reach the original runtime's registry producer."""
    venue, venue_clock = world()
    guarded = GuardExchange(venue)
    client = "external-orphan-caller-entry"
    trigger = Decimal(59000)
    journal_path = tmp_path / "gate-journal"
    journal_path.mkdir(mode=0o700)
    with _actual_case(tmp_path) as case:
        clock = case.clock
        assert type(clock) is ManualClock
        clock.step_utc_ns(support.NOW_NS - clock.now_utc_ns())
        venue_clock.step_utc_ns(clock.now_utc_ns() - venue_clock.now_utc_ns())
        signed_baseline(tmp_path, client, clock.now_utc_ns() - 1_000_000_000, trigger, guarded)
        placed = venue.handle(order_request(client_id=client))
        assert placed.status == 200
        venue.fill(
            json.loads(placed.body)["orderId"],
            "0.01",
            "60000",
            commission="0.01",
            commission_asset="USDT",
        )
        (native_fill,) = venue.fills
        guarded.post_commission(
            str(native_fill["id"]), Decimal("0.01"), clock.now_utc_ns() // 1_000_000
        )
        clock.advance_ns(2_000_000_000)
        venue_clock.advance_ns(2_000_000_000)
        journal = Journal(journal_path, boot_id=BOOT_B, clock=FakeClock())
        owner = ProductionExecutionBootstrap(case.settings, case.store)
        inputs = None
        try:
            assert journal.status(client, BOOT_A).kind.value == "UNKNOWN"
            stop_client = prelisten(tmp_path, guarded, journal, clock.now_utc_ns(), trigger)
            assert len(guarded.writes) == 1
            (stop,) = venue.algos.values()
            assert stop.client_id == stop_client
            assert stop.status == "NEW"
            assert venue.positions["fapi", "BTCUSDT"] != 0
            inputs = owner._restore_inputs(case.bundle, case.source, case.hub)
            # This is the actual default factory, after SafeBox's real protected
            # action; no test-supplied registry, lane, SENT or PRIMARY is inserted.
            assert inputs.registry is not None
            assert inputs.registry.phase is RegistryPhase.STAGED
        finally:
            if inputs is not None:
                asyncio.run(inputs.quiesce())
            asyncio.run(owner.reap())
            journal.close()
