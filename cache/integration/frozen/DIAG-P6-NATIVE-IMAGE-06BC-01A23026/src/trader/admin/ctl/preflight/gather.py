"""Reads the facts of a preflight run from an ``ExchangeAdapter`` (reads only, one pass).

Owner document: research/binance.md BX-DC-13 and BX-DC-14 (what to read), BX-RL-03 and BX-RL-04
    (weights; a 418 or a ban stops everything), BX-TIME-01 (no signed read without a usable
    clock offset), EXECUTION.md 10 and EX-43 (outcome classes).
Filled in: Phase 2 (AR-P-02).

Order and weight of one status run (research/binance.md 4.2): the clock round (8 x time, weight 1
each), accountConfig 5, balance 5, account 5, positionRisk 5, openOrders and openAlgoOrders 40
each without a symbol, symbolConfig 5, apiTradingStatus 10 (without a symbol), apiRestrictions 1
(spot host), then the public cross-check of the listing: time 1, exchangeInfo 1, bookTicker 5
(about 7), and last the COIN-M side on its own host: openOrders 40 and positionRisk 5 (45, charged
to the same pool, which USD-M and COIN-M share): about 177 of the 2400 per minute IP budget
(BX-RL-01), once. The COIN-M read is last on purpose: a key the COIN-M host refuses (BX-PROBE-23)
halts the reads that follow it, and none follows. Nothing is polled and
nothing is retried here: a failed read is recorded and the run goes on, except where going on
would only repeat the same refusal:

* after an AUTH_OR_CLOCK, RATE_LIMITED or HTTP 418 outcome the remaining reads are NOT attempted
  (repeating a refused signature, or hammering a limiter, does harm and shows nothing new);
* after ``MAX_CONSECUTIVE_FAILURES`` transport-level failures in a row the exchange is treated as
  unreachable and the rest is skipped;
* without a usable clock offset no signed read is attempted (the adapter would refuse to sign).

The adapter is used through the ``ExchangeAdapter`` Protocol only; this module cannot call anything
that writes because the Protocol has no such method. Callers still hand it a
``ReadOnlyAdapterView``.
"""

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Final

from trader.adapters.base.interface import (
    CoinMSource,
    DiagnosticsSource,
    ExchangeAdapter,
    ReadDiagnostics,
)
from trader.admin.ctl.preflight.facts import (
    REFUSAL_HINTS,
    ExchangeFacts,
    PublicFacts,
    ReadFailure,
    StatusOptions,
    describe_outcome,
)
from trader_domain.exchange_models import (
    BookTickers,
    CoinMHoldings,
    ExchangeInfo,
    Position,
    WorkingOrders,
)
from trader_domain.outcomes import ExchangeReadError, OutcomeClass

MAX_CONSECUTIVE_FAILURES: Final = 2
"""Transport-level failures (RETRYABLE_FAILURE, INDETERMINATE) in a row after which the exchange
counts as unreachable for this run. Engineering bound, no document id."""

HALTING_CLASSES: Final = frozenset({OutcomeClass.AUTH_OR_CLOCK, OutcomeClass.RATE_LIMITED})
"""Outcome classes after which no further request is sent in this run (see the module docstring)."""

TRANSPORT_LEVEL_CLASSES: Final = frozenset(
    {OutcomeClass.RETRYABLE_FAILURE, OutcomeClass.INDETERMINATE}
)

OP_CONNECT: Final = "connect"
OP_OFFSET: Final = "server_time_offset"
OP_SERVER_TIME: Final = "server_time"
OP_EXCHANGE_INFO: Final = "exchange_info"
OP_BOOK_TICKERS: Final = "book_tickers"
OP_ACCOUNT_CONFIG: Final = "account_config"
OP_BALANCES: Final = "balances"
OP_ACCOUNT: Final = "account_snapshot"
OP_POSITIONS: Final = "positions"
OP_WORKING_ORDERS: Final = "open_orders"
OP_SYMBOL_CONFIG: Final = "symbol_config"
OP_TRADING_STATUS: Final = "api_trading_status"
OP_PERMISSIONS: Final = "api_permissions"
OP_COIN_M: Final = "coin_m_holdings"
OP_DIAGNOSTICS: Final = "diagnostics"


