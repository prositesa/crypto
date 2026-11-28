"""Plain-text rendering of ``market candles`` and ``market bootstrap`` (pure).

Owner document: MARKET_INTELLIGENCE.md section 5.1 (the candle pipeline) and section 11 (MD-41,
    MD-42); research/binance.md BX-RL-01 (the weight pool); the Phase 3 design of 2026-10-10
    (decision D1 and task T17: the plan printed without ``--run``, per-tier progress, coverage,
    gaps and the budget snapshot).
Filled in: Phase 3 (AR-P-03), READ SIDE ONLY.

The rules of ``market_render`` apply: pure (no clock, no file, no network), ASCII only through
``render.finish``, at most 100 columns, at most 25 rows of a table, "not read" for what was not
read. The progress of a run is APPEND-ONLY lines, never a line that is rewritten.
"""

from collections.abc import Sequence
from decimal import Decimal
from typing import Final

from trader.admin.ctl.market_checks import (
    BootstrapFacts,
    CandlesFacts,
    ScopePlan,
    TierSummary,
    VerifyFacts,
)
from trader.admin.ctl.market_render import labelled, more_rows, names_text, utc_text, wrapped
from trader.admin.ctl.output import LineSink
from trader.admin.ctl.render import INDENT, MAX_ROWS, NOT_READ, TIME_FORMAT, finish, safe_text
from trader.marketdata.history import HistoryProgress
from trader_domain.candles import PAGE_LIMIT, Candle, kline_weight
from trader_domain.clock import NS_PER_MS, NS_PER_S, utc_datetime_from_ns
from trader_domain.contract_family import ContractVenue
from trader_domain.venues import require_binance_segment

LAST_BARS_SHOWN: Final = 5
"""Newest closed bars ``market candles`` lists."""
PROGRESS_STEPS: Final = 10
"""A run prints a progress line each time another tenth of its pages has been read."""
BYTES_PER_BAR: Final = 140
"""About what one stored bar costs in memory (``candle_series``: nine numbers as one text row)."""
BYTES_PER_MEGABYTE: Final = 1_000_000
SECONDS_PER_MINUTE: Final = 60
SHORT_RUN_S: Final = 120
"""Up to this many seconds a duration is said in seconds; beyond, in minutes."""
PERCENT: Final = 100


def duration_text(seconds: float) -> str:
    """``17 s`` up to two minutes, ``8.2 min`` beyond."""
    if seconds <= SHORT_RUN_S:
        return f"{seconds:.0f} s"
    return f"{seconds / SECONDS_PER_MINUTE:.1f} min"


def _moment(milliseconds: int | None) -> str:
    if milliseconds is None:
        return NOT_READ
    return utc_datetime_from_ns(milliseconds * NS_PER_MS).strftime(TIME_FORMAT)


def _number(value: Decimal) -> str:
    return f"{value:f}"


# --- market candles ---------------------------------------------------------------------------


def candles_title_line(utc_ns: int) -> str:
    """The first line of the output of ``market candles`` after the request plan."""
    return f"MARKET CANDLES {utc_text(utc_ns)}  public data, no key, read only"


def _bar_row(candle: Candle) -> str:
    return (
        f"{INDENT}{_moment(candle.open_time_ms):<22} {_number(candle.open):>12} "
        f"{_number(candle.high):>12} {_number(candle.low):>12} {_number(candle.close):>12} "
        f"{_number(candle.volume):>14} {candle.trades:>7}"
    )


def _verify_lines(verify: VerifyFacts) -> list[str]:
    text = (
        f"followed the 1m stream for {verify.window_s:.0f} s: {verify.stream_closed_seen} closed "
        f"messages, {verify.stream_built} bars built by the stream or its aggregation, "
        f"{verify.compared} found in a fresh REST read, {verify.not_in_rest} not there yet, "
        f"{len(verify.mismatches)} differ"
    )
    if not verify.tracked:
        text = "the hub kept no candles for the symbol: its stream was not followed"
    lines = labelled("VERIFY", text)
    for mismatch in verify.mismatches[:MAX_ROWS]:
        lines += wrapped(
            f"open {_moment(mismatch.open_time_ms)} ({mismatch.source.value}): close "
            f"{_number(mismatch.stream_close)} against {_number(mismatch.rest_close)}, volume "
            f"{_number(mismatch.stream_volume)} against {_number(mismatch.rest_volume)}",
            indent=INDENT * 3,
        )
    return lines


