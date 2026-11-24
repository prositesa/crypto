"""Runs the market check: start the hub, watch, observe, read, judge.

"What does ``market check`` do, in order, and who stops what it started?" ``collect_market_facts``
takes a runtime (the hub and the REST port the composition root built, the clock, the waiter and
the quality policy), starts the hub when nobody has (and stops it afterwards only then: a hub
owned by an application supervisor is never stopped here), takes over the watch set when the plan
names symbols or families, waits for the hub to be ready, takes a snapshot of the link counters,
reads for itself the all-symbol ``bookTicker`` of both hosts and the exchange time (the cross-check
of the listing), lets the observation window run, and assembles the ``MarketFacts``.
``run_market_check`` judges them (``evaluate_market_check``). The exit code of the report is the
business of the caller (``exit_code_for`` in the ctl, which this package must not import).
``observe_hub`` is the same start-up as an asynchronous context manager (start, watch set, wait
until ready, stop when it started the hub) for the commands that run the window themselves
(``market watch`` prints every few seconds, ``market book`` and ``market candles`` read more than
the check does); ``read_cross_check`` makes the three reads of the check and
``Observation.facts`` turns the hub's state into the facts at any moment of the window.

Owner document: MARKET_INTELLIGENCE.md section 3 (the hub and its view) and section 11; the user's
    amendment of 2026-10-10 (the hub is a long-lived component owned by a supervisor, the market
    commands are diagnostic clients: A1, A2); research/binance.md BX-RL-03 (stop on 429 and 418);
    the Phase 3 design of 2026-10-10 (task T15, rule G7: public GET only, at most 60 requests a
    minute).
Filled in: Phase 3 (AR-P-03), READ SIDE ONLY.

What the check itself asks the exchange (public GET, no key): ``GET /fapi/v1/time`` once and the
all-symbol ``bookTicker`` of both hosts once each (weight 1 + 5 + 5); the rest is the hub's own
traffic. A 429 or a 418 on any of them stops every further read of the check and is reported as the
failure of that read (the checks then say UNKNOWN, never PASS). The check sends nothing signed,
opens no private stream, and never touches the Vault.
"""

import math
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass
from types import MappingProxyType
from typing import Any, Final, Protocol

from trader.admin.ctl.marketcheck.common import ascii_text, clip
from trader.admin.ctl.marketcheck.facts import MarketFacts, RestRead, WatchFacts
from trader.admin.ctl.marketcheck.gather import (
    LinkSnapshot,
    all_connection_facts,
    connection_verdicts,
    snapshot_links,
)
from trader.admin.ctl.marketcheck.report import evaluate_market_check
from trader.admin.ctl.preflight.model import PreflightReport
from trader.marketdata.session import MarketHub
from trader.marketdata.universe import ReferenceRole
from trader_domain.clock import NS_PER_S, Clock
from trader_domain.contract_family import ContractFamily, ContractVenue
from trader_domain.market_models import BookTopBatch
from trader_domain.market_ports import MarketRest, MarketRestError, MarketRestFault, Waiter
from trader_domain.market_quality import QualityPolicy

MAX_WINDOW_S: Final = 3600
"""Engineering bound, no document id: the longest observation window (one hour)."""
READY_WAIT_S: Final = 30
"""Engineering bound, no document id: how long the start-up wait for the first listings, the
heartbeat and the first proofs lasts before the window starts anyway (what is missing is then a
check)."""
LISTING_POLL_NS: Final = 100_000_000
"""Engineering bound, no document id: how often the wait for the listings looks (100 ms)."""
MAX_FAILURE_CHARS: Final = 200
"""Engineering bound, no document id: characters of the sentence that says why a read failed."""
MAX_REQUESTED_SYMBOLS: Final = 100
"""Engineering bound, no document id: the most symbols a plan may name (``book.max_symbols`` is at
most 100)."""

