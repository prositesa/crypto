"""MV21 test support: four fake venues, their start lanes, the registry and the start ports.

The four venues are every ``VenueId`` (.cache/kr-design/PLAN.md line 2180: "Three venues" reads
"four venues" in the MV21 registry); Kraken is a PF_XBTUSD book settled in USD.

Each fake venue is a ``Ledger``: its open positions, the stops resting on it, our working entries
and its request log (every write that reached it). A ledger with a directory is a JSON file that
every write replaces atomically (written, fsynced, renamed), so a SIGKILLed child leaves the
venue exactly as the venue took it (tests/unit/sys/venues/mv21_start_child.py). Protection is
placed only where none rests (check before place), which is what makes a restart idempotent; the
request log is the oracle of "one protection per position, never a second".

``FakeLane`` is a ``StartLane`` of one venue over its ledger; a ``gate`` holds its S5 read until
set (the stuck venue), ``hook`` is told "PLACED" and "CANCELLED" after each write (the kill
points inside S7 and S8). ``reconcile`` feeds the registry's ``RetainedAccountReader`` the
venue's reconciled account (the E13 projection's place), whose ``persist`` writes it next to the
ledger, so a restart is seeded with it (MV-0; a test-only stand-in where no Core Store is opened,
the start kill tests). A world given ``persist`` (a factory of each venue's port) hands it to the
product store instead (``trader.store.repos.account_seed.AccountSeedStore``, test_seed_kill.py),
over a directory of ledgers only (``ledger_directory``). A ``hung`` venue's time endpoint and
private stream never answer until its
``holds`` event is set (the usual way a venue is down). No host clock is read: one
``ManualClock``.

The staged registry of E17 (``stage_registry`` then ``finalize``) has its own helpers at the end
(``stage_spec``, ``staged_registry``, ``fake_lanes``, ``finisher``, ``finishers``) over the same
world, so the legacy ``World.specs``/``World.registry`` stay exactly as they were.
"""

import asyncio
import json
import os
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field
from decimal import Decimal
from pathlib import Path
from typing import Final

from tests.unit.risk.book_support import held
from tests.unit.risk.input_support import (
    NOW_UTC_NS,
    make_account,
    make_bybit_spec,
    make_okx_spec,
    make_pool,
    make_spec,
)
from trader.adapters.binance.budget import WeightBudget
from trader.execution.rate import VenueRatePolicy
from trader.recon.recovery import BootClockGate, JournalScan, SafeBoxState, SafeBoxStatus
from trader.recon.repairs import RepairOutcome, RepairResult
from trader.sys.venues.registry import (
    LaneRead,
    StartLane,
    VenueFinished,
    VenueFinisher,
    VenueParts,
    VenueRegistry,
    VenueSpec,
    VenueStageSpec,
    build_registry,
    stage_registry,
)
from trader.sys.venues.start import (
    VenueStart,
    VenueStartPorts,
    VenueStartReport,
    VenueStepRecord,
)
from trader_domain.clock import NS_PER_MS, FakeProbe, FakeTimeSource, ManualClock
from trader_domain.recon_model import AccountProjection, RepairKind
from trader_domain.risk_codes import RiskCode
from trader_domain.risk_inputs import AccountState, InstrumentRiskSpec
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_state import StateStatus
from trader_domain.venues import ContractVenue, InstrumentKey, VenueId

