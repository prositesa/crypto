"""The coin map (multi-venue plan .cache/mv-design/PLAN.md, task MV2; trader_domain.coin_map).

One coin on two venues is one bet, so the map must never split a token by its name: a
multiplier counts only when price confirms it, a cross-venue name match only after enough reads,
and a coin Binance does not list is checked against every Binance coin for an alias. The cases of
the plan's check K8 run on the LIVE listings of 2026-10-15 (tests/unit/venues/data, README there);
the arithmetic is checked against exact Fraction oracles.
"""

from collections import Counter
from dataclasses import replace
from decimal import ROUND_DOWN, ROUND_HALF_EVEN, ROUND_UP, Decimal, localcontext
from fractions import Fraction
from itertools import pairwise
from typing import Final

import pytest
from hypothesis import assume, given, settings
from hypothesis import strategies as st

from tests.unit.venues.coin_support import (
    AS_OF_MS,
    BYBIT,
    COIN_M,
    OKX,
    POLICY,
    READ_1_MS,
    READ_2_MS,
    SERIES_START_MS,
    USD_M,
    binance_listings,
    bybit_listings,
    bybit_mark,
    key,
    listing,
    live_listing,
    live_listings,
    okx_last,
    okx_listings,
    read,
    series,
    shadow,
    two_reads,
    walk,
)
from trader_domain import coin_map
from trader_domain.coin_map import (
    ALIAS_BARS,
    MAX_PRICE_DEV,
    MINUTE_MS,
    MULTIPLIER_POWERS,
    CoinEntry,
    CoinListing,
    CoinMap,
    CoinMapPolicy,
    CoinName,
    MarkRead,
    MatchReason,
    MatchState,
    MinuteCloses,
    alias_candidates,
    build_coin_map,
    bybit_special_treatment,
    bybit_underlying,
    gold_rwa_coin,
    near_power_of_ten,
    okx_underlying,
    parse_coin,
    returns_correlated,
)
from trader_domain.contract_family import (
    ContractFamily,
    ContractRecord,
    ContractVenue,
    UnderlyingKind,
)
from trader_domain.venues import InstrumentKey, VenueId, venue_of

NO_SERIES: Final[tuple[MinuteCloses, ...]] = ()

# Binance marks: no Binance mark of the moment of tickers_mv2.json was captured, so the Binance
# side of these cases is SYNTHETIC, written next to the LIVE Bybit and OKX prices.
SYNTHETIC_BINANCE: Final = {
    "1000SHIBUSDT": "0.005130",
    "QNTUSDT": "206.40",
    "BBUSDT": "0.008630",
    "PUMPUSDT": "0.004590",
    "BTCUSDT": "82250.0",
    "ETHUSDT": "2454.0",
}


def build(
    listings: tuple[CoinListing, ...] | list[CoinListing],
    reads: tuple[MarkRead, ...] | list[MarkRead] = (),
    bars: tuple[MinuteCloses, ...] | list[MinuteCloses] = NO_SERIES,
    policy: CoinMapPolicy = POLICY,
) -> CoinMap:
    return build_coin_map(listings, reads, bars, policy, AS_OF_MS)


def state(cmap: CoinMap, segment: ContractVenue, symbol: str) -> tuple[MatchState, MatchReason]:
    entry = cmap.entry(key(segment, symbol))
    assert entry is not None
    return entry.match, entry.reason


# --- the grammar of the coin field ------------------------------------------------------------


@pytest.mark.parametrize(
    ("text", "coin", "multiplier"),
    [
        ("1000PEPE", "PEPE", 1000),
        ("SHIB1000", "SHIB", 1000),
        ("1000000MOG", "MOG", 1_000_000),
        ("1MBABYDOGE", "BABYDOGE", 1_000_000),
        ("10000SATS", "SATS", 10_000),
        ("100000X", "X", 100_000),
        ("PEPE100", "PEPE", 100),
        ("WIF10", "WIF", 10),
        ("1000X", "X", 1000),
        ("BTC", "BTC", 1),
        ("1INCH", "1INCH", 1),
        ("API3", "API3", 1),
        ("HK1810", "HK1810", 1),
        ("0G", "0G", 1),
        ("4", "4", 1),
        ("1000", "1000", 1),
        ("BROCCOLI714", "BROCCOLI714", 1),
        ("币安人生", "币安人生", 1),
    ],
)
def test_the_grammar_reads_a_prefix_or_a_suffix_power_of_ten(
    text: str, coin: str, multiplier: int
) -> None:
    assert parse_coin(text) == CoinName(coin, multiplier)


@pytest.mark.parametrize("text", ["10X10", "1000AB1000", "1MX10"])
def test_a_field_that_reads_both_ways_names_no_coin(text: str) -> None:
    assert parse_coin(text) is None


@pytest.mark.parametrize("text", ["", "btc", "BTC-USDT", "A" * 21, "BTC USDT", 7, None])
def test_a_field_that_is_not_a_coin_names_no_coin(text: object) -> None:
    assert parse_coin(text) is None  # type: ignore[arg-type]


def test_the_grammar_is_closed() -> None:
    assert MULTIPLIER_POWERS == (1_000_000, 100_000, 10_000, 1_000, 100, 10)
    assert coin_map.MULTIPLIER_PREFIX_MILLION == "1M"
    assert parse_coin("200PEPE") == CoinName("200PEPE", 1)
    assert parse_coin("KODEX200") == CoinName("KODEX200", 1)


LIVE_REASONS_WITHOUT_READS: Final[Counter[tuple[VenueId, MatchReason]]] = Counter(
    {
        (VenueId.BINANCE, MatchReason.REFERENCE): 745,
        (VenueId.BINANCE, MatchReason.SAME_VENUE_FIELD): 78,
        (VenueId.BINANCE, MatchReason.NO_REFERENCE): 122,
        (VenueId.BINANCE, MatchReason.AWAITING_CONFIRMATION): 12,
        (VenueId.BYBIT, MatchReason.REFERENCE): 8,
        # XAUTUSDT and PAXGUSDT are NOT_CLASSIFIED by the gold RWA row (H-FV8), not awaiting
        (VenueId.BYBIT, MatchReason.AWAITING_CONFIRMATION): 465,
        (VenueId.BYBIT, MatchReason.ALIAS_UNCHECKED): 46,
        (VenueId.BYBIT, MatchReason.NOT_CLASSIFIED): 279,
        (VenueId.OKX, MatchReason.REFERENCE): 4,
        (VenueId.OKX, MatchReason.AWAITING_CONFIRMATION): 263,
        (VenueId.OKX, MatchReason.ALIAS_UNCHECKED): 19,
        (VenueId.OKX, MatchReason.NOT_CLASSIFIED): 199,
    }
)
"""Every LIVE entry's venue and reason when the map is built without a single price read."""
LIVE_TRADFI_ENTRIES: Final = 221
"""The LIVE entries whose underlying is a TradFi asset (Binance TradFi perpetuals)."""

