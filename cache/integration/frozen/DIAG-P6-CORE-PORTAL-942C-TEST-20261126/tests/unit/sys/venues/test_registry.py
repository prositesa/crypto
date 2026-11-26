"""MV21 VenueRegistry: every per-venue part is made once per venue and never shared.

Owner document: .cache/mv-design/PLAN.md task MV21 (lines 1632-1657: "Per venue: RateGovernor,
ClockOffsetEstimator and K3 gate (Bybit alarm 500 ms; OKX alarm 5 s), Recon, Guard jobs, private
stream, circuit breakers"; "AccountReader per venue feeds RiskInputs.accounts"; "Locks per
(venue_id, symbol); the book lock stays per BOOK"; "Venue I/O never blocks core's loop") and
rule MV-0 (lines 351-354); the registry holds four venues (.cache/kr-design/PLAN.md line 2180:
"Three venues" reads "four venues"; Kraken's K3 alarm 2000 ms, line 1918). The checks M21-2 and
M21-3 also run against their mutants (tests/unit/sys/venues/test_mv21_mutations.py).
"""

import asyncio
import threading
from dataclasses import replace
from decimal import Decimal
from typing import Final

import pytest

from tests.unit.risk.test_risk_aggregate import (
    BYBIT_BTC,
    BYBIT_HOLDS_BTC,
    TERMS,
    live_three_venues,
    unknown,
)
from tests.unit.sys.venues.mv21_support import (
    BOOK,
    NS,
    VENUES,
    Ledger,
    account_of,
    make_world,
)
from trader.adapters.binance.budget import WeightBudget
from trader.execution.rate import RateGovernor, VenueRatePolicy
from trader.sys.venues.registry import (
    DEFAULT_CLOCK_ALARM_MS,
    UNKNOWN_TRIP_COUNT,
    RetainedAccountReader,
    VenueBreaker,
    VenueIo,
    VenueLocks,
    VenueRegistry,
    build_registry,
)
from trader_domain.clock import ManualClock
from trader_domain.rate_budget import BudgetRefusal, Lane
from trader_domain.recon_model import AccountProjection
from trader_domain.risk_aggregate import CoinHolding, coin_holdings
from trader_domain.risk_book import book_exposures
from trader_domain.risk_intent import RiskBook
from trader_domain.venues import VenueId

D = Decimal
WAIT_S: Final = 5.0
"""The bound of a wait on a worker thread of these tests."""


def check_governors_are_per_venue() -> None:
    """M21-2: one RateGovernor per venue, bound to that venue alone: a request of one venue
    cannot spend another venue's budget, and one venue's spent budget never refuses another."""
    world = make_world()
    try:
        registry = world.registry()
    except ValueError as error:  # a governor serving another venue is refused structurally
        raise AssertionError(f"one governor serves several venues: {error}") from error
    try:
        governors = [registry.bundle(venue).governor for venue in VENUES]
        assert len({id(governor) for governor in governors}) == len(VENUES)
        for venue in VENUES:
            governor = registry.bundle(venue).governor
            governor.snapshot(venue)
            for other in VENUES:
                if other is venue:
                    continue
                try:
                    governor.snapshot(other)
                except ValueError:
                    continue
                raise AssertionError(f"{venue.value}'s governor serves {other.value}")
        bybit = registry.bundle(VenueId.BYBIT).governor
        spent = 0
        try:
            while True:
                bybit.admit(VenueId.BYBIT, Lane.EXEC, 1, counts_as_order=True)
                spent += 1
        except BudgetRefusal:
            pass
        assert spent >= 1
        okx = registry.bundle(VenueId.OKX).governor
        assert okx.admit(VenueId.OKX, Lane.EXEC, 1, counts_as_order=True).venue is VenueId.OKX
    finally:
        registry.close()


def test_per_venue_governors_are_distinct_and_bound_to_their_venue() -> None:
    check_governors_are_per_venue()


