"""The ``market`` command group: ``universe`` and ``check`` (public data, no key, read only).

Owner document: MARKET_INTELLIGENCE.md section 3 (the hub and its view) and section 11 (what is
    judged), research/binance.md BX-RL-01 to BX-RL-03 (the weight pool, 429 and 418), BX-DC-06 (a
    failed read is UNKNOWN); ARCHITECTURE.md AR-R-01 (the composition root hands the hub in); the
    Phase 3 design of 2026-10-10 (task T16) and the user's amendment of the same day (A2: the
    commands are thin diagnostic clients that compose the same hub, parse arguments and print).
Filled in: Phase 3 (AR-P-03), READ SIDE ONLY. These commands send public GET requests and read
    public WebSocket streams. They hold no key, build no Vault, place no order and change nothing.
    The Linux port (task L5, 2026-10-15) rewrote the instructions for the router container.

WHAT YOU RUN (the USER, inside the router container at RouterOS ``/container/shell``, through the
image's wrapper ``trader-ctl``, Linux port task L9; the product is Linux only since 2026-10-15).
Nothing here needs a key or a console guard, and the market group never builds a vault. On the
development laptop an agent may run the same commands in the Linux runner, which has network and
no secret (``python -I scripts/linux_gate.py run -- python -I -m trader.admin.ctl market ...``;
from Linux port task L6 on, which stops the command line importing the Windows vault), within the
limits the task sets (G7)::

    # The four futures families as the exchange lists them: counts per family and status, the
    # margin assets, the quarterly expiries, the COIN-M list, rows that are not what they seem,
    # and the checks MD.listing.*. Five GET requests (weight 13), no WebSocket. Nothing is printed
    # before the sentence that says so.
    trader-ctl market universe
    trader-ctl market universe --family coinm

    # Run the market data hub for N seconds (default 60), watching the reference symbols (or the
    # symbols you name, or the reference symbols of some families), and judge it: the clock, the
    # four WebSocket links, the state of every symbol, the symbols that are not FRESH, and every
    # check of the market check. The default set of six symbols makes about 106 requests (weight
    # 324) in its first half minute; naming two symbols makes about 46 (weight 132). The command
    # says what it will ask for before it sends the first request.
    trader-ctl market check
    trader-ctl market check --seconds 90 --symbols BTCUSDT
    trader-ctl market check --families coinm --all

    # The same hub, watched for a long time: a block of lines every few seconds, then the verdict of
    # the whole window. Ctrl+C is the normal way to stop it and still gives the verdict.
    trader-ctl market watch --seconds 900 --interval-s 10

    # One symbol's local order book: how it was joined to its REST snapshot (buffered events,
    # dropped events, the joining event and the rule that matched), the touch, the levels, the
    # depth bands, the update id chain and the cross-check against bookTicker.
    trader-ctl market book BTCUSDT --seconds 30 --levels 5
    trader-ctl market book BTCUSD_PERP --host fstream

    # Closed bars by REST (the forming bar is left out and said so, holes are reported); with
    # --verify the 1m stream is followed for a short window and what it built is compared with REST.
    trader-ctl market candles BTCUSDT --tf 1h --verify

    # The plan of the history reads (pages, weight, minutes at the pace); --run executes it into
    # memory and checks one series against REST.
    trader-ctl market bootstrap
    trader-ctl market bootstrap --run --scope watch

Exit codes (``trader.admin.ctl.exit_codes``, unchanged): 0 every check is PASS or WARN; 1 a check
FAILED; 2 usage (nothing was sent and nothing typed is echoed); 3 nothing failed but a check is
UNKNOWN (not verified is never a pass; a down network is UNKNOWN, exactly like ``exchange ping``);
4 the command could not run (a transport cannot be built, bad configuration, the event loop failed,
a second Ctrl+C). The first Ctrl+C of ``market watch`` is not an error: it ends the window and the
verdict of the seconds observed is printed. The weekend caveat is printed with the report when the
exchange day is a Saturday or a Sunday: the rates and the TradFi sessions of such a day are not
those of a weekday.

The commands are written against ``MarketWiring`` only. The hub they run is the hub of the program;
GO LIVE and STOP LIVE never start or stop it, and a command that starts it also stops it.
"""

import asyncio
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from functools import partial
from typing import TYPE_CHECKING, Any, Final