LIVE_MULTIPLIERS: Final = {
    key(USD_M, "1000SHIBUSDT"): ("SHIB", 1000),
    key(USD_M, "1000XECUSDT"): ("XEC", 1000),
    key(USD_M, "1000LUNCUSDT"): ("LUNC", 1000),
    key(USD_M, "1000PEPEUSDT"): ("PEPE", 1000),
    key(USD_M, "1000FLOKIUSDT"): ("FLOKI", 1000),
    key(USD_M, "1000BONKUSDT"): ("BONK", 1000),
    key(USD_M, "1000SATSUSDT"): ("SATS", 1000),
    key(USD_M, "1000RATSUSDT"): ("RATS", 1000),
    key(USD_M, "1000PEPEUSDC"): ("PEPE", 1000),
    key(USD_M, "1000SHIBUSDC"): ("SHIB", 1000),
    key(USD_M, "1000BONKUSDC"): ("BONK", 1000),
    key(USD_M, "1MBABYDOGEUSDT"): ("BABYDOGE", 1_000_000),
    key(USD_M, "1000CATUSDT"): ("CAT", 1000),
    key(USD_M, "1000000MOGUSDT"): ("MOG", 1_000_000),
    key(USD_M, "1000XUSDT"): ("X", 1000),
    key(USD_M, "1000CHEEMSUSDT"): ("CHEEMS", 1000),
    key(USD_M, "1000WHYUSDT"): ("WHY", 1000),
    key(USD_M, "1000000BOBUSDT"): ("BOB", 1_000_000),
    key(BYBIT, "1000000BABYDOGEUSDT"): ("BABYDOGE", 1_000_000),
    key(BYBIT, "1000000MOGUSDT"): ("MOG", 1_000_000),
    key(BYBIT, "10000NEXUSDT"): ("NEX", 10_000),
    key(BYBIT, "10000SATSUSDT"): ("SATS", 10_000),
    key(BYBIT, "1000BONKUSDT"): ("BONK", 1000),
    key(BYBIT, "1000BTTUSDT"): ("BTT", 1000),
    key(BYBIT, "1000CATUSDT"): ("CAT", 1000),
    key(BYBIT, "1000FLOKIUSDT"): ("FLOKI", 1000),
    key(BYBIT, "1000LUNCUSDT"): ("LUNC", 1000),
    key(BYBIT, "1000NEIROCTOUSDT"): ("NEIROCTO", 1000),
    key(BYBIT, "1000PEPEUSDT"): ("PEPE", 1000),
    key(BYBIT, "1000RATSUSDT"): ("RATS", 1000),
    key(BYBIT, "1000TAGUSDT"): ("TAG", 1000),
    key(BYBIT, "1000TOSHIUSDT"): ("TOSHI", 1000),
    key(BYBIT, "1000TURBOUSDT"): ("TURBO", 1000),
    key(BYBIT, "1000XECUSDT"): ("XEC", 1000),
    key(BYBIT, "SHIB1000USDT"): ("SHIB", 1000),
    key(OKX, "H100-USDT-SWAP"): ("H", 100),
    key(OKX, "US100-USDT-SWAP"): ("US", 100),
}
"""Every LIVE row of 2026-10-15 whose coin field carries a multiplier (two OKX rows are a GPU and
an index perpetual: their family is UNKNOWN, so the multiplier never matters)."""


def test_every_live_coin_field_parses_and_exactly_these_carry_a_multiplier() -> None:
    names = {item.key: parse_coin(item.coin_text) for item in live_listings()}
    assert all(name is not None for name in names.values())
    found = {
        k: (name.coin, name.multiplier)
        for k, name in names.items()
        if name is not None and name.multiplier != 1
    }
    assert found == LIVE_MULTIPLIERS


def test_bybit_and_okx_rows_are_crypto_only_for_their_crypto_types() -> None:
    assert bybit_underlying("", "BTC") is UnderlyingKind.COIN
    assert bybit_underlying("innovation", "PUMPFUN") is UnderlyingKind.COIN
    for other in ("stock", "ETF", "commodity", "forex", "Innovation", "newtype"):
        assert bybit_underlying(other, "BTC") is UnderlyingKind.UNKNOWN
    assert okx_underlying("1", "BTC") is UnderlyingKind.COIN
    for other in ("3", "4", "", "01", "2"):
        assert okx_underlying(other, "BTC") is UnderlyingKind.UNKNOWN
    assert bybit_underlying(None, "BTC") is UnderlyingKind.UNKNOWN  # type: ignore[arg-type]
    assert okx_underlying(1, "BTC") is UnderlyingKind.UNKNOWN  # type: ignore[arg-type]
    assert bybit_underlying("", None) is UnderlyingKind.UNKNOWN  # type: ignore[arg-type]
    assert okx_underlying("1", 7) is UnderlyingKind.UNKNOWN  # type: ignore[arg-type]
    assert bybit_special_treatment(["ST"]) is True
    assert bybit_special_treatment([]) is False
    assert bybit_special_treatment(["st", "STX"]) is False


def test_h_fv8_gold_rwa_tokens_never_land_in_crypto_perpetual() -> None:
    """FV hand-off H-FV8 (Q-FV-30 default: gold RWA is TradFi, not crypto): Bybit lists XAUTUSDT
    and PAXGUSDT with an EMPTY symbolType, which alone reads as crypto. The pinned base-coin row
    makes them UNKNOWN on the crypto path, on Bybit and OKX alike, and only them."""
    assert frozenset({"XAUT", "PAXG"}) == coin_map.GOLD_RWA_COINS
    for coin in ("XAUT", "PAXG", "1000XAUT", "PAXG1000"):
        assert gold_rwa_coin(coin), coin
        assert bybit_underlying("", coin) is UnderlyingKind.UNKNOWN, coin
        assert bybit_underlying("innovation", coin) is UnderlyingKind.UNKNOWN, coin
        assert okx_underlying("1", coin) is UnderlyingKind.UNKNOWN, coin
    for other in ("XAU", "XAUTT", "PAXGX", "GOLD", "BTC", "xaut", ""):
        assert not gold_rwa_coin(other), other
    assert not gold_rwa_coin(None)  # type: ignore[arg-type]
    for row in ("XAUTUSDT", "PAXGUSDT"):
        live = live_listing(BYBIT, row)
        assert live.family is ContractFamily.UNKNOWN, row
        cmap = build([live_listing(USD_M, row), live])
        assert state(cmap, BYBIT, row) == (MatchState.UNMAPPED, MatchReason.NOT_CLASSIFIED)
    # Binance names its own underlying (COIN, sub-type RWA) and keeps it: "Binance TradFi stays
    # as decided" (readme-answers 2026-10-23, Q-FV-3/30)
    assert live_listing(USD_M, "XAUTUSDT").family is ContractFamily.CRYPTO_PERPETUAL


def test_the_live_admitted_rows_split_as_the_captures_say() -> None:
    bybit, okx = bybit_listings(), okx_listings()
    assert len(bybit) == 798
    # 393 main-zone plus 128 innovation rows, less XAUTUSDT and PAXGUSDT (the gold RWA row, H-FV8)
    assert Counter(item.family for item in bybit)[ContractFamily.CRYPTO_PERPETUAL] == 519
    assert sum(item.special_treatment for item in bybit) == 52
    assert len(okx) == 485
    assert Counter(item.family for item in okx)[ContractFamily.CRYPTO_PERPETUAL] == 286
    assert {item.family for item in (*bybit, *okx)} == {
        ContractFamily.CRYPTO_PERPETUAL,
        ContractFamily.UNKNOWN,
    }


# --- the whole LIVE capture without a single price read ---------------------------------------


