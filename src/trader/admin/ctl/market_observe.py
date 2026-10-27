"""``market watch`` and ``market book``: run the hub for a window and print what it shows.

Owner document: MARKET_INTELLIGENCE.md section 3 (the hub and its health) and section 11 (what is
    judged); research/binance.md BX-DC-19 (the local order book procedure); the Phase 3 design of
    2026-10-10 (task T17) and the user's amendment of the same day (A2: the commands are thin
    diagnostic clients; they compose the same hub, parse arguments and print).
Filled in: Phase 3 (AR-P-03), READ SIDE ONLY. Public data, no key, nothing is sent but public GET
    and nothing is subscribed to but public streams.

``run_watch`` starts the hub through the observation of the market check (the same start-up as
``market check``: watch set, ready wait, the three reads of the cross-check), prints a block every
``--interval-s`` seconds until the window ends, and ends with the final verdict, the report of the
market check over the whole window. Ctrl+C is the NORMAL way to stop it: ``asyncio.run`` cancels
the main task, the window ends there, the hub is stopped and the verdict of the seconds observed is
printed, with the exit code of that verdict (not 4). A second Ctrl+C raises ``KeyboardInterrupt``
at once and the command ends with exit code 4 (``market._guarded``). UNVERIFIED on a real console
(plan section 6): the user tries it once.

``run_book`` watches ONE symbol for the window and prints how its local book was joined to its
snapshot, the touch, the levels, the depth bands, the update id chain and the top cross-check, then
the checks of the market check that concern a book. Everything it prints comes from the hub: the
join record of the book (``BookHealth.join``), the view of the book and the counters.
"""

import asyncio
from collections import Counter

from trader.admin.ctl.exit_codes import EXIT_UNVERIFIED, exit_code_for
from trader.admin.ctl.market_args import BookArguments, WatchArguments
from trader.admin.ctl.market_checks import book_report
from trader.admin.ctl.market_render import (
    check_report_lines,
    hold_off_lines,
    utc_text,
    verdict_lines,
)
from trader.admin.ctl.market_render_observe import (
    WORST_SHOWN,
    LinkSample,
    WatchSample,
    WorstSymbol,
    book_block_lines,
    watch_cancelled_lines,
    watch_end_lines,
    watch_header_lines,
    watch_tick_lines,
)
from trader.admin.ctl.market_wiring import MarketRuntime
from trader.admin.ctl.marketcheck import CheckPlan, evaluate_market_check
from trader.admin.ctl.marketcheck.runner import (
    CrossCheckReads,
    Observation,
    observe_hub,
    read_cross_check,
    unread_cross_check,
)
from trader.admin.ctl.output import LineSink
from trader.admin.ctl.render import finish
from trader.marketdata.session import MarketHub
from trader_domain.clock import NS_PER_S
from trader_domain.contract_family import ContractRecord, ContractVenue
from trader_domain.market_quality import DataState

VENUES = (ContractVenue.USD_M, ContractVenue.COIN_M)
NOT_READ_BY_BOOK = "not read: this command judges no listing"
INTERRUPTED_BEFORE_READS = "not read: the window was stopped by Ctrl+C before the reads were made"


def _consume_cancellation() -> None:
    """Take back the cancel request that ended a wait: the command goes on to finish its output.

    ``asyncio.run`` cancels the main task once on the first Ctrl+C; the command treats that as "stop
    now", not as an error, so it must be able to await again (the hub is stopped by awaiting).
    """
    task = asyncio.current_task()
    if task is not None:
        task.uncancel()


def find_record(hub: MarketHub, symbol: str) -> ContractRecord | None:
    """The contract record of ``symbol`` in the listing of either host, or None."""
    for venue in VENUES:
        listing = hub.listing(venue)
        record = None if listing is None else listing.get(symbol)
        if record is not None:
            return record
    return None


# --- market watch -----------------------------------------------------------------------------


def take_sample(runtime: MarketRuntime, started_mono_ns: int) -> WatchSample:
    """What the hub shows now, as the finished values of one block of ``market watch``."""
    hub = runtime.hub
    view = hub.view
    health = hub.health()
    counts: Counter[DataState] = Counter()
    ranked = []
    excluded = 0
    for symbol in view.symbols(None):
        verdict = view.verdict(symbol)
        if verdict.excluded:
            excluded += 1
            continue
        counts[verdict.state] += 1
        if verdict.state.rank >= DataState.LAGGING.rank:
            ranked.append(verdict)
    ranked.sort(key=lambda item: (-item.state.rank, item.symbol))
    verdict_of_all = view.global_verdict()
    pool = health.rest_pool
    lag, loop = health.lag, health.loop_lag
    return WatchSample(
        elapsed_s=(runtime.clock.monotonic_ns() - started_mono_ns) / NS_PER_S,
        utc_ns=runtime.clock.now_utc_ns(),
        global_state=verdict_of_all.state,
        gate_open=verdict_of_all.allows_entries,
        counts=tuple((state, counts[state]) for state in DataState),
        excluded=excluded,
        worst=tuple(
            WorstSymbol(
                symbol=item.symbol,
                state=item.state,
                reason=item.reasons[0].value if item.reasons else "",
            )
            for item in ranked[:WORST_SHOWN]
        ),
        lag_p50=None if lag is None else lag.p50,
        lag_p95=None if lag is None else lag.p95,
        loop_p99=None if loop is None else loop.p99,
        links=tuple(
            LinkSample(link=item.connection_id, phase=item.state, frames=item.frames)
            for item in health.connections
        ),
        pool_used=None if pool is None else pool.used_estimate,
        pool_limit=None if pool is None else pool.limit_per_minute,
        reconnects=sum(item.reconnects_1h for item in health.connections),
        resyncs=health.total_resyncs,
    )


