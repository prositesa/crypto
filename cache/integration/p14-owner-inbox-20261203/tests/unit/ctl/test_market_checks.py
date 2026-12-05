"""The checks behind ``market candles`` and ``market bootstrap``: facts in, report out (task T17).

Every check has a pass, a failing and an unproven case; UNKNOWN is never a pass; a check id never
holds symbol text and is a valid id of the preflight model; a verdict that is not PASS carries its
reason. The facts are built by hand here, so a check that passes on a changed baseline is a check
that cannot fail.
"""

import re
from dataclasses import replace
from decimal import Decimal
from typing import Final

import pytest

from tests.unit.marketcheck.support import healthy_facts, record_of
from tests.unit.marketdata.candlekit import DAY_START_MS, HOUR, candle_of, cheap_bar
from trader.admin.ctl.market_checks import (
    CHECK_BOOTSTRAP_CROSS,
    CHECK_BOOTSTRAP_GAPS,
    CHECK_BOOTSTRAP_PAGES,
    CHECK_BOOTSTRAP_PLAN,
    CHECK_BOOTSTRAP_WEIGHT,
    CHECK_CANDLES_CLOSED,
    CHECK_CANDLES_GAPS,
    CHECK_CANDLES_READ,
    CHECK_CANDLES_SYMBOL,
    CHECK_CANDLES_VERIFY,
    BarMismatch,
    BootstrapFacts,
    CandlesFacts,
    GapFact,
    ScopePlan,
    SeriesCrossCheck,
    VerifyFacts,
    book_report,
    bootstrap_report,
    candles_report,
)
from trader.marketdata.health import RestPoolHealth
from trader.marketdata.history import (
    HistoryReport,
    SeriesOutcome,
    SeriesState,
    StopReason,
    tier_of,
)
from trader.sys.marketcheck.facts import RestRead, WatchFacts
from trader.sys.preflight.model import CHECK_ID_PATTERN, CheckResult, CheckStatus
from trader_domain.candles import (
    Candle,
    CandleGap,
    CandleSource,
    HistoryScope,
    Timeframe,
    find_gaps,
    plan_history,
)
from trader_domain.clock import NS_PER_S
from trader_domain.contract_family import ContractVenue
from trader_domain.market_models import KlinePage
from trader_domain.market_ports import MarketRestFault

PASS: Final = CheckStatus.PASS
WARN: Final = CheckStatus.WARN
FAIL: Final = CheckStatus.FAIL
UNKNOWN: Final = CheckStatus.UNKNOWN
FIRST_OPEN: Final = DAY_START_MS
BARS: Final = 10
NOW_MS: Final = FIRST_OPEN + BARS * HOUR + 60_000


def by_id(report_checks: tuple[CheckResult, ...]) -> dict[str, CheckResult]:
    return {check.check_id: check for check in report_checks}


# --- candles --------------------------------------------------------------------------------------


def hourly(count: int = BARS, skip: tuple[int, ...] = ()) -> tuple[Candle, ...]:
    return tuple(
        candle_of(cheap_bar(Timeframe.H1, FIRST_OPEN + index * HOUR), Timeframe.H1)
        for index in range(count)
        if index not in skip
    )


def page_of(candles: tuple[Candle, ...], *, forming_dropped: bool = True) -> KlinePage:
    bars = tuple(cheap_bar(Timeframe.H1, candle.open_time_ms) for candle in candles)
    return KlinePage(
        venue=ContractVenue.USD_M,
        symbol="BTCUSDT",
        interval="1h",
        bars=bars,
        forming_dropped=forming_dropped,
        requested_limit=BARS + 1,
        end_ms=None,
        fetched_utc_ns=NOW_MS * 1_000_000,
    )


