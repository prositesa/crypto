"""Phase 4 hardening H2: arithmetic (P4 plan section 6, "H2 Arithmetic"), example tests only.

Each test pins one attack with an oracle written in ``fractions.Fraction`` from the plan's own
formulas, never from an engine helper: the extremes (equity 10 to 1e9, prices 1e-8 to 1e6, steps
1e-8 to 1,000, contract sizes 10 and 100, leverage 1 to 125, multi-tier brackets), every rounding
direction, the inverse zero denominators and negative liquidation prices, the oscillating tier
iteration, the CVaR bisection edges (x_upper 0, budget 0, already over budget), the 1E-12
quantisation exactly at a limit, and the R9 defects handed to H2 (docs/HANDOFF.md, "G4 L0 R9
defects"): RK-55 at the approved quantity and the worst entry price, a profit-locking stop under
an ADD, the open-position count row, the binding label of an RK-54 tie, a COIN-M short MARKET
entry's pool cost, the lowest leverage under per-unit rounding, the fast budget of an ADD, the
MARKET price ceiling in the verifier and the G8 code. No property test lives here (P4:328).
"""

from collections.abc import Mapping
from dataclasses import replace
from decimal import Decimal
from fractions import Fraction

import pytest

from tests.unit.risk import test_determinism as pinned
from tests.unit.risk.family_support import FamilyCase, family_case, family_spec
from tests.unit.risk.input_support import make_outcome, make_pool, make_position
from tests.unit.risk.strategies import CeilingDraw, EntryDraw, FenceDraw, PaperGuardDraw
from tests.unit.risk.test_engine_limit_properties import (
    _P9_BINDING,
    _P9_LIVE,
    _P9_QUIET,
    _fence_case,
)
from trader_domain.contract_family import ContractFamily
from trader_domain.exchange_models import MarginType, PositionDirection
from trader_domain.risk_book import (
    POOL_AVAILABLE_KEY,
    BookError,
    CapHeadroom,
    RiskScope,
    book_exposures,
    book_metrics,
    cap_candidate,
    cap_headroom,
)
from trader_domain.risk_codes import RiskCode
from trader_domain.risk_evaluate import evaluate
from trader_domain.risk_inputs import PoolBalance
from trader_domain.risk_intent import OrderKind, RiskBook, TradeIntent
from trader_domain.risk_ports import GateAnswer
from trader_domain.risk_verdict import VerdictDecision
from trader_domain.risk_verify import approval_pool_requirement_usd, verify_approval

D = Decimal
LONG = PositionDirection.LONG
SHORT = PositionDirection.SHORT
_ADD = _P9_BINDING["add-held-leg"][0]
"""A held 1.8 BTC long under the declared stop 99 and an ADD on a 10,000 USD virtual book."""


def _add_case(
    *, held_entry: D, held_stop: D, intent_update: Mapping[str, object], draw: FenceDraw = _ADD
) -> FamilyCase:
    """``draw``'s ADD with the held position's entry and stop and the intent fields replaced."""
    intent, inputs, limits, state, derived, policy = _fence_case(draw)
    (held,) = inputs.accounts[0].positions
    held = make_position(
        **{**held.model_dump(), "entry_price": held_entry, "stop_price": held_stop}
    )
    account = inputs.accounts[0].model_copy(update={"positions": (held,)})
    inputs = inputs.model_copy(update={"accounts": (account,)})
    intent = TradeIntent.model_validate({**intent.model_dump(mode="json"), **intent_update})
    return intent, inputs, limits, state, derived, policy


def _combined(held_q: Fraction, held_p: Fraction, q: Fraction, p: Fraction) -> Fraction:
    """RK-55's weighted entry of a linear position and its ADD (quantity-weighted mean)."""
    return (held_q * held_p + q * p) / (held_q + q)


def _approved(answer: GateAnswer) -> None:
    assert answer.approval is not None, answer.verdict.reason_codes
    assert answer.verdict.decision in {VerdictDecision.APPROVED, VerdictDecision.APPROVED_CLIPPED}


# --- RK-55 at the approved quantity and the worst entry price ------------------------------------


_MARKET = {"order_kind": "MARKET", "entry_price": None, "time_in_force": None}