def test_clock_alarms_are_total_and_each_venue_has_its_own_estimator() -> None:
    assert set(DEFAULT_CLOCK_ALARM_MS) == set(VenueId)
    assert DEFAULT_CLOCK_ALARM_MS[VenueId.BYBIT] == 500
    assert DEFAULT_CLOCK_ALARM_MS[VenueId.OKX] == 5_000
    assert DEFAULT_CLOCK_ALARM_MS[VenueId.KRAKEN] == 2_000
    registry = make_world().registry()
    try:
        gates = [registry.bundle(venue).clock for venue in VENUES]
        assert [gate.alarm_ms for gate in gates] == [500, 500, 5_000, 2_000]
        assert len({id(gate.estimator) for gate in gates}) == len(VENUES)
    finally:
        registry.close()


def test_k3_judges_each_venue_against_its_own_alarm() -> None:
    """The dev PC was measured 1.12 s ahead of Bybit (MV9): at 1.2 s Binance and Bybit are
    skewed (500 ms alarms), OKX (5 s) and Kraken (2 s) are not; every venue stays usable for
    signing (K3: reads and protective writes continue); a wall-clock step of one venue's gate
    invalidates only that venue's samples, the registry's ``wall_step`` every venue's."""
    world = make_world(offsets_ms=dict.fromkeys(VENUES, 1_200))
    registry = world.registry()

    async def rounds() -> None:
        for venue in VENUES:
            await registry.bundle(venue).clock.round()

    try:
        asyncio.run(rounds())
        skew = {venue: registry.bundle(venue).clock.skew() for venue in VENUES}
        assert skew == {
            VenueId.BINANCE: True,
            VenueId.BYBIT: True,
            VenueId.OKX: False,
            VenueId.KRAKEN: False,
        }
        assert all(registry.bundle(venue).clock.usable() for venue in VENUES)
        registry.bundle(VenueId.OKX).clock.wall_step()
        assert registry.bundle(VenueId.OKX).clock.skew()
        assert not registry.bundle(VenueId.OKX).clock.usable()
        assert registry.bundle(VenueId.BYBIT).clock.usable()
        registry.wall_step()  # the BootClockGate's on_step: every venue starts a new round
        assert not any(registry.bundle(venue).clock.usable() for venue in VENUES)
        asyncio.run(rounds())
        assert all(registry.bundle(venue).clock.usable() for venue in VENUES)
    finally:
        registry.close()


def test_breakers_count_per_venue_within_their_window() -> None:
    """P5 7.8 (f): three UNKNOWN outcomes resolved ABSENT or late within 3600 s stand as the
    EXCHANGE_FAULT input of that venue only; one resolved in time is not counted."""
    world = make_world()
    registry = world.registry()
    try:
        bybit = registry.bundle(VenueId.BYBIT).breaker
        okx = registry.bundle(VenueId.OKX).breaker
        assert bybit is not okx
        assert not bybit.record_unknown_outcome(absent_or_late=False)
        for _ in range(UNKNOWN_TRIP_COUNT - 1):
            assert not bybit.record_unknown_outcome(absent_or_late=True)
        assert bybit.record_unknown_outcome(absent_or_late=True)
        assert not okx.exchange_fault()
        world.clock.advance_ns(3_601 * NS)
        assert not bybit.exchange_fault()
    finally:
        registry.close()
    with pytest.raises(ValueError, match="VENUE_BREAKER_REFUSED"):
        VenueBreaker(venue=VenueId.OKX, clock=world.clock, trip_count=0)


def test_locks_are_per_venue_and_symbol_and_the_book_lock_is_per_book() -> None:
    """P5 AMENDMENT 4 E4: BTCUSDT on Binance and on Bybit never wait on one lock; the book lock is
    one per book across venues."""
    locks = VenueLocks()

    async def hold() -> None:
        binance = locks.symbol(VenueId.BINANCE, "BTCUSDT")
        async with binance:
            bybit = locks.symbol(VenueId.BYBIT, "BTCUSDT")
            assert bybit is not binance
            assert not bybit.locked()
            async with bybit:
                assert locks.symbol(VenueId.BINANCE, "BTCUSDT") is binance
        assert locks.book(RiskBook.LIVE) is locks.book(RiskBook.LIVE)
        assert locks.book(RiskBook.LIVE) is not locks.book(RiskBook.PAPER)

    asyncio.run(hold())
    with pytest.raises(ValueError, match="VENUE_LOCK_REFUSED"):
        locks.symbol(VenueId.OKX, "")


