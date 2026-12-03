"""The data checks (Phase 3, task T15): mark, book top, price, local books, candles and breadth.

Each check has the baseline PASS of ``healthy_facts`` and one change that moves it to WARN, FAIL or
UNKNOWN. The two rules the checks must keep (plan D10, D18, D23): QUIET (a silent top that a REST
read proved unchanged) is a WARN with a reason and never a FAIL, and EXCLUDED symbols are shown and
never scored.
"""

import re
from collections.abc import Iterable
from dataclasses import replace
from typing import Final

import pytest

from tests.unit.marketcheck.support import (
    book_health,
    global_verdict_of,
    healthy_books,
    healthy_facts,
    input_verdict,
    make_diagnostics,
    scored_verdict,
)
from trader.marketdata.book_sync import SyncCounters
from trader.sys.marketcheck.checks_data import (
    CHECK_BOOK_TOP,
    CHECK_BREADTH,
    CHECK_CANDLES,
    CHECK_MARK,
    CHECK_PRICE,
    book_check_id,
    book_checks,
    check_book_top,
    check_breadth,
    check_candles,
    check_mark,
    check_price,
    check_pu_chain,
    check_top_crosscheck,
)
from trader.sys.marketcheck.facts import MarketFacts
from trader.sys.preflight.model import CheckResult, CheckStatus
from trader_domain.market_quality import (
    DataState,
    InputKind,
    InputVerdict,
    Reason,
    aggregate_global,
    status_of,
)
from trader_domain.order_book import BookState

PASS: Final = CheckStatus.PASS
WARN: Final = CheckStatus.WARN
FAIL: Final = CheckStatus.FAIL
UNKNOWN: Final = CheckStatus.UNKNOWN
BOOK_ID: Final = re.compile(r"^MI-Q03\.book\.\d+$")


def with_inputs(facts: MarketFacts, symbol: str, *inputs: InputVerdict) -> MarketFacts:
    """``facts`` with the verdict of one symbol rebuilt: those inputs replaced, the rest FRESH."""
    old = next(item for item in facts.verdicts if item.symbol == symbol)
    has_book = any(item.kind is InputKind.BOOK for item in old.inputs)
    has_candles = any(item.kind is InputKind.CANDLES for item in old.inputs)
    new = scored_verdict(symbol, inputs, book=has_book, candles=has_candles)
    return replace(
        facts, verdicts=tuple(new if item.symbol == symbol else item for item in facts.verdicts)
    )


def with_many(
    facts: MarketFacts, symbols: Iterable[str], kind: InputKind, state: DataState, **kw: object
) -> MarketFacts:
    """``facts`` with the same non-FRESH ``kind`` input on several symbols."""
    changed = facts
    for symbol in symbols:
        changed = with_inputs(
            changed,
            symbol,
            input_verdict(kind, state, **kw),  # type: ignore[arg-type]
        )
    return changed


def only(results: Iterable[CheckResult]) -> CheckResult:
    """The one check of a list."""
    (result,) = tuple(results)
    return result


# --- MI-Q01.mark ----------------------------------------------------------------------------------


def test_every_mark_price_fresh_passes_and_says_how_many_symbols_were_scored() -> None:
    result = check_mark(healthy_facts())
    assert result.check_id == CHECK_MARK == "MI-Q01.mark"
    assert result.status is PASS
    assert result.observed == "32 scored symbols: FRESH 32; EXCLUDED 1 (not scored)"


def test_one_lagging_mark_price_is_a_warning() -> None:
    facts = with_inputs(
        healthy_facts(),
        "ETHUSDT",
        input_verdict(InputKind.MARK, DataState.LAGGING, reasons=(Reason.MARK_FROM_REST,)),
    )
    result = check_mark(facts)
    assert result.status is WARN
    assert "ETHUSDT" in result.detail
    assert "MD-10.MARK_FROM_REST" in result.detail


