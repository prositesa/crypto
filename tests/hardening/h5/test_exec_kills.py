"""P5 H5 area 'exec': killing tests for the rows of rows/exec.json no existing test kills.

Each test exercises the real production behaviour the plan line of its row states, on
unmutated code it passes; it names the row it was written for. Written by a non-author of the
guards. The rows (and why the existing tests do not kill them) are in rows/exec.json:

* M5-85 (PLAN E4 "The audit row is written before the effect"): the real Repository.insert
  under a trigger that refuses an effect row without its audit row; the existing name-matched
  test can only end in sqlite3.IntegrityError, which earns no kill credit;
* the E14 review survivors E14R-R01..R17 (r6/e14-review, killed=false at review): the real
  tools.cap_applies, check_entry_cap, entry_result, plan_twap, restore_twap and the
  TwapRunner slice shaper.
"""

import hashlib
import sqlite3
from dataclasses import replace
from decimal import Decimal
from pathlib import Path
from typing import TYPE_CHECKING, cast

import pytest

from tests.unit.execution import oms_normal_inputs as oms_inputs
from tests.unit.execution import test_plan as plan_cases
from tests.unit.execution.e11_support import MemoryJournal, sim_entry
from tests.unit.execution.test_journal_model import make_key, make_record, wire_json
from tests.unit.risk.input_support import make_spec
from tests.unit.store.e4_support import job, repository
from tests.unit.store.support import STEP_1B_NS
from trader.execution import tools
from trader.store import core_database_settings
from trader.store.writer_thread import WriterThread
from trader_domain.clock import ManualClock
from trader_domain.exchange_models import Side
from trader_domain.exec_ids import DispatchKey, DispatchPurpose
from trader_domain.exec_machine import OrderRecord, OrderState
from trader_domain.exec_plan import DispatchPlan, PlanFacts, Refusal, cap_price, plan_dispatch
from trader_domain.risk_codes import RiskCode
from trader_domain.risk_intent import RiskBook
from trader_domain.venue_models import OrderRequest, Tif

if TYPE_CHECKING:
    from trader.execution.engine import ExecJournal

D = Decimal
REFUSED = Refusal(RiskCode.EXCESSIVE_SLIPPAGE)
CONFIG = tools.ToolConfig(
    twap_books=frozenset({RiskBook.SIMULATION, RiskBook.PAPER}),
    depth_fraction_trigger=D("0.10"),
    max_slices=10,
    interval_s=10,
)


def _planned() -> tuple[OrderRequest, PlanFacts]:
    """The capped LIMIT IOC entry request exec_plan gives the plan tests' approval."""
    native = plan_cases.approval()
    facts = plan_cases.facts(native)
    planned = plan_dispatch(native, make_spec(), facts)
    assert isinstance(planned, DispatchPlan)
    return planned.request, facts


def _cap(side: Side, facts: PlanFacts) -> Decimal:
    return cap_price(side, facts.reference_price, facts.max_slippage_bps, make_spec())


def _order(request: OrderRequest, state: OrderState, filled: Decimal) -> OrderRecord:
    """The committed OMS row of ``request`` in ``state`` with ``filled`` executed."""
    family = make_spec().family
    sent = oms_inputs.order(
        OrderState.SENT,
        quantity=request.quantity,
        client_id=request.client_id,
        scope=request.scope,
        key=request.key,
        family=family,
        pre_dispatch_position=oms_inputs.position(request.scope, key=request.key, family=family),
    )
    return replace(sent, state=state, cumulative_quantity=filled)


# --- M5-85: the audit row is written before the effect (E4) ----------------------------------
LATE_AUDIT = "audit was late"
"""The RAISE text of the prior-audit trigger below: the only refusal this test turns into a kill."""


def test_m5_85_the_audit_row_precedes_its_effect_row(tmp_path: Path) -> None:
    data = tmp_path / "data"
    data.mkdir()
    owner = WriterThread(core_database_settings(data, busy_timeout_ms=500), ManualClock(STEP_1B_NS))
    try:
        owner.call(
            lambda writer: writer.execute(
                "CREATE TRIGGER require_prior_audit BEFORE INSERT ON guard_job WHE"
                "N NOT EXISTS(SELECT 1 FROM audit_log WHERE seq=NEW.audit_seq AND "
                "action='ROW_INSERT') BEGIN SELECT RAISE(ABORT,'audit was late'); "
                "END"
            )
        )
        try:
            repository(owner).insert(job(), event_kind="GUARD_JOB_CREATED")
        except sqlite3.IntegrityError as refused:
            if LATE_AUDIT not in str(refused):
                raise  # another integrity failure: an error, never this row's kill
            pytest.fail(f"the effect row was written before its audit row: {refused}")
        assert owner.call(lambda writer: writer.query("SELECT state FROM guard_job")) == [
            ("PENDING",)
        ]
    finally:
        owner.close()


