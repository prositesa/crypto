"""The listing segments in contract_family (multi-venue plan .cache/mv-design/PLAN.md, task MV0).

What a quantity means on each segment, the per-segment rule of ``ContractRecord`` and the family
rows of Bybit and OKX. The OKX and Bybit rows are LIVE captures of 2026-10-15
(tests/unit/domain/data/venue_instruments_mv0.json, described in the README there); every expected
number is a ``fractions.Fraction`` oracle computed here, never by the code under test. Every USD-M
and COIN-M result stays what it was (the goldens of tests/unit/domain/test_contract_family.py are
unchanged). The Kraken rows (Kraken plan .cache/kr-design/PLAN.md section 4.1, task KR0) use the
PF_ rows of the plan's LIVE instruments read of 2026-10-16, written out here: one contract is one
base unit, so a Kraken record carries neither size field and counts its quantity in the coin.
"""

import json
from decimal import Decimal
from fractions import Fraction
from typing import Any, Final

import pytest
from hypothesis import example, given
from hypothesis import strategies as st
from pydantic import ValidationError

from tests.conftest import PROJECT_ROOT
from tests.unit.domain.market_support import make_coin_m_record, make_record
from trader_domain import contract_family
from trader_domain.contract_family import (
    ContractFamily,
    ContractRecord,
    ContractVenue,
    QuantityUnit,
    UnderlyingKind,
    classify_contract,
)
from trader_domain.exchange_models import ContractType

DATA: Final = PROJECT_ROOT / "tests" / "unit" / "domain" / "data" / "venue_instruments_mv0.json"
USD_M, COIN_M = ContractVenue.USD_M, ContractVenue.COIN_M
BYBIT_LINEAR, OKX_SWAP = ContractVenue.BYBIT_LINEAR, ContractVenue.OKX_SWAP
KRAKEN_PF: Final = ContractVenue.KRAKEN_PF
KRAKEN_ROWS: Final = {
    # the base field, the tickSize and the contractValueTradePrecision of each symbol, as the LIVE
    # instruments read of 2026-10-16 03:51 UTC sent them (Kraken plan, harden/exchange-facts);
    # contractSize is 1 on every PF_ row
    "PF_XBTUSD": ("BTC", "1", 4),
    "PF_ETHUSD": ("ETH", "0.1", 3),
    "PF_PEPEUSD": ("PEPE", "1E-10", -3),
}


def _captured() -> dict[str, Any]:
    loaded: dict[str, Any] = json.loads(DATA.read_text(encoding="utf-8"))
    return loaded


def okx_row(inst_id: str) -> dict[str, str]:
    row: dict[str, str] = next(r for r in _captured()["okx_swap"] if r["instId"] == inst_id)
    return row


def bybit_row(symbol: str) -> dict[str, str]:
    row: dict[str, str] = next(r for r in _captured()["bybit_linear"] if r["symbol"] == symbol)
    return row


def okx_record(inst_id: str = "BTC-USDT-SWAP", **overrides: Any) -> ContractRecord:
    """An OKX swap record from a captured row, as the adapter (task MV8) will build it."""
    row = okx_row(inst_id)
    fields: dict[str, Any] = {
        "symbol": row["instId"],
        "pair": row["instId"],
        "venue": OKX_SWAP,
        "contract_type_raw": "PERPETUAL",
        "status_raw": "TRADING",
        "underlying_raw": "COIN",
        "base_asset": row["ctValCcy"],
        "quote_asset": row["settleCcy"],
        "margin_asset": row["settleCcy"],
        "tick_size": Decimal(row["tickSz"]),
        "step_size": Decimal(row["lotSz"]),
        "min_price": Decimal(0),
        "max_price": Decimal(0),
        "contract_value": Decimal(row["ctVal"]) * Decimal(row["ctMult"]),
    }
    fields.update(overrides)
    return ContractRecord(**fields)


def bybit_record(symbol: str = "BTCUSDT", **overrides: Any) -> ContractRecord:
    """A Bybit linear record from a captured row, as the adapter (task MV7) will build it."""
    row = bybit_row(symbol)
    fields: dict[str, Any] = {
        "symbol": row["symbol"],
        "pair": row["symbol"],
        "venue": BYBIT_LINEAR,
        "contract_type_raw": "PERPETUAL",
        "status_raw": "TRADING",
        "underlying_raw": "COIN",
        "base_asset": row["baseCoin"],
        "quote_asset": row["quoteCoin"],
        "margin_asset": row["settleCoin"],
        "tick_size": Decimal(row["tickSize"]),
        "step_size": Decimal(row["qtyStep"]),
        "min_price": Decimal(0),
        "max_price": Decimal(0),
        "min_notional": Decimal(row["minNotionalValue"]),
    }
    fields.update(overrides)
    return ContractRecord(**fields)


