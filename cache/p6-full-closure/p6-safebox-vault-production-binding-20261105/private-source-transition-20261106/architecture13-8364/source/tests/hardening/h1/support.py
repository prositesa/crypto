"""P5 H1 rigs: in-memory source mutants, a holding plan port, ownership read from the rows.

Owner document: .cache/p5-design/PLAN.md task H1 (the duplicate-order adversary) and P5
AMENDMENT 5 (H1 through gate.write). Written by an adversary who did not write the code.

Mutants (the H3 pattern): ``mutant`` reads the REAL product source of one function or method,
rewrites it in memory with exact anchors (each must occur exactly once, else
``MutantNotAppliedError``, never an AssertionError), compiles it with the module's own globals and
returns it; ``install`` puts it in place with ``monkeypatch`` (the class attribute or every module
that bound the name). Nothing on disk changes. ``assert_bites`` runs an H1 scenario on the mutant
and requires it to FAIL.

``HoldingPlans`` holds the FIRST plan call of an engine (after its duplicate check and
preconditions, before its TX1) until the test releases it, so every other submit really runs
while the first one is in flight: the race is deterministic, with no sleep and no clock.
``RowOccupancy`` is the ownership port of the race rigs: an instrument is owned, by the origin of
its row, while a dispatch row on it exists that did not end NOT_SENT (a row that may carry
exposure). It is a test model, not the production supplier StoreOccupiedInstruments
(trader.sys.service.trade_wiring: reservations, orders, trades, positions); no ExecEngine over the
real Store's ownership exists yet (REPORT.md, uncovered). ``ai_entry`` is the SIMULATION-book AI
twin of e11_support.sim_entry.
"""

import ast
import asyncio
import textwrap
from collections.abc import Callable, Iterable, Mapping, Sequence
from functools import cache
from pathlib import Path
from types import ModuleType
from typing import Final, cast

import pytest

from tests.unit.execution import test_plan as plan_cases
from tests.unit.execution.e11_support import MemoryJournal, SimRig, SinkLike, sim_clock, sim_venue
from tests.unit.risk.support import make_intent, make_verdict
from trader.adapters.binance.trade_endpoints import WRITE_TABLE
from trader.adapters.sim.exchange import SimExchange
from trader.execution.engine import PlanInputs
from trader.execution.intake import OccupiedInstruments
from trader_domain.exec_ids import DispatchKey
from trader_domain.exec_plan import PlanFacts
from trader_domain.outcomes import classify_read_outcome
from trader_domain.risk_inputs import InstrumentRiskSpec
from trader_domain.risk_intent import IntentOrigin, RiskBook, TradeIntent
from trader_domain.risk_ports import GateAnswer
from trader_domain.risk_records import UNSEALED
from trader_domain.risk_verdict import ApprovedOrderIntent
from trader_domain.venue_models import VenueOrder, VenueResult, VenueScope
from trader_domain.venues import InstrumentKey

type Edits = Sequence[tuple[str, str]]

BINANCE_ORDER_ABSENT: Final = -2013
"""Binance "Order does not exist": the only not-found form the E2/E3 rules accept."""
NOT_FOUND_STATUS: Final = 400
YIELDS: Final = 32
"""Event-loop turns given to the other submits while the first one is held (each submit path
runs without a real suspension, so one turn is enough; the margin costs nothing)."""


class MutantNotAppliedError(LookupError):
    """A mutation anchor is missing or ambiguous: never an AssertionError, so a broken mutant
    cannot pass for a guard that bites."""


def _replace_once(source: str, old: str, new: str) -> str:
    if source.count(old) != 1:
        raise MutantNotAppliedError(old)
    return source.replace(old, new)


def _node(tree: ast.Module, qualname: str) -> ast.FunctionDef | ast.AsyncFunctionDef:
    body: list[ast.stmt] = tree.body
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
    return found


def mutant(
    module: ModuleType,
    qualname: str,
    edits: Edits,
    *,
    extra: Mapping[str, object] | None = None,
) -> Callable[..., object]:
    """The REAL source of ``module.qualname`` with ``edits``, compiled with the module's globals."""
    filename = module.__file__
    if filename is None:
        raise MutantNotAppliedError(module.__name__)
    path = Path(filename)
    text = path.read_bytes().decode("utf-8")
    node = _node(ast.parse(text), qualname)
    segment = ast.get_source_segment(text, node, padded=True)
    if segment is None:
        raise MutantNotAppliedError(qualname)
    original = textwrap.dedent(segment)
    source = original
    for old, new in edits:
        source = _replace_once(source, old, new)
    if source == original:
        raise MutantNotAppliedError(qualname)
    namespace: dict[str, object] = dict(vars(module))
    namespace.update(extra or {})
    exec(compile(source, str(path), "exec"), namespace)  # noqa: S102 - the in-memory mutant
    return cast("Callable[..., object]", namespace[node.name])


def install(
    monkeypatch: pytest.MonkeyPatch,
    module: ModuleType,
    qualname: str,
    edits: Edits,
    *,
    sites: Iterable[ModuleType] = (),
    extra: Mapping[str, object] | None = None,
) -> None:
    """Put the mutant in place: on its class, or on its module and every module that bound it."""
    replacement = mutant(module, qualname, edits, extra=extra)
    owner_name, _, name = qualname.rpartition(".")
    owner: object = module
    for part in owner_name.split(".") if owner_name else ():
        owner = getattr(owner, part)
    monkeypatch.setattr(owner, name, replacement)
    for site in sites:
        if not hasattr(site, name):
            raise MutantNotAppliedError(f"{site.__name__}.{name}")
        monkeypatch.setattr(site, name, replacement)


