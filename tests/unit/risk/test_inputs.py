"""The inputs and ports of the risk engine (Phase 4 plan, task R3).

What is proven: every input refuses what it must (a missing field, a float, a contradiction such
as a contract size on a USD-M contract or a minimum notional on COIN-M); the synthetic paper
brackets are exactly the plan's numbers and are admissible on BACKTEST, SIMULATION and PAPER and
never on LIVE (the full matrix); the lab's liquidity proxy is admissible on BACKTEST and
SIMULATION only (hand-off H-5); the depth within the band of the mid and the spread are exact
against ``fractions.Fraction`` oracles on captured books; the data-quality verdicts of the real
builders project verbatim; the whole ``RiskInputs`` is plain JSON data with a content hash; and
every fake of ``fakes.py`` satisfies its Protocol, for mypy and at run time. Since the
multi-venue task MV1 every per-instrument input is keyed by ``InstrumentKey`` and the account and
the operating facts are per venue; tests/unit/risk/test_venue_inputs.py proves the venue rules.
"""

import asyncio
import dataclasses
import inspect
from collections.abc import Awaitable, Callable
from decimal import ROUND_UP, Context, Decimal, localcontext
from fractions import Fraction
from itertools import pairwise, permutations
from typing import Any, Final

import pytest
from pydantic import BaseModel, ValidationError

from tests.unit.binance_market.rest_support import decoded
from tests.unit.domain.quality_support import make_global, symbol_verdict, verdict
from tests.unit.risk.fakes import (
    FakeAccountReader,
    FakeBracketReader,
    FakeCandleReader,
    FakeDepthSource,
    FakeFeeSource,
    FakeInstrumentSource,
    FakeIntegritySource,
    FakeOutcomeReader,
    FakeRiskGate,
    FakeSessionCalendar,
    MemoryAuditSink,
    MemoryRiskStore,
)
from tests.unit.risk.input_support import (
    BTC_USD_M,
    NOW_UTC_NS,
    input_fields,
    make_account,
    make_coin_m_spec,
    make_depth,
    make_fees,
    make_inputs,
    make_liquidity,
    make_market,
    make_operating,
    make_outcome,
    make_pool,
    make_position,
    make_reservation,
    make_series,
    make_spec,
    make_top,
    make_venue_operating,
    make_working_entry,
    spec_fields,
)
from tests.unit.risk.support import (
    HASH_A,
    make_approval,
    make_intent,
    make_limits,
    make_verdict,
    verdict_fields,
)
from trader_domain import risk_inputs
from trader_domain.candles import Timeframe
from trader_domain.contract_family import ContractFamily, ContractVenue, SessionGroup
from trader_domain.exchange_models import MarginType, PositionDirection, SymbolStatus
from trader_domain.market_models import SessionType
from trader_domain.market_quality import DataState, GlobalState, InputKind, NoTradeCode
from trader_domain.risk_codes import RiskCode
from trader_domain.risk_inputs import (
    DEPTH_BAND_FRACTION,
    PROXY_LIQUIDITY_BOOKS,
    SYNTHETIC_BRACKET_BOOKS,
    SYNTHETIC_PAPER_BRACKETS,
    SYNTHETIC_PAPER_LABEL,
    BracketBasis,
    BracketSource,
    BracketTable,
    BracketTier,
    FeeRates,
    GlobalQuality,
    InstrumentRiskListing,
    IntegrityFact,
    LiquiditySource,
    LiveAuthorization,
    OperatingFacts,
    PriceImpact,
    SessionSegment,
    SymbolQuality,
    TopSample,
    VenueOperatingFacts,
    best_bracket_table,
    bracket_admissible,
    depth_sample,
    liquidity_input_admissible,
    session_at,
    synthetic_paper_table,
)
from trader_domain.risk_intent import LiveStage, RiskBook
from trader_domain.risk_limits import LIMIT_LABEL
from trader_domain.risk_ports import (
    AccountReader,
    AuditSink,
    AuditWriteError,
    BracketReader,
    CandleReader,
    DepthSource,
    FeeSource,
    GateAnswer,
    InstrumentSource,
    IntegritySource,
    OutcomeReader,
    RiskGate,
    RiskStore,
    RiskStoreError,
    SessionCalendar,
)
from trader_domain.risk_records import (
    GENESIS_HASH,
    RecordKind,
    RiskLimitSetRecord,
    content_hash,
    verify_chain,
)
from trader_domain.risk_verdict import FeasibilityAnswer, RiskVerdict, VerdictDecision
from trader_domain.venues import InstrumentKey, VenueId

HOSTILE: Final = Context(prec=5, rounding=ROUND_UP)
"""A global decimal context that would change any result computed in it (plan R4, D4)."""


def run[T](call: Callable[[], Awaitable[T]]) -> T:
    """Run one coroutine call in a fresh event loop."""

    async def main() -> T:
        return await call()

    return asyncio.run(main())


def levels(rows: list[list[str]]) -> list[tuple[Decimal, Decimal]]:
    """Captured ``[price, quantity]`` text pairs as Decimal levels."""
    return [(Decimal(price), Decimal(quantity)) for price, quantity in rows]


# --- the instrument spec -------------------------------------------------------------------------


def test_the_example_specs_of_both_venues_are_valid() -> None:
    usd_m, coin_m = make_spec(), make_coin_m_spec()
    assert usd_m.is_trading
    assert usd_m.status is SymbolStatus.TRADING
    assert not usd_m.is_inverse
    assert coin_m.is_inverse
    assert coin_m.contract_size == Decimal(100)
    assert coin_m.min_notional is None


