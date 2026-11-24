"""``market candles`` and ``market bootstrap``: closed bars by REST, and the history plan.

Owner document: MARKET_INTELLIGENCE.md section 5.1 (the candle pipeline: bootstrap by REST, the 1m
    stream aggregated upward and verified against REST, MI-D03) and section 11 (MD-41 a hole in the
    bars is a fault, MD-42 REST is the authority); research/binance.md BX-RL-01 to BX-RL-03 (the
    weight pool, 429, the IP ban); the Phase 3 design of 2026-10-10 (decision D1 and task T17) and
    the user's amendment of the same day (A2: the commands are thin diagnostic clients).
Filled in: Phase 3 (AR-P-03), READ SIDE ONLY. The only exchange calls are the public GET reads of
    ``MarketRest``; the data lives in memory and is dropped when the command ends (decision D24).

``run_candles`` reads closed bars of one symbol and one timeframe and says what it found: how many,
from when to when, whether the forming bar was left out, whether a bar is missing. With ``--verify``
it also runs the hub for a short window, lets the 1m stream build bars (and the coarser ones from
them), and compares every bar the stream built with a fresh REST read (MD-42).

``run_bootstrap`` prints the plan of the history reads (the pages, their weight and the minutes at
``intel.history.weight_per_min``); without ``--run`` that is all it does after reading the two
listings. With ``--run`` it executes the plan with ``HistoryBootstrap`` into a ``CandleStore``,
prints the progress, the coverage, the gaps and the budget, and checks one stored series against a
fresh REST read. A 429 or a 418 stops the run and the output says how long to wait.
"""

from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from decimal import Decimal
from functools import partial
from typing import Final

from trader.admin.ctl.exit_codes import exit_code_for
from trader.admin.ctl.market_args import BootstrapArguments, CandlesArguments
from trader.admin.ctl.market_checks import (
    BarMismatch,
    BootstrapFacts,
    CandlesFacts,
    GapFact,
    ScopePlan,
    SeriesCrossCheck,
    TierSummary,
    VerifyFacts,
    bootstrap_report,
    candles_report,
)
from trader.admin.ctl.market_observe import find_record
from trader.admin.ctl.market_plan import bootstrap_first_plan, cross_check_weight, verify_limit
from trader.admin.ctl.market_render import limit_notice_lines, verdict_lines
from trader.admin.ctl.market_render_history import (
    ProgressPrinter,
    bootstrap_result_lines,
    bootstrap_title_line,
    candles_lines,
    candles_title_line,
    plan_lines,
    reading_lines,
)
from trader.admin.ctl.market_wiring import MarketRuntime
from trader.admin.ctl.marketcheck import CheckPlan
from trader.admin.ctl.marketcheck.facts import RestRead
from trader.admin.ctl.marketcheck.runner import RestReader, observe_hub
from trader.admin.ctl.output import LineSink
from trader.admin.ctl.render import finish
from trader.marketdata.candle_store import CandleSettings, CandleStore, ExchangeNow
from trader.marketdata.history import (
    HistoryBootstrap,
    HistoryReport,
    HistorySettings,
    SeriesState,
    tier_of,
)
from trader.marketdata.universe import ReferenceRole, reference_symbols
from trader_domain.candles import (
    PAGE_LIMIT,
    SCOPE_TIMEFRAMES,
    Candle,
    CandleKind,
    CandleSource,
    HistoryScope,
    HistoryTier,
    Timeframe,
    candles_differ,
    find_gaps,
    plan_history,
)
from trader_domain.clock import NS_PER_MS, NS_PER_S
from trader_domain.contract_family import ContractRecord, ContractVenue
from trader_domain.market_models import KlineBar, KlinePage, Listing
from trader_domain.market_ports import MarketRest

VENUES: Final = (ContractVenue.USD_M, ContractVenue.COIN_M)
CLOCK_MARGIN_MS: Final = 1_000
"""Engineering bound, no document id: how long before the exchange time a bar must have closed for
the newest page of the plan to include it (the clock estimate is good to about 150 ms)."""
ALL_SCOPES: Final = tuple(HistoryScope)
NOT_LISTED: Final = "not read: the symbol is not in a listing"


# --- shared pieces ----------------------------------------------------------------------------


def candle_of(
    symbol: str, timeframe: Timeframe, bar: KlineBar, source: CandleSource = CandleSource.REST
) -> Candle:
    """The closed TRADE candle of a REST bar.

    Raises:
        ValueError: the bar does not fit the timeframe (see ``Candle``).
    """
    return Candle.from_bar(
        symbol=symbol,
        timeframe=timeframe,
        kind=CandleKind.TRADE,
        source=source,
        bar=bar,
        closed=True,
    )


