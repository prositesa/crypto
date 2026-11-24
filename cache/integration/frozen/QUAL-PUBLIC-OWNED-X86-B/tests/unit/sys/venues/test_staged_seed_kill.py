"""MV21 staged registry over the product store: a venue FAILED at finalize keeps its durable seed
across kill -9 and is counted in full at the restart (S18).

Owner documents: Root/UID's condition of 2026-11-07 09:24 ("RETAIN every connected native venue
and its account seed as UNKNOWN when that venue's genuine lane or Guard cannot be
constructed ... never drop exposure"); .cache/mv-design/PLAN.md rule MV-0 (lines 351-355) and
task MV21 ("kill -9 at each state"); design
.cache/claude-85437152/e17-producers-20261107/SIGNATURES-MV21-STAGED.md (S18).

An earlier session (this process, the real Core writer) makes the four venues' reconciled
accounts durable. A CHILD core (mv21_staged_seed_child.py) loads them, stages the registry,
finalizes it with Bybit FAILED (its finisher raises), runs the real ``VenueStart`` (the other
three reconcile and persist newer accounts) and is SIGKILLed once every seed is durable. This
process reopens core.db: Bybit's seed is byte-identical to the earlier session's (nothing ever
wrote over it: no Recon exists for a FAILED venue), the others are the child's newer ones, and a
restart with Bybit FAILED again counts Bybit's position in full through its account port.
Every functional wait on the writer is FUNCTIONAL_JOURNAL_WAIT_MS.
"""

import asyncio
import signal
import sys
from pathlib import Path
from typing import Final

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.risk.input_support import NOW_UTC_NS
from tests.unit.store.support import spawn
from tests.unit.sys.venues.mv21_staged_seed_child import CHILD_LATER_NS, FAILED_VENUE, no_guard
from tests.unit.sys.venues.mv21_support import (
    BOOK,
    START_MONO_NS,
    VENUES,
    Ledger,
    account_of,
    finisher,
    ledger_directory,
    make_world,
    staged_registry,
)
from tests.unit.sys.venues.test_seed_kill import _open, assert_unknown_venue_counted
from trader.store.repos.account_seed import AccountSeedError, AccountSeedStore
from trader.store.writer_thread import WriterThread
from trader.sys.venues.registry import FinalizeFault
from trader_domain.clock import ManualClock
from trader_domain.risk_inputs import AccountState
from trader_domain.venues import VenueId

CHILD: Final = Path(__file__).with_name("mv21_staged_seed_child.py")
RESTART_NS: Final = NOW_UTC_NS + 2 * CHILD_LATER_NS
"""The restart comes an hour after the child's death."""


async def _persist_all(owner: WriterThread) -> dict[VenueId, AccountState]:
    """The earlier session: each venue's reconciled LIVE account handed to the product store."""
    failures: list[AccountSeedError] = []
    seeds = AccountSeedStore(owner, books=frozenset({BOOK}), on_failure=failures.append)
    kept = {venue: account_of(venue, Ledger.fresh(venue), NOW_UTC_NS) for venue in VENUES}
    for account in kept.values():
        seeds.persist(BOOK, account)
    await seeds.close(timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    assert failures == []
    return kept


def _unexpected(failure: AccountSeedError) -> None:
    raise AssertionError(f"a seed failed: {failure}")


async def _restart(
    directory: Path, clock: ManualClock, owner: WriterThread, kept: dict[VenueId, AccountState]
) -> None:
    seeds = AccountSeedStore(owner, books=frozenset({BOOK}), on_failure=_unexpected)
    loaded = await seeds.load(VENUES, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    assert set(loaded) == set(VENUES)
    bybit = loaded[FAILED_VENUE][BOOK]
    # Byte-identical: the FAILED venue's durable seed was never written over by the child.
    assert bybit.model_dump_json() == kept[FAILED_VENUE].model_dump_json()
    for venue in VENUES:
        if venue is not FAILED_VENUE:  # the child's own reconciled accounts, newer
            assert loaded[venue][BOOK].as_of_utc_ns > kept[venue].as_of_utc_ns, venue
    world = make_world(
        directory=directory,
        clock=clock,
        seed={venue: loaded[venue][BOOK] for venue in VENUES},
        persist=lambda _venue: seeds.persist,
    )
    registry = staged_registry(world)
    try:
        chosen = {venue: finisher(world, venue) for venue in VENUES}
        chosen[FAILED_VENUE] = no_guard
        result = registry.finalize(chosen)
        assert tuple(result.failed) == (FAILED_VENUE,)
        assert result.failed[FAILED_VENUE].fault is FinalizeFault.FINISH_RAISED
        assert registry.is_unknown(FAILED_VENUE)
        assert registry.account_port(FAILED_VENUE).account(BOOK, FAILED_VENUE) is bybit
        assert_unknown_venue_counted(registry, kept[FAILED_VENUE])
    finally:
        registry.close()


def test_kill_9_keeps_a_failed_venues_seed_and_counts_it_in_full(tmp_path: Path) -> None:
    ledger_directory(tmp_path)
    earlier = ManualClock(NOW_UTC_NS, START_MONO_NS)
    owner = _open(tmp_path, earlier)
    try:
        kept = asyncio.run(_persist_all(owner))
    finally:
        owner.close()
    child = spawn([sys.executable, "-I", str(CHILD), str(tmp_path)])
    try:
        child.read_ready()
        child.kill()  # SIGKILL through a pidfd once every seed is durable
    finally:
        child.dispose()
    assert child.process.returncode == -signal.SIGKILL
    assert not list(tmp_path.glob("*.account.json"))  # no file stand-in: the Store only
    assert Ledger.load(FAILED_VENUE, tmp_path).log == []  # nothing reached the FAILED venue
    for venue in VENUES:
        if venue is not FAILED_VENUE:
            assert Ledger.load(venue, tmp_path).protected(), venue
    clock = ManualClock(RESTART_NS, START_MONO_NS)
    owner = _open(tmp_path, clock)
    try:
        asyncio.run(_restart(tmp_path, clock, owner, kept))
    finally:
        owner.close()
