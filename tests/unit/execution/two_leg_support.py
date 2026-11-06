"""MV23 rigs: a scripted in-memory LegVenue, the audit-shaped journal and the coordinator's ports.

Owner document: .cache/mv-design/PLAN.md task MV23 and section 4.7. ``ScriptedVenue`` is a test
model of one venue ACCOUNT (one VenueId; SL-C2 puts both legs on one): every write is recorded
with its client id, an entry fills what the test scripted (the whole quantity by default), a
reduce-only close never grows or flips a position, a stop rests until it is fired, and an answer
can be scripted UNKNOWN (the write still reached the venue: ``resolve`` then tells the truth) or
NOT_SENT (nothing reached it). ``MemoryJournal`` keeps every row as JSON text, the way
trader.store.audit_db.AuditLog keeps payload_json, so a replay reads exactly what was written.
"""

import ast
import json
import textwrap
from collections import deque
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from decimal import Decimal
from pathlib import Path
from types import ModuleType
from typing import Final

import pytest

from trader.execution.two_leg import (
    AlertCode,
    FundingTerms,
    LegFill,
    LegOrder,
    LegOutcome,
    LegPlan,
    LegStop,
    LegView,
    PairPlan,
    TwoLegCoordinator,
    TwoLegKeys,
    VenueHealth,
)
from trader_domain.clock import ManualClock
from trader_domain.contract_family import ContractVenue
from trader_domain.exchange_models import Side
from trader_domain.risk_intent import RiskBook
from trader_domain.venues import InstrumentKey, VenueId

START_UTC_NS: Final = 1_790_000_000_000_000_000
START_MONO_NS: Final = 5_000_000_000
NS_PER_MS: Final = 1_000_000
NS_PER_S: Final = 1_000_000_000

BYBIT_BTC: Final = InstrumentKey(ContractVenue.BYBIT_LINEAR, "BTCUSDT")
OKX_BTC: Final = InstrumentKey(ContractVenue.OKX_SWAP, "BTC-USDT-SWAP")
BINANCE_PERP: Final = InstrumentKey(ContractVenue.USD_M, "BTCUSDT")
BINANCE_QUARTER: Final = InstrumentKey(ContractVenue.USD_M, "BTCUSDT_261225")


class PowerCutError(RuntimeError):
    """A scripted crash of the process in the middle of a venue call."""


@dataclass(frozen=True, slots=True)
class Answer:
    """A scripted answer to one write: what the coordinator is told, and what really happened
    at the venue (``actual``: the coin quantity that filled; None: the write never arrived)."""

    outcome: LegOutcome
    told: Decimal
    actual: Decimal | None


def fills(quantity: str) -> Answer:
    return Answer(LegOutcome.KNOWN, Decimal(quantity), Decimal(quantity))


def unknown(actual: str | None) -> Answer:
    """An unknown answer; ``actual`` is what reached the venue (None: nothing did)."""
    return Answer(LegOutcome.UNKNOWN, Decimal(0), None if actual is None else Decimal(actual))


def not_sent() -> Answer:
    return Answer(LegOutcome.NOT_SENT, Decimal(0), None)


@dataclass(slots=True)
class Book:
    """One instrument's scripted facts at the venue."""

    mark: Decimal
    depth: Decimal = Decimal(100)
    position: Decimal = Decimal(0)
    margin_ratio: Decimal | None = Decimal(10)
    funding: FundingTerms | None = None
    next_funding_utc_ns: int | None = None
    stops: dict[str, LegStop] = field(default_factory=dict[str, LegStop])


@dataclass(frozen=True, slots=True)
class Call:
    method: str
    client_id: str
    instrument: InstrumentKey
    quantity: Decimal
    reduce_only: bool
    origin: str
    role: str
    cap_price: Decimal | None


