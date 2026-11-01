"""The arguments of ``market watch``, ``book``, ``candles`` and ``bootstrap`` (Phase 3, task T17).

As for the first two commands: a usage error carries no text, nothing that was typed comes back
out, a flag is given once, a symbol keeps every character that is not an ASCII letter (five TRADING
symbols are Chinese). The numbers are the ones of the plan: ``watch`` every 5 s, ``book`` 5 levels,
``candles`` 100 bars of 499 at most, the three scopes of ``bootstrap``.
"""

import pytest

from trader.admin.ctl.market_args import (
    DEFAULT_BOOK_LEVELS,
    DEFAULT_BOOK_SECONDS,
    DEFAULT_CANDLE_LIMIT,
    DEFAULT_INTERVAL_S,
    DEFAULT_TIMEFRAME,
    DEFAULT_VERIFY_SECONDS,
    DEFAULT_WATCH_SECONDS,
    FAMILY_WORDS,
    MAX_BOOK_LEVELS,
    MAX_CANDLE_LIMIT,
    MAX_INTERVAL_S,
    MAX_WATCH_SECONDS,
    MarketUsageError,
    parse_book_arguments,
    parse_bootstrap_arguments,
    parse_candles_arguments,
    parse_watch_arguments,
)
from trader.admin.ctl.render import MAX_ROWS
from trader.sys.marketcheck.runner import MAX_REQUESTED_SYMBOLS, MAX_WINDOW_S
from trader_domain.candles import PAGE_LIMIT, HistoryScope, Timeframe
from trader_domain.exchange_models import SYMBOL_MAX_LENGTH
from trader_domain.market_models import StreamHost

# --- market watch ---------------------------------------------------------------------------------


def test_watch_without_arguments_watches_the_reference_set_with_the_defaults_of_the_plan() -> None:
    parsed = parse_watch_arguments([])
    assert (parsed.seconds, parsed.interval_s) == (DEFAULT_WATCH_SECONDS, DEFAULT_INTERVAL_S)
    assert DEFAULT_INTERVAL_S == 5
    assert parsed.symbols == ()
    assert parsed.families == frozenset()
    assert parsed.show_all is False


def test_watch_reads_every_option_in_either_spelling() -> None:
    parsed = parse_watch_arguments(
        ["--seconds", "900", "--interval-s=10", "--symbols", "btcusdt, ethusdt", "--all"]
    )
    assert (parsed.seconds, parsed.interval_s, parsed.symbols) == (
        900,
        10,
        ("BTCUSDT", "ETHUSDT"),
    )
    assert parsed.show_all is True
    families = parse_watch_arguments(["--families=perp,coinm"])
    assert families.families == FAMILY_WORDS["perp"] | FAMILY_WORDS["coinm"]


@pytest.mark.parametrize("seconds", [1, 300, MAX_WATCH_SECONDS])
def test_watch_accepts_a_window_up_to_a_day(seconds: int) -> None:
    assert parse_watch_arguments(["--seconds", str(seconds)]).seconds == seconds
    assert MAX_WATCH_SECONDS > MAX_WINDOW_S  # a watch may run longer than a check


@pytest.mark.parametrize("seconds", ["0", str(MAX_WATCH_SECONDS + 1), "-1", "1.5", "x", "", "٣"])
def test_watch_refuses_a_window_outside_one_second_to_one_day(seconds: str) -> None:
    with pytest.raises(MarketUsageError):
        parse_watch_arguments(["--seconds", seconds])


@pytest.mark.parametrize("interval", [1, 5, MAX_INTERVAL_S])
def test_watch_accepts_an_interval_from_one_second_to_an_hour(interval: int) -> None:
    assert parse_watch_arguments(["--interval-s", str(interval)]).interval_s == interval


@pytest.mark.parametrize("interval", ["0", str(MAX_INTERVAL_S + 1), "-5", "2.5", "five", ""])
def test_watch_refuses_an_interval_outside_one_second_to_one_hour(interval: str) -> None:
    with pytest.raises(MarketUsageError):
        parse_watch_arguments(["--interval-s", interval])


@pytest.mark.parametrize(
    "argv",
    [
        ["--seconds"],
        ["--seconds", "60", "--seconds", "30"],
        ["--interval-s", "5", "--interval-s", "6"],
        ["--symbols", "BTCUSDT", "--families", "perp"],
        ["--symbols", "BTCUSDT,BTCUSDT"],
        ["--symbols", "BTC USDT"],
        ["--families", "perp,bogus"],
        ["--all", "--all"],
        ["--all=1"],
        ["--host", "fstream"],
        ["BTCUSDT"],
        ["--bogus"],
    ],
)
def test_watch_refuses_what_does_not_fit(argv: list[str]) -> None:
    with pytest.raises(MarketUsageError):
        parse_watch_arguments(argv)


