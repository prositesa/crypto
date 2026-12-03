"""R9 execution caps from explicit cash, liquidity and exchange-filter inputs.

The expected quantities use Fraction arithmetic on the stated raw fixtures;
neither evaluator cap helpers nor the independent verifier supplies an oracle.
"""

from dataclasses import replace
from decimal import Decimal
from fractions import Fraction
from math import gcd, lcm

import pytest

from tests.safebox import samples
from tests.unit.risk.family_support import LONG, SHORT, FamilyCase, family_case, family_spec
from tests.unit.risk.input_support import (
    LVA_ID,
    NOW_UTC_NS,
    make_pool,
    make_position,
    make_reservation,
    make_vau,
    make_working_entry,
)
from tests.unit.risk.support import make_limits
from trader_domain.canonical_json import canonical_sha256
from trader_domain.contract_family import ContractFamily
from trader_domain.exchange_models import PositionDirection
from trader_domain.guard_wire import GuardFacts, VenueGuardFacts, decode
from trader_domain.risk_codes import RiskCode
from trader_domain.risk_evaluate import evaluate, evaluate_gates
from trader_domain.risk_inputs import (
    BracketSource,
    CanarySource,
    GuardOrigin,
    GuardSource,
    LiveAuthorization,
    PriceImpact,
    VenueActivationFacts,
    VenueStateName,
    VolumeSample,
)
from trader_domain.risk_intent import LiveStage, OrderKind, RiskBook, TradeIntent
from trader_domain.risk_limits import LimitSetStatus
from trader_domain.risk_ports import GateAnswer
from trader_domain.risk_state import RiskState
from trader_domain.risk_verdict import VerdictDecision
from trader_domain.risk_verify import verify_approval
from trader_domain.venues import VenueId
from trader_safebox import wire

D = Decimal


def _assert_quantity(case: FamilyCase, quantity: str, binding: RiskCode | None) -> GateAnswer:
    answer = evaluate(*case)
    assert answer.approval is not None, answer.verdict.reason_codes
    assert answer.approval.quantity == D(quantity)
    assert answer.verdict.binding_constraint is binding
    assert answer.verdict.decision is (
        VerdictDecision.APPROVED if binding is None else VerdictDecision.APPROVED_CLIPPED
    )
    assert verify_approval(*case, answer)
    if binding is not None:
        # Repair the seals after moving one valid joint step above the cap.
        # The original request still has room, so the cap itself must reject.
        intent, inputs, _, _, _, _ = case
        spec = inputs.instrument(intent.instrument_key)
        assert spec is not None
        grid = Fraction(spec.step)
        if intent.order_kind is OrderKind.MARKET:
            market_grid = Fraction(spec.market_step)
            grid = Fraction(
                lcm(grid.numerator, market_grid.numerator),
                gcd(grid.denominator, market_grid.denominator),
            )
        increased = Fraction(quantity) + grid
        value = D(increased.numerator) / D(increased.denominator)
        approval = answer.approval
        assert approval.entry_price is not None
        notional = value * approval.entry_price
        verdict = answer.verdict.model_copy(
            update={
                "approved_quantity": value,
                "approved_notional_usd": notional,
                "approved_notional_fraction": notional / D(10000),
                "max_loss_fraction": value
                * abs(approval.entry_price - approval.stop.trigger_price)
                / D(10000),
            }
        )
        forged = approval.model_copy(
            update={
                "quantity": value,
                "verdict_hash": verdict.verdict_hash,
            }
        ).sealed()
        assert not verify_approval(*case, GateAnswer(verdict=verdict, approval=forged))
    return answer


