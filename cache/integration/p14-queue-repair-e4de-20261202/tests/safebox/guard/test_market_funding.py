"""SI6 market view and funding: the guard's own public frames, phi_s and the B3 clock.

Owner document: .cache/si-design/PLAN.md section 4.5 (GR-1 "Data" item 2, "Notation" phi_s with
QR2-01, "B3 FUNDING_GUARD" timing), section 6.D (Kraken relative rates, hourly publication) and
task SI6 ("its own public streams ..., decoded in their own thread"; "Must NOT: use core's market
hub"; mutation "stale facts reported fresh").
"""

import json
from decimal import Decimal

from tests.safebox import guard_support as gs
from tests.safebox.guard.fakes import binance_extra_frames, mark_frame, okx_extra_frames
from trader_safebox.guard.funding import B3Clock, b3_judge_ms, next_payment_usd, phi
from trader_safebox.guard.market import FundingRow, MarketBook, MarketThread
from trader_safebox.guard.money import Side
from trader_safebox.guard.staleness import mark_fresh
from trader_safebox.wire import Venue

D = Decimal
T0 = gs.NOW_NS
MS = 1_000_000
SYM = gs.SYMBOL
HOUR = 3_600_000


def book(*venues: Venue) -> MarketBook:
    return MarketBook({v: frozenset({SYM}) for v in venues or tuple(Venue)})


def test_binance_mark_funding_book_and_volume_decode_from_the_public_streams() -> None:
    market = book(Venue.BINANCE)
    event = T0 // MS - 50
    assert market.feed(Venue.BINANCE, mark_frame(Venue.BINANCE, SYM, "101", event), T0) == 1
    for frame in binance_extra_frames(SYM, "101", event):
        market.feed(Venue.BINANCE, frame, T0)
    row = market.market(Venue.BINANCE, SYM, T0)
    assert row is not None
    assert row.mark == D(101)
    assert row.mark_event_ms == event
    assert row.bid == D("100.9899")
    assert row.ask == D("101.0101")
    assert market.quote_volume(Venue.BINANCE, SYM) == D(1_000_000_000)


def test_binance_funding_rolls_the_shown_rate_into_last_when_t_moves() -> None:
    market = book(Venue.BINANCE)
    event = T0 // MS
    market.feed(Venue.BINANCE, mark_frame(Venue.BINANCE, SYM, "100", event, "0.0003", 1_000), T0)
    first = market.funding(Venue.BINANCE, SYM)
    assert first is not None
    assert first.predicted == D("0.0003")
    assert first.last == D("0.0003")  # no publication yet: never a zero last rate
    market.feed(
        Venue.BINANCE,
        mark_frame(Venue.BINANCE, SYM, "100", event + 1, "-0.0001", 1_000 + 8 * HOUR),
        T0,
    )
    rolled = market.funding(Venue.BINANCE, SYM)
    assert rolled is not None
    assert rolled.last == D("0.0003")
    assert rolled.predicted == D("-0.0001")
    assert rolled.interval_ms == 8 * HOUR


def test_bybit_deltas_merge_and_okx_channels_combine() -> None:
    market = book(Venue.BYBIT, Venue.OKX)
    event = T0 // MS
    market.feed(Venue.BYBIT, mark_frame(Venue.BYBIT, SYM, "100", event), T0)
    delta = {"topic": f"tickers.{SYM}", "type": "delta", "ts": event + 1,
             "data": {"symbol": SYM, "markPrice": "100.5"}}  # fmt: skip
    market.feed(Venue.BYBIT, json.dumps(delta), T0 + MS)
    row = market.market(Venue.BYBIT, SYM, T0 + MS)
    assert row is not None
    assert row.mark == D("100.5")
    assert row.bid is not None
    market.feed(Venue.OKX, mark_frame(Venue.OKX, SYM, "99", event), T0)
    assert market.market(Venue.OKX, SYM, T0) is None  # no funding row yet: not usable
    for frame in okx_extra_frames(SYM, "99", event):
        market.feed(Venue.OKX, frame, T0)
    okx = market.market(Venue.OKX, SYM, T0)
    assert okx is not None
    assert okx.mark == D(99)


