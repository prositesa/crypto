"""MV21 staged registry: ``stage_registry`` makes the ports, ``finalize`` installs the lanes once.

Owner documents: .cache/mv-design/PLAN.md task MV21 (lines 1632-1657) and rule MV-0 (lines
351-354); .cache/p5-design/PLAN.md 7.6 (lines 891-912) and AMENDMENT 4 E13 (line 2114); the
request of Root/UID (HANDOFF row "E17 actual staged registry producer API", 2026-11-07) with
Root's construction/failure condition of 09:24; design
.cache/claude-85437152/e17-producers-20261107/SIGNATURES-MV21-STAGED.md (tests S1-S15 and S17
here, S16 included; S18 in test_staged_seed_kill.py; the mutations in
test_mv21_staged_mutations.py). Every existing MV21 test file is left exactly as it was.

The problem: the genuine Guard needs the Engine, and the Engine needs ``RuntimeInputs`` whose
``VenueSources.account`` is exactly ``registry.account_port(venue)``. The SAME registry is staged
(parts, seeded readers and ports made once), the Engine is built over those ports, and one
``finalize`` installs each venue's genuine lanes and Guard. A venue whose finisher is missing,
raises or returns something refused is FAILED: still connected, the seed of each seeded book
counted in full (an unseeded declared book is recorded in ``VenueFailure.unseeded``), UNKNOWN
for the process lifetime, never given a dummy or another venue's lanes; the other venues start
on their own. The ``check_*`` functions also run against their mutants
(test_mv21_staged_mutations.py), so each signals a failure with an AssertionError only.

Review of 1b1b90771 (2026-11-07): S6b (a finalize from inside the read of the caller's mapping
is a refused reentry), S10b (a lane, like a Guard, is one venue's alone: SHARED_PART), the
unseeded books in S8, S9 and S12, and the legacy ``parts`` container note in S16.

Test doubles (``FakeLane``, ``FakeGuard``, ``_Engine``) are test code; S17 checks that the
product registry builds no lane or Guard of its own.
"""

import ast
import asyncio
from collections.abc import Callable, Iterator, Mapping, Sequence
from dataclasses import dataclass, fields, replace
from functools import partial
from pathlib import Path
from typing import Any, Final, cast

import pytest

from tests.unit.risk.input_support import NOW_UTC_NS
from tests.unit.risk.test_risk_aggregate import (
    BYBIT_BTC,
    BYBIT_HOLDS_BTC,
    TERMS,
    live_three_venues,
    unknown,
)
from tests.unit.sys.venues.mv21_support import (
    BOOK,
    VENUES,
    FakeGuard,
    Ledger,
    World,
    account_of,
    bounded_run,
    fake_lanes,
    finisher,
    finishers,
    label,
    make_world,
    stage_spec,
    staged_registry,
)
from trader.recon.recovery import StartState, StartStep
from trader.sys.venues import registry as registry_module
from trader.sys.venues.registry import (
    DEFAULT_CLOCK_ALARM_MS,
    FinalizeFault,
    GuardJobs,
    RegistryAccounts,
    RegistryFinalization,
    RegistryPhase,
    StartLane,
    VenueAccountPort,
    VenueBuildState,
    VenueFinished,
    VenueFinisher,
    VenueParts,
    VenueRegistry,
    VenueSpec,
    VenueStageSpec,
    build_registry,
    stage_registry,
)
from trader.sys.venues.start import VenueStart, VenueStartReport
from trader_domain.recon_model import AccountProjection
from trader_domain.risk_aggregate import CoinHolding, coin_holdings
from trader_domain.risk_book import book_exposures
from trader_domain.risk_codes import RiskCode
from trader_domain.risk_inputs import AccountState
from trader_domain.risk_intent import RiskBook
from trader_domain.venues import VenueId

BINANCE: Final = VenueId.BINANCE
BYBIT: Final = VenueId.BYBIT
OKX: Final = VenueId.OKX
KRAKEN: Final = VenueId.KRAKEN
TWO_BOOKS: Final = frozenset({BOOK, RiskBook.PAPER})
"""The books Root's scenario declares per venue: LIVE (seeded) and PAPER (no seed)."""
FAILED_THREE: Final = (BYBIT, OKX, KRAKEN)
GLOBAL: Final = ["S0", "S1", "S3"]
LANE: Final = ["S0", "S2", "S4", "S5", "S6", "S7", "S8", "S9", "S10", "S11"]
REGISTRY_SOURCE: Final = Path(registry_module.__file__)
MADE_ONCE: Final = frozenset({"_parts", "_books", "_streams", "_ports", "_accounts"})
"""The ``VenueRegistry`` attributes that only ``VenueRegistry._open`` may assign."""


def _code(call: Callable[[], object]) -> str:
    """The refusal code ``call`` raised, or NOT_REFUSED."""
    try:
        call()
    except (RuntimeError, ValueError) as error:
        return str(error)
    return "NOT_REFUSED"


def refused(call: Callable[[], object], kind: type[Exception], code: str) -> None:
    """``call`` is refused with exactly ``kind(code)``; anything else is an AssertionError (the
    checks below must fail only with AssertionError on their mutants)."""
    try:
        call()
    except kind as error:
        got = str(error)
    else:
        raise AssertionError(f"not refused: {code}")
    assert got == code, (got, code)


def _finalize(
    registry: VenueRegistry, chosen: Mapping[VenueId, VenueFinisher]
) -> RegistryFinalization:
    """``finalize``; a raise of a venue's own fault aborting it is the check's failure."""
    try:
        return registry.finalize(chosen)
    except Exception as error:
        raise AssertionError(f"one venue's fault aborted the whole finalize: {error!r}") from error


def _seeds() -> dict[VenueId, AccountState]:
    """Each venue's last reconciled LIVE account; Bybit holds BTC (its exposure must count)."""
    seeds = {venue: account_of(venue, Ledger.fresh(venue), NOW_UTC_NS) for venue in VENUES}
    seeds[BYBIT] = BYBIT_HOLDS_BTC
    return seeds


def _labels(world: World) -> list[str]:
    return [label(record) for record in world.records]


def _venue_steps(world: World, venue: VenueId) -> list[str]:
    return [
        record.step.value
        for record in world.records
        if record.venue is venue and isinstance(record.step, StartStep)
    ]


