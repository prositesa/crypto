"""Golden numbers of the money and margin arithmetic (Phase 4 plan, task R4).

Each case names its source in its id: ``DOC`` a Binance FAQ example (its page id), ``LIVE`` a
number measured on captured public data, ``DERIVED`` algebra of the Phase 4 design checked with
``fractions.Fraction``, ``WORKED`` a worked example of the binance-risk investigation of
2026-10-15 (its assumed maintenance rates are illustrative). G1 to G14 are the test plan's goldens;
G6's add-at-45,000 value (35,857.67) is left out on purpose: its inputs are not stated and the plain
reading gives 35,668.99, so it is not a golden.

Every liquidation case is checked three ways: the engine's answer is the expected one; the plan's
formula, evaluated in Fractions on the tier the answer names, puts the margin balance exactly on
the maintenance margin (plug-back residual 0, with both sides written from their definitions); and
the engine's price is that exact price moved to the tick toward the entry (the safe side), so a
document that rounds half-up may differ by one tick. A hostile global decimal context (5 digits,
ROUND_UP) changes no result, and every function refuses an input it cannot price.

The tick, step and contract sizes of the captured BTCUSDT, BTCUSD_PERP and ETHUSD_PERP rows of
2026-10-15 come from the parsed fixtures of ``tests/unit/adapters/binance/data``.

The multi-venue rows (P4 AMENDMENT 5): every function that takes a ``MarginModel`` is run on its
Binance rows above and on the BYBIT_LINEAR and OKX_SWAP rows of the multi-venue plan 4.4, whose
cases carry ``ESTIMATE`` in their ids (the venue's own price is compared in Phase 5). Each venue
case is checked against the venue's formula as the plan writes it (``money_support``), with its
own plug-back (Bybit: margin, fee-adjusted extra margin and uPnL meet the maintenance margin; OKX:
margin and uPnL meet the maintenance margin plus the closing fee). The tiers and contract values
are LIVE captures of 2026-10-16 (Bybit risk limits, OKX position tiers and instruments), the
funding intervals LIVE too (OKX funding-rate, Bybit instruments).
"""

from collections.abc import Callable
from decimal import ROUND_HALF_UP, ROUND_UP, Context, Decimal, localcontext
from fractions import Fraction
from typing import Any, Final

import pytest

from tests.conftest import PROJECT_ROOT
from tests.unit.risk.money_support import (
    BYBIT_BTC_TABLE,
    FAQ_BTC_TABLE,
    FAQ_ETH_TABLE,
    OKX_BTC_TABLE,
    SYNTHETIC_CRYPTO_TABLE,
    WORKED_L4_TABLE,
    balance_at,
    bracket_size,
    bybit_plan_root,
    ceil_to,
    maintenance_at,
    make_table,
    okx_plan_root,
    one_tier,
    oracle_tier_of,
    oracle_tiers,
    plan_root,
    toward_entry,
)
from trader.adapters.binance.parse_instrument_risk import parse_instrument_risk
from trader.adapters.binance.parsing import decode_json
from trader_domain.contract_family import ContractFamily, ContractVenue
from trader_domain.exchange_models import PositionDirection
from trader_domain.risk_inputs import (
    BracketBasis,
    BracketTable,
    InstrumentRiskSpec,
    synthetic_paper_table,
)
from trader_domain.risk_intent import OrderKind
from trader_domain.risk_money import (
    MAX_TIER_ITERATIONS,
    MONEY_QUANTUM,
    PLACEHOLDER_ROWS,
    VENUE_ROWS,
    CostTerms,
    CrossPool,
    LiquidationEstimate,
    LiquidationStatus,
    TickRounding,
    assumed_price,
    bracket_for,
    coin_value,
    combined_entry,
    contract_linear_notional,
    cost_to_open,
    cum_continuity_report,
    fee_estimate,
    floor_to_step,
    funding_estimate,
    funding_times_within,
    initial_margin,
    inverse_notional_usd,
    inverse_pnl,
    linear_notional,
    linear_pnl,
    liquidation_price,
    loss_per_unit,
    maintenance_margin,
    price_on_tick,
    stop_toward_entry,
)
from trader_domain.venue_liquidation import VenueMarginTerms
from trader_domain.venues import InstrumentKey, MarginModel

LONG: Final = PositionDirection.LONG
SHORT: Final = PositionDirection.SHORT
SIDE_SIGN: Final = {LONG: 1, SHORT: -1}
CENT: Final = Decimal("0.01")
DATA_DIR: Final = PROJECT_ROOT / "tests" / "unit" / "adapters" / "binance" / "data"
CAPTURED_AT_UTC_NS: Final = 1_792_040_598 * 1_000_000_000
"""2026-10-15 05:03:18 UTC, when the fapi answer was fetched."""
COIN_M_ONE_TIER: Final = one_tier("0.004", basis=BracketBasis.QUANTITY)
"""COIN-M, MMR 0.4% and cum 0 on a coin-quantity basis (the documents' example rate)."""
TAKER: Final = Decimal("0.0005")
"""The FAQ's example taker rate (``paper.fee.taker_rate``), hypothetical for the user's tier."""
USDM: Final = MarginModel.BINANCE_USDM
COINM: Final = MarginModel.BINANCE_COINM
BYBIT: Final = MarginModel.BYBIT_LINEAR
OKX: Final = MarginModel.OKX_SWAP
BYBIT_TAKER: Final = Decimal("0.00055")
"""Bybit's entry-tier taker rate (multi-venue plan 4.5: 5.5 bps), an example input of the row."""
OKX_TAKER: Final = Decimal("0.0005")
"""OKX's entry-tier taker rate (multi-venue plan 4.5: 5.0 bps), an example input of the row."""
OKX_BTC_CONTRACT: Final = Decimal("0.01")
"""BTC-USDT-SWAP ``ctVal`` 0.01 BTC, ``ctMult`` 1, tick 0.1 (LIVE instruments, 2026-10-16)."""
OKX_ETH_CONTRACT: Final = Decimal("0.1")
"""ETH-USDT-SWAP ``ctVal`` 0.1 ETH, ``ctMult`` 1, tick 0.01 (LIVE instruments, 2026-10-16)."""


def binance_model(contract_size: object) -> MarginModel:
    """The Binance row of a contract: USD-M without a contract size, COIN-M with one."""
    return USDM if contract_size is None else COINM


def captured_spec(symbol: str) -> InstrumentRiskSpec:
    """The parsed spec of a captured row of 2026-10-15 (either host)."""
    venue, name = (
        (ContractVenue.COIN_M, "exchange_info_risk_dapi.json")
        if symbol.endswith(("_PERP", "USD_261225"))
        else (ContractVenue.USD_M, "exchange_info_risk_fapi.json")
    )
    parsed = parse_instrument_risk(venue, decode_json((DATA_DIR / name).read_bytes()), 0)
    found = parsed.value.spec(symbol)
    assert found is not None
    return found


def costs(
    *,
    entry_fee: str = "0",
    exit_fee: str = "0",
    funding: str = "0",
    intervals: int = 0,
    slippage_k: str = "2.0",
) -> CostTerms:
    """Cost terms of an example (no fee, no funding unless named)."""
    return CostTerms(
        entry_fee_rate=Decimal(entry_fee),
        exit_fee_rate=Decimal(exit_fee),
        funding_rate=Decimal(funding),
        funding_intervals=intervals,
        slippage_k=Decimal(slippage_k),
    )


# --- rounding to the exchange grids ----------------------------------------------------------


def test_the_captured_btcusdt_tick_and_step_are_the_grids_of_the_examples() -> None:
    spec = captured_spec("BTCUSDT")
    assert (spec.tick, spec.step) == (Decimal("0.10"), Decimal("0.001"))


@pytest.mark.parametrize(
    ("value", "step", "expected"),
    [
        # G15 (DERIVED, plan test list): q_risk 0.037777... BTC is 0.037 on the BTCUSDT step
        ("0.0377766", "0.001", "0.037"),
        ("0.0379999", "0.001", "0.037"),
        ("0.037", "0.001", "0.037"),
        ("0.0009999", "0.001", "0"),
        ("0", "0.001", "0"),
        ("12.5", "0.5", "12.5"),
        ("12.99", "0.5", "12.5"),
        ("123456.789", "1000", "123000"),
        ("0.00000001999", "0.00000001", "0.00000001"),
        ("7.9", "1", "7"),
    ],
)
def test_a_quantity_is_rounded_down_to_its_step_never_up(
    value: str, step: str, expected: str
) -> None:
    result = floor_to_step(Decimal(value), Decimal(step))
    assert result == Decimal(expected)
    assert result <= Decimal(value)
    assert Fraction(result) / Fraction(Decimal(step)) == int(Fraction(result) / Fraction(step))


@pytest.mark.parametrize(
    ("price", "rounding", "expected"),
    [
        ("81518.65", TickRounding.UP, "81518.7"),
        ("81518.65", TickRounding.DOWN, "81518.6"),
        ("81518.60", TickRounding.UP, "81518.6"),
        ("81518.60", TickRounding.DOWN, "81518.6"),
        ("0.05", TickRounding.DOWN, "0"),
        ("0.05", TickRounding.UP, "0.1"),
    ],
)
def test_a_price_moves_to_the_tick_in_the_named_direction(
    price: str, rounding: TickRounding, expected: str
) -> None:
    assert price_on_tick(Decimal(price), captured_spec("BTCUSDT").tick, rounding) == Decimal(
        expected
    )


@pytest.mark.parametrize(
    ("side", "stop", "expected"),
    [
        (LONG, "81518.61", "81518.7"),
        (LONG, "81518.60", "81518.6"),
        (SHORT, "83999.99", "83999.9"),
        (SHORT, "84000.00", "84000.0"),
    ],
)
def test_a_stop_is_rounded_toward_the_entry(
    side: PositionDirection, stop: str, expected: str
) -> None:
    tick = captured_spec("BTCUSDT").tick
    assert stop_toward_entry(Decimal(stop), side=side, tick=tick) == Decimal(expected)


# --- notional, coin value and PnL --------------------------------------------------------------


def test_g8_doc_faq_3a55a237_usd_m_pnl_and_initial_margin() -> None:
    one = Decimal(1)
    assert linear_pnl(LONG, one, Decimal(50_000), Decimal(55_000)) == Decimal(5_000)
    assert linear_pnl(SHORT, one, Decimal(50_000), Decimal(45_000)) == Decimal(5_000)
    assert linear_pnl(LONG, one, Decimal(50_000), Decimal(45_000)) == Decimal(-5_000)
    # IMR = 1 / leverage: 1,000 USDT of notional at 20x holds 50 USDT
    assert linear_notional(Decimal(50_000), Decimal("0.02")) == Decimal(1_000)
    assert initial_margin(
        quantity=Decimal("0.02"), price=Decimal(50_000), leverage=20, contract_size=None
    ) == Decimal(50)


@pytest.mark.parametrize(
    ("side", "exit_price", "exact", "expected"),
    [
        # G9 (DOC FAQ 3a55a237): long 100 x 100 USD, 50,000 -> 55,000 is 1/55 BTC, cut 0.01818181
        (LONG, "55000", Fraction(1, 55), "0.01818181"),
        # G10 (DOC FAQ 3a55a237): short 100 x 100 USD, 50,000 -> 45,500 is 9/455 BTC
        (SHORT, "45500", Fraction(9, 455), "0.01978021"),
        # the same moves against the position: a loss is rounded AWAY from zero
        (SHORT, "55000", -Fraction(1, 55), "-0.01818182"),
        (LONG, "45500", -Fraction(9, 455), "-0.01978022"),
    ],
)
def test_g9_g10_doc_faq_3a55a237_coin_m_pnl_cut_toward_the_account(
    side: PositionDirection, exit_price: str, exact: Fraction, expected: str
) -> None:
    result = inverse_pnl(side, Decimal(100), Decimal(100), Decimal(50_000), Decimal(exit_price))
    assert result == Decimal(expected)
    assert Fraction(result) <= exact < Fraction(result) + Fraction(MONEY_QUANTUM)