def test_a_market_add_is_held_to_rk55_at_the_limit_it_becomes_not_at_one_step_at_the_mark() -> None:
    # Held 1.8 at 99.90, mark 100: the MARKET ADD becomes a LIMIT at 100.20 (20 bp). RK-55 keeps
    # the combined entry at or below the mark: 1.8 x (100 - 99.90) + q (100 - 100.20) >= 0, so
    # q <= .9 exactly; R9 checked one step at the mark and verify refused its 5.6 (CALC_FAILURE).
    case = _add_case(held_entry=D("99.90"), held_stop=D(99), intent_update=_MARKET)
    answer = evaluate(*case)
    _approved(answer)
    approval = answer.approval
    assert approval is not None
    assert approval.entry_price == D("100.20")
    q, step = Fraction(approval.quantity), Fraction(approval.quantity_step)
    held_q, mark = Fraction(D("1.8")), Fraction(100)
    assert _combined(held_q, Fraction(D("99.90")), q, Fraction(D("100.20"))) <= mark
    assert _combined(held_q, Fraction(D("99.90")), q + step, Fraction(D("100.20"))) > mark
    assert q == Fraction(9, 10)
    assert answer.verdict.binding_constraint is RiskCode.INV_NO_MARTINGALE
    assert verify_approval(*case, answer)
    # Held at 99.99 the bound is .09 BTC, 9 USD, under the 50 USD minimum notional: refused
    # with the exchange minimum, never CALC_FAILURE.
    case = _add_case(held_entry=D("99.99"), held_stop=D(99), intent_update=_MARKET)
    assert evaluate(*case).verdict.reason_codes == (RiskCode.SIZE_BELOW_MINIMUM,)


def test_a_limit_add_above_the_mark_is_clipped_where_its_combined_entry_reaches_the_mark() -> None:
    # Held 1.8 at 99.90, a LIMIT ADD at 100.25 above the mark 100: q <= 1.8 x .10 / .25 = .72.
    case = _add_case(
        held_entry=D("99.90"), held_stop=D(99), intent_update={"entry_price": "100.25"}
    )
    answer = evaluate(*case)
    _approved(answer)
    approval = answer.approval
    assert approval is not None
    q, step = Fraction(approval.quantity), Fraction(approval.quantity_step)
    held_q, mark = Fraction(D("1.8")), Fraction(100)
    assert _combined(held_q, Fraction(D("99.90")), q, Fraction(D("100.25"))) <= mark
    assert _combined(held_q, Fraction(D("99.90")), q + step, Fraction(D("100.25"))) > mark
    assert q == Fraction(72, 100)
    assert answer.verdict.binding_constraint is RiskCode.INV_NO_MARTINGALE
    assert verify_approval(*case, answer)


def test_an_add_whose_first_step_already_passes_the_mark_is_refused_with_rk55() -> None:
    # Held 1.8 at 100 (at the mark): any ADD above the mark lifts the combined entry above it.
    case = _add_case(held_entry=D(100), held_stop=D(99), intent_update={"entry_price": "100.25"})
    answer = evaluate(*case)
    assert answer.approval is None
    assert answer.verdict.reason_codes == (RiskCode.INV_NO_MARTINGALE,)


# --- a profit-locking stop under an ADD ----------------------------------------------------------


def test_a_declared_stop_beyond_the_combined_entry_is_measured_not_a_calc_failure() -> None:
    # Held 1.8 at 95 under a profit-locking stop at 99; the ADD buys at 100. The combined entry
    # stays below 99 for q < 7.2: the (B + 1) d_x term of the requirement has no loss-side stop
    # distance there, and the other terms (sigma, the minimum distance) decide; R9 raised.
    held = _P9_BINDING["add-held-leg"][0].held
    assert held is not None
    draw = replace(_ADD, held=replace(held, leverage=5))
    case = _add_case(held_entry=D(95), held_stop=D(99), intent_update={}, draw=draw)
    answer = evaluate(*case)
    assert RiskCode.CALC_FAILURE not in answer.verdict.reason_codes
    _approved(answer)
    approval = answer.approval
    assert approval is not None
    verdict = answer.verdict
    assert verdict.liq_required_fraction is not None
    assert verdict.liq_distance_fraction is not None
    assert verdict.liq_distance_fraction >= verdict.liq_required_fraction
    q = Fraction(approval.quantity)
    combined = _combined(Fraction(D("1.8")), Fraction(95), q, Fraction(100))
    assert combined < 99
    assert verify_approval(*case, answer)