def test_watch_accepts_the_most_symbols_a_plan_may_name() -> None:
    names = [f"S{number}USDT" for number in range(MAX_REQUESTED_SYMBOLS)]
    assert len(parse_watch_arguments(["--symbols", ",".join(names)]).symbols) == 100
    with pytest.raises(MarketUsageError):
        parse_watch_arguments(["--symbols", ",".join([*names, "ONEMOREUSDT"])])


# --- market book ----------------------------------------------------------------------------------


def test_book_takes_the_symbol_first_and_has_the_defaults_of_the_plan() -> None:
    parsed = parse_book_arguments(["btcusdt"])
    assert parsed.symbol == "BTCUSDT"
    assert (parsed.seconds, parsed.levels, parsed.host) == (
        DEFAULT_BOOK_SECONDS,
        DEFAULT_BOOK_LEVELS,
        None,
    )
    assert DEFAULT_BOOK_LEVELS == 5


def test_book_reads_every_option() -> None:
    parsed = parse_book_arguments(
        ["BTCUSD_PERP", "--seconds", "30", "--levels=10", "--host", "fstream"]
    )
    assert (parsed.symbol, parsed.seconds, parsed.levels) == ("BTCUSD_PERP", 30, 10)
    assert parsed.host is StreamHost.FSTREAM
    assert parse_book_arguments(["BTCUSD_PERP", "--host=DSTREAM"]).host is StreamHost.DSTREAM


def test_book_keeps_a_symbol_that_is_not_ascii() -> None:
    assert parse_book_arguments(["币安人生usdt"]).symbol == "币安人生USDT"


@pytest.mark.parametrize("levels", [1, 5, MAX_BOOK_LEVELS])
def test_book_accepts_one_level_up_to_the_rows_of_a_table(levels: int) -> None:
    assert parse_book_arguments(["BTCUSDT", "--levels", str(levels)]).levels == levels
    assert MAX_BOOK_LEVELS == MAX_ROWS


@pytest.mark.parametrize("levels", ["0", str(MAX_BOOK_LEVELS + 1), "-1", "2.5", "all", ""])
def test_book_refuses_levels_outside_one_to_the_rows_of_a_table(levels: str) -> None:
    with pytest.raises(MarketUsageError):
        parse_book_arguments(["BTCUSDT", "--levels", levels])


@pytest.mark.parametrize("seconds", ["0", str(MAX_WINDOW_S + 1), "-1", "x", ""])
def test_book_refuses_a_window_outside_one_second_to_one_hour(seconds: str) -> None:
    with pytest.raises(MarketUsageError):
        parse_book_arguments(["BTCUSDT", "--seconds", seconds])


@pytest.mark.parametrize(
    "argv",
    [
        [],
        ["--seconds", "30"],
        ["--seconds", "30", "BTCUSDT"],
        ["BTCUSDT", "ETHUSDT"],
        ["BTC USDT"],
        ["BTC/USDT"],
        ["BTCUSDT,ETHUSDT"],
        ["A" * (SYMBOL_MAX_LENGTH + 1)],
        ["BTCUSDT", "--host"],
        ["BTCUSDT", "--host", "binance"],
        ["BTCUSDT", "--host", "fstream", "--host", "dstream"],
        ["BTCUSDT", "--host", ""],
        ["BTCUSDT", "--seconds", "5", "--seconds", "6"],
        ["BTCUSDT", "--all"],
        ["BTCUSDT", "--symbols", "ETHUSDT"],
    ],
)
def test_book_refuses_what_does_not_fit(argv: list[str]) -> None:
    with pytest.raises(MarketUsageError):
        parse_book_arguments(argv)


# --- market candles -------------------------------------------------------------------------------


def test_candles_has_the_defaults_of_the_plan() -> None:
    parsed = parse_candles_arguments(["BTCUSDT"])
    assert parsed.symbol == "BTCUSDT"
    assert parsed.timeframe is DEFAULT_TIMEFRAME is Timeframe.H1
    assert parsed.limit == DEFAULT_CANDLE_LIMIT == 100
    assert parsed.verify is False
    assert parsed.seconds == DEFAULT_VERIFY_SECONDS


def test_candles_reads_every_option() -> None:
    parsed = parse_candles_arguments(
        ["ethusdt", "--tf", "15m", "--limit=250", "--verify", "--seconds", "200"]
    )
    assert (parsed.symbol, parsed.timeframe, parsed.limit) == ("ETHUSDT", Timeframe.M15, 250)
    assert (parsed.verify, parsed.seconds) == (True, 200)


@pytest.mark.parametrize("word", [frame.value for frame in Timeframe])
def test_candles_takes_each_of_the_eight_timeframes(word: str) -> None:
    assert parse_candles_arguments(["BTCUSDT", "--tf", word]).timeframe.value == word


