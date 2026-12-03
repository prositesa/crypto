"""The checks behind ``market book``, ``market candles`` and ``market bootstrap`` (pure).

Owner document: MARKET_INTELLIGENCE.md section 5.1 (the candle pipeline: bootstrap by REST, the
    stream built on top, each bar compared with REST) and section 11 (MD-30..MD-35 the book, MD-41
    a hole in the bars is a fault, MD-42 REST is the authority); research/binance.md BX-DC-06 (a
    failed read is UNKNOWN, never "nothing there"); the Phase 3 design of 2026-10-10 (task T17).
Filled in: Phase 3 (AR-P-03), READ SIDE ONLY.

"What did this command find out, and what does it conclude?" The commands of the market group are
diagnostic clients: they run the hub or the REST port, collect finished FACTS (plain immutable
values defined here) and ask this module for the report. The report is the ``PreflightReport`` of
Phase 2, so the exit code is the one of every other command: 0 every check PASS or WARN, 1 a check
FAILED, 3 nothing failed but a check is UNKNOWN. UNKNOWN is never a pass: a read that failed, a
verification that had nothing to compare, a run that a 429 stopped.

Nothing here reads a clock, the network or a setting of this PC, and no symbol text is put in a
check id (the symbol of a check is in its ``observed`` text, as ASCII).
"""

from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal
from typing import Final

from trader.admin.ctl.marketcheck.checks_data import (
    book_checks,
    check_pu_chain,
    check_top_crosscheck,
)
from trader.admin.ctl.marketcheck.checks_hub import check_watch
from trader.admin.ctl.marketcheck.common import (
    ascii_text,
    conclude,
    fail,
    name_list,
    passed,
    plural,
    unknown,
    warn,
)
from trader.admin.ctl.marketcheck.facts import MarketFacts, RestRead
from trader.admin.ctl.preflight.model import CheckResult, PreflightReport
from trader.marketdata.health import RestPoolHealth
from trader.marketdata.history import HistoryReport, SeriesState, StopReason
from trader_domain.candles import (
    Candle,
    CandleGap,
    CandleSource,
    HistoryPlan,
    HistoryScope,
    Timeframe,
)
from trader_domain.clock import NS_PER_S
from trader_domain.contract_family import ContractRecord
from trader_domain.market_models import KlinePage
from trader_domain.market_ports import MarketRestFault

SUBJECT_BOOK: Final = "Binance futures local order book (public data, no key, read only)"
SUBJECT_CANDLES: Final = "Binance futures closed bars (public data, no key, read only)"
SUBJECT_BOOTSTRAP: Final = "Binance futures history bootstrap (public data, no key, read only)"

CHECK_CANDLES_SYMBOL: Final = "MD.candles.symbol"
CHECK_CANDLES_READ: Final = "MD.candles.read"
CHECK_CANDLES_CLOSED: Final = "MD.candles.closed"
CHECK_CANDLES_GAPS: Final = "MD.candles.gaps"
CHECK_CANDLES_VERIFY: Final = "MD.candles.verify"
CHECK_BOOTSTRAP_PLAN: Final = "MD.bootstrap.plan"
CHECK_BOOTSTRAP_PAGES: Final = "MD.bootstrap.pages"
CHECK_BOOTSTRAP_WEIGHT: Final = "MD.bootstrap.weight"
CHECK_BOOTSTRAP_GAPS: Final = "MD.bootstrap.gaps"
CHECK_BOOTSTRAP_CROSS: Final = "MD.bootstrap.crosscheck"
SOURCES_CANDLES: Final = ("MI-D03", "MD-13", "MD-41", "MD-42")
SOURCES_BOOTSTRAP: Final = ("MI-D03", "D1", "MD-41", "MD-42")
FUTURE_MARGIN_MS: Final = 5_000
"""Engineering bound, no document id: a bar that closes more than this far after the clock of this
PC is not closed (the clock of this PC and the exchange clock agree to well within it)."""
MAX_GAPS_NAMED: Final = 3
"""Engineering bound, no document id: runs of missing bars a sentence names before "and N more"."""

