"""MV21 / MV-0 over the product store: the last reconciled account survives kill -9, and a venue
UNKNOWN at the restart still counts its exposure in full at those quantities.

Owner documents: .cache/mv-design/PLAN.md rule MV-0 (lines 351-355: "still counts its exposure in
full, at the last reconciled quantities") and task MV21 (lines 1632-1657: "kill -9 at each state";
mutation M21-3 "an UNKNOWN venue's exposure dropped"); design note
.cache/mv-impl/MV21/SEED-DESIGN.md.

The witness is the real Store: a CHILD core (mv21_seed_child.py) runs the real ``VenueStart`` over
four file-backed venues with every venue's ``persist`` handed to the product ``AccountSeedStore``
on the real Core writer, and is SIGKILLed through a pidfd (tests/unit/store/support.py ``spawn``)
either after its seeds are durable (COMMITTED) or INSIDE the transaction of a newer Bybit seed
(IN_FLIGHT). This process then reopens core.db (the writer verifies the whole audit chain), loads
the seeds and starts again with Bybit stuck: Bybit is UNKNOWN, and its account port answers the
seed the child COMMITTED (the half-written newer one never appears), which counts in the
aggregate book (its coin is held). No account file exists: the seed comes from the Store only.

``check_store_seed_counts_unknown_exposure`` is the same restart in one process, two sessions on
one core.db; it also runs against the mutants M21-3S-P, M21-3S-L and M21-3
(test_mv21_mutations.py). Every functional wait on the writer is FUNCTIONAL_JOURNAL_WAIT_MS.
"""

import asyncio
import signal
import sys
import tempfile
from decimal import Decimal
from pathlib import Path
from typing import Final

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.risk.input_support import NOW_UTC_NS
from tests.unit.risk.test_risk_aggregate import TERMS, live_three_venues, unknown
from tests.unit.store.support import spawn
from tests.unit.sys.venues.mv21_seed_child import MODES
from tests.unit.sys.venues.mv21_support import (
    BOOK,
    OUTER_S,
    QUANTITY,
    START_MONO_NS,
    VENUES,
    Ledger,
    account_of,
    ledger_directory,
    make_world,
)
from trader.store import core_database_settings
from trader.store.repos.account_seed import AccountSeedError, AccountSeedStore
from trader.store.writer_thread import WriterThread
from trader.sys.venues.registry import VenueRegistry
from trader.sys.venues.start import VenueStart
from trader_domain.clock import NS_PER_S, ManualClock
from trader_domain.recon_model import AccountProjection
from trader_domain.risk_aggregate import CoinHolding, coin_holdings
from trader_domain.risk_book import book_exposures
from trader_domain.risk_inputs import AccountState
from trader_domain.risk_intent import RiskBook
from trader_domain.venues import VenueId

CHILD: Final = Path(__file__).with_name("mv21_seed_child.py")
RESTART_LATER_NS: Final = 3_600 * NS_PER_S
"""The restart comes an hour after the death (its reconciled accounts are newer)."""
BYBIT: Final = VenueId.BYBIT


def _open(directory: Path, clock: ManualClock) -> WriterThread:
    """The real Core writer on ``directory``/core.db (it verifies the whole audit chain)."""
    return WriterThread(core_database_settings(directory, busy_timeout_ms=500), clock)


def _seed_of(seeded: dict[VenueId, dict[RiskBook, AccountState]], venue: VenueId) -> AccountState:
    found = seeded.get(venue, {}).get(BOOK)
    assert found is not None, f"no durable seed of {venue.value} after the restart"
    return found


def assert_unknown_venue_counted(registry: VenueRegistry, seed: AccountState) -> None:
    """MV-0: the UNKNOWN venue's port answers its seed, whose position counts in the book."""
    held = registry.account_port(BYBIT).account(BOOK, BYBIT)
    assert held is not None, "the UNKNOWN venue's exposure was dropped across the restart"
    assert held == seed
    assert held.positions
    holdings = coin_holdings(book_exposures(live_three_venues(unknown(BYBIT), bybit=held), TERMS))
    assert CoinHolding(held.positions[0].key, "BTC") in holdings


# --- the in-process restart (the check of the M21-3 mutants) ---------------------------------


def check_store_seed_counts_unknown_exposure(base: Path) -> None:
    """M21-3 over the product store: a session hands Bybit's reconciled account to ``persist``
    and closes; the next session loads it as Bybit's seed and, Bybit UNKNOWN, still counts its
    position in full. A persist or a load that drops it, or a port that drops it, loses it. Each
    call opens a fresh core.db under ``base`` (a test's tmp_path, on a local disk)."""
    with tempfile.TemporaryDirectory(dir=base) as name:
        directory = Path(name)
        clock = ManualClock(NOW_UTC_NS, START_MONO_NS)
        first = _open(directory, clock)
        try:
            kept = asyncio.run(_first_session(first, clock))
        finally:
            first.close()
        second = _open(directory, clock)
        try:
            asyncio.run(_second_session(second, clock, kept))
        finally:
            second.close()