NS: Final = 1_000_000_000
START_MONO_NS: Final = 1_000 * NS
VENUES: Final = (VenueId.BINANCE, VenueId.BYBIT, VenueId.OKX, VenueId.KRAKEN)
BOOK: Final = RiskBook.LIVE
STABLE_S: Final = 31
"""K1: realtime minus monotonic stable for 30 s before the first signed request."""
DEADLINE_S: Final = 1.0
"""The venue deadline of these tests (real seconds of the event loop; the product's is 120)."""
STEP_DEADLINE_S: Final = 2.0
OUTER_S: Final = 5.0
"""The bound of a whole scenario: far above DEADLINE_S, so only a start that waits for the stuck
venue (M21-1) runs into it."""
KRAKEN_SPEC: Final = make_spec(
    symbol="PF_XBTUSD",
    venue=ContractVenue.KRAKEN_PF,
    quote_asset="USD",
    margin_asset="USD",
    tick=Decimal(1),
    step=Decimal("0.0001"),
    min_qty=Decimal("0.0001"),
    max_qty=Decimal(1200),
    market_step=Decimal("0.0001"),
    market_min_qty=Decimal("0.0001"),
    market_max_qty=Decimal(1200),
    min_notional=None,
    percent_price_up=None,
    percent_price_down=None,
    market_take_bound=None,
    trigger_protect=None,
    liquidation_fee=None,
    underlying_sub_types=None,
    delivery_ms=None,
    onboard_ms=None,
    position_control_side=None,
)
"""The PF_XBTUSD spec as tests/unit/domain/test_venues.py maps the Kraken LIVE instruments row
(tick 1, a step of 0.0001 BTC, no minimum notional), a crypto perpetual (KR1)."""
SPECS: Final[Mapping[VenueId, InstrumentRiskSpec]] = {
    VenueId.BINANCE: make_spec(),
    VenueId.BYBIT: make_bybit_spec(),
    VenueId.OKX: make_okx_spec(),
    VenueId.KRAKEN: KRAKEN_SPEC,
}
QUANTITY: Final = {
    VenueId.BINANCE: "0.030",
    VenueId.BYBIT: "0.01",
    VenueId.OKX: "1",
    VenueId.KRAKEN: "0.0010",
}
ENTRY: Final = "entL00000000000000000000000000ID"
"""The client id of our resting entry on every fake venue (S8 cancels it)."""


def _atomic_write(path: Path, text: str) -> None:
    scratch = path.with_suffix(path.suffix + ".tmp")
    with scratch.open("w", encoding="utf-8") as handle:
        handle.write(text)
        handle.flush()
        os.fsync(handle.fileno())
    scratch.replace(path)


@dataclass
class Ledger:
    """What one fake venue holds, and every write that reached it."""

    venue: VenueId
    path: Path | None = None
    positions: dict[str, str] = field(default_factory=dict)
    stops: dict[str, list[str]] = field(default_factory=dict)
    entries: list[str] = field(default_factory=list)
    log: list[str] = field(default_factory=list)

    @classmethod
    def fresh(cls, venue: VenueId, directory: Path | None = None) -> "Ledger":
        """One open position without a stop and one resting entry of ours."""
        path = None if directory is None else directory / f"{venue.value}.ledger.json"
        ledger = cls(
            venue,
            path,
            positions={SPECS[venue].symbol: QUANTITY[venue]},
            entries=[ENTRY],
        )
        ledger.save()
        return ledger

    @classmethod
    def load(cls, venue: VenueId, directory: Path) -> "Ledger":
        path = directory / f"{venue.value}.ledger.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        return cls(venue, path, data["positions"], data["stops"], data["entries"], data["log"])

    def save(self) -> None:
        if self.path is None:
            return
        data = {
            "positions": self.positions,
            "stops": self.stops,
            "entries": self.entries,
            "log": self.log,
        }
        _atomic_write(self.path, json.dumps(data, sort_keys=True))

    def place_stop(self, symbol: str) -> bool:
        if self.stops.get(symbol):
            return False
        self.stops[symbol] = [f"stp-{self.venue.value}-{symbol}"]
        self.log.append(f"STOP:{symbol}")
        self.save()
        return True

    def cancel_entry(self, client_id: str) -> None:
        self.entries.remove(client_id)
        self.log.append(f"CANCEL:{client_id}")
        self.save()

    def protected(self) -> bool:
        return all(len(self.stops.get(symbol, ())) == 1 for symbol in self.positions)


def account_of(venue: VenueId, ledger: Ledger, as_of_utc_ns: int) -> AccountState:
    """The venue's reconciled account as the E13 projection would build it."""
    spec = SPECS[venue]
    return make_account(
        venue_id=venue,
        durable=True,
        as_of_utc_ns=as_of_utc_ns,
        pools=(make_pool(venue=spec.venue, asset=spec.margin_asset),),
        positions=tuple(
            held(spec, quantity=Decimal(quantity)) for quantity in ledger.positions.values()
        ),
    )


