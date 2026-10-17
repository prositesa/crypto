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
``exchange.rest_base`` and ``SPOT`` is the host of ``apiRestrictions`` (BX-SEC-05).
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
    )


_WEIGHT_ALL_SYMBOLS_ORDERS: Final = 40
"""BX 4.2: ``openOrders`` and ``openAlgoOrders`` cost 40 without a symbol (not for loops)."""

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

READ_ENDPOINTS: Final = MappingProxyType(
    {
        endpoint.name: endpoint
        for endpoint in (
            SERVER_TIME,
            EXCHANGE_INFO,
            ACCOUNT,
            BALANCE,
            POSITION_RISK,
            WORKING_ORDERS,
            WORKING_ALGO_ORDERS,
            ACCOUNT_CONFIG,
            SYMBOL_CONFIG,
            POSITION_MODE,
            MULTI_ASSETS_MODE,
            COMMISSION_RATE,
            API_RESTRICTIONS,
        )
    }
)
"""Every request this package can make, by name. Read-only by construction."""
