"""The text of ``market watch`` and ``market book``: pure rendering of finished values (task T17).

A block of the watch is APPEND-ONLY (a console without VT support would print an escape sequence
as text), ASCII only (the console of this PC is cp1256 and five symbols are Chinese), at most 100
columns, and a fact that was not read says "not read". The synchronisation of a book is shown step
by step with the rule that matched, for every state a join can end in.
"""

from dataclasses import replace
from typing import Any

import pytest

from tests.unit.domain.order_book_support import (
    base_snapshot,
    make_delta,
    make_snapshot,
    new_book,
    seeded_book,
)
from tests.unit.marketcheck.support import book_health, healthy_facts, make_diagnostics
from trader.admin.ctl import market_render_observe as render
from trader.admin.ctl.market_render_observe import (
    LinkSample,
    WatchSample,
    WorstSymbol,
    book_block_lines,
    sync_lines,
    watch_cancelled_lines,
    watch_end_lines,
    watch_header_lines,
    watch_tick_lines,
)
from trader.admin.ctl.render import LINE_WIDTH, MAX_ROWS
from trader.sys.marketcheck.facts import MarketFacts, WatchFacts
from trader_domain.clock import NS_PER_S
from trader_domain.contract_family import ContractVenue
from trader_domain.market_quality import DataState, GlobalState, LinkPhase
from trader_domain.order_book import (
    BookJoin,
    BookState,
    DepthSnapshot,
    JoinRule,
    LocalOrderBook,
    SyncOutcome,
)

CHINESE = "币安人生USDT"
START_UTC_NS = 1_791_619_800 * NS_PER_S


def counts(**states: int) -> tuple[tuple[DataState, int], ...]:
    return tuple((state, states.get(state.value, 0)) for state in DataState)


def sample(**overrides: object) -> WatchSample:
    fields: dict[str, object] = {
        "elapsed_s": 10.0,
        "utc_ns": START_UTC_NS,
        "global_state": GlobalState.OK,
        "gate_open": True,
        "counts": counts(FRESH=560, QUIET=258),
        "excluded": 135,
        "worst": (),
        "lag_p50": 105.0,
        "lag_p95": 330.0,
        "loop_p99": 3.0,
        "links": (
            LinkSample(link="fstream/public", phase=LinkPhase.LIVE, frames=2_030),
            LinkSample(link="fstream/market", phase=LinkPhase.LIVE, frames=270),
        ),
        "pool_used": 12,
        "pool_limit": 2_400,
        "reconnects": 0,
        "resyncs": 0,
    }
    fields.update(overrides)
    return WatchSample(**fields)  # type: ignore[arg-type]


def text(lines: list[str]) -> str:
    """The lines as one text, every run of white space one space (a wrap is not content)."""
    return " ".join(" ".join(lines).split())


# --- the blocks of the watch ----------------------------------------------------------------------


def test_a_block_is_ascii_append_only_and_fits_the_width() -> None:
    lines = watch_tick_lines(
        sample(worst=(WorstSymbol(symbol=CHINESE, state=DataState.STALE, reason="MD-10.X"),)), None
    )
    assert lines
    assert all(line.isascii() for line in lines)
    assert all(len(line) <= LINE_WIDTH for line in lines), max(lines, key=len)
    raw = "\n".join(lines)  # not flattened: a carriage return or an escape must stay visible
    assert "\r" not in raw
    assert "\x1b" not in raw
    body = text(lines)
    assert "\\u5e01\\u5b89\\u4eba\\u751f" in body  # the Chinese symbol, escaped


def test_a_block_opens_with_the_time_the_state_and_the_gate() -> None:
    lines = watch_tick_lines(sample(), None)
    assert lines[0][:8] == "08:10:00"  # the time of day, UTC
    assert "+  10 s" in lines[0]
    assert "OK  gate OPEN" in lines[0]
    closed = watch_tick_lines(sample(global_state=GlobalState.NO_TRADE, gate_open=False), None)
    assert "NO_TRADE  gate CLOSED" in closed[0]


def test_fresh_and_quiet_are_always_shown_and_the_other_states_only_when_a_symbol_is_in_them() -> (
    None
):
    head = watch_tick_lines(sample(counts=counts(FRESH=3, STALE=2, UNKNOWN=1)), None)[0]
    assert "FRESH 3" in head
    assert "QUIET 0" in head
    assert "STALE 2" in head
    assert "UNKNOWN 1" in head
    assert "GAP" not in head
    assert "LAGGING" not in head
    assert "| EXCLUDED 135" in head


