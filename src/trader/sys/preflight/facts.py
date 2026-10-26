"""What one preflight run read from the exchange, and the options that shape the run.

Owner document: research/binance.md BX-DC-13 (the facts the preflight needs), BX-DC-06 (a failed
    read is UNKNOWN, never "nothing there"), EXECUTION.md 10 (the read operations).
Filled in: Phase 2 (AR-P-02).

``ExchangeFacts`` keeps every answer or, when a read failed, the reason it failed. An absent
answer is ``None`` and always has an entry in ``failures``; a checker that finds ``None`` without
a failure entry has a bug, and reports UNKNOWN. Nothing here holds a response body, a header, a
key or an account identifier.
"""

# Static compatibility exports; the implementation lives under trader.admin.ctl.

from collections.abc import Mapping as Mapping
from dataclasses import dataclass as dataclass
from dataclasses import field as field
from types import MappingProxyType as MappingProxyType
from typing import Final as Final
from typing import Protocol as Protocol
from typing import Self as Self

from pydantic import BaseModel as BaseModel
from pydantic import ConfigDict as ConfigDict
from pydantic import Field as Field
from pydantic import model_validator as model_validator

from trader.adapters.base.interface import ReadDiagnostics as ReadDiagnostics
from trader.admin.ctl.preflight.facts import (
    HTTP_FORBIDDEN as HTTP_FORBIDDEN,
)
from trader.admin.ctl.preflight.facts import (
    HTTP_UNAUTHORIZED as HTTP_UNAUTHORIZED,
)
from trader.admin.ctl.preflight.facts import (
    KEY_REFUSAL_STATUSES as KEY_REFUSAL_STATUSES,
)
from trader.admin.ctl.preflight.facts import (
    MAX_SYMBOLS_IN_SCOPE as MAX_SYMBOLS_IN_SCOPE,
)
from trader.admin.ctl.preflight.facts import (
    REFUSAL_HINTS as REFUSAL_HINTS,
)
from trader.admin.ctl.preflight.facts import (
    ExchangeFacts as ExchangeFacts,
)
from trader.admin.ctl.preflight.facts import (
    ListingSource as ListingSource,
)
from trader.admin.ctl.preflight.facts import (
    PublicFacts as PublicFacts,
)
from trader.admin.ctl.preflight.facts import (
    ReadFailure as ReadFailure,
)
from trader.admin.ctl.preflight.facts import (
    StatusOptions as StatusOptions,
)
from trader.admin.ctl.preflight.facts import (
    _frozen as _frozen,
)
from trader.admin.ctl.preflight.facts import (
    describe_outcome as describe_outcome,
)
from trader_domain.clock import OffsetEstimate as OffsetEstimate
from trader_domain.exchange_models import AccountConfig as AccountConfig
from trader_domain.exchange_models import AccountSnapshot as AccountSnapshot
from trader_domain.exchange_models import ApiRestrictions as ApiRestrictions
from trader_domain.exchange_models import ApiTradingStatus as ApiTradingStatus
from trader_domain.exchange_models import Balance as Balance
from trader_domain.exchange_models import BookTickers as BookTickers
from trader_domain.exchange_models import CoinMHoldings as CoinMHoldings
from trader_domain.exchange_models import ExchangeInfo as ExchangeInfo
from trader_domain.exchange_models import Position as Position
from trader_domain.exchange_models import Symbol as Symbol
from trader_domain.exchange_models import SymbolConfig as SymbolConfig
from trader_domain.exchange_models import WorkingOrders as WorkingOrders
from trader_domain.outcomes import HTTP_TEAPOT_BAN as HTTP_TEAPOT_BAN
from trader_domain.outcomes import HTTP_TOO_MANY_REQUESTS as HTTP_TOO_MANY_REQUESTS
from trader_domain.outcomes import ClassifiedOutcome as ClassifiedOutcome
from trader_domain.outcomes import OutcomeClass as OutcomeClass