async def _run(start: VenueStart) -> VenueStartReport:
    try:
        report = await bounded_run(start)
        assert report is not None, "the start did not end"
        return report
    finally:
        await start.close()


# --- S1 ---------------------------------------------------------------------------------------


def test_stage_makes_every_part_reader_and_port_without_lanes_or_guard() -> None:
    seeds = _seeds()
    world = make_world(seed=seeds)
    registry = staged_registry(world)
    try:
        assert type(registry) is VenueRegistry
        assert registry.phase is RegistryPhase.STAGED
        assert registry.finalization is None
        assert not registry.closed
        assert registry.venues == VENUES
        assert registry.unknown == frozenset()
        for venue in VENUES:
            parts = registry.parts(venue)
            assert registry.is_connected(venue)
            assert registry.build_state(venue) is VenueBuildState.STAGED
            assert (parts.venue, parts.clock.venue, parts.accounts.venue) == (venue,) * 3
            assert (parts.breaker.venue, parts.io.venue) == (venue,) * 2
            assert parts.locks is registry.locks
            assert parts.clock.alarm_ms == DEFAULT_CLOCK_ALARM_MS[venue]
            parts.governor.snapshot(venue)
            assert registry.books(venue) == (BOOK,)
            port = registry.account_port(venue)
            assert port.venue is venue
            assert port.account(BOOK, venue) is seeds[venue]
            assert registry.accounts.account(BOOK, venue) is seeds[venue]
        for name in ("governor", "clock", "accounts", "breaker", "io"):
            made = {id(getattr(registry.parts(venue), name)) for venue in VENUES}
            assert len(made) == len(VENUES), name
        # A staged venue has no lane or Guard factory at all: nothing to call before finalize.
        assert not {"lanes", "guard"} & {item.name for item in fields(VenueStageSpec)}
    finally:
        registry.close()


# --- S2 ---------------------------------------------------------------------------------------


def check_lanes_and_guard_are_refused_before_finalize() -> None:
    """No lane or Guard is reachable before the registry is FINALIZED: ``bundles``, ``bundle``
    and ``VenueStart`` refuse a STAGED registry, and the same during FINALIZING (asked from
    inside a finisher). Mutation M21-S5 drops the phase check of ``bundles``."""
    world = make_world()
    registry = staged_registry(world)
    inside: list[str] = []
    try:
        refused(registry.bundles, RuntimeError, "VENUE_REGISTRY_NOT_FINALIZED")
        refused(lambda: registry.bundle(OKX), RuntimeError, "VENUE_REGISTRY_NOT_FINALIZED")
        refused(
            lambda: VenueStart(registry, world.ports()),
            ValueError,
            "VENUE_START_REGISTRY_NOT_FINALIZED",
        )
        genuine = finisher(world, OKX)

        def okx(parts: VenueParts) -> VenueFinished:
            inside.append(registry.phase.value)
            inside.append(_code(registry.bundles))
            inside.append(_code(lambda: registry.bundle(BINANCE)))
            inside.append(_code(lambda: VenueStart(registry, world.ports())))
            return genuine(parts)

        result = _finalize(registry, {**finishers(world), OKX: okx})
        assert inside == [
            "FINALIZING",
            "VENUE_REGISTRY_NOT_FINALIZED",
            "VENUE_REGISTRY_NOT_FINALIZED",
            "VENUE_START_REGISTRY_NOT_FINALIZED",
        ]
        assert result.ready == VENUES
        assert tuple(bundle.venue for bundle in registry.bundles()) == VENUES
        VenueStart(registry, world.ports())
    finally:
        registry.close()


def test_lanes_and_guard_are_refused_before_finalize() -> None:
    check_lanes_and_guard_are_refused_before_finalize()


# --- S3 ---------------------------------------------------------------------------------------


@dataclass
class _Engine:
    """Stands in for E17's RiskCollector and Engine: built BEFORE finalize over the registry's
    own account ports (``VenueSources.account``) and ``accounts``."""

    ports: dict[VenueId, VenueAccountPort]
    accounts: RegistryAccounts


class _EngineGuard(FakeGuard):
    """Guard jobs built in the finisher from the engine (the genuine Guard needs the Engine)."""

    def __init__(self, venue: VenueId, engine: _Engine) -> None:
        super().__init__(venue)
        self.engine = engine


def check_account_port_identity_survives_finalize() -> None:
    """The ports the engine captured at stage are the registry's ports after finalize, and the
    bundle's reader is the one behind them: an account the venue's reconciliation hands to its
    bundle reader is what the captured port serves. Mutation M21-S1 re-creates the ports."""
    world = make_world(seed=_seeds())
    registry = staged_registry(world)
    try:
        engine = _Engine(
            {venue: registry.account_port(venue) for venue in VENUES}, registry.accounts
        )
        readers = {venue: registry.parts(venue).accounts for venue in VENUES}

        def finish(venue: VenueId) -> VenueFinisher:
            def build(parts: VenueParts) -> VenueFinished:
                lanes = fake_lanes(world, venue, parts, (BOOK,))
                return VenueFinished(lanes=lanes, guard=_EngineGuard(venue, engine))

            return build

        result = _finalize(registry, {venue: finish(venue) for venue in VENUES})
        assert result.ready == VENUES
        assert registry.accounts is engine.accounts, "the registry's accounts were re-created"
        for venue in VENUES:
            assert registry.account_port(venue) is engine.ports[venue], "a port was re-created"
            assert registry.parts(venue).accounts is readers[venue]
            assert registry.bundle(venue).accounts is readers[venue]
            guard = registry.bundle(venue).guard
            assert isinstance(guard, _EngineGuard)
            assert guard.engine is engine
        fresh = account_of(OKX, Ledger.fresh(OKX), world.clock.now_utc_ns())
        registry.bundle(OKX).accounts.update(
            BOOK, OKX, AccountProjection(fresh, ()), world.clock.monotonic_ns()
        )
        assert engine.ports[OKX].account(BOOK, OKX) == fresh
        assert engine.accounts.account(BOOK, OKX) == fresh
    finally:
        registry.close()


def test_account_port_identity_survives_finalize() -> None:
    check_account_port_identity_survives_finalize()


# --- S4 ---------------------------------------------------------------------------------------