@pytest.mark.parametrize("state", [DataState.STALE, DataState.DISCONNECTED])
def test_a_stale_or_disconnected_mark_price_is_a_failure_that_names_the_symbol(
    state: DataState,
) -> None:
    result = check_mark(with_many(healthy_facts(), ["XAUUSDT"], InputKind.MARK, state))
    assert result.status is FAIL
    assert "XAUUSDT" in result.detail
    assert f"1 symbol {state.value}" in result.detail


def test_an_unknown_mark_price_is_unknown_and_a_failure_outranks_it() -> None:
    unknown = with_many(healthy_facts(), ["XAUUSDT"], InputKind.MARK, DataState.UNKNOWN)
    assert check_mark(unknown).status is UNKNOWN
    both = with_many(unknown, ["ETHUSDT"], InputKind.MARK, DataState.STALE)
    assert check_mark(both).status is FAIL


def test_an_excluded_symbol_is_never_scored() -> None:
    facts = healthy_facts()
    excluded = [item for item in facts.verdicts if item.excluded]
    assert len(excluded) == 1
    assert excluded[0].state is DataState.UNKNOWN  # an EXCLUDED verdict is UNKNOWN by construction
    result = check_mark(facts)
    assert result.status is PASS
    assert "EXCLUDED 1" in result.observed


def test_a_symbol_whose_verdict_lacks_the_input_counts_as_unknown() -> None:
    base = healthy_facts()
    donor = next(item for item in base.verdicts if item.symbol == "BTCUSDT")
    bare = replace(donor, inputs=())
    facts = replace(
        base, verdicts=tuple(bare if item.symbol == "BTCUSDT" else item for item in base.verdicts)
    )
    result = check_mark(facts)
    assert result.status is UNKNOWN
    assert "BTCUSDT" in result.detail


def test_with_no_scored_symbol_nothing_is_verified() -> None:
    facts = healthy_facts(
        verdicts=tuple(item for item in healthy_facts().verdicts if item.excluded)
    )
    result = check_mark(facts)
    assert result.status is UNKNOWN
    assert result.observed.startswith("0 scored symbols")


# --- MI-Q01.book-top ------------------------------------------------------------------------------


def quiet_facts(count: int = 3, *, closed: bool = True) -> MarketFacts:
    names = ("XAUUSDT", "ETHUSDT", "BTCUSDT_261225", "BTCUSDT", "BTCUSD_PERP")[:count]
    reasons = (Reason.SESSION_CLOSED,) if closed else (Reason.CONFIRMED_UNCHANGED,)
    return with_many(healthy_facts(), names, InputKind.BOOK_TOP, DataState.QUIET, reasons=reasons)


def test_every_top_fresh_passes() -> None:
    result = check_book_top(healthy_facts())
    assert result.check_id == CHECK_BOOK_TOP == "MI-Q01.book-top"
    assert result.status is PASS


def test_quiet_symbols_are_a_warning_with_a_reason_and_never_a_failure() -> None:
    result = check_book_top(quiet_facts(3))
    assert result.status is WARN
    assert "3 symbols QUIET" in result.detail
    assert "REST read" in result.detail
    assert "QUIET 3" in result.observed


def test_the_warning_says_how_many_quiet_symbols_have_a_closed_session() -> None:
    assert "3 of them with the TradFi session closed" in check_book_top(quiet_facts(3)).detail
    assert (
        "0 of them with the TradFi session closed"
        in check_book_top(quiet_facts(3, closed=False)).detail
    )


def test_quiet_is_not_a_warning_on_the_other_inputs() -> None:
    facts = with_many(healthy_facts(), ["XAUUSDT"], InputKind.MARK, DataState.QUIET)
    assert check_mark(facts).status is PASS


def test_a_stale_top_is_a_failure_even_beside_quiet_symbols() -> None:
    facts = with_many(quiet_facts(2), ["BTCUSDT"], InputKind.BOOK_TOP, DataState.STALE)
    result = check_book_top(facts)
    assert result.status is FAIL
    assert "BTCUSDT" in result.detail
    assert "2 symbols QUIET" in result.detail  # the warning is still told