@pytest.mark.parametrize(("available", "quantity"), [("75", ".750"), ("100", "1.000")])
def test_only_the_paying_pool_available_balance_can_fund_the_order(
    available: str, quantity: str
) -> None:
    spec = family_spec("BTC", ContractFamily.CRYPTO_PERPETUAL)
    # Total sizing equity remains 10,000; the other 9,900 USDC cannot pay
    # for this USDT-margined order. Zero fees make its pool cost exactly 100q.
    pools = (
        make_pool(wallet_balance=D(100), margin_balance=D(100), available_balance=D(available)),
        make_pool(
            asset="USDC", wallet_balance=D(9900), margin_balance=D(9900), available_balance=D(9900)
        ),
    )
    case = family_case(spec, price=D(100), pools=pools)
    assert Fraction(quantity) * 100 <= Fraction(available)
    assert (Fraction(quantity) + Fraction(spec.step)) * 100 > Fraction(available)
    _assert_quantity(case, quantity, None if available == "100" else RiskCode.INSUFFICIENT_MARGIN)


def test_an_empty_paying_pool_rejects_despite_other_available_equity() -> None:
    spec = family_spec("BTC", ContractFamily.CRYPTO_PERPETUAL)
    pools = (
        make_pool(wallet_balance=D(100), margin_balance=D(100), available_balance=D(0)),
        make_pool(
            asset="USDC", wallet_balance=D(9900), margin_balance=D(9900), available_balance=D(9900)
        ),
    )
    answer = evaluate(*family_case(spec, price=D(100), pools=pools))
    assert answer.verdict.decision is VerdictDecision.REJECTED
    assert answer.verdict.reason_codes == (RiskCode.INSUFFICIENT_MARGIN,)
    assert answer.approval is None


@pytest.mark.parametrize("reservation", ["undispatched", "dispatched", "other_pool"])
def test_pool_room_subtracts_only_own_undispatched_margin_in_that_pool(reservation: str) -> None:
    btc = family_spec("BTC", ContractFamily.CRYPTO_PERPETUAL)
    eth = family_spec("ETH", ContractFamily.CRYPTO_PERPETUAL)
    asset = "USDC" if reservation == "other_pool" else "USDT"
    eth = eth.model_copy(update={"margin_asset": asset})
    pools = (
        make_pool(wallet_balance=D(9900), margin_balance=D(9900), available_balance=D(100)),
        make_pool(
            asset="USDC", wallet_balance=D(100), margin_balance=D(100), available_balance=D(100)
        ),
    )
    intent, inputs, limits, state, derived, policy = family_case(
        btc, price=D(100), extra_specs=(eth,), prices={"ETH": D(100)}, pools=pools
    )
    pending = make_reservation(
        symbol=eth.symbol,
        margin_asset=asset,
        quantity=D(".25"),
        entry_price=D(100),
        stop_price=D(99),
        margin=D(25),
        dispatched=reservation == "dispatched",
    )
    inputs = inputs.model_copy(update={"reservations": (pending,)})
    case = intent, inputs, limits, state, derived, policy
    room = Fraction(100) - (25 if reservation == "undispatched" else 0)
    quantity = ".750" if reservation == "undispatched" else "1.000"
    assert Fraction(quantity) * 100 == room
    assert (Fraction(quantity) + Fraction(btc.step)) * 100 > room
    _assert_quantity(
        case,
        quantity,
        RiskCode.INSUFFICIENT_MARGIN if reservation == "undispatched" else None,
    )


@pytest.mark.parametrize("existing", ["none", "held", "working", "reserved"])
def test_one_position_limit_counts_held_working_and_undispatched_symbols(existing: str) -> None:
    btc = family_spec("BTC", ContractFamily.CRYPTO_PERPETUAL)
    eth = family_spec("ETH", ContractFamily.CRYPTO_PERPETUAL)
    held = (
        ()
        if existing != "held"
        else (
            make_position(
                symbol=eth.symbol,
                quantity=D(".1"),
                entry_price=D(100),
                stop_price=D(99),
                leverage=1,
                isolated_wallet=D(10),
            ),
        )
    )
    limits = make_limits({"risk.limits.max_open_positions": 1})
    intent, inputs, limits, state, derived, policy = family_case(
        btc,
        price=D(100),
        extra_specs=(eth,),
        prices={"ETH": D(100)},
        positions=held,
        limits=limits,
    )
    if existing == "working":
        entry = make_working_entry(
            symbol=eth.symbol, quantity=D(".1"), price=D(100), stop_price=D(99)
        )
        account = inputs.accounts[0].model_copy(update={"working_entries": (entry,)})
        inputs = inputs.model_copy(update={"accounts": (account,)})
    elif existing == "reserved":
        pending = make_reservation(
            symbol=eth.symbol, quantity=D(".1"), entry_price=D(100), stop_price=D(99), margin=D(10)
        )
        inputs = inputs.model_copy(update={"reservations": (pending,)})
    case = intent, inputs, limits, state, derived, policy
    if existing == "none":
        _assert_quantity(case, "1", None)
    else:
        # One existing distinct symbol plus this new BTC symbol exceeds one;
        # shrinking the candidate cannot make a second position permissible.
        after = 1 + 1
        assert after > limits.max_open_positions
        answer = evaluate(*case)
        assert answer.verdict.decision is VerdictDecision.REJECTED
        assert answer.verdict.reason_codes == (RiskCode.LIMIT_OPEN_POSITIONS,)
        assert answer.approval is None