def test_without_price_reads_a_name_never_matches_across_venues() -> None:
    cmap = build(live_listings())
    entries = list(cmap.entries.values())
    reference_venue = {
        **{(coin, False): venue_of(k.segment) for coin, k in cmap.references.items()},
        **{(coin, True): venue_of(k.segment) for coin, k in cmap.tradfi_references.items()},
    }
    anchored = {
        (e.coin, e.tradfi)
        for e in entries
        if venue_of(e.key.segment) is VenueId.BINANCE and e.reason is not MatchReason.NOT_CLASSIFIED
    }
    for entry in entries:
        group = (entry.coin, entry.tradfi)
        assert entry.reason is not MatchReason.PRICE_CONFIRMED
        if entry.match is MatchState.MATCHED and entry.reason is not MatchReason.REFERENCE:
            assert entry.reason is MatchReason.SAME_VENUE_FIELD
            assert entry.coin is not None
            assert venue_of(entry.key.segment) is reference_venue[(entry.coin, entry.tradfi)]
        if entry.reason is MatchReason.NOT_CLASSIFIED:
            continue
        if group not in anchored:
            assert (entry.match, entry.reason) == (
                MatchState.ALIAS_SUSPECT,
                MatchReason.ALIAS_UNCHECKED,
            )
        elif group in reference_venue and (
            venue_of(entry.key.segment) is not reference_venue[group]
        ):
            assert (entry.match, entry.reason) == (
                MatchState.UNMAPPED,
                MatchReason.AWAITING_CONFIRMATION,
            )
    reasons = Counter((venue_of(e.key.segment), e.reason) for e in entries)
    assert reasons == LIVE_REASONS_WITHOUT_READS
    assert sum(e.tradfi for e in entries) == LIVE_TRADFI_ENTRIES
    assert cmap.reference_symbol("BTC") == "BTCUSDT"
    assert cmap.reference_symbol("SHIB") == "1000SHIBUSDT"
    assert cmap.reference_symbol("币安人生") == "币安人生USDT"
    assert cmap.reference_symbol("MNT") is None  # off Binance and not cleared without a price


def test_the_binance_same_venue_rows_match_by_the_exchanges_own_field() -> None:
    cmap = build(binance_listings())
    for symbol in ("BTCUSDC", "BTCUSDT_261225"):
        assert state(cmap, USD_M, symbol) == (MatchState.MATCHED, MatchReason.SAME_VENUE_FIELD)
    assert state(cmap, COIN_M, "BTCUSD_PERP") == (MatchState.MATCHED, MatchReason.SAME_VENUE_FIELD)
    assert state(cmap, USD_M, "BTCUSDT") == (MatchState.MATCHED, MatchReason.REFERENCE)
    assert state(cmap, USD_M, "1000PEPEUSDC") == (
        MatchState.MATCHED,
        MatchReason.SAME_VENUE_FIELD,
    )


def test_a_same_venue_row_through_another_multiplier_needs_price() -> None:
    """The venue's own word matches only the reference's coin field AS WRITTEN: a row of the same
    venue that names the coin through another multiplier is MATCHED only when price confirms it,
    and a price that ignores the multiplier is a conflict (module docstring: "every match through
    a different multiplier")."""
    rows = [
        listing(USD_M, "AAAUSDT", "AAA"),
        listing(USD_M, "1000AAAUSDC", "1000AAA", quote="USDC"),
    ]
    assert state(build(rows), USD_M, "1000AAAUSDC") == (
        MatchState.UNMAPPED,
        MatchReason.AWAITING_CONFIRMATION,
    )
    agree = {key(USD_M, "AAAUSDT"): "0.002", key(USD_M, "1000AAAUSDC"): "2.0"}
    assert state(build(rows, two_reads(agree)), USD_M, "1000AAAUSDC") == (
        MatchState.MATCHED,
        MatchReason.PRICE_CONFIRMED,
    )
    unscaled = {key(USD_M, "AAAUSDT"): "0.002", key(USD_M, "1000AAAUSDC"): "0.002"}
    assert state(build(rows, two_reads(unscaled)), USD_M, "1000AAAUSDC") == (
        MatchState.CONFLICT,
        MatchReason.PRICE_DISAGREES,
    )


# --- K8: SHIB on three venues ----------------------------------------------------------------

SHIB_ROWS: Final = (
    (USD_M, "1000SHIBUSDT"),
    (BYBIT, "SHIB1000USDT"),
    (OKX, "SHIB-USDT-SWAP"),
)


def shib_marks() -> dict[InstrumentKey, Decimal | str]:
    return {
        key(USD_M, "1000SHIBUSDT"): SYNTHETIC_BINANCE["1000SHIBUSDT"],
        key(BYBIT, "SHIB1000USDT"): bybit_mark("SHIB1000USDT"),
        key(OKX, "SHIB-USDT-SWAP"): okx_last("SHIB-USDT-SWAP"),
    }


def shib_map(reads: tuple[MarkRead, ...] | list[MarkRead]) -> CoinMap:
    return build([live_listing(*row) for row in SHIB_ROWS], reads)


def test_k8_shib1000_and_1000shib_are_one_coin_once_price_confirms_it() -> None:
    cmap = shib_map(two_reads(shib_marks()))
    assert state(cmap, USD_M, "1000SHIBUSDT") == (MatchState.MATCHED, MatchReason.REFERENCE)
    for segment, symbol in SHIB_ROWS[1:]:
        assert state(cmap, segment, symbol) == (MatchState.MATCHED, MatchReason.PRICE_CONFIRMED)
    entries = cmap.entries_of("SHIB")
    assert [(e.key.symbol, e.multiplier) for e in entries] == [  # in key order
        ("SHIB1000USDT", Decimal(1000)),
        ("SHIB-USDT-SWAP", Decimal(1)),
        ("1000SHIBUSDT", Decimal(1000)),
    ]
    assert cmap.reference_symbol("SHIB") == "1000SHIBUSDT"
    okx = key(OKX, "SHIB-USDT-SWAP")
    assert cmap.price_to_reference(okx, Decimal("0.000005129")) == Decimal("0.005129")
    assert cmap.price_to_reference(key(BYBIT, "SHIB1000USDT"), Decimal("0.005129")) == Decimal(
        "0.005129"
    )


def test_a_cross_venue_name_match_needs_two_agreeing_reads_a_minute_apart() -> None:
    marks = shib_marks()
    pending = (MatchState.UNMAPPED, MatchReason.AWAITING_CONFIRMATION)
    for reads in (
        [],
        [read(READ_1_MS, marks)],
        [read(READ_2_MS - 59_999, marks), read(READ_2_MS, marks)],
    ):
        cmap = shib_map(reads)
        assert state(cmap, BYBIT, "SHIB1000USDT") == pending
        assert state(cmap, OKX, "SHIB-USDT-SWAP") == pending
        assert cmap.reference_symbol("SHIB") == "1000SHIBUSDT"
        with pytest.raises(ValueError, match="only a MATCHED"):
            cmap.price_to_reference(key(OKX, "SHIB-USDT-SWAP"), Decimal(1))
    three = replace(POLICY, confirm_reads=3)
    assert build(
        [live_listing(*row) for row in SHIB_ROWS], list(two_reads(marks)), policy=three
    ).entry(key(BYBIT, "SHIB1000USDT")) == CoinEntry(
        key(BYBIT, "SHIB1000USDT"),
        "SHIB",
        Decimal(1000),
        MatchState.UNMAPPED,
        AS_OF_MS,
        MatchReason.AWAITING_CONFIRMATION,
        special_treatment=False,
        tradfi=False,
        alias_of=None,
    )


