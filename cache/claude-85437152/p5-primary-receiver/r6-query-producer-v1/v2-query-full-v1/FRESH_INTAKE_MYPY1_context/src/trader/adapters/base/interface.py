"""The ``ExchangeAdapter`` read-side Protocol (the data face of the adapter interface).

Owner document: EXECUTION.md 10 (groups Session and Rules and reads; "Writes" and "Events" are
other phases), ARCHITECTURE.md AR-D-01, AR-D-06, AR-R-01; research/binance.md for the semantics.
Filled in: Phase 2 (AR-P-02), read side only.

This Protocol is the DATA face. It has no method that places, cancels, modifies or configures
anything, and no stream or listen key: those arrive with Phase 5 (AR-P-05) as a SEPARATE Protocol
for the trade face, so that a holder typed ``ExchangeAdapter`` provably cannot write (see
``readonly.py``). The live lock (AR-D-04, RD-Q-03) stays shut: nothing here can send an order.

Every method is a coroutine: the adapter lives in the asyncio loop of ``core`` (AR-E-01) and the
stdlib transport runs on a worker thread behind it (AR-D-06). Every method either returns data
that is complete and trustworthy or raises ``ExchangeReadError`` (``trader_domain.outcomes``): a
failed read is never an empty result (BX-DC-06: a failed store read is UNKNOWN, never "no orders").
``open_orders`` reads BOTH order stores and returns both or raises.

Engines never import this package (AR-R-01): they take an adapter by injection.

Beside the Protocol sit two OPTIONAL ones. ``DiagnosticsSource``: what an adapter noticed about its
own reads without being asked for it (an enumeration value it did not know, a symbol it had to
skip, how old the listing was). It makes no request. It is separate from ``ExchangeAdapter`` so
that a fake or another venue need not implement it, and a reader asks
``isinstance(adapter, DiagnosticsSource)`` (review finding F5: these facts were collected inside
``BinanceAdapter`` where nothing read them). ``CoinMSource``: the COIN-M side of the account
(positions and working orders), which research/binance.md BX-DC-13 wants flat because USD-M and
COIN-M share the position mode (BX-ACC-01). COIN-M is a Binance product, not a notion every venue
has, so it is not in the venue-neutral ``ExchangeAdapter``; a reader asks
``isinstance(adapter, CoinMSource)`` and treats an adapter without it as "not read" (UNKNOWN).
"""

from dataclasses import dataclass
from typing import Final, Protocol, runtime_checkable

from trader.adapters.base.capabilities import AdapterCapabilities
from trader_domain.clock import OffsetEstimate
from trader_domain.exchange_models import (
    AccountConfig,
    AccountSnapshot,
    ApiRestrictions,
    ApiTradingStatus,
    Balance,
    BookTickers,
    CoinMHoldings,
    ExchangeInfo,
    Position,
    SymbolConfig,
    WorkingOrders,
)

READ_METHODS: Final = (
    "connect",
    "close",
    "server_time_ms",
    "server_time_offset",
    "exchange_info",
    "book_tickers",
    "account_snapshot",
    "balances",
    "positions",
    "open_orders",
    "account_config",
    "symbol_config",
    "api_permissions",
    "api_trading_status",
)
"""The coroutine methods of ``ExchangeAdapter``. A test pins the Protocol to this tuple."""
COIN_M_METHODS: Final = ("coin_m_holdings",)
"""The coroutine method of the optional ``CoinMSource`` (kept apart from ``READ_METHODS``)."""


@dataclass(frozen=True, slots=True)
class UnknownValue:
    """An enumeration value the adapter did not know, kept as UNKNOWN in the model (BX-DC-18).

    ``value`` is exchange text (untrusted), already cut short and reduced to printable characters
    by the adapter; show it through a console-safe renderer.
    """

    operation: str
    field: str
    value: str


@dataclass(frozen=True, slots=True)
class ReadDiagnostics:
    """What the latest reads of an adapter noticed. An empty value means "nothing noticed".

    * ``info_lag_ms``: the exchange time now minus the ``serverTime`` inside the last listing
      (``exchangeInfo``), in milliseconds. An OBSERVATION only: that stamp is a fixed value, hours
      behind while the content is current (docs/evidence/phase-2/public-probes.md, probes 7 and 8,
      and 2026-10-10), so it proves nothing about freshness; the listing is judged against the live
      book instead. None: no listing was read, or no usable clock offset existed to compute it.
    * ``skipped_symbols``: symbols of the last listing that could not be parsed and are not TRADING;
      they are absent from ``ExchangeInfo``, which callers must read as "not tradable".
    * ``skipped_book_rows``: rows of the last ``bookTicker`` read that could not be parsed, as
      ``name (location:reason)``; they are absent from ``BookTickers``. A bounded sample.
    * ``unknown_values``: enumeration values met in the latest read of each operation.
    """

    info_lag_ms: int | None = None
    skipped_symbols: tuple[str, ...] = ()
    unknown_values: tuple[UnknownValue, ...] = ()
    skipped_book_rows: tuple[str, ...] = ()


