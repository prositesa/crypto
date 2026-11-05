"""The READ endpoints of Binance USD-M Futures that Phase 2 may call, and nothing else.

Owner document: research/binance.md (the paths and weights come from section 4.2, BX-TIME-03,
BX-FLT-01, BX-ACC-01 to BX-ACC-10, BX-ALG-11, BX-SEC-05; the evidence tags are the document's:
V verified, CONN read in Binance's own connector, RV requires verification), EXECUTION.md 10 and
10.1, ARCHITECTURE.md AR-P-02.
Filled in: Phase 2 (AR-P-02), read side.

SCOPE LAW. This table is the complete list of requests this package can make. Every one is an HTTP
GET (the transport has no other method, ``HttpMethod``). There is no path here that places, cancels
or modifies an order, changes leverage, margin type, position mode or asset mode, moves funds, or
opens a user stream: two paths below (``positionSide/dual`` and ``multiAssetsMargin``) are also
written with POST by Binance, and this package never does. A test scans this package for the
write paths and fails if one appears.

The host of every path is configuration (BX-CFG-01: base URLs are never hard-coded): ``FUTURES`` is
``exchange.rest_base``, ``SPOT`` is the host of ``apiRestrictions`` (BX-SEC-05) and ``COIN_M`` is
the host of the two COIN-M reads that make ``BX-DC-13.coinm_flat`` a real check (BX-ACC-01:
position mode is shared with COIN-M). ``COIN_M`` has its own origin but NOT its own weight pool:
since 2026-06-30 USD-M and COIN-M share one IP weight pool and one order pool (binance.md fact 9,
V), so the adapter charges every ``COIN_M`` request to the budget of ``FUTURES``.
"""

from dataclasses import dataclass
from enum import StrEnum
from types import MappingProxyType
from typing import Final

from trader.adapters.binance.budget import Lane


class HostKind(StrEnum):
    """Which configured host serves a path (BX-CFG-01, BX-SEC-05)."""

    FUTURES = "FUTURES"
    SPOT = "SPOT"
    COIN_M = "COIN_M"


class EvidenceTag(StrEnum):
    """The tag binance.md gives the fact behind a row."""

    VERIFIED = "V"
    CONNECTOR = "CONN"
    REQUIRES_VERIFICATION = "RV"


class ResponseCap(StrEnum):
    """Which configured size cap bounds the answer (``BinanceReadSettings``)."""

    TIME = "TIME"
    ORDINARY = "ORDINARY"
    EXCHANGE_INFO = "EXCHANGE_INFO"


@dataclass(frozen=True, slots=True)
class ReadEndpoint:
    """One GET endpoint: its path, host, whether it is signed, its weight and its evidence."""

    name: str
    path: str
    host: HostKind
    signed: bool
    weight_with_symbol: int
    weight_without_symbol: int
    lane: Lane
    cap: ResponseCap
    source: str
    evidence: EvidenceTag
    weight_header_reliable: bool = True
    """False when the answer's ``X-MBX-USED-WEIGHT-1M`` is documented as inaccurate (BX-RL-02): the
    budget then charges its own estimate and does not adopt that header."""

    def weight(self, *, symbol_given: bool) -> int:
        """The IP weight of one call (BX section 4.2: some endpoints cost more without a symbol)."""
        return self.weight_with_symbol if symbol_given else self.weight_without_symbol


SYMBOL_PARAM: Final = "symbol"


def _endpoint(  # noqa: PLR0913 - a table row, every column is a fact
    name: str,
    path: str,
    *,
    host: HostKind = HostKind.FUTURES,
    signed: bool,
    weight: int,
    weight_without_symbol: int | None = None,
    lane: Lane = Lane.RECON,
    cap: ResponseCap = ResponseCap.ORDINARY,
    source: str,
    evidence: EvidenceTag,
    weight_header_reliable: bool = True,
) -> ReadEndpoint:
    return ReadEndpoint(
        name=name,
        path=path,
        host=host,
        signed=signed,
        weight_with_symbol=weight,
        weight_without_symbol=weight if weight_without_symbol is None else weight_without_symbol,
        lane=lane,
        cap=cap,
        source=source,
        evidence=evidence,
        weight_header_reliable=weight_header_reliable,
    )