from trader.admin.ctl import market_plan
from trader.admin.ctl.exit_codes import EXIT_NOT_RUN, EXIT_USAGE, exit_code_for
from trader.admin.ctl.market_args import (
    FAMILY_CHOICES,
    HOST_CHOICES,
    SCOPE_CHOICES,
    TIMEFRAME_CHOICES,
    BookArguments,
    BootstrapArguments,
    CandlesArguments,
    CheckArguments,
    MarketUsageError,
    UniverseArguments,
    WatchArguments,
    parse_book_arguments,
    parse_bootstrap_arguments,
    parse_candles_arguments,
    parse_check_arguments,
    parse_universe_arguments,
    parse_watch_arguments,
)
from trader.admin.ctl.market_history import run_bootstrap, run_candles, scope_frames
from trader.admin.ctl.market_observe import run_book, run_watch
from trader.admin.ctl.market_render import check_report_lines, universe_report_lines
from trader.admin.ctl.market_wiring import MarketContext, MarketRuntime, MarketWiring
from trader.admin.ctl.marketcheck import (
    CheckPlan,
    RestRead,
    WatchFacts,
    collect_market_facts,
    evaluate_market_check,
)
from trader.admin.ctl.marketcheck.checks_listing import (
    check_listing_cross,
    check_listing_families,
    check_listing_parse,
)
from trader.admin.ctl.marketcheck.facts import MarketFacts
from trader.admin.ctl.marketcheck.runner import RestReader
from trader.admin.ctl.preflight.model import PreflightReport
from trader.admin.ctl.render import finish
from trader_domain.clock import Clock
from trader_domain.contract_family import ContractVenue

if TYPE_CHECKING:
    from trader_domain.market_models import BookTopBatch, Listing

GROUP: Final = "market"
COMMAND_UNIVERSE: Final = "universe"
COMMAND_CHECK: Final = "check"
COMMAND_WATCH: Final = "watch"
COMMAND_BOOK: Final = "book"
COMMAND_CANDLES: Final = "candles"
COMMAND_BOOTSTRAP: Final = "bootstrap"
SUBJECT_UNIVERSE: Final = "Binance futures universe (public data, no key, read only)"
USAGE_COLUMN: Final = 28
_VENUES: Final = (ContractVenue.USD_M, ContractVenue.COIN_M)


def usage_lines() -> tuple[str, ...]:
    """The ``market`` commands, for a usage message."""
    pad = " " * USAGE_COLUMN
    return (
        f"  {GROUP} {COMMAND_UNIVERSE} [--family {FAMILY_CHOICES}]",
        pad + "the four futures families: counts, margin assets, expiries (public, no key)",
        (f"  {GROUP} {COMMAND_CHECK} [--seconds N] [--symbols S1,S2 | --families F1,F2] [--all]"),
        pad + "run the market data hub read-only for N seconds (default 60) and judge it",
        (
            f"  {GROUP} {COMMAND_WATCH} [--seconds N] [--interval-s S] "
            "[--symbols S1,S2 | --families F1,F2] [--all]"
        ),
        pad + "the same hub for N seconds (default 300), a block every S seconds; Ctrl+C ends it",
        f"  {GROUP} {COMMAND_BOOK} SYMBOL [--seconds N] [--levels K] [--host {HOST_CHOICES}]",
        pad + "how the local order book of one symbol was built, and its touch and depth",
        (
            f"  {GROUP} {COMMAND_CANDLES} SYMBOL [--tf {TIMEFRAME_CHOICES}] "
            "[--limit N] [--verify [--seconds N]]"
        ),
        pad + "closed bars from REST; --verify follows the 1m stream and compares it with REST",
        (f"  {GROUP} {COMMAND_BOOTSTRAP} [--scope {SCOPE_CHOICES}] [--frames F1,F2] [--run]"),
        pad + "the plan of the history reads; --run executes it (memory only), checks one series",
    )


# --- market universe --------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class UniverseRun:
    """What ``market universe`` read: the facts the listing checks judge, and the reads that failed.

    ``failures`` holds one ``(what, sentence)`` pair for every read that did not give an answer
    (the sentence starts with the fault, for example ``UNREACHABLE: ...``, or says that the read was
    not made after the exchange limited this IP address); ``limited`` is True when it did.
    """

    facts: MarketFacts
    failures: tuple[tuple[str, str], ...]
    limited: bool
    reads: tuple[RestRead[Any], ...] = ()
    """The failed reads with their waits (the notice of a 429 or a 418 prints the real wait)."""