def test_the_worst_symbols_are_named_with_their_state_and_first_rule() -> None:
    worst = (
        WorstSymbol(symbol="AAAUSDT", state=DataState.DISCONNECTED, reason="MD-01.X"),
        WorstSymbol(symbol="BBBUSDT", state=DataState.STALE, reason=""),
        WorstSymbol(symbol="CCCUSDT", state=DataState.LAGGING, reason="MD-05.Y"),
    )
    body = text(watch_tick_lines(sample(worst=worst), None))
    assert "AAAUSDT DISCONNECTED (MD-01.X); BBBUSDT STALE; CCCUSDT LAGGING (MD-05.Y)" in body


def test_without_a_bad_symbol_the_block_says_so() -> None:
    assert "none (no symbol is worse than QUIET)" in text(watch_tick_lines(sample(), None))


def test_the_message_rate_of_a_link_is_the_frames_since_the_previous_block() -> None:
    first = sample(elapsed_s=10.0)
    second = sample(
        elapsed_s=20.0,
        links=(
            LinkSample(link="fstream/public", phase=LinkPhase.LIVE, frames=4_030),
            LinkSample(link="fstream/market", phase=LinkPhase.LIVE, frames=470),
        ),
    )
    body = text(watch_tick_lines(second, first))
    assert "fstream/public 200/s" in body
    assert "fstream/market 20/s" in body
    since_start = text(watch_tick_lines(first, None))
    assert "fstream/public 203/s" in since_start
    assert "fstream/market 27/s" in since_start


def test_a_link_that_is_not_live_shows_its_phase_instead_of_a_rate() -> None:
    down = sample(
        links=(
            LinkSample(link="fstream/public", phase=LinkPhase.RECONNECTING, frames=10),
            LinkSample(link="fstream/market", phase=LinkPhase.LIVE, frames=270),
        )
    )
    body = text(watch_tick_lines(down, None))
    assert "fstream/public RECONNECTING" in body
    assert "fstream/market 27/s" in body


def test_a_rate_over_no_time_is_not_read_and_no_link_is_said() -> None:
    same = sample(elapsed_s=10.0)
    assert "fstream/public not read" in text(watch_tick_lines(same, same))
    assert "no WebSocket link" in text(watch_tick_lines(sample(links=()), None))


def test_the_pipes_line_shows_the_weight_the_reconnects_and_the_resyncs() -> None:
    body = text(watch_tick_lines(sample(reconnects=2, resyncs=7), None))
    assert "REST weight 12 of 2400 a minute (0.5%)" in body
    assert "reconnects 2" in body
    assert "resyncs 7" in body


def test_what_was_not_read_says_not_read() -> None:
    body = text(
        watch_tick_lines(
            sample(lag_p50=None, lag_p95=None, loop_p99=None, pool_used=None, pool_limit=None),
            None,
        )
    )
    assert "lag p50 not read p95 not read" in body
    assert "loop lag p99 not read" in body
    assert "REST weight not read" in body
    assert "REST weight 5 a minute" in text(
        watch_tick_lines(sample(pool_used=5, pool_limit=None), None)
    )


def test_a_long_block_wraps_inside_the_width() -> None:
    many = tuple(
        LinkSample(link=f"fstream/public-{index}", phase=LinkPhase.LIVE, frames=100 * index)
        for index in range(1, 7)
    )
    lines = watch_tick_lines(
        sample(
            links=many, counts=counts(FRESH=1, **{s.value: 99 for s in DataState if s.rank > 1})
        ),
        None,
    )
    assert all(len(line) <= LINE_WIDTH for line in lines)


def test_the_header_names_the_window_the_interval_the_watch_set_and_ctrl_c() -> None:
    watch = WatchFacts(
        requested=("BTCUSDT", "NOSUCHUSDT"),
        watched=("BTCUSDT",),
        unknown=("NOSUCHUSDT",),
        not_trading=("OMGUSDT",),
        over_limit=("ZZZUSDT",),
    )
    lines = watch_header_lines(watch, utc_ns=START_UTC_NS, seconds=900, interval_s=10)
    body = text(lines)
    assert "MARKET WATCH 2026-" in lines[0]
    assert "window 900 s, a block every 10 s" in lines[0]
    assert "1 symbol: BTCUSDT" in body
    assert "refused, not listed: NOSUCHUSDT" in body
    assert "refused, not TRADING: OMGUSDT" in body
    assert "refused, over the limit: ZZZUSDT" in body
    assert "Ctrl+C ends the window early" in body
    assert all(len(line) <= LINE_WIDTH and line.isascii() for line in lines)