def candles_of(
    page: KlinePage, symbol: str, timeframe: Timeframe
) -> tuple[tuple[Candle, ...], int]:
    """The candles of a page and the number of bars no candle could be made of."""
    found: list[Candle] = []
    rejected = 0
    for bar in page.bars:
        try:
            found.append(candle_of(symbol, timeframe, bar))
        except ValueError:
            rejected += 1
    return tuple(found), rejected


@dataclass(frozen=True, slots=True)
class SeriesCompare:
    """The result of laying stored bars against a fresh REST read of the same frame."""

    compared: int
    differing: int
    only_stored: int
    older_stored: int
    only_rest: int
    mismatches: tuple[BarMismatch, ...]


def compare_series(
    stored: Sequence[Candle], fresh: Sequence[Candle], *, tick_size: Decimal, tolerance: Decimal
) -> SeriesCompare:
    """Compare bars by open time: those in both, those only stored and those only in REST.

    A stored bar that REST does not have is ``only_stored`` when it lies inside the range of the
    fresh read (a discrepancy) and ``older_stored`` when it opened before the fresh read begins
    (the read does not reach it, so nothing can be said).
    """
    by_open = {candle.open_time_ms: candle for candle in fresh}
    first_fresh = min(by_open, default=None)
    seen: set[int] = set()
    mismatches: list[BarMismatch] = []
    compared = only_stored = older_stored = 0
    for candle in stored:
        other = by_open.get(candle.open_time_ms)
        if other is None:
            if first_fresh is not None and candle.open_time_ms < first_fresh:
                older_stored += 1
            else:
                only_stored += 1
            continue
        seen.add(candle.open_time_ms)
        compared += 1
        if candles_differ(candle, other, tick_size=tick_size, volume_tolerance=tolerance):
            mismatches.append(
                BarMismatch(
                    open_time_ms=candle.open_time_ms,
                    source=candle.source,
                    stream_close=candle.close,
                    rest_close=other.close,
                    stream_volume=candle.volume,
                    rest_volume=other.volume,
                )
            )
    return SeriesCompare(
        compared=compared,
        differing=len(mismatches),
        only_stored=only_stored,
        older_stored=older_stored,
        only_rest=len(by_open) - len(seen),
        mismatches=tuple(mismatches),
    )


def _tolerance(runtime: MarketRuntime) -> Decimal:
    return Decimal(str(runtime.policy.candle_vol_tol_frac))


async def _page_read(
    reader: RestReader, rest: MarketRest, record: ContractRecord | None, arguments: CandlesArguments
) -> RestRead[KlinePage]:
    if record is None:
        return RestRead(failure=NOT_LISTED)
    return await reader.read(
        partial(
            rest.fetch_klines,
            record.venue,
            record.symbol,
            arguments.timeframe.value,
            arguments.limit,
            None,
        )
    )


def _facts_of_page(
    runtime: MarketRuntime,
    arguments: CandlesArguments,
    record: ContractRecord | None,
    failures: tuple[str, ...],
    page_read: RestRead[KlinePage],
) -> CandlesFacts:
    page = page_read.value
    candles, rejected = (
        ((), 0) if page is None else candles_of(page, arguments.symbol, arguments.timeframe)
    )
    return CandlesFacts(
        symbol=arguments.symbol,
        timeframe=arguments.timeframe,
        limit=arguments.limit,
        created_utc_ns=runtime.clock.now_utc_ns(),
        now_ms=runtime.clock.now_utc_ns() // NS_PER_MS,
        record=record,
        listing_failures=failures,
        page_read=page_read,
        candles=candles,
        rejected=rejected,
        gaps=find_gaps(candles, arguments.timeframe) if candles else (),
    )


# --- market candles ---------------------------------------------------------------------------


async def _read_without_hub(runtime: MarketRuntime, arguments: CandlesArguments) -> CandlesFacts:
    """Read the two listings, find the symbol, read its bars. No connection is opened."""
    reader = RestReader()
    record: ContractRecord | None = None
    failures: list[str] = []
    for venue in VENUES:
        read = await reader.read(partial(runtime.rest.fetch_listing, venue))
        if read.value is None:
            failures.append(f"{read.failure} ({venue.value} listing)")
        elif record is None:
            record = read.value.get(arguments.symbol)
    page_read = await _page_read(reader, runtime.rest, record, arguments)
    return _facts_of_page(runtime, arguments, record, tuple(failures), page_read)