# --- E14 review survivors (P5 E14: the maximum-slippage cap, GTX/IOC/FOK, TWAP) --------------
def test_e14r_r01_a_reduce_only_primary_entry_is_never_capped() -> None:
    """R01 (cap_applies ignores reduce_only): a reduce-only order is never capped (C-27)."""
    request, facts = _planned()
    assert tools.cap_applies(request) is True
    reducing = request.model_copy(update={"reduce_only": True})
    assert tools.cap_applies(reducing) is False
    beyond = reducing.model_copy(update={"price": _cap(Side.BUY, facts) + D("0.1")})
    assert tools.check_entry_cap(beyond, make_spec(), facts) is None


def test_e14r_r02_an_order_of_another_purpose_is_never_capped() -> None:
    """R02 (cap_applies ignores the PRIMARY purpose): only a PRIMARY entry is capped."""
    request, _ = _planned()
    assert tools.cap_applies(request) is True
    others = [purpose for purpose in DispatchPurpose if purpose is not DispatchPurpose.PRIMARY]
    assert others
    for purpose in others:
        key = DispatchKey(request.dispatch_key.intent_id, purpose, 0, 0)
        other = request.model_copy(update={"dispatch_key": key})
        assert tools.cap_applies(other) is False, purpose


def test_e14r_r03_a_fok_entry_priced_beyond_its_cap_is_refused() -> None:
    """R03 (check_entry_cap leaves FOK uncapped): a FOK entry is capped like an IOC."""
    request, facts = _planned()
    cap = _cap(Side.BUY, facts)
    fok = request.model_copy(update={"tif": Tif.FOK, "price": cap})
    assert tools.check_entry_cap(fok, make_spec(), replace(facts, best_opposite=cap)) is None
    beyond = fok.model_copy(update={"price": cap + D("0.1")})
    assert tools.check_entry_cap(beyond, make_spec(), replace(facts, best_opposite=cap)) == REFUSED
    # PRICE-MOVES-LIMIT-ORDERS-20261119: the moved ask cannot raise this FOK limit.
    into = replace(facts, best_opposite=cap + D("0.1"))
    assert tools.check_entry_cap(fok, make_spec(), into) is None
    assert fok.price == cap


def test_e14r_r04_a_sell_entry_beyond_its_cap_is_refused() -> None:
    """R04 (the SELL side skips its price cap): a limit below the cap is refused.

    A lower best bid alone cannot force a fill below the retained SELL limit.
    """
    request, facts = _planned()
    cap = _cap(Side.SELL, facts)
    sell = request.model_copy(update={"side": Side.SELL, "price": cap})
    at_cap = replace(facts, best_opposite=cap)
    assert tools.check_entry_cap(sell, make_spec(), at_cap) is None
    below = sell.model_copy(update={"price": cap - D("0.1")})
    assert tools.check_entry_cap(below, make_spec(), at_cap) == REFUSED
    into = replace(facts, best_opposite=cap - D("0.1"))
    assert tools.check_entry_cap(sell, make_spec(), into) is None
    assert sell.price == cap


def test_e14r_r06_a_buy_entry_above_the_price_band_is_refused() -> None:
    """R06 (the BUY PERCENT_PRICE/marketTakeBound upper band dropped): a BUY entry inside its
    cap but above the mark's upper band is refused."""
    request, facts = _planned()
    cap = _cap(Side.BUY, facts)
    at_cap = request.model_copy(update={"price": cap})
    inside = replace(facts, best_opposite=cap)
    assert tools.check_entry_cap(at_cap, make_spec(), inside) is None
    low_mark = replace(inside, mark_price=facts.mark_price * D("0.94"))
    assert tools.check_entry_cap(at_cap, make_spec(), low_mark) == REFUSED


def test_e14r_r07_a_rejected_entry_with_a_fill_is_unresolved() -> None:
    """R07 (a REJECTED order with a fill read as NO_FILL): it is UNRESOLVED and releases
    nothing; a REJECTED order with no fill is the terminal no-fill."""
    request, _ = _planned()
    unfilled = tools.entry_result(
        request, _order(request, OrderState.REJECTED, D(0)), cancel_due_mono_ns=None
    )
    assert unfilled == tools.EntryResult(tools.EntryResultKind.NO_FILL, D(0), request.quantity)
    filled = request.quantity / 2
    result = tools.entry_result(
        request, _order(request, OrderState.REJECTED, filled), cancel_due_mono_ns=None
    )
    assert result == tools.EntryResult(tools.EntryResultKind.UNRESOLVED, filled, D(0))


