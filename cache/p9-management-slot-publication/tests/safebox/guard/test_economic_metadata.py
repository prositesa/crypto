"""Native instrument schema/unit examples; these are public DATA, not venue acceptance."""

import json
from decimal import Inexact, localcontext
from fractions import Fraction
from pathlib import Path

import pytest

from trader_safebox.guard.closed_results import AllocationHoldError
from trader_safebox.guard.economic_metadata import normalize_instrument
from trader_safebox.wire import Family, Venue

F = Fraction


def _row(venue: Venue, asset: str = "USDT") -> dict[str, object]:
    if venue is Venue.BINANCE:
        return {
            "symbol": "BTC" + asset,
            "baseAsset": "BTC",
            "pair": "BTC" + asset,
            "contractType": "PERPETUAL",
            "underlyingType": "COIN",
            "quoteAsset": asset,
            "marginAsset": asset,
        }
    if venue is Venue.BYBIT:
        return {
            "symbol": "BTCPERP" if asset == "USDC" else "BTCUSDT",
            "baseCoin": "BTC",
            "contractType": "LinearPerpetual",
            "symbolType": "",
            "quoteCoin": asset,
            "settleCoin": asset,
        }
    if venue is Venue.OKX:
        return {
            "instId": "BTC-" + asset + "-SWAP",
            "instType": "SWAP",
            "ctType": "linear",
            "instCategory": "1",
            "instFamily": "BTC-" + asset,
            "uly": "BTC-" + asset,
            "settleCcy": asset,
            "ctValCcy": "BTC",
            "ctVal": "0.01",
            "ctMult": "1",
            "baseCcy": "",
            "quoteCcy": "",
        }
    return {
        "symbol": "PF_XBTUSD",
        "base": "XBT",
        "pair": "XBT:USD",
        "quote": "USD",
        "type": "flexible_futures",
        "category": "Layer 1",
        "tradfi": False,
        "isExpired": False,
        "contractSize": 1,
    }


@pytest.mark.parametrize("venue", list(Venue))
@pytest.mark.parametrize("asset", ["USDT", "USDC"])
def test_all_supported_native_perpetual_units_have_explicit_crypto_and_settlement_facts(
    venue: Venue,
    asset: str,
) -> None:
    row = _row(venue, asset)
    result = normalize_instrument(venue, row)
    assert result.venue is venue
    assert result.family is Family.CRYPTO_PERPETUAL
    assert result.settle_asset == ("USD" if venue is Venue.KRAKEN else asset)
    assert result.quantity_multiplier == (F("0.01") if venue is Venue.OKX else F(1))
    assert result.symbol == row["instId" if venue is Venue.OKX else "symbol"]


def test_saved_original_bybit_rows_need_no_invented_row_category_and_keep_usdc_perpetual() -> None:
    source = (
        Path(__file__).resolve().parents[2]
        / "unit/adapters/bybit/data/instruments_linear_all_selected.json"
    )
    body = json.loads(source.read_text(encoding="utf-8"))
    selected = {
        row["symbol"]: row
        for row in body["body"]["result"]["list"]
        if row["symbol"] in {"BTCUSDT", "BTCPERP"}
    }
    assert set(selected) == {"BTCUSDT", "BTCPERP"}
    for symbol, row in selected.items():
        assert "category" not in row
        result = normalize_instrument(Venue.BYBIT, row)
        assert result.symbol == symbol
        assert result.settle_asset == row["settleCoin"]