def test_the_end_of_the_window_says_how_it_ended() -> None:
    assert "WATCH ENDED after 900 s: the window elapsed" in text(
        watch_end_lines(observed_s=900.2, interrupted=False)
    )
    assert "WATCH ENDED after 123 s: stopped by Ctrl+C" in text(
        watch_end_lines(observed_s=123.4, interrupted=True)
    )
    assert "nothing is verified" in text(watch_cancelled_lines())


# --- the synchronisation of a book ----------------------------------------------------------------


def join_of(book: LocalOrderBook) -> BookJoin:
    join = book.last_join
    assert join is not None
    return join


def step_lines(join: BookJoin | None, state: BookState = BookState.SYNCED) -> list[str]:
    return sync_lines(join, state)


def test_a_join_by_straddle_shows_the_seven_steps_and_the_rule() -> None:
    book = new_book()
    for first, last, prev in ((80, 85, 70), (96, 110, 95), (111, 120, 110)):
        book.buffer(make_delta(first, last, prev))
    book.load_snapshot(base_snapshot(100))
    body = text(step_lines(join_of(book)))
    assert "1 events buffered when the snapshot was loaded" in body
    assert "2 snapshot lastUpdateId L" in body
    assert "3 events dropped, because u < L" in body
    assert "4 first event kept" in body
    assert "5 rule that matched" in body
    assert "6 events applied after it" in body
    assert "7 result of the join" in body
    assert "STRADDLE U <= L <= u (the snapshot lies inside the event)" in body
    assert "U 96 u 110 pu 95" in body
    assert body.count("....") >= 7
    steps = [line for line in step_lines(join_of(book)) if line[:2] == "  " and line[2:3].isdigit()]
    assert [line.split()[0] for line in steps] == ["1", "2", "3", "4", "5", "6", "7"]


def test_a_join_by_successor_names_the_other_rule() -> None:
    book = new_book()
    book.buffer(make_delta(101, 110, 100))
    book.load_snapshot(base_snapshot(100))
    body = text(step_lines(join_of(book)))
    assert "SUCCESSOR pu == L" in body
    assert "STRADDLE" not in body


def test_a_seeded_book_waits_and_says_which_event_it_waits_for() -> None:
    body = text(step_lines(join_of(seeded_book(100)), BookState.SEEDED))
    assert "none yet: no event had arrived when the snapshot was loaded" in body
    assert "not yet: the book is SEEDED and waits for the first event with u >= L" in body
    assert "SEEDED (waiting for the first event)" in body


def test_a_stale_snapshot_is_said_to_be_older_than_the_events() -> None:
    book = new_book()
    book.buffer(make_delta(120, 130, 110))
    book.load_snapshot(base_snapshot(100))
    body = text(step_lines(join_of(book), BookState.STALE_SNAPSHOT))
    assert "U 120 u 130 pu 110" in body
    assert "none: U > L and pu != L" in body
    assert "NEEDS_NEW_SNAPSHOT" in body


@pytest.mark.parametrize(
    ("outcome", "word"),
    [(SyncOutcome.GAP, "GAP (the chain broke)"), (SyncOutcome.INVALID, "INVALID (the book")],
)
def test_a_join_that_failed_says_how(outcome: SyncOutcome, word: str) -> None:
    join = replace(join_of(seeded_book(100)), outcome=outcome)
    assert word in text(step_lines(join, BookState.DESYNC))


def test_without_a_snapshot_there_is_no_join_to_show() -> None:
    body = text(step_lines(None, BookState.BUFFERING))
    assert "no snapshot was loaded in this window (the book is BUFFERING)" in body
    assert "1 events buffered" not in body


def test_every_rule_has_a_sentence() -> None:
    assert set(render._RULE_TEXT) == set(JoinRule)


# --- the block of a book --------------------------------------------------------------------------


def facts_with_book(join: BookJoin | None, **overrides: Any) -> MarketFacts:
    health = book_health("BTCUSDT", join=join, **overrides)
    return replace(
        healthy_facts(),
        watch=WatchFacts(requested=("BTCUSDT",), watched=("BTCUSDT",)),
        diagnostics=make_diagnostics(books=(health,)),
    )


