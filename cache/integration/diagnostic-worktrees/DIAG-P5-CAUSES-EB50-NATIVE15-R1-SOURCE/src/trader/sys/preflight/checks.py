"""The checks of the Binance preflight, as pure functions of the facts that were read.

Owner document: research/binance.md BX-DC-13 (one-way, single-asset, margin type as information
    only, leverage cap, no foreign orders or positions on traded symbols, ``canTrade``), BX-DC-14
    (API restrictions: withdrawal and transfer permission, trading scope), BX-DC-10 and DP-HC05
    (clock), RISK_PORTFOLIO.md RK-07 (auto-add margin off), DEPLOYMENT_DESKTOP.md 8.3 (DP-HC01
    SQLite grade; every failure prints the check name, the measured value and the fix), README
    RD-Q-30 (foreign orders and positions are frozen, reported and never touched).
Filled in: Phase 2 (AR-P-02).

Every function here takes what was read and returns a ``CheckResult``. None reads a clock, a file
or the network. The rules, in the order of the report:

* A fact that was not read (``None``) is UNKNOWN with the reason the read failed, never PASS and
  never "nothing there" (BX-DC-06).
* A flag the exchange did not send is UNKNOWN, not False: ``ApiRestrictions`` keeps ``None`` for
  "not said" and only an explicit False passes (BX-SEC-05, BX-PROBE-15).
* ``canWithdraw`` of ``accountConfig`` is never used as evidence about the key (BX-SEC-06).
* Every order and position of the account in the traded scope is "foreign" in Phase 2, because the
  program places none yet (RD-Q-30: none may exist).
* The margin type is information, never a requirement: "ISOLATED on every symbol" is void (answer
  "ISOLATED requirement 2026-10-10"; the program sets margin type and leverage itself in Phase 5).
  ``BX-DC-13.margin_type`` is PASS for CROSSED and for ISOLATED and is UNKNOWN only when a type
  was not read. ``RK-07.auto_add_margin`` is not touched by that answer.
* A mandatory item of BX-DC-13 that the run cannot read (the COIN-M side, when the COIN-M host
  refuses the key or the read fails) or cannot judge (no leverage cap handed in) is an UNKNOWN
  check, not a note: a report must never look complete while a mandatory check was not made (F2).
* ``BX-DC-13.leverage_cap`` judges OPEN positions only (Phase 4 plan R13, D-14): FAIL only for an
  open position whose leverage is above min(global cap, family cap) of its contract family
  (``LeverageCaps``: the limit set's caps, or the user's ``--max-leverage``, which wins). The
  leverage of a flat symbol is information: the program sets a symbol's leverage itself, and only
  while it is flat (answer "Account setup 2026-10-10"; the writes are Phase 5), so the text never
  asks the user to change a setting.
* ``BX-DC-13.coinm_flat`` is judged from the two signed COIN-M reads (``coin_m_holdings``): PASS
  when no position row has a quantity and no order works, FAIL when any does (the symbols are
  named), UNKNOWN when the read failed, was refused or was not understood. Position mode is shared
  between USD-M and COIN-M (BX-ACC-01), which is why this side matters. It is part of
  ``exchange status`` only (it needs the key); ``exchange ping`` never makes it.
* ``BX-DC-13.api_trading_status`` is judged from ``GET /fapi/v1/apiTradingStatus``: FAIL when any
  entry is locked or has a planned recovery time still ahead of the read, PASS when none has, and
  UNKNOWN when the read failed or its shape was not understood. It is part of ``exchange status``
  only (it needs the key); ``exchange ping`` never makes it.
* How the permission flags of the key are judged depends on the key model (SC-D03 and the answer
  "Key model 2026-10-10", ``ExchangeKeyModel``). SEPARATE_READ_TRADE, the original design: the key
  that ``exchange status`` reads with is the READ key, so its futures, spot, margin and transfer
  permissions must be explicitly off and ``enableFutures`` true is a FAIL (F4, SAFE-05). The two
  single-key models are a recorded user departure: Futures (SINGLE_KEY_FUTURES) or every trading
  permission (SINGLE_KEY_FULL_TRADING) may be on, a held permission is a WARN and never a silent
  PASS, and ``BX-DC-14.key_model`` is a WARN that nothing can silence. Under SINGLE_KEY_FULL_TRADING
  ``enableFutures`` off is a WARN too: the product trades futures only. Under every model
  withdrawals, internal transfer and portfolio margin are FAIL and a flag the exchange did not send
  is UNKNOWN.
* ``enableVanillaOptions`` and ``enableFixApiTrade`` (``BX-DC-14.other_trading_permissions``) are
  trading permissions that no decision of the user names and that this software has no code for:
  on is a FAIL under SEPARATE_READ_TRADE and SINGLE_KEY_FUTURES and a WARN under
  SINGLE_KEY_FULL_TRADING (to be seen and decided). They sit outside the core set of flags: one the
  exchange did not send is an information note, never UNKNOWN and never exit code 3. A value that
  is present and is not a boolean fails the whole read (``parse_api_restrictions``), so every key
  check is UNKNOWN then.
"""

