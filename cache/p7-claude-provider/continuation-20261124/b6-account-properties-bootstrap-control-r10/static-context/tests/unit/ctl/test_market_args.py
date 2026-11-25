"""The arguments of ``market universe`` and ``market check`` (Phase 3, task T16).

A usage error carries no text: nothing that was typed can come back out. The words of ``--family``
and ``--families`` are the four of the plan; a symbol keeps every character that is not an ASCII
letter (five TRADING symbols are Chinese).
"""

import pytest

from trader.admin.ctl.market_args import (
    DEFAULT_CHECK_SECONDS,
    FAMILY_WORDS,
    MarketUsageError,
    parse_check_arguments,
    parse_universe_arguments,
)
from trader.sys.marketcheck.runner import MAX_REQUESTED_SYMBOLS, MAX_WINDOW_S
from trader_domain.contract_family import ContractFamily
from trader_domain.exchange_models import SYMBOL_MAX_LENGTH


def test_the_four_family_words_name_the_families_of_the_user() -> None:
    assert set(FAMILY_WORDS) == {"perp", "quarterly", "tradfi", "coinm"}
    assert FAMILY_WORDS["perp"] == {ContractFamily.CRYPTO_PERPETUAL}
    assert FAMILY_WORDS["quarterly"] == {ContractFamily.QUARTERLY_DELIVERY}
    assert FAMILY_WORDS["tradfi"] == {ContractFamily.TRADIFI_PERPETUAL}
    assert FAMILY_WORDS["coinm"] == {
        ContractFamily.COIN_M_PERPETUAL,
        ContractFamily.COIN_M_DELIVERY,
    }
    named = set().union(*FAMILY_WORDS.values())
    assert named == set(ContractFamily) - {ContractFamily.UNKNOWN}


# --- market universe -----------------------------------------------------------------------------


def test_universe_without_arguments_means_every_family() -> None:
    assert parse_universe_arguments([]).families == frozenset()


@pytest.mark.parametrize("word", sorted(FAMILY_WORDS))
def test_universe_takes_one_family_word_in_either_spelling(word: str) -> None:
    expected = FAMILY_WORDS[word]
    assert parse_universe_arguments(["--family", word]).families == expected
    assert parse_universe_arguments([f"--family={word.upper()}"]).families == expected


@pytest.mark.parametrize(
    "argv",
    [
        ["--family"],
        ["--family", ""],
        ["--family", "bogus"],
        ["--family", "perp", "--family", "coinm"],
        ["--family=perp", "--family=perp"],
        ["--families", "perp"],
        ["--bogus"],
        ["perp"],
        ["--family", "perp", "extra"],
        ["--all"],
    ],
)
def test_universe_refuses_what_does_not_fit(argv: list[str]) -> None:
    with pytest.raises(MarketUsageError):
        parse_universe_arguments(argv)


# --- market check --------------------------------------------------------------------------------


def test_check_without_arguments_watches_the_reference_set_for_the_default_window() -> None:
    parsed = parse_check_arguments([])
    assert parsed.seconds == DEFAULT_CHECK_SECONDS == 60
    assert parsed.symbols == ()
    assert parsed.families == frozenset()
    assert parsed.show_all is False


def test_check_reads_every_option() -> None:
    parsed = parse_check_arguments(["--seconds", "30", "--symbols", "btcusdt, ethusdt", "--all"])
    assert (parsed.seconds, parsed.symbols, parsed.show_all) == (30, ("BTCUSDT", "ETHUSDT"), True)
    inline = parse_check_arguments(["--seconds=90", "--families=perp,coinm"])
    assert inline.seconds == 90
    assert inline.families == FAMILY_WORDS["perp"] | FAMILY_WORDS["coinm"]


@pytest.mark.parametrize("seconds", [1, 60, MAX_WINDOW_S])
def test_check_accepts_the_edges_of_the_window(seconds: int) -> None:
    assert parse_check_arguments(["--seconds", str(seconds)]).seconds == seconds


@pytest.mark.parametrize(
    "seconds", ["0", str(MAX_WINDOW_S + 1), "-5", "1.5", "abc", "", "1e2", "٣٠"]
)
def test_check_refuses_a_window_outside_one_second_to_one_hour(seconds: str) -> None:
    with pytest.raises(MarketUsageError):
        parse_check_arguments(["--seconds", seconds])


def test_a_symbol_keeps_the_characters_that_are_not_ascii_letters() -> None:
    parsed = parse_check_arguments(["--symbols", "币安人生usdt,btcusdt_261225,btc-usd"])
    assert parsed.symbols == ("币安人生USDT", "BTCUSDT_261225", "BTC-USD")


@pytest.mark.parametrize(
    "symbols",
    [
        "",
        ",",
        "BTCUSDT,",
        "BTCUSDT,,ETHUSDT",
        "BTC USDT",
        "BTCUSDT,BTCUSDT",
        "btcusdt,BTCUSDT",
        "BTC/USDT",
        "BTC?x=1",
        "BTC\x1b[31m",
        "BTC\nUSDT",
        "A" * (SYMBOL_MAX_LENGTH + 1),
        ",".join(f"S{number}USDT" for number in range(MAX_REQUESTED_SYMBOLS + 1)),
    ],
)
def test_check_refuses_a_symbol_list_that_is_not_a_list_of_distinct_symbols(symbols: str) -> None:
    with pytest.raises(MarketUsageError):
        parse_check_arguments(["--symbols", symbols])


def test_a_symbol_may_be_as_long_as_the_exchange_allows() -> None:
    longest = "A" * SYMBOL_MAX_LENGTH
    assert parse_check_arguments(["--symbols", longest]).symbols == (longest,)


def test_check_accepts_the_most_symbols_a_plan_may_name() -> None:
    names = [f"S{number}USDT" for number in range(MAX_REQUESTED_SYMBOLS)]
    assert len(parse_check_arguments(["--symbols", ",".join(names)]).symbols) == 100


@pytest.mark.parametrize(
    "argv",
    [
        ["--seconds"],
        ["--seconds", "60", "--seconds", "30"],
        ["--symbols"],
        ["--symbols", "BTCUSDT", "--symbols", "ETHUSDT"],
        ["--families"],
        ["--families", "perp,bogus"],
        ["--families", ""],
        ["--families", "perp", "--families", "coinm"],
        ["--symbols", "BTCUSDT", "--families", "perp"],
        ["--all", "--all"],
        ["--all=1"],
        ["--family", "perp"],
        ["--bogus"],
        ["extra"],
        ["--seconds", "60", "extra"],
    ],
)
def test_check_refuses_what_does_not_fit(argv: list[str]) -> None:
    with pytest.raises(MarketUsageError):
        parse_check_arguments(argv)


def test_the_usage_error_carries_no_text() -> None:
    typed = "TYPED-CANARY-0001"
    with pytest.raises(MarketUsageError) as caught:
        parse_check_arguments(["--symbols", f"{typed} X"])
    assert str(caught.value) == ""
    assert caught.value.__cause__ is None