# --- the order book ----------------------------------------------------------------------------


def book_report(facts: MarketFacts) -> PreflightReport:
    """The report of ``market book``: the watch, the book, its update id chain and its top check.

    The checks are those of the market check (``MD.watch``, ``MI-Q03.book.0``,
    ``MI-Q03.pu-chain``, ``MI-Q03.top-crosscheck``), judged on the facts of the one watched symbol.
    """
    return PreflightReport(
        subject=SUBJECT_BOOK,
        created_utc_ns=facts.created_utc_ns,
        checks=(
            check_watch(facts),
            *book_checks(facts),
            check_pu_chain(facts),
            check_top_crosscheck(facts),
        ),
    )


# --- candles -----------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, kw_only=True)
class BarMismatch:
    """One bar that the stream built and REST does not confirm (past one tick or the tolerance)."""

    open_time_ms: int
    source: CandleSource
    stream_close: Decimal
    rest_close: Decimal
    stream_volume: Decimal
    rest_volume: Decimal


@dataclass(frozen=True, slots=True, kw_only=True)
class VerifyFacts:
    """What the verification of ``market candles --verify`` found (MD-42).

    ``tracked`` is False when the hub keeps no candles for the symbol (the run could not follow its
    stream). ``stream_closed_seen`` counts the closed ``kline_1m`` messages the hub took in the
    window, ``stream_built`` the bars of the chosen frame that the stream or the aggregation of
    its 1m bars built (source STREAM or AGGREGATED, not REST). ``compared`` of them were found in
    a fresh REST read; ``not_in_rest`` were not (REST does not have them yet).
    """

    window_s: float
    tracked: bool
    stream_closed_seen: int
    stream_built: int
    compared: int
    not_in_rest: int
    mismatches: tuple[BarMismatch, ...]
    read_failure: str = ""


@dataclass(frozen=True, slots=True, kw_only=True)
class CandlesFacts:
    """What ``market candles`` read: the listing of the symbol, the page and its bars, the gaps.

    ``record`` is None when the symbol is not in a listing (``listing_failures`` then says whether
    a listing could not be read, in which case "not listed" is not known). ``page`` is the answer
    of REST (None: ``page_read`` holds the failure). ``candles`` are the closed bars of the page as
    candles, ``rejected`` the bars that no candle could be made of, ``gaps`` the runs of missing
    bars between the first and the last bar.
    """

    symbol: str
    timeframe: Timeframe
    limit: int
    created_utc_ns: int
    now_ms: int
    record: ContractRecord | None
    listing_failures: tuple[str, ...]
    page_read: RestRead[KlinePage]
    candles: tuple[Candle, ...]
    rejected: int
    gaps: tuple[CandleGap, ...]
    verify: VerifyFacts | None = None

    @property
    def future_bars(self) -> tuple[Candle, ...]:
        """Bars that close after this PC's clock plus the margin: forming bars shown as closed."""
        return tuple(
            candle
            for candle in self.candles
            if candle.close_time_ms > self.now_ms + FUTURE_MARGIN_MS
        )


def _check_symbol(facts: CandlesFacts) -> CheckResult:
    name = ascii_text(facts.symbol)
    record = facts.record
    if record is not None:
        findings = [passed()]
        if not record.is_trading:
            findings = [
                warn(f"{name} has the status {record.status_raw}; its bars may stop early.")
            ]
        observed = f"{name}: {record.venue.value}, {record.family.user_group}, {record.status_raw}"
    elif facts.listing_failures:
        reasons = "; ".join(facts.listing_failures)
        findings = [
            unknown(
                f"a listing was not read, so it is not known whether the symbol exists: {reasons}."
            )
        ]
        observed = f"{name}: not known"
    else:
        findings = [fail(f"{name} is in neither listing (USD-M and COIN-M).")]
        observed = f"{name}: not listed"
    return conclude(
        check_id=CHECK_CANDLES_SYMBOL,
        title="The symbol is listed",
        required="the symbol is in the exchangeInfo of one host and TRADING",
        observed=observed,
        findings=findings,
        sources=SOURCES_CANDLES,
    )