def test_each_finisher_gets_this_registrys_parts_once_in_venue_order() -> None:
    world = make_world()
    registry = staged_registry(world)
    calls: list[tuple[VenueId, VenueParts]] = []

    def record(venue: VenueId) -> VenueFinisher:
        genuine = finisher(world, venue)

        def build(parts: VenueParts) -> VenueFinished:
            calls.append((venue, parts))
            return genuine(parts)

        return build

    try:
        result = registry.finalize({venue: record(venue) for venue in reversed(VENUES)})
        assert result.ready == VENUES
        assert [venue for venue, _ in calls] == list(VENUES)
        assert all(parts is registry.parts(venue) for venue, parts in calls)
        assert all(registry.build_state(venue) is VenueBuildState.READY for venue in VENUES)
    finally:
        registry.close()


# --- S5 ---------------------------------------------------------------------------------------


def check_finalize_runs_once() -> None:
    """A second finalize is refused before any of its finishers runs, and a registry built from
    bundles (legacy) is FINALIZED already. Mutation M21-S6 drops the FINALIZED check."""
    world = make_world()
    registry = staged_registry(world)
    called: list[VenueId] = []

    def never(parts: VenueParts) -> VenueFinished:
        called.append(parts.venue)
        return finisher(world, parts.venue)(parts)

    try:
        first = _finalize(registry, finishers(world))
        bundles = registry.bundles()
        refused(
            lambda: registry.finalize(dict.fromkeys(VENUES, never)),
            RuntimeError,
            "VENUE_REGISTRY_ALREADY_FINALIZED",
        )
        assert called == [], "a second finalize ran its finishers"
        assert registry.finalization is first
        assert registry.phase is RegistryPhase.FINALIZED
        assert registry.bundles() == bundles
    finally:
        registry.close()
    legacy = world.registry()
    try:
        refused(lambda: legacy.finalize({}), RuntimeError, "VENUE_REGISTRY_ALREADY_FINALIZED")
    finally:
        legacy.close()


def test_finalize_runs_once() -> None:
    check_finalize_runs_once()


# --- S6 ---------------------------------------------------------------------------------------


def test_reentrant_finalize_is_refused_and_fails_only_that_venue() -> None:
    world = make_world()
    registry = staged_registry(world)
    inner: list[str] = []
    genuine = finisher(world, OKX)

    def okx(parts: VenueParts) -> VenueFinished:
        try:
            registry.finalize({})
        except RuntimeError as error:
            inner.append(str(error))
            raise
        return genuine(parts)

    try:
        result = registry.finalize({**finishers(world), OKX: okx})
        assert inner == ["VENUE_REGISTRY_FINALIZING"]
        assert result.ready == (BINANCE, BYBIT, KRAKEN)
        failure = result.failed[OKX]
        assert (failure.fault, failure.error, failure.returned) == (
            FinalizeFault.FINISH_RAISED,
            "RuntimeError",
            None,
        )
    finally:
        registry.close()


class _ReentrantFinishers(Mapping[VenueId, VenueFinisher]):
    """Caller code that calls ``finalize`` again while ``finalize`` reads it (reading a mapping
    runs its ``__iter__``); ``propagate`` lets the inner refusal escape the read."""

    def __init__(
        self, registry: VenueRegistry, chosen: Mapping[VenueId, VenueFinisher], *, propagate: bool
    ) -> None:
        self._registry = registry
        self._chosen = dict(chosen)
        self._propagate = propagate
        self.inner: list[str] = []

    def __getitem__(self, venue: VenueId) -> VenueFinisher:
        return self._chosen[venue]

    def __len__(self) -> int:
        return len(self._chosen)

    def __iter__(self) -> Iterator[VenueId]:
        try:
            self._registry.finalize(self._chosen)
        except RuntimeError as error:
            self.inner.append(str(error))
            if self._propagate:
                raise
        else:
            self.inner.append("NOT_REFUSED")
        return iter(self._chosen)


def _counted(world: World, calls: dict[VenueId, int]) -> dict[VenueId, VenueFinisher]:
    """Every venue's genuine finisher, each call counted in ``calls``."""

    def count(venue: VenueId) -> VenueFinisher:
        genuine = finisher(world, venue)

        def build(parts: VenueParts) -> VenueFinished:
            calls[venue] = calls.get(venue, 0) + 1
            return genuine(parts)

        return build

    return {venue: count(venue) for venue in VENUES}


def check_finalize_is_one_time_while_it_reads_its_finishers() -> None:
    """The phase is FINALIZING before ``finalize`` first reads the caller's mapping: a finalize
    from inside that read is a refused reentry, every finisher runs exactly once and the outer
    commit is the only one; a read that raises leaves the registry STAGED with no finisher run,
    and a correct finalize may follow. Mutation M21-S9 reads the mapping while still STAGED."""
    world = make_world()
    registry = staged_registry(world)
    calls: dict[VenueId, int] = {}
    swallowed = _ReentrantFinishers(registry, _counted(world, calls), propagate=False)
    try:
        result = _finalize(registry, swallowed)
        assert swallowed.inner == ["VENUE_REGISTRY_FINALIZING"], swallowed.inner
        assert calls == dict.fromkeys(VENUES, 1), f"a finisher ran more than once: {calls}"
        assert registry.finalization is result
        assert result.ready == VENUES
        assert registry.phase is RegistryPhase.FINALIZED
    finally:
        registry.close()
    again = staged_registry(world)
    never: dict[VenueId, int] = {}
    raised = _ReentrantFinishers(again, _counted(world, never), propagate=True)
    try:
        refused(lambda: again.finalize(raised), RuntimeError, "VENUE_REGISTRY_FINALIZING")
        assert raised.inner == ["VENUE_REGISTRY_FINALIZING"], raised.inner
        assert never == {}
        assert again.phase is RegistryPhase.STAGED
        assert again.finalization is None
        assert _finalize(again, finishers(world)).ready == VENUES
    finally:
        again.close()


def test_finalize_is_one_time_while_it_reads_its_finishers() -> None:
    check_finalize_is_one_time_while_it_reads_its_finishers()


# --- S7 ---------------------------------------------------------------------------------------


