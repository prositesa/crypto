"""KR1 Kraken account, liquidation and continuous funding rows, with independent oracles."""

from decimal import Decimal, Inexact, localcontext
from fractions import Fraction
from itertools import product
from typing import Any

import pytest
from pydantic import ValidationError

from tests.unit.risk.engine_support import entry_case
from tests.unit.risk.input_support import make_account, make_inputs, make_pool
from tests.unit.risk.support import make_intent
from trader_domain.contract_family import ContractVenue
from trader_domain.exchange_models import PositionDirection
from trader_domain.risk_codes import RiskCode
from trader_domain.risk_evaluate import evaluate_gates
from trader_domain.risk_inputs import (
    AccountModes,
    BracketBasis,
    BracketSource,
    BracketTable,
    BracketTier,
)
from trader_domain.risk_money import (
    FundingCaps,
    HourlyFunding,
    LiquidationStatus,
    PositionCaps,
    adverse_hourly_rate,
    funding_estimate,
    funding_intervals_of,
    hourly_cost_terms,
    hourly_funding_reserve,
    liquidation_price,
    loss_per_unit,
    venue_position_cap,
)
from trader_domain.risk_records import content_hash
from trader_domain.venue_liquidation import VenueMarginTerms
from trader_domain.venues import InstrumentKey, MarginModel, VenueId

D = Decimal
KR = ContractVenue.KRAKEN_PF
KEY = InstrumentKey(KR, "PF_XBTUSD")
LONG, SHORT = PositionDirection.LONG, PositionDirection.SHORT
CAPS = FundingCaps(max_rate=D("0.005"), min_rate=None)


def funding(rate: str, prediction: str | None) -> HourlyFunding:
    return HourlyFunding(
        relative_rate=D(rate),
        relative_prediction=None if prediction is None else D(prediction),
        absolute_rate=D("99999"),
        absolute_prediction=D("1.5668"),
    )


@pytest.mark.parametrize(
    "assets", [None, (), ("USD",), ("USDT",), ("USD", "USDT"), ("BTC",), ("USDC",)]
)
@pytest.mark.parametrize(
    ("unified", "pnl", "permission"),
    list(
        product((None, False, True), (None, (), ("PF_XBTUSD",)), (None, "READ_ONLY", "FULL_ACCESS"))
    ),
)
def test_collateral_wallet_modes_have_the_full_fail_closed_truth_table(
    assets: tuple[str, ...] | None,
    unified: bool | None,
    pnl: tuple[str, ...] | None,
    permission: str | None,
) -> None:
    modes = AccountModes.of_collateral_wallet(
        collateral_assets=assets,
        unified_wallet=unified,
        general_permission=permission,
        pnl_usd_symbols=pnl,
    )
    supported_collateral = assets is not None and set(assets) <= {"USD", "USDT"}
    account = make_account(
        venue_id=VenueId.KRAKEN, pools=(make_pool(venue=KR, asset="USD"),), modes=modes
    )
    assert modes.one_way is True
    assert (modes.single_asset_ok is True) == supported_collateral
    assert modes.trading_locked is (None if permission is None else permission != "FULL_ACCESS")
    expected = supported_collateral and unified is False and pnl == ("PF_XBTUSD",)
    assert account.modes_supported(KEY, entry=True) == expected
    assert account.modes_supported(KEY, entry=False) == supported_collateral


@pytest.mark.parametrize(
    ("unified", "pnl", "refused"),
    [
        (False, ("PF_XBTUSD",), False),
        (True, ("PF_XBTUSD",), True),
        (None, ("PF_XBTUSD",), True),
        (False, (), True),
        (False, None, True),
    ],
)
def test_the_actual_entry_gate_consumes_wallet_and_per_symbol_pnl_modes(
    unified: bool | None,
    pnl: tuple[str, ...] | None,
    refused: bool,
) -> None:
    _, _, limits, state, _, policy = entry_case()
    intent = make_intent(venue=KR, symbol=KEY.symbol)
    modes = AccountModes.of_collateral_wallet(
        collateral_assets=("USD",),
        unified_wallet=unified,
        general_permission="FULL_ACCESS",
        pnl_usd_symbols=pnl,
    )
    account = make_account(
        venue_id=VenueId.KRAKEN, pools=(make_pool(venue=KR, asset="USD"),), modes=modes
    )
    inputs = make_inputs(accounts=(account,), instruments=())
    report = evaluate_gates(intent, inputs, limits, state, policy)
    assert (RiskCode.ACCOUNT_MODE_UNSUPPORTED in report.codes) == refused