VENUES: Final = (ContractVenue.USD_M, ContractVenue.COIN_M)
_LIMITING: Final = frozenset({MarketRestFault.THROTTLED, MarketRestFault.BANNED})
_NOT_ATTEMPTED: Final = "not attempted: the exchange limited this IP address (HTTP 429 or 418)"
_OPTIONAL_ROLES: Final = frozenset({ReferenceRole.BTC_USDC_PERPETUAL})
"""BTCUSDC is watched "if listed" (task T16): its absence is not a fault."""
_ROLE_FAMILY: Final = MappingProxyType(
    {
        ReferenceRole.BTC_PERPETUAL: ContractFamily.CRYPTO_PERPETUAL,
        ReferenceRole.ETH_PERPETUAL: ContractFamily.CRYPTO_PERPETUAL,
        ReferenceRole.GOLD_TRADIFI: ContractFamily.TRADIFI_PERPETUAL,
        ReferenceRole.BTC_CURRENT_QUARTER: ContractFamily.QUARTERLY_DELIVERY,
        ReferenceRole.COIN_M_BTC_PERPETUAL: ContractFamily.COIN_M_PERPETUAL,
        ReferenceRole.BTC_USDC_PERPETUAL: ContractFamily.CRYPTO_PERPETUAL,
    }
)
"""The family each reference role belongs to (a role limits the reference set by family)."""


@dataclass(frozen=True, slots=True, kw_only=True)
class CheckPlan:
    """What the person asked the check to look at.

    ``symbols`` are the symbols to watch (empty: the reference set the hub finds by role);
    ``families`` limit the reference set to some families (empty: all four) and are ignored when
    ``symbols`` is given. Nothing else: the window length is an argument of the run.
    """

    symbols: tuple[str, ...] = ()
    families: frozenset[ContractFamily] = frozenset()

    def __post_init__(self) -> None:
        """Refuse a plan that names a symbol twice, an empty symbol or too many symbols."""
        if any(not name for name in self.symbols):
            raise ValueError("a symbol is not empty")
        if len(set(self.symbols)) != len(self.symbols):
            raise ValueError("a symbol is named twice")
        if len(self.symbols) > MAX_REQUESTED_SYMBOLS:
            raise ValueError("too many symbols")


class CheckRuntime(Protocol):
    """What the check needs from the composition root: the hub and its collaborators.

    ``rest`` is the same public REST port the hub reads through (one shared weight pool),
    ``clock`` and ``waiter`` are the ones the hub was built with, ``policy`` is its quality policy.
    """

    @property
    def hub(self) -> MarketHub:
        """The market data hub (started by the check when nobody has started it)."""
        ...

    @property
    def rest(self) -> MarketRest:
        """The public REST port."""
        ...

    @property
    def clock(self) -> Clock:
        """The clock of the run."""
        ...

    @property
    def waiter(self) -> Waiter:
        """The wait of the run (the only way the run waits)."""
        ...

    @property
    def policy(self) -> QualityPolicy:
        """The quality policy of the hub (``data.*``)."""
        ...


def _window_ns(seconds: object) -> int:
    """The observation window in nanoseconds; refuses anything but a finite number in range."""
    if (
        isinstance(seconds, bool)
        or not isinstance(seconds, int | float)
        or not math.isfinite(seconds)
        or not 0 < seconds <= MAX_WINDOW_S
    ):
        raise ValueError(f"seconds must be a number above 0 and at most {MAX_WINDOW_S}")
    return round(float(seconds) * NS_PER_S)


# --- the reads of the check -----------------------------------------------------------------------


def _failure_text(error: MarketRestError) -> str:
    return clip(f"{error.fault.value}: {ascii_text(str(error))}", MAX_FAILURE_CHARS)