def test_a_foreign_venue_finisher_is_refused_before_anything_runs() -> None:
    world = make_world()
    three = stage_registry(
        [stage_spec(world, venue) for venue in VENUES if venue is not KRAKEN], clock=world.clock
    )
    called: list[VenueId] = []

    def spy(venue: VenueId) -> VenueFinisher:
        genuine = finisher(world, venue)

        def build(parts: VenueParts) -> VenueFinished:
            called.append(venue)
            return genuine(parts)

        return build

    staged = {venue: spy(venue) for venue in three.venues}
    try:
        with pytest.raises(ValueError, match=r"^VENUE_FINALIZE_VENUE_NOT_STAGED$"):
            three.finalize({**staged, KRAKEN: spy(KRAKEN)})
        wrong: tuple[object, ...] = (
            [(BINANCE, staged[BINANCE])],  # not a mapping
            {"BINANCE": staged[BINANCE]},  # a key that is not exactly a VenueId
            {BINANCE: 5},  # a value that is not callable
        )
        for given in wrong:
            with pytest.raises(ValueError, match=r"^VENUE_FINALIZE_REFUSED$"):
                three.finalize(cast("Mapping[VenueId, VenueFinisher]", given))
        assert called == []
        assert three.phase is RegistryPhase.STAGED
        assert three.finalization is None
        result = three.finalize(staged)
        assert result.ready == (BINANCE, BYBIT, OKX)
        assert called == [BINANCE, BYBIT, OKX]
        assert not three.is_connected(KRAKEN)
        assert three.accounts.account(BOOK, KRAKEN) is None
        for call in (
            lambda: three.parts(KRAKEN),
            lambda: three.account_port(KRAKEN),
            lambda: three.bundle(KRAKEN),
            lambda: three.build_state(KRAKEN),
        ):
            refused(call, ValueError, "VENUE_NOT_CONNECTED")
    finally:
        three.close()


# --- S8 and S9: Root's condition --------------------------------------------------------------


@dataclass
class _Rooted:
    """Root's scenario (2026-11-07 09:24) right after its finalize."""

    world: World
    registry: VenueRegistry
    result: RegistryFinalization
    seeds: dict[VenueId, AccountState]
    persisted: list[tuple[VenueId, RiskBook]]
    parts: dict[VenueId, VenueParts]
    ports: dict[VenueId, VenueAccountPort]
    accounts: RegistryAccounts
    binance: dict[RiskBook, StartLane]
    okx: VenueFinished


def _root_condition() -> _Rooted:
    """Four connected venues, LIVE seeded and PAPER declared: Kraken's finisher raises, OKX's
    returns lanes of BINANCE (another venue's plans), Bybit has none, Binance's is genuine."""
    seeds = _seeds()
    persisted: list[tuple[VenueId, RiskBook]] = []

    def persist(venue: VenueId) -> Callable[[RiskBook, AccountState], None]:
        return lambda book, _account: persisted.append((venue, book))

    world = make_world(seed=seeds, persist=persist)
    registry = staged_registry(world, TWO_BOOKS)
    built: dict[str, Any] = {}

    def binance(parts: VenueParts) -> VenueFinished:
        built["binance"] = fake_lanes(world, BINANCE, parts, TWO_BOOKS)
        return VenueFinished(lanes=built["binance"], guard=FakeGuard(BINANCE))

    def okx(parts: VenueParts) -> VenueFinished:
        lanes = fake_lanes(world, OKX, parts, TWO_BOOKS, ledger=BINANCE)
        built["okx"] = VenueFinished(lanes=lanes, guard=FakeGuard(OKX))
        return cast("VenueFinished", built["okx"])

    def kraken(_parts: VenueParts) -> VenueFinished:
        raise RuntimeError("the desk could not be built: not a message to keep")

    parts = {venue: registry.parts(venue) for venue in VENUES}
    ports = {venue: registry.account_port(venue) for venue in VENUES}
    accounts = registry.accounts
    try:
        result = _finalize(registry, {BINANCE: binance, OKX: okx, KRAKEN: kraken})
    except AssertionError:
        registry.close()
        raise
    return _Rooted(
        world=world,
        registry=registry,
        result=result,
        seeds=seeds,
        persisted=persisted,
        parts=parts,
        ports=ports,
        accounts=accounts,
        binance=built["binance"],
        okx=built["okx"],
    )


def check_failed_venues_keep_their_seed_exposure() -> None:
    """Root's condition: every connected venue is retained with its parts, seed and port; the
    three FAILED ones are UNKNOWN right after finalize, their ports answer the SEED object (MV-0:
    counted in full), None for a declared book without a seed, and no lane of another venue is
    installed anywhere. Mutations M21-S2, M21-S3, M21-S4 and M21-3 break it."""
    rooted = _root_condition()
    registry, result = rooted.registry, rooted.result
    try:
        assert registry.venues == VENUES, "a FAILED venue was dropped"
        assert all(registry.is_connected(venue) for venue in VENUES)
        assert result is registry.finalization
        assert result.ready == (BINANCE,)
        assert {
            venue: (failure.fault, failure.error) for venue, failure in result.failed.items()
        } == {
            BYBIT: (FinalizeFault.NO_FINISHER, "VENUE_FINALIZE_NO_FINISHER"),
            OKX: (FinalizeFault.LANES_REFUSED, "VENUE_BUNDLE_LANE_REFUSED"),
            KRAKEN: (FinalizeFault.FINISH_RAISED, "RuntimeError"),
        }
        assert tuple(result.failed) == FAILED_THREE
        # LIVE is seeded and counts in full; PAPER is declared without a seed: not counted, and
        # recorded so (MV-0 holds for the seeded books only).
        unseeded = {venue: failure.unseeded for venue, failure in result.failed.items()}
        assert unseeded == dict.fromkeys(FAILED_THREE, (RiskBook.PAPER,)), unseeded
        assert registry.unknown == frozenset(FAILED_THREE), "FAILED venues not UNKNOWN at once"
        assert tuple(bundle.venue for bundle in registry.bundles()) == (BINANCE,)
        assert registry.accounts is rooted.accounts
        for venue in FAILED_THREE:
            assert registry.build_state(venue) is VenueBuildState.FAILED
            assert registry.parts(venue) is rooted.parts[venue]
            assert registry.account_port(venue) is rooted.ports[venue]
            assert registry.books(venue) == (RiskBook.PAPER, BOOK)
            held = registry.account_port(venue).account(BOOK, venue)
            assert held is rooted.seeds[venue], f"{venue.value}'s exposure was dropped"
            assert registry.accounts.account(BOOK, venue) is rooted.seeds[venue]
            assert registry.account_port(venue).account(RiskBook.PAPER, venue) is None
            refused(partial(registry.bundle, venue), ValueError, "VENUE_BUNDLE_FAILED")
            refused(
                partial(registry.clear_unknown, venue), RuntimeError, "VENUE_REGISTRY_VENUE_FAILED"
            )
            registry.mark_unknown(venue)
        assert registry.unknown == frozenset(FAILED_THREE)
        # Bybit's BTC still counts in full in the aggregate book (one bet per coin).
        held = registry.account_port(BYBIT).account(BOOK, BYBIT)
        assert held is not None
        inputs = live_three_venues(unknown(BYBIT), bybit=held)
        assert CoinHolding(BYBIT_BTC.key, "BTC") in coin_holdings(book_exposures(inputs, TERMS))
        # The lanes OKX returned (of BINANCE) are kept for their owner, never installed.
        okx = result.failed[OKX].returned
        assert okx is rooted.okx
        assert all(lane.venue_id is BINANCE for lane in okx.lanes.values())
        installed = registry.bundle(BINANCE).lanes
        assert all(installed[book] is rooted.binance[book] for book in TWO_BOOKS)
        assert result.failed[KRAKEN].returned is None
        assert rooted.persisted == [], "a FAILED venue's seed was written over"
    finally:
        registry.close()