async def _blocks_until_deadline(
    out: LineSink, runtime: MarketRuntime, observation: Observation, arguments: WatchArguments
) -> None:
    """Print a block every interval until the window ends (the end itself prints no block)."""
    clock, waiter = runtime.clock, runtime.waiter
    started = observation.started_mono_ns
    deadline = started + arguments.seconds * NS_PER_S
    step = arguments.interval_s * NS_PER_S
    previous: WatchSample | None = None
    next_block = started + step
    while next_block < deadline:
        await waiter.wait_until(next_block)
        sample = take_sample(runtime, started)
        for line in watch_tick_lines(sample, previous):
            out.line(line)
        previous = sample
        now = clock.monotonic_ns()
        while next_block <= now:  # a block that came late does not bring the missed ones with it
            next_block += step
    await waiter.wait_until(deadline)


async def _window(
    out: LineSink, runtime: MarketRuntime, observation: Observation, arguments: WatchArguments
) -> tuple[CrossCheckReads, bool]:
    """The reads of the check and the blocks; the reads and True when Ctrl+C ended the window."""
    reads: CrossCheckReads | None = None
    try:
        reads = await read_cross_check(runtime)
        for line in watch_header_lines(
            observation.watch,
            utc_ns=runtime.clock.now_utc_ns(),
            seconds=arguments.seconds,
            interval_s=arguments.interval_s,
        ):
            out.line(line)
        await _blocks_until_deadline(out, runtime, observation, arguments)
    except asyncio.CancelledError:
        _consume_cancellation()
        return (unread_cross_check(INTERRUPTED_BEFORE_READS) if reads is None else reads), True
    return reads, False


async def run_watch(out: LineSink, runtime: MarketRuntime, arguments: WatchArguments) -> int:
    """Run ``market watch``; return its exit code (the code of the final verdict)."""
    plan = CheckPlan(symbols=arguments.symbols, families=arguments.families)
    code: int | None = None
    try:
        async with observe_hub(runtime, plan) as observation:
            reads, interrupted = await _window(out, runtime, observation, arguments)
            facts = observation.facts(reads)
            report = evaluate_market_check(facts)
            for line in watch_end_lines(observed_s=facts.observed_s, interrupted=interrupted):
                out.line(line)
            for line in check_report_lines(facts, report, show_all=arguments.show_all):
                out.line(line)
            code = exit_code_for(report)
    except asyncio.CancelledError:
        _consume_cancellation()
        if code is None:  # stopped while the hub was starting: there was no window
            for line in watch_cancelled_lines():
                out.line(line)
            return EXIT_UNVERIFIED
    return code


# --- market book ------------------------------------------------------------------------------


def book_title_line(utc_ns: int) -> str:
    """The first line of the output of ``market book`` after the request plan."""
    return f"MARKET BOOK {utc_text(utc_ns)}  public data, no key, read only"


async def run_book(
    out: LineSink, runtime: MarketRuntime, arguments: BookArguments, *, snapshot_limit: int
) -> int:
    """Run ``market book``; return its exit code (0 clean, 1 a check failed, 3 not verified)."""
    plan = CheckPlan(symbols=(arguments.symbol,))
    hub = runtime.hub
    async with observe_hub(runtime, plan) as observation:
        if observation.watch.watched:
            deadline = observation.started_mono_ns + arguments.seconds * NS_PER_S
            await runtime.waiter.wait_until(deadline)
        facts = observation.facts(unread_cross_check(NOT_READ_BY_BOOK))
        view = hub.view.book(arguments.symbol, None)
        record = find_record(hub, arguments.symbol)
    report = book_report(facts)
    lines = [book_title_line(facts.created_utc_ns), ""]
    lines += book_block_lines(
        facts,
        symbol=arguments.symbol,
        record=record,
        view=view,
        levels=arguments.levels,
        snapshot_limit=snapshot_limit,
        seconds=arguments.seconds,
    )
    lines += verdict_lines(report, hold_off_lines(facts))
    for line in finish(lines):
        out.line(line)
    return exit_code_for(report)