def test_g11_live_2026_10_10_coin_value_is_cut_not_rounded() -> None:
    cs = captured_spec("BTCUSD_PERP").contract_size
    assert cs is not None
    assert cs == Decimal(100)
    # exact 0.3107076881...: the exchange's baseQty was 0.31070768
    assert coin_value(Decimal(257), cs, Decimal("82714.4")) == Decimal("0.31070768")


def test_the_usd_value_of_contracts_is_their_contract_size_whatever_the_price() -> None:
    btc = captured_spec("BTCUSD_PERP").contract_size
    eth = captured_spec("ETHUSD_PERP").contract_size
    assert (btc, eth) == (Decimal(100), Decimal(10))
    assert btc is not None
    assert eth is not None
    assert inverse_notional_usd(Decimal(7), btc) == Decimal(700)
    assert inverse_notional_usd(Decimal(7), eth) == Decimal(70)


def test_doc_coin_m_fee_faq_example_in_the_coin() -> None:
    # 10 x 100 / 10104 = 0.09897070 BTC (cut); 0.05% of it is 0.000049485 BTC (DOC fee FAQ)
    cs = captured_spec("BTCUSD_PERP").contract_size
    assert cs is not None
    assert coin_value(Decimal(10), cs, Decimal(10_104)) == Decimal("0.09897070")
    fee = fee_estimate(quantity=Decimal(10), price=Decimal(10_104), rate=TAKER, contract_size=cs)
    assert fee == Decimal("0.00004949")
    assert Fraction(fee) >= Fraction(1000, 10_104) * Fraction(TAKER)


# --- brackets and maintenance margin -------------------------------------------------------------


@pytest.mark.parametrize(
    ("table", "quantity", "price", "expected"),
    [
        # G1 (DOC FAQ b3c689c1): 10 BTCUSDT x 26,000 = 260,000 at 1%, cum 1,300 -> 1,300.00
        (FAQ_BTC_TABLE, "10", "26000", "1300"),
        # G2 (DOC): 1335.18 x 3683.979 = 4,918,775.08122 at 10% - 135,365
        (FAQ_ETH_TABLE, "3683.979", "1335.18", "356512.508122"),
        # G3 (DOC): 31,967.27 x 109.488 = 3,500,032.45776 at 2.5% - 16,300
        (FAQ_BTC_TABLE, "109.488", "31967.27", "71200.811444"),
    ],
    ids=["G1-DOC-FAQ-b3c689c1", "G2-DOC-FAQ-b3c689c1-ETH", "G3-DOC-FAQ-b3c689c1-BTC"],
)
def test_usd_m_maintenance_margin_goldens(
    table: BracketTable, quantity: str, price: str, expected: str
) -> None:
    margin = maintenance_margin(
        table, quantity=Decimal(quantity), price=Decimal(price), contract_size=None
    )
    assert margin == Decimal(expected)


def test_g12_doc_faq_ceccfcfb_coin_m_maintenance_margin_in_the_coin() -> None:
    # 100 contracts x 100 / 25,000 = 0.4 BTC of notional, 0.4%, cum 0 -> 0.0016 BTC
    margin = maintenance_margin(
        COIN_M_ONE_TIER, quantity=Decimal(100), price=Decimal(25_000), contract_size=Decimal(100)
    )
    assert margin == Decimal("0.0016")


def test_g7_derived_the_faq_tiers_continue_their_cum_across_each_floor() -> None:
    assert Decimal(50) == Decimal(50_000) * (Decimal("0.005") - Decimal("0.004"))
    assert Decimal(1_300) == 50 + Decimal(250_000) * (Decimal("0.01") - Decimal("0.005"))
    for table in (FAQ_BTC_TABLE, FAQ_ETH_TABLE, WORKED_L4_TABLE, SYNTHETIC_CRYPTO_TABLE):
        report = cum_continuity_report(table)
        assert report.continuous, report
        assert (report.symbol, report.venue, report.source) == (
            table.symbol,
            table.venue,
            table.source,
        )


@pytest.mark.parametrize("family", [f for f in ContractFamily if f.is_known])
def test_the_synthetic_paper_brackets_continue_their_cum(family: ContractFamily) -> None:
    segment = (
        ContractVenue.COIN_M
        if family in {ContractFamily.COIN_M_PERPETUAL, ContractFamily.COIN_M_DELIVERY}
        else ContractVenue.USD_M
    )
    table = synthetic_paper_table(InstrumentKey(segment, "XUSDT"), family)
    assert table is not None
    assert cum_continuity_report(table).continuous


def test_a_cum_that_jumps_at_a_floor_is_reported_with_the_value_it_should_have() -> None:
    broken = make_table(
        [
            ("0", "50000", "0.004", "0", 125),
            ("50000", "250000", "0.005", "50", 100),
            ("250000", "1000000", "0.01", "1301", 50),
        ]
    )
    report = cum_continuity_report(broken)
    assert not report.continuous
    assert [(gap.tier_index, gap.floor, gap.expected_cum, gap.cum) for gap in report.gaps] == [
        (2, Decimal(250_000), Decimal(1_300), Decimal(1_301))
    ]
    first = make_table([("0", "50000", "0.004", "7", 125)])
    assert [(gap.tier_index, gap.expected_cum) for gap in cum_continuity_report(first).gaps] == [
        (0, Decimal(0))
    ]


@pytest.mark.parametrize(
    ("size", "expected_floor"),
    [
        ("0", "0"),
        ("49999.99", "0"),
        ("50000", "50000"),
        ("50000.01", "50000"),
        ("249999.99", "50000"),
        ("250000", "250000"),
        ("19999999.99", "10000000"),
    ],
)
def test_the_tier_holds_its_floor_and_not_its_cap(size: str, expected_floor: str) -> None:
    tier = bracket_for(FAQ_BTC_TABLE, Decimal(size))
    assert tier is not None
    assert tier.floor == Decimal(expected_floor)


def test_no_tier_holds_a_size_at_or_above_the_last_cap() -> None:
    assert bracket_for(FAQ_BTC_TABLE, Decimal(20_000_000)) is None
    assert bracket_for(FAQ_BTC_TABLE, Decimal(10**12)) is None
    assert (
        maintenance_margin(
            FAQ_BTC_TABLE, quantity=Decimal(400), price=Decimal(50_000), contract_size=None
        )
        is None
    )


def test_the_maintenance_margin_does_not_jump_at_the_first_floor() -> None:
    # G7 at 50,000: the lower tier gives 50,000 x 0.4% = 200, the upper 50,000 x 0.5% - 50 = 200
    at_floor = maintenance_margin(
        FAQ_BTC_TABLE, quantity=Decimal(1), price=Decimal(50_000), contract_size=None
    )
    below = maintenance_margin(
        FAQ_BTC_TABLE, quantity=Decimal(1), price=Decimal("49999.99"), contract_size=None
    )
    assert at_floor == Decimal(200)
    assert below == Decimal("199.99996")


def test_a_cum_of_unknown_unit_is_never_used() -> None:
    # COIN-M on a USD (notional) basis: the synthetic table's cum is 0, which is usable; a non-zero
    # cum on that basis has no known unit, so there is no maintenance margin and no estimate.
    usd_basis = make_table([("0", "50000", "0.01", "5", 20)], basis=BracketBasis.NOTIONAL)
    assert (
        maintenance_margin(
            usd_basis, quantity=Decimal(10), price=Decimal(50_000), contract_size=Decimal(100)
        )
        is None
    )
    estimate = liquidation_price(
        usd_basis,
        model=COINM,
        side=LONG,
        quantity=Decimal(10),
        entry_price=Decimal(50_000),
        wallet=Decimal("0.002"),
        contract_size=Decimal(100),
        contract_value=None,
        tick=CENT,
        cross=None,
        venue_terms=None,
    )
    assert estimate.status is LiquidationStatus.CALC_FAILURE
    synthetic = synthetic_paper_table(
        InstrumentKey(ContractVenue.COIN_M, "BTCUSD_PERP"), ContractFamily.COIN_M_PERPETUAL
    )
    assert synthetic is not None
    coin_margin = maintenance_margin(
        synthetic, quantity=Decimal(10), price=Decimal(50_000), contract_size=Decimal(100)
    )
    assert coin_margin == Decimal("0.0002")


# --- the liquidation estimate --------------------------------------------------------------------

type Case = tuple[
    BracketTable,  # table
    PositionDirection,  # side
    str,  # quantity
    str,  # entry price
    str,  # wallet WB
    str | None,  # contract size
    CrossPool | None,  # the rest of a cross pool
    LiquidationStatus,  # expected status
    str | None,  # expected price (on the tick, toward the entry)
    int,  # expected tier index
    str | None,  # the documented value
]


def _pool(maintenance: str, upnl: str) -> CrossPool:
    return CrossPool(other_maintenance=Decimal(maintenance), other_upnl=Decimal(upnl))


