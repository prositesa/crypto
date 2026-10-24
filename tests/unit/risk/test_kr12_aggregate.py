"""KR12 component, unit, flow and last-price oracles; expected values use Fractions."""

from dataclasses import replace
from decimal import Context, Decimal, Inexact, localcontext
from fractions import Fraction

import pytest
from pydantic import ValidationError

from tests.unit.risk.engine_support import entry_case
from tests.unit.risk.input_support import (
    NOW_UTC_NS,
    make_account,
    make_pool,
    make_position,
    make_reservation,
)
from trader_domain.contract_family import ContractVenue
from trader_domain.risk_aggregate import (
    activate_settlement_venue,
    aggregate_equity,
    aggregate_valuation,
    pool_equity_agg,
    pool_equity_last,
    settlement_reading,
    venue_standings,
)
from trader_domain.risk_book import BookError, RiskScope, book_exposures, equity_for_sizing
from trader_domain.risk_inputs import (
    AccountState,
    RiskInputs,
    SettlementCollateral,
    SettlementHistory,
    SettlementPool,
)
from trader_domain.risk_state import NavLedger
from trader_domain.settlement import (
    BasisState,
    SettlementAsset,
    SettlementLimits,
    SettlementQuote,
    basis_state,
)
from trader_domain.venues import VenueId

D = Decimal
LIMITS = SettlementLimits(
    max_usdt_usd_basis=D(".02"), two_leg_max_basis=D(".01"), quote_max_age_ms=120_000, clear_s=3600
)


def component_pool(
    *,
    quantity: str = "200",
    price: str = "0.99864",
    usd: str = "0",
    loss: str = "0",
    at: int = NOW_UTC_NS,
) -> SettlementPool:
    """Original full precision rows: the documented .5% haircut is fixture data only."""
    exact = Context(prec=100)
    value = exact.multiply(D(quantity), D(price))
    collateral = exact.multiply(value, D(".995"))
    rows = (
        SettlementCollateral(
            asset=SettlementAsset.USDT, quantity=D(quantity), value=value, collateral=collateral
        ),
        SettlementCollateral(
            asset=SettlementAsset.USD, quantity=D(usd), value=D(usd), collateral=D(usd)
        ),
    )
    total = exact.add(collateral, D(usd))
    return SettlementPool(
        as_of_utc_ns=at,
        collateral_value=total,
        margin_equity=exact.subtract(total, D(loss)),
        currencies=rows,
    )


def kraken_account(pool: SettlementPool) -> AccountState:
    return make_account(
        venue_id=VenueId.KRAKEN,
        as_of_utc_ns=pool.as_of_utc_ns,
        pools=(
            make_pool(
                venue=ContractVenue.KRAKEN_PF,
                asset="USD",
                wallet_balance=pool.collateral_value,
                margin_balance=pool.margin_equity,
            ),
        ),
        settlement_pool=pool,
    )