def test_failed_venues_keep_their_seed_exposure() -> None:
    check_failed_venues_keep_their_seed_exposure()


def check_a_failed_venue_does_not_stop_the_others() -> None:
    """VenueStart on Root's registry: before S0 one UNKNOWN record per FAILED venue and HALTED
    rows for its books; Binance runs S0-S11 on its own lane to RUNNING and protects; nothing
    reaches a FAILED venue; the aggregate is restored with them UNKNOWN; only Binance may resume
    LIVE; the start is HALTED. Mutations M21-S4 and M21-S8 break it."""
    rooted = _root_condition()
    world, registry, result = rooted.world, rooted.registry, rooted.result
    try:
        start = VenueStart(registry, world.ports())
        assert start.entry_refusal(BOOK, KRAKEN) is RiskCode.VENUE_STATE_UNKNOWN  # before run
        report = asyncio.run(_run(start))
        labels = _labels(world)
        assert labels[:3] == [f"{venue.value}:UNKNOWN" for venue in FAILED_THREE], labels
        assert labels[3:6] == GLOBAL, labels
        assert _venue_steps(world, BINANCE) == LANE
        assert world.ledgers[BINANCE].protected()
        for venue in FAILED_THREE:
            reason = f"FINALIZE:{result.failed[venue].fault.value}:UNSEEDED=PAPER"
            assert (report.venues[venue].unknown, report.venues[venue].reason) == (True, reason)
            assert f"{venue.value}:UNKNOWN:{reason}" in report.reasons
            assert _venue_steps(world, venue) == []
            assert world.ledgers[venue].log == []
            assert world.streams[venue].opened == 0
            assert world.sources[venue].calls == 0
            assert start.entry_refusal(BOOK, venue) is RiskCode.VENUE_STATE_UNKNOWN
            assert registry.account_port(venue).account(BOOK, venue) is rooted.seeds[venue]
        assert report.states == {
            (BOOK, BINANCE): StartState.RUNNING,
            (RiskBook.PAPER, BINANCE): StartState.RUNNING,
            **{(book, venue): StartState.HALTED for venue in FAILED_THREE for book in TWO_BOOKS},
        }
        assert start.entry_refusal(BOOK, BINANCE) is None
        assert world.aggregate.calls == [(True, frozenset(FAILED_THREE))]
        assert report.aggregate_open
        assert report.live_venues == {BINANCE}
        assert report.state is StartState.HALTED
        assert world.notices == ["RECOVERY_HALTED"]
        assert registry.unknown == frozenset(FAILED_THREE)
        assert {venue for venue, _ in rooted.persisted} == {BINANCE}
    finally:
        registry.close()


def test_a_failed_venue_does_not_stop_the_others() -> None:
    check_a_failed_venue_does_not_stop_the_others()


# --- S10 --------------------------------------------------------------------------------------


def check_a_guard_shared_by_two_venues_fails_both() -> None:
    """One Guard object returned for OKX and Bybit: both FAILED (SHARED_PART), Binance and Kraken
    READY. Mutation M21-S7 drops the shared-guard check."""
    world = make_world()
    registry = staged_registry(world)
    shared = FakeGuard(OKX)

    def with_shared(venue: VenueId) -> VenueFinisher:
        def build(parts: VenueParts) -> VenueFinished:
            return VenueFinished(lanes=fake_lanes(world, venue, parts, (BOOK,)), guard=shared)

        return build

    try:
        result = _finalize(
            registry, {**finishers(world), OKX: with_shared(OKX), BYBIT: with_shared(BYBIT)}
        )
        assert result.ready == (BINANCE, KRAKEN), result
        assert {venue: failure.fault for venue, failure in result.failed.items()} == {
            BYBIT: FinalizeFault.SHARED_PART,
            OKX: FinalizeFault.SHARED_PART,
        }
        for venue in (BYBIT, OKX):
            returned = result.failed[venue].returned
            assert returned is not None
            assert returned.guard is shared
        assert registry.unknown == {BYBIT, OKX}
        _no_ready_part_returned(registry, result)
    finally:
        registry.close()


def test_a_guard_shared_by_two_venues_fails_both() -> None:
    check_a_guard_shared_by_two_venues_fails_both()


def _no_ready_part_returned(registry: VenueRegistry, result: RegistryFinalization) -> None:
    """No READY venue's Guard or lane is in a refused ``returned`` (its owner disposes those)."""
    ready = {
        id(item) for bundle in registry.bundles() for item in (bundle.guard, *bundle.lanes.values())
    }
    for failure in result.failed.values():
        returned = failure.returned
        if returned is None:
            continue
        held: object = returned.lanes  # a refused result's lanes may be anything
        lanes = dict(held) if isinstance(held, Mapping) else {}
        given = {id(returned.guard), *(id(lane) for lane in lanes.values())}
        assert not ready & given, f"{failure.venue.value}'s refused result holds a READY part"


def _keeping(world: World, built: dict[VenueId, VenueFinished], venue: VenueId) -> VenueFinisher:
    """The genuine finisher of ``venue``, its result kept in ``built``."""
    genuine = finisher(world, venue)

    def build(parts: VenueParts) -> VenueFinished:
        built[venue] = genuine(parts)
        return built[venue]

    return build