def test_usd_pool_is_admitted_only_on_the_usd_settled_segment() -> None:
    make_account(venue_id=VenueId.KRAKEN, pools=(make_pool(venue=KR, asset="USD"),))
    for segment, venue, asset in (
        (KR, VenueId.KRAKEN, "USDT"),
        (ContractVenue.USD_M, VenueId.BINANCE, "USD"),
    ):
        with pytest.raises(ValidationError, match="USD pool"):
            make_account(venue_id=venue, pools=(make_pool(venue=segment, asset=asset),))


def test_new_optional_fields_preserve_legacy_risk_input_bytes() -> None:
    inputs = make_inputs()
    encoded = inputs.model_dump_json()
    assert "settlement" not in inputs.model_dump()
    assert "basis" not in inputs.model_dump()
    assert '"unified_wallet"' not in encoded
    assert '"pnl_usd_symbols"' not in encoded
    assert type(inputs).model_validate_json(encoded).model_dump_json() == encoded
    # Pristine bb5d6a6f7 input fixture, measured before recovery; evidence legacy-inputs-pin.log.
    assert (
        content_hash(inputs) == "9750aeb4b32c8fde936d09e8ebbddc1b2257afe0c9c1cc9116619b3af1cc5753"
    )


@pytest.mark.parametrize("side", [LONG, SHORT])
def test_liquidation_is_the_exact_notional_tier_line_with_the_closing_fee(
    side: PositionDirection,
) -> None:
    table = BracketTable(
        symbol=KEY.symbol,
        venue=KR,
        source=BracketSource.VENUE_PUBLIC_READ,
        basis=BracketBasis.NOTIONAL,
        as_of_utc_ns=1,
        tiers=(
            BracketTier(
                floor=D(0),
                cap=D(1_000_000),
                maint_margin_ratio=D("0.005"),
                cum=D(0),
                max_leverage=50,
            ),
        ),
    )
    kwargs: dict[str, Any] = {
        "model": MarginModel.KRAKEN_PF,
        "side": side,
        "quantity": D("0.0006"),
        "entry_price": D("81871.5"),
        "wallet": D("9.8246"),
        "contract_size": None,
        "contract_value": None,
        "tick": D(1),
        "cross": None,
        "venue_terms": VenueMarginTerms(taker_fee_rate=D("0.0005"), extra_margin=D(0)),
    }
    estimate = liquidation_price(table, **kwargs)
    q, entry, collateral = Fraction(6, 10_000), Fraction("81871.5"), Fraction("9.8246")
    sign = 1 if side is LONG else -1
    exact = (q * entry - sign * collateral) / (q * (1 - sign * Fraction("0.0055")))
    assert estimate.status is LiquidationStatus.PRICE
    assert estimate.price is not None
    actual = Fraction(estimate.price)
    assert exact <= actual < exact + 1 if side is LONG else exact - 1 < actual <= exact
    assert (
        liquidation_price(
            table.model_copy(update={"basis": BracketBasis.QUANTITY}), **kwargs
        ).status
        is LiquidationStatus.CALC_FAILURE
    )


@pytest.mark.parametrize(
    ("side", "current", "prediction", "adverse"),
    [
        (LONG, "0.0001", "-0.0001", "0.0001"),
        (LONG, "-0.0001", "0.0001", "0.0001"),
        (SHORT, "0.0001", "-0.0001", "0.0001"),
        (LONG, "0.0000132", "0.0000208", "0.0000208"),
        (SHORT, "0.00000000013", "-0.0000324", "0.0000324"),
    ],
)
def test_hourly_loss_uses_the_larger_adverse_relative_prediction_for_twenty_four_hours(
    side: PositionDirection,
    current: str,
    prediction: str,
    adverse: str,
) -> None:
    terms = hourly_cost_terms(
        side=side,
        funding=funding(current, prediction),
        caps=CAPS,
        entry_fee_rate=D(0),
        exit_fee_rate=D(0),
        slippage_k=D(0),
        horizon_h=24,
    )
    stop = D(99) if side is LONG else D(101)
    result = loss_per_unit(
        side=side,
        entry_price=D(100),
        stop_price=stop,
        stop_slippage=D(0),
        costs=terms,
        contract_size=None,
    )
    assert Fraction(result) == 1 + 100 * 24 * Fraction(adverse)
    assert (
        terms.funding_intervals
        == funding_intervals_of(MarginModel.KRAKEN_PF, discrete=3, hourly_horizon_h=24)
        == 24
    )
    assert funding_intervals_of(MarginModel.BINANCE_USDM, discrete=3, hourly_horizon_h=24) == 3