async def _verify(
    runtime: MarketRuntime,
    arguments: CandlesArguments,
    record: ContractRecord | None,
    *,
    window_s: float,
) -> VerifyFacts:
    """Compare the bars the stream built with a fresh REST read of the same frame (MD-42)."""
    store = runtime.hub.candles
    frame = arguments.timeframe
    blank = VerifyFacts(
        window_s=window_s,
        tracked=False,
        stream_closed_seen=0,
        stream_built=0,
        compared=0,
        not_in_rest=0,
        mismatches=(),
    )
    if store is None or record is None or store.coverage(record.symbol, frame) is None:
        return blank
    built = [
        candle
        for candle in store.closed(record.symbol, frame)
        if candle.source is not CandleSource.REST
    ]
    seen = store.counters.closed_seen
    base = replace(blank, tracked=True, stream_closed_seen=seen, stream_built=len(built))
    if not built:
        return base
    read = await RestReader().read(
        partial(
            runtime.rest.fetch_klines,
            record.venue,
            record.symbol,
            frame.value,
            verify_limit(arguments.seconds, frame),
            None,
        )
    )
    page = read.value
    if page is None:
        return replace(base, read_failure=read.failure)
    fresh, _ = candles_of(page, record.symbol, frame)
    result = compare_series(built, fresh, tick_size=record.tick_size, tolerance=_tolerance(runtime))
    return replace(
        base,
        compared=result.compared,
        not_in_rest=result.only_stored + result.older_stored,
        mismatches=result.mismatches,
    )


async def _read_with_hub(runtime: MarketRuntime, arguments: CandlesArguments) -> CandlesFacts:
    """Run the hub on the symbol for the window, read its bars, verify the stream against REST."""
    hub = runtime.hub
    async with observe_hub(runtime, CheckPlan(symbols=(arguments.symbol,))) as observation:
        record = find_record(hub, arguments.symbol)
        failures = tuple(
            f"{venue.value} listing not read" for venue in VENUES if hub.listing(venue) is None
        )
        reader = RestReader()
        page_read = await _page_read(reader, runtime.rest, record, arguments)
        base = _facts_of_page(runtime, arguments, record, failures, page_read)
        if observation.watch.watched:
            await runtime.waiter.wait_until(
                observation.started_mono_ns + arguments.seconds * NS_PER_S
            )
        elapsed_s = (runtime.clock.monotonic_ns() - observation.started_mono_ns) / NS_PER_S
        verify = await _verify(runtime, arguments, record, window_s=elapsed_s)
    return replace(base, verify=verify)


async def run_candles(out: LineSink, runtime: MarketRuntime, arguments: CandlesArguments) -> int:
    """Run ``market candles``; return its exit code (0 clean, 1 a check failed, 3 not verified)."""
    if arguments.verify:
        facts = await _read_with_hub(runtime, arguments)
    else:
        facts = await _read_without_hub(runtime, arguments)
    report = candles_report(facts)
    sentences = [
        *facts.listing_failures,
        facts.page_read.failure,
        "" if facts.verify is None else facts.verify.read_failure,
    ]
    notice = limit_notice_lines(
        sentences,
        pool=runtime.hub.health().rest_pool,
        skipped=not facts.page_read.attempted,
        created_utc_ns=facts.created_utc_ns,
        reads=(facts.page_read,),
    )
    lines = [candles_title_line(facts.created_utc_ns), ""]
    lines += candles_lines(facts)
    lines += verdict_lines(report, notice)
    for line in finish(lines):
        out.line(line)
    return exit_code_for(report)


# --- market bootstrap -------------------------------------------------------------------------


def _no_exchange_time() -> ExchangeNow | None:
    """The store of the bootstrap reads no clock of the exchange: it only stores pages."""
    return None


def tier_symbols(scope: HistoryScope, listings: Sequence[Listing]) -> tuple[str, ...]:
    """The symbols of a scope: the reference symbols (watch) or every TRADING symbol (universe)."""
    usable = {
        record.symbol
        for listing in listings
        for record in listing.records
        if record.is_trading and record.tick_size > 0
    }
    if scope is HistoryScope.WATCH:
        return tuple(symbol for symbol in reference_symbols(listings).symbols if symbol in usable)
    return tuple(sorted(usable))


def scope_frames(scope: HistoryScope, chosen: Sequence[Timeframe]) -> tuple[Timeframe, ...]:
    """The frames a scope reads, narrowed to ``chosen`` (all of the scope for none)."""
    return tuple(frame for frame in SCOPE_TIMEFRAMES[scope] if not chosen or frame in set(chosen))