def kraken_record(symbol: str = "PF_XBTUSD", **overrides: Any) -> ContractRecord:
    """A Kraken PF record as its adapter (task KR6) will build it: the instruments field base
    (BTC for PF_XBTUSD, never XBT), USD quote and margin, the step 10 to the power of minus the
    contractValueTradePrecision."""
    base, tick, precision = KRAKEN_ROWS[symbol]
    fields: dict[str, Any] = {
        "symbol": symbol,
        "pair": symbol,
        "venue": KRAKEN_PF,
        "contract_type_raw": "PERPETUAL",
        "status_raw": "TRADING",
        "underlying_raw": "COIN",
        "base_asset": base,
        "quote_asset": "USD",
        "margin_asset": "USD",
        "tick_size": Decimal(tick),
        "step_size": Decimal(1).scaleb(-precision),
        "min_price": Decimal(0),
        "max_price": Decimal(0),
    }
    fields.update(overrides)
    return ContractRecord(**fields)


# --- the captured rows are what the tests say they are -------------------------------------------


def test_the_captured_okx_rows_are_linear_usdt_swaps_with_multiplier_one() -> None:
    rows = _captured()["okx_swap"]
    assert {row["instId"] for row in rows} == {
        "BTC-USDT-SWAP",
        "ETH-USDT-SWAP",
        "PEPE-USDT-SWAP",
        "YFI-USDT-SWAP",
    }
    assert {(row["instType"], row["ctType"], row["ctMult"], row["settleCcy"]) for row in rows} == {
        ("SWAP", "linear", "1", "USDT")
    }
    assert okx_row("BTC-USDT-SWAP")["ctVal"] == "0.01"
    assert all(row["source"].startswith("okx/") for row in rows)


# --- the per-segment rule of a record ------------------------------------------------------------


def test_the_size_rule_agrees_with_the_quantity_unit_of_every_segment() -> None:
    for segment in ContractVenue:
        sizes = contract_family._SEGMENT_SIZES[segment]
        unit = contract_family.quantity_unit_of(segment)
        assert sizes.contract_size is (unit is QuantityUnit.CONTRACT_INVERSE), segment
        assert sizes.contract_value is (unit is QuantityUnit.CONTRACT_LINEAR), segment


@pytest.mark.parametrize(
    ("build", "changes", "message"),
    [
        (
            make_record,
            {"contract_value": Decimal("0.01")},
            "a USD-M contract has no contract value",
        ),
        (make_record, {"contract_size": Decimal(10)}, "a USD-M contract has no contract size"),
        (make_coin_m_record, {"contract_size": None}, "a COIN-M contract needs its contract size"),
        (
            make_coin_m_record,
            {"contract_value": Decimal(1)},
            "a COIN-M contract has no contract value",
        ),
        (
            bybit_record,
            {"contract_size": Decimal(1)},
            "a Bybit linear contract has no contract size",
        ),
        (
            bybit_record,
            {"contract_value": Decimal(1)},
            "a Bybit linear contract has no contract value",
        ),
        (okx_record, {"contract_value": None}, "an OKX swap contract needs its contract value"),
        (okx_record, {"contract_size": Decimal(100)}, "an OKX swap contract has no contract size"),
        (
            kraken_record,
            {"contract_size": Decimal(1)},
            "a Kraken perpetual contract has no contract size",
        ),
        (
            kraken_record,
            {"contract_value": Decimal(1)},
            "a Kraken perpetual contract has no contract value",
        ),
    ],
)
def test_each_segment_carries_exactly_its_size_fields(
    build: Any, changes: dict[str, Any], message: str
) -> None:
    with pytest.raises(ValidationError, match=message):
        build(**changes)


@pytest.mark.parametrize("value", [Decimal(0), Decimal(-1), "NaN", 0.01, True])
def test_a_contract_value_is_a_finite_decimal_above_zero(value: object) -> None:
    with pytest.raises(ValidationError):
        okx_record(contract_value=value)


def test_a_binance_record_and_its_flat_record_are_unchanged() -> None:
    """No contract value appears in a USD-M or COIN-M record or its flat record."""
    for record in (make_record(), make_coin_m_record()):
        assert record.contract_value is None
        assert "contract_value" not in record.to_record()
    assert make_record().quantity_unit is QuantityUnit.BASE
    assert make_coin_m_record().quantity_unit is QuantityUnit.CONTRACT_INVERSE