class _Collector:
    """Runs reads one after the other and remembers why a read has no answer."""

    def __init__(self) -> None:
        self.failures: dict[str, ReadFailure] = {}
        self._halt_reason: str | None = None
        self._consecutive_transport_failures = 0

    def halt(self, reason: str) -> None:
        """Stop attempting further reads (the first reason given stays)."""
        if self._halt_reason is None:
            self._halt_reason = reason

    def skip(self, operation: str, reason: str) -> None:
        """Record that ``operation`` was not attempted, and why."""
        self.failures[operation] = ReadFailure(
            operation=operation, attempted=False, summary=f"not attempted: {reason}"
        )

    async def read[T](self, operation: str, call: Callable[[], Awaitable[T]]) -> T | None:
        """Await ``call()``; return its value, or None after recording the failure."""
        if self._halt_reason is not None:
            self.skip(operation, self._halt_reason)
            return None
        try:
            value = await call()
        except ExchangeReadError as error:
            self._record_exchange_failure(operation, error)
            return None
        except Exception as error:  # noqa: BLE001
            # A read that raises anything else (a parse error that escaped the adapter, a deadline)
            # has no trustworthy answer. Only the type name is kept: the text could carry a body.
            self.failures[operation] = ReadFailure(
                operation=operation,
                attempted=True,
                summary=f"unexpected {type(error).__name__}; no detail is shown",
            )
            return None
        self._consecutive_transport_failures = 0
        return value

    def _record_exchange_failure(self, operation: str, error: ExchangeReadError) -> None:
        outcome = error.outcome
        self.failures[operation] = ReadFailure(
            operation=operation,
            attempted=True,
            summary=describe_outcome(outcome),
            outcome=outcome,
        )
        if (
            outcome.stop_all_requests
            or outcome.outcome_class in HALTING_CLASSES
            or outcome.exchange_code in REFUSAL_HINTS
        ):
            self.halt(f"stopped after {operation}: {describe_outcome(outcome)}")
        elif outcome.outcome_class in TRANSPORT_LEVEL_CLASSES:
            self._consecutive_transport_failures += 1
            if self._consecutive_transport_failures >= MAX_CONSECUTIVE_FAILURES:
                self.halt(f"the exchange looks unreachable (stopped after {operation})")
        else:
            self._consecutive_transport_failures = 0


def symbols_in_use(
    positions: tuple[Position, ...] | None, working: WorkingOrders | None
) -> tuple[str, ...]:
    """Symbols that have an open position or a working order (either store), sorted."""
    names: set[str] = set()
    if positions is not None:
        names.update(position.symbol for position in positions if position.is_open)
    if working is not None:
        names.update(order.symbol for order in working.normal)
        names.update(order.symbol for order in working.algo)
    return tuple(sorted(names))


def margin_scope(
    options: StatusOptions, positions: tuple[Position, ...] | None, working: WorkingOrders | None
) -> tuple[str, ...]:
    """The symbols whose margin type the run reads: the named ones, else those in use."""
    if options.symbols:
        return tuple(sorted(options.symbols))
    return symbols_in_use(positions, working)


async def _connect(collector: _Collector, adapter: ExchangeAdapter) -> None:
    """Open the adapter. If that fails no read is attempted: every fact is then UNKNOWN."""
    await collector.read(OP_CONNECT, adapter.connect)
    failure = collector.failures.get(OP_CONNECT)
    if failure is not None:
        collector.halt(f"the adapter could not connect ({failure.summary})")


def _diagnostics_of(collector: _Collector, adapter: ExchangeAdapter) -> ReadDiagnostics:
    """What the reads noticed (review finding F5), asked of the adapter after the last read.

    An adapter that keeps no such record has nothing to show. The call makes no request; if it
    raises anyway, only the type name is kept and the report says the notes could not be read.
    """
    if not isinstance(adapter, DiagnosticsSource):
        return ReadDiagnostics()
    try:
        return adapter.diagnostics()
    except Exception as error:  # noqa: BLE001
        collector.failures[OP_DIAGNOSTICS] = ReadFailure(
            operation=OP_DIAGNOSTICS,
            attempted=True,
            summary=f"unexpected {type(error).__name__}; no detail is shown",
        )
        return ReadDiagnostics()