_WEIGHT_ALL_SYMBOLS_ORDERS: Final = 40
"""BX 4.2: ``openOrders`` and ``openAlgoOrders`` cost 40 without a symbol (not for loops). The
COIN-M ``openOrders`` costs the same (the connector's docstring: 40 "for multiple symbols")."""
_WEIGHT_BOOK_ONE_SYMBOL: Final = 2
_WEIGHT_BOOK_ALL_SYMBOLS: Final = 5
"""BX 4.2: ``bookTicker`` costs 2 with a symbol and 5 without one."""
_WEIGHT_TRADING_STATUS_ALL_SYMBOLS: Final = 10
"""BX 4.2: ``apiTradingStatus`` costs 1 with a symbol and 10 without one."""
_WEIGHT_COIN_M_POSITION_RISK: Final = 5
"""MEASURED 2026-10-10 on the exchange's own used-weight counter (no key, four requests, with no
parameter, ``marginAsset`` and ``pair``): 5 each time. Binance's Python connector still documents 1
for ``GET /dapi/v1/positionRisk``; its page for ``allOrders`` says "After CM migration: 5 flat",
which is what the counter shows."""

SERVER_TIME: Final = _endpoint(
    "server_time",
    "/fapi/v1/time",
    signed=False,
    weight=1,
    cap=ResponseCap.TIME,
    source="BX-TIME-03",
    evidence=EvidenceTag.VERIFIED,
)
EXCHANGE_INFO: Final = _endpoint(
    "exchange_info",
    "/fapi/v1/exchangeInfo",
    signed=False,
    weight=1,
    lane=Lane.DATA,
    cap=ResponseCap.EXCHANGE_INFO,
    source="BX-FLT-01, BX section 4.2",
    evidence=EvidenceTag.VERIFIED,
)
BOOK_TICKER: Final = _endpoint(
    "book_ticker",
    "/fapi/v1/ticker/bookTicker",
    signed=False,
    weight=_WEIGHT_BOOK_ONE_SYMBOL,
    weight_without_symbol=_WEIGHT_BOOK_ALL_SYMBOLS,
    lane=Lane.DATA,
    source=(
        "BX section 4.2, BX-RL-02 (S17); weights, the optional symbol, the array answer and the "
        "inaccurate used-weight header re-read 2026-10-10 in the official OpenAPI schema of the "
        "USD-M futures REST API that the exchange's developer documentation links (operation "
        "symbolOrderBookTicker)"
    ),
    evidence=EvidenceTag.VERIFIED,
    weight_header_reliable=False,
)
ACCOUNT: Final = _endpoint(
    "account",
    "/fapi/v3/account",
    signed=True,
    weight=5,
    source="BX-ACC-07, BX section 4.2",
    evidence=EvidenceTag.VERIFIED,
)
BALANCE: Final = _endpoint(
    "balance",
    "/fapi/v3/balance",
    signed=True,
    weight=5,
    source="BX-ACC-07, BX section 4.2",
    evidence=EvidenceTag.VERIFIED,
)
POSITION_RISK: Final = _endpoint(
    "position_risk",
    "/fapi/v3/positionRisk",
    signed=True,
    weight=5,
    source="BX-ACC-06, BX section 4.2",
    evidence=EvidenceTag.VERIFIED,
)
WORKING_ORDERS: Final = _endpoint(
    "working_orders",
    "/fapi/v1/openOrders",
    signed=True,
    weight=1,
    weight_without_symbol=_WEIGHT_ALL_SYMBOLS_ORDERS,
    source="BX-DC-06, BX section 4.2 (weights: connector, A-02)",
    evidence=EvidenceTag.CONNECTOR,
)
WORKING_ALGO_ORDERS: Final = _endpoint(
    "working_algo_orders",
    "/fapi/v1/openAlgoOrders",
    signed=True,
    weight=1,
    weight_without_symbol=_WEIGHT_ALL_SYMBOLS_ORDERS,
    source="BX-ALG-11, BX section 4.2 (weights: connector, A-02; response shape RV)",
    evidence=EvidenceTag.REQUIRES_VERIFICATION,
)
ACCOUNT_CONFIG: Final = _endpoint(
    "account_config",
    "/fapi/v1/accountConfig",
    signed=True,
    weight=5,
    source="BX-ACC-10, BX section 4.2",
    evidence=EvidenceTag.VERIFIED,
)
SYMBOL_CONFIG: Final = _endpoint(
    "symbol_config",
    "/fapi/v1/symbolConfig",
    signed=True,
    weight=5,
    source="BX-ACC-03, BX section 4.2 (connector, A-02)",
    evidence=EvidenceTag.CONNECTOR,
)
# Path, weights (1 with a symbol, 10 without), the optional ``symbol`` parameter and the response
# shape (an ``indicators`` map from a symbol or ACCOUNT to entries with ``indicator``, ``value``,
# ``triggerValue``, ``plannedRecoverTime``, ``isLocked``, plus ``updateTime``) were re-read on
# 2026-10-10 on the official page "Futures Trading Quantitative Rules Indicators (USER_DATA)":
# https://developers.binance.com/docs/derivatives/usds-margined-futures/account/rest-api/Futures-Trading-Quantitative-Rules-Indicators
# Measured 2026-10-10 with no key: a GET without a symbol and one with ``symbol`` were both
# answered HTTP 401 code -2014, and the used-weight header rose by 10 and by 1. A made-up path
# answers 404, so the path exists. No real answer has been seen (no agent has a key): the page
# documents the shape, not the values of an account that is not restricted.
API_TRADING_STATUS: Final = _endpoint(
    "api_trading_status",
    "/fapi/v1/apiTradingStatus",
    signed=True,
    weight=1,
    weight_without_symbol=_WEIGHT_TRADING_STATUS_ALL_SYMBOLS,
    source=(
        "BX-ACC-10, BX-DC-13, BX section 4.2; weights, the optional symbol and the response "
        "shape re-read 2026-10-10 on the official developer page of the USD-M futures account "
        "REST API, Futures Trading Quantitative Rules Indicators"
    ),
    evidence=EvidenceTag.VERIFIED,
)
POSITION_MODE: Final = _endpoint(
    "position_mode",
    "/fapi/v1/positionSide/dual",
    signed=True,
    weight=30,
    source="BX-ACC-01, BX section 4.2",
    evidence=EvidenceTag.VERIFIED,
)
MULTI_ASSETS_MODE: Final = _endpoint(
    "multi_assets_mode",
    "/fapi/v1/multiAssetsMargin",
    signed=True,
    weight=30,
    source="BX-ACC-02, BX section 4.2",
    evidence=EvidenceTag.VERIFIED,
)
COMMISSION_RATE: Final = _endpoint(
    "commission_rate",
    "/fapi/v1/commissionRate",
    signed=True,
    weight=20,
    source="BX-ACC-11, BX section 4.2 (weight: connector, A-02; response keys NOT DOCUMENTED)",
    evidence=EvidenceTag.REQUIRES_VERIFICATION,
)
API_RESTRICTIONS: Final = _endpoint(
    "api_restrictions",
    "/sapi/v1/account/apiRestrictions",
    host=HostKind.SPOT,
    signed=True,
    weight=1,
    source="BX-SEC-05, EXECUTION 10.1 (rate pool, callable by a futures key: RV, BX-PROBE-15)",
    evidence=EvidenceTag.REQUIRES_VERIFICATION,
)