# Static compatibility exports; one implementation lives under trader.admin.ctl.

from collections import Counter
from collections.abc import Callable, Collection, Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from types import MappingProxyType
from typing import Final

from trader.adapters.base.interface import ReadDiagnostics
from trader.admin.ctl.preflight.checks import (
    _COINM_FAIL_ADVICE as __COINM_FAIL_ADVICE,
)
from trader.admin.ctl.preflight.checks import (
    _COINM_FLAT_NOTE as __COINM_FLAT_NOTE,
)
from trader.admin.ctl.preflight.checks import (
    _COINM_NAMES_CHARS as __COINM_NAMES_CHARS,
)
from trader.admin.ctl.preflight.checks import (
    _COINM_REQUIRED as __COINM_REQUIRED,
)
from trader.admin.ctl.preflight.checks import (
    _COINM_SOURCES as __COINM_SOURCES,
)
from trader.admin.ctl.preflight.checks import (
    _COINM_STATUS_HINTS as __COINM_STATUS_HINTS,
)
from trader.admin.ctl.preflight.checks import (
    _COINM_TITLE as __COINM_TITLE,
)
from trader.admin.ctl.preflight.checks import (
    _COINM_UNKNOWN_ADVICE as __COINM_UNKNOWN_ADVICE,
)
from trader.admin.ctl.preflight.checks import (
    _COINM_UNKNOWN_ASKED as __COINM_UNKNOWN_ASKED,
)
from trader.admin.ctl.preflight.checks import (
    _COINM_UNKNOWN_NOT_ASKED as __COINM_UNKNOWN_NOT_ASKED,
)
from trader.admin.ctl.preflight.checks import (
    _DELIVERY_DIGITS as __DELIVERY_DIGITS,
)
from trader.admin.ctl.preflight.checks import (
    _DELIVERY_MONTH_END as __DELIVERY_MONTH_END,
)
from trader.admin.ctl.preflight.checks import (
    _DELIVERY_SEPARATOR as __DELIVERY_SEPARATOR,
)
from trader.admin.ctl.preflight.checks import (
    _DELIVERY_YEAR_BASE as __DELIVERY_YEAR_BASE,
)
from trader.admin.ctl.preflight.checks import (
    _DELIVERY_YEAR_END as __DELIVERY_YEAR_END,
)
from trader.admin.ctl.preflight.checks import (
    _ELLIPSIS as __ELLIPSIS,
)
from trader.admin.ctl.preflight.checks import (
    _EXPECTED_ON as __EXPECTED_ON,
)
from trader.admin.ctl.preflight.checks import (
    _FAMILY_BY_TYPE as __FAMILY_BY_TYPE,
)
from trader.admin.ctl.preflight.checks import (
    _FIX_API_TRADE as __FIX_API_TRADE,
)
from trader.admin.ctl.preflight.checks import (
    _FUTURES as __FUTURES,
)
from trader.admin.ctl.preflight.checks import (
    _FUTURES_FAIL_DETAIL_SEPARATE as __FUTURES_FAIL_DETAIL_SEPARATE,
)
from trader.admin.ctl.preflight.checks import (
    _FUTURES_FLAGS as __FUTURES_FLAGS,
)
from trader.admin.ctl.preflight.checks import (
    _FUTURES_NEEDED as __FUTURES_NEEDED,
)
from trader.admin.ctl.preflight.checks import (
    _FUTURES_REQUIRED as __FUTURES_REQUIRED,
)
from trader.admin.ctl.preflight.checks import (
    _FUTURES_TITLES as __FUTURES_TITLES,
)
from trader.admin.ctl.preflight.checks import (
    _HALF as __HALF,
)
from trader.admin.ctl.preflight.checks import (
    _HELD as __HELD,
)
from trader.admin.ctl.preflight.checks import (
    _INFO_UNSAID as __INFO_UNSAID,
)
from trader.admin.ctl.preflight.checks import (
    _INTERNAL_TRANSFER as __INTERNAL_TRANSFER,
)
from trader.admin.ctl.preflight.checks import (
    _KEY_MODEL_ANY_IP as __KEY_MODEL_ANY_IP,
)
from trader.admin.ctl.preflight.checks import (
    _KEY_MODEL_CAPABILITIES as __KEY_MODEL_CAPABILITIES,
)
from trader.admin.ctl.preflight.checks import (
    _KEY_MODEL_LOCK as __KEY_MODEL_LOCK,
)
from trader.admin.ctl.preflight.checks import (
    _KEY_MODEL_ONE_KEY as __KEY_MODEL_ONE_KEY,
)
from trader.admin.ctl.preflight.checks import (
    _LEVERAGE_ABOVE_NOTE as __LEVERAGE_ABOVE_NOTE,
)
from trader.admin.ctl.preflight.checks import (
    _LEVERAGE_FLAT_NOTE as __LEVERAGE_FLAT_NOTE,
)
from trader.admin.ctl.preflight.checks import (
    _LEVERAGE_NAMES_CHARS as __LEVERAGE_NAMES_CHARS,
)
from trader.admin.ctl.preflight.checks import (
    _LEVERAGE_NOT_JUDGED as __LEVERAGE_NOT_JUDGED,
)
from trader.admin.ctl.preflight.checks import (
    _LIST_SEPARATOR as __LIST_SEPARATOR,
)
from trader.admin.ctl.preflight.checks import (
    _LISTING_NAMES_CHARS as __LISTING_NAMES_CHARS,
)
from trader.admin.ctl.preflight.checks import (
    _LISTING_REQUIRED as __LISTING_REQUIRED,
)
from trader.admin.ctl.preflight.checks import (
    _LISTING_SOURCES as __LISTING_SOURCES,
)
from trader.admin.ctl.preflight.checks import (
    _LISTING_TITLE as __LISTING_TITLE,
)
from trader.admin.ctl.preflight.checks import (
    _MARGIN as __MARGIN,
)
from trader.admin.ctl.preflight.checks import (
    _MARGIN_FIELD as __MARGIN_FIELD,
)
from trader.admin.ctl.preflight.checks import (
    _MARGIN_INFO_NOTE as __MARGIN_INFO_NOTE,
)
from trader.admin.ctl.preflight.checks import (
    _MARGIN_NAMES_CHARS as __MARGIN_NAMES_CHARS,
)
from trader.admin.ctl.preflight.checks import (
    _MARGIN_NOT_NOTED as __MARGIN_NOT_NOTED,
)
from trader.admin.ctl.preflight.checks import (
    _MARGIN_NOT_READ as __MARGIN_NOT_READ,
)
from trader.admin.ctl.preflight.checks import (
    _MARGIN_NOTED as __MARGIN_NOTED,
)
from trader.admin.ctl.preflight.checks import (
    _MARGIN_UNLISTED as __MARGIN_UNLISTED,
)
from trader.admin.ctl.preflight.checks import (
    _MARGIN_UNRECOGNISED as __MARGIN_UNRECOGNISED,
)
from trader.admin.ctl.preflight.checks import (
    _MS_PER_HOUR as __MS_PER_HOUR,
)
from trader.admin.ctl.preflight.checks import (
    _MS_PER_MINUTE as __MS_PER_MINUTE,
)
from trader.admin.ctl.preflight.checks import (
    _MS_PER_SECOND as __MS_PER_SECOND,
)
from trader.admin.ctl.preflight.checks import (
    _MUST_BE_OFF as __MUST_BE_OFF,
)
from trader.admin.ctl.preflight.checks import (
    _NO_FAILURE_RECORDED as __NO_FAILURE_RECORDED,
)
from trader.admin.ctl.preflight.checks import (
    _OFF_IF_SENT as __OFF_IF_SENT,
)
from trader.admin.ctl.preflight.checks import (
    _ONLY_EXPLICIT_FALSE as __ONLY_EXPLICIT_FALSE,
)
from trader.admin.ctl.preflight.checks import (
    _OTHER_TRADING_FAIL_DETAIL as __OTHER_TRADING_FAIL_DETAIL,
)
from trader.admin.ctl.preflight.checks import (
    _OTHER_TRADING_FLAGS as __OTHER_TRADING_FLAGS,
)
from trader.admin.ctl.preflight.checks import (
    _OTHER_TRADING_REQUIRED as __OTHER_TRADING_REQUIRED,
)
from trader.admin.ctl.preflight.checks import (
    _OTHER_TRADING_STRICT_REQUIRED as __OTHER_TRADING_STRICT_REQUIRED,
)
from trader.admin.ctl.preflight.checks import (
    _OTHER_TRADING_STRICT_TITLE as __OTHER_TRADING_STRICT_TITLE,
)
from trader.admin.ctl.preflight.checks import (
    _OTHER_TRADING_TITLES as __OTHER_TRADING_TITLES,
)
from trader.admin.ctl.preflight.checks import (
    _PORTFOLIO_MARGIN as __PORTFOLIO_MARGIN,
)
from trader.admin.ctl.preflight.checks import (
    _RV_PROBE_15 as __RV_PROBE_15,
)
from trader.admin.ctl.preflight.checks import (
    _SCOPE_FAIL_DETAIL as __SCOPE_FAIL_DETAIL,
)
from trader.admin.ctl.preflight.checks import (
    _SCOPE_FLAGS as __SCOPE_FLAGS,
)
from trader.admin.ctl.preflight.checks import (
    _SENTENCES as __SENTENCES,
)
from trader.admin.ctl.preflight.checks import (
    _SEVERITY as __SEVERITY,
)
from trader.admin.ctl.preflight.checks import (
    _SPOT_AND_MARGIN as __SPOT_AND_MARGIN,
)
from trader.admin.ctl.preflight.checks import (
    _STANCES as __STANCES,
)
from trader.admin.ctl.preflight.checks import (
    _SUFFIX as __SUFFIX,
)
from trader.admin.ctl.preflight.checks import (
    _TENTHS as __TENTHS,
)
from trader.admin.ctl.preflight.checks import (
    _TRADING_STATUS_ADVICE as __TRADING_STATUS_ADVICE,
)
from trader.admin.ctl.preflight.checks import (
    _TRADING_STATUS_NAMES_CHARS as __TRADING_STATUS_NAMES_CHARS,
)
from trader.admin.ctl.preflight.checks import (
    _TRADING_STATUS_REQUIRED as __TRADING_STATUS_REQUIRED,
)
from trader.admin.ctl.preflight.checks import (
    _TRADING_STATUS_SOURCES as __TRADING_STATUS_SOURCES,
)
from trader.admin.ctl.preflight.checks import (
    _TRADING_STATUS_TITLE as __TRADING_STATUS_TITLE,
)
from trader.admin.ctl.preflight.checks import (
    _TRADING_STATUS_UNREAD as __TRADING_STATUS_UNREAD,
)
from trader.admin.ctl.preflight.checks import (
    _TRANSFER_CLEAN_DETAIL as __TRANSFER_CLEAN_DETAIL,
)
from trader.admin.ctl.preflight.checks import (
    _TRANSFER_FAIL_DETAIL as __TRANSFER_FAIL_DETAIL,
)
from trader.admin.ctl.preflight.checks import (
    _TRANSFER_FLAGS as __TRANSFER_FLAGS,
)
from trader.admin.ctl.preflight.checks import (
    _UNDECIDED as __UNDECIDED,
)
from trader.admin.ctl.preflight.checks import (
    _UNIVERSAL_TRANSFER as __UNIVERSAL_TRANSFER,
)
from trader.admin.ctl.preflight.checks import (
    _UNRESOLVED_COMPANIONS as __UNRESOLVED_COMPANIONS,
)
from trader.admin.ctl.preflight.checks import (
    _UNSAID_SENTENCE as __UNSAID_SENTENCE,
)
from trader.admin.ctl.preflight.checks import (
    _USD_M_FAMILIES as __USD_M_FAMILIES,
)
from trader.admin.ctl.preflight.checks import (
    _VANILLA_OPTIONS as __VANILLA_OPTIONS,
)
from trader.admin.ctl.preflight.checks import (
    _WITHDRAWALS as __WITHDRAWALS,
)
from trader.admin.ctl.preflight.checks import (
    ANSWER_ACCOUNT_SETUP,
    ANSWER_KEY_MODEL,
    ANSWER_MARGIN_TYPE,
    BOOK_LIVE_WITHIN_MS,
    BOOK_OLD_AFTER_MINUTES,
    BOOK_OLD_AFTER_MS,
    CHECK_ASSET_MODE,
    CHECK_AUTO_ADD_MARGIN,
    CHECK_CAN_TRADE,
    CHECK_CLOCK,
    CHECK_COINM_FLAT,
    CHECK_FOREIGN_STATE,
    CHECK_KEY_FUTURES,
    CHECK_KEY_MODEL,
    CHECK_KEY_OTHER_TRADING,
    CHECK_KEY_TRADING_SCOPE,
    CHECK_KEY_TRANSFER_FLAGS,
    CHECK_LEVERAGE_CAP,
    CHECK_LISTING_LIVE,
    CHECK_MARGIN_TYPE,
    CHECK_PING_INFO,
    CHECK_PING_TIME,
    CHECK_POSITION_MODE,
    CHECK_SQLITE,
    CHECK_TRADING_STATUS,
    LEVERAGE_FLAG_SOURCE,
    MAX_LISTED,
    UTC_TEXT_FORMAT,
    LeverageCaps,
    ListingCrossCheck,
    check_api_trading_status,
    check_asset_mode,
    check_auto_add_margin,
    check_can_trade,
    check_clock,
    check_coinm_flat,
    check_foreign_state,
    check_key_futures_permission,
    check_key_model,
    check_key_other_trading_permissions,
    check_key_trading_scope,
    check_key_transfer_flags,
    check_leverage_cap,
    check_listing,
    check_margin_type,
    check_ping_info,
    check_ping_time,
    check_position_mode,
    check_sqlite,
    check_status_listing,
    cross_check_listing,
    delivery_date,
    figures_text,
    format_age,
    format_decimal,
    format_utc_ms,
    listed,
    ns_to_ms,
    proven_offset_ms,
    recovery_text,
    unknown_value_texts,
)
from trader.admin.ctl.preflight.checks import (
    _all_must_be_off as __all_must_be_off,
)
from trader.admin.ctl.preflight.checks import (
    _all_off_result as __all_off_result,
)
from trader.admin.ctl.preflight.checks import (
    _blocked_until as __blocked_until,
)
from trader.admin.ctl.preflight.checks import (
    _book_notes as __book_notes,
)
from trader.admin.ctl.preflight.checks import (
    _clip as __clip,
)
from trader.admin.ctl.preflight.checks import (
    _coin_m_order_texts as __coin_m_order_texts,
)
from trader.admin.ctl.preflight.checks import (
    _coin_m_position_text as __coin_m_position_text,
)
from trader.admin.ctl.preflight.checks import (
    _coin_m_unknown_detail as __coin_m_unknown_detail,
)
from trader.admin.ctl.preflight.checks import (
    _configs_by_symbol as __configs_by_symbol,
)
from trader.admin.ctl.preflight.checks import (
    _count_of as __count_of,
)
from trader.admin.ctl.preflight.checks import (
    _exchange_date as __exchange_date,
)
from trader.admin.ctl.preflight.checks import (
    _failure_summary as __failure_summary,
)
from trader.admin.ctl.preflight.checks import (
    _family_of as __family_of,
)
from trader.admin.ctl.preflight.checks import (
    _Flag as __Flag,
)
from trader.admin.ctl.preflight.checks import (
    _Frame as __Frame,
)
from trader.admin.ctl.preflight.checks import (
    _indicator_text as __indicator_text,
)
from trader.admin.ctl.preflight.checks import (
    _leverage_seen as __leverage_seen,
)
from trader.admin.ctl.preflight.checks import (
    _leverage_unknown_detail as __leverage_unknown_detail,
)
from trader.admin.ctl.preflight.checks import (
    _LeverageSeen as __LeverageSeen,
)
from trader.admin.ctl.preflight.checks import (
    _listed_result as __listed_result,
)
from trader.admin.ctl.preflight.checks import (
    _listing_notes as __listing_notes,
)
from trader.admin.ctl.preflight.checks import (
    _listing_result as __listing_result,
)
from trader.admin.ctl.preflight.checks import (
    _ms_text as __ms_text,
)
from trader.admin.ctl.preflight.checks import (
    _names as __names,
)
from trader.admin.ctl.preflight.checks import (
    _no_scope as __no_scope,
)
from trader.admin.ctl.preflight.checks import (
    _order_counts as __order_counts,
)
from trader.admin.ctl.preflight.checks import (
    _position_text as __position_text,
)
from trader.admin.ctl.preflight.checks import (
    _Reading as __Reading,
)
from trader.admin.ctl.preflight.checks import (
    _reading_text as __reading_text,
)
from trader.admin.ctl.preflight.checks import (
    _readings as __readings,
)
from trader.admin.ctl.preflight.checks import (
    _restrictions_unknown as __restrictions_unknown,
)
from trader.admin.ctl.preflight.checks import (
    _result as __result,
)
from trader.admin.ctl.preflight.checks import (
    _sentence as __sentence,
)
from trader.admin.ctl.preflight.checks import (
    _sources as __sources,
)
from trader.admin.ctl.preflight.checks import (
    _Stance as __Stance,
)
from trader.admin.ctl.preflight.checks import (
    _stances as __stances,
)
from trader.admin.ctl.preflight.checks import (
    _unconfirming_book as __unconfirming_book,
)
from trader.admin.ctl.preflight.checks import (
    _unknown as __unknown,
)
from trader.admin.ctl.preflight.checks import (
    _unresolved_cause as __unresolved_cause,
)
from trader.admin.ctl.preflight.checks import (
    _worst as __worst,
)
from trader.store.grade import SqliteGrade, SqliteGradeRecord
from trader.sys.preflight.facts import (
    HTTP_FORBIDDEN,
    HTTP_UNAUTHORIZED,
    REFUSAL_HINTS,
    ExchangeFacts,
    ListingSource,
    PublicFacts,
    ReadFailure,
    StatusOptions,
)
from trader.sys.preflight.gather import OP_COIN_M
from trader.sys.preflight.model import MAX_TEXT_CHARS, CheckResult, CheckStatus
from trader_domain.clock import (
    NS_PER_MS,
    ClockOffsetState,
    OffsetEstimate,
    OffsetReason,
    utc_datetime_from_ns,
)
from trader_domain.contract_family import ContractFamily
from trader_domain.exchange_models import (
    ApiRestrictions,
    BookTickers,
    CoinMOrder,
    CoinMPosition,
    ContractType,
    ExchangeInfo,
    MarginType,
    Position,
    SymbolConfig,
    SymbolStatus,
    TradingIndicator,
)
from trader_domain.key_model import ExchangeKeyModel