async def turns_until(event: asyncio.Event) -> None:
    """Give the event loop up to ``YIELDS`` turns for ``event``; never an unbounded wait, so a
    mutant that never reaches the hold fails its scenario instead of hanging it."""
    for _ in range(YIELDS):
        if event.is_set():
            return
        await asyncio.sleep(0)
    assert event.is_set(), "the held step was never reached"


def assert_bites(scenario: Callable[[], object]) -> None:
    """Run an H1 scenario on the mutant: one of its own invariants must fail."""
    try:
        scenario()
    except AssertionError:
        return
    pytest.fail("the scenario passed on the mutant: this duplicate guard does not bite")


# --- rigs -----------------------------------------------------------------------------------


def sim_rig() -> SimRig:
    """The E11 rig: the real ExecEngine over a liquid SimExchange and the in-memory sink."""
    clock = sim_clock()
    return SimRig(clock, sim_venue(clock), MemoryJournal(), WRITE_TABLE)


def posts(venue: SimExchange, client_id: str | None) -> int:
    """Every write the venue was handed under ``client_id`` (sent or refused there)."""
    return sum(1 for call in venue.log if client_id is not None and call.client_id == client_id)


def exposures(venue: SimExchange, key: DispatchKey) -> int:
    """The orders that executed at the venue for one intent's PRIMARY dispatch key."""
    return sum(
        1
        for call in venue.log
        if isinstance(call.dispatch_key, DispatchKey)
        and call.dispatch_key.intent_id == key.intent_id
        and call.executed
    )


class HoldingPlans:
    """PlanInputs: the FIRST call waits for ``release``; every call is counted."""

    def __init__(self, inner: PlanInputs) -> None:
        self.inner = inner
        self.calls = 0
        self.reached = asyncio.Event()
        self.release = asyncio.Event()

    async def inputs(
        self, approved: ApprovedOrderIntent, key: DispatchKey, *, deadline_ns: int
    ) -> tuple[InstrumentRiskSpec, PlanFacts] | None:
        self.calls += 1
        if self.calls == 1:
            self.reached.set()
            await self.release.wait()
        return await self.inner.inputs(approved, key, deadline_ns=deadline_ns)


class RowOccupancy:
    """Ownership facts from the dispatch rows: a row that did not end NOT_SENT owns its
    instrument, for the origin it was stored with."""

    def __init__(self, sink: SinkLike) -> None:
        self.sink = sink

    def occupied(self, intent: TradeIntent) -> OccupiedInstruments:
        assert type(intent) is TradeIntent
        owners: dict[InstrumentKey, IntentOrigin] = {}
        for key in self.sink.load_keys():
            record = self.sink.record(key)
            if record is None or self.sink.dispatch_state(key) == "NOT_SENT":
                continue
            owners[record.instrument] = IntentOrigin(record.origin.value)
        return OccupiedInstruments(owners)


@cache
def ai_entry(serial: int) -> tuple[TradeIntent, ApprovedOrderIntent, GateAnswer]:
    """A SIMULATION-book AI entry (its brain authority from the intent), its sealed approval and
    its GateAnswer: e11_support.sim_entry with the AI origin."""
    intent = make_intent(book=RiskBook.SIMULATION.value, trigger_ref=f"h1-ai-entry-{serial}")
    assert intent.origin is IntentOrigin.AI
    verdict = make_verdict(intent_id=intent.intent_id, book=intent.book, venue=intent.venue)
    template = plan_cases.approval()
    assert template.provenance is not None
    provenance = template.provenance.model_copy(
        update={
            "origin": IntentOrigin.AI,
            "authority_ref": intent.authority_ref,
            "authority_kind": intent.authority_kind,
        }
    )
    approved = ApprovedOrderIntent.model_validate(
        template.model_copy(
            update={
                "intent_id": intent.intent_id,
                "book": intent.book,
                "verdict_hash": verdict.verdict_hash,
                "approval_hash": UNSEALED,
                "provenance": provenance,
            }
        ).model_dump()
    ).sealed()
    assert approved.provenance is not None
    assert approved.provenance.origin is IntentOrigin.AI
    return intent, approved, GateAnswer(verdict=verdict, approval=approved)


class LaggedReads:
    """VenueReads by client id over the SimExchange, with the exchange's query lag: before
    ``visible_from_ns`` (monotonic) an order is answered not found (-2013), as Binance does for
    an order its query path has not indexed yet."""

    def __init__(self, inner: SimExchange, visible_from_ns: int) -> None:
        self.inner = inner
        self.visible_from_ns = visible_from_ns
        self.queries = 0

    @property
    def scope(self) -> VenueScope:
        return self.inner.scope

    async def order_by_client_id(
        self, key: InstrumentKey, client_id: str, *, deadline_ns: int
    ) -> VenueResult[VenueOrder]:
        self.queries += 1
        if self.inner.clock.monotonic_ns() < self.visible_from_ns:
            return VenueResult(
                classify_read_outcome(
                    http_status=NOT_FOUND_STATUS, exchange_code=BINANCE_ORDER_ABSENT
                ),
                None,
            )
        return await self.inner.order_by_client_id(key, client_id, deadline_ns=deadline_ns)
