"""MV1 scratch: reason-code pin, records, money support and goldens (exact replacements, LF kept)."""

from pathlib import Path


def patch(path: str, reps: list[tuple[str, str]]) -> None:
    p = Path(path)
    s = p.read_bytes().decode("utf-8")
    for old, new in reps:
        assert s.count(old) == 1, (path, old[:80])
        s = s.replace(old, new)
    p.write_bytes(s.encode("utf-8"))


patch(
    "tests/unit/risk/test_reason_codes.py",
    [
        (
            '''    "SYS.AUDIT_WRITE_FAILED",
)
"""The catalogue as of task R2 (2026-10-15). Append-only: a later phase adds at the end."""''',
            '''    "SYS.AUDIT_WRITE_FAILED",
    # multi-venue task MV1 (2026-10-16), appended after SYS whatever their domain
    "RISK.UNDERLYING_HELD_ON_OTHER_VENUE",
    "RISK.VENUE_NOT_ACTIVE",
    "RISK.VENUE_HALTED",
    "RISK.VENUE_MISMATCH",
    "RISK.INSTRUMENT_UNMAPPED",
    "RISK.ROUTE_NO_ELIGIBLE_VENUE",
    "RISK.ROUTE_DISLOCATED",
    "NTC.VENUE_STATE_UNKNOWN",
)
"""The catalogue as of task R2 (2026-10-15) and the multi-venue task MV1 (2026-10-16).
Append-only: a later phase adds at the end."""
MV1_CODES: Final = PINNED[-8:]''',
        ),
        (
            '''def test_c5_a_plain_string_is_not_a_reason_code() -> None:''',
            '''def test_c5_the_multi_venue_codes_follow_the_sys_codes_and_reject() -> None:
    """Multi-venue task MV1: eight codes appended after ``SYS.AUDIT_WRITE_FAILED`` (the NTC one
    too: the catalogue is never re-sorted), each a rejection; ``ACCOUNT_MODE_UNSUPPORTED``, which
    the plan lists as well, keeps its place of task R2."""
    values = [code.value for code in RiskCode]
    assert values.index("SYS.AUDIT_WRITE_FAILED") == len(values) - len(MV1_CODES) - 1
    assert tuple(values[-len(MV1_CODES) :]) == MV1_CODES
    for value in MV1_CODES:
        assert CODE_KINDS[RiskCode(value)] == REJECT, value
    assert values.index("RISK.ACCOUNT_MODE_UNSUPPORTED") < values.index("MODE.STAGE_NOT_ELIGIBLE")
    assert catalogue_order([RiskCode.VENUE_STATE_UNKNOWN, RiskCode.STALE_MARKET_DATA]) == (
        RiskCode.STALE_MARKET_DATA,
        RiskCode.VENUE_STATE_UNKNOWN,
    )


def test_c5_a_plain_string_is_not_a_reason_code() -> None:''',
        ),
    ],
)

patch(
    "tests/unit/risk/test_records.py",
    [
        (
            '''def test_a_check_record_refuses_a_verdict_about_another_intent() -> None:
    other = make_verdict(intent_id=make_intent(symbol="ETHUSDT").intent_id)
    with pytest.raises(ValueError, match="not about this intent"):
        check_record(make_intent(), other, prev_hash=GENESIS_HASH, at_utc_ns=1)''',
            '''def test_a_check_record_refuses_a_verdict_about_another_intent() -> None:
    other = make_verdict(intent_id=make_intent(symbol="ETHUSDT").intent_id)
    with pytest.raises(ValueError, match="not about this intent"):
        check_record(make_intent(), other, prev_hash=GENESIS_HASH, at_utc_ns=1)


def test_a_check_record_refuses_a_verdict_of_another_listing_segment() -> None:
    """Multi-venue task MV1: a verdict names the segment of its intent."""
    other_segment = make_verdict(venue=ContractVenue.BYBIT_LINEAR)
    with pytest.raises(ValueError, match="not about this intent"):
        check_record(make_intent(), other_segment, prev_hash=GENESIS_HASH, at_utc_ns=1)
    bybit = make_intent(venue="BYBIT_LINEAR")
    record = check_record(
        bybit,
        make_verdict(intent_id=bybit.intent_id, venue=ContractVenue.BYBIT_LINEAR),
        prev_hash=GENESIS_HASH,
        at_utc_ns=1,
    )
    assert record.intent_id == bybit.intent_id''',
        ),
    ],
)

patch(
    "tests/unit/risk/money_support.py",
    [
        (
            """def make_table(
    rows: Sequence[TierRow],
    *,
    basis: BracketBasis = BracketBasis.NOTIONAL,
    symbol: str = "BTCUSDT",
) -> BracketTable:
    \"\"\"A bracket table of the given tiers, as a signed read would give it.\"\"\"
    return BracketTable(
        symbol=symbol,
        source=BracketSource.SIGNED_READ,""",
            """def make_table(
    rows: Sequence[TierRow],
    *,
    basis: BracketBasis = BracketBasis.NOTIONAL,
    symbol: str = "BTCUSDT",
    venue: ContractVenue = ContractVenue.USD_M,
) -> BracketTable:
    \"\"\"A bracket table of the given tiers of an instrument (USD-M unless told), as a signed read
    would give it.\"\"\"
    return BracketTable(
        symbol=symbol,
        venue=venue,
        source=BracketSource.SIGNED_READ,""",
        ),
        (
            """BYBIT_BTC_TABLE: Final = make_table(
    [
        ("0", "300000", "0.0033", "0", 125),
        ("300000", "2000000", "0.005", "510", 100),
        ("2000000", "2600000", "0.0056", "1710", 90),
    ]
)
OKX_BTC_TABLE: Final = make_table(
    [("0", "1000.01", "0.004", "0", 100), ("1000.01", "5000.01", "0.005", "0", 66)],
    basis=BracketBasis.QUANTITY,
    symbol="BTCUSDT",
)""",
            """BYBIT_BTC_TABLE: Final = make_table(
    [
        ("0", "300000", "0.0033", "0", 125),
        ("300000", "2000000", "0.005", "510", 100),
        ("2000000", "2600000", "0.0056", "1710", 90),
    ],
    venue=ContractVenue.BYBIT_LINEAR,
)
OKX_BTC_TABLE: Final = make_table(
    [("0", "1000.01", "0.004", "0", 100), ("1000.01", "5000.01", "0.005", "0", 66)],
    basis=BracketBasis.QUANTITY,
    symbol="BTC-USDT-SWAP",
    venue=ContractVenue.OKX_SWAP,
)""",
        ),
    ],
)

patch(
    "tests/unit/risk/test_risk_math_golden.py",
    [
        (
            """        assert (report.symbol, report.source) == (table.symbol, table.source)""",
            """        assert (report.symbol, report.venue, report.source) == (
            table.symbol,
            table.venue,
            table.source,
        )""",
        ),
        (
            """    table = synthetic_paper_table("XUSDT", family)""",
            """    segment = (
        ContractVenue.COIN_M
        if family in {ContractFamily.COIN_M_PERPETUAL, ContractFamily.COIN_M_DELIVERY}
        else ContractVenue.USD_M
    )
    table = synthetic_paper_table(InstrumentKey(segment, "XUSDT"), family)""",
        ),
        (
            """    synthetic = synthetic_paper_table("BTCUSD_PERP", ContractFamily.COIN_M_PERPETUAL)""",
            """    synthetic = synthetic_paper_table(
        InstrumentKey(ContractVenue.COIN_M, "BTCUSD_PERP"), ContractFamily.COIN_M_PERPETUAL
    )""",
        ),
    ],
)
print("ok")