_MS_PER_SECOND = __MS_PER_SECOND

_MS_PER_MINUTE = __MS_PER_MINUTE

_MS_PER_HOUR = __MS_PER_HOUR

_TENTHS = __TENTHS

_DELIVERY_SEPARATOR = __DELIVERY_SEPARATOR

_DELIVERY_DIGITS = __DELIVERY_DIGITS

_DELIVERY_YEAR_BASE = __DELIVERY_YEAR_BASE

_DELIVERY_YEAR_END = __DELIVERY_YEAR_END

_DELIVERY_MONTH_END = __DELIVERY_MONTH_END

_ELLIPSIS = __ELLIPSIS

_LIST_SEPARATOR = __LIST_SEPARATOR

_LISTING_NAMES_CHARS = __LISTING_NAMES_CHARS

_LISTING_TITLE = __LISTING_TITLE

_LISTING_REQUIRED = __LISTING_REQUIRED

_LISTING_SOURCES = __LISTING_SOURCES

_HALF = __HALF

_NO_FAILURE_RECORDED = __NO_FAILURE_RECORDED

_RV_PROBE_15 = __RV_PROBE_15

_UNRESOLVED_COMPANIONS = __UNRESOLVED_COMPANIONS

_ms_text = __ms_text

_count_of = __count_of