def check_a_lane_returned_for_two_venues_fails_the_ready_holder() -> None:
    """A lane is one venue's alone, as a Guard is. OKX's finisher returns Binance's very lane
    objects (LANES_REFUSED on OKX: Binance's plans): Binance, which would be READY holding them,
    fails SHARED_PART. Kraken's returns Bybit's lane as its guard (GUARD_REFUSED): Bybit fails
    SHARED_PART. Every other venue is READY, and no READY venue's lane or Guard is ever in a
    refused ``returned``. Mutation M21-S10 checks the guards only (M21-S7 drops the check)."""
    world = make_world()
    registry = staged_registry(world)
    built: dict[VenueId, VenueFinished] = {}

    def okx(_parts: VenueParts) -> VenueFinished:
        return VenueFinished(lanes=dict(built[BINANCE].lanes), guard=FakeGuard(OKX))

    try:
        result = _finalize(
            registry,
            {**finishers(world), BINANCE: _keeping(world, built, BINANCE), OKX: okx},
        )
        assert result.ready == (BYBIT, KRAKEN), result
        assert {venue: failure.fault for venue, failure in result.failed.items()} == {
            BINANCE: FinalizeFault.SHARED_PART,
            OKX: FinalizeFault.LANES_REFUSED,
        }
        assert result.failed[BINANCE].error == "VENUE_REGISTRY_SHARED_PART"
        assert result.failed[BINANCE].returned is built[BINANCE]
        returned = result.failed[OKX].returned
        assert returned is not None
        assert returned.lanes[BOOK] is built[BINANCE].lanes[BOOK]
        assert registry.unknown == {BINANCE, OKX}
        _no_ready_part_returned(registry, result)
    finally:
        registry.close()
    registry = staged_registry(world)
    built.clear()

    def kraken(parts: VenueParts) -> VenueFinished:
        lane = built[BYBIT].lanes[BOOK]
        return VenueFinished(
            lanes=fake_lanes(world, KRAKEN, parts, (BOOK,)), guard=cast("GuardJobs", lane)
        )

    try:
        result = _finalize(
            registry, {**finishers(world), BYBIT: _keeping(world, built, BYBIT), KRAKEN: kraken}
        )
        assert result.ready == (BINANCE, OKX), result
        assert {venue: failure.fault for venue, failure in result.failed.items()} == {
            BYBIT: FinalizeFault.SHARED_PART,
            KRAKEN: FinalizeFault.GUARD_REFUSED,
        }
        _no_ready_part_returned(registry, result)
    finally:
        registry.close()


def test_a_lane_returned_for_two_venues_fails_the_ready_holder() -> None:
    check_a_lane_returned_for_two_venues_fails_the_ready_holder()


# --- S11 --------------------------------------------------------------------------------------


def test_lanes_must_cover_exactly_the_declared_books() -> None:
    world = make_world()
    registry = staged_registry(world, TWO_BOOKS)
    extra = frozenset({*TWO_BOOKS, RiskBook.SIMULATION})
    try:
        result = registry.finalize(
            {
                **finishers(world, TWO_BOOKS),
                OKX: finisher(world, OKX, frozenset({BOOK})),  # a book dropped
                KRAKEN: finisher(world, KRAKEN, extra),  # a book added
            }
        )
        assert result.ready == (BINANCE, BYBIT)
        for venue in (OKX, KRAKEN):
            failure = result.failed[venue]
            assert (failure.fault, failure.error) == (
                FinalizeFault.BOOKS_CHANGED,
                "VENUE_FINALIZE_BOOKS_CHANGED",
            )
            assert failure.returned is not None
            assert registry.books(venue) == (RiskBook.PAPER, BOOK)
    finally:
        registry.close()
    with pytest.raises(ValueError, match=r"^VENUE_STAGE_SEED_BOOK_REFUSED$"):
        stage_registry(
            [stage_spec(make_world(seed={OKX: _seeds()[OKX]}), OKX, frozenset({RiskBook.PAPER}))],
            clock=world.clock,
        )


# --- S12 --------------------------------------------------------------------------------------


def test_no_placeholder_result_is_installed() -> None:
    world = make_world()
    registry = staged_registry(world)
    kept: dict[VenueId, VenueFinished] = {}

    def no_guard(parts: VenueParts) -> VenueFinished:
        lanes = fake_lanes(world, BINANCE, parts, (BOOK,))
        kept[BINANCE] = VenueFinished(lanes=lanes, guard=cast("GuardJobs", None))
        return kept[BINANCE]

    def not_finished(parts: VenueParts) -> VenueFinished:
        made = (fake_lanes(world, BYBIT, parts, (BOOK,)), FakeGuard(BYBIT))
        return cast("VenueFinished", made)

    def pairs(parts: VenueParts) -> VenueFinished:
        rows = list(fake_lanes(world, OKX, parts, (BOOK,)).items())
        kept[OKX] = VenueFinished(
            lanes=cast("Mapping[RiskBook, StartLane]", rows), guard=FakeGuard(OKX)
        )
        return kept[OKX]

    def empty(_parts: VenueParts) -> VenueFinished:
        kept[KRAKEN] = VenueFinished(lanes={}, guard=FakeGuard(KRAKEN))
        return kept[KRAKEN]

    try:
        result = registry.finalize(
            {BINANCE: no_guard, BYBIT: not_finished, OKX: pairs, KRAKEN: empty}
        )
        assert result.ready == ()
        assert registry.bundles() == ()
        assert {
            venue: (failure.fault, failure.error) for venue, failure in result.failed.items()
        } == {
            BINANCE: (FinalizeFault.GUARD_REFUSED, "VENUE_BUNDLE_REFUSED"),
            BYBIT: (FinalizeFault.FINISH_REFUSED, "VENUE_FINALIZE_FINISH_REFUSED"),
            OKX: (FinalizeFault.LANES_REFUSED, "VENUE_FINALIZE_LANES_REFUSED"),
            KRAKEN: (FinalizeFault.LANES_REFUSED, "VENUE_BUNDLE_LANE_REFUSED"),
        }
        assert result.failed[BYBIT].returned is None
        for venue, returned in kept.items():
            assert result.failed[venue].returned is returned, venue
        assert registry.unknown == set(VENUES)
        # No venue has a seed here: every declared book is unseeded (nothing of it is counted).
        assert all(failure.unseeded == (BOOK,) for failure in result.failed.values())
        assert all(registry.accounts.account(BOOK, venue) is None for venue in VENUES)
    finally:
        registry.close()