async def collect_universe_facts(runtime: MarketRuntime, clock: Clock) -> UniverseRun:
    """Read the two listings, the exchange time and the two books; the hub is NOT started.

    A read that fails (or is not made after a 429 or a 418) is a ``RestRead`` with the sentence of
    the failure, so the checks say UNKNOWN for it. The pictures of the hub (health, diagnostics) are
    those of a hub that never ran; they hold zeros, which the listing checks do not look at.
    """
    reader = RestReader()
    rest = runtime.rest
    listings: dict[ContractVenue, RestRead[Listing]] = {}
    for venue in _VENUES:
        listings[venue] = await reader.read(partial(rest.fetch_listing, venue))
    server_time = await reader.read(rest.fetch_server_time)
    books: dict[ContractVenue, RestRead[BookTopBatch]] = {}
    for venue in _VENUES:
        books[venue] = await reader.read(partial(rest.fetch_book_tickers, venue))
    reads: list[tuple[str, RestRead[Any]]] = [
        *((f"{venue.value} listing", listings[venue]) for venue in _VENUES),
        ("exchange time", server_time),
        *((f"{venue.value} bookTicker", books[venue]) for venue in _VENUES),
    ]
    hub = runtime.hub
    facts = MarketFacts(
        observed_s=0.0,
        created_utc_ns=clock.now_utc_ns(),
        exchange_ms=server_time.value,
        first_message_deadline_ms=runtime.policy.first_msg_deadline_ms,
        ready=False,
        ready_missing=(),
        watch=WatchFacts(requested=(), watched=()),
        clock=None,
        usdm_listing=listings[ContractVenue.USD_M].value,
        coinm_listing=listings[ContractVenue.COIN_M].value,
        usdm_book=books[ContractVenue.USD_M],
        coinm_book=books[ContractVenue.COIN_M],
        connections=(),
        verdicts=(),
        global_verdict=hub.view.global_verdict(),
        health=hub.health(),
        diagnostics=hub.diagnostics(),
    )
    return UniverseRun(
        facts=facts,
        failures=tuple((what, read.failure) for what, read in reads if read.value is None),
        limited=reader.limited,
        reads=reader.failed,
    )


def universe_report(facts: MarketFacts) -> PreflightReport:
    """The report of ``market universe``: the listing checks of the market check, nothing else."""
    return PreflightReport(
        subject=SUBJECT_UNIVERSE,
        created_utc_ns=facts.created_utc_ns,
        checks=(
            check_listing_parse(facts),
            check_listing_families(facts),
            *(check_listing_cross(facts, venue) for venue in _VENUES),
        ),
    )


def _universe(ctx: MarketContext, wiring: MarketWiring, arguments: UniverseArguments) -> int:
    for line in finish(market_plan.universe_plan().lines()):
        ctx.out.line(line)

    async def go() -> int:
        async with wiring.runtime(ctx.clock) as runtime:
            run = await collect_universe_facts(runtime, ctx.clock)
        report = universe_report(run.facts)
        for line in universe_report_lines(
            run.facts,
            report,
            families=arguments.families,
            failures=run.failures,
            limited=run.limited,
            reads=run.reads,
        ):
            ctx.out.line(line)
        return exit_code_for(report)

    return asyncio.run(go())


# --- market check -----------------------------------------------------------------------------


def _check(ctx: MarketContext, wiring: MarketWiring, arguments: CheckArguments) -> int:
    plan = market_plan.check_plan(
        wiring.market_settings(),
        seconds=arguments.seconds,
        symbols=arguments.symbols,
        families=arguments.families,
    )
    # Before the first request: what this run will ask of the exchange.
    for line in finish(plan.lines()):
        ctx.out.line(line)
    watch = CheckPlan(symbols=arguments.symbols, families=arguments.families)

    async def go() -> int:
        async with wiring.runtime(ctx.clock) as runtime:
            facts = await collect_market_facts(runtime, watch, arguments.seconds)
        report = evaluate_market_check(facts)
        for line in check_report_lines(facts, report, show_all=arguments.show_all):
            ctx.out.line(line)
        return exit_code_for(report)

    return asyncio.run(go())


# --- market watch, book, candles, bootstrap ---------------------------------------------------


def _print_plan(ctx: MarketContext, plan: market_plan.RequestPlan) -> None:
    """Say what the command will ask of the exchange, BEFORE the first request is possible."""
    for line in finish(plan.lines()):
        ctx.out.line(line)


def _watch(ctx: MarketContext, wiring: MarketWiring, arguments: WatchArguments) -> int:
    _print_plan(
        ctx,
        market_plan.check_plan(
            wiring.market_settings(),
            seconds=arguments.seconds,
            symbols=arguments.symbols,
            families=arguments.families,
        ),
    )

    async def go() -> int:
        async with wiring.runtime(ctx.clock) as runtime:
            return await run_watch(ctx.out, runtime, arguments)

    return asyncio.run(go())