# --- the open-position count row ----------------------------------------------------------------


def test_the_open_position_row_counts_instruments_not_quantity() -> None:
    # The golden book holds ETH and XRP (each also reserved) and asks for 15 BTC: three
    # instruments of the limit of six, never 2 + 15 x 1 = 17.
    case = pinned.golden_case()
    answer = evaluate(*case)
    _approved(answer)
    held = {p.key for a in case[1].accounts for p in a.positions}
    held |= {row.key for row in case[1].reservations}
    expected = len(held | {case[0].instrument_key})
    (row,) = (
        use for use in answer.verdict.utilization if use.code is RiskCode.LIMIT_OPEN_POSITIONS
    )
    assert expected == 3
    assert Fraction(row.used) == expected
    assert Fraction(row.headroom_after) == Fraction(row.limit) - expected


# --- the binding label of an RK-54 tie ------------------------------------------------------------


def test_an_rk54_clip_that_ties_a_cap_is_named_before_the_caps() -> None:
    # The golden request (stress-clipped to 15 at leverage 5) after a BTC loss of 15 ten minutes
    # ago: RK-54 (R9 step 6) caps the quantity at 15 too. The plan orders RK-54 before the step 8
    # caps, so the tie names INV_LOSS_CHASING, as one more stress unit at leverage 6 shows.
    case = pinned.golden_case()
    loss = make_outcome(
        quantity=D(15),
        risk_fraction=D(".05"),
        r_net=D(-1),
        pnl_net=D(-150),
        closed_utc_ns=pinned.CLOSED_UTC_NS,
        opened_utc_ns=pinned.CLOSED_UTC_NS - 3_600_000_000_000,
    )
    case = (case[0], case[1].model_copy(update={"outcomes": (loss,)}), *case[2:])
    answer = evaluate(*case)
    _approved(answer)
    assert answer.verdict.approved_quantity == D(15)
    assert answer.verdict.binding_constraint is RiskCode.INV_LOSS_CHASING
    assert answer.verdict.reason_codes == (RiskCode.SIZE_CLIPPED, RiskCode.INV_LOSS_CHASING)
    assert verify_approval(*case, answer)


# --- a COIN-M short MARKET entry's pool cost ------------------------------------------------------

_POOL = FenceDraw(
    book=RiskBook.PAPER,
    entry=EntryDraw(
        family=ContractFamily.COIN_M_DELIVERY,
        side=SHORT,
        price=D(250),
        offset_bp=None,
        stop=D("0.00319"),
        notional=D("0.20"),
        predicted_rate=D(0),
        last_rate=D(0),
    ),
    ceiling=CeilingDraw(
        risk_per_trade=D("0.00407"),
        leverage=4,
        buffer=D(0),
        open_positions=10,
        fee=D(0),
        slippage=D("0.0008"),
        m_min=D("0.02"),
        gap_budget_on=False,
        max_slippage_bps=D(20),
    ),
    guard=PaperGuardDraw(
        day_start_usd=D(2589),
        daily=D("0.084"),
        day_used=13,
        drawdown=D("0.130"),
        peak_used=36,
        reference=67,
        fast=D("0.089"),
        fast_used=8,
        step=D("0.100"),
        pending=(),
        canary=None,
    ),
    fence_margin=D("0.046"),
    m_eff_over_floor=D(0),
    guard_l_max=17,
    leverage_cap=12,
    fast=False,
    reservation=None,
    held=None,
)