def candles_facts(**overrides: object) -> CandlesFacts:
    candles = hourly()
    fields: dict[str, object] = {
        "symbol": "BTCUSDT",
        "timeframe": Timeframe.H1,
        "limit": BARS + 1,
        "created_utc_ns": NOW_MS * 1_000_000,
        "now_ms": NOW_MS,
        "record": record_of("BTCUSDT"),
        "listing_failures": (),
        "page_read": RestRead(value=page_of(candles)),
        "candles": candles,
        "rejected": 0,
        "gaps": (),
        "verify": None,
    }
    fields.update(overrides)
    return CandlesFacts(**fields)  # type: ignore[arg-type]


def verify_facts(**overrides: object) -> VerifyFacts:
    fields: dict[str, object] = {
        "window_s": 150.0,
        "tracked": True,
        "stream_closed_seen": 2,
        "stream_built": 2,
        "compared": 2,
        "not_in_rest": 0,
        "mismatches": (),
        "read_failure": "",
    }
    fields.update(overrides)
    return VerifyFacts(**fields)  # type: ignore[arg-type]


def candle_checks(**overrides: object) -> dict[str, CheckResult]:
    return by_id(candles_report(candles_facts(**overrides)).checks)


def test_healthy_bars_pass_every_check_and_the_report_has_four_checks_without_verify() -> None:
    report = candles_report(candles_facts())
    assert [check.check_id for check in report.checks] == [
        CHECK_CANDLES_SYMBOL,
        CHECK_CANDLES_READ,
        CHECK_CANDLES_CLOSED,
        CHECK_CANDLES_GAPS,
    ]
    assert all(check.status is PASS for check in report.checks)
    assert report.passed


def test_with_a_verification_there_is_a_fifth_check() -> None:
    report = candles_report(candles_facts(verify=verify_facts()))
    assert report.checks[-1].check_id == CHECK_CANDLES_VERIFY
    assert report.checks[-1].status is PASS
    assert len(report.checks) == 5


# the symbol


def test_a_symbol_in_neither_listing_fails() -> None:
    checks = candle_checks(record=None)
    assert checks[CHECK_CANDLES_SYMBOL].status is FAIL
    assert "neither listing" in checks[CHECK_CANDLES_SYMBOL].detail


def test_a_symbol_whose_listing_could_not_be_read_is_unknown_not_missing() -> None:
    checks = candle_checks(record=None, listing_failures=("TIMEOUT: late (USD_M listing)",))
    assert checks[CHECK_CANDLES_SYMBOL].status is UNKNOWN
    assert "neither listing" not in checks[CHECK_CANDLES_SYMBOL].detail
    assert "TIMEOUT: late" in checks[CHECK_CANDLES_SYMBOL].detail


def test_a_symbol_that_is_not_trading_warns() -> None:
    record = record_of("BTCUSDT").model_copy(update={"status_raw": "SETTLING"})
    checks = candle_checks(record=record)
    assert checks[CHECK_CANDLES_SYMBOL].status is WARN
    assert "SETTLING" in checks[CHECK_CANDLES_SYMBOL].detail


# the read


def failed_read(text: str, *, attempted: bool = True) -> RestRead[KlinePage]:
    return RestRead(failure=text, attempted=attempted)


def test_a_read_the_exchange_refused_fails_and_every_other_failure_is_unknown() -> None:
    refused = candle_checks(page_read=failed_read(f"{MarketRestFault.REJECTED.value}: no"))
    assert refused[CHECK_CANDLES_READ].status is FAIL
    for fault in MarketRestFault:
        if fault is MarketRestFault.REJECTED:
            continue
        other = candle_checks(page_read=failed_read(f"{fault.value}: no"), candles=(), gaps=())
        assert other[CHECK_CANDLES_READ].status is UNKNOWN, fault


def test_a_read_that_was_not_sent_is_said_to_be_not_attempted_and_is_unknown() -> None:
    checks = candle_checks(page_read=failed_read("not attempted", attempted=False), candles=())
    assert checks[CHECK_CANDLES_READ].status is UNKNOWN
    assert checks[CHECK_CANDLES_READ].observed == "not attempted"