# --- S13 --------------------------------------------------------------------------------------


def test_a_base_exception_leaves_the_registry_unfinalized_and_closable() -> None:
    world = make_world()
    registry = staged_registry(world)

    def interrupted(_parts: VenueParts) -> VenueFinished:
        raise KeyboardInterrupt

    try:
        with pytest.raises(KeyboardInterrupt):
            registry.finalize({**finishers(world), OKX: interrupted})
        assert registry.phase is RegistryPhase.FINALIZING
        assert registry.finalization is None
        assert registry.unknown == frozenset()
        assert registry.build_state(BINANCE) is VenueBuildState.STAGED  # nothing committed
        refused(registry.bundles, RuntimeError, "VENUE_REGISTRY_NOT_FINALIZED")
        refused(lambda: registry.finalize({}), RuntimeError, "VENUE_REGISTRY_FINALIZING")
        refused(
            lambda: VenueStart(registry, world.ports()),
            ValueError,
            "VENUE_START_REGISTRY_NOT_FINALIZED",
        )
    finally:
        registry.close()
    assert registry.closed
    refused(lambda: registry.finalize({}), RuntimeError, "VENUE_REGISTRY_CLOSED")


# --- S14 --------------------------------------------------------------------------------------


def test_close_and_wall_step_cover_staged_and_failed_venues() -> None:
    world = make_world()
    registry = staged_registry(world)

    async def rounds() -> None:
        for venue in VENUES:
            await registry.parts(venue).clock.round()

    def usable() -> list[bool]:
        return [registry.parts(venue).clock.usable() for venue in VENUES]

    try:
        asyncio.run(rounds())
        assert all(usable())
        registry.wall_step()
        assert not any(usable())
        result = registry.finalize({venue: finisher(world, venue) for venue in (BINANCE, BYBIT)})
        assert tuple(result.failed) == (OKX, KRAKEN)
        asyncio.run(rounds())
        assert all(usable())
        registry.wall_step()  # the FAILED venues' estimators too
        assert not any(usable())
        assert asyncio.run(registry.parts(KRAKEN).io.run(lambda: "kraken")) == "kraken"
    finally:
        registry.close()
    registry.close()  # idempotent
    assert registry.closed
    for venue in VENUES:  # every VenueIo, the FAILED venues' included
        with pytest.raises(RuntimeError, match=r"^VENUE_IO_CLOSED$"):
            asyncio.run(registry.parts(venue).io.run(lambda: "late"))
    refused(lambda: VenueStart(registry, world.ports()), ValueError, "VENUE_START_REGISTRY_CLOSED")
    never = staged_registry(world)
    never.close()
    refused(lambda: never.finalize(finishers(world)), RuntimeError, "VENUE_REGISTRY_CLOSED")
    assert never.phase is RegistryPhase.STAGED


# --- S15 --------------------------------------------------------------------------------------


def test_stage_refusals_keep_their_codes() -> None:
    world = make_world()
    seeds = _seeds()
    good = [stage_spec(world, venue) for venue in VENUES]
    okx = good[2]
    assert okx.venue is OKX

    def without_okx(*specs: VenueStageSpec) -> list[VenueStageSpec]:
        return [spec for spec in good if spec.venue is not OKX] + list(specs)

    rows: list[tuple[Sequence[object], str]] = [
        ([], "VENUE_REGISTRY_SPECS_REFUSED"),
        ([*world.specs()], "VENUE_REGISTRY_SPECS_REFUSED"),
        ([*good, okx], "VENUE_REGISTRY_DUPLICATE_VENUE"),
        ([_replace(okx, venue="OKX")], "VENUE_REGISTRY_DUPLICATE_VENUE"),
        (without_okx(_replace(okx, books={BOOK})), "VENUE_STAGE_BOOKS_REFUSED"),
        (without_okx(_replace(okx, books=frozenset())), "VENUE_STAGE_BOOKS_REFUSED"),
        (without_okx(_replace(okx, books=frozenset({"LIVE"}))), "VENUE_STAGE_BOOKS_REFUSED"),
        (
            without_okx(_replace(okx, books=frozenset({RiskBook.PAPER}), seed={BOOK: seeds[OKX]})),
            "VENUE_STAGE_SEED_BOOK_REFUSED",
        ),
        (without_okx(_replace(okx, stream=object())), "VENUE_STAGE_STREAM_REFUSED"),
        (without_okx(_replace(okx, stream=good[0].stream)), "VENUE_REGISTRY_SHARED_PART"),
        (without_okx(_replace(okx, clock_alarm_ms=0)), "VENUE_CLOCK_ALARM_REFUSED"),
        (without_okx(_replace(okx, trip_count=0)), "VENUE_BREAKER_REFUSED"),
        (without_okx(_replace(okx, seed={BOOK: seeds[BYBIT]})), "RECON_ACCOUNT_RETAIN_REFUSED"),
    ]
    for given, code in rows:
        with pytest.raises(ValueError, match=f"^{code}$"):
            stage_registry(cast("list[VenueStageSpec]", given), clock=world.clock)
    stage_registry(good, clock=world.clock).close()  # each row's own change is what is refused


def _replace(spec: VenueStageSpec, **changes: object) -> VenueStageSpec:
    """A copy of ``spec`` with ``changes``, wrong types included (a frozen dataclass checks
    nothing itself; ``stage_registry`` does)."""
    values = {item.name: getattr(spec, item.name) for item in fields(VenueStageSpec)}
    values.update(changes)
    return VenueStageSpec(**values)


# --- S17 --------------------------------------------------------------------------------------


def _called_name(node: ast.Call) -> str:
    func = node.func
    if isinstance(func, ast.Name):
        return func.id
    if isinstance(func, ast.Attribute):
        return func.attr
    return ""