def _check_read(facts: CandlesFacts) -> CheckResult:
    read = facts.page_read
    page = read.value
    required = "REST answers with closed bars of the frame asked for, every bar readable"
    if page is None:
        rejected = read.failure.startswith(MarketRestFault.REJECTED.value)
        finding = (
            fail(f"the exchange refused the read: {read.failure}")
            if rejected
            else unknown(f"the read gave no answer: {read.failure}")
        )
        return conclude(
            check_id=CHECK_CANDLES_READ,
            title="Closed bars were read",
            required=required,
            observed="no answer" if read.attempted else "not attempted",
            findings=[finding],
            sources=SOURCES_CANDLES,
        )
    findings = [passed()]
    if facts.rejected:
        findings = [fail(f"{plural(facts.rejected, 'bar')} of the answer could not be read.")]
    elif not page.bars:
        findings = [warn("the answer holds no closed bar (a symbol that has not traded yet).")]
    observed = (
        f"{plural(len(facts.candles), 'closed bar')} of {facts.timeframe.value}, asked for "
        f"{facts.limit}, {facts.rejected} unreadable"
    )
    return conclude(
        check_id=CHECK_CANDLES_READ,
        title="Closed bars were read",
        required=required,
        observed=observed,
        findings=findings,
        sources=SOURCES_CANDLES,
    )


def _check_closed(facts: CandlesFacts) -> CheckResult:
    page = facts.page_read.value
    if page is None:
        return conclude(
            check_id=CHECK_CANDLES_CLOSED,
            title="Only closed bars are shown",
            required="the forming bar is left out",
            observed="no answer",
            findings=[unknown("no page was read, so nothing is known about the forming bar.")],
            sources=SOURCES_CANDLES,
        )
    observed = (
        "the forming bar was left out of the answer"
        if page.forming_dropped
        else "the answer held no forming bar"
    )
    future = facts.future_bars
    if future:
        findings = [
            fail(
                f"{plural(len(future), 'bar')} close after the clock of this PC (the newest at "
                f"{future[-1].close_time_ms} ms): a forming bar is shown as closed."
            )
        ]
        observed = f"{plural(len(future), 'bar')} not closed yet are among the bars shown"
    else:
        findings = [passed(observed + ".")]
    return conclude(
        check_id=CHECK_CANDLES_CLOSED,
        title="Only closed bars are shown",
        required="the forming bar is left out (a bar is closed only after its close time)",
        observed=observed,
        findings=findings,
        sources=SOURCES_CANDLES,
    )


def _gap_names(gaps: Sequence[CandleGap]) -> str:
    named = [
        f"{gap.missing_count} from {gap.first_missing_open_ms}" for gap in gaps[:MAX_GAPS_NAMED]
    ]
    more = len(gaps) - len(named)
    return ", ".join(named) + (f" and {more} more runs" if more > 0 else "")


def _check_gaps(facts: CandlesFacts) -> CheckResult:
    if facts.page_read.value is None:
        findings = [unknown("no page was read, so no hole can be ruled out.")]
        observed = "no answer"
    elif not facts.candles:
        findings = [unknown("there is no bar to look for holes in.")]
        observed = "no bar"
    elif facts.gaps:
        missing = sum(gap.missing_count for gap in facts.gaps)
        findings = [
            fail(
                f"{plural(missing, 'bar')} missing in {plural(len(facts.gaps), 'run')} "
                f"(open times in ms: {_gap_names(facts.gaps)}); every period has a bar."
            )
        ]
        observed = f"{plural(missing, 'missing bar')} in {plural(len(facts.gaps), 'run')}"
    else:
        findings = [passed()]
        observed = "no hole between the first and the last bar"
    return conclude(
        check_id=CHECK_CANDLES_GAPS,
        title="The bars are contiguous",
        required="every open time between the first and the last bar is there (MD-41)",
        observed=observed,
        findings=findings,
        sources=SOURCES_CANDLES,
    )