LIQUIDATION_CASES: Final[dict[str, Case]] = {
    # G4 (DOC FAQ b3c689c1; LIVE recomputed): ETH long in a cross pool; the entry lies in tier 7,
    # the liquidation in tier 6, so the estimate iterates
    "G4-DOC-FAQ-b3c689c1-ETH-cross": (
        FAQ_ETH_TABLE, LONG, "3683.979", "1456.84", "1535443.01", None,
        _pool("71200.81144", "-56354.57"),
        LiquidationStatus.PRICE, "1153.26", 5, "1153.26",
    ),
    # G5 (DOC; LIVE recomputed): BTC long of the same account
    "G5-DOC-FAQ-b3c689c1-BTC-cross": (
        FAQ_BTC_TABLE, LONG, "109.488", "32481.98", "1535443.01", None,
        _pool("356512.508", "-448192.89"),
        LiquidationStatus.PRICE, "26316.90", 3, "26316.89",
    ),
    # G6 (DOC FAQ 25edcd7f; MMR 0.4% and cum 0 DERIVED): WB 500, long 0.02 BTC at 50,000
    "G6-DOC-FAQ-25edcd7f": (
        FAQ_BTC_TABLE, LONG, "0.02", "50000", "500", None, None,
        LiquidationStatus.PRICE, "25100.41", 0, "25100.40",
    ),
    # G13 (DERIVED, UNVERIFIED until Phase 5): 100 BTCUSD contracts at 50,000, MMR 0.4%, cum 0
    "G13-DERIVED-coin-m-1x-long": (
        COIN_M_ONE_TIER, LONG, "100", "50000", "0.2", "100", None,
        LiquidationStatus.PRICE, "25100.00", 0, "25100",
    ),
    "G13-DERIVED-coin-m-1x-short-no-price": (
        COIN_M_ONE_TIER, SHORT, "100", "50000", "0.2", "100", None,
        LiquidationStatus.NONE, None, 0, None,
    ),
    "G13-DERIVED-coin-m-2x-long": (
        COIN_M_ONE_TIER, LONG, "100", "50000", "0.1", "100", None,
        LiquidationStatus.PRICE, "33466.67", 0, "33466.67",
    ),
    "G13-DERIVED-coin-m-2x-short": (
        COIN_M_ONE_TIER, SHORT, "100", "50000", "0.1", "100", None,
        LiquidationStatus.PRICE, "99600.00", 0, "99600",
    ),
    "G13-DERIVED-coin-m-10x-long": (
        COIN_M_ONE_TIER, LONG, "100", "50000", "0.02", "100", None,
        LiquidationStatus.PRICE, "45636.37", 0, "45636.36",
    ),
    "G13-DERIVED-coin-m-10x-short": (
        COIN_M_ONE_TIER, SHORT, "100", "50000", "0.02", "100", None,
        LiquidationStatus.PRICE, "55333.33", 0, "55333.33",
    ),
    "G13-DERIVED-coin-m-20x-long": (
        COIN_M_ONE_TIER, LONG, "100", "50000", "0.01", "100", None,
        LiquidationStatus.PRICE, "47809.53", 0, "47809.52",
    ),
    "G13-DERIVED-coin-m-20x-short": (
        COIN_M_ONE_TIER, SHORT, "100", "50000", "0.01", "100", None,
        LiquidationStatus.PRICE, "52421.05", 0, "52421.05",
    ),
    # G14 (DERIVED): the linear isolated twins, 0.2 BTC at 50,000, MMR 0.4%
    "G14-DERIVED-linear-10x-long": (
        FAQ_BTC_TABLE, LONG, "0.2", "50000", "1000", None, None,
        LiquidationStatus.PRICE, "45180.73", 0, "45180.72",
    ),
    "G14-DERIVED-linear-10x-short": (
        FAQ_BTC_TABLE, SHORT, "0.2", "50000", "1000", None, None,
        LiquidationStatus.PRICE, "54780.87", 0, "54780.88",
    ),
    "G14-DERIVED-linear-20x-long": (
        FAQ_BTC_TABLE, LONG, "0.2", "50000", "500", None, None,
        LiquidationStatus.PRICE, "47690.77", 0, "47690.76",
    ),
    "G14-DERIVED-linear-20x-short": (
        FAQ_BTC_TABLE, SHORT, "0.2", "50000", "500", None, None,
        LiquidationStatus.PRICE, "52290.83", 0, "52290.84",
    ),
    # binance-risk worked examples (WORKED; MMR assumed, residual 0)
    "L1-WORKED-btcusdt-long-10x": (
        one_tier("0.004"), LONG, "0.010", "100000", "100", None, None,
        LiquidationStatus.PRICE, "90361.45", 0, "90361.45",
    ),
    "L2-WORKED-ethusdt-short-5x": (
        one_tier("0.005"), SHORT, "1.000", "4000", "800", None, None,
        LiquidationStatus.PRICE, "4776.11", 0, "4776.12",
    ),
    "L3-WORKED-xauusdt-long-3x": (
        one_tier("0.010"), LONG, "2.000", "4150", "2766.66666667", None, None,
        LiquidationStatus.PRICE, "2794.62", 0, "2794.61",
    ),
    "L4-WORKED-btcusdt-long-8-btc-tier-3": (
        WORKED_L4_TABLE, LONG, "8", "100000", "80000", None, None,
        LiquidationStatus.PRICE, "90469.31", 2, "90469.30",
    ),
    "C1-WORKED-btcusd-perp-long-10x": (
        COIN_M_ONE_TIER, LONG, "10", "100000", "0.001", "100", None,
        LiquidationStatus.PRICE, "91272.73", 0, "91272.73",
    ),
    "C2-WORKED-btcusd-perp-short-10x": (
        COIN_M_ONE_TIER, SHORT, "10", "100000", "0.001", "100", None,
        LiquidationStatus.PRICE, "110666.66", 0, "110666.67",
    ),
    "C3-WORKED-btcusd-perp-short-2x": (
        COIN_M_ONE_TIER, SHORT, "10", "100000", "0.005", "100", None,
        LiquidationStatus.PRICE, "199200.00", 0, "199200",
    ),
    "C4-WORKED-ethusd-perp-long-5x": (
        one_tier("0.005", basis=BracketBasis.QUANTITY), LONG, "50", "4000", "0.025", "10", None,
        LiquidationStatus.PRICE, "3350.00", 0, "3350",
    ),
    "C5-WORKED-btcusd-perp-short-1x-no-price": (
        COIN_M_ONE_TIER, SHORT, "10", "100000", "0.01", "100", None,
        LiquidationStatus.NONE, None, 0, None,
    ),
    # the own USD-M cross example: wallet 10,000 USDT, long 0.1 BTC at 100,000 (mark 98,000) and
    # short 2 ETH at 4,000 (mark 4,100); each leg's rest is the other leg's MM and uPnL at its mark
    "X1-WORKED-usd-m-cross-btc-long": (
        one_tier("0.004"), LONG, "0.10", "100000", "10000", None, _pool("32.8", "-200"),
        LiquidationStatus.PRICE, "2337.35", 0, "2337.35",
    ),
    "X1-WORKED-usd-m-cross-eth-short": (
        one_tier("0.004"), SHORT, "2", "4000", "10000", None, _pool("39.2", "-200"),
        LiquidationStatus.PRICE, "8845.01", 0, "8845.02",
    ),
    # the COIN-M cross example: wallet 0.05 BTC, long 30 BTCUSD_PERP at 100,000 (mark 97,000) and
    # short 10 quarterly at 102,000 (mark 97,800); the rests are the engine's own rounded MM and
    # uPnL of the other leg (0.00004090 / 0.00042102 and 0.00012372 / -0.00092784)
    "X2-WORKED-coin-m-cross-perp-long": (
        COIN_M_ONE_TIER, LONG, "30", "100000", "0.05", "100", _pool("0.00004090", "0.00042102"),
        LiquidationStatus.PRICE, "37471.96", 0, "37471.95",
    ),
    "X2-WORKED-coin-m-cross-quarterly-short-never": (
        COIN_M_ONE_TIER, SHORT, "10", "102000", "0.05", "100", _pool("0.00012372", "-0.00092784"),
        LiquidationStatus.NONE, None, 0, None,
    ),
}  # fmt: skip


def _estimate(case: Case) -> LiquidationEstimate:
    table, side, quantity, entry, wallet, cs, cross = case[:7]
    return liquidation_price(
        table,
        model=binance_model(cs),
        side=side,
        quantity=Decimal(quantity),
        entry_price=Decimal(entry),
        wallet=Decimal(wallet),
        contract_size=None if cs is None else Decimal(cs),
        contract_value=None,
        tick=CENT,
        cross=cross,
        venue_terms=None,
    )


@pytest.mark.parametrize("case_id", list(LIQUIDATION_CASES))
def test_liquidation_goldens_and_worked_examples(case_id: str) -> None:
    case = LIQUIDATION_CASES[case_id]
    status, price, tier, documented = case[7:]
    estimate = _estimate(case)
    assert (estimate.status, estimate.tier_index) == (status, tier)
    assert estimate.price == (None if price is None else Decimal(price))
    if documented is not None:
        # the document rounds half-up: the engine is on the same tick or one tick nearer the entry
        assert estimate.price is not None
        assert abs(estimate.price - Decimal(documented)) <= CENT


@pytest.mark.parametrize("case_id", list(LIQUIDATION_CASES))
def test_the_plan_formula_puts_the_balance_on_the_maintenance_margin(case_id: str) -> None:
    """Plug-back residual 0 at the Fraction price, and the engine is that price on the safe tick."""
    case = LIQUIDATION_CASES[case_id]
    table, side, quantity, entry, wallet, cs, cross, status, _, tier_index, _ = case
    sign = SIDE_SIGN[side]
    size = Fraction(Decimal(quantity))
    entry_price = Fraction(Decimal(entry))
    contract_size = None if cs is None else Fraction(Decimal(cs))
    rest = (
        Fraction(0)
        if cross is None
        else Fraction(cross.other_upnl) - Fraction(cross.other_maintenance)
    )
    balance = Fraction(Decimal(wallet)) + rest
    tiers = oracle_tiers(table)
    _, _, rate, cum = tiers[tier_index]
    root = plan_root(balance, cum, sign, size, entry_price, rate, contract_size)
    estimate = _estimate(case)
    if status is LiquidationStatus.NONE:
        # no positive price: the denominator is zero or the formula's price is not above zero
        assert root is None or root <= 0
        return
    assert root is not None
    assert root > 0
    assert oracle_tier_of(tiers, bracket_size(table.basis, size, root, contract_size)) == (
        tier_index
    )
    residual = balance_at(balance, sign, size, entry_price, root, contract_size) - maintenance_at(
        rate, cum, size, root, contract_size
    )
    assert residual == 0
    assert estimate.price is not None
    assert Fraction(estimate.price) == toward_entry(root, Fraction(CENT), sign)


def test_the_unrounded_coin_m_cross_rests_give_the_documented_price() -> None:
    # the binance-risk value 37,471.95 uses the exact MM and uPnL of the short leg
    other_mm = Fraction(1_000, 97_800) * Fraction(4, 1_000)
    other_upnl = -1 * Fraction(1_000) * (Fraction(1, 102_000) - Fraction(1, 97_800))
    root = plan_root(
        Fraction(5, 100) - other_mm + other_upnl,
        Fraction(0),
        1,
        Fraction(30),
        Fraction(100_000),
        Fraction(4, 1_000),
        Fraction(100),
    )
    assert root is not None
    assert toward_entry(root, Fraction(CENT), -1) == Fraction(Decimal("37471.94"))
    assert abs(root - Fraction(Decimal("37471.95"))) < Fraction(CENT) / 2


def test_the_tier_is_the_one_at_the_liquidation_price_not_at_the_entry() -> None:
    # synthetic crypto tiers: long 2.6 BTC at 100,000 (260,000, tier 3) at 5x (WB 52,000). On the
    # entry tier (5%, cum 8,000) the price would be 80,971.66, where the notional is 210,526: tier
    # 2 (2%, cum 500), whose own price 81,436.42 lies in tier 2 again.
    estimate = liquidation_price(
        SYNTHETIC_CRYPTO_TABLE,
        model=USDM,
        side=LONG,
        quantity=Decimal("2.6"),
        entry_price=Decimal(100_000),
        wallet=Decimal(52_000),
        contract_size=None,
        contract_value=None,
        tick=captured_spec("BTCUSDT").tick,
        cross=None,
        venue_terms=None,
    )
    assert (estimate.status, estimate.tier_index, estimate.iterations) == (
        LiquidationStatus.PRICE,
        1,
        2,
    )
    assert estimate.price == Decimal("81436.5")
    on_entry_tier = plan_root(
        Fraction(52_000),
        Fraction(8_000),
        1,
        Fraction(26, 10),
        Fraction(100_000),
        Fraction(5, 100),
        None,
    )
    assert on_entry_tier is not None
    assert toward_entry(on_entry_tier, Fraction(1, 10), 1) == Fraction(Decimal("80971.7"))


def test_g4_iterates_from_the_entry_tier_to_the_liquidation_tier() -> None:
    estimate = _estimate(LIQUIDATION_CASES["G4-DOC-FAQ-b3c689c1-ETH-cross"])
    assert estimate.iterations == 2  # tier 7 at the entry, tier 6 at the price


def test_an_estimate_may_need_three_evaluations_and_settles_on_the_consistent_tier() -> None:
    # Long 10 BTC at 100,000 (1,000,000: FAQ tier 4) with WB 741,300. Tier 4's line gives
    # 24,861.5 (notional 248,615: tier 2); tier 2's line gives 25,995.0 (259,950: tier 3); tier 3's
    # line gives 26,000 exactly, where the notional 260,000 lies in tier 3 again.
    estimate = liquidation_price(
        FAQ_BTC_TABLE,
        model=USDM,
        side=LONG,
        quantity=Decimal(10),
        entry_price=Decimal(100_000),
        wallet=Decimal(741_300),
        contract_size=None,
        contract_value=None,
        tick=CENT,
        cross=None,
        venue_terms=None,
    )
    assert (estimate.status, estimate.tier_index, estimate.iterations) == (
        LiquidationStatus.PRICE,
        2,
        3,
    )
    assert estimate.price == Decimal(26_000)
    root = plan_root(
        Fraction(741_300),
        Fraction(1_300),
        1,
        Fraction(10),
        Fraction(100_000),
        Fraction(1, 100),
        None,
    )
    assert root == Fraction(26_000)