def candles_lines(facts: CandlesFacts) -> list[str]:
    """What ``market candles`` shows before the checks: the symbol, the bars, the holes, MD-42.

    Raises:
        ValueError: the record is of a Bybit or OKX segment (``venues.require_binance_segment``).
    """
    name = safe_text(facts.symbol)
    record = facts.record
    if record is not None:
        require_binance_segment(record.venue)
    where = (
        "not listed"
        if record is None
        else f"{record.venue.value} {record.family.user_group}, status {record.status_raw}"
    )
    lines = labelled("SYMBOL", f"{name}  {where}  frame {facts.timeframe.value}")
    page = facts.page_read.value
    if page is None:
        lines += labelled("BARS", f"{NOT_READ}: {facts.page_read.failure}")
        return lines + (_verify_lines(facts.verify) if facts.verify is not None else [])
    weight = kline_weight(facts.limit)
    first = facts.candles[0].open_time_ms if facts.candles else None
    last = facts.candles[-1].open_time_ms if facts.candles else None
    lines += labelled(
        "BARS",
        f"{len(facts.candles)} closed bars, asked for {facts.limit} (weight {weight}); first "
        f"open {_moment(first)}, last open {_moment(last)}",
    )
    short = len(page.bars) + int(page.forming_dropped) < page.requested_limit
    if short:
        lines += labelled(
            "", "fewer bars than asked for: this is the whole history of the symbol (a new listing)"
        )
    lines += labelled(
        "FORMING",
        "the forming bar was left out; every bar shown is closed"
        if page.forming_dropped
        else "the answer held no forming bar; every bar shown is closed",
    )
    if facts.gaps:
        named = ", ".join(
            f"{gap.missing_count} from {_moment(gap.first_missing_open_ms)}"
            for gap in facts.gaps[:MAX_ROWS]
        )
        more = len(facts.gaps) - MAX_ROWS
        tail = f" and {more} more runs" if more > 0 else ""
        lines += labelled("GAPS", f"{len(facts.gaps)} runs of missing bars: {named}{tail}")
    else:
        lines += labelled(
            "GAPS", "none: no open time is missing between the first and the last bar"
        )
    if record is not None and record.venue is ContractVenue.COIN_M:
        lines += labelled("UNITS", "COIN-M: the volume is in contracts, the quote volume in coin")
    newest = facts.candles[-LAST_BARS_SHOWN:]
    head = (
        f"{INDENT}{'open time':<22} {'open':>12} {'high':>12} {'low':>12} {'close':>12} "
        f"{'volume':>14} {'trades':>7}"
    )
    lines += [
        f"LAST     the {len(newest)} newest closed bars (UTC)",
        head,
        *(_bar_row(candle) for candle in newest),
    ]
    if facts.verify is not None:
        lines += _verify_lines(facts.verify)
    return lines


# --- market bootstrap -------------------------------------------------------------------------


def bootstrap_title_line(utc_ns: int) -> str:
    """The first line of the output of ``market bootstrap`` after the request plan."""
    return f"MARKET BOOTSTRAP {utc_text(utc_ns)}  public data, no key, read only"


def _scope_sentence(item: ScopePlan, weight_per_min: int) -> str:
    plan = item.plan
    frames = len(item.frames)
    pages = len(plan.pages)
    time = duration_text(plan.seconds_at(weight_per_min))
    return (
        f"scope {item.scope.value}: {len(item.symbols)} symbols x {frames} frames = {pages} "
        f"requests, weight {plan.total_weight}, about {time} at {weight_per_min}/min"
    )