def _check_verify(verify: VerifyFacts) -> CheckResult:
    required = "every bar the stream built equals the REST bar within one tick and the tolerance"
    observed = (
        f"{plural(verify.stream_closed_seen, 'closed 1m message')} in {verify.window_s:.0f} s, "
        f"{verify.stream_built} bars built by the stream, {verify.compared} compared, "
        f"{len(verify.mismatches)} differ"
    )
    if not verify.tracked:
        findings = [
            unknown("the hub keeps no candles for the symbol, so its stream was not followed.")
        ]
    elif verify.read_failure:
        findings = [unknown(f"the REST read for the comparison failed: {verify.read_failure}")]
    elif not verify.stream_built:
        findings = [
            unknown(
                "no bar was built from the stream in this window: nothing could be compared "
                "(use a longer --seconds, or a frame that closes inside the window)."
            )
        ]
    elif verify.mismatches:
        first = verify.mismatches[0]
        findings = [
            fail(
                f"{plural(len(verify.mismatches), 'bar')} built by the stream differ from REST; "
                f"the first opens at {first.open_time_ms} ms (close {first.stream_close} against "
                f"{first.rest_close}, volume {first.stream_volume} against {first.rest_volume})."
            )
        ]
    elif not verify.compared:
        findings = [
            unknown(
                f"{plural(verify.stream_built, 'bar')} built by the stream, none of them in the "
                "REST read yet."
            )
        ]
    else:
        findings = [passed()]
    return conclude(
        check_id=CHECK_CANDLES_VERIFY,
        title="The stream-built bars equal REST",
        required=required,
        observed=observed,
        findings=findings,
        sources=SOURCES_CANDLES,
    )


def candles_report(facts: CandlesFacts) -> PreflightReport:
    """The report of ``market candles``: the symbol, the read, the closed bars, the holes, MD-42."""
    checks = [
        _check_symbol(facts),
        _check_read(facts),
        _check_closed(facts),
        _check_gaps(facts),
    ]
    if facts.verify is not None:
        checks.append(_check_verify(facts.verify))
    return PreflightReport(
        subject=SUBJECT_CANDLES, created_utc_ns=facts.created_utc_ns, checks=tuple(checks)
    )


# --- the history bootstrap ---------------------------------------------------------------------


@dataclass(frozen=True, slots=True, kw_only=True)
class TierSummary:
    """The series of one timeframe after a run: how they ended and what they hold."""

    timeframe: Timeframe
    series: int
    complete: int
    short: int
    partial: int
    failed: int
    not_started: int
    bars: int
    oldest_open_ms: int | None
    newest_open_ms: int | None


@dataclass(frozen=True, slots=True, kw_only=True)
class GapFact:
    """A run of missing bars in one stored series."""

    symbol: str
    timeframe: Timeframe
    first_open_ms: int
    last_open_ms: int
    missing: int


@dataclass(frozen=True, slots=True, kw_only=True)
class SeriesCrossCheck:
    """One stored series compared with a fresh REST read of the same frame.

    ``compared`` bars were in both, ``differing`` of them differ beyond one tick or the volume
    tolerance, ``only_stored`` are in the store, inside the range of the fresh read, but REST has
    none (a discrepancy), ``older_stored`` opened before the fresh read begins (it does not reach
    them), ``only_rest`` are in the fresh read only (closed since the run read its newest page).
    """

    symbol: str
    timeframe: Timeframe
    compared: int
    differing: int
    only_stored: int
    older_stored: int
    only_rest: int
    read_failure: str = ""


@dataclass(frozen=True, slots=True, kw_only=True)
class ScopePlan:
    """The plan of one scope: the symbols and frames it covers, and the pages that read them."""

    scope: HistoryScope
    symbols: tuple[str, ...]
    frames: tuple[Timeframe, ...]
    plan: HistoryPlan