_failure_summary = __failure_summary

_unknown = __unknown

_result = __result

_unresolved_cause = __unresolved_cause

_configs_by_symbol = __configs_by_symbol

_no_scope = __no_scope

_MARGIN_NAMES_CHARS = __MARGIN_NAMES_CHARS

_MARGIN_INFO_NOTE = __MARGIN_INFO_NOTE

_MARGIN_UNLISTED = __MARGIN_UNLISTED

_MARGIN_FIELD = __MARGIN_FIELD

_MARGIN_UNRECOGNISED = __MARGIN_UNRECOGNISED

_MARGIN_NOTED = __MARGIN_NOTED

_MARGIN_NOT_NOTED = __MARGIN_NOT_NOTED

_MARGIN_NOT_READ = __MARGIN_NOT_READ

_USD_M_FAMILIES = __USD_M_FAMILIES

_FAMILY_BY_TYPE = __FAMILY_BY_TYPE

_LEVERAGE_NAMES_CHARS = __LEVERAGE_NAMES_CHARS

_LEVERAGE_FLAT_NOTE = __LEVERAGE_FLAT_NOTE

_LEVERAGE_ABOVE_NOTE = __LEVERAGE_ABOVE_NOTE

_LEVERAGE_NOT_JUDGED = __LEVERAGE_NOT_JUDGED