def test_a_top_gap_or_mismatch_with_rest_is_a_failure() -> None:
    result = check_book_top(
        with_many(healthy_facts(), ["ETHUSDT"], InputKind.BOOK_TOP, DataState.GAP)
    )
    assert result.status is FAIL


# --- MI-Q02.price ---------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("state", "expected"),
    [
        (DataState.LAGGING, WARN),
        (DataState.CROSSED, FAIL),
        (DataState.INVALID, FAIL),
        (DataState.UNKNOWN, UNKNOWN),
    ],
)
def test_the_price_check_follows_the_state_of_the_worst_symbol(
    state: DataState, expected: CheckStatus
) -> None:
    facts = with_many(healthy_facts(), ["BTCUSDT"], InputKind.PRICE, state)
    result = check_price(facts)
    assert result.check_id == CHECK_PRICE == "MI-Q02.price"
    assert result.status is expected
    assert status_of(state).value == expected.value


def test_healthy_prices_pass() -> None:
    assert check_price(healthy_facts()).status is PASS


# --- MI-Q03.book.<n> ------------------------------------------------------------------------------


def test_one_check_per_watched_symbol_numbered_by_position() -> None:
    results = book_checks(healthy_facts())
    assert [item.check_id for item in results] == [book_check_id(n) for n in range(5)]
    assert {item.status for item in results} == {PASS}
    assert all(BOOK_ID.fullmatch(item.check_id) for item in results)


def test_the_symbol_is_in_the_observed_text_and_never_in_the_id() -> None:
    results = book_checks(healthy_facts())
    assert results[0].observed.startswith("BTCUSDT: SYNCED")
    for item in results:
        assert not any(symbol.lower() in item.check_id.lower() for symbol in ("btcusdt", "btcusd"))


def test_a_chinese_named_symbol_is_ascii_in_the_text_and_absent_from_the_id() -> None:
    name = "币安人生USDT"
    facts = healthy_facts(
        verdicts=(*healthy_facts().verdicts, scored_verdict(name)),
    )
    facts = replace(
        facts,
        watch=replace(facts.watch, watched=(name,)),
        diagnostics=make_diagnostics(books=(book_health(name),), watched=(name,)),
    )
    (result,) = book_checks(facts)
    assert result.check_id == "MI-Q03.book.0"
    assert result.observed.isascii()
    assert "\\u5e01" in result.observed


def test_a_book_in_desync_is_a_failure() -> None:
    facts = with_inputs(
        healthy_facts(),
        "ETHUSDT",
        input_verdict(InputKind.BOOK, DataState.DESYNC, reasons=(Reason.BOOK_DESYNC,)),
    )
    results = book_checks(facts)
    assert results[1].status is FAIL
    assert "MD-30.BOOK_DESYNC" in results[1].detail
    assert results[0].status is PASS


def test_a_book_that_is_still_syncing_is_unknown() -> None:
    facts = with_inputs(
        healthy_facts(),
        "XAUUSDT",
        input_verdict(InputKind.BOOK, DataState.UNKNOWN, reasons=(Reason.BOOK_SYNCING,)),
    )
    assert book_checks(facts)[2].status is UNKNOWN


def test_a_watched_symbol_without_a_book_is_unknown() -> None:
    diagnostics = make_diagnostics(books=healthy_books()[1:])
    results = book_checks(healthy_facts(diagnostics=diagnostics))
    assert results[0].status is UNKNOWN
    assert "no local book is kept" in results[0].observed


def test_a_standby_generation_is_not_a_book_in_service() -> None:
    standby = book_health("BTCUSDT", standby=True, state=BookState.DESYNC)
    diagnostics = make_diagnostics(books=(standby, *healthy_books()))
    results = book_checks(healthy_facts(diagnostics=diagnostics))
    assert results[0].status is PASS
    assert "SYNCED" in results[0].observed


def test_nothing_watched_is_one_unknown_check() -> None:
    facts = healthy_facts()
    facts = replace(facts, watch=replace(facts.watch, watched=()))
    result = only(book_checks(facts))
    assert result.check_id == "MI-Q03.book.0"
    assert result.status is UNKNOWN
    assert result.observed == "no symbol is watched"


