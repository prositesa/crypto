"""Acceptance of R11 batch 3, gaps G1 and G2: the production composition decides PAPER and
SIMULATION entries with no test fixture for the leverage bound or the unkeyed terms.

From the DEFAULT settings, the native runtime (the real loader) and ``build_risk_engine`` with
neither ``leverage`` nor ``unkeyed``: the bound is the book's own ``PaperLeverageBound`` and the
terms are decision D13's. The hub's projections, the operating facts and Stage A are still the
entry fixture retimed to the runtime's own corrected time (their producers are R12's), built
afresh for every decision: an executable answer needs current facts, and D13's ages are short
(4 s for a price, 3 s for the operating facts). Linux: the native factory imports fcntl.
"""

import asyncio
import json
from decimal import Decimal

import pytest

from tests.unit.config.support import valid_bootstrap
from tests.unit.ctl.test_risk_engine_wiring import APPROVED, _collector_of, _rig, _runtime
from trader.admin.ctl.virtual_account import (
    VirtualAccountRuntime,
    build_risk_engine,
    policy_terms_from_settings,
    unkeyed_terms_from_settings,
)
from trader.config.settings import Settings, build_settings
from trader.risk.engine import RiskEngine
from trader.risk.memory_store import EvaluationRequest
from trader.risk.paper_leverage import PaperLeverageBound
from trader_domain.risk_ceilings import FenceLeverageCase, fence_leverage
from trader_domain.risk_codes import RiskCode
from trader_domain.risk_intent import RiskBook, TradeIntent
from trader_domain.risk_ports import GateAnswer
from trader_domain.risk_reservations import reservation_views
from trader_domain.risk_verdict import VerdictDecision

D = Decimal
BOOKS = (RiskBook.SIMULATION, RiskBook.PAPER)
INTEGRITY_NOTE = "market integrity: INACTIVE (explicit HUMAN policy)"


@pytest.fixture(scope="module")
def defaults() -> Settings:
    return build_settings(valid_bootstrap(), ())


ENTRY_RISK = "0.0005"
"""The entry's RISK_FRACTION request: 5 USD of the 10,000. The fixture's 0.00015 (1.5 USD) was
sized without stop slippage; under D13's 20 bps (moved twice by risk.inv.slippage_k) it buys less
than the 0.001 BTC minimum (RISK.SIZE_BELOW_MINIMUM)."""


def _decide(
    runtime: VirtualAccountRuntime,
    settings: Settings,
    *,
    risk: str = ENTRY_RISK,
    stop: str | None = None,
    trigger_ref: str | None = None,
) -> tuple[GateAnswer, TradeIntent, RiskEngine]:
    """One executable decision on a fresh read: the fixture rig retimed to the runtime's clock
    now, the engine composed with no leverage bound and no unkeyed term (the production
    defaults), the rig's intent asking risk with its stop at stop and its trigger at
    trigger_ref (another trigger is another intent id), evaluated."""
    rig = _rig(runtime)
    ports = {name: port for name, port in rig.ports.items() if name != "leverage"}
    engine = build_risk_engine(settings, runtime, **ports)
    document = json.loads(rig.intent.model_dump_json())
    document["sizing"]["value"] = risk
    if stop is not None:
        document["protection"]["stop"]["trigger_price"] = stop
    if trigger_ref is not None:
        document["trigger_ref"] = trigger_ref
    intent = TradeIntent.model_validate_json(json.dumps(document))
    return asyncio.run(engine.evaluate(intent)), intent, engine


def _live_reservations(runtime: VirtualAccountRuntime, book: RiskBook) -> dict[str, Decimal]:
    snapshot = runtime.clock_bundle.repository.read(book)
    assert snapshot is not None
    return {view.reservation_id: view.quantity for view in reservation_views(snapshot.ledger).views}


def _committed(runtime: VirtualAccountRuntime, intent: TradeIntent) -> GateAnswer:
    receipt = runtime.clock_bundle.repository.lookup(EvaluationRequest(intent))
    assert receipt is not None
    return receipt.answer