@pytest.mark.parametrize(
    ("venue", "key", "value"),
    [
        (Venue.BINANCE, "underlyingType", "EQUITY"),
        (Venue.BINANCE, "underlyingType", "UNKNOWN"),
        (Venue.BINANCE, "contractType", "CURRENT_QUARTER"),
        (Venue.BINANCE, "marginAsset", "BTC"),
        (Venue.BINANCE, "quoteAsset", "USD1"),
        (Venue.BYBIT, "contractType", "LinearFutures"),
        (Venue.BYBIT, "symbolType", "xstocks"),
        (Venue.BYBIT, "symbolType", "new-unclassified-region"),
        (Venue.BYBIT, "baseCoin", "PAXG"),
        (Venue.BYBIT, "baseCoin", "1000XAUT"),
        (Venue.BYBIT, "baseCoin", "PAXG1000"),
        (Venue.BYBIT, "baseCoin", "1MXAUT"),
        (Venue.BYBIT, "settleCoin", "BTC"),
        (Venue.OKX, "instType", "FUTURES"),
        (Venue.OKX, "ctType", "inverse"),
        (Venue.OKX, "instCategory", "3"),
        (Venue.OKX, "instCategory", ""),
        (Venue.OKX, "ctValCcy", "USD"),
        (Venue.OKX, "ctMult", "0"),
        (Venue.OKX, "ctVal", 0.01),
        (Venue.OKX, "baseCcy", "ETH"),
        (Venue.OKX, "uly", "ETH-USDT"),
        (Venue.KRAKEN, "category", "Stablecoin"),
        (Venue.KRAKEN, "category", "xStocks"),
        (Venue.KRAKEN, "category", "Real-world assets"),
        (Venue.KRAKEN, "category", "new-unclassified-category"),
        (Venue.KRAKEN, "tradfi", True),
        (Venue.KRAKEN, "tradfi", "false"),
        (Venue.KRAKEN, "isExpired", True),
        (Venue.KRAKEN, "type", "futures_inverse"),
        (Venue.KRAKEN, "symbol", "FF_XBTUSD_261225"),
        (Venue.KRAKEN, "lastTradingTime", "2026-12-25T08:00:00Z"),
        (Venue.KRAKEN, "contractSize", "0.01"),
    ],
)
def test_foreign_products_unknown_classification_and_unproven_quantity_units_hold(
    venue: Venue,
    key: str,
    value: object,
) -> None:
    with pytest.raises(AllocationHoldError):
        normalize_instrument(venue, {**_row(venue), key: value})


@pytest.mark.parametrize(
    ("venue", "key"),
    [
        (Venue.BINANCE, "underlyingType"),
        (Venue.BINANCE, "marginAsset"),
        (Venue.BYBIT, "symbolType"),
        (Venue.BYBIT, "baseCoin"),
        (Venue.OKX, "ctMult"),
        (Venue.OKX, "ctValCcy"),
        (Venue.OKX, "instCategory"),
        (Venue.KRAKEN, "tradfi"),
        (Venue.KRAKEN, "category"),
        (Venue.KRAKEN, "contractSize"),
    ],
)
def test_absent_native_facts_are_not_success_defaults(venue: Venue, key: str) -> None:
    row = _row(venue)
    row.pop(key)
    with pytest.raises(AllocationHoldError):
        normalize_instrument(venue, row)


def test_okx_native_contract_value_product_is_exact_under_hostile_decimal_context() -> None:
    row = {
        **_row(Venue.OKX),
        "ctVal": "0.123456789123456789",
        "ctMult": "1.23456789123456789",
    }
    with localcontext() as context:
        context.prec = 2
        context.traps[Inexact] = True
        result = normalize_instrument(Venue.OKX, row)
    assert result.quantity_multiplier == F("0.123456789123456789") * F("1.23456789123456789")


@pytest.mark.parametrize(("base", "pair"), [("BTC", "XBT:USD"), ("XBT", "BTC:USD")])
def test_kraken_existing_btc_xbt_alias_preserves_actual_base_unit(base: str, pair: str) -> None:
    result = normalize_instrument(Venue.KRAKEN, {**_row(Venue.KRAKEN), "base": base, "pair": pair})
    assert result.quantity_multiplier == 1
    assert result.symbol == "PF_XBTUSD"


def test_binance_crypto_index_classification_reuses_existing_native_family_rule() -> None:
    result = normalize_instrument(
        Venue.BINANCE,
        {
            **_row(Venue.BINANCE),
            "symbol": "DEFIUSDT",
            "pair": "DEFIUSDT",
            "baseAsset": "DEFI",
            "underlyingType": "INDEX",
        },
    )
    assert result.family is Family.CRYPTO_PERPETUAL