SPEC_BREAKS: Final[dict[str, dict[str, Any]]] = {
    "a contract size on USD-M": {"contract_size": Decimal(100)},
    "a contract value on USD-M": {"contract_value": Decimal("0.01")},
    "a contract unit on USD-M": {"quantity_unit": "CONTRACT_LINEAR"},
    "no minimum notional on USD-M": {"min_notional": None},
    "a COIN-M family on USD-M": {"family": ContractFamily.COIN_M_PERPETUAL},
    "a quarterly without its delivery": {
        "family": ContractFamily.QUARTERLY_DELIVERY,
        "delivery_ms": None,
    },
    "minimum above maximum": {"min_qty": Decimal(1001)},
    "market minimum above market maximum": {"market_min_qty": Decimal(121)},
    "percent up without down": {"percent_price_down": None},
    "percent down not below up": {"percent_price_down": Decimal("1.05")},
    "a zero tick": {"tick": Decimal(0)},
    "a zero step": {"step": Decimal("0.000")},
    "a zero market step": {"market_step": Decimal(0)},
    "a zero maximum": {"max_qty": Decimal(0)},
    "a negative minimum notional": {"min_notional": Decimal(-1)},
    "a float tick": {"tick": 0.1},
    "an int tick": {"tick": 1},
    "an exponent text": {"tick": "1e-1"},
    "a NaN": {"tick": Decimal("NaN")},
    "a number out of range": {"max_qty": Decimal("1E+40")},
    "a sub type with a control character": {"underlying_sub_types": ("PoW\n",)},
    "a sub type too long": {"underlying_sub_types": ("x" * 65,)},
    "too many sub types": {"underlying_sub_types": ("x",) * 17},
    "an empty control side": {"position_control_side": ""},
    "a negative delivery": {"delivery_ms": -1},
    "a lower-case symbol": {"symbol": "btcusdt"},
    "an unknown field": {"maint_margin_percent": Decimal("2.5")},
}


@pytest.mark.parametrize("name", sorted(SPEC_BREAKS))
def test_a_spec_refuses_a_contradiction_or_a_bad_value(name: str) -> None:
    with pytest.raises(ValidationError):
        make_spec(**SPEC_BREAKS[name])