@dataclass(frozen=True, slots=True)
class _ListingReads:
    """The three public reads of the listing cross-check, in the order they are made."""

    server_time_ms: int | None
    exchange_info: ExchangeInfo | None
    book_tickers: BookTickers | None


async def _read_listing(collector: _Collector, adapter: ExchangeAdapter) -> _ListingReads:
    """The exchange time, the listing and the live book (public, weight 1 + 1 + 5).

    The time comes first and the book last, so that the exchange date used to tell an expired
    delivery contract from an unknown symbol is the one the book was read on.
    """
    return _ListingReads(
        server_time_ms=await collector.read(OP_SERVER_TIME, adapter.server_time_ms),
        exchange_info=await collector.read(OP_EXCHANGE_INFO, adapter.exchange_info),
        book_tickers=await collector.read(OP_BOOK_TICKERS, adapter.book_tickers),
    )


async def _read_coin_m(collector: _Collector, adapter: ExchangeAdapter) -> CoinMHoldings | None:
    """The COIN-M positions and working orders (signed, weight 45), or None with the reason.

    An adapter without the optional ``CoinMSource`` has no such read: that is recorded as "not
    attempted", so the check says UNKNOWN and why, never "flat".
    """
    if not isinstance(adapter, CoinMSource):
        collector.skip(OP_COIN_M, "this adapter has no COIN-M read")
        return None
    return await collector.read(OP_COIN_M, adapter.coin_m_holdings)


async def gather_exchange_facts(adapter: ExchangeAdapter, options: StatusOptions) -> ExchangeFacts:
    """Read the clock and every fact the status checks need. Never raises for a failed read."""
    collector = _Collector()
    await _connect(collector, adapter)
    offset = await collector.read(OP_OFFSET, adapter.server_time_offset)
    if offset is None:
        collector.halt("the clock offset could not be measured")
    elif not offset.usable_for_signing:
        collector.halt("no usable clock offset: signing is refused (fail closed)")
    account_config = await collector.read(OP_ACCOUNT_CONFIG, adapter.account_config)
    balances = await collector.read(OP_BALANCES, adapter.balances)
    account = await collector.read(OP_ACCOUNT, adapter.account_snapshot)
    positions = await collector.read(OP_POSITIONS, adapter.positions)
    working = await collector.read(OP_WORKING_ORDERS, adapter.open_orders)
    scope = margin_scope(options, positions, working)
    symbol_configs = None
    if scope:
        symbol_configs = await collector.read(OP_SYMBOL_CONFIG, adapter.symbol_config)
    else:
        collector.skip(OP_SYMBOL_CONFIG, "no symbol in scope")
    trading_status = await collector.read(OP_TRADING_STATUS, adapter.api_trading_status)
    restrictions = await collector.read(OP_PERMISSIONS, adapter.api_permissions)
    listing = await _read_listing(collector, adapter)
    coin_m = await _read_coin_m(collector, adapter)  # last: a refusal here halts nothing else
    diagnostics = _diagnostics_of(collector, adapter)  # after the last read, before the failures
    return ExchangeFacts(
        offset=offset,
        account=account,
        balances=balances,
        positions=positions,
        working_orders=working,
        account_config=account_config,
        symbol_configs=symbol_configs,
        restrictions=restrictions,
        margin_scope=scope,
        trading_status=trading_status,
        coin_m=coin_m,
        server_time_ms=listing.server_time_ms,
        exchange_info=listing.exchange_info,
        book_tickers=listing.book_tickers,
        failures=collector.failures,
        diagnostics=diagnostics,
    )


async def gather_public_facts(adapter: ExchangeAdapter) -> PublicFacts:
    """Read server time, the clock offset, exchange info and the live book (public, no key)."""
    collector = _Collector()
    await _connect(collector, adapter)
    server_time = await collector.read(OP_SERVER_TIME, adapter.server_time_ms)
    offset = await collector.read(OP_OFFSET, adapter.server_time_offset)
    info = await collector.read(OP_EXCHANGE_INFO, adapter.exchange_info)
    book = await collector.read(OP_BOOK_TICKERS, adapter.book_tickers)
    diagnostics = _diagnostics_of(collector, adapter)  # after the last read, before the failures
    return PublicFacts(
        server_time_ms=server_time,
        offset=offset,
        exchange_info=info,
        book_tickers=book,
        failures=collector.failures,
        diagnostics=diagnostics,
    )