class RestReader:
    """Makes the public reads of the check; after a 429 or a 418 it sends nothing more.

    A failed read is a ``RestRead`` with the sentence of the failure, never an exception: the checks
    say UNKNOWN for it. Only ``MarketRestError`` is caught; anything else is a bug and goes up."""

    def __init__(self) -> None:
        """Create a reader that has not been limited."""
        self._limited = False
        self._failed: list[RestRead[Any]] = []

    @property
    def limited(self) -> bool:
        """True after the exchange answered 429 or 418."""
        return self._limited

    @property
    def failed(self) -> tuple[RestRead[Any], ...]:
        """Every read that was sent and failed, in order (their waits feed the 429/418 notice)."""
        return tuple(self._failed)

    async def read[T](self, call: Callable[[], Awaitable[T]]) -> RestRead[T]:
        """Make one read, or report that it was not made."""
        if self._limited:
            return RestRead(failure=_NOT_ATTEMPTED, attempted=False)
        try:
            value = await call()
        except MarketRestError as error:
            self._limited = error.fault in _LIMITING
            read: RestRead[T] = RestRead(
                failure=_failure_text(error),
                retry_after_ns=error.retry_after_ns,
                asked_wait_s=error.asked_wait_s,
            )
            self._failed.append(read)
            return read
        return RestRead(value=value)


# --- the watch set --------------------------------------------------------------------------------


def _family_of(hub: MarketHub, symbol: str) -> ContractFamily | None:
    for venue in VENUES:
        listing = hub.listing(venue)
        record = None if listing is None else listing.get(symbol)
        if record is not None:
            return record.family
    return None


def _roles_text(
    roles: tuple[ReferenceRole, ...], families: frozenset[ContractFamily]
) -> tuple[str, ...]:
    """The roles that matter for the families asked for (all for no filter), optional ones out."""
    return tuple(
        role.value
        for role in roles
        if role not in _OPTIONAL_ROLES and (not families or _ROLE_FAMILY[role] in families)
    )


def apply_watch(hub: MarketHub, plan: CheckPlan) -> WatchFacts:
    """Make the watch set what the plan asks and say what the hub took and refused.

    No symbols and no families: the hub's automatic set (the reference symbols) stands. Families
    only: the reference symbols of those families. Symbols: exactly those. A symbol the hub does
    not know is ``unknown`` (not listed) only when both listings were read; while one was not, it
    is ``unread``: whether it is listed is not known (hardening finding H7-F1).
    """
    reference = hub.reference_symbols()
    missing = _roles_text(reference.missing, plan.families)
    ambiguous = _roles_text(reference.ambiguous, plan.families)
    if not plan.symbols and not plan.families:
        return WatchFacts(
            requested=(),
            watched=hub.watched,
            missing_roles=missing,
            ambiguous_roles=ambiguous,
        )
    if plan.symbols:
        wanted = plan.symbols
    else:
        wanted = tuple(
            symbol for symbol in reference.symbols if _family_of(hub, symbol) in plan.families
        )
    hub.unwatch([symbol for symbol in hub.watched if symbol not in wanted])
    result = hub.watch(wanted)
    every_listing_read = all(hub.listing(venue) is not None for venue in VENUES)
    return WatchFacts(
        requested=plan.symbols,
        watched=hub.watched,
        unknown=result.unknown if every_listing_read else (),
        unread=() if every_listing_read else result.unknown,
        not_trading=result.not_trading,
        over_limit=result.over_limit,
        missing_roles=missing if not plan.symbols else (),
        ambiguous_roles=ambiguous if not plan.symbols else (),
    )


def restore_watch(hub: MarketHub, original: tuple[str, ...]) -> None:
    """Give a hub that somebody else owns back the watch set it had (a no-op when it is the same).

    The hub's own automatic watch set is not restored (``watch`` ends it, by design of the hub):
    an owner that wants it back reads ``reference_symbols`` and watches them.
    """
    current = hub.watched
    hub.unwatch([symbol for symbol in current if symbol not in original])
    hub.watch([symbol for symbol in original if symbol not in current])