def test_a_read_without_both_marks_neither_confirms_nor_refutes() -> None:
    marks = shib_marks()
    lone = {key(USD_M, "1000SHIBUSDT"): marks[key(USD_M, "1000SHIBUSDT")]}
    cmap = shib_map([read(READ_1_MS - MINUTE_MS, lone), *two_reads(marks)])
    assert state(cmap, OKX, "SHIB-USDT-SWAP") == (MatchState.MATCHED, MatchReason.PRICE_CONFIRMED)


def test_one_read_outside_the_deviation_is_a_conflict() -> None:
    marks = shib_marks()
    wrong = dict(marks)
    wrong[key(OKX, "SHIB-USDT-SWAP")] = Decimal("0.000005129") * Decimal("1.0210")
    cmap = shib_map([read(READ_1_MS - MINUTE_MS, wrong), *two_reads(marks)])
    assert state(cmap, OKX, "SHIB-USDT-SWAP") == (MatchState.CONFLICT, MatchReason.PRICE_DISAGREES)
    assert state(cmap, BYBIT, "SHIB1000USDT") == (MatchState.MATCHED, MatchReason.PRICE_CONFIRMED)
    edge = dict(marks)
    edge[key(OKX, "SHIB-USDT-SWAP")] = Decimal("0.000005130") * Decimal("1.02")
    cmap = shib_map(two_reads(edge))
    assert state(cmap, OKX, "SHIB-USDT-SWAP") == (MatchState.MATCHED, MatchReason.PRICE_CONFIRMED)


# --- the [A] conflicts: OKX QNT and OKX BB ---------------------------------------------------


@pytest.mark.parametrize(
    ("binance", "bybit", "okx"),
    [
        ("QNTUSDT", "QNTUSDT", "QNT-USDT-SWAP"),
        ("BBUSDT", "BBUSDT", "BB-USDT-SWAP"),
    ],
)
def test_a_name_that_two_venues_price_apart_is_a_conflict(
    binance: str, bybit: str, okx: str
) -> None:
    okx_row = live_listing(OKX, okx)
    assert okx_row.family is ContractFamily.UNKNOWN  # LIVE: instCategory 3, not a crypto row
    marks: dict[InstrumentKey, Decimal | str] = {
        key(USD_M, binance): SYNTHETIC_BINANCE[binance],
        key(BYBIT, bybit): bybit_mark(bybit),
        key(OKX, okx): okx_last(okx),
    }
    rows = [live_listing(USD_M, binance), live_listing(BYBIT, bybit), okx_row]
    cmap = build(rows, two_reads(marks))
    assert state(cmap, OKX, okx) == (MatchState.UNMAPPED, MatchReason.NOT_CLASSIFIED)
    assert state(cmap, BYBIT, bybit) == (MatchState.MATCHED, MatchReason.PRICE_CONFIRMED)
    # The price rule alone, with the same row taken as crypto: the name still never decides.
    rows[2] = replace(okx_row, family=ContractFamily.CRYPTO_PERPETUAL)
    cmap = build(rows, two_reads(marks))
    assert state(cmap, OKX, okx) == (MatchState.CONFLICT, MatchReason.PRICE_DISAGREES)
    entry = cmap.entry(key(OKX, okx))
    assert entry is not None
    assert not entry.tradable


# --- K8: coins listed off Binance -------------------------------------------------------------

COMPARATOR_ROWS: Final = ((USD_M, "BTCUSDT"), (USD_M, "ETHUSDT"), (USD_M, "1000SHIBUSDT"))


def comparator_marks() -> dict[InstrumentKey, Decimal | str]:
    return {key(USD_M, s): SYNTHETIC_BINANCE[s] for _, s in COMPARATOR_ROWS}


def test_k8_mnt_and_okb_off_binance_are_cleared_by_the_alias_check() -> None:
    rows = [
        *(live_listing(*row) for row in COMPARATOR_ROWS),
        live_listing(BYBIT, "MNTUSDT"),
        live_listing(BYBIT, "OKBUSDT"),
        live_listing(OKX, "OKB-USDT-SWAP"),
    ]
    assert not any(item.coin_text in {"MNT", "OKB"} for item in binance_listings())
    marks = comparator_marks()
    marks[key(BYBIT, "MNTUSDT")] = bybit_mark("MNTUSDT")
    marks[key(BYBIT, "OKBUSDT")] = bybit_mark("OKBUSDT")
    marks[key(OKX, "OKB-USDT-SWAP")] = okx_last("OKB-USDT-SWAP")
    cmap = build(rows, two_reads(marks))
    assert alias_candidates(rows, two_reads(marks), POLICY) == ()
    assert state(cmap, BYBIT, "MNTUSDT") == (MatchState.MATCHED, MatchReason.REFERENCE)
    assert state(cmap, BYBIT, "OKBUSDT") == (MatchState.MATCHED, MatchReason.REFERENCE)
    assert state(cmap, OKX, "OKB-USDT-SWAP") == (MatchState.MATCHED, MatchReason.PRICE_CONFIRMED)
    assert cmap.reference_symbol("MNT") == "MNTUSDT"
    assert cmap.reference_symbol("OKB") == "OKBUSDT"


def test_an_okx_only_coin_is_known_by_coin_usdt() -> None:
    rows = [listing(OKX, "ZZZ-USDT-SWAP", "ZZZ")]
    cmap = build(rows, two_reads({key(OKX, "ZZZ-USDT-SWAP"): "3.5"}))
    assert state(cmap, OKX, "ZZZ-USDT-SWAP") == (MatchState.MATCHED, MatchReason.REFERENCE)
    assert cmap.reference_symbol("ZZZ") == "ZZZUSDT"


# --- K8: PUMPFUN, the alias check ----------------------------------------------------------------

PUMP: Final = key(USD_M, "PUMPUSDT")
PUMPFUN: Final = key(BYBIT, "PUMPFUNUSDT")


def pump_rows() -> list[CoinListing]:
    return [live_listing(USD_M, "PUMPUSDT"), live_listing(BYBIT, "PUMPFUNUSDT")]


def pump_marks() -> dict[InstrumentKey, Decimal | str]:
    return {PUMP: SYNTHETIC_BINANCE["PUMPUSDT"], PUMPFUN: bybit_mark("PUMPFUNUSDT")}


PUMP_WALK: Final = walk(7, "0.004590")


def test_k8_pumpfun_correlated_with_pump_is_an_alias_suspect() -> None:
    alias_closes = shadow(PUMP_WALK, 11, "0.99941")
    bars = [series(PUMP, PUMP_WALK), series(PUMPFUN, alias_closes)]
    reads = two_reads(pump_marks())
    assert [
        (c.coin, c.other_coin, c.power) for c in alias_candidates(pump_rows(), reads, POLICY)
    ] == [("PUMPFUN", "PUMP", 0)]
    cmap = build(pump_rows(), reads, bars)
    entry = cmap.entry(PUMPFUN)
    assert entry is not None
    assert (entry.match, entry.reason, entry.alias_of) == (
        MatchState.ALIAS_SUSPECT,
        MatchReason.ALIAS_SUSPECTED,
        "PUMP",
    )
    assert not entry.tradable
    assert cmap.reference_of("PUMPFUN") is None
    assert cmap.reference_symbol("PUMPFUN") is None
    assert state(cmap, USD_M, "PUMPUSDT") == (MatchState.MATCHED, MatchReason.REFERENCE)