def _live_stage_case(stage: LiveStage, reference: Decimal | None) -> FamilyCase:
    spec = family_spec("BTC", ContractFamily.CRYPTO_PERPETUAL)
    limits = make_limits(status=LimitSetStatus.LIVE_CONFIRMED)
    intent, inputs, limits, state, derived, policy = family_case(
        spec, price=D(100), notional=D(1000), limits=limits
    )
    intent = TradeIntent.model_validate({**intent.model_dump(mode="json"), "book": "LIVE"})
    state = RiskState.start(
        book=RiskBook.LIVE, scope=state.scope, equity=D(10000), durable=False, now_ns=NOW_UTC_NS
    )
    table = inputs.brackets[0].model_copy(
        update={"source": BracketSource.SIGNED_READ, "as_of_utc_ns": NOW_UTC_NS}
    )
    assert policy.guard_leverage is not None
    assert policy.ceiling is not None
    ceiling_hash = policy.ceiling.sha256
    # A separate synthetic safe-box client response for this flat LIVE account;
    # the PAPER virtual producer is not a source of LIVE guard evidence.
    facts = replace(
        decode(VenueGuardFacts, wire.encode(samples.venue_guard_facts(quiet=True))),
        equity_guard_usd=D(10000),
        day_start_equity_usd=D(10000),
        hwm_nav=D(1),
        nav_units=D(10000),
        headroom_daily_usd=D(1000),
        headroom_drawdown_usd=D(1500),
        headroom_fast_usd=D(200),
        funding_reserve_usd=D(0),
        permission_read_at_ns=NOW_UTC_NS,
        state_age_ms=0,
    )
    snapshot = replace(
        decode(GuardFacts, wire.encode(samples.guard_facts())),
        venues={VenueId.BINANCE: facts},
        headroom_total_usd=D(4000),
        headroom_fast_total_usd=D(200),
        open_count=0,
        human_resumes=(),
        registered_authorities={},
        gap_exposure_usd=D(0),
        headroom_gap_usd=D(4000),
        release_suspect=None,
        ceiling_set_sha256=ceiling_hash,
        consent_id=LVA_ID,
        facts_seq=1,
        as_of_ns=NOW_UTC_NS,
    )
    policy = replace(
        policy,
        live_stage=stage,
        reference_equity=reference,
        guard=snapshot,
        guard_origin=GuardOrigin(
            book=RiskBook.LIVE,
            source=GuardSource.SBOX_CLIENT,
            virtual_account_hash=None,
            canary_source=CanarySource.SBOX_LAST,
            canary_other_venues=None,
        ),
        guard_leverage=policy.guard_leverage.model_copy(
            update={"bracket_sha256": canonical_sha256(table.model_dump())}
        ),
    )
    consent = LiveAuthorization(
        confirmation_id=LVA_ID,
        limit_set_hash=ceiling_hash,
        stage=stage,
        confirmed_utc_ns=NOW_UTC_NS,
    )
    operating = inputs.venue_operating[0].model_copy(update={"live_lock_passed": True})
    inputs = inputs.model_copy(
        update={
            "book": RiskBook.LIVE,
            "brackets": (table,),
            "venue_operating": (operating,),
            "live_authorization": consent,
            "venue_authorizations": (make_vau(limit_set_hash=ceiling_hash),),
            "venue_activations": (
                VenueActivationFacts(
                    venue_id=VenueId.BINANCE,
                    state=VenueStateName.ACTIVE,
                    as_of_utc_ns=NOW_UTC_NS,
                ),
            ),
        }
    )
    assert evaluate_gates(intent, inputs, limits, state, policy).codes == ()
    return intent, inputs, limits, state, derived, policy