def test_a_book_that_was_never_verified_says_so() -> None:
    diagnostics = make_diagnostics(
        books=(book_health("BTCUSDT", verified_age_ms=None), *healthy_books()[1:])
    )
    results = book_checks(healthy_facts(diagnostics=diagnostics))
    assert "never verified" in results[0].observed


# --- MI-Q03.pu-chain ------------------------------------------------------------------------------


def test_an_unbroken_chain_passes() -> None:
    result = check_pu_chain(healthy_facts())
    assert result.status is PASS
    assert "900 depth events applied, 0 ignored as old, 0 chain breaks" in result.observed


def test_chain_breaks_that_were_repaired_are_a_warning() -> None:
    sync = SyncCounters(events_applied=900, desyncs={"GAP": 2})
    result = check_pu_chain(healthy_facts(diagnostics=make_diagnostics(sync=sync)))
    assert result.status is WARN
    assert "2 update id chain breaks" in result.detail


def test_a_book_that_is_still_broken_is_a_failure() -> None:
    broken = book_health("ETHUSDT", state=BookState.DESYNC)
    books = tuple(broken if item.symbol == "ETHUSDT" else item for item in healthy_books())
    sync = SyncCounters(events_applied=900, desyncs={"GAP": 1})
    result = check_pu_chain(healthy_facts(diagnostics=make_diagnostics(books=books, sync=sync)))
    assert result.status is FAIL
    assert "ETHUSDT" in result.detail


def test_a_resync_limited_book_is_broken_too() -> None:
    limited = book_health("ETHUSDT", state=BookState.RESYNC_LIMITED)
    books = tuple(limited if item.symbol == "ETHUSDT" else item for item in healthy_books())
    result = check_pu_chain(healthy_facts(diagnostics=make_diagnostics(books=books)))
    assert result.status is FAIL


def test_a_window_without_a_single_depth_event_proves_nothing() -> None:
    sync = SyncCounters(events_applied=0)
    result = check_pu_chain(healthy_facts(diagnostics=make_diagnostics(sync=sync)))
    assert result.status is UNKNOWN
    assert "not exercised" in result.detail


def test_without_a_book_the_chain_is_unknown() -> None:
    result = check_pu_chain(healthy_facts(diagnostics=make_diagnostics(books=())))
    assert result.status is UNKNOWN


# --- MI-Q03.top-crosscheck ------------------------------------------------------------------------


def test_a_top_that_matched_every_time_passes() -> None:
    result = check_top_crosscheck(healthy_facts())
    assert result.status is PASS
    assert "200 comparisons matched, 0 mismatched" in result.observed


def test_single_mismatches_are_a_warning() -> None:
    books = (book_health("BTCUSDT", top_mismatched=2), *healthy_books()[1:])
    result = check_top_crosscheck(healthy_facts(diagnostics=make_diagnostics(books=books)))
    assert result.status is WARN
    assert "2 single mismatches" in result.detail


def test_two_mismatches_in_a_row_that_were_repaired_are_a_warning() -> None:
    sync = SyncCounters(events_applied=900, desyncs={"TOP_MISMATCH": 1})
    result = check_top_crosscheck(healthy_facts(diagnostics=make_diagnostics(sync=sync)))
    assert result.status is WARN
    assert "rebuilt" in result.detail


def test_two_mismatches_in_a_row_with_a_book_still_broken_are_a_failure() -> None:
    sync = SyncCounters(events_applied=900, desyncs={"TOP_MISMATCH": 1})
    broken = book_health("BTCUSDT", state=BookState.DESYNC, top_mismatched=2, top_streak=2)
    books = (broken, *healthy_books()[1:])
    result = check_top_crosscheck(
        healthy_facts(diagnostics=make_diagnostics(books=books, sync=sync))
    )
    assert result.status is FAIL
    assert "BTCUSDT" in result.detail


