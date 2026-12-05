"""A supervisor-style owner runs the hub for hours of simulated time (Phase 3, task T13).

The user's amendment of 2026-10-10 (A3): "a test proves that a supervisor-style owner can run the
hub for a simulated day with ManualClock and the scripted server without any ctl code". ``Owner``
is the stand-in for the future application supervisor: it starts the hub, lets time pass, and
stops it, and nothing else. The hub starts its own connections, refreshes its own listing,
schedule and clock, proves its own silences, rotates its own connections and recovers from what
the scripted world does to it. A real day costs about two minutes of CPU at one tick per second,
so the simulated span is about two hours with the rotation age set to its minimum of one hour
(a day contains one rotation; two hours with a one hour age contain two).

The scripted world: a reset connection, a REST outage, a dead mark price stream, a new listing, a
machine stall, a stop and a start. What must hold at the end, and all along: every task ended at
the stop, no session is open, no job crashed, the queues and ledgers stayed bounded, and a quiet
moment has the gate open.
"""

import asyncio
from dataclasses import dataclass

from tests.unit.marketdata.hubkit import FSTREAM_PUBLIC
from tests.unit.marketdata.hubrig import HubRig, QuickDriver, make_hub
from tests.unit.marketdata.support import run_async
from trader.marketdata.session import MarketHub
from trader_domain.clock import NS_PER_S
from trader_domain.contract_family import ContractVenue
from trader_domain.market_models import Listing
from trader_domain.market_ports import MarketRestError, MarketRestFault
from trader_domain.market_quality import GlobalState

S = NS_PER_S
MINUTE = 60
HOUR = 3600
SYMBOLS = (
    "BTCUSDT",
    "ETHUSDT",
    "XAUUSDT",
    "TSLAUSDT",
    "BTCUSDC",
    "BTCUSDT_261225",
    "BTCUSD_PERP",
    "OMGUSDT",
)
QUIET_ROUNDS = 8
"""Turns of the event loop given to the tasks per tick once the hub is up."""
BEAT_STEP_S = 2
"""Seconds between two beats of the scripted streams (the silence limit of a link is 3 s)."""
MAX_TASKS = 80
"""A running hub holds about 40 tasks; this bound only has to catch a leak."""


@dataclass
class Owner:
    """A stand-in for the application supervisor: it owns the hub and nothing else."""

    hub: MarketHub
    ran: int = 0

    async def start(self) -> None:
        await self.hub.start()
        self.ran += 1

    async def stop(self) -> None:
        await self.hub.stop()


def small_universe(rig: HubRig) -> None:
    """Keep eight captured contracts (both hosts) so that a pass costs a millisecond."""
    for venue in (ContractVenue.USD_M, ContractVenue.COIN_M):
        listing = rig.rest.listings[venue]
        rig.rest.listings[venue] = Listing(
            venue=venue,
            records=tuple(r for r in listing.records if r.symbol in SYMBOLS),
            fetched_utc_ns=listing.fetched_utc_ns,
        )


def check_bounds(rig: HubRig) -> None:
    """The invariants that must hold at any moment of a long run."""
    hub = rig.hub
    assert hub.live_tasks < MAX_TASKS
    diagnostics = hub.diagnostics()
    assert diagnostics.crash_count == 0, diagnostics.crash_samples
    assert diagnostics.leaked_tasks == 0
    assert len(diagnostics.books) <= 2 * len(diagnostics.watched)  # a second generation at most
    assert diagnostics.reconcile_pending <= 8
    assert diagnostics.reconcile.pending_overflow == 0
    assert hub.health().feeds.dropped == 0
    assert len(rig.transport.live_sessions) <= 8  # four links, four replacements at the most