def with_settlement(
    inputs: RiskInputs,
    pool: SettlementPool,
    *,
    price: str | None = "0.99864",
    stale: bool = False,
    last: str | None = "0.99864",
) -> RiskInputs:
    now = inputs.now_utc_ns
    quote = (
        None
        if price is None
        else SettlementQuote(
            usdt_usd=D(price),
            source="recorded.PF_USDTUSD",
            as_of_ms=now // 1_000_000 - (120_001 if stale else 0),
        )
    )
    prior = (
        None
        if last is None
        else SettlementQuote(
            usdt_usd=D(last), source="recorded.PF_USDTUSD", as_of_ms=now // 1_000_000 - 1
        )
    )
    history = SettlementHistory(
        as_of_utc_ns=now, held=BasisState.OK, since_ms=None, last_fresh=prior
    )
    state = basis_state(quote, now // 1_000_000, LIMITS, history.held, history.since_ms).state
    return RiskInputs.model_validate(
        {
            **inputs.model_dump(),
            "accounts": (*inputs.accounts, kraken_account(pool)),
            "settlement": quote,
            "basis": state,
            "settlement_history": history,
        }
    )


@pytest.mark.parametrize("price", [".90", ".95", ".98", ".99864", "1.02", "1.10"])
def test_usdt_components_never_borrow_an_fx_factor(price: str) -> None:
    pool = component_pool(quantity="191.2", price=price)
    quote = SettlementQuote(usdt_usd=D(price), source="recorded.index", as_of_ms=0)
    # 191.2*.995=190.244, independent of quote freshness, price and basis state.
    assert pool_equity_agg(pool, quote, D(price), 0, LIMITS) == D("190.244")
    assert pool_equity_agg(pool, None, D(price), 999_999, LIMITS) == D("190.244")
    assert pool_equity_last(pool, D(price)) == D("190.244")
    assert Fraction(291) + Fraction(pool_equity_last(pool, D(price))) - Fraction(
        ".6"
    ) * 799 == Fraction("1.844")


@pytest.mark.parametrize(
    ("price", "loss"), [(".95", "5"), ("1.05", "5"), (".95", "0"), ("1.05", "0")]
)
def test_both_residual_signs_follow_the_adverse_fraction_oracle(price: str, loss: str) -> None:
    pool = component_pool(quantity="200", price=price, usd="3", loss=loss)
    quote = SettlementQuote(usdt_usd=D(price), source="recorded.index", as_of_ms=0)
    residual = Fraction(3) - Fraction(loss)
    factor = (
        min(Fraction(1), 1 / Fraction(price))
        if residual >= 0
        else max(Fraction(1), 1 / Fraction(price))
    )
    with localcontext() as context:
        context.prec = 2
        context.traps[Inexact] = True
        actual = pool_equity_agg(pool, quote, D(price), 0, LIMITS)
    expected = Fraction(199) + residual * factor
    assert Fraction(actual) <= expected < Fraction(actual) + Fraction(2, 100_000_000)


@pytest.mark.parametrize(("usd", "blocked"), [("190", True), ("192", False)])
def test_stale_quote_headroom_is_not_the_total_stop_valuation(usd: str, blocked: bool) -> None:
    case = entry_case()
    account = case[1].accounts[0]
    native = account.pools[0].model_copy(
        update={"wallet_balance": D(292), "margin_balance": D(292)}
    )
    inputs = case[1].model_copy(
        update={"accounts": (account.model_copy(update={"pools": (native,)}),)}
    )
    inputs = with_settlement(inputs, component_pool(quantity="0", usd=usd), stale=True)
    values = aggregate_valuation(
        inputs, case[5].book_terms, LIMITS, max_state_age_ns=10_000_000_000
    )
    assert values.trip_equity == D(292) + D(usd)
    assert values.estimated_account is False
    assert Fraction(values.approval_equity) <= Fraction(292) + Fraction(usd) / Fraction("1.02")
    assert (values.approval_equity <= 480) is blocked
    assert values.trip_equity > 480


def test_native_usd_is_local_and_requires_original_component_facts() -> None:
    case = entry_case()
    inputs = with_settlement(case[1], component_pool(quantity="0", usd="200"))
    assert equity_for_sizing(inputs, RiskScope.of_venue(VenueId.KRAKEN), case[5].book_terms) == 200
    standings = venue_standings(
        inputs, case[5].book_terms, max_state_age_ns=10_000_000_000, settlement_limits=LIMITS
    )
    assert aggregate_equity(standings).value == D(10_200)
    missing = inputs.model_copy(
        update={
            "accounts": (
                inputs.accounts[0],
                inputs.accounts[1].model_copy(update={"settlement_pool": None}),
            )
        }
    )
    with pytest.raises(ValueError, match="no index"):
        equity_for_sizing(missing, RiskScope.of_venue(VenueId.KRAKEN), case[5].book_terms)


def test_legacy_absence_preserves_exact_model_bytes_and_policy_hash() -> None:
    case = entry_case()
    snapshot = case[1].model_dump_json()
    assert "settlement_pool" not in snapshot
    assert "settlement_history" not in snapshot
    assert RiskInputs.model_validate_json(snapshot).model_dump_json() == snapshot
    assert (
        replace(case[5], settlement_limits=None, settlement_total_loss_fraction=None).policy_hash
        == case[5].policy_hash
    )


@pytest.mark.parametrize("bad", ["total", "venue", "moment", "duplicate", "wrong_basis"])
def test_forged_or_cross_bound_components_never_become_valid_facts(bad: str) -> None:
    case = entry_case()
    pool = component_pool()
    if bad == "total":
        with pytest.raises(ValidationError, match="sum"):
            SettlementPool.model_validate({**pool.model_dump(), "collateral_value": D(999)})
    elif bad == "duplicate":
        with pytest.raises(ValidationError):
            SettlementPool.model_validate(
                {**pool.model_dump(), "currencies": (pool.currencies[0], pool.currencies[0])}
            )
    elif bad == "wrong_basis":
        inputs = with_settlement(case[1], pool, price=".975")
        with pytest.raises(ValueError, match="recorded basis"):
            settlement_reading(inputs.model_copy(update={"basis": BasisState.OK}), LIMITS)
    else:
        account = kraken_account(pool)
        with pytest.raises(ValidationError):
            AccountState.model_validate(
                {
                    **account.model_dump(),
                    **({"venue_id": VenueId.BINANCE} if bad == "venue" else {"as_of_utc_ns": 0}),
                }
            )


@pytest.mark.parametrize(
    ("price", "held", "elapsed", "expected"),
    [
        (".975", BasisState.OK, 0, BasisState.EXTREME),
        (".989", BasisState.OK, 0, BasisState.TWO_LEG_BLOCKED),
        (".995", BasisState.TWO_LEG_BLOCKED, 3600, BasisState.TWO_LEG_BLOCKED),
        (".995", BasisState.OK, 0, BasisState.OK),
        (".9951", BasisState.TWO_LEG_BLOCKED, 3600, BasisState.OK),
        (".9949", BasisState.TWO_LEG_BLOCKED, 3600, BasisState.TWO_LEG_BLOCKED),
        ("1.0049", BasisState.TWO_LEG_BLOCKED, 3600, BasisState.OK),
        ("1.0051", BasisState.TWO_LEG_BLOCKED, 3600, BasisState.TWO_LEG_BLOCKED),
        (".9951", BasisState.TWO_LEG_BLOCKED, 3599, BasisState.TWO_LEG_BLOCKED),
        (".9951", BasisState.EXTREME, 3600, BasisState.TWO_LEG_BLOCKED),
    ],
)
def test_retained_basis_history_has_the_exact_mirrored_kr12_goldens(
    price: str, held: BasisState, elapsed: int, expected: BasisState
) -> None:
    inputs = with_settlement(entry_case()[1], component_pool(), price=price)
    history = SettlementHistory(
        as_of_utc_ns=inputs.now_utc_ns,
        held=held,
        since_ms=inputs.now_utc_ns // 1_000_000 - elapsed * 1000,
        last_fresh=inputs.settlement,
    )
    result = basis_state(
        inputs.settlement, inputs.now_utc_ns // 1_000_000, LIMITS, held, history.since_ms
    )
    inputs = inputs.model_copy(update={"settlement_history": history, "basis": result.state})
    assert settlement_reading(inputs, LIMITS).state is expected


def test_actual_history_clock_restarts_at_the_half_boundary_before_a_new_clear() -> None:
    initial = SettlementQuote(usdt_usd=D(".9951"), source="recorded.index", as_of_ms=0)
    first = basis_state(initial, 0, LIMITS, BasisState.TWO_LEG_BLOCKED, None)
    half = SettlementQuote(usdt_usd=D(".995"), source="recorded.index", as_of_ms=3_000_000)
    reset = basis_state(half, 3_000_000, LIMITS, first.held, first.since_ms)
    assert reset.since_ms is None
    again = SettlementQuote(usdt_usd=D("1.0049"), source="recorded.index", as_of_ms=3_001_000)
    started = basis_state(again, 3_001_000, LIMITS, reset.held, reset.since_ms)
    late = again.model_copy(update={"as_of_ms": 6_600_000})
    assert (
        basis_state(late, 6_600_000, LIMITS, started.held, started.since_ms).state
        is BasisState.TWO_LEG_BLOCKED
    )


def test_activation_golden_has_distinct_usd_venue_and_aggregate_capital() -> None:
    pool = component_pool(quantity="200", price=".99864")
    quote = SettlementQuote(usdt_usd=D(".99864"), source="recorded.activation", as_of_ms=0)
    joined = activate_settlement_venue(
        NavLedger.start(D(600)), rows=pool, quote=quote, p_last=D(".99864"), now_ms=0, limits=LIMITS
    )
    assert joined.venue.equity == joined.venue.reference_capital == D("198.72936")
    assert joined.venue.nav.fraction == 1
    assert joined.aggregate.equity == joined.aggregate.reference_capital == D(799)
    assert joined.aggregate.units.fraction == 799
    assert joined.aggregate.nav.fraction == 1


@pytest.mark.parametrize("first", [False, True])
def test_unknown_activation_preserves_the_declared_reference_and_nav_projections(
    first: bool,
) -> None:
    pool = component_pool(quantity="0", usd="100")
    original = None if first else NavLedger.start(D(600)).mark(D(570))
    joined = activate_settlement_venue(
        original, rows=pool, quote=None, p_last=D(1), now_ms=120_001, limits=LIMITS
    )
    assert joined.venue == NavLedger.start(D(100))
    reference = Fraction(100) / Fraction("1.02")
    rounded_reference = D(
        (reference * 100_000_000).numerator // (reference * 100_000_000).denominator
    ).scaleb(-8)
    if original is None:
        assert joined.aggregate.equity == D(100)
        assert joined.aggregate.reference_capital == rounded_reference
        assert joined.aggregate.units.fraction == 100
        assert joined.aggregate.nav.fraction == 1
    else:
        assert joined.aggregate.reference_capital == original.reference_capital + rounded_reference
        assert joined.aggregate.nav == original.nav
        assert joined.aggregate.drawdown == original.drawdown
        assert joined.aggregate.hwm_nav == original.hwm_nav
        assert joined.aggregate.equity == D(670)


@pytest.mark.parametrize("kind", ["isolated_position", "reservation"])
def test_non_kraken_rows_cannot_borrow_usd_parity_from_another_venue(kind: str) -> None:
    case = entry_case()
    original = case[1]
    if kind == "isolated_position":
        account = original.accounts[0].model_copy(
            update={"positions": (make_position(margin_asset="USD"),)}
        )
        original = original.model_copy(update={"accounts": (account,)})
    else:
        original = original.model_copy(
            update={"reservations": (make_reservation(margin_asset="USD"),)}
        )
    original = RiskInputs.model_validate(original.model_dump())
    # Existing no-index refusal is the native control; a separate Kraken account must not
    # donate USD settlement semantics to this validated but inconsistent foreign row.
    with pytest.raises(BookError):
        book_exposures(original, case[5].book_terms)
    inputs = with_settlement(original, component_pool(quantity="0", usd="200"))
    with pytest.raises(BookError):
        book_exposures(inputs, case[5].book_terms)
    assert equity_for_sizing(inputs, RiskScope.of_venue(VenueId.KRAKEN), case[5].book_terms) == D(
        200
    )
