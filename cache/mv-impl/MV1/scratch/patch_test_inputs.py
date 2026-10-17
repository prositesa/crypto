"""MV1 scratch: rekey tests/unit/risk/test_inputs.py (exact replacements, LF kept)."""

from pathlib import Path

p = Path("tests/unit/risk/test_inputs.py")
s = p.read_bytes().decode("utf-8")
reps = [
    (
        """every fake of ``fakes.py`` satisfies its Protocol, for mypy and at run time.
\"\"\"""",
        """every fake of ``fakes.py`` satisfies its Protocol, for mypy and at run time. Since the
multi-venue task MV1 every per-instrument input is keyed by ``InstrumentKey`` and the account and
the operating facts are per venue; tests/unit/risk/test_venue_inputs.py proves the venue rules.
\"\"\"""",
    ),
    (
        """from tests.unit.risk.input_support import (
    NOW_UTC_NS,
    input_fields,""",
        """from tests.unit.risk.input_support import (
    BTC_USD_M,
    NOW_UTC_NS,
    input_fields,""",
    ),
    (
        """    make_series,
    make_spec,
    make_top,
    make_working_entry,
    spec_fields,
)""",
        """    make_series,
    make_spec,
    make_top,
    make_venue_operating,
    make_working_entry,
    spec_fields,
)""",
    ),
    (
        """from trader_domain.risk_verdict import FeasibilityAnswer, RiskVerdict, VerdictDecision
""",
        """from trader_domain.risk_verdict import FeasibilityAnswer, RiskVerdict, VerdictDecision
from trader_domain.venues import InstrumentKey, VenueId
""",
    ),
    (
        """    "a contract size on USD-M": {"contract_size": Decimal(100)},
    "no minimum notional on USD-M": {"min_notional": None},""",
        """    "a contract size on USD-M": {"contract_size": Decimal(100)},
    "a contract value on USD-M": {"contract_value": Decimal("0.01")},
    "a contract unit on USD-M": {"quantity_unit": "CONTRACT_LINEAR"},
    "no minimum notional on USD-M": {"min_notional": None},""",
    ),
    (
        """FAMILY_TABLE: Final = {
    ContractFamily.CRYPTO_PERPETUAL: "usd_m_crypto",
    ContractFamily.QUARTERLY_DELIVERY: "usd_m_crypto",
    ContractFamily.TRADIFI_PERPETUAL: "tradfi",
    ContractFamily.COIN_M_PERPETUAL: "coin_m",
    ContractFamily.COIN_M_DELIVERY: "coin_m",
}
""",
        """FAMILY_TABLE: Final = {
    ContractFamily.CRYPTO_PERPETUAL: "usd_m_crypto",
    ContractFamily.QUARTERLY_DELIVERY: "usd_m_crypto",
    ContractFamily.TRADIFI_PERPETUAL: "tradfi",
    ContractFamily.COIN_M_PERPETUAL: "coin_m",
    ContractFamily.COIN_M_DELIVERY: "coin_m",
}
FAMILY_SEGMENT: Final = {
    ContractFamily.CRYPTO_PERPETUAL: ContractVenue.USD_M,
    ContractFamily.QUARTERLY_DELIVERY: ContractVenue.USD_M,
    ContractFamily.TRADIFI_PERPETUAL: ContractVenue.USD_M,
    ContractFamily.COIN_M_PERPETUAL: ContractVenue.COIN_M,
    ContractFamily.COIN_M_DELIVERY: ContractVenue.COIN_M,
}
\"\"\"A listing segment that lists each family (the synthetic table is per family and instrument).\"\"\"
""",
    ),
    (
        """    table = synthetic_paper_table("ANYUSDT", family)
    assert table is not None
    assert (table.source, table.basis, table.as_of_utc_ns) == (
        BracketSource.SYNTHETIC_PAPER,
        BracketBasis.NOTIONAL,
        None,
    )
    assert table.symbol == "ANYUSDT"


def test_every_known_family_has_a_synthetic_table_and_unknown_has_none() -> None:
    assert set(SYNTHETIC_PAPER_BRACKETS) == {f for f in ContractFamily if f.is_known}
    assert synthetic_paper_table("ODDUSDT", ContractFamily.UNKNOWN) is None
    assert SYNTHETIC_PAPER_LABEL == LIMIT_LABEL""",
        """    key = InstrumentKey(FAMILY_SEGMENT[family], "ANYUSDT")
    table = synthetic_paper_table(key, family)
    assert table is not None
    assert (table.source, table.basis, table.as_of_utc_ns) == (
        BracketSource.SYNTHETIC_PAPER,
        BracketBasis.NOTIONAL,
        None,
    )
    assert table.symbol == "ANYUSDT"
    assert table.key == key


def test_every_known_family_has_a_synthetic_table_and_unknown_has_none() -> None:
    assert set(SYNTHETIC_PAPER_BRACKETS) == {f for f in ContractFamily if f.is_known}
    odd = InstrumentKey(ContractVenue.USD_M, "ODDUSDT")
    assert synthetic_paper_table(odd, ContractFamily.UNKNOWN) is None
    assert SYNTHETIC_PAPER_LABEL == LIMIT_LABEL""",
    ),
    (
        """    table = BracketTable(
        symbol="BTCUSDT",
        source=source,
        basis=BracketBasis.NOTIONAL,
        tiers=SYNTHETIC_PAPER_BRACKETS[ContractFamily.CRYPTO_PERPETUAL],
        as_of_utc_ns=None if source is BracketSource.SYNTHETIC_PAPER else NOW_UTC_NS,
    )""",
        """    table = BracketTable(
        symbol="BTCUSDT",
        venue=ContractVenue.USD_M,
        source=source,
        basis=BracketBasis.NOTIONAL,
        tiers=SYNTHETIC_PAPER_BRACKETS[ContractFamily.CRYPTO_PERPETUAL],
        as_of_utc_ns=None if source is BracketSource.SYNTHETIC_PAPER else NOW_UTC_NS,
    )""",
    ),
    (
        """def _table(source: BracketSource, as_of: int | None, symbol: str = "BTCUSDT") -> BracketTable:
    return BracketTable(
        symbol=symbol,
        source=source,""",
        """def _table(
    source: BracketSource,
    as_of: int | None,
    symbol: str = "BTCUSDT",
    venue: ContractVenue = ContractVenue.USD_M,
) -> BracketTable:
    return BracketTable(
        symbol=symbol,
        venue=venue,
        source=source,""",
    ),
    (
        """    with pytest.raises(ValueError, match="one symbol"):
        best_bracket_table(RiskBook.PAPER, [read, _table(BracketSource.SIGNED_READ, 1, "ETHUSDT")])""",
        """    with pytest.raises(ValueError, match="one instrument"):
        best_bracket_table(RiskBook.PAPER, [read, _table(BracketSource.SIGNED_READ, 1, "ETHUSDT")])
    bybit = _table(BracketSource.SIGNED_READ, 1, "BTCUSDT", ContractVenue.BYBIT_LINEAR)
    with pytest.raises(ValueError, match="one instrument"):
        best_bracket_table(RiskBook.PAPER, [read, bybit])""",
    ),
    (
        """        BracketTable(
            symbol="BTCUSDT",
            source=source,
            basis=BracketBasis.NOTIONAL,
            tiers=_tiers(*rows),
            as_of_utc_ns=as_of,
        )""",
        """        BracketTable(
            symbol="BTCUSDT",
            venue=ContractVenue.USD_M,
            source=source,
            basis=BracketBasis.NOTIONAL,
            tiers=_tiers(*rows),
            as_of_utc_ns=as_of,
        )""",
    ),
    (
        """    table = synthetic_paper_table("XAUUSDT", ContractFamily.TRADIFI_PERPETUAL)
    assert table is not None
    assert table.max_size == Decimal(100_000)""",
        """    xau = InstrumentKey(ContractVenue.USD_M, "XAUUSDT")
    table = synthetic_paper_table(xau, ContractFamily.TRADIFI_PERPETUAL)
    assert table is not None
    assert table.max_size == Decimal(100_000)""",
    ),
    (
        """    assert FeeRates(
        symbol="BTCUSDT",
        maker_rate=Decimal("-0.0001"),""",
        """    assert FeeRates(
        symbol="BTCUSDT",
        venue=ContractVenue.USD_M,
        maker_rate=Decimal("-0.0001"),""",
    ),
    (
        """            FeeRates(symbol="BTCUSDT", maker_rate=rate, taker_rate=Decimal(0), as_of_utc_ns=0)""",
        """            FeeRates(
                symbol="BTCUSDT",
                venue=ContractVenue.USD_M,
                maker_rate=rate,
                taker_rate=Decimal(0),
                as_of_utc_ns=0,
            )""",
    ),
    (
        """def test_an_account_holds_one_pool_per_asset_one_position_per_symbol_and_finds_them() -> None:
    account = make_account(positions=(make_position(),), working_entries=(make_working_entry(),))
    assert account.position("BTCUSDT") == make_position()
    assert account.position("ETHUSDT") is None
    assert account.pool(ContractVenue.USD_M, "USDT") == make_pool()
    assert account.pool(ContractVenue.COIN_M, "USDT") is None
    for change in (
        {"pools": (make_pool(), make_pool())},
        {"positions": (make_position(), make_position())},
        {"working_entries": (make_working_entry(), make_working_entry())},
        {"multi_assets": 0},
        {"durable": None},
    ):
        with pytest.raises(ValidationError):
            make_account(**change)
    unknown = make_account(multi_assets=None, dual_side=None, api_trading_locked=None)
    assert (unknown.multi_assets, unknown.dual_side, unknown.api_trading_locked) == (None,) * 3""",
        """def test_an_account_holds_one_pool_per_asset_one_position_per_instrument_and_finds_them() -> (
    None
):
    account = make_account(positions=(make_position(),), working_entries=(make_working_entry(),))
    assert account.position(BTC_USD_M) == make_position()
    assert account.position(InstrumentKey(ContractVenue.USD_M, "ETHUSDT")) is None
    assert account.position(InstrumentKey(ContractVenue.COIN_M, "BTCUSDT")) is None
    assert account.pool(ContractVenue.USD_M, "USDT") == make_pool()
    assert account.pool(ContractVenue.COIN_M, "USDT") is None
    for change in (
        {"pools": (make_pool(), make_pool())},
        {"positions": (make_position(), make_position())},
        {"working_entries": (make_working_entry(), make_working_entry())},
        {"modes": None},
        {"venue_id": "BINANCE_SPOT"},
        {"durable": None},
    ):
        with pytest.raises(ValidationError):
            make_account(**change)
    unknown = make_account(
        modes=make_account().modes.model_copy(
            update={"one_way": None, "single_asset_ok": None, "trading_locked": None}
        )
    )
    assert (
        unknown.modes.one_way,
        unknown.modes.single_asset_ok,
        unknown.modes.trading_locked,
    ) == (None,) * 3""",
    ),
    (
        """def test_operating_facts_take_none_for_unknown_and_refuse_a_non_bool() -> None:
    names = [name for name in OperatingFacts.model_fields if name != "as_of_utc_ns"]
    for name in names:
        if name == "unknown_position_symbols":
            continue
        assert getattr(make_operating(**{name: None}), name) is None
        with pytest.raises(ValidationError):
            make_operating(**{name: 1})
    with pytest.raises(ValidationError):
        make_operating(unknown_position_symbols=("BTCUSDT", "BTCUSDT"))""",
        """def test_operating_facts_take_none_for_unknown_and_refuse_a_non_bool() -> None:
    names = [name for name in OperatingFacts.model_fields if name != "as_of_utc_ns"]
    assert names
    for name in names:
        assert getattr(make_operating(**{name: None}), name) is None
        with pytest.raises(ValidationError):
            make_operating(**{name: 1})
    skip = {"as_of_utc_ns", "venue_id", "unknown_position_symbols"}
    venue_names = [name for name in VenueOperatingFacts.model_fields if name not in skip]
    assert venue_names
    for name in venue_names:
        assert getattr(make_venue_operating(**{name: None}), name) is None
        with pytest.raises(ValidationError):
            make_venue_operating(**{name: 1})
    with pytest.raises(ValidationError):
        make_venue_operating(unknown_position_symbols=("BTCUSDT", "BTCUSDT"))""",
    ),
    (
        """    projected = SymbolQuality.of(stale, as_of_utc_ns=NOW_UTC_NS)""",
        """    projected = SymbolQuality.of(stale, venue=ContractVenue.USD_M, as_of_utc_ns=NOW_UTC_NS)""",
    ),
    (
        """    assert SymbolQuality.of(forged, as_of_utc_ns=NOW_UTC_NS).gate_open  # recorded, never trusted""",
        """    forged_quality = SymbolQuality.of(forged, venue=ContractVenue.USD_M, as_of_utc_ns=NOW_UTC_NS)
    assert forged_quality.gate_open  # recorded, never trusted""",
    ),
    (
        """            bids_whole=whole,
            asks_whole=whole,
            band_fraction=DEPTH_BAND_FRACTION,
            contract_size=size,
        )""",
        """            bids_whole=whole,
            asks_whole=whole,
            band_fraction=DEPTH_BAND_FRACTION,
            contract_size=size,
            contract_value=None,
        )""",
    ),
    (
        """        levels(body["asks"]),
        bids_whole=False,
        asks_whole=False,
        band_fraction=DEPTH_BAND_FRACTION,
        contract_size=None,
    )""",
        """        levels(body["asks"]),
        bids_whole=False,
        asks_whole=False,
        band_fraction=DEPTH_BAND_FRACTION,
        contract_size=None,
        contract_value=None,
    )""",
    ),
    (
        """        [(Decimal(101), Decimal(1)), (Decimal("101.6"), Decimal(3))],
        bids_whole=False,
        asks_whole=False,
        band_fraction=DEPTH_BAND_FRACTION,
        contract_size=None,
    )""",
        """        [(Decimal(101), Decimal(1)), (Decimal("101.6"), Decimal(3))],
        bids_whole=False,
        asks_whole=False,
        band_fraction=DEPTH_BAND_FRACTION,
        contract_size=None,
        contract_value=None,
    )""",
    ),
    (
        """            asks,
            bids_whole=True,
            asks_whole=True,
            band_fraction=DEPTH_BAND_FRACTION,
            contract_size=None,
        )
        is None""",
        """            asks,
            bids_whole=True,
            asks_whole=True,
            band_fraction=DEPTH_BAND_FRACTION,
            contract_size=None,
            contract_value=None,
        )
        is None""",
    ),
    (
        """            bids_whole=True,
            asks_whole=True,
            band_fraction=band,
            contract_size=size,
        )""",
        """            bids_whole=True,
            asks_whole=True,
            band_fraction=band,
            contract_size=size,
            contract_value=None,
        )""",
    ),
    (
        """    for change in (
        {"quality": make_market("ETHUSDT").quality},
        {"liquidity": make_liquidity("ETHUSDT")},""",
        """    for change in (
        {"quality": make_market("ETHUSDT").quality},
        {"quality": make_market("BTCUSDT", ContractVenue.BYBIT_LINEAR).quality},
        {"venue": ContractVenue.BYBIT_LINEAR},
        {"liquidity": make_liquidity("ETHUSDT")},""",
    ),
    (
        """def test_the_inputs_find_each_symbol_and_hash_as_plain_data() -> None:
    inputs = make_inputs()
    assert inputs.instrument("BTCUSDT") == make_spec()
    assert inputs.instrument("ETHUSDT") is None
    assert inputs.market("BTCUSDT") == make_market()
    assert inputs.market("ETHUSDT") is None
    assert inputs.fee_rates("BTCUSDT") == make_fees()
    assert inputs.fee_rates("ETHUSDT") is None
    assert [table.source for table in inputs.bracket_tables("BTCUSDT")] == [
        BracketSource.SYNTHETIC_PAPER
    ]
    assert inputs.bracket_tables("ETHUSDT") == ()""",
        """def test_the_inputs_find_each_instrument_and_hash_as_plain_data() -> None:
    inputs = make_inputs()
    eth = InstrumentKey(ContractVenue.USD_M, "ETHUSDT")
    bybit_btc = InstrumentKey(ContractVenue.BYBIT_LINEAR, "BTCUSDT")
    assert inputs.instrument(BTC_USD_M) == make_spec()
    assert inputs.instrument(eth) is None
    assert inputs.instrument(bybit_btc) is None
    assert inputs.market(BTC_USD_M) == make_market()
    assert inputs.market(eth) is None
    assert inputs.market(bybit_btc) is None
    assert inputs.fee_rates(BTC_USD_M) == make_fees()
    assert inputs.fee_rates(eth) is None
    assert inputs.fee_rates(bybit_btc) is None
    assert [table.source for table in inputs.bracket_tables(BTC_USD_M)] == [
        BracketSource.SYNTHETIC_PAPER
    ]
    assert inputs.bracket_tables(eth) == ()
    assert inputs.bracket_tables(bybit_btc) == ()
    assert inputs.account(VenueId.BINANCE) == make_account()
    assert inputs.account(VenueId.OKX) is None
    assert inputs.operating_of(VenueId.BINANCE) == make_venue_operating()
    assert inputs.operating_of(VenueId.BYBIT) is None
    assert inputs.venue_authorization(VenueId.BINANCE) is None""",
    ),
    (
        """def test_the_inputs_hold_one_entry_per_symbol_and_only_their_own_book() -> None:
    table = synthetic_paper_table("BTCUSDT", ContractFamily.CRYPTO_PERPETUAL)""",
        """def test_the_inputs_hold_one_entry_per_instrument_and_only_their_own_book() -> None:
    table = synthetic_paper_table(BTC_USD_M, ContractFamily.CRYPTO_PERPETUAL)""",
    ),
    (
        """        {"now_utc_ns": 1.0},
        {"account": "flat"},
    ):
        with pytest.raises(ValidationError):
            make_inputs(**change)
    assert make_inputs(account=None).account is None""",
        """        {"now_utc_ns": 1.0},
        {"accounts": "flat"},
        {"accounts": None},
    ):
        with pytest.raises(ValidationError):
            make_inputs(**change)
    assert make_inputs(accounts=()).account(VenueId.BINANCE) is None""",
    ),
    (
        """    account: AccountReader = FakeAccountReader({RiskBook.PAPER: make_account()})
    instruments: InstrumentSource = FakeInstrumentSource([make_spec()])
    table = synthetic_paper_table("BTCUSDT", ContractFamily.CRYPTO_PERPETUAL)
    assert table is not None
    brackets: BracketReader = FakeBracketReader([table])
    fees: FeeSource = FakeFeeSource([make_fees()])
    candles: CandleReader = FakeCandleReader(series={("BTCUSDT", Timeframe.H1): make_series()})
    depth = FakeDepthSource([make_depth()])""",
        """    account: AccountReader = FakeAccountReader(
        {(RiskBook.PAPER, VenueId.BINANCE): make_account()}
    )
    instruments: InstrumentSource = FakeInstrumentSource([make_spec()])
    table = synthetic_paper_table(BTC_USD_M, ContractFamily.CRYPTO_PERPETUAL)
    assert table is not None
    brackets: BracketReader = FakeBracketReader([table])
    fees: FeeSource = FakeFeeSource([make_fees()])
    candles: CandleReader = FakeCandleReader(series={(BTC_USD_M, Timeframe.H1): make_series()})
    depth = FakeDepthSource({BTC_USD_M: make_depth()})""",
    ),
    (
        """    assert account.account(RiskBook.PAPER) == make_account()
    assert account.account(RiskBook.LIVE) is None
    assert instruments.instrument("BTCUSDT") == make_spec()
    assert brackets.bracket_tables("BTCUSDT") == (table,)
    assert fees.fee_rates("ETHUSDT") is None
    assert candles.completeness("BTCUSDT", Timeframe.H1) == make_series()
    assert candles.closed_bars("BTCUSDT", Timeframe.H1, 10) == ()
    assert run(lambda: depth_port.depth("BTCUSDT")) == make_depth()""",
        """    bybit_btc = InstrumentKey(ContractVenue.BYBIT_LINEAR, "BTCUSDT")
    assert account.account(RiskBook.PAPER, VenueId.BINANCE) == make_account()
    assert account.account(RiskBook.PAPER, VenueId.BYBIT) is None
    assert account.account(RiskBook.LIVE, VenueId.BINANCE) is None
    assert instruments.instrument(BTC_USD_M) == make_spec()
    assert instruments.instrument(bybit_btc) is None
    assert brackets.bracket_tables(BTC_USD_M) == (table,)
    assert brackets.bracket_tables(bybit_btc) == ()
    assert fees.fee_rates(InstrumentKey(ContractVenue.USD_M, "ETHUSDT")) is None
    assert fees.fee_rates(bybit_btc) is None
    assert candles.completeness(BTC_USD_M, Timeframe.H1) == make_series()
    assert candles.completeness(bybit_btc, Timeframe.H1) is None
    assert candles.closed_bars(BTC_USD_M, Timeframe.H1, 10) == ()
    assert run(lambda: depth_port.depth(BTC_USD_M)) == make_depth()""",
    ),
    (
        """    assert integrity.integrity("BTCUSDT") is None""",
        """    assert integrity.integrity(BTC_USD_M) is None""",
    ),
]
for old, new in reps:
    assert s.count(old) == 1, old[:80]
    s = s.replace(old, new)
p.write_bytes(s.encode("utf-8"))
print("ok")