def _run_total_sentence(item: ScopePlan, first: tuple[int, int], check_weight: int) -> str:
    """The total of a run: the requests made first, the pages, the page that checks a series."""
    first_requests, first_weight = first
    checks = 1 if item.symbols and item.frames else 0
    requests = first_requests + len(item.plan.pages) + checks
    weight = first_weight + item.plan.total_weight + checks * check_weight
    check = (
        f" and {checks} page (weight {check_weight}) that checks one stored series against REST"
        if checks
        else ""
    )
    return (
        f"the run: {first_requests} requests first (weight {first_weight}), the "
        f"{len(item.plan.pages)} pages{check}: {requests} REST requests, weight {weight} in all"
    )


def plan_lines(
    plans: Sequence[ScopePlan],
    weight_per_min: int,
    *,
    run: bool,
    first: tuple[int, int] = (0, 0),
    check_weight: int = 0,
) -> list[str]:
    """The plan of every scope printed: symbols, frames, requests, weight, time at the pace.

    For a run of one scope, ``first`` (requests, weight already made before the plan: the
    listings and the exchange time) and ``check_weight`` (the one page that checks a stored series
    afterwards) give the total of the whole run, so no printed number is below what the run asks
    for (hardening finding H7-F2).
    """
    lines = labelled(
        "PLAN",
        f"pages of {PAGE_LIMIT} bars, weight 2 each; the pace is intel.history.weight_per_min = "
        f"{weight_per_min} a minute (the shared pool has room for the rest of the hub)",
    )
    for item in plans:
        lines += wrapped(_scope_sentence(item, weight_per_min), indent=INDENT)
        if item.symbols:
            lines += wrapped(
                f"symbols: {names_text(item.symbols)}; frames: "
                + ", ".join(frame.value for frame in item.frames),
                indent=INDENT * 3,
            )
    if run and len(plans) == 1:
        lines += wrapped(_run_total_sentence(plans[0], first, check_weight), indent=INDENT)
        held = len(plans[0].plan.pages) * PAGE_LIMIT * BYTES_PER_BAR // BYTES_PER_MEGABYTE
        lines += wrapped(
            f"At most about {held} MB of bars are held in memory until the command ends.",
            indent=INDENT,
        )
    return lines


def reading_lines(item: ScopePlan) -> list[str]:
    """The sentence between the plan and the first page of a run."""
    return [
        "",
        *wrapped(
            f"Reading {len(item.plan.pages)} pages of scope {item.scope.value} now. Ctrl+C stops "
            "the command; nothing is stored anywhere but in memory."
        ),
    ]


class ProgressPrinter:
    """Prints a line each time another tenth of the pages is read (called by the bootstrap)."""

    def __init__(self, out: LineSink) -> None:
        """Print to ``out``."""
        self._out = out
        self._step = -1

    def __call__(self, progress: HistoryProgress) -> None:
        """Print the progress line if a new tenth of the pages was read since the last one."""
        total = progress.pages_planned
        if total <= 0:
            return
        step = progress.pages_done * PROGRESS_STEPS // total
        if step == self._step:
            return
        self._step = step
        percent = progress.pages_done * PERCENT // total
        seconds = progress.elapsed_ns / NS_PER_S
        line = (
            f"progress {progress.pages_done}/{total} pages ({percent}%)  weight "
            f"{progress.weight_charged}/{progress.weight_planned}  series "
            f"{progress.series_done}/{progress.series_planned}  bars {progress.bars_added}  "
            f"elapsed {duration_text(seconds)}"
        )
        for part in finish(wrapped(line, indent="", hanging=INDENT * 4)):
            self._out.line(part)


def _tier_row(tier: TierSummary) -> str:
    return (
        f"{INDENT}{tier.timeframe.value:<6} {tier.series:>7} {tier.complete:>9} {tier.short:>6} "
        f"{tier.partial:>8} {tier.failed:>7} {tier.not_started:>8} {tier.bars:>9}  "
        f"{_moment(tier.oldest_open_ms)}"
    )