class FakeLane:
    """A ``StartLane`` of one book on one fake venue (module docstring)."""

    def __init__(  # noqa: PLR0913 - each fault of the fake is its own keyword
        self,
        ledger: Ledger,
        parts: VenueParts,
        clock: ManualClock,
        *,
        book: RiskBook = BOOK,
        gate: asyncio.Event | None = None,
        hook: Callable[[str], None] | None = None,
        notes: list[str] | None = None,
        fail_at: str | None = None,
    ) -> None:
        self._ledger = ledger
        self._parts = parts
        self._clock = clock
        self._book = book
        self._gate = gate
        self._hook = hook
        self._notes = notes if notes is not None else []
        self._fail_at = fail_at
        self._reconciled = False

    @property
    def book(self) -> RiskBook:
        return self._book

    @property
    def venue_id(self) -> VenueId:
        return self._ledger.venue

    @property
    def halted(self) -> bool:
        return False

    def _note(self, what: str) -> None:
        self._notes.append(f"{self._ledger.venue.value}:{what}")
        if self._fail_at == what:
            raise RuntimeError(what)

    def _key(self, symbol: str) -> InstrumentKey:
        return InstrumentKey(SPECS[self._ledger.venue].venue, symbol)

    async def boot_read(self) -> LaneRead:
        if self._gate is not None:
            await self._gate.wait()
        self._note("READ")
        return LaneRead(read=True)

    async def protect_first(self) -> tuple[RepairOutcome, ...]:
        outcomes: list[RepairOutcome] = []
        for symbol in sorted(self._ledger.positions):
            if self._ledger.place_stop(symbol):
                self._note("PROTECT")
                if self._hook is not None:
                    self._hook("PLACED")
                outcomes.append(
                    RepairOutcome(
                        RepairKind.PROTECT, self._key(symbol), symbol, RepairResult.DONE, "PLACED"
                    )
                )
        return tuple(outcomes)

    async def cancel_entries(self, *, entry_gate: bool) -> tuple[RepairOutcome, ...]:
        if not entry_gate:
            return ()
        outcomes: list[RepairOutcome] = []
        for client_id in list(self._ledger.entries):
            self._ledger.cancel_entry(client_id)
            self._note("CANCEL")
            if self._hook is not None:
                self._hook("CANCELLED")
            outcomes.append(
                RepairOutcome(RepairKind.CANCEL_BY_ID, None, client_id, RepairResult.DONE, "")
            )
        return tuple(outcomes)

    async def reconcile(self) -> bool:
        self._note("RECONCILE")
        self._reconciled = self._ledger.protected() and not self._ledger.entries
        if self._reconciled:
            account = account_of(self._ledger.venue, self._ledger, self._clock.now_utc_ns())
            self._parts.accounts.update(
                self._book,
                self._ledger.venue,
                AccountProjection(account=account, missing=()),
                self._clock.monotonic_ns(),
            )
        return self._reconciled

    def reconciled(self) -> bool:
        return self._reconciled

    async def settle(self) -> None:
        await self.reconcile()

    def release_streams(self) -> None:
        return None

    def stable(self) -> bool:
        return self._reconciled

    def entry_code(self) -> RiskCode | None:
        return None if self._reconciled else RiskCode.RECONCILIATION_PENDING


class FakeStream:
    """A venue's private stream; ``opened`` counts the open attempts that reached the venue (a
    stream login is a signed request: K1). A ``hold`` keeps every open hanging until set."""

    def __init__(self, *, up: bool = True, hold: asyncio.Event | None = None) -> None:
        self.up = up
        self.opened = 0
        self._hold = hold

    async def open(self) -> bool:
        self.opened += 1
        if self._hold is not None:
            await self._hold.wait()
        return self.up


class FakeGuard:
    """The Guard jobs of one venue (``GuardJobs``): nothing pending in these tests."""

    def __init__(self, venue: VenueId) -> None:
        self.venue = venue

    def pending(self) -> tuple[object, ...]:
        return ()

    async def run_due(self) -> tuple[object, ...]:
        return ()