def block(view_levels: int = 3, snapshot: DepthSnapshot | None = None) -> list[str]:
    book = LocalOrderBook("BTCUSDT", 100, 3)
    book.load_snapshot(base_snapshot(100) if snapshot is None else snapshot)
    facts = facts_with_book(book.last_join)
    return book_block_lines(
        facts,
        symbol="BTCUSDT",
        record=None,
        view=book.view(None),
        levels=view_levels,
        snapshot_limit=1_000,
        seconds=30,
    )


def test_the_book_block_shows_the_touch_the_spread_and_the_levels() -> None:
    body = text(block())
    assert "TOP bid 100 x 5 ask 101 x 5 spread 1 (99.50 bps)" in body
    assert "LEVELS top 3 per side" in body
    assert "5 100 | 101 5" in body
    assert "4 99 | 102 4" in body
    assert "3 98 | 103 3" in body


def rows_of_levels(lines: list[str]) -> list[str]:
    return [line for line in lines if "  |  " in line]


def test_the_levels_are_limited_to_what_was_asked_and_to_the_rows_of_a_table() -> None:
    assert len(rows_of_levels(block(view_levels=2))) == 2
    assert len(rows_of_levels(block(view_levels=MAX_ROWS))) == 4  # the book holds four levels


TIGHT_BIDS = (("100.00", "5"), ("99.99", "4"), ("99.98", "3"), ("99.97", "2"))
TIGHT_ASKS = (("100.01", "5"), ("100.02", "4"), ("100.03", "3"), ("100.04", "2"))


def test_depth_within_the_bands_is_at_least_when_the_snapshot_does_not_reach() -> None:
    # a snapshot cut at four levels a side reaches 3 bps from the touch: every band is censored
    cut = text(block(snapshot=make_snapshot(100, TIGHT_BIDS, TIGHT_ASKS, requested_limit=4)))
    assert cut.count("(at least)") == 6
    assert cut.count("[known to 3.0 bps]") == 2
    # a snapshot that asked for 1000 levels and got four holds the whole side
    whole = text(block(snapshot=make_snapshot(100, TIGHT_BIDS, TIGHT_ASKS, requested_limit=1_000)))
    assert "(at least)" not in whole
    assert whole.count("[whole side known]") == 2
    assert whole.count("BID 5 bps") == 1
    assert whole.count("ASK 5 bps") == 1


def test_the_book_block_is_ascii_and_fits_the_width() -> None:
    lines = block()
    assert all(line.isascii() and len(line) <= LINE_WIDTH for line in lines), max(lines, key=len)


def test_the_book_block_without_a_usable_book_says_so() -> None:
    facts = facts_with_book(None, state=BookState.BUFFERING)
    lines = book_block_lines(
        facts,
        symbol="BTCUSDT",
        record=None,
        view=None,
        levels=5,
        snapshot_limit=1_000,
        seconds=30,
    )
    body = text(lines)
    assert "no usable book to show (state BUFFERING)" in body
    assert "no snapshot was loaded in this window" in body


def test_the_counters_of_the_chain_and_of_the_top_check_are_shown() -> None:
    body = text(block())
    assert "depth events applied" in body
    assert "pu chain breaks 0" in body
    assert "top cross-check against bookTicker: matched 40 mismatched 0 streak 0" in body


def test_the_last_anomaly_of_the_book_is_shown_as_ascii() -> None:
    health = book_health("BTCUSDT", join=None, last_anomaly="gap in " + CHINESE)
    facts = replace(
        healthy_facts(),
        watch=WatchFacts(requested=("BTCUSDT",), watched=("BTCUSDT",)),
        diagnostics=make_diagnostics(books=(health,)),
    )
    lines = book_block_lines(
        facts, symbol="BTCUSDT", record=None, view=None, levels=5, snapshot_limit=1_000, seconds=1
    )
    assert "last anomaly of the book: gap in " in text(lines)
    assert all(line.isascii() for line in lines)


def test_a_coin_m_book_says_its_quantities_are_contracts() -> None:
    from tests.unit.marketcheck.support import record_of  # noqa: PLC0415

    record = record_of("BTCUSD_PERP")
    assert record.venue is ContractVenue.COIN_M
    book = LocalOrderBook("BTCUSD_PERP", 100, 3)
    book.load_snapshot(base_snapshot(100))
    facts = facts_with_book(book.last_join)
    lines = book_block_lines(
        facts,
        symbol="BTCUSD_PERP",
        record=record,
        view=book.view(None),
        levels=3,
        snapshot_limit=1_000,
        seconds=30,
    )
    body = text(lines)
    assert "contracts quantity" in body
    assert "snapshot from dapi limit 1000" in body