_family_of = __family_of

_LeverageSeen = __LeverageSeen

_leverage_seen = __leverage_seen

_leverage_unknown_detail = __leverage_unknown_detail

_position_text = __position_text

_order_counts = __order_counts

_COINM_TITLE = __COINM_TITLE

_COINM_REQUIRED = __COINM_REQUIRED

_COINM_SOURCES = __COINM_SOURCES

_COINM_NAMES_CHARS = __COINM_NAMES_CHARS

_COINM_FLAT_NOTE = __COINM_FLAT_NOTE

_COINM_FAIL_ADVICE = __COINM_FAIL_ADVICE

_COINM_UNKNOWN_ASKED = __COINM_UNKNOWN_ASKED

_COINM_UNKNOWN_NOT_ASKED = __COINM_UNKNOWN_NOT_ASKED

_COINM_UNKNOWN_ADVICE = __COINM_UNKNOWN_ADVICE

_COINM_STATUS_HINTS = __COINM_STATUS_HINTS

_coin_m_position_text = __coin_m_position_text

_coin_m_order_texts = __coin_m_order_texts

_coin_m_unknown_detail = __coin_m_unknown_detail

_TRADING_STATUS_TITLE = __TRADING_STATUS_TITLE

_TRADING_STATUS_REQUIRED = __TRADING_STATUS_REQUIRED