def test_the_coin_m_cross_rests_are_the_engines_own_rounded_values() -> None:
    # X2: each leg's MM is rounded UP and its uPnL DOWN to 1E-8 BTC (the safe side of the pool)
    cs = Decimal(100)
    assert maintenance_margin(
        COIN_M_ONE_TIER, quantity=Decimal(10), price=Decimal(97_800), contract_size=cs
    ) == Decimal("0.00004090")  # exact 0.0000408997955...
    assert inverse_pnl(SHORT, Decimal(10), cs, Decimal(102_000), Decimal(97_800)) == Decimal(
        "0.00042102"
    )
    assert maintenance_margin(
        COIN_M_ONE_TIER, quantity=Decimal(30), price=Decimal(97_000), contract_size=cs
    ) == Decimal("0.00012372")  # exact 0.0001237113...
    assert inverse_pnl(LONG, Decimal(30), cs, Decimal(100_000), Decimal(97_000)) == Decimal(
        "-0.00092784"
    )


def test_a_tier_that_never_liquidates_defers_to_the_lowest_tier() -> None:
    # Long 1 at 2,000 (notional 2,000 in tier 2) at 2x, WB 1,000. Tier 2 (55%, cum 1,026 by the
    # recursion) never meets the balance: 1,000 + 1,026 - 2,000 > 0. But the notional falls with
    # the price, and on tier 1 (1%, cum 0) the balance meets the margin at 1,010.10...: at 1,010
    # the balance is 10 and the maintenance margin 10.10. Reading tier 2's "never" as the answer
    # would call a liquidating position safe.
    table = make_table([("0", "1900", "0.01", "0", 20), ("1900", "1000000", "0.55", "1026", 1)])
    assert cum_continuity_report(table).continuous
    estimate = liquidation_price(
        table,
        model=USDM,
        side=LONG,
        quantity=Decimal(1),
        entry_price=Decimal(2_000),
        wallet=Decimal(1_000),
        contract_size=None,
        contract_value=None,
        tick=CENT,
        cross=None,
        venue_terms=None,
    )
    assert (estimate.status, estimate.tier_index, estimate.iterations) == (
        LiquidationStatus.PRICE,
        0,
        2,
    )
    assert estimate.price == Decimal("1010.11")
    root = plan_root(
        Fraction(1_000), Fraction(0), 1, Fraction(1), Fraction(2_000), Fraction(1, 100), None
    )
    assert root == Fraction(100_000, 99)


@pytest.mark.parametrize(
    ("side", "wallet", "cs"),
    [
        (LONG, "1000", None),  # 1x linear long: never liquidated
        (LONG, "1500", None),  # less than 1x
    ],
)
def test_a_fully_backed_linear_long_has_no_liquidation_price(
    side: PositionDirection, wallet: str, cs: str | None
) -> None:
    estimate = liquidation_price(
        FAQ_BTC_TABLE,
        model=binance_model(cs),
        side=side,
        quantity=Decimal("0.02"),
        entry_price=Decimal(50_000),
        wallet=Decimal(wallet),
        contract_size=None if cs is None else Decimal(cs),
        contract_value=None,
        tick=CENT,
        cross=None,
        venue_terms=None,
    )
    assert (estimate.status, estimate.price) == (LiquidationStatus.NONE, None)


@pytest.mark.parametrize(
    ("table", "side", "rest", "cs"),
    [
        # a linear short whose pool is under water: WB + cum + |Q| EP <= 0
        (FAQ_BTC_TABLE, SHORT, _pool("0", "-2001"), None),
        # an inverse long whose pool is under water: (WB + cum) + N CS / EP <= 0
        (COIN_M_ONE_TIER, LONG, _pool("0.0001", "-0.03"), "100"),
    ],
    ids=["linear-short", "inverse-long"],
)
def test_a_pool_under_maintenance_at_every_price_is_immediate_never_none(
    table: BracketTable, side: PositionDirection, rest: CrossPool, cs: str | None
) -> None:
    quantity, entry, wallet = (
        (Decimal("0.02"), Decimal(50_000), Decimal(1_000))
        if cs is None
        else (Decimal(10), Decimal(50_000), Decimal("0.01"))
    )
    estimate = liquidation_price(
        table,
        model=binance_model(cs),
        side=side,
        quantity=quantity,
        entry_price=entry,
        wallet=wallet,
        contract_size=None if cs is None else Decimal(cs),
        contract_value=None,
        tick=CENT,
        cross=rest,
        venue_terms=None,
    )
    assert (estimate.status, estimate.price) == (LiquidationStatus.IMMEDIATE, None)


def test_a_size_beyond_the_last_cap_is_a_calc_failure() -> None:
    at_entry = liquidation_price(
        FAQ_BTC_TABLE,
        model=USDM,
        side=LONG,
        quantity=Decimal(400),
        entry_price=Decimal(50_000),
        wallet=Decimal(2_000_000),
        contract_size=None,
        contract_value=None,
        tick=CENT,
        cross=None,
        venue_terms=None,
    )
    assert (at_entry.status, at_entry.tier_index, at_entry.iterations) == (
        LiquidationStatus.CALC_FAILURE,
        None,
        0,
    )
    # a 1x short of 990,000 lies in the last synthetic tier at its entry; its liquidation price
    # (about +94%) makes the notional grow past the last cap of 1,000,000
    at_price = liquidation_price(
        SYNTHETIC_CRYPTO_TABLE,
        model=USDM,
        side=SHORT,
        quantity=Decimal("9.9"),
        entry_price=Decimal(100_000),
        wallet=Decimal(990_000),
        contract_size=None,
        contract_value=None,
        tick=CENT,
        cross=None,
        venue_terms=None,
    )
    assert at_price.status is LiquidationStatus.CALC_FAILURE
    assert at_price.price is None


A_MUT_00_TABLE: Final = make_table(
    [
        ("0", "1000", "0.01", "0", 125),
        ("1000", "2000", "0.0201", "10.1", 62),
        ("2000", "3000", "0.0317", "33.3", 31),
        ("3000", "4000", "0.0517", "93.3", 15),
        ("4000", "5000", "0.0573", "115.7", 7),
        ("5000", "6000", "0.0573", "115.7", 3),
    ]
)
"""The continuous six-tier table of the leg B Hypothesis example (review A-mutation A-MUT-00, A-math
F7): the entry tier's root of a 1x short lies beyond the last cap, the last tier's inside it."""


def test_a_root_beyond_the_last_cap_sends_the_estimate_to_the_last_tier() -> None:
    # 1x short of 31.14 at 100 (notional 3,114, tier 3): tier 3's price ~193.0 is a notional of
    # ~6,010 beyond the last cap; the last tier's price 192.6752.. (notional 5,999.905) is the one
    # consistent root, so the trade is priced, not refused
    quantity, entry, wallet = Fraction("31.14"), Fraction(100), Fraction(3114)
    tiers = oracle_tiers(A_MUT_00_TABLE)
    entry_root = plan_root(wallet, tiers[3][3], -1, quantity, entry, tiers[3][2], None)
    assert entry_root is not None
    assert oracle_tier_of(tiers, quantity * entry_root) is None
    root = plan_root(wallet, tiers[5][3], -1, quantity, entry, tiers[5][2], None)
    assert root is not None
    assert oracle_tier_of(tiers, quantity * root) == 5
    estimate = liquidation_price(
        A_MUT_00_TABLE,
        model=USDM,
        side=SHORT,
        quantity=Decimal("31.14"),
        entry_price=Decimal(100),
        wallet=Decimal(3114),
        contract_size=None,
        contract_value=None,
        tick=Decimal("0.1"),
        cross=None,
        venue_terms=None,
    )
    assert (estimate.status, estimate.tier_index, estimate.iterations) == (
        LiquidationStatus.PRICE,
        5,
        2,
    )
    assert estimate.price == Decimal("192.6")
    assert Fraction(estimate.price) == toward_entry(root, Fraction(1, 10), -1)


def test_a_table_whose_tiers_send_the_estimate_back_and_forth_is_a_calc_failure() -> None:
    # cum jumps by 1 at 90.5: tier 2's price (89.90) lies in tier 1 and tier 1's (90.91) in tier 2
    swinging = make_table([("0", "90.5", "0.01", "0", 20), ("90.5", "1000", "0.01", "1", 20)])
    assert not cum_continuity_report(swinging).continuous
    estimate = liquidation_price(
        swinging,
        model=USDM,
        side=LONG,
        quantity=Decimal(1),
        entry_price=Decimal(100),
        wallet=Decimal(10),
        contract_size=None,
        contract_value=None,
        tick=CENT,
        cross=None,
        venue_terms=None,
    )
    assert (estimate.status, estimate.price, estimate.iterations) == (
        LiquidationStatus.CALC_FAILURE,
        None,
        MAX_TIER_ITERATIONS,
    )


def test_an_estimate_carries_a_price_exactly_when_it_found_one() -> None:
    with pytest.raises(ValueError, match="PRICE status"):
        LiquidationEstimate(
            status=LiquidationStatus.NONE, price=Decimal(1), tier_index=0, iterations=1
        )
    with pytest.raises(ValueError, match="PRICE status"):
        LiquidationEstimate(status=LiquidationStatus.PRICE, price=None, tier_index=0, iterations=1)


# --- what a trade costs ------------------------------------------------------------------------

FAQ_ORDER: Final = Decimal("9253.30")
FAQ_LAST: Final = Decimal("9258.99")
FAQ_MARK: Final = Decimal("9259.84")


def test_doc_cost_faq_example_1_short_assumes_the_highest_price_and_adds_the_open_loss() -> None:
    # assumed max(9258.99 x 1.0015, 9259.84, 9253.30) = 9272.878485; IM at 20x 463.64392425;
    # open loss 1 x |min(0, -1 x (9259.84 - 9253.30))| = 6.54; the FAQ prints 463.64 + 6.54 = 470.18
    assumed = assumed_price(
        OrderKind.LIMIT, SHORT, order_price=FAQ_ORDER, last_price=FAQ_LAST, mark_price=FAQ_MARK
    )
    assert assumed == Decimal("9272.878485")
    cost = cost_to_open(
        OrderKind.LIMIT,
        SHORT,
        model=USDM,
        quantity=Decimal(1),
        order_price=FAQ_ORDER,
        last_price=FAQ_LAST,
        mark_price=FAQ_MARK,
        leverage=20,
        contract_size=None,
    )
    assert cost == Decimal("470.18392425")
    assert cost.quantize(CENT, rounding=ROUND_HALF_UP) == Decimal("470.18")


def test_doc_cost_faq_example_1_long_uses_the_order_price_and_has_no_open_loss() -> None:
    assumed = assumed_price(
        OrderKind.LIMIT, LONG, order_price=FAQ_ORDER, last_price=FAQ_LAST, mark_price=FAQ_MARK
    )
    assert assumed == FAQ_ORDER
    cost = cost_to_open(
        OrderKind.LIMIT,
        LONG,
        model=USDM,
        quantity=Decimal(1),
        order_price=FAQ_ORDER,
        last_price=FAQ_LAST,
        mark_price=FAQ_MARK,
        leverage=20,
        contract_size=None,
    )
    assert cost == Decimal("462.665")  # the FAQ prints 462.66