def test_an_okx_record_carries_its_contract_value_in_its_flat_record() -> None:
    record = okx_record()
    assert record.contract_value == Decimal("0.01")
    assert record.to_record()["contract_value"] == "0.01"
    assert record.quantity_unit is QuantityUnit.CONTRACT_LINEAR
    assert not record.is_inverse
    assert bybit_record().quantity_unit is QuantityUnit.BASE
    assert not bybit_record().is_inverse
    assert make_coin_m_record().is_inverse
    assert not make_record().is_inverse


# --- notional and coin value ---------------------------------------------------------------------


@pytest.mark.parametrize(
    ("inst_id", "contracts", "price"),
    [
        ("BTC-USDT-SWAP", "0.01", "81220.95"),  # the plan's K6: the OKX minimum at the LIVE mark
        ("BTC-USDT-SWAP", "0.06", "81220.95"),  # 0.0006 BTC = 48.73 USD (plan K6)
        ("ETH-USDT-SWAP", "0.01", "4000.37"),
        ("PEPE-USDT-SWAP", "0.1", "0.000009871"),
        ("YFI-USDT-SWAP", "3", "5321.5"),
    ],
)
def test_the_okx_notional_is_contracts_times_contract_value_times_price(
    inst_id: str, contracts: str, price: str
) -> None:
    record = okx_record(inst_id)
    row = okx_row(inst_id)
    coins = Fraction(contracts) * Fraction(row["ctVal"]) * Fraction(row["ctMult"])
    assert Fraction(record.notional(Decimal(price), Decimal(contracts))) == coins * Fraction(price)
    assert Fraction(record.coin_value(Decimal(price), Decimal(contracts))) == coins


def test_the_plans_k6_figure_for_btc_on_okx() -> None:
    """Plan check K6: 0.0006 BTC on OKX at the mark 81,220.95 is 48.73 USD (rounded)."""
    notional = okx_record().notional(Decimal("81220.95"), Decimal("0.06"))
    assert notional == Decimal("48.732570")
    assert round(notional, 2) == Decimal("48.73")


@pytest.mark.parametrize(
    ("symbol", "qty", "price"),
    [("BTCUSDT", "0.001", "81220.95"), ("SHIB1000USDT", "10", "0.0123456")],
)
def test_the_bybit_notional_is_quantity_times_price(symbol: str, qty: str, price: str) -> None:
    record = bybit_record(symbol)
    assert Fraction(record.notional(Decimal(price), Decimal(qty))) == Fraction(qty) * Fraction(
        price
    )
    assert record.coin_value(Decimal(price), Decimal(qty)) == Decimal(qty)


_DIGITS: Final = st.integers(min_value=1, max_value=10**40 - 1)
_LEADING: Final = st.integers(min_value=-20, max_value=20)


@st.composite
def _numbers(draw: st.DrawFn) -> Decimal:
    """A positive Decimal of 1 to 40 digits whose leading digit is at 10**-20 to 10**20 (inside the
    bounds of the models); built from text, so no context rounds it."""
    digits = draw(_DIGITS)
    exponent = draw(_LEADING) - (len(str(digits)) - 1)
    return Decimal(f"{digits}E{exponent}")


@given(qty=_numbers(), value=_numbers(), price=_numbers())
@example(
    # three numbers of the full 40 digits: their product has 120, more than the precision of a
    # product of two (finding MUT-MV-05: the random draws of the default profile almost never
    # reach it, so the bound of ``_TRIPLE_ARITHMETIC`` is pinned by this case)
    qty=Decimal("1.234567890123456789012345678901234567891"),
    value=Decimal("9.876543210987654321098765432109876543211"),
    price=Decimal("8.765432109876543210987654321098765432113"),
)
def test_the_okx_notional_is_exact_for_every_number_of_forty_digits(
    qty: Decimal, value: Decimal, price: Decimal
) -> None:
    """The product of three numbers of 40 digits is never rounded (``_TRIPLE_ARITHMETIC``)."""
    record = okx_record(contract_value=value)
    expected = Fraction(qty) * Fraction(value) * Fraction(price)
    assert Fraction(record.notional(price, qty)) == expected
    assert Fraction(record.coin_value(price, qty)) == Fraction(qty) * Fraction(value)