class ScriptedVenue:
    """One venue account of the MV23 unit rigs (see the module docstring)."""

    def __init__(
        self,
        venue: VenueId,
        books: Mapping[InstrumentKey, Book],
        sequence: list[Call] | None = None,
    ) -> None:
        self.venue = venue
        self.sequence = sequence if sequence is not None else []
        self.books = dict(books)
        self.health = VenueHealth.CONNECTED
        self.calls: list[Call] = []
        self.received: dict[str, Decimal] = {}
        self.entries: dict[InstrumentKey, deque[Answer]] = {key: deque() for key in books}
        self.stop_answers: deque[Answer] = deque()
        self.before: dict[str, Callable[[LegOrder | LegStop], None]] = {}
        self.crash_after: set[str] = set()
        self.resolve_blind = False
        self.depth_unknown = False

    # -- scenario setters -----------------------------------------------------------------------

    def script(self, instrument: InstrumentKey, *answers: Answer) -> None:
        self.entries[instrument].extend(answers)

    def adl(self, instrument: InstrumentKey, quantity: str) -> None:
        """The exchange reduces the position (ADL, liquidation or a manual close)."""
        book = self.books[instrument]
        amount = min(Decimal(quantity), abs(book.position))
        book.position -= amount if book.position > 0 else -amount

    def fire_stop(self, instrument: InstrumentKey) -> None:
        """The leg's stop triggers on the mark: it leaves the book and closes the position."""
        book = self.books[instrument]
        book.stops.clear()
        book.position = Decimal(0)

    def drop_stops(self, instrument: InstrumentKey) -> None:
        self.books[instrument].stops.clear()

    # -- the LegVenue port ----------------------------------------------------------------------

    def _record(self, method: str, order: LegOrder | LegStop) -> None:
        hook = self.before.get(method)
        if hook is not None:
            hook(order)
        if isinstance(order, LegOrder):
            call = Call(
                method,
                order.client_id,
                order.instrument,
                order.quantity,
                order.reduce_only,
                order.origin.value,
                order.role.value,
                order.cap_price,
            )
        else:
            call = Call(
                method,
                order.client_id,
                order.instrument,
                order.quantity,
                reduce_only=True,
                origin="SYSTEM",
                role=order.client_id[:3],
                cap_price=None,
            )
        self.calls.append(call)
        self.sequence.append(call)

    def _apply(self, order: LegOrder, quantity: Decimal) -> None:
        book = self.books[order.instrument]
        book.position += quantity if order.side is Side.BUY else -quantity
        self.received[order.client_id] = quantity

    async def depth(self, leg: LegPlan) -> Decimal | None:
        if self.depth_unknown or self.health is VenueHealth.UNKNOWN:
            return None
        return self.books[leg.instrument].depth

    async def enter(self, order: LegOrder) -> LegFill:
        self._record("enter", order)
        if self.health is VenueHealth.UNKNOWN:
            return LegFill(client_id=order.client_id, outcome=LegOutcome.NOT_SENT)
        queue = self.entries[order.instrument]
        answer = queue.popleft() if queue else fills(str(order.quantity))
        actual = answer.actual
        if actual is not None:
            self._apply(order, min(actual, order.quantity))
        told = min(answer.told, order.quantity)
        if "enter" in self.crash_after:
            raise PowerCutError("the process died after the venue took the entry")
        return LegFill(
            client_id=order.client_id,
            outcome=answer.outcome,
            filled=told if answer.outcome is LegOutcome.KNOWN else Decimal(0),
            price=self.books[order.instrument].mark,
        )

    async def reduce(self, order: LegOrder) -> LegFill:
        self._record("reduce", order)
        if self.health is VenueHealth.UNKNOWN:
            return LegFill(client_id=order.client_id, outcome=LegOutcome.NOT_SENT)
        book = self.books[order.instrument]
        closable = book.position if order.side is Side.SELL else -book.position
        filled = min(order.quantity, max(closable, Decimal(0)))
        self._apply(order, filled)
        return LegFill(
            client_id=order.client_id, outcome=LegOutcome.KNOWN, filled=filled, price=book.mark
        )

    async def protect(self, stop: LegStop) -> LegFill:
        self._record("protect", stop)
        answer = self.stop_answers.popleft() if self.stop_answers else None
        if self.health is VenueHealth.UNKNOWN or (
            answer is not None and answer.outcome is LegOutcome.NOT_SENT
        ):
            return LegFill(client_id=stop.client_id, outcome=LegOutcome.NOT_SENT)
        if answer is None or answer.actual is not None:
            self.books[stop.instrument].stops[stop.client_id] = stop
        outcome = LegOutcome.KNOWN if answer is None else answer.outcome
        return LegFill(client_id=stop.client_id, outcome=outcome)

    async def resolve(self, order: LegOrder) -> LegFill:
        self.calls.append(
            Call(
                "resolve",
                order.client_id,
                order.instrument,
                order.quantity,
                order.reduce_only,
                order.origin.value,
                order.role.value,
                order.cap_price,
            )
        )
        if self.health is VenueHealth.UNKNOWN or self.resolve_blind:
            return LegFill(client_id=order.client_id, outcome=LegOutcome.UNKNOWN)
        if order.client_id not in self.received:
            return LegFill(client_id=order.client_id, outcome=LegOutcome.NOT_SENT)
        return LegFill(
            client_id=order.client_id,
            outcome=LegOutcome.KNOWN,
            filled=self.received[order.client_id],
            price=self.books[order.instrument].mark,
        )

    async def observe(self, leg: LegPlan, stop: LegStop | None) -> LegView:
        if self.health is VenueHealth.UNKNOWN:
            return LegView(health=VenueHealth.UNKNOWN)
        book = self.books[leg.instrument]
        return LegView(
            health=VenueHealth.CONNECTED,
            position=book.position,
            mark=book.mark,
            margin_ratio=book.margin_ratio,
            stop_live=None if stop is None else stop.client_id in book.stops,
            funding=book.funding,
            next_funding_utc_ns=book.next_funding_utc_ns,
        )

    # -- assertions -----------------------------------------------------------------------------

    def sent(self, method: str) -> list[Call]:
        return [call for call in self.calls if call.method == method]

    def position(self, instrument: InstrumentKey) -> Decimal:
        return self.books[instrument].position