@pytest.mark.parametrize(
    ("order", "mark", "expected"),
    [
        ("100", "90", "100.15"),  # last x 1.0015 is the highest
        ("100", "101", "101"),  # the mark is the highest
        ("102", "90", "102"),  # the order price is the highest
    ],
)
def test_a_limit_short_assumes_the_highest_of_three_prices(
    order: str, mark: str, expected: str
) -> None:
    result = assumed_price(
        OrderKind.LIMIT,
        SHORT,
        order_price=Decimal(order),
        last_price=Decimal(100),
        mark_price=Decimal(mark),
    )
    assert result == Decimal(expected)


@pytest.mark.parametrize("side", [LONG, SHORT])
def test_a_market_order_assumes_the_last_price_times_1_0015_on_both_sides(
    side: PositionDirection,
) -> None:
    result = assumed_price(
        OrderKind.MARKET, side, order_price=None, last_price=Decimal(100), mark_price=Decimal(99)
    )
    assert result == Decimal("100.15")


def test_a_market_long_pays_the_open_loss_above_the_mark_and_a_market_short_does_not() -> None:
    def cost(side: PositionDirection) -> Decimal:
        return cost_to_open(
            OrderKind.MARKET,
            side,
            model=USDM,
            quantity=Decimal(2),
            order_price=None,
            last_price=Decimal(100),
            mark_price=Decimal(100),
            leverage=5,
            contract_size=None,
        )

    # IM 2 x 100.15 / 5 = 40.06; a long buys 0.15 above the mark: 2 x 0.15 = 0.30
    assert cost(LONG) == Decimal("40.36")
    assert cost(SHORT) == Decimal("40.06")


def test_coin_m_cost_takes_the_smaller_price_and_the_reciprocal_open_loss() -> None:
    # 10 BTCUSD contracts, LIMIT long at 10,104 with the mark at 10,100, 10x
    cost = cost_to_open(
        OrderKind.LIMIT,
        LONG,
        model=COINM,
        quantity=Decimal(10),
        order_price=Decimal(10_104),
        last_price=Decimal(10_100),
        mark_price=Decimal(10_100),
        leverage=10,
        contract_size=Decimal(100),
    )
    margin = Fraction(1_000) / (10 * Fraction(10_100))
    open_loss = Fraction(1_000) * (Fraction(1, 10_100) - Fraction(1, 10_104))
    assert Fraction(cost) == ceil_to(margin + open_loss, Fraction(MONEY_QUANTUM))
    assert cost == Decimal("0.00994019")


def test_the_initial_margin_of_an_inverse_position_is_in_the_coin() -> None:
    # C1: 10 contracts of 100 USD at 100,000 and 10x hold 0.001 BTC
    margin = initial_margin(
        quantity=Decimal(10), price=Decimal(100_000), leverage=10, contract_size=Decimal(100)
    )
    assert margin == Decimal("0.001")
    # 3x does not divide evenly: the requirement is rounded up
    third = initial_margin(
        quantity=Decimal(2), price=Decimal(4_150), leverage=3, contract_size=None
    )
    assert third == Decimal("2766.66666667")


@pytest.mark.parametrize(
    ("side", "rate", "intervals", "expected"),
    [
        # L1 (WORKED): 0.010 BTC at 100,000, 21 payments of 0.01%: 2.10 USDT paid by the long
        (LONG, "0.0001", 21, "2.1"),
        (SHORT, "0.0001", 21, "-2.1"),
        (LONG, "-0.0001", 1, "-0.1"),
        (SHORT, "-0.0001", 1, "0.1"),
        # one payment at a 2% cap is 20 USDT: 20% of the 100 USDT margin at 10x
        (LONG, "0.02", 1, "20"),
        (LONG, "0.0001", 0, "0"),
    ],
)
def test_funding_is_paid_by_the_side_the_rate_names(
    side: PositionDirection, rate: str, intervals: int, expected: str
) -> None:
    paid = funding_estimate(
        model=USDM,
        side=side,
        quantity=Decimal("0.010"),
        mark_price=Decimal(100_000),
        rate=Decimal(rate),
        intervals=intervals,
        contract_size=None,
        contract_value=None,
    )
    assert paid == Decimal(expected)


def test_a_linear_fee_is_quantity_price_and_rate_rounded_up() -> None:
    fee = fee_estimate(
        quantity=Decimal("0.037"),
        price=Decimal("82760.12"),
        rate=Decimal("0.0002"),
        contract_size=None,
    )
    # 0.037 x 82,760.12 x 0.02% = 0.612424888, rounded up to 8 decimals
    assert fee == ceil_to(
        Fraction(Decimal("0.037")) * Fraction(Decimal("82760.12")) * Fraction(2, 10_000),
        Fraction(MONEY_QUANTUM),
    )
    assert fee == Decimal("0.61242489")
    # a rebate (a negative rate) is rounded toward zero: -0.020000000006 gives -0.02
    rebate = fee_estimate(
        quantity=Decimal(1),
        price=Decimal("100.00000003"),
        rate=Decimal("-0.0002"),
        contract_size=None,
    )
    assert rebate == Decimal("-0.02")


# --- the loss per unit ----------------------------------------------------------------------------


def test_g15_derived_the_loss_per_unit_of_the_btcusdt_example() -> None:
    # |82,760.00 - 81,518.60| + 0.05% x 82,760.00 + 0.05% x 81,518.60 = 1,241.40 + 41.38 + 40.7593
    loss = loss_per_unit(
        side=LONG,
        entry_price=Decimal("82760.00"),
        stop_price=Decimal("81518.60"),
        stop_slippage=Decimal(0),
        costs=costs(entry_fee="0.0005", exit_fee="0.0005"),
        contract_size=None,
    )
    assert loss == Decimal("1323.5393")


def test_the_stop_slippage_moves_the_exit_to_the_loss_side_k_s_times() -> None:
    # S_x = 81,518.60 - 2.0 x 0.5 = 81,517.60: 1,242.40 + 41.38 + 40.7588
    long_loss = loss_per_unit(
        side=LONG,
        entry_price=Decimal("82760.00"),
        stop_price=Decimal("81518.60"),
        stop_slippage=Decimal("0.5"),
        costs=costs(entry_fee="0.0005", exit_fee="0.0005"),
        contract_size=None,
    )
    assert long_loss == Decimal("1324.5388")
    # a short's stop lies above: S_x = 84,000 + 2.0 x 0.5 = 84,001: 1,241 + 41.38 + 42.0005
    short_loss = loss_per_unit(
        side=SHORT,
        entry_price=Decimal("82760.00"),
        stop_price=Decimal(84_000),
        stop_slippage=Decimal("0.5"),
        costs=costs(entry_fee="0.0005", exit_fee="0.0005"),
        contract_size=None,
    )
    assert short_loss == Decimal("1324.3805")


@pytest.mark.parametrize(
    ("side", "rate", "added"),
    [
        (LONG, "0.0001", "24.828"),  # a long pays a positive rate: 82,760 x 0.01% x 3
        (LONG, "-0.0001", "0"),  # a long receives a negative rate: no credit
        (SHORT, "-0.0001", "24.828"),
        (SHORT, "0.0001", "0"),
    ],
)
def test_only_adverse_funding_adds_to_the_loss(
    side: PositionDirection, rate: str, added: str
) -> None:
    stop = Decimal(80_000) if side is LONG else Decimal(85_000)

    def loss(funding: str) -> Decimal:
        return loss_per_unit(
            side=side,
            entry_price=Decimal(82_760),
            stop_price=stop,
            stop_slippage=Decimal(0),
            costs=costs(funding=funding, intervals=3),
            contract_size=None,
        )

    assert loss(rate) - loss("0") == Decimal(added)


def test_a_fee_rebate_never_lowers_the_loss() -> None:
    def loss(entry_fee: str) -> Decimal:
        return loss_per_unit(
            side=LONG,
            entry_price=Decimal(100),
            stop_price=Decimal(95),
            stop_slippage=Decimal(0),
            costs=costs(entry_fee=entry_fee, exit_fee="0.0005"),
            contract_size=None,
        )

    assert loss("-0.0001") == loss("0") == Decimal("5.0475")


def test_the_usd_loss_of_one_inverse_contract_is_cs_times_the_move_over_the_entry() -> None:
    # techniques (LIVE check): 7 x 100 USD contracts, 110,000 -> 108,000 lose 0.00011784 BTC, which
    # is 12.7273 USD at the exit; per contract 100 x 2,000 / 110,000 = 1.8181818... rounded up
    per_contract = loss_per_unit(
        side=LONG,
        entry_price=Decimal(110_000),
        stop_price=Decimal(108_000),
        stop_slippage=Decimal(0),
        costs=costs(),
        contract_size=Decimal(100),
    )
    assert per_contract == Decimal("1.81818182")
    coin_loss = -inverse_pnl(LONG, Decimal(7), Decimal(100), Decimal(110_000), Decimal(108_000))
    assert coin_loss == Decimal("0.00011785")  # 0.000117845... rounded away from zero
    exact_usd = 7 * Fraction(100) * (Fraction(1, 108_000) - Fraction(1, 110_000)) * 108_000
    assert exact_usd == 7 * Fraction(100) * 2_000 / 110_000
    assert 7 * Fraction(per_contract) >= exact_usd


def test_the_inverse_loss_per_contract_is_the_move_over_the_entry_plus_rates_on_the_face() -> None:
    terms = costs(entry_fee="0.0005", exit_fee="0.0005", funding="0.0001", intervals=3)
    inverse = loss_per_unit(
        side=SHORT,
        entry_price=Decimal(4_000),
        stop_price=Decimal(4_100),
        stop_slippage=Decimal("1.5"),
        costs=terms,
        contract_size=captured_spec("ETHUSD_PERP").contract_size,
    )
    # the short's stop 4,100 slips 2 x 1.5 to 4,103; fees and the adverse funding (a short pays a
    # negative rate only, so none here) are rates on the contract's USD face of 10
    face = Fraction(10)
    move = face * (Fraction(4_103) - 4_000) / 4_000
    assert Fraction(inverse) == ceil_to(move + face * Fraction("0.001"), Fraction(MONEY_QUANTUM))


def test_the_inverse_exit_fee_is_the_rate_on_the_contract_face() -> None:
    # review A-math F3: 100 USD contracts, long 100,000 stopped at 90,000, exit fee 0.05%: the move
    # costs 100 x 10,000 / 100,000 = 10 USD, the exit fee 100 x 0.0005 = 0.05 USD (the coin fee
    # 100 x 0.0005 / 90,000 BTC is worth 0.05 USD at the exit), 10.05 in all
    for side, stop in ((LONG, Decimal(90_000)), (SHORT, Decimal(110_000))):
        loss = loss_per_unit(
            side=side,
            entry_price=Decimal(100_000),
            stop_price=stop,
            stop_slippage=Decimal(0),
            costs=costs(exit_fee="0.0005"),
            contract_size=Decimal(100),
        )
        assert loss == Decimal("10.05")


# --- the combined entry ------------------------------------------------------------------------


def test_a_linear_combined_entry_is_the_quantity_weighted_arithmetic_mean() -> None:
    legs = [(Decimal(1), Decimal(50_000)), (Decimal(3), Decimal(45_000))]
    assert combined_entry(legs, side=LONG, contract_size=None) == Decimal(46_250)