def test_bars_that_cannot_be_read_fail_and_an_empty_answer_warns() -> None:
    assert candle_checks(rejected=2)[CHECK_CANDLES_READ].status is FAIL
    empty = candle_checks(page_read=RestRead(value=page_of(())), candles=())
    assert empty[CHECK_CANDLES_READ].status is WARN


# the forming bar


def test_the_forming_bar_left_out_is_a_pass_with_a_note_and_one_not_cut_is_a_failure() -> None:
    cut = candle_checks()[CHECK_CANDLES_CLOSED]
    assert cut.status is PASS
    assert "the forming bar was left out of the answer" in cut.observed
    uncut = candle_checks(page_read=RestRead(value=page_of(hourly(), forming_dropped=False)))
    assert uncut[CHECK_CANDLES_CLOSED].status is PASS
    assert "no forming bar" in uncut[CHECK_CANDLES_CLOSED].observed
    late = replace(candles_facts(), now_ms=FIRST_OPEN + 5 * HOUR)  # bars that close after "now"
    flagged = by_id(candles_report(late).checks)[CHECK_CANDLES_CLOSED]
    assert flagged.status is FAIL
    assert "a forming bar is shown as closed" in flagged.detail


def test_a_bar_that_closes_within_the_margin_of_now_is_not_called_forming() -> None:
    facts = candles_facts()
    last_close = facts.candles[-1].close_time_ms
    inside = replace(facts, now_ms=last_close - 4_000)  # the clocks may differ by seconds
    assert by_id(candles_report(inside).checks)[CHECK_CANDLES_CLOSED].status is PASS
    outside = replace(facts, now_ms=last_close - 6_000)
    assert by_id(candles_report(outside).checks)[CHECK_CANDLES_CLOSED].status is FAIL


def test_without_a_page_nothing_is_known_about_the_forming_bar() -> None:
    checks = candle_checks(page_read=failed_read("TIMEOUT: x"), candles=())
    assert checks[CHECK_CANDLES_CLOSED].status is UNKNOWN


# the holes


def test_a_hole_fails_and_names_how_many_bars_are_missing() -> None:
    candles = hourly(skip=(4, 5))
    gaps = find_gaps(candles, Timeframe.H1)
    assert gaps == (CandleGap(FIRST_OPEN + 4 * HOUR, FIRST_OPEN + 5 * HOUR, 2),)
    checks = candle_checks(candles=candles, gaps=gaps)
    assert checks[CHECK_CANDLES_GAPS].status is FAIL
    assert "2 bars missing in 1 run" in checks[CHECK_CANDLES_GAPS].detail


def test_no_bar_and_no_page_leave_the_holes_unknown() -> None:
    assert candle_checks(candles=())[CHECK_CANDLES_GAPS].status is UNKNOWN
    unread = candle_checks(page_read=failed_read("TIMEOUT: x"), candles=())
    assert unread[CHECK_CANDLES_GAPS].status is UNKNOWN


# the verification


def test_a_stream_built_bar_that_differs_fails_and_is_named() -> None:
    mismatch = BarMismatch(
        open_time_ms=FIRST_OPEN,
        source=CandleSource.STREAM,
        stream_close=Decimal("101.5"),
        rest_close=Decimal("100.5"),
        stream_volume=Decimal(3),
        rest_volume=Decimal(3),
    )
    verify = verify_facts(mismatches=(mismatch,))
    check = candle_checks(verify=verify)[CHECK_CANDLES_VERIFY]
    assert check.status is FAIL
    assert "close 101.5 against 100.5" in check.detail
    assert f"{FIRST_OPEN} ms" in check.detail