def test_an_uncorrelated_coin_at_a_near_price_is_cleared() -> None:
    other = walk(99, "0.0045873")
    cmap = build(
        pump_rows(), two_reads(pump_marks()), [series(PUMP, PUMP_WALK), series(PUMPFUN, other)]
    )
    assert state(cmap, BYBIT, "PUMPFUNUSDT") == (MatchState.MATCHED, MatchReason.REFERENCE)


@pytest.mark.parametrize("case", ["no series", "short", "flat", "flat binance", "one bar short"])
def test_an_alias_check_that_cannot_be_made_is_a_suspect(case: str) -> None:
    alias_closes = shadow(PUMP_WALK, 11, "0.99941")
    bars = {
        "no series": [series(PUMP, PUMP_WALK)],
        "short": [
            series(PUMP, PUMP_WALK),
            series(PUMPFUN, alias_closes[1:], SERIES_START_MS + MINUTE_MS),
        ],
        "flat": [series(PUMP, PUMP_WALK), series(PUMPFUN, (Decimal("0.0045873"),) * ALIAS_BARS)],
        "flat binance": [
            series(PUMP, (Decimal("0.00459"),) * ALIAS_BARS),
            series(PUMPFUN, PUMP_WALK),
        ],
        "one bar short": [
            series(PUMP, PUMP_WALK[: ALIAS_BARS - 1]),
            series(PUMPFUN, alias_closes),
        ],
    }[case]
    entry = build(pump_rows(), two_reads(pump_marks()), bars).entry(PUMPFUN)
    assert entry is not None
    assert (entry.match, entry.reason, entry.alias_of) == (
        MatchState.ALIAS_SUSPECT,
        MatchReason.ALIAS_UNCHECKED,
        "PUMP",
    )


def test_a_missing_price_leaves_the_alias_check_undone() -> None:
    marks = pump_marks()
    own_missing = {PUMP: marks[PUMP]}
    entry = build(pump_rows(), two_reads(own_missing)).entry(PUMPFUN)
    assert entry is not None
    assert (entry.reason, entry.alias_of) == (MatchReason.ALIAS_UNCHECKED, None)
    other_missing = {PUMPFUN: marks[PUMPFUN]}
    entry = build(pump_rows(), two_reads(other_missing)).entry(PUMPFUN)
    assert entry is not None
    assert (entry.reason, entry.alias_of) == (MatchReason.ALIAS_UNCHECKED, "PUMP")


def test_an_undone_alias_check_names_the_first_binance_coin_in_coin_order() -> None:
    """``alias_of`` of an undone check is the FIRST Binance coin (in coin order) it could not be
    made against: a missing Binance price, or a near price without a usable series."""
    rows = [
        listing(USD_M, "AAAUSDT", "AAA"),
        listing(USD_M, "BBBUSDT", "BBB"),
        listing(OKX, "ZZZ-USDT-SWAP", "ZZZ"),
    ]
    zzz = key(OKX, "ZZZ-USDT-SWAP")
    no_binance_price = build(rows, two_reads({zzz: "1"})).entry(zzz)
    assert no_binance_price is not None
    assert (no_binance_price.reason, no_binance_price.alias_of) == (
        MatchReason.ALIAS_UNCHECKED,
        "AAA",
    )
    near_both = {key(USD_M, "AAAUSDT"): "1", key(USD_M, "BBBUSDT"): "10", zzz: "1"}
    assert [c.other_coin for c in alias_candidates(rows, two_reads(near_both), POLICY)] == [
        "AAA",
        "BBB",
    ]
    no_series = build(rows, two_reads(near_both)).entry(zzz)
    assert no_series is not None
    assert (no_series.reason, no_series.alias_of) == (MatchReason.ALIAS_UNCHECKED, "AAA")


def test_the_alias_check_uses_the_latest_read() -> None:
    marks = pump_marks()
    far = dict(marks)
    far[PUMPFUN] = Decimal("9.5")
    bars = [series(PUMP, PUMP_WALK), series(PUMPFUN, shadow(PUMP_WALK, 11, "0.99941"))]
    cmap = build(pump_rows(), [read(READ_1_MS, marks), read(READ_2_MS, far)], bars)
    assert state(cmap, BYBIT, "PUMPFUNUSDT") == (MatchState.MATCHED, MatchReason.REFERENCE)
    # the reads come in any order: the latest is the one of the latest moment
    cmap = build(pump_rows(), [read(READ_2_MS, far), read(READ_1_MS, marks)], bars)
    assert state(cmap, BYBIT, "PUMPFUNUSDT") == (MatchState.MATCHED, MatchReason.REFERENCE)
    cmap = build(pump_rows(), [read(READ_1_MS, far), read(READ_2_MS, marks)], bars)
    assert state(cmap, BYBIT, "PUMPFUNUSDT") == (
        MatchState.ALIAS_SUSPECT,
        MatchReason.ALIAS_SUSPECTED,
    )


def test_a_coin_that_binance_lists_is_never_alias_checked() -> None:
    rows = [*pump_rows(), listing(BYBIT, "PUMPUSDT", "PUMP")]
    marks = pump_marks()
    marks[key(BYBIT, "PUMPUSDT")] = "0.004591"
    cmap = build(rows, two_reads(marks))
    assert state(cmap, BYBIT, "PUMPUSDT") == (MatchState.MATCHED, MatchReason.PRICE_CONFIRMED)


def test_an_alias_suspicion_spares_a_conflict_entry_of_the_coin() -> None:
    rows = [*pump_rows(), listing(OKX, "PUMPFUN-USDT-SWAP", "PUMPFUN")]
    marks = pump_marks()
    marks[key(OKX, "PUMPFUN-USDT-SWAP")] = "0.9"
    bars = [series(PUMP, PUMP_WALK), series(PUMPFUN, shadow(PUMP_WALK, 11, "0.99941"))]
    cmap = build(rows, two_reads(marks), bars)
    assert state(cmap, OKX, "PUMPFUN-USDT-SWAP") == (
        MatchState.CONFLICT,
        MatchReason.PRICE_DISAGREES,
    )
    assert state(cmap, BYBIT, "PUMPFUNUSDT")[0] is MatchState.ALIAS_SUSPECT


# --- the reference rule --------------------------------------------------------------------------


def test_the_reference_is_binance_usdm_then_bybit_then_okx() -> None:
    rows = [
        listing(OKX, "AAA-USDT-SWAP", "AAA"),
        listing(BYBIT, "AAAUSDT", "AAA"),
        listing(USD_M, "AAAUSDT", "AAA"),
        listing(COIN_M, "AAAUSD_PERP", "AAA", quote="USD", family=ContractFamily.COIN_M_PERPETUAL),
    ]
    assert build(rows).references["AAA"] == key(USD_M, "AAAUSDT")
    assert build(rows[:2]).references["AAA"] == key(BYBIT, "AAAUSDT")
    assert build(rows[:1]).references["AAA"] == key(OKX, "AAA-USDT-SWAP")
    lone = build(rows[3:])
    assert "AAA" not in lone.references
    assert state(lone, COIN_M, "AAAUSD_PERP") == (MatchState.UNMAPPED, MatchReason.NO_REFERENCE)


@pytest.mark.parametrize(
    "change",
    [
        {"trading": False},
        {"quote": "USDC"},
        {"family": ContractFamily.QUARTERLY_DELIVERY},
    ],
)
def test_only_a_trading_usdt_perpetual_can_be_the_reference(change: dict[str, object]) -> None:
    rows = [
        listing(USD_M, "AAAUSDT", "AAA", **change),  # type: ignore[arg-type]
        listing(BYBIT, "AAAUSDT", "AAA"),
    ]
    assert build(rows).references["AAA"] == key(BYBIT, "AAAUSDT")