# The COIN-M side, host COIN_M (path prefix /dapi/). Two signed GETs prove "no COIN-M position and
# no COIN-M working order" (BX-DC-13.coinm_flat); no third call is needed. Read on 2026-10-10. The
# exchange's developer page of the COIN-M trade API carries both sections, but the converter that
# fetched it cuts the page off before them, so their facts come from the docstrings that Binance's
# own Python connector generates from those pages (and, for the response keys, from its models):
# https://developers.binance.com/en/docs/catalog/core-trading-derivatives-trading-coin-m-futures/api/rest-api/trade#position-information
# https://developers.binance.com/en/docs/catalog/core-trading-derivatives-trading-coin-m-futures/api/rest-api/trade#current-all-open-orders
# https://github.com/binance/binance-connector-python/blob/master/clients/derivatives_trading_coin_futures/src/binance_sdk_derivatives_trading_coin_futures/rest_api/api/trade_api.py
# Facts:
#   GET /dapi/v1/positionRisk (USER_DATA): IP weight 1 in the connector, 5 MEASURED (see
#   ``_WEIGHT_COIN_M_POSITION_RISK``); ``marginAsset`` and ``pair`` are optional
#   and "if neither is sent, positions of all symbols with TRADING status will be returned"; a
#   one-way account sees only BOTH rows, a hedge-mode account BOTH, LONG and SHORT rows; the keys
#   include ``symbol``, ``positionAmt`` (a decimal string) and ``positionSide``. A position on a
#   symbol that is not TRADING (a delivery contract in settlement) is therefore outside what this
#   page promises; that limit is stated in the check, not hidden.
#   GET /dapi/v1/openOrders (USER_DATA): IP weight 1 for a single symbol and 40 "for multiple
#   symbols" (MEASURED the same: 40 with no parameter or with ``pair``, 1 with ``symbol``);
#   ``symbol`` and ``pair`` are optional; an array of orders with ``symbol``, ``orderId``
#   and ``positionSide``. The page warns "Careful when accessing this with no symbol" but never
#   says in so many words that an omitted symbol means every symbol (the weight 40 implies it):
#   that is why the row is RV.
#   GET /dapi/v1/account (weight 5, measured) is NOT used: its ``positions`` could replace
#   positionRisk but it lists no orders, so it could not replace openOrders, and it costs the same.
# Measured the same day, keyless: one used-weight counter runs across fapi and dapi (1, 2, 3, 4 on
# four alternating time requests), which is binance.md fact 9 seen on the wire.
# Not measured: the exchange has never been asked with this key (no agent has one). Whether the
# key's Enable Futures permission covers COIN-M is answered by the user's own first read
# (BX-PROBE-23).
COIN_M_POSITION_RISK: Final = _endpoint(
    "coin_m_position_risk",
    "/dapi/v1/positionRisk",
    host=HostKind.COIN_M,
    signed=True,
    weight=_WEIGHT_COIN_M_POSITION_RISK,
    source=(
        "BX-ACC-01, BX-DC-13, binance.md fact 9; path, optional parameters and the TRADING scope "
        "re-read 2026-10-10 in the docstrings of Binance's official Python connector (COIN-M); "
        "weight 5 measured the same day (the connector says 1)"
    ),
    evidence=EvidenceTag.CONNECTOR,
)
COIN_M_OPEN_ORDERS: Final = _endpoint(
    "coin_m_open_orders",
    "/dapi/v1/openOrders",
    host=HostKind.COIN_M,
    signed=True,
    weight=1,
    weight_without_symbol=_WEIGHT_ALL_SYMBOLS_ORDERS,
    source=(
        "BX-ACC-01, BX-DC-13, binance.md fact 9; path and weights (1 with a symbol, 40 for "
        "several) re-read 2026-10-10 in the docstrings of Binance's official Python connector "
        "(COIN-M); that an omitted symbol means every symbol is implied, not stated: RV"
    ),
    evidence=EvidenceTag.REQUIRES_VERIFICATION,
)

READ_ENDPOINTS: Final = MappingProxyType(
    {
        endpoint.name: endpoint
        for endpoint in (
            SERVER_TIME,
            EXCHANGE_INFO,
            BOOK_TICKER,
            ACCOUNT,
            BALANCE,
            POSITION_RISK,
            WORKING_ORDERS,
            WORKING_ALGO_ORDERS,
            ACCOUNT_CONFIG,
            SYMBOL_CONFIG,
            API_TRADING_STATUS,
            POSITION_MODE,
            MULTI_ASSETS_MODE,
            COMMISSION_RATE,
            API_RESTRICTIONS,
            COIN_M_POSITION_RISK,
            COIN_M_OPEN_ORDERS,
        )
    }
)
"""Every request this package can make, by name. Read-only by construction."""