def test_a_coin_m_short_market_entry_takes_the_pool_cost_of_the_limit_it_becomes() -> None:
    # The MARKET short becomes a LIMIT sell at 249.50; Binance prices a LIMIT short's margin at
    # max(P, mark, last x 1.0015) plus the open loss, which R9 priced as a MARKET at the last
    # (CALC_FAILURE in verify's pool check). The oracle: n CS / min(assumed, mark) coins.
    case = _fence_case(_POOL)
    answer = evaluate(*case)
    _approved(answer)
    approval = answer.approval
    assert approval is not None
    inputs = case[1]
    spec = inputs.instruments[0]
    market = inputs.markets[0]
    assert market.mark is not None
    assert market.last_price is not None
    assert spec.contract_size is not None
    p, mark = Fraction(approval.entry_price or 0), Fraction(market.mark.mark_price)
    assumed = max(p, mark, Fraction(market.last_price) * Fraction(2003, 2000))
    n = Fraction(approval.quantity) * Fraction(spec.contract_size)
    coins = n / min(assumed, mark) + n * max(Fraction(0), 1 / p - 1 / mark)
    (pool,) = (row for row in inputs.accounts[0].pools if row.asset == spec.margin_asset)
    assert type(pool) is PoolBalance
    assert coins <= Fraction(pool.available_balance)
    assert verify_approval(*case, answer)


# --- the lowest leverage under per-unit rounding -------------------------------------------------


def test_the_lowest_leverage_is_judged_exactly_not_on_per_unit_rounded_stress() -> None:
    # A COIN-M short where the position-stress cap decides the size: R9 rounded the stress of one
    # contract away from zero, so at the lowest feasible leverage its cap fell one step short and
    # R9 chose a higher leverage, which verify's exact lowest-leverage search refused.
    draw = replace(
        _POOL,
        entry=EntryDraw(
            family=ContractFamily.COIN_M_PERPETUAL,
            side=SHORT,
            price=D(100),
            offset_bp=21,
            stop=D("0.00427"),
            notional=D("0.47"),
            predicted_rate=D("0.00142"),
            last_rate=D("-0.00300"),
        ),
        ceiling=CeilingDraw(
            risk_per_trade=D("0.046"),
            leverage=49,
            buffer=D("2.9"),
            open_positions=8,
            fee=D("0.0007"),
            slippage=D(0),
            m_min=D("0.0171"),
            gap_budget_on=True,
            max_slippage_bps=D(20),
        ),
        guard=PaperGuardDraw(
            day_start_usd=D(7107),
            daily=D("0.200"),
            day_used=48,
            drawdown=D("0.083"),
            peak_used=40,
            reference=96,
            fast=D("0.086"),
            fast_used=93,
            step=D("0.086"),
            pending=(),
            canary=None,
        ),
        fence_margin=D(0),
        m_eff_over_floor=D("0.0088"),
        guard_l_max=32,
        leverage_cap=49,
        book=RiskBook.BACKTEST,
    )
    intent, inputs, limits, state, derived, policy = _fence_case(draw)
    from tests.unit.risk.input_support import make_pool  # noqa: PLC0415

    spec = inputs.instruments[0]
    half = D(5000)
    pools = (
        make_pool(wallet_balance=half, margin_balance=half, available_balance=half),
        make_pool(
            venue=spec.venue,
            asset=spec.margin_asset,
            wallet_balance=half / D(100),
            margin_balance=half / D(100),
            available_balance=half / D(100),
        ),
    )
    account = inputs.accounts[0].model_copy(update={"pools": pools})
    inputs = inputs.model_copy(update={"accounts": (account,)})
    case = (intent, inputs, limits, state, derived, policy)
    answer = evaluate(*case)
    _approved(answer)
    approval = answer.approval
    assert approval is not None
    # 18 contracts of 100 USD short at leverage 6: the position stress n min(s, 1 / L) + fee n is
    # 1,800 x 1/6 = 300 USD, exactly g_pos E = .03 x 10,000 (the limit itself, no quantum to
    # spare); at leverage 5 it is 360. Per-unit rounding made it 300.00000006 at 6 (17 fit) and
    # R9 took 7. The utilization row reports the exact use: no overdraft at the limit.
    assert spec.contract_size is not None
    assert (approval.quantity, approval.target_leverage) == (D(18), 6)
    n = Fraction(approval.quantity) * Fraction(spec.contract_size)
    move = Fraction(policy.book_terms.stress_moves[(spec.base_asset, SHORT)])
    fee = max(Fraction(0), Fraction(inputs.fees[0].taker_rate))
    limit = Fraction(limits.max_position_stress_fraction) * 10_000
    assert n * min(move, Fraction(1, 6)) + fee * n == limit
    assert n * min(move, Fraction(1, 5)) + fee * n > limit
    rows = [use for use in answer.verdict.utilization if use.code is RiskCode.LIMIT_STRESS_LOSS]
    assert all(use.headroom_after >= 0 for use in rows)
    assert verify_approval(*case, answer)