def _book(ctx: MarketContext, wiring: MarketWiring, arguments: BookArguments) -> int:
    config = wiring.market_settings()
    if arguments.host is not None:
        config = config.with_coinm_host(arguments.host)
    _print_plan(
        ctx, market_plan.book_plan(config, seconds=arguments.seconds, symbol=arguments.symbol)
    )

    async def go() -> int:
        async with wiring.runtime(ctx.clock, coinm_host=arguments.host) as runtime:
            return await run_book(
                ctx.out, runtime, arguments, snapshot_limit=config.settings.book_snapshot_limit
            )

    return asyncio.run(go())


def _candles(ctx: MarketContext, wiring: MarketWiring, arguments: CandlesArguments) -> int:
    _print_plan(
        ctx,
        market_plan.candles_plan(
            wiring.market_settings(),
            symbol=arguments.symbol,
            limit=arguments.limit,
            timeframe=arguments.timeframe,
            verify_seconds=arguments.seconds if arguments.verify else None,
        ),
    )

    async def go() -> int:
        async with wiring.runtime(ctx.clock) as runtime:
            return await run_candles(ctx.out, runtime, arguments)

    return asyncio.run(go())


def _bootstrap(ctx: MarketContext, wiring: MarketWiring, arguments: BootstrapArguments) -> int:
    config = wiring.market_settings()
    for line in finish(market_plan.bootstrap_first_lines(run=arguments.run)):
        ctx.out.line(line)

    async def go() -> int:
        async with wiring.runtime(ctx.clock) as runtime:
            return await run_bootstrap(ctx.out, runtime, arguments, history=config.history)

    return asyncio.run(go())


# --- dispatch ---------------------------------------------------------------------------------


def _not_run(ctx: MarketContext, text: str) -> int:
    for line in finish([f"error: {text}"]):
        ctx.err.line(line)
    return EXIT_NOT_RUN


def _guarded(ctx: MarketContext, action: Callable[[], int]) -> int:
    """Run ``action``; turn every ordinary failure into a message and an exit code."""
    try:
        return action()
    except KeyboardInterrupt:
        return _not_run(ctx, "interrupted; nothing was changed")
    except Exception as error:  # noqa: BLE001
        # The boundary of the command: the text of an unexpected exception could carry a URL or
        # a value, so only its type name is shown.
        return _not_run(ctx, f"unexpected {type(error).__name__}; no detail is shown")


def _bootstrap_checked(arguments: BootstrapArguments) -> BootstrapArguments:
    """Refuse ``--frames`` that leave nothing of the scope that was named."""
    if arguments.scope is not None and not scope_frames(arguments.scope, arguments.frames):
        raise MarketUsageError
    return arguments


def _plan(ctx: MarketContext, wiring: MarketWiring, args: Sequence[str]) -> Callable[[], int]:
    """The action that ``args`` ask for, with its arguments already checked.

    Raises:
        MarketUsageError: no such command, or the arguments do not fit it.
    """
    command, rest = (args[0], args[1:]) if args else ("", ())
    if command == COMMAND_UNIVERSE:
        universe_arguments = parse_universe_arguments(rest)
        return lambda: _universe(ctx, wiring, universe_arguments)
    if command == COMMAND_CHECK:
        check_arguments = parse_check_arguments(rest)
        return lambda: _check(ctx, wiring, check_arguments)
    if command == COMMAND_WATCH:
        watch_arguments = parse_watch_arguments(rest)
        return lambda: _watch(ctx, wiring, watch_arguments)
    if command == COMMAND_BOOK:
        book_arguments = parse_book_arguments(rest)
        return lambda: _book(ctx, wiring, book_arguments)
    if command == COMMAND_CANDLES:
        candles_arguments = parse_candles_arguments(rest)
        return lambda: _candles(ctx, wiring, candles_arguments)
    if command == COMMAND_BOOTSTRAP:
        bootstrap_arguments = _bootstrap_checked(parse_bootstrap_arguments(rest))
        return lambda: _bootstrap(ctx, wiring, bootstrap_arguments)
    raise MarketUsageError


def run_market(ctx: MarketContext, wiring: MarketWiring, args: Sequence[str]) -> int:
    """Run ``market <command> ...`` (``args`` are the words after ``market``).

    Returns the exit code of ``trader.admin.ctl.exit_codes``. A usage error prints the usage to
    stderr and returns 2 without touching the wiring and without echoing what was typed.
    """
    try:
        action = _plan(ctx, wiring, args)
    except MarketUsageError:
        for line in usage_lines():
            ctx.err.line(line)
        return EXIT_USAGE
    return _guarded(ctx, action)