class Day:
    """The scripted day: a list of things that happen to the hub, minute by minute."""

    def __init__(self) -> None:
        self.rig = make_hub(settings_overrides={"rotate_after_h": 1})
        small_universe(self.rig)
        self.owner = Owner(self.rig.hub)
        self.gates: list[bool] = []

    async def minutes(self, count: int) -> None:
        for _ in range(count):
            await self.rig.hold(MINUTE, step_s=BEAT_STEP_S)
            check_bounds(self.rig)

    async def morning(self) -> None:
        await self.owner.start()
        await self.minutes(8)
        assert self.rig.hub.readiness().ready
        assert self.rig.hub.view.verdict("BTCUSDT").gate_open
        driver = self.rig.driver
        assert isinstance(driver, QuickDriver)
        driver.rounds = QUIET_ROUNDS  # a quiet hub needs a few turns of the loop per tick

    async def a_connection_is_reset(self) -> None:
        for peer in self.rig.peers(FSTREAM_PUBLIC):
            peer.reset_peer()
        await self.minutes(3)

    async def the_rest_path_is_down_for_three_minutes(self) -> None:
        down = MarketRestError(MarketRestFault.TIMEOUT, "down")
        self.rig.rest.broken["book_tickers"] = down
        self.rig.rest.broken["time"] = down
        await self.minutes(3)
        del self.rig.rest.broken["book_tickers"]
        del self.rig.rest.broken["time"]
        await self.minutes(6)

    async def the_mark_price_stream_is_silent_for_40_seconds(self) -> None:
        await self.rig.hold(40, market=False)
        await self.minutes(4)

    async def the_rotation_age_passes(self) -> None:
        # every link has run for more than an hour since its last (re)connection, which for the
        # market links was at minute 21
        await self.minutes(50)
        self.gates.append(self.rig.hub.view.verdict("BTCUSDT").gate_open)

    async def a_symbol_is_listed(self) -> None:
        rig = self.rig
        usd = rig.rest.listings[ContractVenue.USD_M]
        eth = rig.record("ETHUSDT")
        rig.rest.listings[ContractVenue.USD_M] = Listing(
            venue=ContractVenue.USD_M,
            records=(*usd.records, eth.model_copy(update={"symbol": "NEWUSDT", "pair": "NEWUSDT"})),
            fetched_utc_ns=rig.clock.now_utc_ns(),
        )
        await self.minutes(15)
        assert rig.hub.view.symbol("NEWUSDT") is not None
        for link in rig.hub.diagnostics().links:
            assert link.rotations.switched >= 1, (link.connection_id, link.rotations)
            assert link.rotations.abandoned == 0, (link.connection_id, link.rotations)

    async def the_machine_stalls_for_two_minutes(self) -> None:
        await self.rig.driver.stall(120 * S)
        await self.rig.driver.settle()
        await self.minutes(6)

    async def the_owner_stops_the_hub_and_starts_it_again(self) -> None:
        await self.owner.stop()
        assert self.rig.hub.live_tasks == 0
        assert len(self.rig.transport.live_sessions) == 0
        await self.owner.start()
        await self.minutes(12)

    async def evening(self) -> None:
        await self.minutes(27)
        self.gates.append(self.rig.hub.view.verdict("BTCUSDT").gate_open)
        await self.owner.stop()

    async def run(self) -> None:
        await self.morning()
        await self.a_connection_is_reset()
        await self.the_rest_path_is_down_for_three_minutes()
        await self.the_mark_price_stream_is_silent_for_40_seconds()
        await self.the_rotation_age_passes()
        await self.a_symbol_is_listed()
        await self.the_machine_stalls_for_two_minutes()
        await self.the_owner_stops_the_hub_and_starts_it_again()
        await self.evening()


def test_a_supervisor_style_owner_runs_the_hub_for_hours_of_simulated_time() -> None:
    day = Day()
    run_async(day.run())
    rig = day.rig
    assert day.owner.ran == 2
    assert day.gates == [True, True]  # the gate was open in both quiet moments
    assert rig.hub.live_tasks == 0
    assert len(rig.transport.live_sessions) == 0
    assert rig.hub.leaked_tasks == 0
    health = rig.hub.health()
    # the scripted world pushes the new symbol before the hub has read the listing: only that
    assert set(health.counters.ghost_samples) <= {"NEWUSDT"}
    assert health.parse_errors == 0
    diagnostics = rig.hub.diagnostics()
    assert diagnostics.universe.listings >= 2 * 24  # read every five minutes for two hours
    assert diagnostics.schedule.reads >= 4  # at the start and every thirty minutes
    assert diagnostics.clock.rounds >= 5
    assert diagnostics.reconcile.passes >= 100
    assert rig.hub.view.global_verdict().state in set(GlobalState)


def test_the_owner_needs_the_hub_and_nothing_of_the_ctl_or_the_wiring() -> None:
    rig = make_hub()
    small_universe(rig)

    async def main() -> None:
        owner = Owner(rig.hub)
        await owner.start()
        await rig.hold(20)
        await owner.stop()
        await asyncio.sleep(0)

    run_async(main())
    assert rig.hub.live_tasks == 0