class MemoryJournal:
    """AuditLog-shaped rows: (action, payload) kept as canonical JSON text, read back parsed."""

    def __init__(self) -> None:
        self.rows: list[tuple[str, str]] = []

    def append(self, action: str, payload: Mapping[str, object]) -> None:
        self.rows.append((action, json.dumps(payload, sort_keys=True, separators=(",", ":"))))

    def rows_with_prefix(self, prefix: str) -> tuple[tuple[str, Mapping[str, object]], ...]:
        if not prefix.endswith("."):
            raise ValueError("AUDIT_PREFIX_REFUSED")
        return tuple(
            (action, json.loads(text)) for action, text in self.rows if action.startswith(prefix)
        )

    def kinds(self) -> list[str]:
        return [action.rsplit(".", 1)[1] for action, _ in self.rows]


class Authority:
    """The pair's TWO_LEG authority; ``valid_for`` answers True that many times, then False."""

    def __init__(self, valid_for: int | None = None) -> None:
        self.valid_for = valid_for
        self.calls = 0

    def valid(self, trade_ref: str, now_utc_ns: int) -> bool:
        del trade_ref, now_utc_ns
        self.calls += 1
        return self.valid_for is None or self.calls <= self.valid_for


class Review:
    def __init__(self, verdict: bool | None = True) -> None:
        self.verdict = verdict
        self.calls: list[tuple[FundingTerms, FundingTerms]] = []

    async def review(self, trade_ref: str, terms: tuple[FundingTerms, FundingTerms]) -> bool | None:
        del trade_ref
        self.calls.append(terms)
        return self.verdict


class Alerts:
    def __init__(self) -> None:
        self.codes: list[AlertCode] = []

    def alert(self, trade_ref: str, code: AlertCode) -> None:
        del trade_ref
        self.codes.append(code)


class ClockPause:
    """The injected wait: it moves the rig's manual clock (and any linked clocks) forward."""

    def __init__(self, clock: ManualClock, *linked: ManualClock) -> None:
        self.clock, self.linked = clock, linked
        self.waited = 0

    async def pause(self, delay_ns: int) -> None:
        self.waited += delay_ns
        self.clock.advance_ns(delay_ns)
        for other in self.linked:
            other.advance_ns(delay_ns)


@dataclass(slots=True)
class Rig:
    clock: ManualClock
    venues: dict[VenueId, ScriptedVenue]
    journal: MemoryJournal
    authority: Authority
    review: Review
    alerts: Alerts
    pause: ClockPause
    keys: TwoLegKeys
    sequence: list[Call]
    main: TwoLegCoordinator | None = None

    def coordinator(self) -> TwoLegCoordinator:
        """A coordinator over the rig's ports (a second call models a restarted process)."""
        return TwoLegCoordinator(
            venues=dict(self.venues),
            journal=self.journal,
            clock=self.clock,
            pause=self.pause,
            authority=self.authority,
            review=self.review,
            alerts=self.alerts,
            keys=self.keys,
        )

    def venue(self, instrument: InstrumentKey) -> ScriptedVenue:
        return self.venues[_VENUE_OF[instrument.segment]]

    def all_calls(self) -> list[Call]:
        return [call for venue in self.venues.values() for call in venue.calls]


_VENUE_OF: Final = {
    ContractVenue.USD_M: VenueId.BINANCE,
    ContractVenue.BYBIT_LINEAR: VenueId.BYBIT,
    ContractVenue.OKX_SWAP: VenueId.OKX,
}


