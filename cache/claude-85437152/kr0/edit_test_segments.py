"""Scratch editor for KR0: tests/unit/domain/test_contract_segments.py, the Kraken rows."""

import sys
from pathlib import Path

path = Path(sys.argv[1])
s = path.read_text(encoding="utf-8")


def rep(old: str, new: str) -> None:
    global s
    assert s.count(old) == 1, (old, s.count(old))
    s = s.replace(old, new)


rep(
    '''number is a ``fractions.Fraction`` oracle computed here, never by the code under test. Every USD-M
and COIN-M result stays what it was (the goldens of tests/unit/domain/test_contract_family.py are
unchanged).
"""''',
    '''number is a ``fractions.Fraction`` oracle computed here, never by the code under test. Every USD-M
and COIN-M result stays what it was (the goldens of tests/unit/domain/test_contract_family.py are
unchanged). The Kraken rows (Kraken plan .cache/kr-design/PLAN.md section 4.1, task KR0) use the
PF_ rows of the plan's LIVE instruments read of 2026-10-16, written out here: one contract is one
base unit, so a Kraken record carries neither size field and counts its quantity in the coin.
"""''',
)

rep(
    '''BYBIT_LINEAR, OKX_SWAP = ContractVenue.BYBIT_LINEAR, ContractVenue.OKX_SWAP
''',
    '''BYBIT_LINEAR, OKX_SWAP = ContractVenue.BYBIT_LINEAR, ContractVenue.OKX_SWAP
KRAKEN_PF: Final = ContractVenue.KRAKEN_PF
KRAKEN_ROWS: Final = {
    # symbol: (base, tickSize, contractValueTradePrecision); LIVE /derivatives/api/v3/instruments,
    # 2026-10-16 03:51 UTC (Kraken plan harden/exchange-facts): contractSize 1 on every PF_ row
    "PF_XBTUSD": ("BTC", "1", 4),
    "PF_ETHUSD": ("ETH", "0.1", 3),
    "PF_PEPEUSD": ("PEPE", "1E-10", -3),
}
''',
)

rep(
    '''# --- the captured rows are what the tests say they are -------------------------------------------
''',
    '''def kraken_record(symbol: str = "PF_XBTUSD", **overrides: Any) -> ContractRecord:
    """A Kraken PF record as its adapter (task KR6) will build it: the instruments field base
    (BTC for PF_XBTUSD, never XBT), USD quote and margin, the step 10^-contractValueTradePrecision."""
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
''',
)

rep(
    '''        (okx_record, {"contract_value": None}, "an OKX swap contract needs its contract value"),
        (okx_record, {"contract_size": Decimal(100)}, "an OKX swap contract has no contract size"),
    ],
)''',
    '''        (okx_record, {"contract_value": None}, "an OKX swap contract needs its contract value"),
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
)''',
)

rep(
    '''# --- the family rows of Bybit and OKX ------------------------------------------------------------


@pytest.mark.parametrize("segment", [BYBIT_LINEAR, OKX_SWAP])
def test_a_bybit_or_okx_perpetual_on_a_coin_is_a_crypto_perpetual(segment: ContractVenue) -> None:''',
    '''@pytest.mark.parametrize(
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
    assert Fraction(record.notional(Decimal(price), Decimal(qty))) == Fraction(qty) * Fraction(price)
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


# --- the family rows of Bybit, OKX and Kraken ------------------------------------------------------


@pytest.mark.parametrize("segment", [BYBIT_LINEAR, OKX_SWAP, KRAKEN_PF])
def test_a_bybit_or_okx_perpetual_on_a_coin_is_a_crypto_perpetual(segment: ContractVenue) -> None:''',
)

rep(
    '''@pytest.mark.parametrize("segment", [BYBIT_LINEAR, OKX_SWAP])
@pytest.mark.parametrize(
    ("contract_type", "underlying", "pair"),''',
    '''@pytest.mark.parametrize("segment", [BYBIT_LINEAR, OKX_SWAP, KRAKEN_PF])
@pytest.mark.parametrize(
    ("contract_type", "underlying", "pair"),''',
)

rep(
    '''        ("SWAP", "COIN", None),
        ("PERPETUAL", "COIN", "BTC-USDT"),  # a pair that is not the symbol
    ],
)''',
    '''        ("SWAP", "COIN", None),
        ("flexible_futures", "COIN", None),  # Kraken's own word, untranslated
        ("PERPETUAL", "EQUITY", None),  # a Kraken xStock or Pre-IPO row (category not crypto)
        ("PERPETUAL", "UNKNOWN", None),
        ("PERPETUAL", "COIN", "BTC-USDT"),  # a pair that is not the symbol
    ],
)''',
)

rep(
    '''def test_the_bybit_and_okx_records_classify_as_crypto_perpetuals() -> None:
    assert okx_record().family is ContractFamily.CRYPTO_PERPETUAL
    assert bybit_record("SHIB1000USDT").family is ContractFamily.CRYPTO_PERPETUAL
    assert okx_record().family.user_group == "USDT/USDC perpetual"''',
    '''def test_the_bybit_and_okx_records_classify_as_crypto_perpetuals() -> None:
    assert okx_record().family is ContractFamily.CRYPTO_PERPETUAL
    assert bybit_record("SHIB1000USDT").family is ContractFamily.CRYPTO_PERPETUAL
    assert okx_record().family.user_group == "USDT/USDC perpetual"
    assert kraken_record().family is ContractFamily.CRYPTO_PERPETUAL
    assert kraken_record(underlying_raw="EQUITY").family is ContractFamily.UNKNOWN''',
)

rep(
    '''    assert len(binance_rows) == 7
    assert len(contract_family._RULES) == 9''',
    '''    assert len(binance_rows) == 7
    # Bybit, OKX and (Kraken task KR0) Kraken: one perpetual-on-a-coin row each
    assert len(contract_family._RULES) == 10
    for segment in (BYBIT_LINEAR, OKX_SWAP, KRAKEN_PF):
        rows = {key: value for key, value in contract_family._RULES.items() if key[0] is segment}
        assert rows == {
            (segment, contract_family.ContractType.PERPETUAL): (
                ContractFamily.CRYPTO_PERPETUAL,
                frozenset({contract_family.UnderlyingKind.COIN}),
            )
        }''',
)

path.write_text(s, encoding="utf-8", newline="\n")
print("ok")