# --- the fast budget of an ADD ------------------------------------------------------------------


def test_a_fast_add_charges_its_whole_risk_to_the_fast_budget_of_a_non_fast_position() -> None:
    # The held 1.8 BTC long was not opened on the fast path, so the fast budget's F_used never
    # held its X_pos of -2.376 USD: a fast ADD charges G10 the whole trade (si-design G10,
    # F_used + W <= FAST x E_day), 2.37132 + 1.3174 q <= 10 x .98 gives q <= 5.638, not the 7.44
    # that crediting the published loss allowed.
    guard = _ADD.guard
    assert isinstance(guard, PaperGuardDraw)
    draw = replace(_ADD, guard=replace(guard, step=D("0.1"), fast=D("0.001")), fast=False)
    intent, inputs, limits, state, derived, policy = _fence_case(draw)
    policy = replace(policy, fast=True)
    case = (intent, inputs, limits, state, derived, policy)
    answer = evaluate(*case)
    _approved(answer)
    approval = answer.approval
    assert approval is not None
    q = Fraction(approval.quantity)
    w_held = Fraction(D("1.8")) * (1 + Fraction(D("0.0006")) * 199 + Fraction(D("0.002")) * 99)
    w_new = q * (1 + Fraction(D("0.0006")) * 199 + Fraction(D("0.002")) * 99)
    assert w_held + w_new <= Fraction(10) * Fraction(D("0.98"))
    assert answer.verdict.binding_constraint is RiskCode.CEILING_HEADROOM
    assert verify_approval(*case, answer)


# --- the MARKET price ceiling in the verifier ----------------------------------------------------


def test_the_verifier_holds_a_market_entry_to_his_max_slippage_ceiling() -> None:
    # A MARKET entry approved at 20 bp (the policy's cap and his) is re-presented under his 5 bp
    # exec.entry.max_slippage_bps with every seal repaired: the verifier must refuse the price.
    draw = replace(_P9_QUIET, entry=replace(_P9_QUIET.entry, offset_bp=None))
    intent, inputs, limits, state, derived, policy = _fence_case(draw)
    answer = evaluate(intent, inputs, limits, state, derived, policy)
    _approved(answer)
    approval = answer.approval
    assert approval is not None
    assert approval.entry_price == D("100.20")
    assert policy.ceiling is not None
    tighter = replace(
        policy,
        ceiling=replace(
            policy.ceiling, max_slippage_bps=dict.fromkeys(policy.ceiling.max_slippage_bps, D(5))
        ),
    )
    verdict = answer.verdict.model_copy(update={"policy_hash": tighter.policy_hash})
    forged = approval.model_copy(update={"verdict_hash": verdict.verdict_hash}).sealed()
    assert not verify_approval(
        intent,
        inputs,
        limits,
        state,
        derived,
        tighter,
        GateAnswer(verdict=verdict, approval=forged),
    )


# --- the G8 code --------------------------------------------------------------------------------


def test_the_g8_open_count_refuses_with_the_open_positions_code() -> None:
    # P4:1736: G8 gives RISK.LIMIT_OPEN_POSITIONS (G9 and G10 give RISK.CEILING_HEADROOM).
    full = replace(_P9_QUIET, book=RiskBook.LIVE, guard=replace(_P9_LIVE, open_count=10))
    answer = evaluate(*_fence_case(full))
    assert answer.approval is None
    assert answer.verdict.reason_codes == (RiskCode.LIMIT_OPEN_POSITIONS,)


def _third_coin_case() -> FamilyCase:
    """A 100 USD inverse contract at 3, with exactly 100 BTC available."""
    spec = family_spec("BTC", ContractFamily.COIN_M_PERPETUAL).model_copy(
        update={"tick": D(".0001")}
    )
    pools = (
        make_pool(wallet_balance=D(9700), margin_balance=D(9700), available_balance=D(9700)),
        make_pool(
            venue=spec.venue,
            asset="BTC",
            wallet_balance=D(100),
            margin_balance=D(100),
            available_balance=D(100),
        ),
    )
    return family_case(spec, price=D(3), notional=D(200), pools=pools)