@pytest.mark.parametrize(
    "change",
    [
        {"contract_size": None},
        {"min_notional": Decimal(5)},
        {"family": ContractFamily.CRYPTO_PERPETUAL},
        {"family": ContractFamily.COIN_M_DELIVERY, "delivery_ms": None},
    ],
)
def test_a_coin_m_spec_refuses_what_belongs_to_usd_m(change: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        make_coin_m_spec(**change)


def test_every_spec_field_is_required_and_the_spec_is_frozen() -> None:
    fields = spec_fields()
    for name in fields:
        partial = {key: value for key, value in fields.items() if key != name}
        with pytest.raises(ValidationError):
            risk_inputs.InstrumentRiskSpec(**partial)
    spec = make_spec()
    with pytest.raises(ValidationError):
        spec.tick = Decimal(1)  # type: ignore[misc]


def test_an_unknown_status_text_is_unknown_and_never_trading() -> None:
    spec = make_spec(status_raw="MAYBE")
    assert spec.status is SymbolStatus.UNKNOWN
    assert not spec.is_trading
    assert not make_spec(status_raw="SETTLING").is_trading


CONTROL_MATRIX: Final = [
    (None, False, False),
    ("NONE", False, False),
    ("LONG", True, False),
    ("SHORT", False, True),
    ("BOTH", True, True),
    ("REDUCE_ONLY", True, True),
]


@pytest.mark.parametrize(("control", "long_blocked", "short_blocked"), CONTROL_MATRIX)
def test_the_position_control_side_blocks_entries_on_its_side(
    control: str | None, *, long_blocked: bool, short_blocked: bool
) -> None:
    spec = make_spec(position_control_side=control)
    assert spec.entry_side_blocked(PositionDirection.LONG) is long_blocked
    assert spec.entry_side_blocked(PositionDirection.SHORT) is short_blocked
    with pytest.raises(ValueError, match="LONG or SHORT"):
        spec.entry_side_blocked(PositionDirection.FLAT)


def test_a_listing_holds_one_venue_and_one_spec_per_symbol() -> None:
    listing = InstrumentRiskListing(
        venue=ContractVenue.USD_M,
        specs=(make_spec(),),
        skipped_symbols=("ETHUSDT",),
        as_of_utc_ns=NOW_UTC_NS,
    )
    assert listing.spec("BTCUSDT") == make_spec()
    assert listing.spec("ETHUSDT") is None
    for specs, skipped, venue in (
        ((make_spec(), make_spec()), (), ContractVenue.USD_M),
        ((make_spec(),), ("BTCUSDT",), ContractVenue.USD_M),
        ((make_coin_m_spec(),), (), ContractVenue.USD_M),
    ):
        with pytest.raises(ValidationError):
            InstrumentRiskListing(
                venue=venue, specs=specs, skipped_symbols=skipped, as_of_utc_ns=NOW_UTC_NS
            )


# --- brackets ------------------------------------------------------------------------------------

PLAN_TIERS: Final = {
    "usd_m_crypto": (
        ("0", "50000", "0.010", "0", 20),
        ("50000", "250000", "0.020", "500", 10),
        ("250000", "1000000", "0.050", "8000", 5),
    ),
    "tradfi": (("0", "25000", "0.050", "0", 10), ("25000", "100000", "0.100", "1250", 5)),
    "coin_m": (("0", "50000", "0.010", "0", 20),),
}
"""Plan section 5, "Synthetic paper brackets": typed from the plan, the one place they are set."""
FAMILY_TABLE: Final = {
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
"""A listing segment that lists each family (the synthetic table is per family and instrument)."""


@pytest.mark.parametrize("family", sorted(FAMILY_TABLE))
def test_the_synthetic_paper_brackets_are_the_plan_numbers(family: ContractFamily) -> None:
    tiers = SYNTHETIC_PAPER_BRACKETS[family]
    assert tuple(
        (tier.floor, tier.cap, tier.maint_margin_ratio, tier.cum, tier.max_leverage)
        for tier in tiers
    ) == tuple(
        (Decimal(floor), Decimal(cap), Decimal(rate), Decimal(cum), leverage)
        for floor, cap, rate, cum, leverage in PLAN_TIERS[FAMILY_TABLE[family]]
    )
    key = InstrumentKey(FAMILY_SEGMENT[family], "ANYUSDT")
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
    assert SYNTHETIC_PAPER_LABEL == LIMIT_LABEL


@pytest.mark.parametrize("family", sorted(FAMILY_TABLE))
def test_each_synthetic_cum_follows_the_derived_continuity(family: ContractFamily) -> None:
    """cum_n = cum_(n-1) + floor_n x (MMR_n - MMR_(n-1)), exactly (plan section 5, DERIVED)."""
    tiers = SYNTHETIC_PAPER_BRACKETS[family]
    assert Fraction(tiers[0].cum) == 0
    for before, after in pairwise(tiers):
        expected = Fraction(before.cum) + Fraction(after.floor) * (
            Fraction(after.maint_margin_ratio) - Fraction(before.maint_margin_ratio)
        )
        assert Fraction(after.cum) == expected


@pytest.mark.parametrize("book", list(RiskBook))
@pytest.mark.parametrize("source", list(BracketSource))
def test_the_bracket_admissibility_matrix(book: RiskBook, source: BracketSource) -> None:
    table = BracketTable(
        symbol="BTCUSDT",
        venue=ContractVenue.USD_M,
        source=source,
        basis=BracketBasis.NOTIONAL,
        tiers=SYNTHETIC_PAPER_BRACKETS[ContractFamily.CRYPTO_PERPETUAL],
        as_of_utc_ns=None if source is BracketSource.SYNTHETIC_PAPER else NOW_UTC_NS,
    )
    expected = not (source is BracketSource.SYNTHETIC_PAPER and book is RiskBook.LIVE)
    assert bracket_admissible(book, table) is expected
    assert (book in SYNTHETIC_BRACKET_BOOKS) is (book is not RiskBook.LIVE)


def _table(
    source: BracketSource,
    as_of: int | None,
    symbol: str = "BTCUSDT",
    venue: ContractVenue = ContractVenue.USD_M,
) -> BracketTable:
    return BracketTable(
        symbol=symbol,
        venue=venue,
        source=source,
        basis=BracketBasis.NOTIONAL,
        tiers=SYNTHETIC_PAPER_BRACKETS[ContractFamily.CRYPTO_PERPETUAL],
        as_of_utc_ns=as_of,
    )


def test_the_best_table_is_admissible_real_newest_and_the_read_wins_a_tie() -> None:
    synthetic = _table(BracketSource.SYNTHETIC_PAPER, None)
    read = _table(BracketSource.SIGNED_READ, NOW_UTC_NS)
    push = _table(BracketSource.CONTRACT_INFO_PUSH, NOW_UTC_NS)
    later_push = _table(BracketSource.CONTRACT_INFO_PUSH, NOW_UTC_NS + 1)
    assert best_bracket_table(RiskBook.LIVE, [synthetic]) is None
    assert best_bracket_table(RiskBook.LIVE, []) is None
    assert best_bracket_table(RiskBook.PAPER, [synthetic]) == synthetic
    assert best_bracket_table(RiskBook.PAPER, [synthetic, read]) == read
    assert best_bracket_table(RiskBook.LIVE, [synthetic, read]) == read
    assert best_bracket_table(RiskBook.LIVE, [push, read]) == read
    assert best_bracket_table(RiskBook.LIVE, [read, push]) == read
    assert best_bracket_table(RiskBook.LIVE, [read, later_push]) == later_push
    with pytest.raises(ValueError, match="one instrument"):
        best_bracket_table(RiskBook.PAPER, [read, _table(BracketSource.SIGNED_READ, 1, "ETHUSDT")])
    bybit = _table(BracketSource.SIGNED_READ, 1, "BTCUSDT", ContractVenue.BYBIT_LINEAR)
    with pytest.raises(ValueError, match="one instrument"):
        best_bracket_table(RiskBook.PAPER, [read, bybit])


def test_public_bracket_reads_keep_truthful_provenance_and_a_real_read_time() -> None:
    table = _table(BracketSource.VENUE_PUBLIC_READ, NOW_UTC_NS, venue=ContractVenue.BYBIT_LINEAR)
    assert table.model_dump(mode="json")["source"] == "VENUE_PUBLIC_READ"
    assert table.source is not BracketSource.SIGNED_READ
    assert BracketTable.model_validate_json(table.model_dump_json()) == table
    with pytest.raises(ValidationError, match="only the synthetic table"):
        _table(BracketSource.VENUE_PUBLIC_READ, None, venue=ContractVenue.BYBIT_LINEAR)


@pytest.mark.parametrize("book", list(RiskBook))
def test_public_bracket_selection_is_newest_then_signed_public_push(book: RiskBook) -> None:
    signed = _table(BracketSource.SIGNED_READ, NOW_UTC_NS)
    public = _table(BracketSource.VENUE_PUBLIC_READ, NOW_UTC_NS)
    push = _table(BracketSource.CONTRACT_INFO_PUSH, NOW_UTC_NS)
    for rows in permutations((signed, public, push)):
        assert best_bracket_table(book, rows) == signed
    assert best_bracket_table(book, (push, public)) == public
    assert best_bracket_table(book, (public, push)) == public
    newer_public = _table(BracketSource.VENUE_PUBLIC_READ, NOW_UTC_NS + 1)
    newer_push = _table(BracketSource.CONTRACT_INFO_PUSH, NOW_UTC_NS + 2)
    assert best_bracket_table(book, (signed, newer_public, push)) == newer_public
    assert best_bracket_table(book, (signed, newer_public, newer_push)) == newer_push


TIER_ARGUMENTS: Final = ("floor", "cap", "maint_margin_ratio", "cum", "max_leverage")


def _tiers(*rows: tuple[str, str, str, str, int]) -> tuple[BracketTier, ...]:
    return tuple(
        BracketTier(
            floor=Decimal(floor),
            cap=Decimal(cap),
            maint_margin_ratio=Decimal(rate),
            cum=Decimal(cum),
            max_leverage=leverage,
        )
        for floor, cap, rate, cum, leverage in rows
    )


@pytest.mark.parametrize(
    ("rows", "source", "as_of"),
    [
        ((("1", "100", "0.01", "0", 20),), BracketSource.SIGNED_READ, 1),
        (
            (("0", "100", "0.01", "0", 20), ("101", "200", "0.02", "1", 10)),
            BracketSource.SIGNED_READ,
            1,
        ),
        (
            (("0", "100", "0.02", "0", 20), ("100", "200", "0.01", "0", 10)),
            BracketSource.SIGNED_READ,
            1,
        ),
        (
            (("0", "100", "0.01", "0", 10), ("100", "200", "0.02", "1", 20)),
            BracketSource.SIGNED_READ,
            1,
        ),
        ((("0", "100", "0.01", "0", 20),), BracketSource.SYNTHETIC_PAPER, 1),
        ((("0", "100", "0.01", "0", 20),), BracketSource.SIGNED_READ, None),
        ((), BracketSource.SIGNED_READ, 1),
    ],
)
def test_a_bracket_table_refuses_holes_falling_rates_rising_leverage_and_bad_moments(
    rows: tuple[tuple[str, str, str, str, int], ...], source: BracketSource, as_of: int | None
) -> None:
    with pytest.raises(ValidationError):
        BracketTable(
            symbol="BTCUSDT",
            venue=ContractVenue.USD_M,
            source=source,
            basis=BracketBasis.NOTIONAL,
            tiers=_tiers(*rows),
            as_of_utc_ns=as_of,
        )


@pytest.mark.parametrize(
    "row",
    [
        ("100", "100", "0.01", "0", 20),
        ("0", "100", "0", "0", 20),
        ("0", "100", "1", "0", 20),
        ("0", "100", "0.01", "-1", 20),
        ("0", "100", "0.01", "0", 0),
        ("0", "100", "0.01", "0", 126),
    ],
)
def test_a_tier_refuses_an_empty_span_a_rate_outside_0_1_and_a_leverage_outside_1_125(
    row: tuple[str, str, str, str, int],
) -> None:
    with pytest.raises(ValidationError):
        _tiers(row)


def test_the_largest_size_of_a_table_is_the_last_cap() -> None:
    xau = InstrumentKey(ContractVenue.USD_M, "XAUUSDT")
    table = synthetic_paper_table(xau, ContractFamily.TRADIFI_PERPETUAL)
    assert table is not None
    assert table.max_size == Decimal(100_000)


# --- liquidity source admissibility (hand-off H-5) -----------------------------------------------


@pytest.mark.parametrize("book", list(RiskBook))
@pytest.mark.parametrize("source", list(LiquiditySource))
def test_the_liquidity_source_admissibility_matrix(book: RiskBook, source: LiquiditySource) -> None:
    proxy = source is LiquiditySource.LIQUIDITY_PROXY
    expected = not proxy or book in {RiskBook.BACKTEST, RiskBook.SIMULATION}
    assert liquidity_input_admissible(book, source) is expected
    assert frozenset({RiskBook.BACKTEST, RiskBook.SIMULATION}) == PROXY_LIQUIDITY_BOOKS


# --- fees and the account ------------------------------------------------------------------------


def test_fee_rates_take_a_rebate_and_refuse_a_whole_or_a_float() -> None:
    assert FeeRates(
        symbol="BTCUSDT",
        venue=ContractVenue.USD_M,
        maker_rate=Decimal("-0.0001"),
        taker_rate=Decimal("0.0005"),
        as_of_utc_ns=0,
    ).maker_rate == Decimal("-0.0001")
    bad_rates: tuple[Any, ...] = (Decimal(1), Decimal(-1), 0.0005)
    for rate in bad_rates:
        with pytest.raises(ValidationError):
            FeeRates(
                symbol="BTCUSDT",
                venue=ContractVenue.USD_M,
                maker_rate=rate,
                taker_rate=Decimal(0),
                as_of_utc_ns=0,
            )
    assert make_fees().taker_rate == Decimal("0.0005")


@pytest.mark.parametrize(
    "change",
    [
        {"isolated_wallet": None},
        {"margin_type": MarginType.CROSSED},
        {"margin_type": MarginType.UNKNOWN},
        {"direction": PositionDirection.FLAT},
        {"quantity": Decimal(0)},
        {"leverage": 0},
        {"trade_ref": "NEW"},
        {"liquidation_price": Decimal(0)},
    ],
)
def test_a_held_position_refuses_a_contradiction(change: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        make_position(**change)


def test_a_crossed_position_has_no_isolated_wallet_and_a_foreign_one_no_trade() -> None:
    crossed = make_position(margin_type=MarginType.CROSSED, isolated_wallet=None, trade_ref=None)
    assert crossed.isolated_wallet is None
    assert make_position(liquidation_price=None, stop_price=None).stop_price is None


def test_an_account_holds_one_pool_per_asset_one_position_per_instrument_and_finds_them() -> None:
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
    ) == (None,) * 3


def test_a_reservation_names_an_intent_id_and_holds_a_positive_margin() -> None:
    assert make_reservation().intent_id == make_intent().intent_id
    for change in ({"intent_id": "ti_short"}, {"margin": Decimal(0)}, {"dispatched": "no"}):
        with pytest.raises(ValidationError):
            make_reservation(**change)


def test_operating_facts_take_none_for_unknown_and_refuse_a_non_bool() -> None:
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
        make_venue_operating(unknown_position_symbols=("BTCUSDT", "BTCUSDT"))


# --- market facts --------------------------------------------------------------------------------


def test_the_quality_projection_keeps_the_verdict_verbatim() -> None:
    global_verdict = make_global()
    stale = symbol_verdict(states={InputKind.MARK: DataState.STALE}, global_verdict=global_verdict)
    projected = SymbolQuality.of(stale, venue=ContractVenue.USD_M, as_of_utc_ns=NOW_UTC_NS)
    assert (projected.state, projected.gate_open, projected.ntc_codes) == (
        stale.state,
        stale.gate_open,
        stale.ntc_codes,
    )
    assert projected.state is DataState.STALE
    assert NoTradeCode.STALE_MARKET_DATA in projected.ntc_codes
    assert not projected.gate_open
    forged = dataclasses.replace(stale, gate_open=True)
    forged_quality = SymbolQuality.of(forged, venue=ContractVenue.USD_M, as_of_utc_ns=NOW_UTC_NS)
    assert forged_quality.gate_open  # recorded, never trusted
    degraded = make_global(verdict(InputKind.LATENCY, DataState.LAGGING))
    projected_global = GlobalQuality.of(degraded, as_of_utc_ns=NOW_UTC_NS)
    assert projected_global.state is degraded.state is GlobalState.DEGRADED
    assert projected_global.ntc_codes == degraded.ntc_codes


@pytest.mark.parametrize(
    "change",
    [
        {"bar_count": 0},
        {"first_open_ms": None},
        {"first_open_ms": 1_791_612_000_001},
        {"first_open_ms": 1_791_619_200_000},
        {"gap_count": -1},
        {"timeframe": "7m"},
    ],
)
def test_a_series_completeness_refuses_what_no_store_could_report(change: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        make_series(**change)


def test_a_series_is_complete_only_with_bars_no_gap_and_a_whole_history() -> None:
    assert make_series().complete
    assert not make_series(gap_count=1).complete
    assert not make_series(incomplete=True).complete
    empty = make_series(bar_count=0, first_open_ms=None, last_open_ms=None)
    assert not empty.complete
    assert make_series(timeframe=Timeframe.D1, first_open_ms=0, last_open_ms=86_400_000).complete


def test_the_spread_of_the_captured_touch_is_exact_and_the_comparison_has_no_rounding() -> None:
    top = make_top()
    bid, ask = Fraction(top.best_bid), Fraction(top.best_ask)
    assert Fraction(top.mid_price) == (bid + ask) / 2
    oracle = (ask - bid) / ((ask + bid) / 2) * 10_000
    assert abs(Fraction(top.spread_bps) - oracle) < Fraction(1, 10**150)
    exact = TopSample(best_bid=Decimal("9992.5"), best_ask=Decimal("10007.5"), as_of_utc_ns=0)
    assert exact.spread_bps == Decimal(15)
    assert not exact.spread_above(Decimal(15))
    assert exact.spread_above(Decimal("14.999999999999999999999999999999"))
    with localcontext(HOSTILE):
        assert exact.spread_bps == Decimal(15)
        assert not exact.spread_above(Decimal(15))
        assert top.mid_price == Decimal("82784.35")
    for bid_text, ask_text in (("100", "100"), ("101", "100")):
        with pytest.raises(ValidationError):
            TopSample(best_bid=Decimal(bid_text), best_ask=Decimal(ask_text), as_of_utc_ns=0)


@pytest.mark.parametrize("operation", ["comparison", "display"])
def test_spread_uses_explicit_context_with_hostile_exponent_and_traps(operation: str) -> None:
    top = TopSample(best_bid=Decimal("9992.5"), best_ask=Decimal("10007.5"), as_of_utc_ns=0)
    bid, ask = Fraction(top.best_bid), Fraction(top.best_ask)
    oracle = (ask - bid) * 20_000 / (ask + bid)
    assert oracle == 15
    limits = (
        Decimal("14.999999999999999999999999999999"),
        Decimal(15),
        Decimal("15.000000000000000000000000000001"),
    )
    hostile = Context(prec=2, Emin=-1, Emax=1)
    for signal in hostile.traps:
        hostile.traps[signal] = True
    with localcontext(hostile):
        if operation == "display":
            assert Fraction(top.spread_bps) == oracle
        else:
            for limit in limits:
                assert top.spread_above(limit) is (oracle > Fraction(limit))


def _band_oracle(
    bids: list[tuple[Decimal, Decimal]],
    asks: list[tuple[Decimal, Decimal]],
    band: Decimal,
    size: Decimal | None,
) -> tuple[Fraction, Fraction, Fraction, Fraction]:
    mid = (Fraction(bids[0][0]) + Fraction(asks[0][0])) / 2
    lower, upper = mid * (1 - Fraction(band)), mid * (1 + Fraction(band))
    inside_bids = [(Fraction(p), Fraction(q)) for p, q in bids if Fraction(p) >= lower]
    inside_asks = [(Fraction(p), Fraction(q)) for p, q in asks if Fraction(p) <= upper]

    def notional(rows: list[tuple[Fraction, Fraction]]) -> Fraction:
        return sum(
            (q * Fraction(size) if size is not None else p * q for p, q in rows), Fraction(0)
        )

    return (
        sum((q for _, q in inside_bids), Fraction(0)),
        sum((q for _, q in inside_asks), Fraction(0)),
        notional(inside_bids),
        notional(inside_asks),
    )


@pytest.mark.parametrize(
    ("name", "symbol", "size", "whole"),
    [
        ("depth_btcusdt_l100.json", "BTCUSDT", None, False),
        ("depth_naverusdt_thin_l1000.json", "NAVERUSDT", None, True),
        ("depth_btcusd_perp_l5.json", "BTCUSD_PERP", Decimal(100), False),
    ],
)
def test_the_depth_in_the_band_of_a_captured_book_matches_a_fraction_oracle(
    name: str, symbol: str, size: Decimal | None, *, whole: bool
) -> None:
    body = decoded(name)
    bids, asks = levels(body["bids"]), levels(body["asks"])
    with localcontext(HOSTILE):
        sample = depth_sample(
            symbol,
            NOW_UTC_NS,
            bids,
            asks,
            bids_whole=whole,
            asks_whole=whole,
            band_fraction=DEPTH_BAND_FRACTION,
            contract_size=size,
            contract_value=None,
        )
    assert sample is not None
    bid_qty, ask_qty, bid_notional, ask_notional = _band_oracle(
        bids, asks, DEPTH_BAND_FRACTION, size
    )
    assert (Fraction(sample.bid_quantity), Fraction(sample.ask_quantity)) == (bid_qty, ask_qty)
    assert (Fraction(sample.bid_notional), Fraction(sample.ask_notional)) == (
        bid_notional,
        ask_notional,
    )
    assert (sample.best_bid, sample.best_ask) == (bids[0][0], asks[0][0])
    reaches_edge_bid = Fraction(bids[-1][0]) < (
        (Fraction(bids[0][0]) + Fraction(asks[0][0])) / 2 * (1 - Fraction(DEPTH_BAND_FRACTION))
    )
    assert sample.bid_complete is (whole or reaches_edge_bid)
    assert sample.band_fraction == DEPTH_BAND_FRACTION


def test_the_captured_btcusdt_book_of_100_levels_does_not_reach_the_band() -> None:
    body = decoded("depth_btcusdt_l100.json")
    sample = depth_sample(
        "BTCUSDT",
        NOW_UTC_NS,
        levels(body["bids"]),
        levels(body["asks"]),
        bids_whole=False,
        asks_whole=False,
        band_fraction=DEPTH_BAND_FRACTION,
        contract_size=None,
        contract_value=None,
    )
    assert sample is not None
    assert not sample.bid_complete
    assert not sample.ask_complete
    assert sample.bid_quantity == sum((q for _, q in levels(body["bids"])), Decimal(0))


def test_a_side_reaching_past_the_band_is_complete_without_being_whole() -> None:
    sample = depth_sample(
        "BTCUSDT",
        NOW_UTC_NS,
        [(Decimal(100), Decimal(1)), (Decimal("99.4"), Decimal(2))],
        [(Decimal(101), Decimal(1)), (Decimal("101.6"), Decimal(3))],
        bids_whole=False,
        asks_whole=False,
        band_fraction=DEPTH_BAND_FRACTION,
        contract_size=None,
        contract_value=None,
    )
    assert sample is not None
    assert (sample.bid_quantity, sample.ask_quantity) == (Decimal(1), Decimal(1))
    assert (sample.bid_notional, sample.ask_notional) == (Decimal(100), Decimal(101))
    assert sample.bid_complete
    assert sample.ask_complete


@pytest.mark.parametrize(
    ("bids", "asks"),
    [
        ([], [(Decimal(101), Decimal(1))]),
        ([(Decimal(100), Decimal(1))], []),
        ([(Decimal(101), Decimal(1))], [(Decimal(101), Decimal(1))]),
        ([(Decimal(102), Decimal(1))], [(Decimal(101), Decimal(1))]),
    ],
)
def test_an_empty_side_or_a_crossed_book_has_no_depth(
    bids: list[tuple[Decimal, Decimal]], asks: list[tuple[Decimal, Decimal]]
) -> None:
    assert (
        depth_sample(
            "BTCUSDT",
            NOW_UTC_NS,
            bids,
            asks,
            bids_whole=True,
            asks_whole=True,
            band_fraction=DEPTH_BAND_FRACTION,
            contract_size=None,
            contract_value=None,
        )
        is None
    )


@pytest.mark.parametrize(
    ("bids", "band", "size"),
    [
        ([(Decimal(99), Decimal(1)), (Decimal(100), Decimal(1))], DEPTH_BAND_FRACTION, None),
        ([(Decimal(100), Decimal(0))], DEPTH_BAND_FRACTION, None),
        ([(Decimal(100), 1.0)], DEPTH_BAND_FRACTION, None),
        ([(Decimal("NaN"), Decimal(1))], DEPTH_BAND_FRACTION, None),
        ([(Decimal(100), Decimal(1))], Decimal(0), None),
        ([(Decimal(100), Decimal(1))], Decimal(1), None),
        ([(Decimal(100), Decimal(1))], 0.005, None),
        ([(Decimal(100), Decimal(1))], DEPTH_BAND_FRACTION, Decimal(0)),
    ],
)
def test_bad_levels_a_bad_band_or_a_bad_contract_size_are_refused(
    bids: list[tuple[Any, Any]], band: Any, size: Any
) -> None:
    with pytest.raises(ValueError, match=r"best first|band|contract size"):
        depth_sample(
            "BTCUSDT",
            NOW_UTC_NS,
            bids,
            [(Decimal(101), Decimal(1))],
            bids_whole=True,
            asks_whole=True,
            band_fraction=band,
            contract_size=size,
            contract_value=None,
        )


def test_liquidity_facts_hold_the_depth_of_their_own_symbol() -> None:
    assert make_liquidity().depth == make_depth()
    with pytest.raises(ValidationError):
        make_liquidity(depth=make_depth("ETHUSDT"))
    impact = PriceImpact(
        fraction_per_million_notional=Decimal("0.0012"), window_s=60, as_of_utc_ns=0
    )
    assert make_liquidity(impact=impact).impact == impact
    with pytest.raises(ValidationError):
        PriceImpact(fraction_per_million_notional=Decimal(-1), window_s=60, as_of_utc_ns=0)


def _segment(start: int, end: int, kind: SessionType = SessionType.REGULAR) -> SessionSegment:
    return SessionSegment(group=SessionGroup.EQUITY, session_type=kind, start_ms=start, end_ms=end)


def test_sessions_find_the_one_segment_and_refuse_ambiguity() -> None:
    first = _segment(0, 100)
    closed = _segment(100, 200, SessionType.NO_TRADING)
    assert session_at((first, closed), 99) == first
    assert session_at((first, closed), 100) == closed
    assert closed.is_no_trading
    assert not first.is_no_trading
    assert session_at((first, closed), 200) is None
    assert session_at((first, _segment(50, 150)), 60) is None
    for start, end, group in ((10, 10, SessionGroup.EQUITY), (0, 1, SessionGroup.NONE)):
        with pytest.raises(ValidationError):
            SessionSegment(
                group=group, session_type=SessionType.REGULAR, start_ms=start, end_ms=end
            )


def test_market_facts_belong_to_one_symbol_with_paired_moments_and_ordered_sessions() -> None:
    facts = make_market(sessions=(_segment(0, 100), _segment(100, 200)), sessions_as_of_utc_ns=1)
    assert facts.sessions is not None
    flag = IntegrityFact(symbol="BTCUSDT", flagged=True, as_of_utc_ns=NOW_UTC_NS)
    assert make_market(integrity=flag).integrity == flag
    for change in (
        {"quality": make_market("ETHUSDT").quality},
        {"quality": make_market("BTCUSDT", ContractVenue.BYBIT_LINEAR).quality},
        {"liquidity": make_liquidity("ETHUSDT")},
        {"series": make_series("ETHUSDT")},
        {"integrity": IntegrityFact(symbol="ETHUSDT", flagged=False, as_of_utc_ns=0)},
        {"last_price_as_of_utc_ns": None},
        {"sessions": (), "sessions_as_of_utc_ns": None},
        {"sessions": (_segment(100, 200), _segment(0, 100)), "sessions_as_of_utc_ns": 1},
        {
            "sessions": (
                _segment(0, 100),
                SessionSegment(
                    group=SessionGroup.FX,
                    session_type=SessionType.REGULAR,
                    start_ms=100,
                    end_ms=200,
                ),
            ),
            "sessions_as_of_utc_ns": 1,
        },
    ):
        with pytest.raises(ValidationError):
            make_market(**change)


def test_an_outcome_closes_after_it_opens_and_only_a_negative_r_is_a_loss() -> None:
    assert make_outcome().is_loss
    assert not make_outcome(r_net=Decimal(0)).is_loss
    assert not make_outcome(r_net=Decimal("0.5")).is_loss
    with pytest.raises(ValidationError):
        make_outcome(closed_utc_ns=0)
    with pytest.raises(ValidationError):
        make_outcome(trade_ref="NEW")


def test_a_live_authorization_binds_a_hash_and_a_stage() -> None:
    authorization = LiveAuthorization(
        confirmation_id="cnf-1",
        limit_set_hash=make_limits().content_hash,
        stage=LiveStage.CONTROLLED,
        confirmed_utc_ns=NOW_UTC_NS,
    )
    assert authorization.limit_set_hash == make_limits().content_hash
    with pytest.raises(ValidationError):
        LiveAuthorization(
            confirmation_id="cnf-1",
            limit_set_hash="not a hash",
            stage=LiveStage.FULL,
            confirmed_utc_ns=0,
        )


# --- the whole input -----------------------------------------------------------------------------


def test_the_inputs_find_each_instrument_and_hash_as_plain_data() -> None:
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
    assert inputs.venue_authorization(VenueId.BINANCE) is None
    digest = content_hash(inputs)
    assert digest == content_hash(make_inputs())
    assert digest != content_hash(make_inputs(now_utc_ns=NOW_UTC_NS + 1))
    assert type(inputs).model_validate(inputs.model_dump()) == inputs


def test_the_inputs_hold_one_entry_per_instrument_and_only_their_own_book() -> None:
    table = synthetic_paper_table(BTC_USD_M, ContractFamily.CRYPTO_PERPETUAL)
    for change in (
        {"instruments": (make_spec(), make_spec())},
        {"markets": (make_market(), make_market())},
        {"fees": (make_fees(), make_fees())},
        {"brackets": (table, table)},
        {"reservations": (make_reservation(), make_reservation())},
        {"reservations": (make_reservation(book=RiskBook.LIVE),)},
        {"outcomes": (make_outcome(), make_outcome())},
        {"outcomes": (make_outcome(book=RiskBook.SIMULATION),)},
        {"now_utc_ns": 1.0},
        {"accounts": "flat"},
        {"accounts": None},
    ):
        with pytest.raises(ValidationError):
            make_inputs(**change)
    assert make_inputs(accounts=()).account(VenueId.BINANCE) is None


INPUT_MODELS: Final = tuple(
    item
    for item in vars(risk_inputs).values()
    if isinstance(item, type)
    and issubclass(item, BaseModel)
    and item.__module__ == risk_inputs.__name__
    and not item.__name__.startswith("_")
)
LEGACY_NONE_FIELDS: Final = frozenset(
    {
        ("AccountModes", "unified_wallet"),
        ("AccountModes", "pnl_usd_symbols"),
        ("AccountState", "settlement_pool"),
        ("RiskInputs", "settlement"),
        ("RiskInputs", "basis"),
        ("RiskInputs", "settlement_history"),
        # P5 E15: no native PAPER source is omitted, so every P4 input and record keeps its bytes
        # (risk_inputs LEGACY BYTES; P4 PLAN MVP-7 and AMENDMENT FV "goldens stay byte-identical")
        ("RiskInputs", "native_paper"),
        # V2 omits absent recheck DATA; no original reservation is synthesized.
        ("NativePaperSourceV2", "recheck"),
    }
)
"""KR1/KR12's and P5 E15's exact legacy-byte exceptions: absent is UNKNOWN and omitted, never a
safe value."""


def test_no_input_field_has_a_default_or_a_float() -> None:
    assert len(INPUT_MODELS) >= 25
    seen_legacy: set[tuple[str, str]] = set()
    for model in INPUT_MODELS:
        for name, info in model.model_fields.items():
            field = (model.__name__, name)
            if field in LEGACY_NONE_FIELDS:
                seen_legacy.add(field)
                assert not info.is_required(), field
                assert info.default is None, field
                assert info.exclude_if is not None, field
                assert info.exclude_if(None) is True, field
                for present in (False, (), object()):
                    assert info.exclude_if(present) is False, field
            elif field == ("RiskInputs", "realized_results"):
                assert not info.is_required(), field
                assert info.default == (), field
            else:
                assert info.is_required(), f"{model.__name__}.{name}"
            assert "float" not in repr(info.annotation), f"{model.__name__}.{name}"
        assert model.model_config.get("frozen") is True
        assert model.model_config.get("extra") == "forbid"
    assert seen_legacy == LEGACY_NONE_FIELDS


def test_the_input_fields_of_the_example_cover_every_field_of_the_inputs() -> None:
    legacy_none = {name for model, name in LEGACY_NONE_FIELDS if model == "RiskInputs"}
    omitted = legacy_none | {"realized_results"}
    assert set(input_fields()) == set(risk_inputs.RiskInputs.model_fields) - omitted
    inputs = make_inputs()
    assert all(getattr(inputs, name) is None for name in legacy_none)
    assert inputs.realized_results == ()
    wire = inputs.model_dump(mode="json")
    assert not omitted & wire.keys()
    assert make_inputs(realized_results=()).model_dump(mode="json") == wire

    closed = risk_inputs.RealizedResult(
        event_id="closed-example",
        book=RiskBook.PAPER,
        venue=VenueId.BINANCE,
        at_ns=NOW_UTC_NS,
        pnl_net=Decimal(-2),
    )
    supplied = make_inputs(realized_results=(closed,))
    assert supplied.realized_results == (closed,)
    assert supplied.model_dump(mode="json")["realized_results"] == [
        {
            "event_id": "closed-example",
            "book": "PAPER",
            "venue": "BINANCE",
            "at_ns": NOW_UTC_NS,
            "pnl_net": "-2",
        }
    ]


# --- the ports and their fakes -------------------------------------------------------------------

FAKES: Final[tuple[tuple[type, object], ...]] = (
    (AccountReader, FakeAccountReader()),
    (InstrumentSource, FakeInstrumentSource()),
    (BracketReader, FakeBracketReader()),
    (FeeSource, FakeFeeSource()),
    (CandleReader, FakeCandleReader()),
    (DepthSource, FakeDepthSource()),
    (SessionCalendar, FakeSessionCalendar()),
    (OutcomeReader, FakeOutcomeReader()),
    (IntegritySource, FakeIntegritySource()),
    (RiskStore, MemoryRiskStore()),
    (AuditSink, MemoryAuditSink()),
)


def _protocol_methods(protocol: type) -> list[str]:
    return [
        name
        for name, member in vars(protocol).items()
        if inspect.isfunction(member) and not name.startswith("_")
    ]


@pytest.mark.parametrize(("protocol", "fake"), FAKES, ids=[p.__name__ for p, _ in FAKES])
def test_each_fake_satisfies_its_protocol_with_the_same_parameters(
    protocol: type, fake: object
) -> None:
    assert isinstance(fake, protocol)
    methods = _protocol_methods(protocol)
    assert methods
    for name in methods:
        wanted = inspect.signature(getattr(protocol, name))
        found = inspect.signature(getattr(type(fake), name))
        assert list(found.parameters) == list(wanted.parameters), name
        coroutine = inspect.iscoroutinefunction(getattr(protocol, name))
        assert inspect.iscoroutinefunction(getattr(type(fake), name)) is coroutine, name


def test_the_fakes_satisfy_the_protocols_for_mypy_and_answer_what_they_hold() -> None:
    account: AccountReader = FakeAccountReader({(RiskBook.PAPER, VenueId.BINANCE): make_account()})
    instruments: InstrumentSource = FakeInstrumentSource([make_spec()])
    table = synthetic_paper_table(BTC_USD_M, ContractFamily.CRYPTO_PERPETUAL)
    assert table is not None
    brackets: BracketReader = FakeBracketReader([table])
    fees: FeeSource = FakeFeeSource([make_fees()])
    candles: CandleReader = FakeCandleReader(series={(BTC_USD_M, Timeframe.H1): make_series()})
    depth = FakeDepthSource({BTC_USD_M: make_depth()})
    depth_port: DepthSource = depth
    calendar: SessionCalendar = FakeSessionCalendar({SessionGroup.EQUITY: (_segment(0, 1),)}, 5)
    outcomes: OutcomeReader = FakeOutcomeReader([make_outcome()])
    integrity: IntegritySource = FakeIntegritySource()
    bybit_btc = InstrumentKey(ContractVenue.BYBIT_LINEAR, "BTCUSDT")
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
    assert run(lambda: depth_port.depth(BTC_USD_M)) == make_depth()
    assert depth.calls == 1
    assert calendar.segments(SessionGroup.EQUITY) == (_segment(0, 1),)
    assert calendar.segments(SessionGroup.FX) is None
    assert calendar.as_of_utc_ns() == 5
    assert outcomes.outcomes(RiskBook.PAPER) == (make_outcome(),)
    assert outcomes.outcomes(RiskBook.LIVE) == ()
    assert integrity.integrity(BTC_USD_M) is None


def _limit_record(prev_hash: str, at_utc_ns: int) -> RiskLimitSetRecord:
    limits = make_limits()
    return RiskLimitSetRecord(
        record_kind=RecordKind.RISK_LIMIT_SET,
        prev_hash=prev_hash,
        at_utc_ns=at_utc_ns,
        limit_set_hash=limits.content_hash,
        limit_set=limits.to_record(),
    )


def test_the_memory_audit_sink_keeps_a_verified_chain_and_refuses_a_broken_link() -> None:
    sink: AuditSink = MemoryAuditSink()
    assert sink.head_hash() == GENESIS_HASH
    first = _limit_record(GENESIS_HASH, 1).sealed()
    sink.append(first)
    second = _limit_record(first.record_hash, 2).sealed()
    sink.append(second)
    assert sink.head_hash() == second.record_hash
    assert isinstance(sink, MemoryAuditSink)
    verify_chain(sink.records)
    with pytest.raises(AuditWriteError):
        sink.append(_limit_record(GENESIS_HASH, 3).sealed())
    with pytest.raises(AuditWriteError):
        sink.append(_limit_record(second.record_hash, 3))
    failing = MemoryAuditSink(failing=True)
    with pytest.raises(AuditWriteError):
        failing.append(_limit_record(GENESIS_HASH, 1).sealed())
    assert len(sink.records) == 2


def test_the_memory_store_is_not_durable_and_fails_when_told() -> None:
    store: RiskStore = MemoryRiskStore()
    assert not store.is_durable()
    assert store.load(RiskBook.PAPER) is None
    store.save(RiskBook.PAPER, {"v": 1})
    assert store.load(RiskBook.PAPER) == {"v": 1}
    assert store.scenario_set(HASH_A) is None
    failing = MemoryRiskStore(failing=True)
    with pytest.raises(RiskStoreError):
        failing.load(RiskBook.PAPER)
    with pytest.raises(RiskStoreError):
        failing.save(RiskBook.PAPER, {})


# --- the gate's answer ---------------------------------------------------------------------------


def _rejected_verdict(**overrides: Any) -> RiskVerdict:
    fields = verdict_fields(
        decision=VerdictDecision.REJECTED,
        reason_codes=(RiskCode.LIMIT_DRAWDOWN,),
        approved_quantity=None,
        approved_notional_usd=None,
        approved_notional_fraction=None,
        effective_leverage=None,
        margin_type=None,
        margin_asset=None,
        valid_until_utc_ns=None,
        reservation_id=None,
    )
    fields.update(overrides)
    return RiskVerdict(**fields)


def test_an_approved_entry_carries_the_approval_of_its_own_verdict() -> None:
    answer = GateAnswer(verdict=make_verdict(), approval=make_approval())
    assert answer.approval is not None
    assert answer.approval.verdict_hash == answer.verdict.verdict_hash
    with pytest.raises(ValidationError, match="exactly with an approved entry"):
        GateAnswer(verdict=make_verdict(), approval=None)


def test_a_dry_run_a_rejection_never_carry_an_approval() -> None:
    dry = make_verdict(dry_run=True, reservation_id=None)
    assert GateAnswer(verdict=dry, approval=None).approval is None
    with pytest.raises(ValidationError):
        GateAnswer(
            verdict=dry, approval=make_approval(reservation_id=None, verdict_hash=dry.verdict_hash)
        )
    rejected = _rejected_verdict()
    assert GateAnswer(verdict=rejected, approval=None).verdict.decision is VerdictDecision.REJECTED
    with pytest.raises(ValidationError):
        GateAnswer(verdict=rejected, approval=make_approval())


@pytest.mark.parametrize(
    "change",
    [
        {"verdict_hash": HASH_A},
        {"reservation_id": "rsv-2"},
        {"valid_until_utc_ns": NOW_UTC_NS},
        {"book": RiskBook.SIMULATION},
    ],
)
def test_an_approval_of_another_verdict_is_refused(change: dict[str, Any]) -> None:
    with pytest.raises(ValidationError, match="another verdict"):
        GateAnswer(verdict=make_verdict(), approval=make_approval(**change))


def test_the_fake_gate_satisfies_the_gate_protocol() -> None:
    answer = GateAnswer(verdict=make_verdict(), approval=make_approval())
    feasible = FeasibilityAnswer.of(make_verdict())
    gate: RiskGate = FakeRiskGate(answer, feasible)
    assert isinstance(gate, RiskGate)
    for name in _protocol_methods(RiskGate):
        assert inspect.iscoroutinefunction(getattr(RiskGate, name))
        assert list(inspect.signature(getattr(FakeRiskGate, name)).parameters) == list(
            inspect.signature(getattr(RiskGate, name)).parameters
        )
    intent = make_intent()
    assert run(lambda: gate.evaluate(intent)) == answer
    assert run(lambda: gate.dry_run(intent)) == answer
    assert run(lambda: gate.recheck(intent, answer)) == answer
    assert run(lambda: gate.feasibility(intent)) == feasible