@pytest.mark.parametrize("word", ["1s", "1M", "2h", "1H", "1w", "60", "", "1 m", "15m "[:-1] + "x"])
def test_candles_refuses_a_timeframe_that_is_not_one_of_the_eight(word: str) -> None:
    with pytest.raises(MarketUsageError):
        parse_candles_arguments(["BTCUSDT", "--tf", word])


@pytest.mark.parametrize("limit", [1, 100, MAX_CANDLE_LIMIT])
def test_candles_accepts_a_limit_up_to_one_page(limit: int) -> None:
    assert parse_candles_arguments(["BTCUSDT", "--limit", str(limit)]).limit == limit
    assert MAX_CANDLE_LIMIT == PAGE_LIMIT == 499


@pytest.mark.parametrize("limit", ["0", "500", "1000", "1500", "-1", "1.5", "all", ""])
def test_candles_refuses_a_limit_above_one_page_of_499(limit: str) -> None:
    with pytest.raises(MarketUsageError):
        parse_candles_arguments(["BTCUSDT", "--limit", limit])


def test_candles_seconds_belong_to_the_verification_alone() -> None:
    assert parse_candles_arguments(["BTCUSDT", "--verify", "--seconds", "60"]).seconds == 60
    with pytest.raises(MarketUsageError):
        parse_candles_arguments(["BTCUSDT", "--seconds", "60"])
    with pytest.raises(MarketUsageError):
        parse_candles_arguments(["BTCUSDT", "--verify", "--seconds", str(MAX_WINDOW_S + 1)])


@pytest.mark.parametrize(
    "argv",
    [
        [],
        ["--tf", "1h"],
        ["BTCUSDT", "ETHUSDT"],
        ["BTCUSDT", "--tf"],
        ["BTCUSDT", "--tf", "1h", "--tf", "4h"],
        ["BTCUSDT", "--limit", "10", "--limit", "20"],
        ["BTCUSDT", "--verify", "--verify"],
        ["BTCUSDT", "--verify=1"],
        ["BTCUSDT", "--run"],
        ["BTCUSDT", "--host", "fstream"],
        ["BTC USDT"],
    ],
)
def test_candles_refuses_what_does_not_fit(argv: list[str]) -> None:
    with pytest.raises(MarketUsageError):
        parse_candles_arguments(argv)


# --- market bootstrap -----------------------------------------------------------------------------


def test_bootstrap_without_arguments_chooses_nothing_and_does_not_run() -> None:
    parsed = parse_bootstrap_arguments([])
    assert parsed.scope is None
    assert parsed.frames == ()
    assert parsed.run is False


@pytest.mark.parametrize("scope", list(HistoryScope))
def test_bootstrap_takes_each_of_the_three_scopes(scope: HistoryScope) -> None:
    assert parse_bootstrap_arguments(["--scope", scope.value]).scope is scope
    assert parse_bootstrap_arguments([f"--scope={scope.value.upper()}"]).scope is scope
    assert {scope.value for scope in HistoryScope} == {"watch", "universe", "universe-full"}


def test_bootstrap_run_is_a_switch_and_frames_are_a_list_of_timeframes() -> None:
    parsed = parse_bootstrap_arguments(["--run", "--scope", "watch", "--frames", "1h, 4h,1d"])
    assert parsed.run is True
    assert parsed.frames == (Timeframe.H1, Timeframe.H4, Timeframe.D1)


@pytest.mark.parametrize(
    "argv",
    [
        ["--scope"],
        ["--scope", "all"],
        ["--scope", "universe_full"],
        ["--scope", ""],
        ["--scope", "watch", "--scope", "universe"],
        ["--frames"],
        ["--frames", ""],
        ["--frames", "1h,"],
        ["--frames", "1h,1h"],
        ["--frames", "1h,2h"],
        ["--frames", "1s"],
        ["--run", "--run"],
        ["--run=1"],
        ["--seconds", "10"],
        ["watch"],
        ["--bogus"],
    ],
)
def test_bootstrap_refuses_what_does_not_fit(argv: list[str]) -> None:
    with pytest.raises(MarketUsageError):
        parse_bootstrap_arguments(argv)


# --- all of them ----------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "parse",
    [
        parse_watch_arguments,
        parse_book_arguments,
        parse_candles_arguments,
        parse_bootstrap_arguments,
    ],
)
def test_a_usage_error_carries_no_text_and_no_cause(parse: object) -> None:
    typed = "TYPED-CANARY-0001"
    with pytest.raises(MarketUsageError) as caught:
        parse([typed, f"--bogus={typed}"])  # type: ignore[operator]
    assert str(caught.value) == ""
    assert caught.value.__cause__ is None
    assert typed not in repr(caught.value)