def _run_lines(facts: BootstrapFacts) -> list[str]:
    report = facts.report
    if report is None:
        return []
    lines = labelled(
        "RUN",
        f"{report.pages_fetched} of {report.pages_planned} pages read in "
        f"{duration_text(report.elapsed_ns / NS_PER_S)}; weight charged {report.weight_charged} of "
        f"{report.weight_planned} planned; at most {report.peak_weight_per_min} in any minute "
        f"(pace {facts.weight_per_min}); {report.retries} retries, {report.refusals_waited} "
        f"refusals of the local budget waited out; bars: {report.bars_added} stored, "
        f"{report.bars_unchanged} already held, {report.bars_replaced} replaced, "
        f"{report.bars_rejected} rejected",
    )
    if report.stop is not None:
        seconds = report.retry_after_ns // NS_PER_S
        lines += labelled("STOPPED", f"{report.stop.value}: wait at least {seconds} s")
    for sample in report.samples:
        lines += labelled("SAMPLE", safe_text(sample))
    head = (
        f"{INDENT}{'frame':<6} {'series':>7} {'complete':>9} {'short':>6} {'partial':>8} "
        f"{'failed':>7} {'not run':>8} {'bars':>9}  oldest bar (UTC)"
    )
    lines += ["TIERS    how the series of each frame ended", head]
    lines += [_tier_row(tier) for tier in facts.tiers]
    return lines


def _gap_lines(facts: BootstrapFacts) -> list[str]:
    if not facts.gaps:
        return labelled("GAPS", "none: no hole in any stored series")
    shown = facts.gaps[:MAX_ROWS]
    lines = labelled("GAPS", f"{len(facts.gaps)} runs of missing bars")
    lines += [
        f"{INDENT}{safe_text(item.symbol):<18} {item.timeframe.value:<4} {item.missing} bars from "
        f"{_moment(item.first_open_ms)}"
        for item in shown
    ]
    return lines + more_rows(len(shown), len(facts.gaps))


def _budget_lines(facts: BootstrapFacts) -> list[str]:
    pool = facts.pool
    if pool is None:
        return labelled("BUDGET", f"shared REST pool {NOT_READ}")
    limit = "" if not pool.limit_per_minute else f" of {pool.limit_per_minute}"
    state = "banned" if pool.banned else ("throttled" if pool.throttled else "not limited")
    return labelled(
        "BUDGET",
        f"shared REST pool: used about {pool.used_estimate}{limit} in the last minute, "
        f"this program's own {pool.own_in_window}; the exchange has {state} this IP address",
    )


def _cross_lines(facts: BootstrapFacts) -> list[str]:
    cross = facts.crosscheck
    if cross is None:
        return labelled("CROSS", f"{NOT_READ}: no series was compared with REST")
    name = safe_text(cross.symbol)
    if cross.read_failure:
        return labelled("CROSS", f"{name} {cross.timeframe.value} {NOT_READ}: {cross.read_failure}")
    return labelled(
        "CROSS",
        f"{name} {cross.timeframe.value} against a fresh REST read: {cross.compared} bars "
        f"compared, {cross.differing} differ, {cross.only_stored} stored but not in REST, "
        f"{cross.older_stored} older than the read, {cross.only_rest} only in REST (closed since "
        "the run read its newest page)",
    )


def bootstrap_result_lines(facts: BootstrapFacts) -> list[str]:
    """What follows the plan: for a dry run a sentence, for a run its results."""
    if facts.report is None:
        return [
            "",
            *wrapped(
                "Nothing was read but the two listings. Add --run to read the pages of the plan "
                "(with --scope to choose which)."
                if not facts.listing_failures
                else "A listing or the exchange time could not be read, so nothing was run."
            ),
        ]
    lines = ["", *_run_lines(facts)]
    lines += _gap_lines(facts)
    lines += _budget_lines(facts)
    lines += _cross_lines(facts)
    return lines