@pytest.mark.parametrize(
    "verify",
    [
        verify_facts(tracked=False),
        verify_facts(read_failure="TIMEOUT: late"),
        verify_facts(stream_built=0, compared=0, stream_closed_seen=0),
        verify_facts(compared=0, not_in_rest=2),
    ],
)
def test_a_verification_that_proved_nothing_is_unknown_and_never_a_pass(
    verify: VerifyFacts,
) -> None:
    check = candle_checks(verify=verify)[CHECK_CANDLES_VERIFY]
    assert check.status is UNKNOWN
    assert check.detail


# every check of every report


def test_every_id_is_valid_and_holds_no_symbol_text_and_every_verdict_but_pass_has_a_reason() -> (
    None
):
    facts = [
        candles_facts(),
        candles_facts(record=None),
        candles_facts(page_read=failed_read("TIMEOUT: x"), candles=()),
        candles_facts(verify=verify_facts(tracked=False)),
    ]
    for item in facts:
        for check in candles_report(item).checks:
            assert re.fullmatch(CHECK_ID_PATTERN, check.check_id)
            assert "BTCUSDT" not in check.check_id
            assert check.status is PASS or check.detail.strip()
            assert check.title
            assert check.required


def test_the_report_of_a_failed_run_does_not_pass() -> None:
    report = candles_report(candles_facts(record=None))
    assert not report.passed
    assert report.failed


# --- the book -------------------------------------------------------------------------------------


def test_the_report_of_a_book_holds_the_checks_of_the_market_check_that_concern_a_book() -> None:
    facts = replace(healthy_facts(), watch=WatchFacts(requested=("BTCUSDT",), watched=("BTCUSDT",)))
    report = book_report(facts)
    assert [check.check_id for check in report.checks] == [
        "MD.watch",
        "MI-Q03.book.0",
        "MI-Q03.pu-chain",
        "MI-Q03.top-crosscheck",
    ]
    assert report.created_utc_ns == facts.created_utc_ns
    assert "Binance futures local order book" in report.subject


def test_a_symbol_the_hub_refused_fails_the_report_of_a_book() -> None:
    facts = replace(
        healthy_facts(),
        watch=WatchFacts(requested=("NOSUCHUSDT",), watched=(), unknown=("NOSUCHUSDT",)),
    )
    report = book_report(facts)
    assert by_id(report.checks)["MD.watch"].status is FAIL
    assert not report.passed


# --- bootstrap ------------------------------------------------------------------------------------

SYMBOLS: Final = ("BTCUSDT", "ETHUSDT")


def scope_plan(scope: HistoryScope = HistoryScope.UNIVERSE) -> ScopePlan:
    tier = tier_of(scope, SYMBOLS, 30)
    plan = plan_history([tier], NOW_MS, uncertainty_ms=1_000)
    frames = tuple(item.timeframe for item in tier.frames)
    return ScopePlan(scope=scope, symbols=SYMBOLS, frames=frames, plan=plan)


def history_report(**overrides: object) -> HistoryReport:
    item = scope_plan()
    series = tuple(
        SeriesOutcome(
            symbol=symbol,
            timeframe=frame,
            state=SeriesState.COMPLETE,
            pages=1,
            bars=499,
            first_open_ms=FIRST_OPEN,
        )
        for symbol in SYMBOLS
        for frame in item.frames
    )
    fields: dict[str, object] = {
        "pages_planned": len(item.plan.pages),
        "weight_planned": item.plan.total_weight,
        "pages_fetched": len(item.plan.pages),
        "pages_skipped": 0,
        "weight_charged": item.plan.total_weight,
        "peak_weight_per_min": item.plan.total_weight,
        "series": series,
        "stop": None,
        "retry_after_ns": 0,
        "refusals_waited": 0,
        "retries": 0,
        "bars_added": 499 * len(series),
        "bars_unchanged": 0,
        "bars_replaced": 0,
        "bars_refused": 0,
        "bars_rejected": 0,
        "beyond_end": 0,
        "progress_errors": 0,
        "max_in_flight": 4,
        "elapsed_ns": 10 * NS_PER_S,
        "samples": (),
    }
    fields.update(overrides)
    return HistoryReport(**fields)  # type: ignore[arg-type]


