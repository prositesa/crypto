"""MV2 scratch: carry the TradFi namespace into tests/unit/venues/test_coin_map.py."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
PATH = ROOT / "tests" / "unit" / "venues" / "test_coin_map.py"
s = PATH.read_text(encoding="utf-8")


def rep(a: str, b: str, count: int = 1) -> None:
    global s
    assert s.count(a) == count, (s.count(a), a[:120])
    s = s.replace(a, b)


rep(
    "        special_treatment=False,\n        alias_of=None,\n",
    "        special_treatment=False,\n        tradfi=False,\n        alias_of=None,\n",
    count=2,
)
rep(
    '        CoinMap(AS_OF_MS, cmap.entries, {"BBB": key(BYBIT, "AAAUSDT")})\n',
    '        CoinMap(AS_OF_MS, cmap.entries, {"BBB": key(BYBIT, "AAAUSDT")}, {})\n'
    "    with pytest.raises(ValueError, match=\"own coin\"):\n"
    '        CoinMap(AS_OF_MS, cmap.entries, {}, {"AAA": key(BYBIT, "AAAUSDT")})\n',
)
rep(
    '        CoinMap(AS_OF_MS, {key(OKX, "X-USDT-SWAP"): cmap.entries[key(BYBIT, "AAAUSDT")]}, {})\n',
    '        CoinMap(AS_OF_MS, {key(OKX, "X-USDT-SWAP"): cmap.entries[key(BYBIT, "AAAUSDT")]}, {}, {})\n',
)
rep(
    """    assert [(e.key.symbol, e.multiplier) for e in entries] == [
        ("1000SHIBUSDT", Decimal(1000)),
        ("SHIB1000USDT", Decimal(1000)),
        ("SHIB-USDT-SWAP", Decimal(1)),
    ]
""",
    """    assert [(e.key.symbol, e.multiplier) for e in entries] == [  # in key order
        ("SHIB1000USDT", Decimal(1000)),
        ("SHIB-USDT-SWAP", Decimal(1)),
        ("1000SHIBUSDT", Decimal(1000)),
    ]
""",
)
rep(
    """def test_a_tradfi_perpetual_is_its_own_reference_and_bybit_stocks_never_match() -> None:
    rows = [
        listing(USD_M, "TSLAUSDT", "TSLA", family=ContractFamily.TRADIFI_PERPETUAL),
        live_listing(BYBIT, "TSLAUSDT"),
    ]
    cmap = build(rows)
    assert state(cmap, USD_M, "TSLAUSDT") == (MatchState.MATCHED, MatchReason.REFERENCE)
    assert state(cmap, BYBIT, "TSLAUSDT") == (MatchState.UNMAPPED, MatchReason.NOT_CLASSIFIED)
""",
    """def test_a_tradfi_perpetual_is_its_own_reference_and_bybit_stocks_never_match() -> None:
    rows = [
        listing(USD_M, "TSLAUSDT", "TSLA", family=ContractFamily.TRADIFI_PERPETUAL),
        live_listing(BYBIT, "TSLAUSDT"),
    ]
    cmap = build(rows)
    assert state(cmap, USD_M, "TSLAUSDT") == (MatchState.MATCHED, MatchReason.REFERENCE)
    assert state(cmap, BYBIT, "TSLAUSDT") == (MatchState.UNMAPPED, MatchReason.NOT_CLASSIFIED)
    assert cmap.reference_symbol("TSLA", tradfi=True) == "TSLAUSDT"
    assert cmap.reference_symbol("TSLA") is None
    assert "TSLA" not in cmap.references


def test_a_coin_and_a_tradfi_asset_of_one_name_live_apart() -> None:
    cat_token = live_listing(USD_M, "1000CATUSDT")
    caterpillar = live_listing(USD_M, "CATUSDT")
    assert caterpillar.family is ContractFamily.TRADIFI_PERPETUAL  # LIVE: the EQUITY row
    rows = [cat_token, caterpillar, live_listing(BYBIT, "1000CATUSDT")]
    marks = {key(USD_M, "1000CATUSDT"): "0.00512", key(BYBIT, "1000CATUSDT"): "0.00513"}
    cmap = build(rows, two_reads(marks))
    assert state(cmap, USD_M, "1000CATUSDT") == (MatchState.MATCHED, MatchReason.REFERENCE)
    assert state(cmap, USD_M, "CATUSDT") == (MatchState.MATCHED, MatchReason.REFERENCE)
    assert state(cmap, BYBIT, "1000CATUSDT") == (MatchState.MATCHED, MatchReason.PRICE_CONFIRMED)
    assert cmap.reference_symbol("CAT") == "1000CATUSDT"
    assert cmap.reference_symbol("CAT", tradfi=True) == "CATUSDT"
    assert [e.key.symbol for e in cmap.entries_of("CAT")] == ["1000CATUSDT", "1000CATUSDT"]
    assert [e.key.symbol for e in cmap.entries_of("CAT", tradfi=True)] == ["CATUSDT"]
""",
)
PATH.write_text(s, encoding="utf-8", newline="\n")
print("patched")
