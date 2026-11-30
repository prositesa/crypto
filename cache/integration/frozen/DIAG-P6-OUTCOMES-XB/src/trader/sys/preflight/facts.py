"""What one preflight run read from the exchange, and the options that shape the run.

Owner document: research/binance.md BX-DC-13 (the facts the preflight needs), BX-DC-06 (a failed
    read is UNKNOWN, never "nothing there"), EXECUTION.md 10 (the read operations).
Filled in: Phase 2 (AR-P-02).

``ExchangeFacts`` keeps every answer or, when a read failed, the reason it failed. An absent
answer is ``None`` and always has an entry in ``failures``; a checker that finds ``None`` without
a failure entry has a bug, and reports UNKNOWN. Nothing here holds a response body, a header, a
key or an account identifier.
"""

# Static compatibility exports; one implementation lives under trader.admin.ctl.

from collections.abc import Mapping
from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Final, Protocol, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from trader.adapters.base.interface import ReadDiagnostics
from trader.admin.ctl.preflight.facts import (
    HTTP_FORBIDDEN,
    HTTP_UNAUTHORIZED,
    KEY_REFUSAL_STATUSES,
    MAX_SYMBOLS_IN_SCOPE,
    REFUSAL_HINTS,
    ExchangeFacts,
    ListingSource,
    PublicFacts,
    ReadFailure,
    StatusOptions,
    describe_outcome,
)
from trader.admin.ctl.preflight.facts import (
    _frozen as __frozen,
)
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
    Symbol,
    SymbolConfig,
    WorkingOrders,
)
from trader_domain.outcomes import (
    HTTP_TEAPOT_BAN,
    HTTP_TOO_MANY_REQUESTS,
    ClassifiedOutcome,
    OutcomeClass,
)

_frozen = __frozen

__all__ = [
    "HTTP_FORBIDDEN",
    "HTTP_TEAPOT_BAN",
    "HTTP_TOO_MANY_REQUESTS",
    "HTTP_UNAUTHORIZED",
    "KEY_REFUSAL_STATUSES",
    "MAX_SYMBOLS_IN_SCOPE",
    "REFUSAL_HINTS",
    "AccountConfig",
    "AccountSnapshot",
    "ApiRestrictions",
    "ApiTradingStatus",
    "Balance",
    "BaseModel",
    "BookTickers",
    "ClassifiedOutcome",
    "CoinMHoldings",
    "ConfigDict",
    "ExchangeFacts",
    "ExchangeInfo",
    "Field",
    "Final",
    "ListingSource",
    "Mapping",
    "MappingProxyType",
    "OffsetEstimate",
    "OutcomeClass",
    "Position",
    "Protocol",
    "PublicFacts",
    "ReadDiagnostics",
    "ReadFailure",
    "Self",
    "StatusOptions",
    "Symbol",
    "SymbolConfig",
    "WorkingOrders",
    "dataclass",
    "describe_outcome",
    "field",
    "model_validator",
]