def bootstrap_facts(**overrides: object) -> BootstrapFacts:
    fields: dict[str, object] = {
        "plans": (scope_plan(),),
        "created_utc_ns": NOW_MS * 1_000_000,
        "weight_per_min": 600,
        "listing_failures": (),
        "report": None,
        "tiers": (),
        "gaps": (),
        "crosscheck": None,
        "pool": None,
    }
    fields.update(overrides)
    return BootstrapFacts(**fields)  # type: ignore[arg-type]


def good_cross(**overrides: object) -> SeriesCrossCheck:
    fields: dict[str, object] = {
        "symbol": "BTCUSDT",
        "timeframe": Timeframe.H1,
        "compared": 498,
        "differing": 0,
        "only_stored": 0,
        "older_stored": 500,
        "only_rest": 0,
        "read_failure": "",
    }
    fields.update(overrides)
    return SeriesCrossCheck(**fields)  # type: ignore[arg-type]


def run_facts(**overrides: object) -> BootstrapFacts:
    fields: dict[str, object] = {"report": history_report(), "crosscheck": good_cross()}
    fields.update(overrides)
    return bootstrap_facts(**fields)


def bootstrap_checks(facts: BootstrapFacts) -> dict[str, CheckResult]:
    return by_id(bootstrap_report(facts).checks)


def test_a_plan_alone_is_one_check_and_passes_when_the_listings_were_read() -> None:
    report = bootstrap_report(bootstrap_facts())
    assert [check.check_id for check in report.checks] == [CHECK_BOOTSTRAP_PLAN]
    assert report.passed
    assert "scope universe: 2 symbols, 6 pages, weight 12" in report.checks[0].observed


def test_a_plan_built_without_a_listing_is_unknown() -> None:
    unread = bootstrap_checks(bootstrap_facts(listing_failures=("TIMEOUT: x (USD_M listing)",)))
    assert unread[CHECK_BOOTSTRAP_PLAN].status is UNKNOWN
    empty_plan = ScopePlan(
        scope=HistoryScope.WATCH,
        symbols=(),
        frames=(Timeframe.H1,),
        plan=plan_history([], NOW_MS),
    )
    empty = bootstrap_checks(bootstrap_facts(plans=(empty_plan,)))
    assert empty[CHECK_BOOTSTRAP_PLAN].status is UNKNOWN


def test_a_run_that_did_what_it_planned_passes_every_check() -> None:
    report = bootstrap_report(run_facts())
    assert [check.check_id for check in report.checks] == [
        CHECK_BOOTSTRAP_PLAN,
        CHECK_BOOTSTRAP_PAGES,
        CHECK_BOOTSTRAP_WEIGHT,
        CHECK_BOOTSTRAP_GAPS,
        CHECK_BOOTSTRAP_CROSS,
    ]
    assert all(check.status is PASS for check in report.checks)


@pytest.mark.parametrize(
    ("stop", "words"),
    [
        (StopReason.THROTTLED, "HTTP 429"),
        (StopReason.BANNED, "HTTP 418"),
        (StopReason.BUDGET_EXHAUSTED, "kept refusing"),
    ],
)
def test_a_run_that_was_stopped_is_unknown_and_says_why_and_for_how_long(
    stop: StopReason, words: str
) -> None:
    report = history_report(stop=stop, retry_after_ns=30 * NS_PER_S, pages_fetched=3)
    check = bootstrap_checks(run_facts(report=report))[CHECK_BOOTSTRAP_PAGES]
    assert check.status is UNKNOWN
    assert words in check.detail
    assert "wait at least 30 s" in check.detail