@pytest.mark.parametrize(
    ("symbol", "qty", "price"),
    [
        ("PF_XBTUSD", "0.0006", "81871.5"),  # the Kraken plan's golden position (4.4): 49.12 USD
        ("PF_ETHUSD", "0.001", "4000.37"),
        ("PF_PEPEUSD", "1000", "0.0000098712"),  # the step is 1,000 PEPE (precision -3)
    ],
)
def test_a_kraken_quantity_is_the_coin_and_its_notional_is_quantity_times_price(
    symbol: str, qty: str, price: str
) -> None:
    record = kraken_record(symbol)
    assert record.quantity_unit is QuantityUnit.BASE
    assert not record.is_inverse
    notional = record.notional(Decimal(price), Decimal(qty))
    assert Fraction(notional) == Fraction(qty) * Fraction(price)
    assert record.coin_value(Decimal(price), Decimal(qty)) == Decimal(qty)
    flat = record.to_record()
    assert flat["venue"] == "KRAKEN_PF"
    assert "contract_size" not in flat
    assert "contract_value" not in flat
    assert flat["family"] == "CRYPTO_PERPETUAL"


def test_the_kraken_steps_follow_the_trade_precision() -> None:
    assert kraken_record("PF_XBTUSD").step_size == Decimal("0.0001")
    assert kraken_record("PF_PEPEUSD").step_size == Decimal(1000)
    assert kraken_record("PF_XBTUSD").base_asset == "BTC"  # the base field, never the XBT stem


# --- the family rows of Bybit, OKX and Kraken -----------------------------------------------------


@pytest.mark.parametrize("segment", [BYBIT_LINEAR, OKX_SWAP, KRAKEN_PF])
def test_a_bybit_or_okx_perpetual_on_a_coin_is_a_crypto_perpetual(segment: ContractVenue) -> None:
    assert (
        classify_contract(segment, "PERPETUAL", "COIN", "BTCUSDT", "BTCUSDT")
        is ContractFamily.CRYPTO_PERPETUAL
    )
    assert classify_contract(segment, "PERPETUAL", "COIN", "BTCUSDT", None) is (
        ContractFamily.CRYPTO_PERPETUAL
    )


@pytest.mark.parametrize("segment", [BYBIT_LINEAR, OKX_SWAP, KRAKEN_PF])
@pytest.mark.parametrize(
    ("contract_type", "underlying", "pair"),
    [
        ("PERPETUAL", "EQUITY", None),  # their stock perpetuals: watched, never traded (Q1)
        ("PERPETUAL", "COMMODITY", None),
        ("PERPETUAL", "INDEX", None),
        ("TRADIFI_PERPETUAL", "EQUITY", None),
        ("CURRENT_QUARTER", "COIN", None),
        ("NEXT_QUARTER", "COIN", None),
        ("LinearPerpetual", "COIN", None),  # the venue's own word, untranslated
        ("SWAP", "COIN", None),
        ("flexible_futures", "COIN", None),  # Kraken's own word, untranslated
        ("PERPETUAL", "UNKNOWN", None),  # a Kraken category that is not one of the crypto ones
        ("PERPETUAL", "COIN", "BTC-USDT"),  # a pair that is not the symbol
    ],
)
def test_everything_else_on_bybit_or_okx_is_unknown(
    segment: ContractVenue, contract_type: str, underlying: str, pair: str | None
) -> None:
    family = classify_contract(segment, contract_type, underlying, "BTCUSDT", pair)
    assert family is ContractFamily.UNKNOWN


def test_the_bybit_and_okx_records_classify_as_crypto_perpetuals() -> None:
    assert okx_record().family is ContractFamily.CRYPTO_PERPETUAL
    assert bybit_record("SHIB1000USDT").family is ContractFamily.CRYPTO_PERPETUAL
    assert okx_record().family.user_group == "USDT/USDC perpetual"
    assert kraken_record().family is ContractFamily.CRYPTO_PERPETUAL
    assert kraken_record(underlying_raw="EQUITY").family is ContractFamily.UNKNOWN


def test_the_binance_rows_of_the_rule_table_are_unchanged() -> None:
    binance_rows = {
        key: value for key, value in contract_family._RULES.items() if key[0] in (USD_M, COIN_M)
    }
    assert len(binance_rows) == 7
    # Bybit, OKX and (Kraken task KR0) Kraken: one perpetual-on-a-coin row each
    assert len(contract_family._RULES) == 10
    for segment in (BYBIT_LINEAR, OKX_SWAP, KRAKEN_PF):
        rows = {key: value for key, value in contract_family._RULES.items() if key[0] is segment}
        assert rows == {
            (segment, ContractType.PERPETUAL): (
                ContractFamily.CRYPTO_PERPETUAL,
                frozenset({UnderlyingKind.COIN}),
            )
        }