_TRADING_STATUS_SOURCES = __TRADING_STATUS_SOURCES

_TRADING_STATUS_NAMES_CHARS = __TRADING_STATUS_NAMES_CHARS

_TRADING_STATUS_UNREAD = __TRADING_STATUS_UNREAD

_TRADING_STATUS_ADVICE = __TRADING_STATUS_ADVICE

_indicator_text = __indicator_text

_blocked_until = __blocked_until

_ONLY_EXPLICIT_FALSE = __ONLY_EXPLICIT_FALSE

_TRANSFER_FAIL_DETAIL = __TRANSFER_FAIL_DETAIL

_TRANSFER_CLEAN_DETAIL = __TRANSFER_CLEAN_DETAIL

_SCOPE_FAIL_DETAIL = __SCOPE_FAIL_DETAIL

_FUTURES_FAIL_DETAIL_SEPARATE = __FUTURES_FAIL_DETAIL_SEPARATE

_OTHER_TRADING_FAIL_DETAIL = __OTHER_TRADING_FAIL_DETAIL

_Stance = __Stance

_MUST_BE_OFF = __MUST_BE_OFF

_HELD = __HELD

_EXPECTED_ON = __EXPECTED_ON

_FUTURES_NEEDED = __FUTURES_NEEDED

_OFF_IF_SENT = __OFF_IF_SENT