def test_e14r_r08_only_a_resting_gtx_carries_the_ttl_cancel() -> None:
    """R08 (every resting TIF given the GTX TTL): only a GTX rests with its TTL cancel time."""
    request, _ = _planned()
    due = 123_456_789
    gtx = request.model_copy(update={"tif": Tif.GTX})
    resting = tools.entry_result(gtx, _order(gtx, OrderState.ACKED, D(0)), cancel_due_mono_ns=due)
    assert resting == tools.EntryResult(tools.EntryResultKind.RESTING, D(0), D(0), due)
    for tif in (Tif.GTC, Tif.GTD):
        other = request.model_copy(update={"tif": tif})
        result = tools.entry_result(
            other, _order(other, OrderState.ACKED, D(0)), cancel_due_mono_ns=due
        )
        assert result == tools.EntryResult(tools.EntryResultKind.RESTING, D(0), D(0), None), tif


def test_e14r_r10_an_approval_equal_to_the_trigger_share_is_sent_whole() -> None:
    """R10 (the trigger boundary < instead of <=): an approval of exactly
    exec.twap.depth_fraction_trigger of the visible depth inside the cap is sent whole."""
    _, approved, _ = sim_entry(1460)
    facts = plan_cases.facts(approved)
    planned = plan_dispatch(approved, make_spec(), facts)
    assert isinstance(planned, DispatchPlan)
    price = planned.request.price
    assert price is not None
    exact = ((price, approved.quantity / CONFIG.depth_fraction_trigger),)
    assert approved.quantity == exact[0][1] * CONFIG.depth_fraction_trigger
    assert tools.plan_twap(approved, make_spec(), facts, exact, CONFIG) is None


def test_e14r_r15_restore_twap_counts_only_this_intents_primary_rows() -> None:
    """R15 (restore_twap counts rows of every purpose): a protective row of the same intent is
    never a TWAP slice of its restored run."""
    journal = MemoryJournal()
    primary = make_record(0)
    journal.reserve(primary)
    stop_key = DispatchKey(primary.key.intent_id, DispatchPurpose.PROTECT_STOP, 0, 0)
    stop_cid = "stpL00" + "1" * 26
    request = wire_json(
        {
            "request_id": "request-stop",
            "venue": "BINANCE",
            "segment": "USD_M",
            "endpoint_id": "SYNTHETIC_ORDER_CREATE",
            "params": {"symbol": "BTCUSDT", "side": "SELL", "quantity": "1"},
            "client_id": stop_cid,
            "intent_id": primary.key.intent_id,
            "envelope": None,
        }
    )
    stop = make_record(
        1,
        key=stop_key,
        client_id=stop_cid,
        canonical_request=request,
        request_hash=hashlib.sha256(request).hexdigest(),
        side=Side.SELL,
        reduce_only=True,
    )
    journal.reserve(stop)
    assert primary.key == make_key(0)
    _, sim, _ = sim_entry(1461)
    approved = sim.model_copy(update={"intent_id": primary.key.intent_id, "quantity": D(5)})
    restored = tools.restore_twap(cast("ExecJournal", journal), approved)
    assert restored is not None
    assert restored.sent == ((primary.key, primary.quantity),)
    assert restored.end is tools.TwapEnd.RESTART


def test_e14r_r17_a_slice_priced_beyond_its_cap_is_refused_by_the_shaper() -> None:
    """R17: the shaper refuses a slice LIMIT beyond its cap, never storing it.

    A moved quote alone leaves a valid limit's exact price and quantity held.
    """
    approved = plan_cases.approval()
    request, facts = _planned()
    shaper = tools.TwapRunner(
        clock=ManualClock(0, 0),
        journal=cast("ExecJournal", MemoryJournal()),
        gate=cast("tools.SliceGate", None),
        control=cast("tools.TwapControl", None),
        waiter=cast("tools.Waiter", None),
        fills=cast("tools.SliceFills", None),
        protection=cast("tools.SliceProtection", None),
        depth=cast("tools.DepthReading", None),
        admission=cast("tools.SliceLedger", None),
        config=CONFIG,
    )
    cap = _cap(Side.BUY, facts)
    quantity = request.quantity
    shaped = shaper.shape(
        approved, request, quantity, make_spec(), replace(facts, best_opposite=cap)
    )
    assert isinstance(shaped, OrderRequest)
    assert (shaped.quantity, shaped.price) == (quantity, request.price)
    moved = replace(facts, best_opposite=cap + D("0.1"))
    held = shaper.shape(approved, request, quantity, make_spec(), moved)
    assert isinstance(held, OrderRequest)
    assert (held.quantity, held.price) == (quantity, request.price)
    beyond = OrderRequest.model_validate(
        {**request.model_dump(), "price": cap + make_spec().tick}, strict=True
    )
    assert shaper.shape(approved, beyond, quantity, make_spec(), moved) == REFUSED