def _third_coin_pool_cap(case: FamilyCase) -> CapHeadroom:
    intent, inputs, limits, _, _, policy = case
    spec = inputs.instruments[0]
    terms = policy.book_terms
    candidate = cap_candidate(
        inputs,
        spec,
        terms,
        side=LONG,
        order_kind=OrderKind.LIMIT,
        entry_price=D(3),
        unit_loss=D(1),
        margin_type=MarginType.ISOLATED,
        leverage=1,
    )
    metrics = book_metrics(
        scope=RiskScope.of_venue(spec.venue_id),
        equity=D(10000),
        exposures=book_exposures(inputs, terms),
    )
    rows = cap_headroom(metrics, candidate, limits, base_equity=D(10000))
    (pool,) = (row for row in rows if row.key == POOL_AVAILABLE_KEY)
    assert intent.entry_price == 3
    return pool


def _third_coin_pool_oracle(case: FamilyCase, quantity: D) -> Fraction:
    """The independent approval verifier's whole-order cash calculation."""
    return approval_pool_requirement_usd(
        spec=case[1].instruments[0],
        quantity=quantity,
        entry_price=D(3),
        side=LONG,
        mark_price=D(3),
        last_price=D(3),
        nonnegative_taker_fee_rate=case[1].fees[0].taker_rate,
        collateral_usd_price=Fraction(3),
    )


def test_an_inverse_whole_order_exactly_funds_three_contracts_despite_fractional_unit_margin() -> (
    None
):
    # One contract needs 100/3 BTC, not a whole 1e-8 BTC quantum; three need exactly 100 BTC.
    # Reserving an unconditional quantum underfills at two; only whole-order rounding is valid.
    case = _third_coin_case()
    pool = _third_coin_pool_cap(case)
    assert _third_coin_pool_oracle(case, D(3)) == 300
    assert _third_coin_pool_oracle(case, D(4)) > 300
    assert pool.max_quantity == 3
    assert pool.limit == 300


def test_native_inverse_pool_rounds_whole_margin_but_does_not_round_its_fee() -> None:
    case = _third_coin_case()
    intent, inputs, limits, state, derived, policy = case
    fee = inputs.fees[0].model_copy(update={"taker_rate": D("1e-12")})
    case = (intent, inputs.model_copy(update={"fees": (fee,)}), limits, state, derived, policy)
    pool = _third_coin_pool_cap(case)
    assert pool.max_quantity == 2
    assert pool.pool_cost is not None
    # Two contracts: ceil((200/3 BTC)/1e-8)*1e-8*3 USD/BTC + 200 USD*1e-12.
    expected = Fraction(D("200.0000000102"))
    assert _third_coin_pool_oracle(case, D(2)) == expected
    assert pool.pool_cost.use(D(2)) == expected
    assert expected <= 300 < _third_coin_pool_oracle(case, D(3))


def test_approved_pool_utilization_reports_actual_whole_order_rounded_margin() -> None:
    case = _third_coin_case()
    answer = evaluate(*case)
    _approved(answer)
    assert answer.approval is not None
    assert answer.approval.quantity == 2
    expected = Fraction(D("200.00000001"))
    assert _third_coin_pool_oracle(case, D(2)) == expected
    (row,) = (use for use in answer.verdict.utilization if use.code is RiskCode.INSUFFICIENT_MARGIN)
    # Raw per-unit multiplication understates use by 1e-8; multiplying rounded units overstates it.
    assert Fraction(row.used) == expected
    assert Fraction(row.headroom_after) == 300 - expected
    assert verify_approval(*case, answer)


@pytest.mark.parametrize("quantity", [D(-1), D("NaN"), D("Infinity")])
def test_native_pool_cash_rejects_invalid_quantities(quantity: D) -> None:
    cost = _third_coin_pool_cap(_third_coin_case()).pool_cost
    assert cost is not None
    assert cost.use(D(0)) == 0
    with pytest.raises(BookError):
        cost.use(quantity)