def test_no_comparison_at_all_is_unknown() -> None:
    books = tuple(book_health(s, top_matched=0) for s in ("BTCUSDT", "ETHUSDT"))
    result = check_top_crosscheck(healthy_facts(diagnostics=make_diagnostics(books=books)))
    assert result.status is UNKNOWN
    assert "no top was compared" in result.detail


# --- MI-Q05.candles -------------------------------------------------------------------------------


def test_complete_bars_pass_and_only_symbols_with_candles_are_counted() -> None:
    result = check_candles(healthy_facts())
    assert result.check_id == CHECK_CANDLES == "MI-Q05.candles"
    assert result.status is PASS
    assert result.observed.startswith("5 scored symbols: FRESH 5")


def test_a_hub_that_keeps_no_candles_leaves_the_check_unknown() -> None:
    verdicts = tuple(
        scored_verdict(item.symbol, book=False, candles=False)
        for item in healthy_facts().verdicts
        if not item.excluded
    )
    facts = healthy_facts(verdicts=verdicts, diagnostics=make_diagnostics(candles=None))
    result = check_candles(facts)
    assert result.status is UNKNOWN
    assert "candle history is off" in result.detail


def test_a_hub_that_keeps_candles_but_has_no_series_yet_says_so() -> None:
    verdicts = tuple(
        scored_verdict(item.symbol, book=False, candles=False)
        for item in healthy_facts().verdicts
        if not item.excluded
    )
    result = check_candles(healthy_facts(verdicts=verdicts))
    assert result.status is UNKNOWN
    assert "no symbol has a candle series yet" in result.detail


@pytest.mark.parametrize(
    ("state", "expected"),
    [
        (DataState.LAGGING, WARN),
        (DataState.STALE, FAIL),
        (DataState.GAP, FAIL),
        (DataState.UNKNOWN, UNKNOWN),
    ],
)
def test_the_candle_check_follows_the_worst_series(state: DataState, expected: CheckStatus) -> None:
    reasons = (Reason.BAR_MISSING,)
    facts = with_many(healthy_facts(), ["BTCUSDT"], InputKind.CANDLES, state, reasons=reasons)
    assert check_candles(facts).status is expected


# --- MD.breadth -----------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("state", "reason", "expected"),
    [
        (DataState.FRESH, None, PASS),
        (DataState.LAGGING, Reason.BREADTH_DEGRADED, WARN),
        (DataState.STALE, Reason.BREADTH_FEED_FAULT, FAIL),
        (DataState.UNKNOWN, Reason.BREADTH_NO_SYMBOLS, UNKNOWN),
    ],
)
def test_the_breadth_check_follows_the_hub_verdict(
    state: DataState, reason: Reason | None, expected: CheckStatus
) -> None:
    evidence = (("scored", 32), ("counted", 30), ("bad", 3))
    breadth = input_verdict(
        InputKind.BREADTH, state, reasons=None if reason is None else (reason,), evidence=evidence
    )
    result = check_breadth(healthy_facts(global_verdict=global_verdict_of(breadth)))
    assert result.check_id == CHECK_BREADTH == "MD.breadth"
    assert result.status is expected
    assert "scored 32, counted 30, bad 3" in result.observed
    assert "states: FRESH 32" in result.observed


def test_the_breadth_check_never_passes_without_a_verdict() -> None:
    bare = aggregate_global([], [], None, 1)
    result = check_breadth(healthy_facts(global_verdict=bare))
    assert result.status is UNKNOWN


def test_state_counts_of_a_check_are_listed_best_first() -> None:
    facts = with_many(healthy_facts(), ["ETHUSDT", "XAUUSDT"], InputKind.MARK, DataState.STALE)
    facts = with_many(facts, ["BTCUSDT"], InputKind.MARK, DataState.LAGGING)
    result = check_mark(facts)
    assert result.observed.index("FRESH") < result.observed.index("LAGGING")
    assert result.observed.index("LAGGING") < result.observed.index("STALE")
    assert "STALE 2" in result.observed
