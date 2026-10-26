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

# Static compatibility exports; the implementation lives under trader.admin.ctl.

from collections.abc import Awaitable as Awaitable
from collections.abc import Callable as Callable
from dataclasses import dataclass as dataclass
from typing import Final as Final

from trader.adapters.base.interface import CoinMSource as CoinMSource
from trader.adapters.base.interface import DiagnosticsSource as DiagnosticsSource
from trader.adapters.base.interface import ExchangeAdapter as ExchangeAdapter
from trader.adapters.base.interface import ReadDiagnostics as ReadDiagnostics
from trader.admin.ctl.preflight.gather import (
    HALTING_CLASSES as HALTING_CLASSES,
)
from trader.admin.ctl.preflight.gather import (
    MAX_CONSECUTIVE_FAILURES as MAX_CONSECUTIVE_FAILURES,
)
from trader.admin.ctl.preflight.gather import (
    OP_ACCOUNT as OP_ACCOUNT,
)
from trader.admin.ctl.preflight.gather import (
    OP_ACCOUNT_CONFIG as OP_ACCOUNT_CONFIG,
)
from trader.admin.ctl.preflight.gather import (
    OP_BALANCES as OP_BALANCES,
)
from trader.admin.ctl.preflight.gather import (
    OP_BOOK_TICKERS as OP_BOOK_TICKERS,
)
from trader.admin.ctl.preflight.gather import (
    OP_COIN_M as OP_COIN_M,
)
from trader.admin.ctl.preflight.gather import (
    OP_CONNECT as OP_CONNECT,
)
from trader.admin.ctl.preflight.gather import (
    OP_DIAGNOSTICS as OP_DIAGNOSTICS,
)
from trader.admin.ctl.preflight.gather import (
    OP_EXCHANGE_INFO as OP_EXCHANGE_INFO,
)
from trader.admin.ctl.preflight.gather import (
    OP_OFFSET as OP_OFFSET,
)
from trader.admin.ctl.preflight.gather import (
    OP_PERMISSIONS as OP_PERMISSIONS,
)
from trader.admin.ctl.preflight.gather import (
    OP_POSITIONS as OP_POSITIONS,
)
from trader.admin.ctl.preflight.gather import (
    OP_SERVER_TIME as OP_SERVER_TIME,
)
from trader.admin.ctl.preflight.gather import (
    OP_SYMBOL_CONFIG as OP_SYMBOL_CONFIG,
)
from trader.admin.ctl.preflight.gather import (
    OP_TRADING_STATUS as OP_TRADING_STATUS,
)
from trader.admin.ctl.preflight.gather import (
    OP_WORKING_ORDERS as OP_WORKING_ORDERS,
)
from trader.admin.ctl.preflight.gather import (
    TRANSPORT_LEVEL_CLASSES as TRANSPORT_LEVEL_CLASSES,
)
from trader.admin.ctl.preflight.gather import (
    _Collector as _Collector,
)
from trader.admin.ctl.preflight.gather import (
    _connect as _connect,
)
from trader.admin.ctl.preflight.gather import (
    _diagnostics_of as _diagnostics_of,
)
from trader.admin.ctl.preflight.gather import (
    _ListingReads as _ListingReads,
)
from trader.admin.ctl.preflight.gather import (
    _read_coin_m as _read_coin_m,
)
from trader.admin.ctl.preflight.gather import (
    _read_listing as _read_listing,
)
from trader.admin.ctl.preflight.gather import (
    gather_exchange_facts as gather_exchange_facts,
)
from trader.admin.ctl.preflight.gather import (
    gather_public_facts as gather_public_facts,
)
from trader.admin.ctl.preflight.gather import (
    margin_scope as margin_scope,
)
from trader.admin.ctl.preflight.gather import (
    symbols_in_use as symbols_in_use,
)
from trader.sys.preflight.facts import REFUSAL_HINTS as REFUSAL_HINTS
from trader.sys.preflight.facts import ExchangeFacts as ExchangeFacts
from trader.sys.preflight.facts import PublicFacts as PublicFacts
from trader.sys.preflight.facts import ReadFailure as ReadFailure
from trader.sys.preflight.facts import StatusOptions as StatusOptions
from trader.sys.preflight.facts import describe_outcome as describe_outcome
from trader_domain.exchange_models import BookTickers as BookTickers
from trader_domain.exchange_models import CoinMHoldings as CoinMHoldings
from trader_domain.exchange_models import ExchangeInfo as ExchangeInfo
from trader_domain.exchange_models import Position as Position
from trader_domain.exchange_models import WorkingOrders as WorkingOrders
from trader_domain.outcomes import ExchangeReadError as ExchangeReadError
from trader_domain.outcomes import OutcomeClass as OutcomeClass