@dataclass(frozen=True, slots=True, kw_only=True)
class BootstrapFacts:
    """What ``market bootstrap`` knows: the plans, and when one ran, the report of the run.

    ``plans`` holds one plan per scope that was printed (the plan that ran is the only one then).
    ``listing_failures`` are the sentences of listing reads that failed (the plans are then built
    on what was read and the check says UNKNOWN). ``report`` is None when the plans were only
    printed.
    """

    plans: tuple[ScopePlan, ...]
    created_utc_ns: int
    weight_per_min: int
    listing_failures: tuple[str, ...]
    report: HistoryReport | None = None
    tiers: tuple[TierSummary, ...] = ()
    gaps: tuple[GapFact, ...] = ()
    crosscheck: SeriesCrossCheck | None = None
    pool: RestPoolHealth | None = None


def _check_plan(facts: BootstrapFacts) -> CheckResult:
    observed = "; ".join(
        f"scope {item.scope.value}: {plural(len(item.symbols), 'symbol')}, "
        f"{plural(len(item.plan.pages), 'page')}, weight {item.plan.total_weight}, "
        f"{item.plan.seconds_at(facts.weight_per_min)} s at {facts.weight_per_min} a minute"
        for item in facts.plans
    )
    if facts.listing_failures:
        findings = [unknown("a read was not made: " + "; ".join(facts.listing_failures) + ".")]
    elif not facts.plans or not all(item.symbols for item in facts.plans):
        findings = [unknown("the listings name no symbol for the scope, so the plan is empty.")]
    else:
        findings = [passed()]
    return conclude(
        check_id=CHECK_BOOTSTRAP_PLAN,
        title="The plan was computed from the listings",
        required="both listings (a run also the exchange time) read, a TRADING symbol in the scope",
        observed=observed,
        findings=findings,
        sources=SOURCES_BOOTSTRAP,
    )


def _stop_sentence(report: HistoryReport) -> str:
    waits = {
        StopReason.THROTTLED: "the exchange limited this IP address (HTTP 429)",
        StopReason.BANNED: "the exchange banned this IP address (HTTP 418)",
        StopReason.BUDGET_EXHAUSTED: "the local weight budget kept refusing",
    }
    reason = waits.get(report.stop, "the run stopped") if report.stop is not None else ""
    seconds = report.retry_after_ns // NS_PER_S
    return f"{reason}; wait at least {seconds} s before running again."


def _check_pages(facts: BootstrapFacts, report: HistoryReport) -> CheckResult:
    failed = [item for item in report.series if item.state is SeriesState.FAILED]
    if report.stop is not None:
        findings = [unknown("the run was stopped early: " + _stop_sentence(report))]
    elif failed:
        names = name_list([f"{item.symbol} {item.timeframe.value}" for item in failed])
        findings = [fail(f"{plural(len(failed), 'series')} failed ({names}); see the samples.")]
    elif not report.complete:
        findings = [unknown("some series did not finish.")]
    else:
        findings = [passed()]
    planned_series = sum(item.plan.series_count for item in facts.plans)
    done = planned_series - sum(
        1 for item in report.series if item.state not in {SeriesState.COMPLETE, SeriesState.SHORT}
    )
    return conclude(
        check_id=CHECK_BOOTSTRAP_PAGES,
        title="Every page of the plan was read",
        required="every series is COMPLETE, or SHORT (a new listing: the whole history)",
        observed=(
            f"{report.pages_fetched} of {report.pages_planned} pages read, {done} of "
            f"{planned_series} series finished, {report.bars_added} bars stored"
        ),
        findings=findings,
        sources=SOURCES_BOOTSTRAP,
    )