_UNDECIDED = __UNDECIDED

_Flag = __Flag

_WITHDRAWALS = __WITHDRAWALS

_INTERNAL_TRANSFER = __INTERNAL_TRANSFER

_UNIVERSAL_TRANSFER = __UNIVERSAL_TRANSFER

_SPOT_AND_MARGIN = __SPOT_AND_MARGIN

_MARGIN = __MARGIN

_PORTFOLIO_MARGIN = __PORTFOLIO_MARGIN

_FUTURES = __FUTURES

_VANILLA_OPTIONS = __VANILLA_OPTIONS

_FIX_API_TRADE = __FIX_API_TRADE

_TRANSFER_FLAGS = __TRANSFER_FLAGS

_SCOPE_FLAGS = __SCOPE_FLAGS

_FUTURES_FLAGS = __FUTURES_FLAGS

_OTHER_TRADING_FLAGS = __OTHER_TRADING_FLAGS

_stances = __stances

_STANCES = __STANCES

_SEVERITY = __SEVERITY

_Reading = __Reading

_Frame = __Frame

_readings = __readings

_worst = __worst

_all_must_be_off = __all_must_be_off

_sources = __sources

_restrictions_unknown = __restrictions_unknown

_all_off_result = __all_off_result

_SUFFIX = __SUFFIX

_INFO_UNSAID = __INFO_UNSAID

_reading_text = __reading_text

_SENTENCES = __SENTENCES

_UNSAID_SENTENCE = __UNSAID_SENTENCE

_sentence = __sentence

_listed_result = __listed_result