class AsyncTime:
    """The asynchronous face of a scripted exchange clock; a ``hold`` keeps every probe hanging
    until set (a time endpoint that does not answer)."""

    def __init__(self, source: FakeTimeSource, hold: asyncio.Event | None = None) -> None:
        self.source = source
        self._hold = hold

    async def server_time_ms(self) -> int:
        if self._hold is not None:
            await self._hold.wait()
        return self.source.server_time_ms()


@dataclass
class VenueRestore:
    """S9 of one (book, venue) scope: RESTORED only on a reconciled state (``force``: this
    answer whatever the state)."""

    calls: list[bool] = field(default_factory=list)
    force: StateStatus | None = None

    async def restore(self, *, reconciled: bool, corrected_now_ns: int) -> StateStatus:
        assert corrected_now_ns > 0
        self.calls.append(reconciled)
        if self.force is not None:
            return self.force
        return StateStatus.RESTORED if reconciled else StateStatus.UNRESTORED


@dataclass
class AggregateRestore:
    """S9 of the AGGREGATE scope: records which venues were UNKNOWN at that moment (``force``:
    this answer whatever the state)."""

    calls: list[tuple[bool, frozenset[VenueId]]] = field(default_factory=list)
    force: StateStatus | None = None

    async def restore(
        self, *, reconciled: bool, unknown: frozenset[VenueId], corrected_now_ns: int
    ) -> StateStatus:
        assert corrected_now_ns > 0
        self.calls.append((reconciled, unknown))
        if self.force is not None:
            return self.force
        return StateStatus.RESTORED if reconciled else StateStatus.UNRESTORED


def _account_path(directory: Path, venue: VenueId) -> Path:
    return directory / f"{venue.value}.account.json"


def persisted_account(directory: Path, venue: VenueId) -> AccountState | None:
    path = _account_path(directory, venue)
    if not path.exists():
        return None
    return AccountState.model_validate_json(path.read_text(encoding="utf-8"))


def persist_account(directory: Path, venue: VenueId, account: AccountState) -> None:
    _atomic_write(_account_path(directory, venue), account.model_dump_json())


def seed_directory(directory: Path) -> None:
    """Four venues as a crash left them: one unprotected position and one resting entry each,
    and the reconciled account an earlier session kept of each (the durable MV-0 snapshot)."""
    for venue in VENUES:
        ledger = Ledger.fresh(venue, directory)
        persist_account(directory, venue, account_of(venue, ledger, NOW_UTC_NS))


def ledger_directory(directory: Path) -> None:
    """Four venues as a crash left them (as ``seed_directory``) with NO account file: the seed
    of a restart comes from the product store only."""
    for venue in VENUES:
        Ledger.fresh(venue, directory)


type PersistFactory = Callable[[VenueId], Callable[[RiskBook, AccountState], None]]
"""Each venue's ``VenueSpec.persist`` port (the product store's ``persist`` in the seed tests)."""