def test_a_blocking_venue_call_never_blocks_the_loop_or_another_venue() -> None:
    """One venue's blocking call runs on its own worker: the loop and another venue go on."""
    release = threading.Event()
    started = threading.Event()
    bybit, okx = VenueIo(VenueId.BYBIT), VenueIo(VenueId.OKX)

    def blocked() -> str:
        started.set()
        assert release.wait(WAIT_S)
        return "bybit"

    async def scenario() -> None:
        stuck = asyncio.create_task(bybit.run(blocked))
        await asyncio.to_thread(started.wait, WAIT_S)
        assert await okx.run(lambda: "okx") == "okx"
        await asyncio.sleep(0)  # the loop itself is free
        assert not stuck.done()
        release.set()
        assert await stuck == "bybit"

    try:
        asyncio.run(scenario())
    finally:
        release.set()
        bybit.close()
        okx.close()
    with pytest.raises(RuntimeError, match="VENUE_IO_CLOSED"):
        asyncio.run(okx.run(lambda: "late"))


def check_unknown_venue_keeps_its_exposure() -> None:
    """M21-3 (MV-0): an UNKNOWN venue's account port serves its last reconciled account, so its
    position still counts in full in the aggregate (one bet per coin) while it contributes 0 to
    E_agg; a known venue's port serves the fresh account."""
    world = make_world(seed={VenueId.BYBIT: BYBIT_HOLDS_BTC})
    registry = world.registry()
    try:
        registry.mark_unknown(VenueId.BYBIT)
        held = registry.account_port(VenueId.BYBIT).account(BOOK, VenueId.BYBIT)
        assert held is not None, "the UNKNOWN venue's exposure was dropped"
        assert held.positions == BYBIT_HOLDS_BTC.positions
        assert registry.accounts.account(BOOK, VenueId.BYBIT) == held
        inputs = live_three_venues(unknown(VenueId.BYBIT), bybit=held)
        holdings = coin_holdings(book_exposures(inputs, TERMS))
        assert holdings == (CoinHolding(BYBIT_BTC.key, "BTC"),)
        # A known venue with a fresh account answers it, never the retained one.
        okx = registry.bundle(VenueId.OKX).accounts
        fresh = account_of(VenueId.OKX, Ledger.fresh(VenueId.OKX), world.clock.now_utc_ns())
        okx.update(BOOK, VenueId.OKX, AccountProjection(fresh, ()), world.clock.monotonic_ns())
        assert registry.account_port(VenueId.OKX).account(BOOK, VenueId.OKX) == fresh
        # Stale (older than recon.account_max_age_ms): the last reconciled account is served.
        world.clock.advance_ns(11 * NS)
        assert okx.account(BOOK, VenueId.OKX) is None
        assert registry.account_port(VenueId.OKX).account(BOOK, VenueId.OKX) == fresh
        assert registry.account_port(VenueId.OKX).account(BOOK, VenueId.BYBIT) is None
    finally:
        registry.close()


def test_an_unknown_venue_keeps_its_last_reconciled_exposure() -> None:
    check_unknown_venue_keeps_its_exposure()


def test_the_retained_reader_keeps_the_newest_reconciled_account_and_persists_it() -> None:
    clock = ManualClock(BYBIT_HOLDS_BTC.as_of_utc_ns, 0)
    kept: list[tuple[RiskBook, object]] = []
    reader = RetainedAccountReader(
        venue=VenueId.BYBIT,
        clock=clock,
        seed={BOOK: BYBIT_HOLDS_BTC},
        persist=lambda book, account: kept.append((book, account)),
    )
    assert reader.last_reconciled(BOOK) == BYBIT_HOLDS_BTC
    older = BYBIT_HOLDS_BTC.model_copy(update={"as_of_utc_ns": BYBIT_HOLDS_BTC.as_of_utc_ns - 1})
    reader.update(BOOK, VenueId.BYBIT, AccountProjection(older, ()), 5)
    assert reader.last_reconciled(BOOK) == BYBIT_HOLDS_BTC  # an older account never replaces
    assert kept == []
    unreconciled = BYBIT_HOLDS_BTC.model_copy(
        update={"reconciled": False, "as_of_utc_ns": BYBIT_HOLDS_BTC.as_of_utc_ns + 1}
    )
    reader.update(BOOK, VenueId.BYBIT, AccountProjection(unreconciled, ()), 6)
    assert reader.last_reconciled(BOOK) == BYBIT_HOLDS_BTC  # only a RECONCILED one is kept
    newer = BYBIT_HOLDS_BTC.model_copy(update={"as_of_utc_ns": BYBIT_HOLDS_BTC.as_of_utc_ns + 2})
    reader.update(BOOK, VenueId.BYBIT, AccountProjection(newer, ()), 7)
    assert reader.last_reconciled(BOOK) == newer
    assert kept == [(BOOK, newer)]
    reader.update(BOOK, VenueId.BYBIT, AccountProjection(newer, ()), 3)  # an older READ: ignored
    assert kept == [(BOOK, newer)]
    reader.forget(BOOK, VenueId.BYBIT)
    assert reader.account(BOOK, VenueId.BYBIT) is None
    assert reader.last_reconciled(BOOK) == newer  # forgetting the fresh one keeps the exposure
    with pytest.raises(ValueError, match="RECON_ACCOUNT_VENUE_REFUSED"):
        reader.update(BOOK, VenueId.OKX, AccountProjection(newer, ()), 8)
    with pytest.raises(ValueError, match="RECON_ACCOUNT_RETAIN_REFUSED"):
        RetainedAccountReader(venue=VenueId.OKX, clock=clock, seed={BOOK: BYBIT_HOLDS_BTC})


