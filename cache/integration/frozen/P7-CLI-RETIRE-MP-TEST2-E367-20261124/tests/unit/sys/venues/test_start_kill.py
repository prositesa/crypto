"""MV21 kill -9 at each state of the start sequence, then a restart over what the venues hold.

Owner document: .cache/mv-design/PLAN.md task MV21 (Tests, line 1649: "kill -9 at each state") and
rule MV-0 (lines 351-354); .cache/p5-design/PLAN.md 7.6 (lines 891-912: a restart runs S0-S11
again; protection is placed, verified or emergency-closed, never placed twice).

A CHILD core (mv21_start_child.py) runs the real ``VenueStart`` over four file-backed venues and
is SIGKILLed through a pidfd at one state (tests/unit/store/support.py ``spawn``; the pattern of
tests/hardening/h2/cp_pwr_child.py). The states are every record the start writes:

* every global step (S0, S1, S3), before any venue is contacted;
* every step of a venue's lane (S0, S2, S4, S5, S6, S7, S8, S9, S10, S11) and both venue writes
  (a stop just taken, an entry just cancelled). The lanes of the four venues are one code path
  (``VenueStart._lane_steps``, one task per venue), so each lane step is killed once, on one
  venue, while the other venues stand wherever the loop has them;
* the marks: UNKNOWN (Bybit stuck at its read, at its deadline) and LATE (Bybit released after
  the start returned, its UNKNOWN cleared); the aggregate opening; after the start returned.

This process then starts again over the same venues, with Bybit stuck at its read and a venue
deadline (``OUTER_S``) wide enough for the restart's own fsynced ledger writes: every other venue
is protected and has its entry cancelled within Bybit's deadline (its S9 comes before Bybit's
UNKNOWN), Bybit is UNKNOWN and its exposure is kept from the persisted last reconciled account
(MV-0); when Bybit answers, it is protected too. Whatever the state of the death, every venue ends
with exactly one protection per position (the request log holds one STOP, across both processes)
and no working entry of ours. No Core Store is opened by either process (the ledgers stand for
the venues), so no journal wait is configured here.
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
    label,
    make_world,
    seed_directory,
)
from trader.sys.venues.start import VenueStart
from trader_domain.venues import VenueId

CHILD: Final = Path(__file__).with_name("mv21_start_child.py")
GLOBAL_STEPS: Final = ("S0", "S1", "S3")
IN_LANES: Final = (
    "BINANCE:S0",
    "BYBIT:S2",
    "OKX:S4",
    "BINANCE:S5",
    "BYBIT:S6",
    "BYBIT:PLACED",
    "BYBIT:S7",
    "OKX:CANCELLED",
    "OKX:S8",
    "BINANCE:S9",
    "OKX:S10",
    "KRAKEN:S11",
)
MARKS: Final = ("BYBIT:UNKNOWN", "BYBIT:LATE", "AGGREGATE", "END")
KILL_POINTS: Final = (*GLOBAL_STEPS, *IN_LANES, *MARKS)
NOTHING_SENT_AT_DEATH: Final = {
    "S0": VENUES,
    "S1": VENUES,
    "S3": VENUES,
    "BINANCE:S0": (VenueId.BINANCE,),
    "BYBIT:S2": (VenueId.BYBIT,),
    "OKX:S4": (VenueId.OKX,),
    "BINANCE:S5": (VenueId.BINANCE,),
    "BYBIT:S6": (VenueId.BYBIT,),
    "BYBIT:UNKNOWN": (VenueId.BYBIT,),
}
"""The venues the dead child had not written to yet (that venue's lane was short of its S7)."""
PROTECTED_AT_DEATH: Final = {
    "BYBIT:PLACED": (VenueId.BYBIT,),
    "BYBIT:S7": (VenueId.BYBIT,),
    "OKX:CANCELLED": (VenueId.OKX,),
    "OKX:S8": (VenueId.OKX,),
    "BINANCE:S9": (VenueId.BINANCE,),
    "OKX:S10": (VenueId.OKX,),
    "KRAKEN:S11": (VenueId.KRAKEN,),
    "BYBIT:LATE": (VenueId.BYBIT,),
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
    """The restart's deadline is ``OUTER_S``: its own lanes fsync every ledger write on the
    gate's disk (a 0.3 s deadline was RED on leg A MV21-A-202aa911d), so the others' protection
    within Bybit's deadline is judged with room for that disk."""
    world = make_world(directory=directory, stuck=frozenset({VenueId.BYBIT}))
    bybit_at_restart = list(world.ledgers[VenueId.BYBIT].log)
    registry = world.registry()
    start = VenueStart(registry, world.ports(deadline_s=OUTER_S))
    others = [venue for venue in VENUES if venue is not VenueId.BYBIT]

    async def scenario() -> None:
        try:
            report = await start.run()
            labels = [label(record) for record in world.records]
            unknown_at = labels.index("BYBIT:UNKNOWN")
            for venue in others:
                assert world.ledgers[venue].protected(), venue
                assert world.ledgers[venue].entries == [], venue
                assert labels.index(f"{venue.value}:S9") < unknown_at, (venue, labels)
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
    for venue in NOTHING_SENT_AT_DEATH.get(kill_at, ()):
        assert at_death[venue].log == [], (kill_at, venue)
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