def test_relative_xbt_reserve_ignores_absolute_funding_and_caps_are_per_instrument() -> None:
    observed = funding("0.00001", "0.0000191")
    assert hourly_funding_reserve(
        side=LONG, funding=observed, caps=CAPS, mark_notional=D(49), hours=24
    ) == D("0.02246160")
    for cap in ("0.005", "0.02"):
        caps = FundingCaps(max_rate=D(cap), min_rate=D("-0.0003"))
        assert adverse_hourly_rate(LONG, funding("0.03", None), caps) == D(cap)
        assert adverse_hourly_rate(SHORT, funding("-0.03", None), caps) == D("0.0003")


def test_continuous_funding_prorates_partial_hours_without_a_payment_timestamp() -> None:
    args: dict[str, Any] = {
        "model": MarginModel.KRAKEN_PF,
        "side": LONG,
        "quantity": D(2),
        "mark_price": D(100),
        "rate": D("0.0001"),
        "contract_size": None,
        "contract_value": None,
        "caps": CAPS,
    }
    assert funding_estimate(intervals=D("0.25"), **args) == D("0.00500000")
    assert funding_estimate(intervals=24, **args) == D("0.48000000")
    args.update(model=MarginModel.BINANCE_USDM, caps=None)
    with pytest.raises(ValueError, match="integer"):
        funding_estimate(intervals=D("0.25"), **args)


def test_adverse_rates_and_open_interest_caps_ignore_the_global_decimal_context() -> None:
    observed = funding("-0.000123456789", None)
    detailed_caps = FundingCaps(max_rate=D("0.00123456789"), min_rate=None)
    caps = PositionCaps(
        max_position_size=None,
        max_open_interest_usd=None,
        max_open_interest_share=D("0.123456789"),
        open_interest=D("987.654321"),
    )
    with localcontext() as context:
        context.prec = 2
        context.traps[Inexact] = True
        assert adverse_hourly_rate(SHORT, observed, CAPS) == D("0.000123456789")
        assert adverse_hourly_rate(SHORT, funding("-0.01", None), detailed_caps) == D(
            "0.00123456789"
        )
        quantity, code = venue_position_cap(
            side=LONG, quantity=D(999), held=D(0), price=D(1), caps=caps, step=D("0.000001")
        )
    exact = Fraction("0.123456789") * Fraction("987.654321")
    assert Fraction(quantity) <= exact < Fraction(quantity) + Fraction(1, 1_000_000)
    assert code is RiskCode.VENUE_POSITION_CAP


@pytest.mark.parametrize(("side", "held"), [(LONG, "2"), (SHORT, "-2")])
@pytest.mark.parametrize(
    ("position", "oi_usd", "share", "expected"),
    [("10", None, None, "8"), (None, "1050", None, "5"), (None, None, "0.05", "3")],
)
def test_each_venue_position_cap_clips_the_requested_quantity(
    side: PositionDirection,
    held: str,
    position: str | None,
    oi_usd: str | None,
    share: str | None,
    expected: str,
) -> None:
    caps = PositionCaps(
        max_position_size=None if position is None else D(position),
        max_open_interest_usd=None if oi_usd is None else D(oi_usd),
        max_open_interest_share=None if share is None else D(share),
        open_interest=D(100),
    )
    result, code = venue_position_cap(
        side=side, quantity=D(20), held=D(held), price=D(10), caps=caps, step=D(1)
    )
    assert result == D(expected)
    assert code is RiskCode.VENUE_POSITION_CAP