def test_an_inverse_combined_entry_is_the_harmonic_mean_rounded_against_the_position() -> None:
    legs = [(Decimal(10), Decimal(50_000)), (Decimal(10), Decimal(45_000))]
    exact = Fraction(20) / (Fraction(10, 50_000) + Fraction(10, 45_000))
    assert exact == Fraction(900_000, 19)
    long_entry = combined_entry(legs, side=LONG, contract_size=Decimal(100))
    short_entry = combined_entry(legs, side=SHORT, contract_size=Decimal(100))
    assert long_entry == Decimal("47368.42105263157894736842105263157894737")
    assert short_entry == Decimal("47368.42105263157894736842105263157894736")
    assert Fraction(short_entry) < exact < Fraction(long_entry)
    # the arithmetic mean would be 47,500: the combined PnL then misses the legs' sum
    exit_price = Fraction(48_000)

    def pnl(entry: Fraction, contracts: int) -> Fraction:
        return contracts * Fraction(100) * (1 / entry - 1 / exit_price)

    legs_sum = pnl(Fraction(50_000), 10) + pnl(Fraction(45_000), 10)
    assert pnl(exact, 20) == legs_sum
    assert abs(pnl(Fraction(long_entry), 20) - legs_sum) < Fraction(1, 10**40)
    assert abs(pnl(Fraction(47_500), 20) - legs_sum) > Fraction(1, 10**6)


# --- the multi-venue rows (P4 AMENDMENT 5; ESTIMATE until Phase 5 compares the venue's price) --

HOUR_MS: Final = 3_600_000


def _terms(fee: Decimal, extra: str) -> VenueMarginTerms:
    return VenueMarginTerms(taker_fee_rate=fee, extra_margin=Decimal(extra))


def test_a_contract_linear_notional_is_contracts_times_contract_value_times_price() -> None:
    # 7 BTC-USDT-SWAP contracts (0.07 BTC) at the LIVE BTCUSDT mark 81,220.95 of 2026-10-15
    btc = contract_linear_notional(Decimal(7), OKX_BTC_CONTRACT, Decimal("81220.95"))
    assert btc == Decimal("5685.4665")
    assert Fraction(btc) == 7 * Fraction(1, 100) * Fraction(Decimal("81220.95"))
    # 3.55 ETH-USDT-SWAP contracts (lot 0.01) of 0.1 ETH at 2,366.98
    eth = contract_linear_notional(Decimal("3.55"), OKX_ETH_CONTRACT, Decimal("2366.98"))
    assert eth == Decimal("840.2779")
    # the contract value is what makes it a notional: the price times the contracts alone is 10x
    assert linear_notional(Decimal("81220.95"), Decimal(7)) == 100 * btc


type VenueCase = tuple[
    MarginModel,  # the row
    BracketTable,  # its tiers
    PositionDirection,  # side
    str,  # quantity: base asset (Bybit) or contracts (OKX)
    str,  # entry price
    int,  # leverage: the isolated margin at open is EP x Q / L
    Decimal | None,  # contract value (OKX)
    Decimal,  # taker fee rate f
    str,  # extra margin
    str,  # tick
    str,  # expected price (on the tick, toward the entry)
    int,  # expected tier index
    int,  # expected evaluations
]

VENUE_CASES: Final[dict[str, VenueCase]] = {
    # Bybit BTCUSDT on the LIVE risk limits: 0.01 BTC at 100,000 and 10x (IM 100), MMR 0.33%
    "BY1-ESTIMATE-bybit-btc-long-10x": (
        BYBIT, BYBIT_BTC_TABLE, LONG, "0.01", "100000", 10, None, BYBIT_TAKER, "0", "0.1",
        "90298.0", 0, 1,
    ),
    "BY2-ESTIMATE-bybit-btc-short-10x": (
        BYBIT, BYBIT_BTC_TABLE, SHORT, "0.01", "100000", 10, None, BYBIT_TAKER, "0", "0.1",
        "109638.1", 0, 1,
    ),
    # 5 USDT added after the open: Extra / (1 - f) for the long, Extra / (1 + f) for the short
    "BY3-ESTIMATE-bybit-btc-long-10x-extra-5": (
        BYBIT, BYBIT_BTC_TABLE, LONG, "0.01", "100000", 10, None, BYBIT_TAKER, "5", "0.1",
        "89796.1", 0, 1,
    ),
    "BY4-ESTIMATE-bybit-btc-short-10x-extra-5": (
        BYBIT, BYBIT_BTC_TABLE, SHORT, "0.01", "100000", 10, None, BYBIT_TAKER, "5", "0.1",
        "110136.2", 0, 1,
    ),
    # 22 BTC at 100,000 (2.2 M: tier 3) at 2x: tier 3's line gives 50,203.4 (1.104 M: tier 2), whose
    # own line gives 50,227.96, still in tier 2 (MMR 0.5%, deduction 510)
    "BY5-ESTIMATE-bybit-btc-long-2x-tier-3-to-2": (
        BYBIT, BYBIT_BTC_TABLE, LONG, "22", "100000", 2, None, BYBIT_TAKER, "0", "0.1",
        "50228.0", 1, 2,
    ),
    # OKX BTC-USDT-SWAP on the LIVE isolated tiers: 10 contracts (0.1 BTC) at 100,000 and 10x
    "OK1-ESTIMATE-okx-btc-long-10x": (
        OKX, OKX_BTC_TABLE, LONG, "10", "100000", 10, OKX_BTC_CONTRACT, OKX_TAKER, "0", "0.1",
        "90406.9", 0, 1,
    ),
    "OK2-ESTIMATE-okx-btc-short-10x": (
        OKX, OKX_BTC_TABLE, SHORT, "10", "100000", 10, OKX_BTC_CONTRACT, OKX_TAKER, "0", "0.1",
        "109507.2", 0, 1,
    ),
    # 1,500 contracts lie in tier 2 (the tiers count CONTRACTS; 15 BTC would be tier 1)
    "OK3-ESTIMATE-okx-btc-long-20x-tier-2-by-contracts": (
        OKX, OKX_BTC_TABLE, LONG, "1500", "100000", 20, OKX_BTC_CONTRACT, OKX_TAKER, "0", "0.1",
        "95525.4", 1, 1,
    ),
    # 12 ETH-USDT-SWAP contracts (1.2 ETH) short at 4,000 and 5x (IM 960) with 1 USDT added
    "OK4-ESTIMATE-okx-eth-short-5x-extra-1": (
        OKX, one_tier("0.004", basis=BracketBasis.QUANTITY), SHORT, "12", "4000", 5,
        OKX_ETH_CONTRACT, OKX_TAKER, "1", "0.01", "4779.32", 0, 1,
    ),
}  # fmt: skip


def _base_quantity(case: VenueCase) -> Fraction:
    """The position in the base asset: the quantity, or contracts x contract value."""
    quantity, value = Fraction(Decimal(case[3])), case[6]
    return quantity if value is None else quantity * Fraction(value)


def _opening_margin(case: VenueCase) -> Decimal:
    """EP x Q / L, exact for every case."""
    margin = Fraction(Decimal(case[4])) * _base_quantity(case) / case[5]
    assert margin.denominator == 1 or (margin * 10**8).denominator == 1
    return Decimal(margin.numerator) / Decimal(margin.denominator)


def _venue_estimate(case: VenueCase) -> LiquidationEstimate:
    model, table, side, quantity, entry, _, value, fee, extra, tick = case[:10]
    return liquidation_price(
        table,
        model=model,
        side=side,
        quantity=Decimal(quantity),
        entry_price=Decimal(entry),
        wallet=_opening_margin(case),
        contract_size=None,
        contract_value=value,
        tick=Decimal(tick),
        cross=None,
        venue_terms=_terms(fee, extra),
    )


@pytest.mark.parametrize("case_id", list(VENUE_CASES))
def test_the_bybit_and_okx_rows_give_their_documented_formula_on_the_safe_tick(
    case_id: str,
) -> None:
    case = VENUE_CASES[case_id]
    model, table, side, quantity, entry, _, value, fee, extra, tick = case[:10]
    price, tier_index, evaluations = case[10:]
    estimate = _venue_estimate(case)
    assert (estimate.status, estimate.price, estimate.tier_index, estimate.iterations) == (
        LiquidationStatus.PRICE,
        Decimal(price),
        tier_index,
        evaluations,
    )
    # the venue's own formula (plan 4.4, Fractions) on the tier the estimate names
    sign = SIDE_SIGN[side]
    base = _base_quantity(case)
    ep = Fraction(Decimal(entry))
    margin = Fraction(_opening_margin(case))
    f, added = Fraction(fee), Fraction(Decimal(extra))
    _, _, rate, cum = oracle_tiers(table)[tier_index]
    if model is BYBIT:
        root: Fraction | None = bybit_plan_root(
            sign, base, ep, initial_margin=margin, extra=added, fee=f, rate=rate, deduction=cum
        )
        assert root is not None
        size = base * root  # risk limits: a notional
        # plug-back: the margin, the fee-adjusted extra and the uPnL meet the maintenance margin
        residual = (margin + added / (1 - sign * f) + sign * base * (root - ep)) - (
            base * root * rate - cum
        )
    else:
        assert value is not None
        root = okx_plan_root(
            sign, Fraction(Decimal(quantity)), Fraction(value), ep, margin + added, f, rate
        )
        assert root is not None
        size = Fraction(Decimal(quantity))  # position tiers: contracts
        # plug-back: the margin and the uPnL meet the maintenance margin plus the closing fee
        residual = (margin + added + sign * base * (root - ep)) - base * root * (rate + f)
    assert residual == 0
    assert oracle_tier_of(oracle_tiers(table), size) == tier_index
    assert Fraction(Decimal(price)) == toward_entry(root, Fraction(Decimal(tick)), sign)


@pytest.mark.parametrize(
    ("side", "quantity", "leverage"),
    [(LONG, "0.01", 10), (SHORT, "0.01", 10), (LONG, "22", 2), (SHORT, "5", 3), (LONG, "1", 1)],
)
def test_the_bybit_row_without_added_margin_is_the_usd_m_row_on_its_tiers(
    side: PositionDirection, quantity: str, leverage: int
) -> None:
    # DERIVED: with Extra 0 the Bybit formula is the USD-M one with WB = IM and cum = MMded
    wallet = Decimal(100_000) * Decimal(quantity) / leverage

    def estimate(model: MarginModel, terms: VenueMarginTerms | None) -> LiquidationEstimate:
        return liquidation_price(
            BYBIT_BTC_TABLE,
            model=model,
            side=side,
            quantity=Decimal(quantity),
            entry_price=Decimal(100_000),
            wallet=wallet,
            contract_size=None,
            contract_value=None,
            tick=Decimal("0.1"),
            cross=None,
            venue_terms=terms,
        )

    assert estimate(BYBIT, _terms(BYBIT_TAKER, "0")) == estimate(USDM, None)


@pytest.mark.parametrize("side", [LONG, SHORT])
@pytest.mark.parametrize("fee", ["0", "0.0005", "0.002"])
def test_the_okx_row_is_the_usd_m_row_with_the_taker_fee_added_to_the_rate(
    side: PositionDirection, fee: str
) -> None:
    # DERIVED: the OKX formula is the linear one on Q = ctVal x n with m = mmr + f and no deduction
    okx = liquidation_price(
        one_tier("0.004", basis=BracketBasis.QUANTITY),
        model=OKX,
        side=side,
        quantity=Decimal(10),
        entry_price=Decimal(100_000),
        wallet=Decimal(1_000),
        contract_size=None,
        contract_value=OKX_BTC_CONTRACT,
        tick=Decimal("0.1"),
        cross=None,
        venue_terms=_terms(Decimal(fee), "0"),
    )
    usd_m = liquidation_price(
        one_tier(str(Decimal("0.004") + Decimal(fee))),
        model=USDM,
        side=side,
        quantity=Decimal("0.1"),
        entry_price=Decimal(100_000),
        wallet=Decimal(1_000),
        contract_size=None,
        contract_value=None,
        tick=Decimal("0.1"),
        cross=None,
        venue_terms=None,
    )
    assert okx == usd_m