_FUTURES_TITLES = __FUTURES_TITLES

_FUTURES_REQUIRED = __FUTURES_REQUIRED

_OTHER_TRADING_STRICT_TITLE = __OTHER_TRADING_STRICT_TITLE

_OTHER_TRADING_STRICT_REQUIRED = __OTHER_TRADING_STRICT_REQUIRED

_OTHER_TRADING_TITLES = __OTHER_TRADING_TITLES

_OTHER_TRADING_REQUIRED = __OTHER_TRADING_REQUIRED

_KEY_MODEL_ONE_KEY = __KEY_MODEL_ONE_KEY

_KEY_MODEL_CAPABILITIES = __KEY_MODEL_CAPABILITIES

_KEY_MODEL_LOCK = __KEY_MODEL_LOCK

_KEY_MODEL_ANY_IP = __KEY_MODEL_ANY_IP

_listing_notes = __listing_notes

_exchange_date = __exchange_date

_names = __names

_clip = __clip

_book_notes = __book_notes

_unconfirming_book = __unconfirming_book

_listing_result = __listing_result

__all__ = [
    "ANSWER_ACCOUNT_SETUP",
    "ANSWER_KEY_MODEL",
    "ANSWER_MARGIN_TYPE",
    "BOOK_LIVE_WITHIN_MS",
    "BOOK_OLD_AFTER_MINUTES",
    "BOOK_OLD_AFTER_MS",
    "CHECK_ASSET_MODE",
    "CHECK_AUTO_ADD_MARGIN",
    "CHECK_CAN_TRADE",
    "CHECK_CLOCK",
    "CHECK_COINM_FLAT",
    "CHECK_FOREIGN_STATE",
    "CHECK_KEY_FUTURES",
    "CHECK_KEY_MODEL",
    "CHECK_KEY_OTHER_TRADING",
    "CHECK_KEY_TRADING_SCOPE",
    "CHECK_KEY_TRANSFER_FLAGS",
    "CHECK_LEVERAGE_CAP",
    "CHECK_LISTING_LIVE",
    "CHECK_MARGIN_TYPE",
    "CHECK_PING_INFO",
    "CHECK_PING_TIME",
    "CHECK_POSITION_MODE",
    "CHECK_SQLITE",
    "CHECK_TRADING_STATUS",
    "HTTP_FORBIDDEN",
    "HTTP_UNAUTHORIZED",
    "LEVERAGE_FLAG_SOURCE",
    "MAX_LISTED",
    "MAX_TEXT_CHARS",
    "NS_PER_MS",
    "OP_COIN_M",
    "REFUSAL_HINTS",
    "UTC_TEXT_FORMAT",
    "ApiRestrictions",
    "BookTickers",
    "Callable",
    "CheckResult",
    "CheckStatus",
    "ClockOffsetState",
    "CoinMOrder",
    "CoinMPosition",
    "Collection",
    "ContractFamily",
    "ContractType",
    "Counter",
    "Decimal",
    "ExchangeFacts",
    "ExchangeInfo",
    "ExchangeKeyModel",
    "Final",
    "LeverageCaps",
    "ListingCrossCheck",
    "ListingSource",
    "Mapping",
    "MappingProxyType",
    "MarginType",
    "OffsetEstimate",
    "OffsetReason",
    "Position",
    "PublicFacts",
    "ReadDiagnostics",
    "ReadFailure",
    "Sequence",
    "SqliteGrade",
    "SqliteGradeRecord",
    "StatusOptions",
    "SymbolConfig",
    "SymbolStatus",
    "TradingIndicator",
    "check_api_trading_status",
    "check_asset_mode",
    "check_auto_add_margin",
    "check_can_trade",
    "check_clock",
    "check_coinm_flat",
    "check_foreign_state",
    "check_key_futures_permission",
    "check_key_model",
    "check_key_other_trading_permissions",
    "check_key_trading_scope",
    "check_key_transfer_flags",
    "check_leverage_cap",
    "check_listing",
    "check_margin_type",
    "check_ping_info",
    "check_ping_time",
    "check_position_mode",
    "check_sqlite",
    "check_status_listing",
    "cross_check_listing",
    "dataclass",
    "date",
    "delivery_date",
    "figures_text",
    "format_age",
    "format_decimal",
    "format_utc_ms",
    "listed",
    "ns_to_ms",
    "proven_offset_ms",
    "recovery_text",
    "unknown_value_texts",
    "utc_datetime_from_ns",
]
