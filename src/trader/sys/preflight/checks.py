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

# Static compatibility exports; the implementation lives under trader.admin.ctl.

from collections import Counter as Counter
from collections.abc import Callable as Callable
from collections.abc import Collection as Collection
from collections.abc import Mapping as Mapping
from collections.abc import Sequence as Sequence
from dataclasses import dataclass as dataclass
from datetime import date as date
from decimal import Decimal as Decimal
from types import MappingProxyType as MappingProxyType
from typing import Final as Final

from trader.adapters.base.interface import ReadDiagnostics as ReadDiagnostics
from trader.admin.ctl.preflight.checks import (
    _COINM_FAIL_ADVICE as _COINM_FAIL_ADVICE,
)
from trader.admin.ctl.preflight.checks import (
    _COINM_FLAT_NOTE as _COINM_FLAT_NOTE,
)
from trader.admin.ctl.preflight.checks import (
    _COINM_NAMES_CHARS as _COINM_NAMES_CHARS,
)
from trader.admin.ctl.preflight.checks import (
    _COINM_REQUIRED as _COINM_REQUIRED,
)
from trader.admin.ctl.preflight.checks import (
    _COINM_SOURCES as _COINM_SOURCES,
)
from trader.admin.ctl.preflight.checks import (
    _COINM_STATUS_HINTS as _COINM_STATUS_HINTS,
)
from trader.admin.ctl.preflight.checks import (
    _COINM_TITLE as _COINM_TITLE,
)
from trader.admin.ctl.preflight.checks import (
    _COINM_UNKNOWN_ADVICE as _COINM_UNKNOWN_ADVICE,
)
from trader.admin.ctl.preflight.checks import (
    _COINM_UNKNOWN_ASKED as _COINM_UNKNOWN_ASKED,
)
from trader.admin.ctl.preflight.checks import (
    _COINM_UNKNOWN_NOT_ASKED as _COINM_UNKNOWN_NOT_ASKED,
)
from trader.admin.ctl.preflight.checks import (
    _DELIVERY_DIGITS as _DELIVERY_DIGITS,
)
from trader.admin.ctl.preflight.checks import (
    _DELIVERY_MONTH_END as _DELIVERY_MONTH_END,
)
from trader.admin.ctl.preflight.checks import (
    _DELIVERY_SEPARATOR as _DELIVERY_SEPARATOR,
)
from trader.admin.ctl.preflight.checks import (
    _DELIVERY_YEAR_BASE as _DELIVERY_YEAR_BASE,
)
from trader.admin.ctl.preflight.checks import (
    _DELIVERY_YEAR_END as _DELIVERY_YEAR_END,
)
from trader.admin.ctl.preflight.checks import (
    _ELLIPSIS as _ELLIPSIS,
)
from trader.admin.ctl.preflight.checks import (
    _EXPECTED_ON as _EXPECTED_ON,
)
from trader.admin.ctl.preflight.checks import (
    _FAMILY_BY_TYPE as _FAMILY_BY_TYPE,
)
from trader.admin.ctl.preflight.checks import (
    _FIX_API_TRADE as _FIX_API_TRADE,
)
from trader.admin.ctl.preflight.checks import (
    _FUTURES as _FUTURES,
)
from trader.admin.ctl.preflight.checks import (
    _FUTURES_FAIL_DETAIL_SEPARATE as _FUTURES_FAIL_DETAIL_SEPARATE,
)
from trader.admin.ctl.preflight.checks import (
    _FUTURES_FLAGS as _FUTURES_FLAGS,
)
from trader.admin.ctl.preflight.checks import (
    _FUTURES_NEEDED as _FUTURES_NEEDED,
)
from trader.admin.ctl.preflight.checks import (
    _FUTURES_REQUIRED as _FUTURES_REQUIRED,
)
from trader.admin.ctl.preflight.checks import (
    _FUTURES_TITLES as _FUTURES_TITLES,
)
from trader.admin.ctl.preflight.checks import (
    _HALF as _HALF,
)
from trader.admin.ctl.preflight.checks import (
    _HELD as _HELD,
)
from trader.admin.ctl.preflight.checks import (
    _INFO_UNSAID as _INFO_UNSAID,
)
from trader.admin.ctl.preflight.checks import (
    _INTERNAL_TRANSFER as _INTERNAL_TRANSFER,
)
from trader.admin.ctl.preflight.checks import (
    _KEY_MODEL_ANY_IP as _KEY_MODEL_ANY_IP,
)
from trader.admin.ctl.preflight.checks import (
    _KEY_MODEL_CAPABILITIES as _KEY_MODEL_CAPABILITIES,
)
from trader.admin.ctl.preflight.checks import (
    _KEY_MODEL_LOCK as _KEY_MODEL_LOCK,
)
from trader.admin.ctl.preflight.checks import (
    _KEY_MODEL_ONE_KEY as _KEY_MODEL_ONE_KEY,
)
from trader.admin.ctl.preflight.checks import (
    _LEVERAGE_ABOVE_NOTE as _LEVERAGE_ABOVE_NOTE,
)
from trader.admin.ctl.preflight.checks import (
    _LEVERAGE_FLAT_NOTE as _LEVERAGE_FLAT_NOTE,
)
from trader.admin.ctl.preflight.checks import (
    _LEVERAGE_NAMES_CHARS as _LEVERAGE_NAMES_CHARS,
)
from trader.admin.ctl.preflight.checks import (
    _LEVERAGE_NOT_JUDGED as _LEVERAGE_NOT_JUDGED,
)
from trader.admin.ctl.preflight.checks import (
    _LIST_SEPARATOR as _LIST_SEPARATOR,
)
from trader.admin.ctl.preflight.checks import (
    _LISTING_NAMES_CHARS as _LISTING_NAMES_CHARS,
)
from trader.admin.ctl.preflight.checks import (
    _LISTING_REQUIRED as _LISTING_REQUIRED,
)
from trader.admin.ctl.preflight.checks import (
    _LISTING_SOURCES as _LISTING_SOURCES,
)
from trader.admin.ctl.preflight.checks import (
    _LISTING_TITLE as _LISTING_TITLE,
)
from trader.admin.ctl.preflight.checks import (
    _MARGIN as _MARGIN,
)
from trader.admin.ctl.preflight.checks import (
    _MARGIN_FIELD as _MARGIN_FIELD,
)
from trader.admin.ctl.preflight.checks import (
    _MARGIN_INFO_NOTE as _MARGIN_INFO_NOTE,
)
from trader.admin.ctl.preflight.checks import (
    _MARGIN_NAMES_CHARS as _MARGIN_NAMES_CHARS,
)
from trader.admin.ctl.preflight.checks import (
    _MARGIN_NOT_NOTED as _MARGIN_NOT_NOTED,
)
from trader.admin.ctl.preflight.checks import (
    _MARGIN_NOT_READ as _MARGIN_NOT_READ,
)
from trader.admin.ctl.preflight.checks import (
    _MARGIN_NOTED as _MARGIN_NOTED,
)
from trader.admin.ctl.preflight.checks import (
    _MARGIN_UNLISTED as _MARGIN_UNLISTED,
)
from trader.admin.ctl.preflight.checks import (
    _MARGIN_UNRECOGNISED as _MARGIN_UNRECOGNISED,
)
from trader.admin.ctl.preflight.checks import (
    _MS_PER_HOUR as _MS_PER_HOUR,
)
from trader.admin.ctl.preflight.checks import (
    _MS_PER_MINUTE as _MS_PER_MINUTE,
)
from trader.admin.ctl.preflight.checks import (
    _MS_PER_SECOND as _MS_PER_SECOND,
)
from trader.admin.ctl.preflight.checks import (
    _MUST_BE_OFF as _MUST_BE_OFF,
)
from trader.admin.ctl.preflight.checks import (
    _NO_FAILURE_RECORDED as _NO_FAILURE_RECORDED,
)
from trader.admin.ctl.preflight.checks import (
    _OFF_IF_SENT as _OFF_IF_SENT,
)
from trader.admin.ctl.preflight.checks import (
    _ONLY_EXPLICIT_FALSE as _ONLY_EXPLICIT_FALSE,
)
from trader.admin.ctl.preflight.checks import (
    _OTHER_TRADING_FAIL_DETAIL as _OTHER_TRADING_FAIL_DETAIL,
)
from trader.admin.ctl.preflight.checks import (
    _OTHER_TRADING_FLAGS as _OTHER_TRADING_FLAGS,
)
from trader.admin.ctl.preflight.checks import (
    _OTHER_TRADING_REQUIRED as _OTHER_TRADING_REQUIRED,
)
from trader.admin.ctl.preflight.checks import (
    _OTHER_TRADING_STRICT_REQUIRED as _OTHER_TRADING_STRICT_REQUIRED,
)
from trader.admin.ctl.preflight.checks import (
    _OTHER_TRADING_STRICT_TITLE as _OTHER_TRADING_STRICT_TITLE,
)
from trader.admin.ctl.preflight.checks import (
    _OTHER_TRADING_TITLES as _OTHER_TRADING_TITLES,
)
from trader.admin.ctl.preflight.checks import (
    _PORTFOLIO_MARGIN as _PORTFOLIO_MARGIN,
)
from trader.admin.ctl.preflight.checks import (
    _RV_PROBE_15 as _RV_PROBE_15,
)
from trader.admin.ctl.preflight.checks import (
    _SCOPE_FAIL_DETAIL as _SCOPE_FAIL_DETAIL,
)
from trader.admin.ctl.preflight.checks import (
    _SCOPE_FLAGS as _SCOPE_FLAGS,
)
from trader.admin.ctl.preflight.checks import (
    _SENTENCES as _SENTENCES,
)
from trader.admin.ctl.preflight.checks import (
    _SEVERITY as _SEVERITY,
)
from trader.admin.ctl.preflight.checks import (
    _SPOT_AND_MARGIN as _SPOT_AND_MARGIN,
)
from trader.admin.ctl.preflight.checks import (
    _STANCES as _STANCES,
)
from trader.admin.ctl.preflight.checks import (
    _SUFFIX as _SUFFIX,
)
from trader.admin.ctl.preflight.checks import (
    _TENTHS as _TENTHS,
)
from trader.admin.ctl.preflight.checks import (
    _TRADING_STATUS_ADVICE as _TRADING_STATUS_ADVICE,
)
from trader.admin.ctl.preflight.checks import (
    _TRADING_STATUS_NAMES_CHARS as _TRADING_STATUS_NAMES_CHARS,
)
from trader.admin.ctl.preflight.checks import (
    _TRADING_STATUS_REQUIRED as _TRADING_STATUS_REQUIRED,
)
from trader.admin.ctl.preflight.checks import (
    _TRADING_STATUS_SOURCES as _TRADING_STATUS_SOURCES,
)
from trader.admin.ctl.preflight.checks import (
    _TRADING_STATUS_TITLE as _TRADING_STATUS_TITLE,
)
from trader.admin.ctl.preflight.checks import (
    _TRADING_STATUS_UNREAD as _TRADING_STATUS_UNREAD,
)
from trader.admin.ctl.preflight.checks import (
    _TRANSFER_CLEAN_DETAIL as _TRANSFER_CLEAN_DETAIL,
)
from trader.admin.ctl.preflight.checks import (
    _TRANSFER_FAIL_DETAIL as _TRANSFER_FAIL_DETAIL,
)
from trader.admin.ctl.preflight.checks import (
    _TRANSFER_FLAGS as _TRANSFER_FLAGS,
)
from trader.admin.ctl.preflight.checks import (
    _UNDECIDED as _UNDECIDED,
)
from trader.admin.ctl.preflight.checks import (
    _UNIVERSAL_TRANSFER as _UNIVERSAL_TRANSFER,
)
from trader.admin.ctl.preflight.checks import (
    _UNRESOLVED_COMPANIONS as _UNRESOLVED_COMPANIONS,
)
from trader.admin.ctl.preflight.checks import (
    _UNSAID_SENTENCE as _UNSAID_SENTENCE,
)
from trader.admin.ctl.preflight.checks import (
    _USD_M_FAMILIES as _USD_M_FAMILIES,
)
from trader.admin.ctl.preflight.checks import (
    _VANILLA_OPTIONS as _VANILLA_OPTIONS,
)
from trader.admin.ctl.preflight.checks import (
    _WITHDRAWALS as _WITHDRAWALS,
)
from trader.admin.ctl.preflight.checks import (
    ANSWER_ACCOUNT_SETUP as ANSWER_ACCOUNT_SETUP,
)
from trader.admin.ctl.preflight.checks import (
    ANSWER_KEY_MODEL as ANSWER_KEY_MODEL,
)
from trader.admin.ctl.preflight.checks import (
    ANSWER_MARGIN_TYPE as ANSWER_MARGIN_TYPE,
)
from trader.admin.ctl.preflight.checks import (
    BOOK_LIVE_WITHIN_MS as BOOK_LIVE_WITHIN_MS,
)
from trader.admin.ctl.preflight.checks import (
    BOOK_OLD_AFTER_MINUTES as BOOK_OLD_AFTER_MINUTES,
)
from trader.admin.ctl.preflight.checks import (
    BOOK_OLD_AFTER_MS as BOOK_OLD_AFTER_MS,
)
from trader.admin.ctl.preflight.checks import (
    CHECK_ASSET_MODE as CHECK_ASSET_MODE,
)
from trader.admin.ctl.preflight.checks import (
    CHECK_AUTO_ADD_MARGIN as CHECK_AUTO_ADD_MARGIN,
)
from trader.admin.ctl.preflight.checks import (
    CHECK_CAN_TRADE as CHECK_CAN_TRADE,
)
from trader.admin.ctl.preflight.checks import (
    CHECK_CLOCK as CHECK_CLOCK,
)
from trader.admin.ctl.preflight.checks import (
    CHECK_COINM_FLAT as CHECK_COINM_FLAT,
)
from trader.admin.ctl.preflight.checks import (
    CHECK_FOREIGN_STATE as CHECK_FOREIGN_STATE,
)
from trader.admin.ctl.preflight.checks import (
    CHECK_KEY_FUTURES as CHECK_KEY_FUTURES,
)
from trader.admin.ctl.preflight.checks import (
    CHECK_KEY_MODEL as CHECK_KEY_MODEL,
)
from trader.admin.ctl.preflight.checks import (
    CHECK_KEY_OTHER_TRADING as CHECK_KEY_OTHER_TRADING,
)
from trader.admin.ctl.preflight.checks import (
    CHECK_KEY_TRADING_SCOPE as CHECK_KEY_TRADING_SCOPE,
)
from trader.admin.ctl.preflight.checks import (
    CHECK_KEY_TRANSFER_FLAGS as CHECK_KEY_TRANSFER_FLAGS,
)
from trader.admin.ctl.preflight.checks import (
    CHECK_LEVERAGE_CAP as CHECK_LEVERAGE_CAP,
)
from trader.admin.ctl.preflight.checks import (
    CHECK_LISTING_LIVE as CHECK_LISTING_LIVE,
)
from trader.admin.ctl.preflight.checks import (
    CHECK_MARGIN_TYPE as CHECK_MARGIN_TYPE,
)
from trader.admin.ctl.preflight.checks import (
    CHECK_PING_INFO as CHECK_PING_INFO,
)
from trader.admin.ctl.preflight.checks import (
    CHECK_PING_TIME as CHECK_PING_TIME,
)
from trader.admin.ctl.preflight.checks import (
    CHECK_POSITION_MODE as CHECK_POSITION_MODE,
)
from trader.admin.ctl.preflight.checks import (
    CHECK_SQLITE as CHECK_SQLITE,
)
from trader.admin.ctl.preflight.checks import (
    CHECK_TRADING_STATUS as CHECK_TRADING_STATUS,
)
from trader.admin.ctl.preflight.checks import (
    LEVERAGE_FLAG_SOURCE as LEVERAGE_FLAG_SOURCE,
)
from trader.admin.ctl.preflight.checks import (
    MAX_LISTED as MAX_LISTED,
)
from trader.admin.ctl.preflight.checks import (
    UTC_TEXT_FORMAT as UTC_TEXT_FORMAT,
)
from trader.admin.ctl.preflight.checks import (
    LeverageCaps as LeverageCaps,
)
from trader.admin.ctl.preflight.checks import (
    ListingCrossCheck as ListingCrossCheck,
)
from trader.admin.ctl.preflight.checks import (
    _all_must_be_off as _all_must_be_off,
)
from trader.admin.ctl.preflight.checks import (
    _all_off_result as _all_off_result,
)
from trader.admin.ctl.preflight.checks import (
    _blocked_until as _blocked_until,
)
from trader.admin.ctl.preflight.checks import (
    _book_notes as _book_notes,
)
from trader.admin.ctl.preflight.checks import (
    _clip as _clip,
)
from trader.admin.ctl.preflight.checks import (
    _coin_m_order_texts as _coin_m_order_texts,
)
from trader.admin.ctl.preflight.checks import (
    _coin_m_position_text as _coin_m_position_text,
)
from trader.admin.ctl.preflight.checks import (
    _coin_m_unknown_detail as _coin_m_unknown_detail,
)
from trader.admin.ctl.preflight.checks import (
    _configs_by_symbol as _configs_by_symbol,
)
from trader.admin.ctl.preflight.checks import (
    _count_of as _count_of,
)
from trader.admin.ctl.preflight.checks import (
    _exchange_date as _exchange_date,
)
from trader.admin.ctl.preflight.checks import (
    _failure_summary as _failure_summary,
)
from trader.admin.ctl.preflight.checks import (
    _family_of as _family_of,
)
from trader.admin.ctl.preflight.checks import (
    _Flag as _Flag,
)
from trader.admin.ctl.preflight.checks import (
    _Frame as _Frame,
)
from trader.admin.ctl.preflight.checks import (
    _indicator_text as _indicator_text,
)
from trader.admin.ctl.preflight.checks import (
    _leverage_seen as _leverage_seen,
)
from trader.admin.ctl.preflight.checks import (
    _leverage_unknown_detail as _leverage_unknown_detail,
)
from trader.admin.ctl.preflight.checks import (
    _LeverageSeen as _LeverageSeen,
)
from trader.admin.ctl.preflight.checks import (
    _listed_result as _listed_result,
)
from trader.admin.ctl.preflight.checks import (
    _listing_notes as _listing_notes,
)
from trader.admin.ctl.preflight.checks import (
    _listing_result as _listing_result,
)
from trader.admin.ctl.preflight.checks import (
    _ms_text as _ms_text,
)
from trader.admin.ctl.preflight.checks import (
    _names as _names,
)
from trader.admin.ctl.preflight.checks import (
    _no_scope as _no_scope,
)
from trader.admin.ctl.preflight.checks import (
    _order_counts as _order_counts,
)
from trader.admin.ctl.preflight.checks import (
    _position_text as _position_text,
)
from trader.admin.ctl.preflight.checks import (
    _Reading as _Reading,
)
from trader.admin.ctl.preflight.checks import (
    _reading_text as _reading_text,
)
from trader.admin.ctl.preflight.checks import (
    _readings as _readings,
)
from trader.admin.ctl.preflight.checks import (
    _restrictions_unknown as _restrictions_unknown,
)
from trader.admin.ctl.preflight.checks import (
    _result as _result,
)
from trader.admin.ctl.preflight.checks import (
    _sentence as _sentence,
)
from trader.admin.ctl.preflight.checks import (
    _sources as _sources,
)
from trader.admin.ctl.preflight.checks import (
    _Stance as _Stance,
)
from trader.admin.ctl.preflight.checks import (
    _stances as _stances,
)
from trader.admin.ctl.preflight.checks import (
    _unconfirming_book as _unconfirming_book,
)
from trader.admin.ctl.preflight.checks import (
    _unknown as _unknown,
)
from trader.admin.ctl.preflight.checks import (
    _unresolved_cause as _unresolved_cause,
)
from trader.admin.ctl.preflight.checks import (
    _worst as _worst,
)
from trader.admin.ctl.preflight.checks import (
    check_api_trading_status as check_api_trading_status,
)
from trader.admin.ctl.preflight.checks import (
    check_asset_mode as check_asset_mode,
)
from trader.admin.ctl.preflight.checks import (
    check_auto_add_margin as check_auto_add_margin,
)
from trader.admin.ctl.preflight.checks import (
    check_can_trade as check_can_trade,
)
from trader.admin.ctl.preflight.checks import (
    check_clock as check_clock,
)
from trader.admin.ctl.preflight.checks import (
    check_coinm_flat as check_coinm_flat,
)
from trader.admin.ctl.preflight.checks import (
    check_foreign_state as check_foreign_state,
)
from trader.admin.ctl.preflight.checks import (
    check_key_futures_permission as check_key_futures_permission,
)
from trader.admin.ctl.preflight.checks import (
    check_key_model as check_key_model,
)
from trader.admin.ctl.preflight.checks import (
    check_key_other_trading_permissions as check_key_other_trading_permissions,
)
from trader.admin.ctl.preflight.checks import (
    check_key_trading_scope as check_key_trading_scope,
)
from trader.admin.ctl.preflight.checks import (
    check_key_transfer_flags as check_key_transfer_flags,
)
from trader.admin.ctl.preflight.checks import (
    check_leverage_cap as check_leverage_cap,
)
from trader.admin.ctl.preflight.checks import (
    check_listing as check_listing,
)
from trader.admin.ctl.preflight.checks import (
    check_margin_type as check_margin_type,
)
from trader.admin.ctl.preflight.checks import (
    check_ping_info as check_ping_info,
)
from trader.admin.ctl.preflight.checks import (
    check_ping_time as check_ping_time,
)
from trader.admin.ctl.preflight.checks import (
    check_position_mode as check_position_mode,
)
from trader.admin.ctl.preflight.checks import (
    check_sqlite as check_sqlite,
)
from trader.admin.ctl.preflight.checks import (
    check_status_listing as check_status_listing,
)
from trader.admin.ctl.preflight.checks import (
    cross_check_listing as cross_check_listing,
)
from trader.admin.ctl.preflight.checks import (
    delivery_date as delivery_date,
)
from trader.admin.ctl.preflight.checks import (
    figures_text as figures_text,
)
from trader.admin.ctl.preflight.checks import (
    format_age as format_age,
)
from trader.admin.ctl.preflight.checks import (
    format_decimal as format_decimal,
)
from trader.admin.ctl.preflight.checks import (
    format_utc_ms as format_utc_ms,
)
from trader.admin.ctl.preflight.checks import (
    listed as listed,
)
from trader.admin.ctl.preflight.checks import (
    ns_to_ms as ns_to_ms,
)
from trader.admin.ctl.preflight.checks import (
    proven_offset_ms as proven_offset_ms,
)
from trader.admin.ctl.preflight.checks import (
    recovery_text as recovery_text,
)
from trader.admin.ctl.preflight.checks import (
    unknown_value_texts as unknown_value_texts,
)
from trader.store.grade import SqliteGrade as SqliteGrade
from trader.store.grade import SqliteGradeRecord as SqliteGradeRecord
from trader.sys.preflight.facts import HTTP_FORBIDDEN as HTTP_FORBIDDEN
from trader.sys.preflight.facts import HTTP_UNAUTHORIZED as HTTP_UNAUTHORIZED
from trader.sys.preflight.facts import REFUSAL_HINTS as REFUSAL_HINTS
from trader.sys.preflight.facts import ExchangeFacts as ExchangeFacts
from trader.sys.preflight.facts import ListingSource as ListingSource
from trader.sys.preflight.facts import PublicFacts as PublicFacts
from trader.sys.preflight.facts import ReadFailure as ReadFailure
from trader.sys.preflight.facts import StatusOptions as StatusOptions
from trader.sys.preflight.gather import OP_COIN_M as OP_COIN_M
from trader.sys.preflight.model import MAX_TEXT_CHARS as MAX_TEXT_CHARS
from trader.sys.preflight.model import CheckResult as CheckResult
from trader.sys.preflight.model import CheckStatus as CheckStatus
from trader_domain.clock import NS_PER_MS as NS_PER_MS
from trader_domain.clock import ClockOffsetState as ClockOffsetState
from trader_domain.clock import OffsetEstimate as OffsetEstimate
from trader_domain.clock import OffsetReason as OffsetReason
from trader_domain.clock import utc_datetime_from_ns as utc_datetime_from_ns
from trader_domain.contract_family import ContractFamily as ContractFamily
from trader_domain.exchange_models import ApiRestrictions as ApiRestrictions
from trader_domain.exchange_models import BookTickers as BookTickers
from trader_domain.exchange_models import CoinMOrder as CoinMOrder
from trader_domain.exchange_models import CoinMPosition as CoinMPosition
from trader_domain.exchange_models import ContractType as ContractType
from trader_domain.exchange_models import ExchangeInfo as ExchangeInfo
from trader_domain.exchange_models import MarginType as MarginType
from trader_domain.exchange_models import Position as Position
from trader_domain.exchange_models import SymbolConfig as SymbolConfig
from trader_domain.exchange_models import SymbolStatus as SymbolStatus
from trader_domain.exchange_models import TradingIndicator as TradingIndicator
from trader_domain.key_model import ExchangeKeyModel as ExchangeKeyModel