@dataclass
class World:
    """Everything one start needs: the clock, the ledgers and the recorders."""

    clock: ManualClock
    ledgers: dict[VenueId, Ledger]
    gates: dict[VenueId, asyncio.Event]
    gate: BootClockGate
    streams: dict[VenueId, FakeStream]
    sources: dict[VenueId, FakeTimeSource]
    venue_restores: dict[VenueId, VenueRestore]
    aggregate: AggregateRestore
    holds: dict[VenueId, asyncio.Event] = field(default_factory=dict)
    """The hung venues' holds: their time endpoint and stream answer once it is set."""
    notes: list[str] = field(default_factory=list)
    notices: list[str] = field(default_factory=list)
    records: list[VenueStepRecord] = field(default_factory=list)
    directory: Path | None = None
    hook: Callable[[VenueId, str], None] | None = None
    fail_at: dict[VenueId, str] = field(default_factory=dict)
    seed: dict[VenueId, AccountState] = field(default_factory=dict)
    book: RiskBook = BOOK
    lanes: dict[VenueId, Callable[[VenueParts], Mapping[RiskBook, StartLane]]] = field(
        default_factory=dict
    )
    persist: PersistFactory | None = None
    """When given, each venue's persist port (the file stand-in is not used)."""

    def _persist(self, venue: VenueId) -> Callable[[RiskBook, AccountState], None] | None:
        if self.persist is not None:
            return self.persist(venue)
        directory = self.directory
        if directory is None:
            return None
        return lambda _book, account: persist_account(directory, venue, account)

    def specs(self) -> list[VenueSpec]:
        return [self._spec(venue) for venue in VENUES]

    def _spec(self, venue: VenueId) -> VenueSpec:
        hook = self.hook

        def lanes(parts: VenueParts) -> Mapping[RiskBook, StartLane]:
            told = None if hook is None else (lambda what: hook(venue, what))
            lane = FakeLane(
                self.ledgers[venue],
                parts,
                self.clock,
                book=self.book,
                gate=self.gates.get(venue),
                hook=told,
                notes=self.notes,
                fail_at=self.fail_at.get(venue),
            )
            return {self.book: lane}

        seed = self.seed.get(venue)
        return VenueSpec(
            venue=venue,
            rate_policy=VenueRatePolicy(10, 0.5, 2, 0.5),
            budget_factory=WeightBudget,
            time_source=AsyncTime(self.sources[venue], self.holds.get(venue)),
            stream=self.streams[venue],
            lanes=self.lanes.get(venue, lanes),
            guard=lambda parts: FakeGuard(parts.venue),
            seed={} if seed is None else {self.book: seed},
            persist=self._persist(venue),
        )

    def registry(self) -> VenueRegistry:
        return build_registry(self.specs(), clock=self.clock)

    def ports(
        self,
        *,
        deadline_s: float = DEADLINE_S,
        on_step: Callable[[VenueStepRecord], None] | None = None,
        box: SafeBoxStatus | None = None,
    ) -> VenueStartPorts:
        clock = self.clock

        async def journal_scan() -> JournalScan:
            return JournalScan(not_sent=0, unknown=0)

        async def pause() -> None:
            clock.advance_ns(NS)

        def step(record: VenueStepRecord) -> None:
            self.records.append(record)
            if on_step is not None:
                on_step(record)

        return VenueStartPorts(
            clock=clock,
            clock_gate=self.gate,
            safebox=lambda: box or SafeBoxStatus(SafeBoxState.READY),
            store_check=lambda: True,
            journal_scan=journal_scan,
            corrected_utc_ns=clock.now_utc_ns,
            live_authorization_valid=lambda: True,
            notify=self.notices.append,
            pause=pause,
            venue_restores={(self.book, venue): self.venue_restores[venue] for venue in VENUES},
            aggregate_restores={self.book: self.aggregate},
            durable_books=frozenset({self.book}),
            entry_gate_books=frozenset({self.book}),
            keyed_books=frozenset({self.book}),
            venue_deadline_s=deadline_s,
            step_deadline_s=STEP_DEADLINE_S,
            on_step=step,
        )


def make_world(  # noqa: PLR0913 - each variation of the four venues is its own keyword
    *,
    stuck: frozenset[VenueId] = frozenset(),
    hung: frozenset[VenueId] = frozenset(),
    directory: Path | None = None,
    offsets_ms: Mapping[VenueId, int] | None = None,
    failing_time: frozenset[VenueId] = frozenset(),
    mark_utc_ns: int | None = None,
    hook: Callable[[VenueId, str], None] | None = None,
    seed: Mapping[VenueId, AccountState] | None = None,
    clock: ManualClock | None = None,
    book: RiskBook = BOOK,
    persist: PersistFactory | None = None,
) -> World:
    """Four venues (from ``directory`` when given, else fresh in memory) with a settled K1
    clock; ``stuck`` venues hold their S5 read until their gate is set; ``hung`` venues hold
    their time endpoint and their stream open until their hold is set; ``persist`` replaces the
    file stand-in of the persist port."""
    clock = clock or ManualClock(NOW_UTC_NS, START_MONO_NS)
    ledgers = {
        venue: Ledger.fresh(venue) if directory is None else Ledger.load(venue, directory)
        for venue in VENUES
    }
    sources = {
        venue: FakeTimeSource(
            clock,
            true_offset_ns=(offsets_ms or {}).get(venue, 0) * NS_PER_MS,
            probes=(FakeProbe(fail=venue in failing_time),),
        )
        for venue in VENUES
    }
    gate = BootClockGate(clock=clock, mark_utc_ns=mark_utc_ns)
    gate.observe()
    clock.advance_ns(STABLE_S * NS)
    seeds = dict(seed or {})
    if directory is not None:
        for venue in VENUES:
            found = persisted_account(directory, venue)
            if found is not None:
                seeds.setdefault(venue, found)
    holds = {venue: asyncio.Event() for venue in hung}
    return World(
        clock=clock,
        ledgers=ledgers,
        gates={venue: asyncio.Event() for venue in stuck},
        gate=gate,
        streams={venue: FakeStream(hold=holds.get(venue)) for venue in VENUES},
        sources=sources,
        venue_restores={venue: VenueRestore() for venue in VENUES},
        aggregate=AggregateRestore(),
        holds=holds,
        directory=directory,
        hook=hook,
        seed=seeds,
        book=book,
        persist=persist,
    )