@pytest.mark.parametrize(("contracts", "tier_index"), [("1000", 0), ("1000.01", 1), ("5000", 1)])
def test_the_okx_tiers_count_contracts_not_coin(contracts: str, tier_index: int) -> None:
    estimate = liquidation_price(
        OKX_BTC_TABLE,
        model=OKX,
        side=LONG,
        quantity=Decimal(contracts),
        entry_price=Decimal(100_000),
        wallet=Decimal(contracts) * OKX_BTC_CONTRACT * 100_000 / 10,
        contract_size=None,
        contract_value=OKX_BTC_CONTRACT,
        tick=Decimal("0.1"),
        cross=None,
        venue_terms=_terms(OKX_TAKER, "0"),
    )
    assert (estimate.status, estimate.tier_index) == (LiquidationStatus.PRICE, tier_index)


@pytest.mark.parametrize("basis", list(BracketBasis))
def test_an_okx_tier_with_a_maintenance_deduction_has_no_okx_line(basis: BracketBasis) -> None:
    # the OKX formula has no deduction: a tier that carries one is not guessed at, on either basis
    # (on a notional basis the deduction would be in USDT, a unit the USD-M row could use)
    table = make_table([("0", "1000000", "0.004", "5", 100)], basis=basis)
    estimate = liquidation_price(
        table,
        model=OKX,
        side=LONG,
        quantity=Decimal(10),
        entry_price=Decimal(100_000),
        wallet=Decimal(1_000),
        contract_size=None,
        contract_value=OKX_BTC_CONTRACT,
        tick=Decimal("0.1"),
        cross=None,
        venue_terms=_terms(OKX_TAKER, "0"),
    )
    assert (estimate.status, estimate.price, estimate.tier_index, estimate.iterations) == (
        LiquidationStatus.CALC_FAILURE,
        None,
        0,
        1,
    )


@pytest.mark.parametrize(
    ("side", "status"), [(LONG, LiquidationStatus.CALC_FAILURE), (SHORT, LiquidationStatus.PRICE)]
)
def test_an_okx_long_whose_rate_and_fee_reach_one_has_no_line(
    side: PositionDirection, status: LiquidationStatus
) -> None:
    # mmr 0.6 + f 0.5 = 1.1: the long's denominator ctVal n (mmr + f - 1) has the wrong sign
    estimate = liquidation_price(
        one_tier("0.6", basis=BracketBasis.QUANTITY),
        model=OKX,
        side=side,
        quantity=Decimal(10),
        entry_price=Decimal(100_000),
        wallet=Decimal(1_000),
        contract_size=None,
        contract_value=OKX_BTC_CONTRACT,
        tick=Decimal("0.1"),
        cross=None,
        venue_terms=_terms(Decimal("0.5"), "0"),
    )
    assert estimate.status is status


@pytest.mark.parametrize(
    ("model", "quantity", "cs", "cv", "expected"),
    [
        # 0.1 BTC at the mark 100,000, 3 payments of 0.01%: 3 USDT
        (USDM, "0.1", None, None, "3"),
        (BYBIT, "0.1", None, None, "3"),
        # 10 OKX contracts of 0.01 BTC are the same 0.1 BTC
        (OKX, "10", None, "0.01", "3"),
        # 100 COIN-M contracts of 100 USD are 0.1 BTC at 100,000: 0.00003 BTC
        (COINM, "100", "100", None, "0.00003"),
    ],
)
def test_one_funding_payment_is_the_position_value_at_the_mark_times_the_rate(
    model: MarginModel, quantity: str, cs: str | None, cv: str | None, expected: str
) -> None:
    paid = funding_estimate(
        model=model,
        side=LONG,
        quantity=Decimal(quantity),
        mark_price=Decimal(100_000),
        rate=Decimal("0.0001"),
        intervals=3,
        contract_size=None if cs is None else Decimal(cs),
        contract_value=None if cv is None else Decimal(cv),
    )
    assert paid == Decimal(expected)


CONTRACT_ARGUMENTS: Final[dict[MarginModel, tuple[Decimal | None, Decimal | None]]] = {
    USDM: (None, None),
    COINM: (Decimal(100), None),
    BYBIT: (None, None),
    OKX: (None, OKX_BTC_CONTRACT),
}


@pytest.mark.parametrize("model", list(MarginModel))
def test_every_margin_model_has_its_rows_and_refuses_the_other_contract_terms(
    model: MarginModel,
) -> None:
    if model in PLACEHOLDER_ROWS:
        # Kraken task KR0 (.cache/kr-design/PLAN.md): a row with no formula until task KR1, so
        # its funding is refused whatever the contract terms, never computed as another row's
        assert model is MarginModel.KRAKEN_PF
        assert model not in CONTRACT_ARGUMENTS
        for size, value in ((None, None), (Decimal(10), None), (None, Decimal(1))):
            with pytest.raises(ValueError, match="no funding row for KRAKEN_PF"):
                funding_estimate(
                    model=model,
                    side=SHORT,
                    quantity=Decimal(1),
                    mark_price=Decimal(100),
                    rate=Decimal("-0.0001"),
                    intervals=1,
                    contract_size=size,
                    contract_value=value,
                )
        return
    cs, cv = CONTRACT_ARGUMENTS[model]

    def funding(size: Decimal | None, value: Decimal | None) -> Decimal:
        return funding_estimate(
            model=model,
            side=SHORT,
            quantity=Decimal(1),
            mark_price=Decimal(100),
            rate=Decimal("-0.0001"),
            intervals=1,
            contract_size=size,
            contract_value=value,
        )

    assert funding(cs, cv) > 0  # a short pays a negative rate
    with pytest.raises(ValueError, match="contract size"):
        funding(Decimal(10) if cs is None else None, cv)
    with pytest.raises(ValueError, match="contract value"):
        funding(cs, Decimal(1) if cv is None else None)


def test_the_funding_interval_comes_from_the_venue_data_never_an_assumed_8_h() -> None:
    # OKX CHIP-USDT-SWAP (LIVE funding-rate of 2026-10-16, read at 1792099340358): fundingTime
    # 1792108800000, nextFundingTime 1792123200000, so a 4 h interval and 6 payments in 24 h
    read, funding_time = 1_792_099_340_358, 1_792_108_800_000
    interval = 1_792_123_200_000 - funding_time
    assert interval == 4 * HOUR_MS
    day = read + 24 * HOUR_MS

    def count(interval_ms: int) -> int:
        return funding_times_within(
            next_funding_ms=funding_time, interval_ms=interval_ms, start_ms=read, end_ms=day
        )

    assert count(interval) == 6
    # Bybit BTCUSDT ``fundingInterval`` 480 minutes (LIVE instruments): 3 in the same day
    assert count(480 * 60_000) == 3
    # an hourly symbol: the first payment 2.6 h after the read, then every hour
    assert count(HOUR_MS) == 22


@pytest.mark.parametrize(
    ("next_ms", "start_ms", "end_ms", "expected"),
    [
        (1_000, 1_000, 1_000, 1),  # a funding time at the start counts
        (1_000, 0, 1_000, 1),  # and at the end
        (1_000, 0, 999, 0),  # the hold ends before the next funding
        (1_000, 0, 1_000 + 3 * HOUR_MS, 4),
        (1_000, 0, 1_000 + 3 * HOUR_MS - 1, 3),
    ],
)
def test_a_funding_time_at_either_end_of_the_hold_counts(
    next_ms: int, start_ms: int, end_ms: int, expected: int
) -> None:
    found = funding_times_within(
        next_funding_ms=next_ms, interval_ms=HOUR_MS, start_ms=start_ms, end_ms=end_ms
    )
    assert found == expected


@pytest.mark.parametrize("model", sorted(VENUE_ROWS))
def test_the_plan_gives_no_cost_row_for_the_venue_rows_so_they_are_refused(
    model: MarginModel,
) -> None:
    with pytest.raises(ValueError, match="no cost-to-open row"):
        cost_to_open(
            OrderKind.LIMIT,
            LONG,
            model=model,
            quantity=Decimal(1),
            order_price=Decimal(100),
            last_price=Decimal(100),
            mark_price=Decimal(100),
            leverage=5,
            contract_size=None,
        )


@pytest.mark.parametrize(
    ("fee", "extra"),
    [("-0.0001", "0"), ("1", "0"), ("0.0005", "-1"), ("NaN", "0"), ("0.0005", "Infinity")],
)
def test_venue_margin_terms_refuse_a_value_outside_their_range(fee: str, extra: str) -> None:
    with pytest.raises(ValueError):  # noqa: PT011 - pydantic's ValidationError is a ValueError
        VenueMarginTerms(taker_fee_rate=Decimal(fee), extra_margin=Decimal(extra))


# --- a hostile global context and refused inputs -------------------------------------------------


def _battery() -> list[object]:
    """One result of every function, on inputs with more than five significant digits."""
    tick = Decimal("0.01")
    return [
        floor_to_step(Decimal("123.456789"), Decimal("0.001")),
        price_on_tick(Decimal("81518.6789"), tick, TickRounding.UP),
        stop_toward_entry(Decimal("81518.6789"), side=SHORT, tick=tick),
        linear_notional(Decimal("82760.12"), Decimal("1.234567")),
        inverse_notional_usd(Decimal(123_457), Decimal(100)),
        coin_value(Decimal(257), Decimal(100), Decimal("82714.4")),
        linear_pnl(LONG, Decimal("1.234567"), Decimal("82760.12"), Decimal("83123.45")),
        inverse_pnl(SHORT, Decimal(1_234), Decimal(100), Decimal("82760.1"), Decimal("80001.3")),
        combined_entry(
            [(Decimal("1.234567"), Decimal("82760.12")), (Decimal("2.5"), Decimal("80001.37"))],
            side=LONG,
            contract_size=None,
        ),
        combined_entry(
            [(Decimal(123), Decimal("82760.1")), (Decimal(77), Decimal("80001.3"))],
            side=SHORT,
            contract_size=Decimal(100),
        ),
        maintenance_margin(
            FAQ_ETH_TABLE,
            quantity=Decimal("3683.979"),
            price=Decimal("1335.18"),
            contract_size=None,
        ),
        maintenance_margin(
            COIN_M_ONE_TIER,
            quantity=Decimal(1_234),
            price=Decimal("82760.1"),
            contract_size=Decimal(100),
        ),
        cum_continuity_report(FAQ_ETH_TABLE),
        _estimate(LIQUIDATION_CASES["G4-DOC-FAQ-b3c689c1-ETH-cross"]),
        _estimate(LIQUIDATION_CASES["X2-WORKED-coin-m-cross-perp-long"]),
        initial_margin(
            quantity=Decimal("1.234567"), price=Decimal("82760.12"), leverage=7, contract_size=None
        ),
        assumed_price(
            OrderKind.MARKET,
            LONG,
            order_price=None,
            last_price=Decimal("82760.12"),
            mark_price=Decimal(1),
        ),
        cost_to_open(
            OrderKind.LIMIT,
            SHORT,
            model=USDM,
            quantity=Decimal("1.234567"),
            order_price=FAQ_ORDER,
            last_price=FAQ_LAST,
            mark_price=FAQ_MARK,
            leverage=7,
            contract_size=None,
        ),
        fee_estimate(
            quantity=Decimal("1.234567"), price=Decimal("82760.12"), rate=TAKER, contract_size=None
        ),
        funding_estimate(
            model=COINM,
            side=LONG,
            quantity=Decimal("1.234567"),
            mark_price=Decimal("82760.12"),
            rate=Decimal("0.000123"),
            intervals=3,
            contract_size=Decimal(100),
            contract_value=None,
        ),
        loss_per_unit(
            side=LONG,
            entry_price=Decimal("82760.12"),
            stop_price=Decimal("81518.67"),
            stop_slippage=Decimal("0.37"),
            costs=costs(entry_fee="0.0005", exit_fee="0.0005", funding="0.000123", intervals=3),
            contract_size=None,
        ),
        loss_per_unit(
            side=SHORT,
            entry_price=Decimal("82760.12"),
            stop_price=Decimal("84518.67"),
            stop_slippage=Decimal("0.37"),
            costs=costs(entry_fee="0.0005", exit_fee="0.0005", funding="-0.000123", intervals=3),
            contract_size=Decimal(100),
        ),
        contract_linear_notional(Decimal("3.57"), OKX_ETH_CONTRACT, Decimal("2366.987")),
        _venue_estimate(VENUE_CASES["BY4-ESTIMATE-bybit-btc-short-10x-extra-5"]),
        _venue_estimate(VENUE_CASES["BY5-ESTIMATE-bybit-btc-long-2x-tier-3-to-2"]),
        _venue_estimate(VENUE_CASES["OK4-ESTIMATE-okx-eth-short-5x-extra-1"]),
        funding_estimate(
            model=OKX,
            side=LONG,
            quantity=Decimal("123.45"),
            mark_price=Decimal("82760.12"),
            rate=Decimal("0.000123"),
            intervals=7,
            contract_size=None,
            contract_value=OKX_BTC_CONTRACT,
        ),
        funding_times_within(
            next_funding_ms=1_792_108_800_000,
            interval_ms=14_400_000,
            start_ms=1_792_099_340_358,
            end_ms=1_792_185_740_358,
        ),
    ]


