"""Reviewer probe F6: caps judged at the caller's leverage vs the leverage D-04 chooses after."""

from decimal import Decimal
from fractions import Fraction

from tests.unit.risk.book_support import LIMITS, book_inputs, coin_spec, held, make_terms
from tests.unit.risk.money_support import SYNTHETIC_CRYPTO_TABLE
from trader_domain.exchange_models import MarginType, PositionDirection
from trader_domain.risk_book import (
    RiskScope,
    book_exposures,
    book_metrics,
    cap_candidate,
    cap_headroom,
    equity_for_sizing,
    tightest,
)
from trader_domain.risk_intent import OrderKind
from trader_domain.risk_sizing import LeverageCase, choose_leverage
from trader_domain.venues import MarginModel, VenueId


def test_probe_F6_total_stress_cap_breached_after_the_leverage_choice() -> None:
    terms = make_terms()
    specs = [coin_spec(c) for c in ("ETH", "SOL", "XRP", "AVAX", "BTC")]
    positions = [
        held(specs[0], quantity=Decimal(10), stop_price=Decimal(99), isolated_wallet=Decimal(500)),
        held(specs[1], quantity=Decimal(10), stop_price=Decimal(99), isolated_wallet=Decimal(500)),
        held(specs[2], quantity=Decimal(10), stop_price=Decimal(99), isolated_wallet=Decimal(500)),
        held(specs[3], quantity=Decimal(4), stop_price=Decimal(99), isolated_wallet=Decimal(200)),
    ]
    inputs = book_inputs(specs, positions=positions)
    scope = RiskScope.of_venue(VenueId.BINANCE)
    equity = equity_for_sizing(inputs, scope, terms)
    metrics = book_metrics(scope=scope, equity=equity, exposures=book_exposures(inputs, terms))
    cand = cap_candidate(
        inputs, specs[4], terms, side=PositionDirection.LONG, order_kind=OrderKind.LIMIT,
        entry_price=Decimal(100), unit_loss=Decimal(1), margin_type=MarginType.ISOLATED,
        leverage=5,
    )
    rows = cap_headroom(metrics, cand, LIMITS, base_equity=equity)
    bind = tightest(rows)
    q = bind.max_quantity
    print("F6 book stress", metrics.stress, "cap", LIMITS.max_stress_loss_fraction * equity,
          "binding", bind.code, bind.key, "q", q)
    case = LeverageCase(
        side=PositionDirection.LONG, model=MarginModel.BINANCE_USDM, table=SYNTHETIC_CRYPTO_TABLE,
        quantity=q, entry_price=Decimal(100), step=Decimal("0.001"), tick=Decimal("0.01"),
        contract_size=None, contract_value=None, venue_terms=None, leverage_caps=(5,),
        requirement=Decimal("0.08"), stress_move=terms.stress_move("BTC", PositionDirection.LONG),
        margin_type=MarginType.ISOLATED, equity=equity,
        margin_cap_fraction=LIMITS.max_margin_fraction, margin_used=metrics.margin,
        stress_cap_fraction=LIMITS.max_position_stress_fraction, existing_leverage=None,
    )
    got = choose_leverage(case)
    s = Fraction(terms.stress_move("BTC", PositionDirection.LONG))
    n = Fraction(got.quantity) * 100
    stress_after = Fraction(metrics.stress) + min(n * s, n / got.leverage)
    cap = Fraction(LIMITS.max_stress_loss_fraction) * Fraction(equity)
    print("F6 chosen leverage", got.leverage, "stress after", float(stress_after), "cap", float(cap))
    assert stress_after <= cap