@pytest.mark.parametrize(
    ("stage", "reference", "expected"),
    [
        (LiveStage.CONTROLLED, "10000", "1"),
        (LiveStage.CONTROLLED, "25000", "2.5"),
        (LiveStage.FULL, "10000", "10"),
    ],
)
def test_controlled_live_uses_the_smaller_capital_base_for_the_request(
    stage: LiveStage, reference: str, expected: str
) -> None:
    case = _live_stage_case(stage, D(reference))
    limits = case[2]
    base = (
        min(
            Fraction(10000), Fraction(limits.controlled_live_capital_fraction) * Fraction(reference)
        )
        if stage is LiveStage.CONTROLLED
        else Fraction(10000)
    )
    # Original request is 10% notional. With a 1% stop the cost-free risk
    # fraction is .001; both the request and f_eff use the controlled base.
    assert Fraction(expected) * 100 == Fraction(".1") * base
    _assert_quantity(case, expected, None)


def test_controlled_live_without_its_reference_capital_never_approves() -> None:
    answer = evaluate(*_live_stage_case(LiveStage.CONTROLLED, None))
    assert answer.verdict.decision is VerdictDecision.REJECTED
    assert answer.verdict.reason_codes == (RiskCode.CALC_FAILURE,)
    assert answer.approval is None


def test_volume_cap_clips_at_the_exact_measured_quote_share() -> None:
    limits = make_limits({"risk.limits.max_notional_share_of_volume_24h": D(".000015")})
    case = family_case(
        family_spec("BTC", ContractFamily.CRYPTO_PERPETUAL), price=D(100), limits=limits
    )
    intent, inputs, limits, state, derived, policy = case
    market = inputs.markets[0]
    volume = VolumeSample(quote_volume_24h=D(5000000), as_of_utc_ns=NOW_UTC_NS)
    market = market.model_copy(
        update={"liquidity": market.liquidity.model_copy(update={"volume": volume})}
    )
    inputs = inputs.model_copy(update={"markets": (market,)})
    room = Fraction(5000000) * Fraction(".000015")
    assert Fraction(".750") * 100 == room
    assert Fraction(".751") * 100 > room
    _assert_quantity(
        (intent, inputs, limits, state, derived, policy), ".750", RiskCode.VOLUME_TOO_LOW
    )


@pytest.mark.parametrize("side", [LONG, SHORT])
def test_depth_cap_uses_only_the_side_that_will_be_taken(side: PositionDirection) -> None:
    case = family_case(
        family_spec("BTC", ContractFamily.CRYPTO_PERPETUAL), price=D(100), direction=side
    )
    intent, inputs, limits, state, derived, policy = case
    market = inputs.markets[0]
    assert market.liquidity.depth is not None
    depth = market.liquidity.depth.model_copy(
        update={
            "ask_notional": D(750 if side is LONG else 5000),
            "bid_notional": D(750 if side is SHORT else 5000),
        }
    )
    market = market.model_copy(
        update={"liquidity": market.liquidity.model_copy(update={"depth": depth})}
    )
    inputs = inputs.model_copy(update={"markets": (market,)})
    room = Fraction(750) * Fraction(limits.max_notional_share_of_depth)
    assert Fraction(".750") * 100 == room
    assert Fraction(".751") * 100 > room
    _assert_quantity(
        (intent, inputs, limits, state, derived, policy), ".750", RiskCode.DEPTH_TOO_THIN
    )


