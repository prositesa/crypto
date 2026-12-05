"""The data checks: mark price, book top, price sanity, local books, candles and breadth.

"Is the market data itself good?" Every check here reads the verdicts that the hub's data quality
model (``trader_domain.market_quality``) published for the symbols, and turns the states of one
input over all scored symbols into one status. FRESH is PASS, LAGGING is WARN, QUIET is a WARN with
a reason (a symbol silent for longer than its adaptive timeout that a REST read proved unchanged is
healthy and worth saying so, it is never a FAIL), every state between LAGGING and UNKNOWN is a FAIL,
UNKNOWN is UNKNOWN. EXCLUDED symbols (status not TRADING) are shown, never scored.

Owner document: MARKET_INTELLIGENCE.md section 11 (MI-Q01 feed age, MI-Q02 price sanity, MI-Q03
    book integrity, MI-Q05 candle integrity, MI-Q08 breadth) and MD-10, MD-11, MD-20 to MD-24,
    MD-30 to MD-35, MD-41, MD-52; master-prompt.md M§55 (stale market data, invalid price, missing
    order book mean no trade); the Phase 3 design of 2026-10-10 (decisions D10, D14, D18 and task
    T15).
Filled in: Phase 3 (AR-P-03), READ SIDE ONLY.

The checks never recompute a verdict: they count and name what the model decided. A symbol name
appears in the sentences (ASCII-escaped) and never in a check id; the book checks are numbered
``MI-Q03.book.<n>`` by the position of the symbol in the watch set.
"""

# Static compatibility exports; one implementation lives under trader.admin.ctl.

from collections import Counter
from dataclasses import dataclass, field
from typing import Final

from trader.admin.ctl.marketcheck.checks_data import (
    _BROKEN_BOOKS as __BROKEN_BOOKS,
)
from trader.admin.ctl.marketcheck.checks_data import (
    _SOURCES_BOOK as __SOURCES_BOOK,
)
from trader.admin.ctl.marketcheck.checks_data import (
    _SOURCES_BREADTH as __SOURCES_BREADTH,
)
from trader.admin.ctl.marketcheck.checks_data import (
    _SOURCES_CANDLES as __SOURCES_CANDLES,
)
from trader.admin.ctl.marketcheck.checks_data import (
    _SOURCES_MARK as __SOURCES_MARK,
)
from trader.admin.ctl.marketcheck.checks_data import (
    _SOURCES_PRICE as __SOURCES_PRICE,
)
from trader.admin.ctl.marketcheck.checks_data import (
    _SOURCES_TOP as __SOURCES_TOP,
)
from trader.admin.ctl.marketcheck.checks_data import (
    CHECK_BOOK_PREFIX,
    CHECK_BOOK_TOP,
    CHECK_BREADTH,
    CHECK_CANDLES,
    CHECK_MARK,
    CHECK_PRICE,
    CHECK_PU_CHAIN,
    CHECK_TOP_CROSS,
    MAX_REASONS_SHOWN,
    book_check_id,
    book_checks,
    check_book_top,
    check_breadth,
    check_candles,
    check_mark,
    check_price,
    check_pu_chain,
    check_top_crosscheck,
)
from trader.admin.ctl.marketcheck.checks_data import (
    _book_findings as __book_findings,
)
from trader.admin.ctl.marketcheck.checks_data import (
    _book_observed as __book_observed,
)
from trader.admin.ctl.marketcheck.checks_data import (
    _book_of as __book_of,
)
from trader.admin.ctl.marketcheck.checks_data import (
    _input_check as __input_check,
)
from trader.admin.ctl.marketcheck.checks_data import (
    _InputSpec as __InputSpec,
)
from trader.admin.ctl.marketcheck.checks_data import (
    _live_books as __live_books,
)
from trader.admin.ctl.marketcheck.checks_data import (
    _state_finding as __state_finding,
)
from trader.admin.ctl.marketcheck.checks_data import (
    _states_text as __states_text,
)
from trader.admin.ctl.marketcheck.checks_data import (
    _Tally as __Tally,
)
from trader.admin.ctl.marketcheck.checks_data import (
    _tally as __tally,
)
from trader.marketdata.book_sync import BookHealth, SyncReason
from trader.sys.marketcheck.common import (
    Finding,
    check_status_of,
    conclude,
    fail,
    finding_of_input,
    input_of,
    name_list,
    passed,
    plural,
    seconds_text,
    unknown,
    warn,
)
from trader.sys.marketcheck.facts import MarketFacts
from trader.sys.preflight.model import CheckResult, CheckStatus
from trader_domain.market_quality import (
    DataState,
    InputKind,
    InputVerdict,
    Reason,
    SymbolVerdict,
    status_of,
)
from trader_domain.order_book import BookState

_SOURCES_MARK = __SOURCES_MARK

_SOURCES_TOP = __SOURCES_TOP

_SOURCES_PRICE = __SOURCES_PRICE

_SOURCES_BOOK = __SOURCES_BOOK

_SOURCES_CANDLES = __SOURCES_CANDLES

_SOURCES_BREADTH = __SOURCES_BREADTH

_BROKEN_BOOKS = __BROKEN_BOOKS

_Tally = __Tally

_tally = __tally

_states_text = __states_text

_state_finding = __state_finding

_InputSpec = __InputSpec

_input_check = __input_check

_live_books = __live_books

_book_of = __book_of

_book_observed = __book_observed

_book_findings = __book_findings

__all__ = [
    "CHECK_BOOK_PREFIX",
    "CHECK_BOOK_TOP",
    "CHECK_BREADTH",
    "CHECK_CANDLES",
    "CHECK_MARK",
    "CHECK_PRICE",
    "CHECK_PU_CHAIN",
    "CHECK_TOP_CROSS",
    "MAX_REASONS_SHOWN",
    "BookHealth",
    "BookState",
    "CheckResult",
    "CheckStatus",
    "Counter",
    "DataState",
    "Final",
    "Finding",
    "InputKind",
    "InputVerdict",
    "MarketFacts",
    "Reason",
    "SymbolVerdict",
    "SyncReason",
    "book_check_id",
    "book_checks",
    "check_book_top",
    "check_breadth",
    "check_candles",
    "check_mark",
    "check_price",
    "check_pu_chain",
    "check_status_of",
    "check_top_crosscheck",
    "conclude",
    "dataclass",
    "fail",
    "field",
    "finding_of_input",
    "input_of",
    "name_list",
    "passed",
    "plural",
    "seconds_text",
    "status_of",
    "unknown",
    "warn",
]