def test_a_venue_symbol_that_is_no_reference_symbol_is_never_the_reference() -> None:
    """A reference symbol is what RiskIntent accepts (no dash): a venue row whose own symbol is not
    one never becomes a coin's reference, so ``reference_symbol`` never names text the risk intent
    refuses later; the next segment's row is the reference instead."""
    dashed = listing(BYBIT, "AAA-USDT", "AAA")
    lone = build([dashed])
    assert "AAA" not in lone.references
    assert state(lone, BYBIT, "AAA-USDT") == (MatchState.UNMAPPED, MatchReason.NO_REFERENCE)
    okx = listing(OKX, "AAA-USDT-SWAP", "AAA")
    beside = build([dashed, okx], two_reads({dashed.key: "3.5", okx.key: "3.5"}))
    assert beside.references["AAA"] == okx.key
    assert beside.reference_symbol("AAA") == "AAAUSDT"
    assert state(beside, BYBIT, "AAA-USDT") == (MatchState.MATCHED, MatchReason.PRICE_CONFIRMED)


def test_two_reference_candidates_on_one_segment_are_a_conflict() -> None:
    rows = [
        listing(USD_M, "1000AAAUSDT", "1000AAA"),
        listing(USD_M, "AAAUSDT", "AAA"),
        listing(BYBIT, "AAAUSDT", "AAA"),
    ]
    cmap = build(rows, two_reads({key(BYBIT, "AAAUSDT"): "1"}))
    for row in rows:
        assert state(cmap, row.key.segment, row.key.symbol) == (
            MatchState.CONFLICT,
            MatchReason.REFERENCE_AMBIGUOUS,
        )
    assert "AAA" not in cmap.references
    assert cmap.reference_of("AAA") is None


def test_a_tradfi_perpetual_is_its_own_reference_and_bybit_stocks_never_match() -> None:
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


def test_a_special_treatment_symbol_is_matched_but_never_tradable() -> None:
    row = next(item for item in bybit_listings() if item.special_treatment and item.family.is_known)
    marks = {row.key: "1.5"}
    cmap = build([row], two_reads(marks))
    entry = cmap.entry(row.key)
    assert entry is not None
    assert entry.special_treatment
    assert not entry.tradable


def test_an_unparsable_field_maps_to_no_coin() -> None:
    cmap = build([listing(BYBIT, "ODDUSDT", "10X10")])
    entry = cmap.entry(key(BYBIT, "ODDUSDT"))
    assert entry is not None
    assert (entry.coin, entry.match, entry.reason) == (
        None,
        MatchState.UNMAPPED,
        MatchReason.NO_COIN,
    )


# --- unit translation -------------------------------------------------------------------------


def record(
    segment: ContractVenue,
    symbol: str,
    base: str,
    *,
    contract_size: Decimal | None = None,
    contract_value: Decimal | None = None,
) -> ContractRecord:
    return ContractRecord(
        symbol=symbol,
        pair=symbol,
        venue=segment,
        contract_type_raw="PERPETUAL",
        status_raw="TRADING",
        underlying_raw="COIN",
        base_asset=base,
        quote_asset="USDT",
        margin_asset="USDT",
        tick_size=Decimal("0.000001"),
        step_size=Decimal(1),
        min_price=Decimal(0),
        max_price=Decimal(0),
        contract_size=contract_size,
        contract_value=contract_value,
    )


def test_quantities_translate_to_coins_by_the_unit_rule_and_the_multiplier() -> None:
    cmap = shib_map(two_reads(shib_marks()))
    price = Decimal("0.005129")
    usdm = record(USD_M, "1000SHIBUSDT", "1000SHIB")
    assert cmap.qty_to_coin(key(USD_M, "1000SHIBUSDT"), Decimal(7), usdm, price) == Decimal(7000)
    okx = record(OKX, "SHIB-USDT-SWAP", "SHIB", contract_value=Decimal(1_000_000))
    assert cmap.qty_to_coin(
        key(OKX, "SHIB-USDT-SWAP"), Decimal("2.5"), okx, Decimal("0.000005129")
    ) == Decimal(2_500_000)
    with pytest.raises(ValueError, match="another instrument"):
        cmap.qty_to_coin(key(BYBIT, "SHIB1000USDT"), Decimal(1), usdm, price)
    with pytest.raises(ValueError, match="only a MATCHED"):
        cmap.qty_to_coin(key(BYBIT, "NOSUCHUSDT"), Decimal(1), usdm, price)


def test_an_inverse_quantity_translates_by_the_exchanges_cut() -> None:
    rows = [listing(USD_M, "BTCUSDT", "BTC"), listing(COIN_M, "BTCUSD_PERP", "BTC", quote="USD")]
    cmap = build(rows)
    inverse = record(COIN_M, "BTCUSD_PERP", "BTC", contract_size=Decimal(100))
    coins = cmap.qty_to_coin(key(COIN_M, "BTCUSD_PERP"), Decimal(257), inverse, Decimal("82714.4"))
    assert coins == Decimal("0.31070768")


@settings(max_examples=200, deadline=None)
@given(
    mantissa=st.integers(min_value=1, max_value=10**12),
    exponent=st.integers(min_value=-20, max_value=8),
    own=st.sampled_from((1, *MULTIPLIER_POWERS)),
    reference=st.sampled_from((1, *MULTIPLIER_POWERS)),
)
def test_price_translation_is_exact(mantissa: int, exponent: int, own: int, reference: int) -> None:
    price = Decimal(mantissa).scaleb(exponent)
    own_text = "AAA" if own == 1 else f"{own}AAA"
    ref_text = "AAA" if reference == 1 else f"{reference}AAA"
    rows = [listing(USD_M, "REFUSDT", ref_text), listing(BYBIT, "OWNUSDT", own_text)]
    marks = {key(USD_M, "REFUSDT"): Decimal(reference), key(BYBIT, "OWNUSDT"): Decimal(own)}
    cmap = build(rows, two_reads(marks))
    translated = cmap.price_to_reference(key(BYBIT, "OWNUSDT"), price)
    assert Fraction(translated) == Fraction(price) * reference / own


# --- the arithmetic against Fraction oracles ------------------------------------------------------

POSITIVE: Final = st.builds(
    lambda m, e: Decimal(m).scaleb(e),
    st.integers(min_value=1, max_value=10**15),
    st.integers(min_value=-18, max_value=10),
)
DEVIATIONS: Final = st.sampled_from(
    (Decimal("0.02"), Decimal("0.001"), Decimal("0.1"), Decimal("0.5"), Decimal("0.0137"))
)


@settings(max_examples=300, deadline=None)
@given(
    mark=POSITIVE,
    other=POSITIVE,
    own=st.sampled_from((1, *MULTIPLIER_POWERS)),
    ref=st.sampled_from((1, *MULTIPLIER_POWERS)),
    dev=DEVIATIONS,
)
def test_price_confirmation_equals_the_exact_oracle(
    mark: Decimal, other: Decimal, own: int, ref: int, dev: Decimal
) -> None:
    exact = (
        abs(Fraction(mark) / own - Fraction(other) / ref) <= Fraction(dev) * Fraction(other) / ref
    )
    assert coin_map._same_price(mark, own, other, ref, dev) is exact


