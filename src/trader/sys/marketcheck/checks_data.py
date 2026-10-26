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

# Static compatibility exports; the implementation lives under trader.admin.ctl.

from collections import Counter as Counter
from dataclasses import dataclass as dataclass
from dataclasses import field as field
from typing import Final as Final

from trader.admin.ctl.marketcheck.checks_data import (
    _BROKEN_BOOKS as _BROKEN_BOOKS,
)
from trader.admin.ctl.marketcheck.checks_data import (
    _SOURCES_BOOK as _SOURCES_BOOK,
)
from trader.admin.ctl.marketcheck.checks_data import (
    _SOURCES_BREADTH as _SOURCES_BREADTH,
)
from trader.admin.ctl.marketcheck.checks_data import (
    _SOURCES_CANDLES as _SOURCES_CANDLES,
)
from trader.admin.ctl.marketcheck.checks_data import (
    _SOURCES_MARK as _SOURCES_MARK,
)
from trader.admin.ctl.marketcheck.checks_data import (
    _SOURCES_PRICE as _SOURCES_PRICE,
)
from trader.admin.ctl.marketcheck.checks_data import (
    _SOURCES_TOP as _SOURCES_TOP,
)
from trader.admin.ctl.marketcheck.checks_data import (
    CHECK_BOOK_PREFIX as CHECK_BOOK_PREFIX,
)
from trader.admin.ctl.marketcheck.checks_data import (
    CHECK_BOOK_TOP as CHECK_BOOK_TOP,
)
from trader.admin.ctl.marketcheck.checks_data import (
    CHECK_BREADTH as CHECK_BREADTH,
)
from trader.admin.ctl.marketcheck.checks_data import (
    CHECK_CANDLES as CHECK_CANDLES,
)
from trader.admin.ctl.marketcheck.checks_data import (
    CHECK_MARK as CHECK_MARK,
)
from trader.admin.ctl.marketcheck.checks_data import (
    CHECK_PRICE as CHECK_PRICE,
)
from trader.admin.ctl.marketcheck.checks_data import (
    CHECK_PU_CHAIN as CHECK_PU_CHAIN,
)
from trader.admin.ctl.marketcheck.checks_data import (
    CHECK_TOP_CROSS as CHECK_TOP_CROSS,
)
from trader.admin.ctl.marketcheck.checks_data import (
    MAX_REASONS_SHOWN as MAX_REASONS_SHOWN,
)
from trader.admin.ctl.marketcheck.checks_data import (
    _book_findings as _book_findings,
)
from trader.admin.ctl.marketcheck.checks_data import (
    _book_observed as _book_observed,
)
from trader.admin.ctl.marketcheck.checks_data import (
    _book_of as _book_of,
)
from trader.admin.ctl.marketcheck.checks_data import (
    _input_check as _input_check,
)
from trader.admin.ctl.marketcheck.checks_data import (
    _InputSpec as _InputSpec,
)
from trader.admin.ctl.marketcheck.checks_data import (
    _live_books as _live_books,
)
from trader.admin.ctl.marketcheck.checks_data import (
    _state_finding as _state_finding,
)
from trader.admin.ctl.marketcheck.checks_data import (
    _states_text as _states_text,
)
from trader.admin.ctl.marketcheck.checks_data import (
    _Tally as _Tally,
)
from trader.admin.ctl.marketcheck.checks_data import (
    _tally as _tally,
)
from trader.admin.ctl.marketcheck.checks_data import (
    book_check_id as book_check_id,
)
from trader.admin.ctl.marketcheck.checks_data import (
    book_checks as book_checks,
)
from trader.admin.ctl.marketcheck.checks_data import (
    check_book_top as check_book_top,
)
from trader.admin.ctl.marketcheck.checks_data import (
    check_breadth as check_breadth,
)
from trader.admin.ctl.marketcheck.checks_data import (
    check_candles as check_candles,
)
from trader.admin.ctl.marketcheck.checks_data import (
    check_mark as check_mark,
)
from trader.admin.ctl.marketcheck.checks_data import (
    check_price as check_price,
)
from trader.admin.ctl.marketcheck.checks_data import (
    check_pu_chain as check_pu_chain,
)
from trader.admin.ctl.marketcheck.checks_data import (
    check_top_crosscheck as check_top_crosscheck,
)
from trader.marketdata.book_sync import BookHealth as BookHealth
from trader.marketdata.book_sync import SyncReason as SyncReason
from trader.sys.marketcheck.common import Finding as Finding
from trader.sys.marketcheck.common import check_status_of as check_status_of
from trader.sys.marketcheck.common import conclude as conclude
from trader.sys.marketcheck.common import fail as fail
from trader.sys.marketcheck.common import finding_of_input as finding_of_input
from trader.sys.marketcheck.common import input_of as input_of
from trader.sys.marketcheck.common import name_list as name_list
from trader.sys.marketcheck.common import passed as passed
from trader.sys.marketcheck.common import plural as plural
from trader.sys.marketcheck.common import seconds_text as seconds_text
from trader.sys.marketcheck.common import unknown as unknown
from trader.sys.marketcheck.common import warn as warn
from trader.sys.marketcheck.facts import MarketFacts as MarketFacts
from trader.sys.preflight.model import CheckResult as CheckResult
from trader.sys.preflight.model import CheckStatus as CheckStatus
from trader_domain.market_quality import DataState as DataState
from trader_domain.market_quality import InputKind as InputKind
from trader_domain.market_quality import InputVerdict as InputVerdict
from trader_domain.market_quality import Reason as Reason
from trader_domain.market_quality import SymbolVerdict as SymbolVerdict
from trader_domain.market_quality import status_of as status_of
from trader_domain.order_book import BookState as BookState