def scope_plan(
    scope: HistoryScope,
    listings: Sequence[Listing],
    chosen: Sequence[Timeframe],
    *,
    history: HistorySettings,
    now_ms: int,
) -> ScopePlan | None:
    """The plan of one scope, or None when the chosen frames leave nothing of the scope."""
    frames = scope_frames(scope, chosen)
    if not frames:
        return None
    symbols = tier_symbols(scope, listings)
    full = tier_of(scope, symbols, history.min_days)
    tier = HistoryTier(
        name=full.name,
        symbols=full.symbols,
        frames=tuple(item for item in full.frames if item.timeframe in frames),
    )
    plan = plan_history([tier], now_ms, uncertainty_ms=CLOCK_MARGIN_MS)
    return ScopePlan(scope=scope, symbols=symbols, frames=frames, plan=plan)


def _summaries(
    report: HistoryReport, store: CandleStore, item: ScopePlan
) -> tuple[tuple[TierSummary, ...], tuple[GapFact, ...]]:
    """What each timeframe holds after the run, and every hole in the stored series."""
    tiers: list[TierSummary] = []
    gaps: list[GapFact] = []
    for frame in item.frames:
        states = Counter(outcome.state for outcome in report.series if outcome.timeframe is frame)
        bars = 0
        opens: list[int] = []
        closes: list[int] = []
        for symbol in item.symbols:
            coverage = store.coverage(symbol, frame)
            if coverage is None:
                continue
            bars += coverage.count
            if coverage.first_open_ms is not None and coverage.last_open_ms is not None:
                opens.append(coverage.first_open_ms)
                closes.append(coverage.last_open_ms)
            gaps.extend(
                GapFact(
                    symbol=symbol,
                    timeframe=frame,
                    first_open_ms=gap.first_missing_open_ms,
                    last_open_ms=gap.last_missing_open_ms,
                    missing=gap.missing_count,
                )
                for gap in coverage.gaps
            )
        tiers.append(
            TierSummary(
                timeframe=frame,
                series=sum(states.values()),
                complete=states[SeriesState.COMPLETE],
                short=states[SeriesState.SHORT],
                partial=states[SeriesState.PARTIAL],
                failed=states[SeriesState.FAILED],
                not_started=states[SeriesState.NOT_STARTED],
                bars=bars,
                oldest_open_ms=min(opens, default=None),
                newest_open_ms=max(closes, default=None),
            )
        )
    return tuple(tiers), tuple(gaps)


async def _cross_check(
    runtime: MarketRuntime,
    store: CandleStore,
    item: ScopePlan,
    listings: Sequence[Listing],
    records: Mapping[str, ContractRecord],
) -> SeriesCrossCheck | None:
    """Lay one stored series (the reference BTC perpetual, else the first symbol) against REST."""
    if not item.symbols or not item.frames:
        return None
    reference = reference_symbols(listings).get(ReferenceRole.BTC_PERPETUAL)
    symbol = next((name for name in item.symbols if name == reference), item.symbols[0])
    frame = Timeframe.H1 if Timeframe.H1 in item.frames else item.frames[0]
    record = records[symbol]
    read = await RestReader().read(
        partial(runtime.rest.fetch_klines, record.venue, symbol, frame.value, PAGE_LIMIT, None)
    )
    page = read.value
    if page is None:
        return SeriesCrossCheck(
            symbol=symbol,
            timeframe=frame,
            compared=0,
            differing=0,
            only_stored=0,
            older_stored=0,
            only_rest=0,
            read_failure=read.failure,
        )
    fresh, _ = candles_of(page, symbol, frame)
    result = compare_series(
        store.closed(symbol, frame),
        fresh,
        tick_size=record.tick_size,
        tolerance=_tolerance(runtime),
    )
    return SeriesCrossCheck(
        symbol=symbol,
        timeframe=frame,
        compared=result.compared,
        differing=result.differing,
        only_stored=result.only_stored,
        older_stored=result.older_stored,
        only_rest=result.only_rest,
    )


async def _listings(runtime: MarketRuntime, reader: RestReader) -> tuple[list[Listing], list[str]]:
    listings: list[Listing] = []
    failures: list[str] = []
    for venue in VENUES:
        read = await reader.read(partial(runtime.rest.fetch_listing, venue))
        if read.value is None:
            failures.append(f"{read.failure} ({venue.value} listing)")
        else:
            listings.append(read.value)
    return listings, failures