@settings(max_examples=300, deadline=None)
@given(price=POSITIVE, other=POSITIVE, dev=DEVIATIONS)
def test_near_power_of_ten_equals_the_exact_oracle(
    price: Decimal, other: Decimal, dev: Decimal
) -> None:
    ratio = Fraction(price) / Fraction(other)
    powers = [
        k
        for k in range(-60, 61)
        if abs(ratio - Fraction(10) ** k) <= Fraction(dev) * Fraction(10) ** k
    ]
    assert near_power_of_ten(price, other, dev) == (min(powers) if powers else None)


def test_near_power_of_ten_at_the_edges() -> None:
    dev = Decimal("0.02")
    assert near_power_of_ten(Decimal(102), Decimal(1), dev) == 2
    assert near_power_of_ten(Decimal("102.0000001"), Decimal(1), dev) is None
    assert near_power_of_ten(Decimal("0.0098"), Decimal(1), dev) == -2
    assert near_power_of_ten(Decimal("0.0045873"), Decimal("0.00459"), dev) == 0
    assert near_power_of_ten(Decimal("5.5"), Decimal(1), dev) is None
    with pytest.raises(ValueError, match=r"0\.5"):
        near_power_of_ten(Decimal(1), Decimal(1), Decimal("0.51"))


def oracle_correlated(first: list[Decimal], second: list[Decimal], t: Decimal) -> bool | None:
    xs = [Fraction(b) / Fraction(a) - 1 for a, b in pairwise(first)]
    ys = [Fraction(b) / Fraction(a) - 1 for a, b in pairwise(second)]
    n = len(xs)
    if n < 3:
        return None
    cov = n * sum(x * y for x, y in zip(xs, ys, strict=True)) - sum(xs) * sum(ys)
    vx = n * sum(x * x for x in xs) - sum(xs) ** 2
    vy = n * sum(y * y for y in ys) - sum(ys) ** 2
    if vx <= 0 or vy <= 0:
        return None
    if cov <= 0:
        return False
    return cov * cov >= Fraction(t) ** 2 * vx * vy


TIE: Final = Fraction(1, 10**40)
"""A decision closer than this (relative) to the threshold is a tie that 80 significant digits
need not settle the way exact arithmetic does; the property leaves such draws out."""


@settings(max_examples=150, deadline=None)
@given(
    data=st.lists(st.tuples(st.integers(1, 10**6), st.integers(1, 10**6)), min_size=2, max_size=24),
    t=st.sampled_from((Decimal("0.95"), Decimal("0.5"), Decimal("0.999"), Decimal(1))),
)
def test_the_return_correlation_equals_the_exact_oracle(
    data: list[tuple[int, int]], t: Decimal
) -> None:
    first = [Decimal(a).scaleb(-3) for a, _ in data]
    second = [Decimal(b).scaleb(-4) for _, b in data]
    margin = oracle_margin(first, second, t)
    assume(margin is None or margin > TIE)
    assert returns_correlated(first, second, t) is oracle_correlated(first, second, t)


def oracle_margin(first: list[Decimal], second: list[Decimal], t: Decimal) -> Fraction | None:
    """How far, relative to the larger side, the exact decision is from a tie (None: no
    variance in a series, which is decided exactly)."""
    xs = [Fraction(b) / Fraction(a) - 1 for a, b in pairwise(first)]
    ys = [Fraction(b) / Fraction(a) - 1 for a, b in pairwise(second)]
    n = len(xs)
    if n < 3:
        return None
    cov = n * sum(x * y for x, y in zip(xs, ys, strict=True)) - sum(xs) * sum(ys)
    vx = n * sum(x * x for x in xs) - sum(xs) ** 2
    vy = n * sum(y * y for y in ys) - sum(ys) ** 2
    if vx == 0 or vy == 0:
        return Fraction(0)  # a zero variance in rounded returns is a tie too (flat: own test)
    left, right = cov * cov, Fraction(t) ** 2 * vx * vy
    return abs(left - right) / max(left, right)


def test_the_return_correlation_of_a_shadow_and_of_a_stranger() -> None:
    shadowed = shadow(PUMP_WALK, 11, "0.99941")
    assert returns_correlated(PUMP_WALK, shadowed, Decimal("0.95")) is True
    assert returns_correlated(PUMP_WALK, walk(99, "0.0045873"), Decimal("0.95")) is False
    assert returns_correlated(PUMP_WALK[:3], shadowed[:3], Decimal("0.95")) is None
    flat = (Decimal("0.00459"),) * ALIAS_BARS
    assert returns_correlated(flat, PUMP_WALK, Decimal("0.95")) is None
    assert returns_correlated(PUMP_WALK, flat, Decimal("0.95")) is None
    with pytest.raises(ValueError, match="same length"):
        returns_correlated(PUMP_WALK, shadowed[1:], Decimal("0.95"))


# --- tables and validation ------------------------------------------------------------------------


def test_every_reason_gives_exactly_one_state() -> None:
    assert set(coin_map._STATE_OF_REASON) == set(MatchReason)
    matched = {r for r, s in coin_map._STATE_OF_REASON.items() if s is MatchState.MATCHED}
    assert matched == {
        MatchReason.REFERENCE,
        MatchReason.SAME_VENUE_FIELD,
        MatchReason.PRICE_CONFIRMED,
    }
    assert {coin_map._STATE_OF_REASON[r] for r in coin_map._ALIAS_REASONS} == {
        MatchState.ALIAS_SUSPECT
    }


def test_the_reference_table_is_total_and_ordered() -> None:
    rules = coin_map._REFERENCE_RULES
    assert set(rules) == set(ContractVenue)
    ranked = sorted((rule.rank, segment) for segment, rule in rules.items() if rule is not None)
    assert [segment for _, segment in ranked] == [USD_M, BYBIT, OKX]
    assert rules[COIN_M] is None
    # Kraken (task KR0 of .cache/kr-design/PLAN.md): a fail-closed placeholder until task KR3
    assert rules[ContractVenue.KRAKEN_PF] is None


def test_a_kraken_listing_is_never_a_reference_until_kr3() -> None:
    """Kraken plan KC31: the placeholder row refuses. A lone Kraken listing that would otherwise
    qualify (a trading USDT crypto perpetual) has no reference and stays UNMAPPED, never a
    KeyError; beside a Binance listing the reference stays Binance's."""
    kraken = listing(ContractVenue.KRAKEN_PF, "PF_AAAUSD", "AAA")
    lone = build([kraken])
    assert "AAA" not in lone.references
    assert state(lone, ContractVenue.KRAKEN_PF, "PF_AAAUSD") == (
        MatchState.UNMAPPED,
        MatchReason.NO_REFERENCE,
    )
    both = build([kraken, listing(USD_M, "AAAUSDT", "AAA")])
    assert both.references["AAA"] == key(USD_M, "AAAUSDT")


def test_an_entry_refuses_fields_that_contradict_each_other() -> None:
    base = CoinEntry(
        key(BYBIT, "AAAUSDT"),
        "AAA",
        Decimal(1),
        MatchState.MATCHED,
        AS_OF_MS,
        MatchReason.REFERENCE,
        special_treatment=False,
        tradfi=False,
        alias_of=None,
    )
    for change in (
        {"match": MatchState.UNMAPPED},
        {"coin": None},
        {"reason": MatchReason.NO_COIN, "match": MatchState.UNMAPPED},
        {"multiplier": Decimal(2)},
        {"multiplier": Decimal("1000.5")},
        {"alias_of": "BBB"},
        {"coin": "a-b"},
        {"as_of_ms": -1},
    ):
        with pytest.raises((ValueError, TypeError)):
            replace(base, **change)