def test_kraken_uses_the_relative_rates_never_the_absolute_funding_rate() -> None:
    market = book(Venue.KRAKEN)
    market.feed(Venue.KRAKEN, mark_frame(Venue.KRAKEN, SYM, "100", T0 // MS, "0.0002"), T0)
    row = market.funding(Venue.KRAKEN, SYM)
    assert row is not None
    assert row.last == D("0.0002")
    assert row.predicted == D("0.0002")
    assert row.interval_ms == HOUR  # CONTINUOUS_HOURLY


def test_unauthorized_symbols_and_bad_frames_are_dropped() -> None:
    market = book(Venue.BINANCE)
    assert market.feed(Venue.BINANCE, mark_frame(Venue.BINANCE, "DOGEUSDT", "1", 1), T0) == 0
    assert market.market(Venue.BINANCE, "DOGEUSDT", T0) is None
    assert market.feed(Venue.BINANCE, b"not json", T0) == 0
    bad = mark_frame(Venue.BINANCE, SYM, "-5", T0 // MS)
    assert market.feed(Venue.BINANCE, bad, T0) == 0
    assert market.dropped == 2


def test_the_ring_keeps_10s_and_an_older_tick_never_replaces_a_newer_one() -> None:
    market = book(Venue.BINANCE)
    base = T0 // MS
    for offset in (0, 4_000, 8_000, 12_000):
        market.feed(
            Venue.BINANCE,
            mark_frame(Venue.BINANCE, SYM, str(100 + offset // 1000), base + offset),
            T0,
        )
    market.feed(Venue.BINANCE, mark_frame(Venue.BINANCE, SYM, "1", base + 1_000), T0)
    history = market.history()
    ticks = history.ticks[Venue.BINANCE, SYM]
    assert [t.event_ms - base for t in ticks] == [4_000, 8_000, 12_000]
    assert history.at(Venue.BINANCE, SYM, base + 9_000) == D(108)


def test_mutation_stale_mark_is_reported_by_its_age() -> None:
    market = book(Venue.BINANCE)
    market.feed(Venue.BINANCE, mark_frame(Venue.BINANCE, SYM, "100", T0 // MS), T0)
    age = market.mark_age(Venue.BINANCE, SYM, T0 + 4_000 * MS)
    assert age is not None
    assert age.age_ms == 4_000
    assert not mark_fresh(Venue.BINANCE, age)


def test_the_decoder_thread_feeds_the_book() -> None:
    market = book(Venue.BINANCE)
    thread = MarketThread(market)
    thread.start()
    try:
        thread.put(Venue.BINANCE, mark_frame(Venue.BINANCE, SYM, "100", T0 // MS).encode(), T0)
        thread.join_queue()
    finally:
        thread.stop()
    assert market.market(Venue.BINANCE, SYM, T0) is not None


# --- funding --------------------------------------------------------------------------------


def row(
    predicted: str, last: str, next_ms: int = 10 * HOUR, interval: int = 8 * HOUR
) -> FundingRow:
    return FundingRow(predicted=D(predicted), last=D(last), next_funding_ms=next_ms,
                      interval_ms=interval, event_ms=0, published_ms=None)  # fmt: skip


def test_phi_applies_the_side_to_each_rate_first() -> None:
    assert phi(Side.SHORT, row("-0.01", "-0.001")) == D("0.01")  # QR2-01
    assert phi(Side.LONG, row("-0.01", "-0.001")) == 0
    assert phi(Side.LONG, row("0.0001", "0.0003")) == D("0.0003")
    assert next_payment_usd(Side.SHORT, D(1_000), row("-0.01", "-0.001")) == D(10)


def test_b3_judges_at_t_minus_300s_or_120s_for_hourly_intervals() -> None:
    assert b3_judge_ms(row("0", "0", 10 * HOUR)) == 10 * HOUR - 300_000
    assert b3_judge_ms(row("0", "0", 10 * HOUR, HOUR)) == 10 * HOUR - 120_000


def test_the_b3_clock_fires_once_per_payment_and_on_each_kraken_publication() -> None:
    clock = B3Clock.empty()
    funding = row("0.001", "0.001", 10 * HOUR)
    assert not clock.due(Venue.BINANCE, SYM, funding, 10 * HOUR - 300_001)
    assert clock.due(Venue.BINANCE, SYM, funding, 10 * HOUR - 300_000)
    assert not clock.due(Venue.BINANCE, SYM, funding, 10 * HOUR - 200_000)
    kraken = FundingRow(predicted=D(0), last=D("0.0001"), next_funding_ms=HOUR, interval_ms=HOUR,
                        event_ms=0, published_ms=5)  # fmt: skip
    assert clock.due(Venue.KRAKEN, SYM, kraken, 1)
    assert not clock.due(Venue.KRAKEN, SYM, kraken, 2)
    assert clock.due(Venue.KRAKEN, SYM, kraken, 3, kraken_margin_refresh=True)
