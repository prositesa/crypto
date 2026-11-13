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

# Static compatibility exports; one implementation lives under trader.admin.ctl.

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Final

from trader.adapters.base.interface import (
    CoinMSource,
    DiagnosticsSource,
    ExchangeAdapter,
    ReadDiagnostics,
)
from trader.admin.ctl.preflight.gather import (
    HALTING_CLASSES,
    MAX_CONSECUTIVE_FAILURES,
    OP_ACCOUNT,
    OP_ACCOUNT_CONFIG,
    OP_BALANCES,
    OP_BOOK_TICKERS,
    OP_COIN_M,
    OP_CONNECT,
    OP_DIAGNOSTICS,
    OP_EXCHANGE_INFO,
    OP_OFFSET,
    OP_PERMISSIONS,
    OP_POSITIONS,
    OP_SERVER_TIME,
    OP_SYMBOL_CONFIG,
    OP_TRADING_STATUS,
    OP_WORKING_ORDERS,
    TRANSPORT_LEVEL_CLASSES,
    gather_exchange_facts,
    gather_public_facts,
    margin_scope,
    symbols_in_use,
)
from trader.admin.ctl.preflight.gather import (
    _Collector as __Collector,
)
from trader.admin.ctl.preflight.gather import (
    _connect as __connect,
)
from trader.admin.ctl.preflight.gather import (
    _diagnostics_of as __diagnostics_of,
)
from trader.admin.ctl.preflight.gather import (
    _ListingReads as __ListingReads,
)
from trader.admin.ctl.preflight.gather import (
    _read_coin_m as __read_coin_m,
)
from trader.admin.ctl.preflight.gather import (
    _read_listing as __read_listing,
)
from trader.sys.preflight.facts import (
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

_Collector = __Collector

_connect = __connect

_diagnostics_of = __diagnostics_of

_ListingReads = __ListingReads

_read_listing = __read_listing

_read_coin_m = __read_coin_m

__all__ = [
    "HALTING_CLASSES",
    "MAX_CONSECUTIVE_FAILURES",
    "OP_ACCOUNT",
    "OP_ACCOUNT_CONFIG",
    "OP_BALANCES",
    "OP_BOOK_TICKERS",
    "OP_COIN_M",
    "OP_CONNECT",
    "OP_DIAGNOSTICS",
    "OP_EXCHANGE_INFO",
    "OP_OFFSET",
    "OP_PERMISSIONS",
    "OP_POSITIONS",
    "OP_SERVER_TIME",
    "OP_SYMBOL_CONFIG",
    "OP_TRADING_STATUS",
    "OP_WORKING_ORDERS",
    "REFUSAL_HINTS",
    "TRANSPORT_LEVEL_CLASSES",
    "Awaitable",
    "BookTickers",
    "Callable",
    "CoinMHoldings",
    "CoinMSource",
    "DiagnosticsSource",
    "ExchangeAdapter",
    "ExchangeFacts",
    "ExchangeInfo",
    "ExchangeReadError",
    "Final",
    "OutcomeClass",
    "Position",
    "PublicFacts",
    "ReadDiagnostics",
    "ReadFailure",
    "StatusOptions",
    "WorkingOrders",
    "dataclass",
    "describe_outcome",
    "gather_exchange_facts",
    "gather_public_facts",
    "margin_scope",
    "symbols_in_use",
]