def test_fresh_measured_impact_can_only_lower_the_order_size() -> None:
    case = family_case(family_spec("BTC", ContractFamily.CRYPTO_PERPETUAL), price=D(100))
    intent, inputs, limits, state, derived, policy = case
    market = inputs.markets[0]
    impact = PriceImpact(fraction_per_million_notional=D(25), window_s=60, as_of_utc_ns=NOW_UTC_NS)
    market = market.model_copy(
        update={"liquidity": market.liquidity.model_copy(update={"impact": impact})}
    )
    inputs = inputs.model_copy(update={"markets": (market,)})
    max_move = Fraction(policy.entry_slippage_bps) / 10000
    assert Fraction(".800") * 100 * 25 / 1000000 == max_move
    assert Fraction(".801") * 100 * 25 / 1000000 > max_move
    _assert_quantity(
        (intent, inputs, limits, state, derived, policy), ".800", RiskCode.DEPTH_TOO_THIN
    )


@pytest.mark.parametrize("pool_binds", [False, True])
def test_five_thousandths_lot_grid_cannot_be_replaced_by_three_decimal_precision(
    *, pool_binds: bool
) -> None:
    spec = family_spec("BTC", ContractFamily.CRYPTO_PERPETUAL).model_copy(
        update={"step": D(".005"), "min_qty": D(".005")}
    )
    available = D("75.30") if pool_binds else D(10000)
    requested = D(100) if pool_binds else D("75.30")
    pool = make_pool(available_balance=available)
    case = family_case(spec, price=D(100), notional=requested, pools=(pool,))
    raw_quantity = Fraction("75.30") / 100
    assert raw_quantity == Fraction(".753")
    assert raw_quantity % Fraction(".001") == 0
    assert raw_quantity % Fraction(".005") != 0
    assert Fraction(".750") + Fraction(".005") > raw_quantity
    _assert_quantity(case, ".750", RiskCode.INSUFFICIENT_MARGIN if pool_binds else None)


@pytest.mark.parametrize(
    ("kind", "lot_max", "market_max", "lot_step", "market_step", "expected"),
    [
        ("LIMIT", ".750", ".500", ".001", ".001", ".750"),
        ("MARKET", ".750", ".600", ".001", ".001", ".600"),
        ("MARKET", ".600", ".750", ".001", ".001", ".600"),
        ("MARKET", ".753", ".752", ".003", ".002", ".750"),
    ],
)
def test_lot_and_market_maxima_are_applied_before_the_executable_limit_is_sealed(
    kind: str, lot_max: str, market_max: str, lot_step: str, market_step: str, expected: str
) -> None:
    spec = family_spec("BTC", ContractFamily.CRYPTO_PERPETUAL).model_copy(
        update={
            "max_qty": D(lot_max),
            "market_max_qty": D(market_max),
            "step": D(lot_step),
            "min_qty": D(lot_step),
            "market_step": D(market_step),
            "market_min_qty": D(market_step),
        }
    )
    intent, inputs, limits, state, derived, policy = family_case(spec, price=D(100))
    if kind == "MARKET":
        intent = TradeIntent.model_validate(
            {
                **intent.model_dump(mode="json"),
                "order_kind": "MARKET",
                "entry_price": None,
                "time_in_force": None,
            }
        )
    maximum = (
        min(Fraction(lot_max), Fraction(market_max)) if kind == "MARKET" else Fraction(lot_max)
    )
    joint = Fraction(lcm(int(D(lot_step) * 1000), int(D(market_step) * 1000)), 1000)
    grid = joint if kind == "MARKET" else Fraction(lot_step)
    assert Fraction(expected) <= maximum
    assert Fraction(expected) + grid > maximum
    case = intent, inputs, limits, state, derived, policy
    answer = _assert_quantity(case, expected, RiskCode.LIMIT_POSITION_NOTIONAL)
    assert answer.approval is not None
    assert answer.approval.order_kind is OrderKind.LIMIT
    if kind == "MARKET":
        assert Fraction(answer.approval.quantity) % Fraction(market_step) == 0
        assert answer.approval.entry_price == D("100.20")
        assert answer.approval.provenance is not None
        assert answer.approval.provenance.worst_entry_price == D("100.20")