async def _wait_for_listings(runtime: CheckRuntime) -> None:
    """Wait until both listings are in, at most ``READY_WAIT_S`` seconds."""
    clock, waiter, hub = runtime.clock, runtime.waiter, runtime.hub
    deadline = clock.monotonic_ns() + READY_WAIT_S * NS_PER_S
    while any(hub.listing(venue) is None for venue in VENUES):
        now = clock.monotonic_ns()
        if now >= deadline:
            return
        await waiter.wait_until(min(deadline, now + LISTING_POLL_NS))


# --- the run --------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, kw_only=True)
class CrossCheckReads:
    """The three public reads the check makes for itself: the exchange time and both books.

    They feed the cross-check of the listing (an expired delivery contract is told from an unknown
    symbol by the exchange time). A read that was not made or failed is a ``RestRead`` with its
    sentence, so the checks that need it say UNKNOWN.
    """

    server_time: RestRead[int]
    usdm_book: RestRead[BookTopBatch]
    coinm_book: RestRead[BookTopBatch]


def unread_cross_check(sentence: str) -> CrossCheckReads:
    """Reads that were not made (a command that judges no listing), each with ``sentence``.

    They count as attempted: ``attempted=False`` of a ``RestRead`` means "not sent because the
    exchange had limited this IP address", which is not what happened.
    """
    return CrossCheckReads(
        server_time=RestRead(failure=sentence),
        usdm_book=RestRead(failure=sentence),
        coinm_book=RestRead(failure=sentence),
    )


async def read_cross_check(runtime: CheckRuntime) -> CrossCheckReads:
    """Make the three reads of the check (weight 1 + 5 + 5); after a 429 or a 418 send no more."""
    reader = RestReader()
    rest = runtime.rest
    server_time = await reader.read(rest.fetch_server_time)
    usdm_book = await reader.read(lambda: rest.fetch_book_tickers(ContractVenue.USD_M))
    coinm_book = await reader.read(lambda: rest.fetch_book_tickers(ContractVenue.COIN_M))
    return CrossCheckReads(server_time=server_time, usdm_book=usdm_book, coinm_book=coinm_book)


@dataclass(frozen=True, slots=True, kw_only=True)
class Observation:
    """A hub under observation: it runs, the watch set is applied and the window has begun.

    ``before`` is the copy of the link counters taken at the start of the window and
    ``started_mono_ns`` the moment it began; ``facts`` turns the hub's state NOW into the facts of
    the check (what arrived since ``before`` is the window).
    """

    runtime: CheckRuntime
    watch: WatchFacts
    before: Mapping[str, LinkSnapshot]
    started_mono_ns: int

    def facts(self, reads: CrossCheckReads) -> MarketFacts:
        """The facts of the window so far, with the reads the check made for itself."""
        return assemble_facts(
            self.runtime,
            watch=self.watch,
            before=self.before,
            started_mono_ns=self.started_mono_ns,
            server_time=reads.server_time,
            books=(reads.usdm_book, reads.coinm_book),
        )