def test_a_failed_series_fails_and_a_partial_one_is_unknown() -> None:
    base = history_report()
    failed = replace(base.series[0], state=SeriesState.FAILED, bars=0, pages=0)
    check = bootstrap_checks(run_facts(report=replace(base, series=(failed, *base.series[1:]))))
    assert check[CHECK_BOOTSTRAP_PAGES].status is FAIL
    assert "1 series failed" in check[CHECK_BOOTSTRAP_PAGES].detail
    partial = replace(base.series[0], state=SeriesState.PARTIAL)
    unproven = bootstrap_checks(run_facts(report=replace(base, series=(partial, *base.series[1:]))))
    assert unproven[CHECK_BOOTSTRAP_PAGES].status is UNKNOWN


def test_a_short_series_is_a_whole_history_and_passes() -> None:
    base = history_report()
    short = replace(base.series[0], state=SeriesState.SHORT)
    check = bootstrap_checks(run_facts(report=replace(base, series=(short, *base.series[1:]))))
    assert check[CHECK_BOOTSTRAP_PAGES].status is PASS


def test_the_weight_check_fails_above_the_plan_or_above_the_pace_and_is_unknown_when_limited() -> (
    None
):
    base = history_report()
    over_plan = replace(base, weight_charged=base.weight_planned + 1)
    assert bootstrap_checks(run_facts(report=over_plan))[CHECK_BOOTSTRAP_WEIGHT].status is FAIL
    over_pace = replace(base, peak_weight_per_min=601)
    assert bootstrap_checks(run_facts(report=over_pace))[CHECK_BOOTSTRAP_WEIGHT].status is FAIL
    at_pace = replace(base, peak_weight_per_min=600)
    assert bootstrap_checks(run_facts(report=at_pace))[CHECK_BOOTSTRAP_WEIGHT].status is PASS
    throttled = RestPoolHealth(
        used_estimate=10,
        limit_per_minute=2_400,
        cap_non_protect=1_200,
        own_in_window=10,
        banned=False,
        throttled=True,
    )
    limited = bootstrap_checks(run_facts(pool=throttled))[CHECK_BOOTSTRAP_WEIGHT]
    assert limited.status is UNKNOWN


def test_a_hole_in_a_stored_series_fails() -> None:
    gap = GapFact(
        symbol="BTCUSDT",
        timeframe=Timeframe.H1,
        first_open_ms=FIRST_OPEN,
        last_open_ms=FIRST_OPEN + HOUR,
        missing=2,
    )
    check = bootstrap_checks(run_facts(gaps=(gap,)))[CHECK_BOOTSTRAP_GAPS]
    assert check.status is FAIL
    assert "2 bars missing" in check.detail


def test_the_cross_check_passes_fails_or_is_unknown() -> None:
    cases = [
        (good_cross(), PASS),
        (good_cross(differing=1), FAIL),
        (good_cross(only_stored=2), FAIL),
        (good_cross(compared=0, older_stored=0), UNKNOWN),
        (good_cross(read_failure="TIMEOUT: late"), UNKNOWN),
        (None, UNKNOWN),
    ]
    for cross, status in cases:
        check = bootstrap_checks(run_facts(crosscheck=cross))[CHECK_BOOTSTRAP_CROSS]
        assert check.status is status, cross


def test_stored_bars_older_than_the_fresh_read_are_not_a_discrepancy() -> None:
    check = bootstrap_checks(run_facts(crosscheck=good_cross(older_stored=500)))
    assert check[CHECK_BOOTSTRAP_CROSS].status is PASS
    assert "500 older than the read" in check[CHECK_BOOTSTRAP_CROSS].observed


def test_every_id_of_the_bootstrap_is_valid_and_every_verdict_but_pass_has_a_reason() -> None:
    for item in (
        bootstrap_facts(),
        run_facts(),
        run_facts(crosscheck=None, report=history_report(stop=StopReason.THROTTLED)),
    ):
        for check in bootstrap_report(item).checks:
            assert re.fullmatch(CHECK_ID_PATTERN, check.check_id)
            assert check.status is PASS or check.detail.strip()