def test_a_hostile_global_decimal_context_changes_nothing() -> None:
    expected = [repr(item) for item in _battery()]
    with localcontext(Context(prec=5, rounding=ROUND_UP)):
        hostile = [repr(item) for item in _battery()]
    assert hostile == expected


_D: Final = Decimal
REFUSED: Final[list[tuple[str, Callable[[], Any]]]] = [
    ("negative quantity", lambda: floor_to_step(_D(-1), _D("0.001"))),
    ("zero step", lambda: floor_to_step(_D(1), _D(0))),
    ("NaN value", lambda: floor_to_step(_D("NaN"), _D(1))),
    ("float value", lambda: linear_notional(1.5, _D(1))),  # type: ignore[arg-type]
    ("zero price", lambda: price_on_tick(_D(0), _D("0.1"), TickRounding.UP)),
    ("flat side", lambda: stop_toward_entry(_D(1), side=PositionDirection.FLAT, tick=_D("0.1"))),
    ("zero contract size", lambda: inverse_notional_usd(_D(1), _D(0))),
    ("infinite price", lambda: coin_value(_D(1), _D(100), _D("Infinity"))),
    ("flat pnl", lambda: linear_pnl(PositionDirection.FLAT, _D(1), _D(1), _D(2))),
    ("no leg", lambda: combined_entry([], side=LONG, contract_size=None)),
    ("zero leg", lambda: combined_entry([(_D(0), _D(1))], side=LONG, contract_size=None)),
    ("negative size", lambda: bracket_for(FAQ_BTC_TABLE, _D(-1))),
    ("bool leverage", lambda: initial_margin(
        quantity=_D(1), price=_D(1), leverage=True, contract_size=None
    )),
    ("zero leverage", lambda: initial_margin(
        quantity=_D(1), price=_D(1), leverage=0, contract_size=None
    )),
    ("market with a price", lambda: assumed_price(
        OrderKind.MARKET, LONG, order_price=_D(1), last_price=_D(1), mark_price=_D(1)
    )),
    ("limit without a price", lambda: assumed_price(
        OrderKind.LIMIT, LONG, order_price=None, last_price=_D(1), mark_price=_D(1)
    )),
    ("negative intervals", lambda: funding_estimate(
        model=USDM, side=LONG, quantity=_D(1), mark_price=_D(1), rate=_D(0), intervals=-1,
        contract_size=None, contract_value=None,
    )),
    ("stop on the profit side", lambda: loss_per_unit(
        side=LONG, entry_price=_D(100), stop_price=_D(101), stop_slippage=_D(0),
        costs=costs(), contract_size=None,
    )),
    ("stop at the entry", lambda: loss_per_unit(
        side=SHORT, entry_price=_D(100), stop_price=_D(100), stop_slippage=_D(0),
        costs=costs(), contract_size=None,
    )),
    ("slipped stop below zero", lambda: loss_per_unit(
        side=LONG, entry_price=_D(100), stop_price=_D(1), stop_slippage=_D(1),
        costs=costs(), contract_size=None,
    )),
    ("negative slippage", lambda: loss_per_unit(
        side=LONG, entry_price=_D(100), stop_price=_D(90), stop_slippage=_D(-1),
        costs=costs(), contract_size=None,
    )),
    ("zero tick", lambda: liquidation_price(
        FAQ_BTC_TABLE, model=USDM, side=LONG, quantity=_D(1), entry_price=_D(1), wallet=_D(1),
        contract_size=None, contract_value=None, tick=_D(0), cross=None, venue_terms=None,
    )),
    ("zero quantity", lambda: liquidation_price(
        FAQ_BTC_TABLE, model=USDM, side=LONG, quantity=_D(0), entry_price=_D(1), wallet=_D(1),
        contract_size=None, contract_value=None, tick=_D(1), cross=None, venue_terms=None,
    )),
    ("NaN wallet", lambda: liquidation_price(
        FAQ_BTC_TABLE, model=USDM, side=LONG, quantity=_D(1), entry_price=_D(1), wallet=_D("NaN"),
        contract_size=None, contract_value=None, tick=_D(1), cross=None, venue_terms=None,
    )),
    # P4 AMENDMENT 5: each margin model takes exactly its own contract terms and venue terms
    ("model as text", lambda: liquidation_price(
        FAQ_BTC_TABLE, model="BINANCE_USDM", side=LONG,  # type: ignore[arg-type]
        quantity=_D(1), entry_price=_D(1), wallet=_D(1), contract_size=None, contract_value=None,
        tick=_D(1), cross=None, venue_terms=None,
    )),
    ("usd-m with a contract size", lambda: liquidation_price(
        FAQ_BTC_TABLE, model=USDM, side=LONG, quantity=_D(1), entry_price=_D(1), wallet=_D(1),
        contract_size=_D(100), contract_value=None, tick=_D(1), cross=None, venue_terms=None,
    )),
    ("coin-m without a contract size", lambda: liquidation_price(
        COIN_M_ONE_TIER, model=COINM, side=LONG, quantity=_D(1), entry_price=_D(1),
        wallet=_D(1), contract_size=None, contract_value=None, tick=_D(1), cross=None,
        venue_terms=None,
    )),
    ("okx without a contract value", lambda: liquidation_price(
        OKX_BTC_TABLE, model=OKX, side=LONG, quantity=_D(1), entry_price=_D(1), wallet=_D(1),
        contract_size=None, contract_value=None, tick=_D(1), cross=None,
        venue_terms=_terms(OKX_TAKER, "0"),
    )),
    ("bybit with a contract value", lambda: liquidation_price(
        BYBIT_BTC_TABLE, model=BYBIT, side=LONG, quantity=_D(1), entry_price=_D(1),
        wallet=_D(1), contract_size=None, contract_value=_D("0.01"), tick=_D(1), cross=None,
        venue_terms=_terms(BYBIT_TAKER, "0"),
    )),
    ("zero okx contract value", lambda: liquidation_price(
        OKX_BTC_TABLE, model=OKX, side=LONG, quantity=_D(1), entry_price=_D(1), wallet=_D(1),
        contract_size=None, contract_value=_D(0), tick=_D(1), cross=None,
        venue_terms=_terms(OKX_TAKER, "0"),
    )),
    ("bybit without venue terms", lambda: liquidation_price(
        BYBIT_BTC_TABLE, model=BYBIT, side=LONG, quantity=_D(1), entry_price=_D(1),
        wallet=_D(1), contract_size=None, contract_value=None, tick=_D(1), cross=None,
        venue_terms=None,
    )),
    ("usd-m with venue terms", lambda: liquidation_price(
        FAQ_BTC_TABLE, model=USDM, side=LONG, quantity=_D(1), entry_price=_D(1), wallet=_D(1),
        contract_size=None, contract_value=None, tick=_D(1), cross=None,
        venue_terms=_terms(BYBIT_TAKER, "0"),
    )),
    ("bybit in a cross pool", lambda: liquidation_price(
        BYBIT_BTC_TABLE, model=BYBIT, side=LONG, quantity=_D(1), entry_price=_D(1),
        wallet=_D(1), contract_size=None, contract_value=None, tick=_D(1),
        cross=_pool("0", "0"), venue_terms=_terms(BYBIT_TAKER, "0"),
    )),
    ("okx in a cross pool", lambda: liquidation_price(
        OKX_BTC_TABLE, model=OKX, side=LONG, quantity=_D(1), entry_price=_D(1), wallet=_D(1),
        contract_size=None, contract_value=_D("0.01"), tick=_D(1), cross=_pool("0", "0"),
        venue_terms=_terms(OKX_TAKER, "0"),
    )),
    ("coin-m cost without a contract size", lambda: cost_to_open(
        OrderKind.MARKET, LONG, model=COINM, quantity=_D(1), order_price=None,
        last_price=_D(1), mark_price=_D(1), leverage=1, contract_size=None,
    )),
    ("usd-m cost with a contract size", lambda: cost_to_open(
        OrderKind.MARKET, LONG, model=USDM, quantity=_D(1), order_price=None,
        last_price=_D(1), mark_price=_D(1), leverage=1, contract_size=_D(100),
    )),
    ("zero funding interval", lambda: funding_times_within(
        next_funding_ms=1, interval_ms=0, start_ms=0, end_ms=1,
    )),
    ("bool funding interval", lambda: funding_times_within(
        next_funding_ms=1, interval_ms=True, start_ms=0, end_ms=1,
    )),
    ("stale next funding", lambda: funding_times_within(
        next_funding_ms=999, interval_ms=1, start_ms=1_000, end_ms=2_000,
    )),
    ("no next funding (delivery)", lambda: funding_times_within(
        next_funding_ms=0, interval_ms=HOUR_MS, start_ms=1_000, end_ms=2_000,
    )),
    ("hold ends before it starts", lambda: funding_times_within(
        next_funding_ms=1_000, interval_ms=1, start_ms=1_000, end_ms=999,
    )),
    ("negative contract value", lambda: contract_linear_notional(_D(1), _D(-1), _D(1))),
    ("negative contracts", lambda: contract_linear_notional(_D(-1), _D("0.01"), _D(1))),
]  # fmt: skip


@pytest.mark.parametrize("call", [case[1] for case in REFUSED], ids=[case[0] for case in REFUSED])
def test_an_input_that_cannot_be_priced_is_refused(call: Callable[[], Any]) -> None:
    with pytest.raises(ValueError):  # noqa: PT011 - each case names its own refusal
        call()


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("entry_fee_rate", Decimal(1)),
        ("exit_fee_rate", Decimal(-1)),
        ("funding_rate", Decimal(1)),
        ("slippage_k", Decimal("-0.1")),
        ("funding_intervals", -1),
        ("slippage_k", 2.0),
    ],
)
def test_cost_terms_refuse_a_value_outside_their_range(field: str, value: object) -> None:
    fields: dict[str, object] = {
        "entry_fee_rate": TAKER,
        "exit_fee_rate": TAKER,
        "funding_rate": Decimal("0.0001"),
        "funding_intervals": 3,
        "slippage_k": Decimal(2),
    }
    fields[field] = value
    with pytest.raises(ValueError):  # noqa: PT011 - pydantic's ValidationError is a ValueError
        CostTerms.model_validate(fields)