async def _first_session(owner: WriterThread, clock: ManualClock) -> AccountState:
    failures: list[AccountSeedError] = []
    seeds = AccountSeedStore(owner, books=frozenset({BOOK}), on_failure=failures.append)
    world = make_world(clock=clock, persist=lambda _venue: seeds.persist)
    registry = world.registry()
    try:
        reconciled = account_of(BYBIT, world.ledgers[BYBIT], clock.now_utc_ns())
        reader = registry.bundle(BYBIT).accounts
        reader.update(BOOK, BYBIT, AccountProjection(reconciled, ()), clock.monotonic_ns())
        await seeds.close(timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    finally:
        registry.close()
    assert failures == []
    return reconciled


async def _second_session(owner: WriterThread, clock: ManualClock, kept: AccountState) -> None:
    seeds = AccountSeedStore(owner, books=frozenset({BOOK}), on_failure=_unexpected)
    seeded = await seeds.load(VENUES, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    seed = seeded.get(BYBIT, {}).get(BOOK)
    world = make_world(
        clock=clock,
        seed={} if seed is None else {BYBIT: seed},
        persist=lambda _venue: seeds.persist,
    )
    registry = world.registry()
    try:
        registry.mark_unknown(BYBIT)
        assert_unknown_venue_counted(registry, kept)
    finally:
        registry.close()


def _unexpected(failure: AccountSeedError) -> None:
    raise AssertionError(f"a seed failed: {failure}")


def test_an_unknown_venue_counts_its_stored_seed_after_a_restart(tmp_path: Path) -> None:
    check_store_seed_counts_unknown_exposure(tmp_path)


# --- kill -9 of a real core ------------------------------------------------------------------


def _kill_child(directory: Path, mode: str) -> None:
    child = spawn([sys.executable, "-I", str(CHILD), str(directory), mode])
    try:
        child.read_ready()
        child.kill()  # SIGKILL through a pidfd at the armed state
    finally:
        child.dispose()
    assert child.process.returncode == -signal.SIGKILL


async def _restart(directory: Path, clock: ManualClock, seeds: AccountSeedStore) -> None:
    seeded = await seeds.load(VENUES, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    assert set(seeded) == set(VENUES)
    for venue in VENUES:
        quantities = [position.quantity for position in _seed_of(seeded, venue).positions]
        assert quantities == [Decimal(QUANTITY[venue])], venue  # the committed, never the newer
    bybit = _seed_of(seeded, BYBIT)
    world = make_world(
        directory=directory,
        stuck=frozenset({BYBIT}),
        seed={venue: _seed_of(seeded, venue) for venue in VENUES},
        clock=clock,
        persist=lambda _venue: seeds.persist,
    )
    registry = world.registry()
    start = VenueStart(registry, world.ports(deadline_s=OUTER_S))
    try:
        report = await start.run()
        assert report.venues[BYBIT].unknown
        assert_unknown_venue_counted(registry, bybit)
        world.gates[BYBIT].set()
        async with asyncio.timeout(OUTER_S):
            await start.join()
        assert registry.unknown == set()
        await seeds.flush(timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
        for venue in VENUES:  # the restart's own reconciled accounts are durable in their turn
            durable = seeds.durable(venue, BOOK)
            assert durable is not None
            assert durable.as_of_utc_ns > _seed_of(seeded, venue).as_of_utc_ns, venue
    finally:
        await start.close()
        registry.close()


@pytest.mark.parametrize("mode", MODES)
def test_kill_9_keeps_the_committed_seed_and_the_unknown_venue_counts_it(
    tmp_path: Path, mode: str
) -> None:
    ledger_directory(tmp_path)
    _kill_child(tmp_path, mode)
    assert not list(tmp_path.glob("*.account.json"))  # no file stand-in: the Store only
    for venue in VENUES:
        assert Ledger.load(venue, tmp_path).protected(), (mode, venue)
    clock = ManualClock(NOW_UTC_NS + RESTART_LATER_NS, START_MONO_NS)
    owner = _open(tmp_path, clock)
    failures: list[AccountSeedError] = []
    seeds = AccountSeedStore(owner, books=frozenset({BOOK}), on_failure=failures.append)
    try:
        asyncio.run(_restart(tmp_path, clock, seeds))
    finally:
        owner.close()
    assert failures == []
