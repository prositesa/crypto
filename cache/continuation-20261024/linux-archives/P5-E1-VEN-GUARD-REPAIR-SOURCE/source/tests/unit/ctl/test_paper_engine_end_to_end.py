"""Acceptance of R11 batch 3, gaps G1 and G2: the production composition decides PAPER and
SIMULATION entries with no test fixture for the leverage bound or the unkeyed terms.

From the DEFAULT settings, the native runtime (the real loader) and ``build_risk_engine`` with
neither ``leverage`` nor ``unkeyed``: the bound is the book's own ``PaperLeverageBound`` and the
terms are decision D13's. The hub's projections, the operating facts and Stage A are still a flat
manual fixture retimed to the runtime's own corrected time (their producers are R12's), built
afresh for every decision: an executable answer needs current facts, and D13's ages are short
(4 s for a price, 3 s for the operating facts). Linux: the native factory imports fcntl.
"""

import asyncio
import json
from decimal import Decimal

import pytest

from tests.unit.config.support import valid_bootstrap
from tests.unit.ctl.test_risk_engine_wiring import APPROVED, Rig, _collector_of, _rig, _runtime
from tests.unit.risk.family_support import family_case, family_spec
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
from trader_domain.contract_family import ContractFamily
from trader_domain.risk_ceilings import FenceLeverageCase, fence_leverage
from trader_domain.risk_codes import RiskCode
from trader_domain.risk_intent import RiskBook, TradeIntent
from trader_domain.risk_ports import GateAnswer
from trader_domain.risk_reservations import reservation_views
from trader_domain.risk_verdict import VerdictDecision

D = Decimal
BOOKS = (RiskBook.SIMULATION, RiskBook.PAPER)
INTEGRITY_NOTE = "market integrity: INACTIVE (explicit HUMAN policy)"
ENTRY_RISK = "0.0005"
"""The BTC entry's RISK_FRACTION request: 5 USD of the 10,000. The fixture's 0.00015 (1.5 USD)
was sized without stop slippage; under D13's 20 bps (moved twice by risk.inv.slippage_k) it buys
less than the 0.001 BTC minimum (RISK.SIZE_BELOW_MINIMUM)."""


@pytest.fixture(scope="module")
def defaults() -> Settings:
    return build_settings(valid_bootstrap(), ())


def _engine(runtime: VirtualAccountRuntime, settings: Settings, rig: Rig) -> RiskEngine:
    """The production composition over the rig's hub ports: no leverage bound and no unkeyed
    term are given, so the root takes the book's own bound and decision D13's terms."""
    ports = {name: port for name, port in rig.ports.items() if name != "leverage"}
    return build_risk_engine(settings, runtime, **ports)


def _btc_entry(
    rig: Rig, *, risk: str = ENTRY_RISK, stop: str | None = None, trigger_ref: str | None = None
) -> TradeIntent:
    """The rig's BTC entry asking ``risk``, with its stop at ``stop`` and its trigger at
    ``trigger_ref`` (another trigger is another intent id)."""
    document = json.loads(rig.intent.model_dump_json())
    document["sizing"]["value"] = risk
    if stop is not None:
        document["protection"]["stop"]["trigger_price"] = stop
    if trigger_ref is not None:
        document["trigger_ref"] = trigger_ref
    return TradeIntent.model_validate_json(json.dumps(document))


def _evaluate(engine: RiskEngine, intent: TradeIntent) -> GateAnswer:
    return asyncio.run(engine.evaluate(intent))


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
    rig = _rig(runtime)
    engine = _engine(runtime, defaults, rig)
    collector = _collector_of(engine)
    source = dict(collector._guards.virtual_leverage or {})[book]
    assert type(source) is PaperLeverageBound
    assert source._guard is runtime.guard
    assert collector._terms == policy_terms_from_settings(
        defaults, unkeyed=unkeyed_terms_from_settings(defaults)
    )
    intent = _btc_entry(rig)
    answer = _evaluate(engine, intent)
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


