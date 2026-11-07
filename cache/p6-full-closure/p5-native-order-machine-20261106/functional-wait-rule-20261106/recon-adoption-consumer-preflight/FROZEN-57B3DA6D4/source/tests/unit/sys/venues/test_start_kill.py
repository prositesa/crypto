"""MV21 kill -9 at each state of the start sequence, then a restart over what the venues hold.

Owner document: .cache/mv-design/PLAN.md task MV21 (Tests: "kill -9 at each state") and rule MV-0
(lines 351-354); .cache/p5-design/PLAN.md 7.6 (a restart runs S0-S11 again; protection is placed,
verified or emergency-closed, never placed twice).

A CHILD core (mv21_start_child.py) runs the real ``VenueStart`` over three file-backed venues and
is SIGKILLed through a pidfd at one state (tests/unit/store/support.py ``spawn``; the pattern of
tests/hardening/h2/cp_pwr_child.py): before anything is read (S0, S2, S4), inside a venue's lane
(its read, a stop just taken, its S7, an entry just cancelled, its S8, its S9), after the
aggregate opened, and after the start returned. This process then starts again over the same
venues, with Bybit stuck at its read: Binance and OKX are protected within Bybit's deadline,
Bybit is UNKNOWN and its exposure is kept from the durable last reconciled account (MV-0); when
Bybit answers, it is protected too. Whatever the state of the death, every venue ends with
exactly one protection per position (the request log holds one STOP, across both processes) and
no working entry of ours. No Core Store is opened by either process (the ledgers stand for the
venues), so no journal wait is configured here.
"""

import asyncio
import signal
import sys
from pathlib import Path
from typing import Final

import pytest

from tests.unit.store.support import spawn
from tests.unit.sys.venues.mv21_support import (
    BOOK,
    ENTRY,
    OUTER_S,
    VENUES,
    Ledger,
    make_world,
    seed_directory,
)
from trader.sys.venues.start import VenueStart
from trader_domain.venues import VenueId

CHILD: Final = Path(__file__).with_name("mv21_start_child.py")
BEFORE_READS: Final = ("S0", "S2", "S4")
IN_LANES: Final = (
    "BINANCE:S5",
    "BYBIT:PLACED",
    "BYBIT:S7",
    "OKX:CANCELLED",
    "OKX:S8",
    "BINANCE:S9",
)
AFTER_LANES: Final = ("AGGREGATE", "END")
KILL_POINTS: Final = (*BEFORE_READS, *IN_LANES, *AFTER_LANES)
PROTECTED_AT_DEATH: Final = {
    "BYBIT:PLACED": (VenueId.BYBIT,),
    "BYBIT:S7": (VenueId.BYBIT,),
    "OKX:CANCELLED": (VenueId.OKX,),
    "OKX:S8": (VenueId.OKX,),
    "BINANCE:S9": (VenueId.BINANCE,),
    "AGGREGATE": VENUES,
    "END": VENUES,
}
"""The venues whose stop the dead child had already placed (each was a write of the venue)."""


def _kill_child_at(directory: Path, kill_at: str) -> None:
    child = spawn([sys.executable, "-I", str(CHILD), str(directory), kill_at])
    try:
        child.read_ready()
        child.kill()  # SIGKILL through a pidfd at the armed state
    finally:
        child.dispose()
    assert child.process.returncode == -signal.SIGKILL


def _restart_with_bybit_stuck(directory: Path) -> None:
    """The restart's own lanes write through fsync on the gate's disk, so whether Binance and
    OKX reach S9 within Bybit's deadline is judged in memory (test_start.py); here every lane
    is joined and the venues are judged by what they hold."""
    world = make_world(directory=directory, stuck=frozenset({VenueId.BYBIT}))
    bybit_at_restart = list(world.ledgers[VenueId.BYBIT].log)
    registry = world.registry()
    start = VenueStart(registry, world.ports())

    async def scenario() -> None:
        try:
            report = await start.run()
            assert report.venues[VenueId.BYBIT].unknown
            kept = registry.account_port(VenueId.BYBIT).account(BOOK, VenueId.BYBIT)
            assert kept is not None, "the UNKNOWN venue's exposure was lost across kill -9"
            assert kept.positions
            assert world.ledgers[VenueId.BYBIT].log == bybit_at_restart  # nothing sent to it
            world.gates[VenueId.BYBIT].set()
            async with asyncio.timeout(OUTER_S):
                await start.join()
            assert registry.unknown == set()
        finally:
            await start.close()

    try:
        asyncio.run(scenario())
    finally:
        registry.close()


@pytest.mark.parametrize("kill_at", KILL_POINTS)
def test_kill_9_at_each_start_state_restarts_to_one_protection_per_position(
    tmp_path: Path, kill_at: str
) -> None:
    seed_directory(tmp_path)
    _kill_child_at(tmp_path, kill_at)
    at_death = {venue: Ledger.load(venue, tmp_path) for venue in VENUES}
    if kill_at in BEFORE_READS:
        assert all(ledger.log == [] for ledger in at_death.values())
    for venue in PROTECTED_AT_DEATH.get(kill_at, ()):
        assert at_death[venue].protected(), (kill_at, venue)
    _restart_with_bybit_stuck(tmp_path)
    for venue in VENUES:
        ledger = Ledger.load(venue, tmp_path)
        assert ledger.protected(), (kill_at, venue)
        assert ledger.entries == [], (kill_at, venue)
        stops = [entry for entry in ledger.log if entry.startswith("STOP:")]
        assert stops == [f"STOP:{symbol}" for symbol in sorted(ledger.positions)], (kill_at, venue)
        assert ledger.log.count(f"CANCEL:{ENTRY}") == 1, (kill_at, venue)