def rig(*, authority: Authority | None = None, review: Review | None = None) -> Rig:
    clock = ManualClock(START_UTC_NS, START_MONO_NS)
    sequence: list[Call] = []
    venues = {
        VenueId.BYBIT: ScriptedVenue(VenueId.BYBIT, {BYBIT_BTC: Book(Decimal(82000))}, sequence),
        VenueId.OKX: ScriptedVenue(VenueId.OKX, {OKX_BTC: Book(Decimal(82010))}, sequence),
        VenueId.BINANCE: ScriptedVenue(
            VenueId.BINANCE,
            {BINANCE_PERP: Book(Decimal(60000)), BINANCE_QUARTER: Book(Decimal(60300))},
            sequence,
        ),
    }
    return Rig(
        clock,
        venues,
        MemoryJournal(),
        authority or Authority(),
        review or Review(),
        Alerts(),
        ClockPause(clock),
        TwoLegKeys(),
        sequence,
    )


def carry_plan(
    *, trade_ref: str = "carry-1", book: RiskBook = RiskBook.PAPER, quantity: str = "1"
) -> PairPlan:
    """SL-C7: long BTC on Bybit, short BTC on OKX (cross-venue carry)."""
    return PairPlan(
        trade_ref=trade_ref,
        book=book,
        legs=(
            LegPlan(
                instrument=BYBIT_BTC,
                side=Side.BUY,
                quantity=Decimal(quantity),
                cap_price=Decimal(82100),
                stop_price=Decimal(78000),
            ),
            LegPlan(
                instrument=OKX_BTC,
                side=Side.SELL,
                quantity=Decimal(quantity),
                cap_price=Decimal(81900),
                stop_price=Decimal(86000),
            ),
        ),
    )


def calendar_plan(*, trade_ref: str = "calendar-1", book: RiskBook = RiskBook.PAPER) -> PairPlan:
    """SL-C2: long the Binance perpetual, short the current quarter (one venue)."""
    return PairPlan(
        trade_ref=trade_ref,
        book=book,
        legs=(
            LegPlan(
                instrument=BINANCE_PERP,
                side=Side.BUY,
                quantity=Decimal("0.5"),
                cap_price=Decimal(60100),
                stop_price=Decimal(57000),
            ),
            LegPlan(
                instrument=BINANCE_QUARTER,
                side=Side.SELL,
                quantity=Decimal("0.5"),
                cap_price=Decimal(60200),
                stop_price=Decimal(63500),
            ),
        ),
    )


# -- in-memory mutants (the H1/H3 pattern of tests/hardening/h1/support.py, without its engine
# and store rigs, so this file imports nothing beyond the coordinator) --------------------------


class MutantNotAppliedError(LookupError):
    """A mutation anchor is missing or ambiguous: never an AssertionError, so a broken mutant
    cannot pass for a guard that bites."""


def install_mutant(
    monkeypatch: pytest.MonkeyPatch, module: ModuleType, qualname: str, edits: list[tuple[str, str]]
) -> None:
    """The REAL source of ``module.qualname`` with ``edits`` (each anchor exactly once), compiled
    with the module's globals and put on its class with monkeypatch; nothing on disk changes."""
    path = Path(module.__file__ or "")
    text = path.read_bytes().decode("utf-8")
    owner_name, _, name = qualname.rpartition(".")
    body: list[ast.stmt] = ast.parse(text).body
    found: ast.stmt | None = None
    for part in qualname.split("."):
        found = next(
            (
                item
                for item in body
                if isinstance(item, ast.ClassDef | ast.FunctionDef | ast.AsyncFunctionDef)
                and item.name == part
            ),
            None,
        )
        if found is None:
            raise MutantNotAppliedError(qualname)
        body = found.body if isinstance(found, ast.ClassDef) else []
    if not isinstance(found, ast.FunctionDef | ast.AsyncFunctionDef) or found.decorator_list:
        raise MutantNotAppliedError(qualname)
    segment = ast.get_source_segment(text, found, padded=True)
    if segment is None:
        raise MutantNotAppliedError(qualname)
    source = original = textwrap.dedent(segment)
    for old, new in edits:
        if source.count(old) != 1:
            raise MutantNotAppliedError(old)
        source = source.replace(old, new)
    if source == original:
        raise MutantNotAppliedError(qualname)
    namespace: dict[str, object] = dict(vars(module))
    exec(compile(source, str(path), "exec"), namespace)  # noqa: S102 - the in-memory mutant
    owner: object = module
    for part in owner_name.split(".") if owner_name else ():
        owner = getattr(owner, part)
    monkeypatch.setattr(owner, name, namespace[name])


def assert_bites(scenario: Callable[[], object]) -> None:
    """Run a killing scenario on the mutant: one of its own assertions must fail (call phase)."""
    try:
        scenario()
    except AssertionError:
        return
    pytest.fail("the scenario passed on the mutant: this guard does not bite")