def test_the_registry_builds_no_lane_or_guard() -> None:
    """The product registry never makes a lane or a Guard of its own (no dummy, no placeholder):
    only the two Protocols name ``boot_read`` and ``run_due``, nothing named ``...Lane`` or
    ``...Guard`` is ever called, and the parts, ports and ``accounts`` are assigned in
    ``VenueRegistry._open`` only (so ``finalize`` never re-creates one)."""
    tree = ast.parse(REGISTRY_SOURCE.read_text(encoding="utf-8"))
    implementers = {
        node.name: [ast.unparse(base) for base in node.bases]
        for node in ast.walk(tree)
        if isinstance(node, ast.ClassDef)
        and any(
            isinstance(item, ast.FunctionDef | ast.AsyncFunctionDef)
            and item.name in {"boot_read", "run_due"}
            for item in node.body
        )
    }
    assert implementers == {"StartLane": ["Protocol"], "GuardJobs": ["Protocol"]}
    calls = {_called_name(node) for node in ast.walk(tree) if isinstance(node, ast.Call)}
    assert not {name for name in calls if name.endswith(("Lane", "Guard"))}
    registry_class = next(
        node
        for node in tree.body
        if isinstance(node, ast.ClassDef) and node.name == "VenueRegistry"
    )
    assigners: set[str] = set()
    for function in registry_class.body:
        if not isinstance(function, ast.FunctionDef):
            continue
        for node in ast.walk(function):
            targets = (
                node.targets
                if isinstance(node, ast.Assign)
                else [node.target]
                if isinstance(node, ast.AnnAssign | ast.AugAssign)
                else []
            )
            if any(
                isinstance(target, ast.Attribute) and target.attr in MADE_ONCE for target in targets
            ):
                assigners.add(function.name)
    assert assigners == {"_open"}
    finalize = next(
        node
        for node in registry_class.body
        if isinstance(node, ast.FunctionDef) and node.name == "finalize"
    )
    assert "_open" not in {
        _called_name(node) for node in ast.walk(finalize) if isinstance(node, ast.Call)
    }


# --- S16 --------------------------------------------------------------------------------------

BUNDLE_PARTS: Final = ("governor", "clock", "accounts", "breaker", "io")


def test_legacy_build_registry_is_unchanged_and_equals_stage_then_finalize() -> None:
    """``build_registry`` keeps its behaviour (FINALIZED at construction, every venue READY, its
    own exceptions); staging the same fields and finalizing with the same factories gives the
    same venues, alarms, part types, served seeds and the very lane and Guard objects the
    factories made.

    One difference is deliberate and not covered by "equals": in the legacy path
    ``registry.parts(v)`` is a NEW ``VenueParts`` container (stable per registry) whose every
    field is the bundle's own object, NOT the container ``build_registry`` handed to
    ``spec.lanes``/``spec.guard`` (``==`` holds, ``is`` does not). Only the staged path
    guarantees ``parts(v) is`` the finisher's argument (S4); no consumer may rely on container
    identity in the legacy path."""
    world = make_world(seed={BYBIT: BYBIT_HOLDS_BTC})
    legacy = world.registry()
    staged = staged_registry(world)
    made: dict[VenueId, VenueFinished] = {}

    def via(spec: VenueSpec) -> VenueFinisher:
        def build(parts: VenueParts) -> VenueFinished:
            made[spec.venue] = VenueFinished(lanes=spec.lanes(parts), guard=spec.guard(parts))
            return made[spec.venue]

        return build

    try:
        result = staged.finalize({spec.venue: via(spec) for spec in world.specs()})
        assert legacy.phase is RegistryPhase.FINALIZED
        assert legacy.finalization == RegistryFinalization(ready=VENUES, failed={})
        assert result == legacy.finalization
        refused(lambda: legacy.finalize({}), RuntimeError, "VENUE_REGISTRY_ALREADY_FINALIZED")
        assert staged.venues == legacy.venues == VENUES
        for venue in VENUES:
            old, new = legacy.bundle(venue), staged.bundle(venue)
            view = legacy.parts(venue)
            assert legacy.build_state(venue) is VenueBuildState.READY
            assert staged.build_state(venue) is VenueBuildState.READY
            assert all(getattr(view, name) is getattr(old, name) for name in BUNDLE_PARTS)
            assert view.locks is legacy.locks
            assert legacy.parts(venue) is view  # a new container, but one per registry
            assert legacy.books(venue) == old.books == staged.books(venue) == new.books
            assert [type(getattr(new, name)) for name in BUNDLE_PARTS] == [
                type(getattr(old, name)) for name in BUNDLE_PARTS
            ]
            assert new.clock.alarm_ms == old.clock.alarm_ms
            assert new.stream is old.stream
            assert new.guard is made[venue].guard
            assert all(new.lanes[book] is made[venue].lanes[book] for book in new.books)
            served = staged.account_port(venue).account(BOOK, venue)
            assert served == legacy.account_port(venue).account(BOOK, venue)
        assert staged.account_port(BYBIT).account(BOOK, BYBIT) is BYBIT_HOLDS_BTC
    finally:
        legacy.close()
        staged.close()


def test_legacy_build_registry_still_raises_globally() -> None:
    """The legacy builder still raises globally, with the same exceptions as before, and a
    registry made directly from bundles is FINALIZED with every venue READY."""
    world = make_world()
    specs = world.specs()

    def boom(_parts: VenueParts) -> Mapping[RiskBook, StartLane]:
        raise RuntimeError("factory")

    with pytest.raises(RuntimeError, match=r"^factory$"):
        build_registry(
            [spec if spec.venue is not OKX else replace(spec, lanes=boom) for spec in specs],
            clock=world.clock,
        )
    misrouted = [
        spec if spec.venue is not OKX else replace(spec, lanes=specs[0].lanes) for spec in specs
    ]
    with pytest.raises(ValueError, match=r"^VENUE_BUNDLE_LANE_REFUSED$"):
        build_registry(misrouted, clock=world.clock)
    shared = [
        spec if spec.venue is not OKX else replace(spec, stream=specs[0].stream) for spec in specs
    ]
    with pytest.raises(ValueError, match=r"^VENUE_REGISTRY_SHARED_PART$"):
        build_registry(shared, clock=world.clock)
    registry = world.registry()
    try:
        direct = VenueRegistry(
            (registry.bundle(BINANCE), registry.bundle(OKX)), locks=registry.locks
        )
        assert direct.phase is RegistryPhase.FINALIZED
        assert direct.venues == (BINANCE, OKX)
        assert direct.finalization == RegistryFinalization(ready=(BINANCE, OKX), failed={})
    finally:
        registry.close()