@pytest.mark.parametrize("book", BOOKS, ids=[book.value for book in BOOKS])
def test_an_entry_of_each_virtual_book_is_approved_and_reserved_by_the_production_defaults(
    defaults: Settings, book: RiskBook
) -> None:
    """The engine reads the book's own PaperLeverageBound and D13's terms; the entry is APPROVED
    (or clipped) with an executable approval, committed before the answer with its reservation
    in the book's ledger; the inactive integrity gate says so on the verdict."""
    runtime = _runtime(book=book)
    assert _live_reservations(runtime, book) == {}
    answer, intent, engine = _decide(runtime, defaults)
    collector = _collector_of(engine)
    source = dict(collector._guards.virtual_leverage or {})[book]
    assert type(source) is PaperLeverageBound
    assert source._guard is runtime.guard
    assert collector._terms == policy_terms_from_settings(
        defaults, unkeyed=unkeyed_terms_from_settings(defaults)
    )
    verdict = answer.verdict
    assert verdict.book is book
    assert verdict.decision in APPROVED, verdict.reason_codes
    assert verdict.dry_run is False
    approval = answer.approval
    assert approval is not None
    assert verdict.reservation_id == approval.reservation_id
    assert _committed(runtime, intent) == answer
    assert _live_reservations(runtime, book) == {approval.reservation_id: approval.quantity}
    gates = verdict.gates
    assert gates is not None
    assert INTEGRITY_NOTE in gates.notes


def test_a_second_entry_on_its_own_fresh_read_also_binds(defaults: Settings) -> None:
    """F1 under the production composition: a second entry, decided on a later read of the
    same book while the first reservation holds its cash, is approved and reserved too; both
    reservations stay live and each answer is the committed one."""
    book = RiskBook.SIMULATION
    runtime = _runtime(book=book)
    first, first_intent, _engine = _decide(runtime, defaults)
    assert first.verdict.decision in APPROVED, first.verdict.reason_codes
    assert first.approval is not None
    second, second_intent, _engine = _decide(runtime, defaults, trigger_ref="opp-second-read")
    assert second_intent.intent_id != first_intent.intent_id
    assert second.verdict.decision in APPROVED, second.verdict.reason_codes
    assert second.approval is not None
    assert second.verdict.inputs_hash != first.verdict.inputs_hash  # another read
    assert _committed(runtime, first_intent) == first
    assert _committed(runtime, second_intent) == second
    assert _live_reservations(runtime, book) == {
        first.approval.reservation_id: first.approval.quantity,
        second.approval.reservation_id: second.approval.quantity,
    }
    snapshot = runtime.clock_bundle.repository.read(book)
    assert snapshot is not None
    assert len(snapshot.cash_holds) == 2


ENTRY = D("82760.00")


def _g7_allows_one(distance: Decimal, m_eff: Decimal) -> bool:
    """The G7 line at ``distance`` admits leverage 1 under ``m_eff`` (B = 3 beyond the stop)."""
    case = FenceLeverageCase(
        entry_price=ENTRY,
        declared_stop=ENTRY * (1 - distance),
        buffer_beyond_stop=D(3),
        m_eff=m_eff,
        guard_l_max=50,
        ceiling_l_max=50,
        target_leverage=1,
    )
    return fence_leverage(case).allowed


@pytest.mark.parametrize("book", BOOKS, ids=[book.value for book in BOOKS])
def test_an_entry_above_the_virtual_leverage_bound_is_refused_with_its_code(
    defaults: Settings, book: RiskBook
) -> None:
    """The cap of G7 (P4:1736, RISK.LIMIT_LIQUIDATION_BUFFER) with the book's own bound: a stop
    12% below the entry needs leverage 1, above floor(.52 / .53) = 0 at the virtual m_eff .05,
    so the entry is REJECTED with exactly that code, committed, and reserves nothing. A stop 11%
    below fits leverage 1 (floor(.56 / .49) = 1) and is APPROVED. The tier-0 rate .01 (the
    fixture's bound) would have admitted the 12% stop: the refusal is the virtual bound's."""
    assert not _g7_allows_one(D("0.12"), D("0.050"))
    assert _g7_allows_one(D("0.12"), D("0.010"))
    assert _g7_allows_one(D("0.11"), D("0.050"))
    runtime = _runtime(book=book)
    risk = "0.002"  # 20 USD of the 10,000: at least the 0.001 BTC minimum at a 12% stop
    refused, intent, _engine = _decide(
        runtime, defaults, stop="72828.80", risk=risk, trigger_ref="opp-g7-twelve"
    )
    verdict = refused.verdict
    assert verdict.decision is VerdictDecision.REJECTED
    assert verdict.reason_codes == (RiskCode.LIMIT_LIQUIDATION_BUFFER,)
    assert refused.approval is None
    assert verdict.reservation_id is None
    assert _committed(runtime, intent) == refused
    assert _live_reservations(runtime, book) == {}
    fits, _intent, _engine = _decide(
        runtime, defaults, stop="73656.40", risk=risk, trigger_ref="opp-g7-eleven"
    )
    assert fits.verdict.decision in APPROVED, fits.verdict.reason_codes
    assert fits.approval is not None
    assert fits.verdict.effective_leverage == 1