class HubObservation:
    """``async with observe_hub(runtime, plan) as observation``: a hub under observation.

    Entering starts the hub when nobody has, takes over the watch set, waits until the hub is ready
    and returns the ``Observation``; the window begins at that moment. Leaving stops the hub if it
    was started here (a hub owned by an application supervisor is never stopped; its watch set is
    given back), also when the block ends with an exception or a cancellation, and when entering
    itself fails or is cancelled.
    """

    def __init__(self, runtime: CheckRuntime, plan: CheckPlan) -> None:
        """Prepare the observation of ``runtime``'s hub; nothing is started yet."""
        self._runtime = runtime
        self._plan = plan
        self._started_here = False
        self._original: tuple[str, ...] = ()

    async def __aenter__(self) -> Observation:
        """Start the hub, apply the watch set, wait until it is ready; return the observation."""
        runtime, plan = self._runtime, self._plan
        hub = runtime.hub
        self._started_here = not hub.running
        self._original = hub.watched
        try:
            await hub.start()
            if plan.symbols or plan.families:
                hub.watch(())  # the owner takes over the watch set before the reference set
            await _wait_for_listings(runtime)
            watch = apply_watch(hub, plan)
            await hub.wait_until_ready(READY_WAIT_S)
            before = snapshot_links(hub.diagnostics())
            return Observation(
                runtime=runtime,
                watch=watch,
                before=before,
                started_mono_ns=runtime.clock.monotonic_ns(),
            )
        except BaseException:
            await self._leave()
            raise

    async def __aexit__(self, *exc_info: object) -> None:
        """Stop the hub if it was started here, or give its watch set back."""
        del exc_info
        await self._leave()

    async def _leave(self) -> None:
        hub = self._runtime.hub
        if self._started_here:
            await hub.stop()
        else:
            restore_watch(hub, self._original)


def observe_hub(runtime: CheckRuntime, plan: CheckPlan) -> HubObservation:
    """The observation of ``runtime``'s hub as an asynchronous context manager (see the class)."""
    return HubObservation(runtime, plan)


async def collect_market_facts(
    runtime: CheckRuntime, plan: CheckPlan, seconds: float
) -> MarketFacts:
    """Run the hub for the window and return what it showed (stopped only if started here).

    A hub that was already running keeps running, and its watch set is given back at the end.

    Raises:
        ValueError: ``seconds`` is not a number above 0 and at most ``MAX_WINDOW_S``.
    """
    window_ns = _window_ns(seconds)
    async with observe_hub(runtime, plan) as observation:
        reads = await read_cross_check(runtime)
        await runtime.waiter.wait_until(observation.started_mono_ns + window_ns)
        return observation.facts(reads)


def assemble_facts(
    runtime: CheckRuntime,
    *,
    watch: WatchFacts,
    before: Mapping[str, LinkSnapshot],
    started_mono_ns: int,
    server_time: RestRead[int],
    books: tuple[RestRead[BookTopBatch], RestRead[BookTopBatch]],
) -> MarketFacts:
    """Read the hub's public side now and build the facts (synchronous, no waiting)."""
    hub, clock = runtime.hub, runtime.clock
    now = clock.monotonic_ns()
    diagnostics = hub.diagnostics()
    view = hub.view
    global_verdict = view.global_verdict()
    readiness = hub.readiness()
    return MarketFacts(
        observed_s=max(0, now - started_mono_ns) / NS_PER_S,
        created_utc_ns=clock.now_utc_ns(),
        exchange_ms=server_time.value,
        first_message_deadline_ms=runtime.policy.first_msg_deadline_ms,
        ready=readiness.ready,
        ready_missing=readiness.missing,
        watch=watch,
        clock=diagnostics.clock_estimate,
        usdm_listing=hub.listing(ContractVenue.USD_M),
        coinm_listing=hub.listing(ContractVenue.COIN_M),
        usdm_book=books[0],
        coinm_book=books[1],
        connections=all_connection_facts(
            diagnostics,
            before=before,
            verdicts=connection_verdicts(global_verdict.connections),
            now_mono_ns=now,
        ),
        verdicts=tuple(view.verdict(symbol) for symbol in view.symbols(None)),
        global_verdict=global_verdict,
        health=hub.health(),
        diagnostics=diagnostics,
    )


async def run_market_check(
    runtime: CheckRuntime, plan: CheckPlan, seconds: float
) -> PreflightReport:
    """The whole market check: run the hub for ``seconds``, then judge what it showed.

    The exit code of the report is ``exit_code_for`` of the ctl (0 every check PASS or WARN, 1 a
    check FAILED, 3 nothing failed but a check is UNKNOWN); this package does not import it.
    """
    return evaluate_market_check(await collect_market_facts(runtime, plan, seconds))