def test_the_builder_refuses_inputs_that_cannot_be_right() -> None:
    row = listing(BYBIT, "AAAUSDT", "AAA")
    with pytest.raises(ValueError, match="listed twice"):
        build([row, row])
    with pytest.raises(ValueError, match="share one moment"):
        build([row], [read(READ_1_MS, {}), read(READ_1_MS, {})])
    with pytest.raises(ValueError, match="later than"):
        build_coin_map([row], [read(AS_OF_MS + 1, {})], (), POLICY, AS_OF_MS)
    with pytest.raises(ValueError, match="later than"):  # whatever order the reads come in
        build_coin_map([row], [read(AS_OF_MS + 1, {}), read(1, {})], (), POLICY, AS_OF_MS)
    for moment in (True, -1, 1.0):
        with pytest.raises(ValueError, match="milliseconds"):
            MarkRead(moment, {})  # type: ignore[arg-type]
        with pytest.raises(ValueError, match="milliseconds"):
            build_coin_map([row], [], (), POLICY, moment)  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="milliseconds"):
        MinuteCloses(row.key, start_ms=True, closes=())
    late = MinuteCloses(row.key, AS_OF_MS - MINUTE_MS + MINUTE_MS, (Decimal(1),))
    with pytest.raises(ValueError, match="not closed"):
        build([row], [], [late])
    with pytest.raises(ValueError, match="two series"):
        build([row], [], [series(row.key, (Decimal(1),)), series(row.key, (Decimal(1),))])
    with pytest.raises(ValueError, match="whole minute"):
        MinuteCloses(row.key, 1, ())
    with pytest.raises(ValueError, match="mark"):
        MarkRead(1, {row.key: Decimal(0)})
    with pytest.raises(TypeError):
        MarkRead(1, {"AAA": Decimal(1)})  # type: ignore[dict-item]
    with pytest.raises(TypeError):
        CoinListing(
            row.key,
            "AAA",
            "USDT",
            ContractFamily.CRYPTO_PERPETUAL,
            trading=1,  # type: ignore[arg-type]
            special_treatment=False,
        )


@pytest.mark.parametrize(
    ("mark", "inside"),
    [
        ("1." + "1" * 39, True),
        ("1E+30", True),
        ("1E-30", True),
        ("1." + "1" * 40, False),
        ("1E+31", False),
        ("1E-31", False),
        ("0.0000000000000000000000000000001", False),
    ],
)
def test_a_number_outside_the_exact_range_is_refused(mark: str, inside: bool) -> None:
    """``_EXACT`` keeps every price comparison exact only for numbers of at most
    DECIMAL_MAX_DIGITS digits and an exponent of at most DECIMAL_MAX_EXPONENT: one beyond is
    refused at the door, and the bounds themselves are inside."""
    marks = {key(BYBIT, "AAAUSDT"): Decimal(mark)}
    if inside:
        assert MarkRead(1, marks).marks == marks
        return
    with pytest.raises(ValueError, match="supported range"):
        MarkRead(1, marks)


@pytest.mark.parametrize(
    "change",
    [
        {"max_price_dev": Decimal(0)},
        {"max_price_dev": MAX_PRICE_DEV + Decimal("0.01")},
        {"alias_rho": Decimal("1.01")},
        {"alias_rho": Decimal(0)},
        {"confirm_reads": 1},
        {"confirm_gap_s": 0},
        {"confirm_reads": True},
    ],
)
def test_a_policy_outside_its_ranges_is_refused(change: dict[str, object]) -> None:
    with pytest.raises(ValueError, match=r"deviation|correlation|confirmation|Decimal"):
        replace(POLICY, **change)  # type: ignore[arg-type]


def test_a_map_refuses_a_reference_that_is_not_its_coins() -> None:
    cmap = build([listing(BYBIT, "AAAUSDT", "AAA")])
    with pytest.raises(ValueError, match="own coin"):
        CoinMap(AS_OF_MS, cmap.entries, {"BBB": key(BYBIT, "AAAUSDT")}, {})
    with pytest.raises(ValueError, match="own coin"):
        CoinMap(AS_OF_MS, cmap.entries, {}, {"AAA": key(BYBIT, "AAAUSDT")})
    with pytest.raises(ValueError, match="own key"):
        CoinMap(AS_OF_MS, {key(OKX, "X-USDT-SWAP"): cmap.entries[key(BYBIT, "AAAUSDT")]}, {}, {})


def test_a_listing_is_built_from_a_contract_record() -> None:
    made = CoinListing.of_record(
        record(OKX, "PEPE-USDT-SWAP", "PEPE", contract_value=Decimal(10_000_000)),
        special_treatment=False,
    )
    assert made == listing(OKX, "PEPE-USDT-SWAP", "PEPE")


@pytest.mark.parametrize("precision", [2, 6, 28])
@pytest.mark.parametrize("rounding", [ROUND_DOWN, ROUND_HALF_EVEN, ROUND_UP])
@pytest.mark.parametrize(
    ("mark", "other", "own", "reference", "deviation"),
    [
        ("1.02", "1", 1, 1, "0.02"),
        ("1.020000000000000000000000000000000000001", "1", 1, 1, "0.02"),
        ("0.979999999999999999999999999999999999999", "1", 1, 1, "0.02"),
        ("1.0198", "1", 1, 1, "0.0199"),
        ("10.20000000000000000000000000000000000001", "1", 10, 1, "0.02"),
        ("0.10198", "1", 1, 10, "0.0199"),
    ],
)
def test_price_confirmation_boundary_is_independent_of_decimal_context(
    precision: int, rounding: str, mark: str, other: str, own: int, reference: int, deviation: str
) -> None:
    """A rounded absolute difference must not confirm a genuinely different coin price."""
    price, anchor, dev = Decimal(mark), Decimal(other), Decimal(deviation)
    exact = (
        abs(Fraction(price) / own - Fraction(anchor) / reference)
        <= Fraction(dev) * Fraction(anchor) / reference
    )
    with localcontext() as context:
        context.prec, context.rounding = precision, rounding
        assert coin_map._same_price(price, own, anchor, reference, dev) is exact


@pytest.mark.parametrize("precision", [2, 6, 28])
@pytest.mark.parametrize("rounding", [ROUND_DOWN, ROUND_HALF_EVEN, ROUND_UP])
@pytest.mark.parametrize(
    ("price_text", "deviation"),
    [
        ("1.02", "0.02"),
        ("1.020000000000000000000000000000000000001", "0.02"),
        ("0.979999999999999999999999999999999999999", "0.02"),
        ("1.0198", "0.0199"),
        ("102.0000000000000000000000000000000000001", "0.02"),
    ],
)
def test_alias_price_boundary_is_independent_of_decimal_context(
    precision: int, rounding: str, price_text: str, deviation: str
) -> None:
    """A price outside the alias ratio boundary stays outside in every ambient context."""
    price, anchor, dev = Decimal(price_text), Decimal(1), Decimal(deviation)
    exact = [
        power
        for power in range(-3, 4)
        if abs(Fraction(price) - Fraction(10) ** power) <= Fraction(dev) * Fraction(10) ** power
    ]
    with localcontext() as context:
        context.prec, context.rounding = precision, rounding
        assert near_power_of_ten(price, anchor, dev) == (min(exact) if exact else None)