def test_build_registry_refuses_duplicates_and_misrouted_lanes() -> None:
    world = make_world()
    specs = world.specs()
    with pytest.raises(ValueError, match="VENUE_REGISTRY_DUPLICATE_VENUE"):
        build_registry([*specs, specs[0]], clock=world.clock)
    with pytest.raises(ValueError, match="VENUE_REGISTRY_SPECS_REFUSED"):
        build_registry([], clock=world.clock)
    misrouted = [
        spec if spec.venue is not VenueId.OKX else replace(spec, lanes=specs[0].lanes)
        for spec in specs
    ]
    with pytest.raises(ValueError, match="VENUE_BUNDLE_LANE_REFUSED"):
        build_registry(misrouted, clock=world.clock)
    registry = build_registry(reversed(specs), clock=world.clock)
    try:
        assert registry.venues == VENUES == tuple(VenueId)  # four venues, in VenueId order
        assert registry.bundle(VenueId.KRAKEN).clock.alarm_ms == 2_000
        assert registry.bundle(VenueId.OKX).books == (BOOK,)
    finally:
        registry.close()
    without_kraken = build_registry(
        [spec for spec in specs if spec.venue is not VenueId.KRAKEN], clock=world.clock
    )
    try:
        assert not without_kraken.is_connected(VenueId.KRAKEN)
        with pytest.raises(ValueError, match="VENUE_NOT_CONNECTED"):
            without_kraken.bundle(VenueId.KRAKEN)
        assert without_kraken.accounts.account(BOOK, VenueId.KRAKEN) is None
    finally:
        without_kraken.close()


def test_a_part_shared_by_two_venues_is_refused() -> None:
    """M21-2 made structurally impossible: a bundle refuses a governor that serves any other
    venue, and the registry refuses any part (stream, Guard jobs, ...) held by two bundles."""
    world = make_world()
    specs = world.specs()
    shared = [
        spec if spec.venue is not VenueId.OKX else replace(spec, stream=specs[0].stream)
        for spec in specs
    ]
    with pytest.raises(ValueError, match="VENUE_REGISTRY_SHARED_PART"):
        build_registry(shared, clock=world.clock)
    registry = world.registry()
    try:
        binance, okx = registry.bundle(VenueId.BINANCE), registry.bundle(VenueId.OKX)
        policy = VenueRatePolicy(10, 0.5, 2, 0.5)
        two = RateGovernor(
            {VenueId.BINANCE: policy, VenueId.OKX: policy}, world.clock, WeightBudget
        )
        with pytest.raises(ValueError, match="VENUE_BUNDLE_GOVERNOR_SHARED"):
            replace(okx, governor=two)
        with pytest.raises(ValueError, match="VENUE_REGISTRY_SHARED_PART"):
            VenueRegistry((binance, replace(okx, guard=binance.guard)), locks=registry.locks)
        assert VenueRegistry((binance, okx), locks=registry.locks).venues == (
            VenueId.BINANCE,
            VenueId.OKX,
        )
    finally:
        registry.close()