def _plans_for(
    arguments: BootstrapArguments,
    listings: Sequence[Listing],
    *,
    history: HistorySettings,
    now_ms: int,
) -> tuple[ScopePlan, ...]:
    """The plans to print: the chosen scope, the watch scope for ``--run``, else all three."""
    if arguments.scope is not None:
        scopes: tuple[HistoryScope, ...] = (arguments.scope,)
    elif arguments.run:
        scopes = (HistoryScope.WATCH,)
    else:
        scopes = ALL_SCOPES
    plans = (
        scope_plan(scope, listings, arguments.frames, history=history, now_ms=now_ms)
        for scope in scopes
    )
    return tuple(item for item in plans if item is not None)


async def _execute(
    out: LineSink,
    runtime: MarketRuntime,
    facts: BootstrapFacts,
    listings: Sequence[Listing],
    history: HistorySettings,
) -> BootstrapFacts:
    """Run the one plan of ``facts`` into a store; return the facts with the run's results."""
    (item,) = facts.plans
    records = {record.symbol: record for listing in listings for record in listing.records}
    store = CandleStore(
        runtime.clock,
        CandleSettings.from_policy(runtime.policy, history.min_days),
        _no_exchange_time,
    )
    for symbol in item.symbols:
        store.track(symbol, records[symbol].venue, records[symbol].tick_size)
    venues = {symbol: records[symbol].venue for symbol in item.symbols}
    printer = ProgressPrinter(out)
    bootstrap = HistoryBootstrap(runtime.rest, store, runtime.clock, runtime.waiter, history)
    report = await bootstrap.run(item.plan, venues, progress=printer)
    tiers, gaps = _summaries(report, store, item)
    crosscheck = await _cross_check(runtime, store, item, listings, records)
    return replace(
        facts,
        report=report,
        tiers=tiers,
        gaps=gaps,
        crosscheck=crosscheck,
        pool=runtime.hub.health().rest_pool,
    )


async def run_bootstrap(
    out: LineSink,
    runtime: MarketRuntime,
    arguments: BootstrapArguments,
    *,
    history: HistorySettings,
) -> int:
    """Run ``market bootstrap``; return its exit code (0 clean, 1 a check failed, 3 not verified).

    Without ``--run`` only the two listings are read and the plan is printed. With ``--run`` the
    exchange time is read too, the plan is printed before any page is read, and then it is run.
    """
    reader = RestReader()
    first = bootstrap_first_plan(run=arguments.run)
    listings, failures = await _listings(runtime, reader)
    host_ms = runtime.clock.now_utc_ns() // NS_PER_MS
    now_ms = host_ms
    if arguments.run:
        time_read = await reader.read(runtime.rest.fetch_server_time)
        if time_read.value is None:
            failures.append(f"{time_read.failure} (exchange time)")
        else:
            now_ms = time_read.value
    facts = BootstrapFacts(
        plans=_plans_for(arguments, listings, history=history, now_ms=now_ms),
        created_utc_ns=runtime.clock.now_utc_ns(),
        weight_per_min=history.weight_per_min,
        listing_failures=tuple(failures),
    )
    head = [
        bootstrap_title_line(facts.created_utc_ns),
        "",
        *plan_lines(
            facts.plans,
            history.weight_per_min,
            run=arguments.run,
            first=(first.requests, first.weight),
            check_weight=cross_check_weight(),
        ),
    ]
    runnable = arguments.run and not failures and len(facts.plans) == 1
    if runnable:
        _emit(out, [*head, *reading_lines(facts.plans[0])])
        facts = await _execute(out, runtime, facts, listings, history)
        body = bootstrap_result_lines(facts)
    else:
        body = [*head, *bootstrap_result_lines(facts)]
    report = bootstrap_report(facts)
    notice = limit_notice_lines(
        [*facts.listing_failures, *_run_failures(facts)],
        pool=runtime.hub.health().rest_pool,
        skipped=False,
        created_utc_ns=facts.created_utc_ns,
        reads=reader.failed,
    )
    _emit(out, [*body, *verdict_lines(report, notice)])
    return exit_code_for(report)


def _emit(out: LineSink, lines: Sequence[str]) -> None:
    for line in finish(lines):
        out.line(line)


def _run_failures(facts: BootstrapFacts) -> list[str]:
    """Sentences that begin with the fault of a run that a 429 or a 418 stopped."""
    report = facts.report
    if report is None or report.stop is None:
        return []
    return [report.stop.value]