def _check_weight(facts: BootstrapFacts, report: HistoryReport) -> CheckResult:
    findings = [passed()]
    if report.weight_charged > report.weight_planned:
        findings = [
            fail(
                f"the run charged {report.weight_charged}, more than the plan's maximum of "
                f"{report.weight_planned}."
            )
        ]
    elif report.peak_weight_per_min > facts.weight_per_min:
        findings = [
            fail(
                f"a minute of the run held {report.peak_weight_per_min}, above the pace of "
                f"{facts.weight_per_min} a minute."
            )
        ]
    elif facts.pool is not None and (facts.pool.banned or facts.pool.throttled):
        findings = [unknown("the shared weight pool says the exchange limited this IP address.")]
    return conclude(
        check_id=CHECK_BOOTSTRAP_WEIGHT,
        title="The run kept to the weight plan",
        required="weight charged at most the plan's, no minute above intel.history.weight_per_min",
        observed=(
            f"charged {report.weight_charged} of {report.weight_planned} planned, at most "
            f"{report.peak_weight_per_min} in any minute (pace {facts.weight_per_min})"
        ),
        findings=findings,
        sources=SOURCES_BOOTSTRAP,
    )


def _check_bootstrap_gaps(facts: BootstrapFacts) -> CheckResult:
    if facts.gaps:
        missing = sum(item.missing for item in facts.gaps)
        names = name_list([f"{item.symbol} {item.timeframe.value}" for item in facts.gaps])
        findings = [fail(f"{plural(missing, 'bar')} missing in stored series ({names}).")]
        observed = f"{plural(missing, 'missing bar')} in {plural(len(facts.gaps), 'run')}"
    else:
        findings = [passed()]
        observed = "no hole in any stored series"
    return conclude(
        check_id=CHECK_BOOTSTRAP_GAPS,
        title="The stored series are contiguous",
        required="no hole between the first and the last bar of any series (MD-41)",
        observed=observed,
        findings=findings,
        sources=SOURCES_BOOTSTRAP,
    )


def _check_bootstrap_cross(facts: BootstrapFacts) -> CheckResult:
    cross = facts.crosscheck
    required = "a stored series equals a fresh REST read of the same frame"
    if cross is None:
        return conclude(
            check_id=CHECK_BOOTSTRAP_CROSS,
            title="A stored series equals REST",
            required=required,
            observed="not made",
            findings=[unknown("no series was compared with a fresh REST read.")],
            sources=SOURCES_BOOTSTRAP,
        )
    name = ascii_text(cross.symbol)
    observed = (
        f"{name} {cross.timeframe.value}: {cross.compared} bars compared, "
        f"{cross.differing} differ, {cross.only_stored} stored but not in REST, "
        f"{cross.older_stored} older than the read, {cross.only_rest} only in REST"
    )
    if cross.read_failure:
        findings = [unknown(f"the fresh read failed: {cross.read_failure}")]
    elif not cross.compared:
        findings = [unknown("the two reads share no bar, so nothing was compared.")]
    elif cross.differing:
        findings = [
            fail(f"{plural(cross.differing, 'bar')} of the stored series differ from REST.")
        ]
    elif cross.only_stored:
        findings = [
            fail(
                f"{plural(cross.only_stored, 'stored bar')} lie inside the range of the fresh "
                "read, which has no bar there."
            )
        ]
    else:
        findings = [passed()]
    return conclude(
        check_id=CHECK_BOOTSTRAP_CROSS,
        title="A stored series equals REST",
        required=required,
        observed=observed,
        findings=findings,
        sources=SOURCES_BOOTSTRAP,
    )


def bootstrap_report(facts: BootstrapFacts) -> PreflightReport:
    """The report of ``market bootstrap``: the plan alone, or the plan and the run it describes."""
    checks = [_check_plan(facts)]
    if facts.report is not None:
        checks += [
            _check_pages(facts, facts.report),
            _check_weight(facts, facts.report),
            _check_bootstrap_gaps(facts),
            _check_bootstrap_cross(facts),
        ]
    return PreflightReport(
        subject=SUBJECT_BOOTSTRAP, created_utc_ns=facts.created_utc_ns, checks=tuple(checks)
    )