async def bounded_run(start: VenueStart, outer_s: float = OUTER_S) -> VenueStartReport | None:
    """``start.run()`` within ``outer_s``; None when it did not end (a start that waited)."""
    try:
        async with asyncio.timeout(outer_s):
            return await start.run()
    except TimeoutError:
        return None


def label(record: VenueStepRecord) -> str:
    """The kill-point name of a record: "S3", "BYBIT:S7", "AGGREGATE", "OKX:UNKNOWN"."""
    if record.venue is None:
        return record.step.value
    return f"{record.venue.value}:{record.step.value}"


# --- the staged registry (E17: stage, then finalize once) ----------------------------------------


def stage_spec(
    world: World, venue: VenueId, books: frozenset[RiskBook] | None = None
) -> VenueStageSpec:
    """``World._spec`` without its lane and Guard factories, plus the venue's declared books
    (default: the world's one book)."""
    seed = world.seed.get(venue)
    return VenueStageSpec(
        venue=venue,
        books=frozenset({world.book}) if books is None else books,
        rate_policy=VenueRatePolicy(10, 0.5, 2, 0.5),
        budget_factory=WeightBudget,
        time_source=AsyncTime(world.sources[venue], world.holds.get(venue)),
        stream=world.streams[venue],
        seed={} if seed is None else {world.book: seed},
        persist=world._persist(venue),
    )


def staged_registry(world: World, books: frozenset[RiskBook] | None = None) -> VenueRegistry:
    """The four venues STAGED (no lane, no Guard yet)."""
    return stage_registry([stage_spec(world, venue, books) for venue in VENUES], clock=world.clock)


def fake_lanes(
    world: World,
    venue: VenueId,
    parts: VenueParts,
    books: Iterable[RiskBook],
    *,
    ledger: VenueId | None = None,
) -> dict[RiskBook, StartLane]:
    """One ``FakeLane`` per book over the fake venue ``ledger`` (default: ``venue`` itself; another
    venue's ledger makes lanes of THAT venue: another venue's plans substituted)."""
    hook = world.hook
    told = None if hook is None else (lambda what: hook(venue, what))
    return {
        book: FakeLane(
            world.ledgers[venue if ledger is None else ledger],
            parts,
            world.clock,
            book=book,
            gate=world.gates.get(venue),
            hook=told,
            notes=world.notes,
            fail_at=world.fail_at.get(venue),
        )
        for book in RiskBook
        if book in frozenset(books)
    }


def finisher(
    world: World, venue: VenueId, books: frozenset[RiskBook] | None = None
) -> VenueFinisher:
    """The genuine finisher of one fake venue: its own lanes over the registry's parts and its
    own Guard jobs."""
    held = frozenset({world.book}) if books is None else books

    def finish(parts: VenueParts) -> VenueFinished:
        return VenueFinished(
            lanes=fake_lanes(world, venue, parts, held), guard=FakeGuard(parts.venue)
        )

    return finish


def finishers(
    world: World, books: frozenset[RiskBook] | None = None
) -> dict[VenueId, VenueFinisher]:
    return {venue: finisher(world, venue, books) for venue in VENUES}