COINS = ("BTC", "ETH")
SPECS = tuple(family_spec(coin, ContractFamily.CRYPTO_PERPETUAL) for coin in COINS)


def _coins_rig(runtime: VirtualAccountRuntime) -> Rig:
    """A fresh read of a flat manual case listing BTC and ETH at 100, retimed to now."""
    base = family_case(
        SPECS[0], price=D(100), extra_specs=SPECS[1:], prices=dict.fromkeys(COINS, D(100))
    )
    return _rig(runtime, base)


def _coin_entry(rig: Rig, index: int) -> TradeIntent:
    """The manual entry of ``SPECS[index]`` (stop 1% below 100), in the rig's book and time."""
    own = family_case(SPECS[index], price=D(100))[0]
    document = own.model_dump(mode="json")
    document.update(book=rig.intent.book.value, created_utc_ns=rig.intent.created_utc_ns)
    return TradeIntent.model_validate(document)


@pytest.mark.parametrize("book", BOOKS, ids=[book.value for book in BOOKS])
def test_a_second_entry_on_its_own_fresh_read_also_binds(
    defaults: Settings, book: RiskBook
) -> None:
    """F1 under the production composition: a second entry (ETH), decided on a later read of
    the same book while the first (BTC) reservation holds its cash, is approved and reserved
    too; both reservations stay live, each answer is the committed one, and the book keeps
    one cash hold per reservation."""
    runtime = _runtime(book=book)
    first_rig = _coins_rig(runtime)
    first_intent = _coin_entry(first_rig, 0)
    first = _evaluate(_engine(runtime, defaults, first_rig), first_intent)
    assert first.verdict.decision in APPROVED, first.verdict.reason_codes
    assert first.approval is not None
    second_rig = _coins_rig(runtime)
    assert second_rig.case[1].now_utc_ns >= first_rig.case[1].now_utc_ns
    second_intent = _coin_entry(second_rig, 1)
    second = _evaluate(_engine(runtime, defaults, second_rig), second_intent)
    assert second.verdict.decision in APPROVED, second.verdict.reason_codes
    assert second.approval is not None
    assert second.verdict.inputs_hash != first.verdict.inputs_hash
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
    rig = _rig(runtime)
    intent = _btc_entry(rig, risk=risk, stop="72828.80", trigger_ref="opp-g7-twelve")
    refused = _evaluate(_engine(runtime, defaults, rig), intent)
    verdict = refused.verdict
    assert verdict.decision is VerdictDecision.REJECTED
    assert verdict.reason_codes == (RiskCode.LIMIT_LIQUIDATION_BUFFER,), {
        "diagnostic_scope": "original verdict and fixture values; no post-failure clock probe",
        "book": verdict.book.value,
        "decision": verdict.decision.value,
        "reason_codes": tuple(code.value for code in verdict.reason_codes),
        "binding_constraint": (
            None if verdict.binding_constraint is None else verdict.binding_constraint.value
        ),
        "gate_notes": None if verdict.gates is None else verdict.gates.notes,
        "gate_codes": (
            None if verdict.gates is None else tuple(code.value for code in verdict.gates.codes)
        ),
        "gates_open": None if verdict.gates is None else verdict.gates.open,
        "fixture_now_utc_ns": rig.case[1].now_utc_ns,
        "intent_created_utc_ns": intent.created_utc_ns,
        "verdict_valid_until_utc_ns": verdict.valid_until_utc_ns,
    }
    assert refused.approval is None
    assert verdict.reservation_id is None
    assert _committed(runtime, intent) == refused
    assert _live_reservations(runtime, book) == {}
    rig = _rig(runtime)
    intent = _btc_entry(rig, risk=risk, stop="73656.40", trigger_ref="opp-g7-eleven")
    fits = _evaluate(_engine(runtime, defaults, rig), intent)
    assert fits.verdict.decision in APPROVED, fits.verdict.reason_codes
    assert fits.approval is not None
    assert fits.verdict.effective_leverage == 1