@runtime_checkable
class ExchangeAdapter(Protocol):
    """Read side of a venue adapter. Implementations: ``BinanceAdapter`` (Phase 2), fakes."""

    @property
    def capabilities(self) -> AdapterCapabilities:
        """What this adapter supports at its venue (read-only in Phase 2)."""
        ...

    async def connect(self) -> None:
        """Open what the adapter needs (no order, no stream). Idempotent."""
        ...

    async def close(self) -> None:
        """Release what ``connect`` opened. Idempotent."""
        ...

    async def server_time_ms(self) -> int:
        """Exchange time in milliseconds (``GET /fapi/v1/time``, weight 1, BX-TIME-03).

        This is the single raw reading the clock-offset estimator probes
        (``trader_domain.clock.AsyncTimeSource``); the adapter does not correct it.
        """
        ...

    async def server_time_offset(self) -> OffsetEstimate:
        """Measure a round against the exchange clock and return the estimate (BX-DC-10)."""
        ...

    async def exchange_info(self) -> ExchangeInfo:
        """Instruments, filters and rate limits (``GET /fapi/v1/exchangeInfo``, weight 1)."""
        ...

    async def book_tickers(self) -> BookTickers:
        """Best bid and ask of every symbol (``GET /fapi/v1/ticker/bookTicker``, weight 5, public).

        Live data, read without a key: the listing is cross-checked against it. A row that cannot
        be parsed is left out and noted in ``ReadDiagnostics``; an answer with no usable row raises.
        """
        ...

    async def account_snapshot(self) -> AccountSnapshot:
        """Account totals and assets (``GET /fapi/v3/account``, weight 5, BX-ACC-07)."""
        ...

    async def balances(self) -> tuple[Balance, ...]:
        """Per-asset balances (``GET /fapi/v3/balance``, weight 5, BX-ACC-07)."""
        ...

    async def positions(self) -> tuple[Position, ...]:
        """Positions of symbols that have one or an open order (``positionRisk`` v3, BX-ACC-06).

        An empty tuple means the exchange reported none; a failed read raises.
        """
        ...

    async def open_orders(self, symbol: str | None = None) -> WorkingOrders:
        """Working orders of BOTH stores, ``openOrders`` and ``openAlgoOrders`` (BX-DC-06).

        ``symbol=None`` reads all symbols (weight 40 per store: not for loops, BX-RL-04). If either
        store cannot be read the call raises; it never returns one store alone.
        """
        ...

    async def account_config(self) -> AccountConfig:
        """Account flags and modes (``GET /fapi/v1/accountConfig``, weight 5, BX-ACC-10)."""
        ...

    async def symbol_config(self, symbol: str | None = None) -> tuple[SymbolConfig, ...]:
        """Margin type and leverage per symbol (``GET /fapi/v1/symbolConfig``, BX-ACC-03)."""
        ...

    async def api_permissions(self) -> ApiRestrictions:
        """Restrictions of the API key (``GET /sapi/v1/account/apiRestrictions``, BX-SEC-05).

        Spot host, SIGNED. Whether a futures-only key may call it is REQUIRES_VERIFICATION
        (BX-PROBE-15); a refusal raises and is never read as "no permissions".
        """
        ...

    async def api_trading_status(self, symbol: str | None = None) -> ApiTradingStatus:
        """Trading locks and cooling-offs of the account (``GET /fapi/v1/apiTradingStatus``).

        SIGNED, weight 1 with a symbol and 10 without (BX-ACC-10, BX-DC-13). A refusal or an answer
        of another shape raises; it is never read as "no lock".
        """
        ...


@runtime_checkable
class DiagnosticsSource(Protocol):
    """An adapter that can say what its reads noticed. Optional: ``ExchangeAdapter`` lacks it."""

    def diagnostics(self) -> ReadDiagnostics:
        """What the latest reads noticed (see ``ReadDiagnostics``). Makes no request."""
        ...


@runtime_checkable
class CoinMSource(Protocol):
    """An adapter that can read the COIN-M side of the account. Optional, like the one above."""

    async def coin_m_holdings(self) -> CoinMHoldings:
        """Positions and working orders of the COIN-M side (BX-ACC-01, BX-DC-13).

        SIGNED, on the COIN-M host, charged to the weight pool that USD-M shares. A refusal, a
        failure or an answer of another shape raises ``ExchangeReadError``: it is never read as
        "flat" (BX-DC-06).
        """
        ...
