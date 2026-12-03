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

from collections import Counter
from collections.abc import Callable, Collection, Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from types import MappingProxyType
from typing import Final

from trader.adapters.base.interface import ReadDiagnostics
from trader.admin.ctl.preflight.facts import (
    HTTP_FORBIDDEN,
    HTTP_UNAUTHORIZED,
    REFUSAL_HINTS,
    ExchangeFacts,
    ListingSource,
    PublicFacts,
    ReadFailure,
    StatusOptions,
)
from trader.admin.ctl.preflight.gather import OP_COIN_M
from trader.admin.ctl.preflight.model import MAX_TEXT_CHARS, CheckResult, CheckStatus
from trader.store.grade import SqliteGrade, SqliteGradeRecord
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

CHECK_CLOCK: Final = "DP-HC05"
CHECK_POSITION_MODE: Final = "BX-DC-13.position_mode"
CHECK_ASSET_MODE: Final = "BX-DC-13.asset_mode"
CHECK_CAN_TRADE: Final = "BX-DC-13.can_trade"
CHECK_MARGIN_TYPE: Final = "BX-DC-13.margin_type"
ANSWER_MARGIN_TYPE: Final = "ISOLATED requirement 2026-10-10"
"""The id of the user answer that voided "margin type must be ISOLATED" (spec/readme-answers.md,
section "The system decides account setup, leverage, currency and symbols, 2026-10-10")."""
CHECK_LEVERAGE_CAP: Final = "BX-DC-13.leverage_cap"
ANSWER_ACCOUNT_SETUP: Final = "Account setup 2026-10-10"
"""The id of the user answer that the program, not the user, sets the leverage per symbol
(spec/readme-answers.md, the same section as ``ANSWER_MARGIN_TYPE``)."""
LEVERAGE_FLAG_SOURCE: Final = "--max-leverage"
"""The source of the caps when the user names one: one cap for every family, and it wins."""
CHECK_AUTO_ADD_MARGIN: Final = "RK-07.auto_add_margin"
CHECK_FOREIGN_STATE: Final = "BX-DC-13.foreign_state"
CHECK_COINM_FLAT: Final = "BX-DC-13.coinm_flat"
CHECK_TRADING_STATUS: Final = "BX-DC-13.api_trading_status"
CHECK_KEY_TRANSFER_FLAGS: Final = "BX-DC-14.no_withdrawal_or_transfer"
CHECK_KEY_TRADING_SCOPE: Final = "BX-DC-14.trading_scope"
CHECK_KEY_FUTURES: Final = "BX-DC-14.futures_permission"
CHECK_KEY_OTHER_TRADING: Final = "BX-DC-14.other_trading_permissions"
CHECK_KEY_MODEL: Final = "BX-DC-14.key_model"
CHECK_SQLITE: Final = "DP-HC01"
CHECK_PING_TIME: Final = "PING.server_time"
CHECK_PING_INFO: Final = "PING.exchange_info"
CHECK_LISTING_LIVE: Final = "BX-FLT-01.listing_live"

MAX_LISTED: Final = 10
"""Most names listed in one line of a report before "and N more". Engineering bound."""
UTC_TEXT_FORMAT: Final = "%Y-%m-%d %H:%M:%S UTC"
"""How a moment is written in a report (the header of the report uses the same text)."""

_MS_PER_SECOND: Final = 1_000
_MS_PER_MINUTE: Final = 60 * _MS_PER_SECOND
_MS_PER_HOUR: Final = 60 * _MS_PER_MINUTE
_TENTHS: Final = 10
BOOK_OLD_AFTER_MINUTES: Final = 10
BOOK_OLD_AFTER_MS: Final = BOOK_OLD_AFTER_MINUTES * _MS_PER_MINUTE
"""A TRADING symbol whose book row is older than this (exchange time minus the row's ``time``) is
counted as information in ``PING.exchange_info``. Never a verdict: a TradFi perpetual is quiet
outside its market hours (2026-10-10: 4 of 789 TRADING symbols, the oldest 37 minutes). Engineering
bound, no document id."""
BOOK_LIVE_WITHIN_MS: Final = _MS_PER_MINUTE
"""The NEWEST row of the whole book must be no older than this (exchange time minus the row's
``time``), or the book is not live and confirms nothing about the listing (UNKNOWN). A live book is
never this quiet: on 2026-10-10 the newest row was stamped after the time read, 470-492 of 791 rows
were within 1 s and 740-745 within 60 s. Engineering bound, no document id."""
_DELIVERY_SEPARATOR: Final = "_"
_DELIVERY_DIGITS: Final = 6
_DELIVERY_YEAR_BASE: Final = 2000
_DELIVERY_YEAR_END: Final = 2
_DELIVERY_MONTH_END: Final = 4
_ELLIPSIS: Final = "..."
_LIST_SEPARATOR: Final = ", "
_LISTING_NAMES_CHARS: Final = 150
"""Most characters of one list of symbol names in ``PING.exchange_info``. A check holds at most
``MAX_TEXT_CHARS``; two lists, their counts and the advice must all fit, so a list is cut by
length as well as by count. Engineering bound, no document id."""
_LISTING_TITLE: Final = "Exchange info is readable and matches the live order books"
_LISTING_REQUIRED: Final = (
    "GET /fapi/v1/exchangeInfo parses with at least one symbol; every TRADING symbol has a row "
    "in GET /fapi/v1/ticker/bookTicker; every live row is listed or an expired delivery contract"
)
_LISTING_SOURCES: Final = ("BX-FLT-01", "BX-ENV-01", "BX-TIME-03", "BX-DC-16", "BX-DC-18")
_HALF: Final = 2
_NO_FAILURE_RECORDED: Final = (
    "no answer and no failure recorded (internal error); treated as unknown"
)

_RV_PROBE_15: Final = "BX-PROBE-15"

_UNRESOLVED_COMPANIONS: Final = frozenset(
    {
        OffsetReason.OFFSET_UNRESOLVED,
        OffsetReason.OFFSET_NEAR_ALARM,
        OffsetReason.UNCERTAINTY_ELEVATED,
        OffsetReason.RESYNC_OVERDUE,
    }
)
"""Reasons that may stand next to OFFSET_UNRESOLVED without being a definite clock failure."""


# --- small helpers -------------------------------------------------------------------------------


def format_decimal(value: Decimal) -> str:
    """A Decimal as plain digits (no exponent), without trailing zeros."""
    text = format(value.normalize(), "f")
    return "0" if text in {"-0", ""} else text


def ns_to_ms(nanoseconds: int) -> int:
    """Nanoseconds to whole milliseconds, rounded half away from zero (integers only)."""
    sign = -1 if nanoseconds < 0 else 1
    return sign * ((abs(nanoseconds) + NS_PER_MS // _HALF) // NS_PER_MS)


def _ms_text(nanoseconds: int | None) -> str:
    """Whole milliseconds as text, or ``?`` when the measurement has no such number."""
    return "?" if nanoseconds is None else str(ns_to_ms(nanoseconds))


def _count_of(count: int, unit: str) -> str:
    return f"{count} {unit}" if count == 1 else f"{count} {unit}s"


def format_age(milliseconds: int) -> str:
    """An age as whole seconds, whole minutes or hours with one decimal ("9.3 hours")."""
    age = max(milliseconds, 0)
    if age < _MS_PER_MINUTE:
        return _count_of(age // _MS_PER_SECOND, "second")
    if age < _MS_PER_HOUR:
        return _count_of(age // _MS_PER_MINUTE, "minute")
    tenths = age * _TENTHS // _MS_PER_HOUR
    return f"{tenths // _TENTHS}.{tenths % _TENTHS} hours"


def format_utc_ms(milliseconds: int) -> str:
    """An exchange time (ms since the epoch) as ``2026-10-10 05:00:00 UTC``.

    A time outside the calendar (an absurd number from the exchange) is shown as the number.
    """
    try:
        return utc_datetime_from_ns(milliseconds * NS_PER_MS).strftime(UTC_TEXT_FORMAT)
    except (OverflowError, ValueError):
        return f"{milliseconds} ms after the epoch"


def unknown_value_texts(diagnostics: ReadDiagnostics) -> list[str]:
    """One ``operation: field=value`` per enumeration value this code did not know (BX-DC-18)."""
    return [f"{item.operation}: {item.field}={item.value}" for item in diagnostics.unknown_values]


def listed(names: list[str] | tuple[str, ...], *, max_chars: int | None = None) -> str:
    """Comma-joined names, at most ``MAX_LISTED``, then "and N more".

    ``max_chars`` also ends the list when the next name would make the shown text longer than
    that (the first name is always shown), so that the count survives names of 64 characters.
    """
    shown: list[str] = []
    length = 0
    for name in names[:MAX_LISTED]:
        length += len(name) + (len(_LIST_SEPARATOR) if shown else 0)
        if max_chars is not None and shown and length > max_chars:
            break
        shown.append(name)
    extra = len(names) - len(shown)
    text = _LIST_SEPARATOR.join(shown)
    return text if extra <= 0 else f"{text} and {extra} more"


def _failure_summary(facts: ExchangeFacts, operation: str) -> str:
    failure = facts.failure(operation)
    return _NO_FAILURE_RECORDED if failure is None else failure.summary


def _unknown(
    check_id: str,
    title: str,
    required: str,
    sources: tuple[str, ...],
    failure: ReadFailure | None,
    *,
    operation: str,
    extra: str = "",
) -> CheckResult:
    reason = _NO_FAILURE_RECORDED if failure is None else failure.summary
    return CheckResult(
        check_id=check_id,
        title=title,
        status=CheckStatus.UNKNOWN,
        observed="not read",
        required=required,
        detail=f"{operation}: {reason}{extra}",
        sources=sources,
    )


def _result(
    check_id: str,
    title: str,
    status: CheckStatus,
    *,
    observed: str,
    required: str,
    detail: str = "",
    sources: tuple[str, ...],
) -> CheckResult:
    return CheckResult(
        check_id=check_id,
        title=title,
        status=status,
        observed=observed,
        required=required,
        detail=detail,
        sources=sources,
    )


# --- clock ---------------------------------------------------------------------------------------


def proven_offset_ms(offset: OffsetEstimate) -> int:
    """The least ``|true offset|`` in whole ms that the measurement proves; 0 when it proves none.

    The true offset lies within ``offset +/- uncertainty``, so once the estimate is further from
    zero than its uncertainty the PC clock is at least ``|offset| - uncertainty`` away from the
    exchange. Rounded down: the figure is a lower bound and must never overstate it.
    """
    if offset.offset_ns is None or offset.uncertainty_ns is None:
        return 0
    return max(abs(offset.offset_ns) - offset.uncertainty_ns, 0) // NS_PER_MS


def _unresolved_cause(offset: OffsetEstimate) -> str:
    """What stands behind OFFSET_UNRESOLVED and what to do, from the proven lower bound.

    Once the measurement proves the PC clock off (``proven_offset_ms`` above zero) the text says so
    and names the fix (BX-TIME-04); "the distance to the exchange" is told only for the part the
    round trip leaves open, and as the whole story only when nothing is proven. A check holds at
    most ``MAX_TEXT_CHARS``, so both texts are short.
    """
    limit = (
        f"The round trip to the exchange ({_ms_text(offset.rtt_ns)} ms at its shortest) leaves "
        f"the offset open to +/-{_ms_text(offset.uncertainty_ns)} ms: the exchange read its clock "
        "somewhere inside it."
    )
    proven = proven_offset_ms(offset)
    if proven <= 0:
        return (
            f"{limit} That is the distance to the exchange; the measurement does not show a fault "
            "of this PC. Repeat; a shorter round trip narrows it."
        )
    return (
        f"The PC clock is at least {proven} ms off the exchange clock. Fix: sync the router's "
        f"clock (RouterOS /system/ntp/client, BX-TIME-04), then repeat. {limit} That part is the "
        "distance to the exchange."
    )


def check_clock(offset: OffsetEstimate | None, failure: ReadFailure | None) -> CheckResult:
    """DP-HC05: the measured clock offset is usable and below the alarm (BX-DC-10, BX-TIME-01).

    Only an estimate in state OK passes. The estimator judges the alarm on offset plus uncertainty,
    so a measurement too coarse to exclude the alarm is UNKNOWN here (never PASS or WARN); a
    definite alarm, a stepped or stale clock is FAIL.
    """
    title = "Clock offset against the exchange"
    required = "state OK (state NO_TRADE blocks new entries; a signed read needs a usable offset)"
    sources = ("DP-HC05", "BX-DC-10", "BX-TIME-01")
    if offset is None:
        return _unknown(
            CHECK_CLOCK, title, required, sources, failure, operation="clock offset round"
        )
    if offset.offset_ns is None or offset.uncertainty_ns is None:
        observed = f"no usable sample (state {offset.state.value})"
    else:
        observed = (
            f"offset {ns_to_ms(offset.offset_ns):+d} ms (exchange minus this PC), "
            f"uncertainty +/-{ns_to_ms(offset.uncertainty_ns)} ms, "
            f"state {offset.state.value}"
        )
    reasons = ", ".join(reason.value for reason in offset.reasons)
    if offset.state is ClockOffsetState.OK:
        return _result(
            CHECK_CLOCK,
            title,
            CheckStatus.PASS,
            observed=observed,
            required=required,
            sources=sources,
        )
    if offset.state is ClockOffsetState.DEGRADED:
        return _result(
            CHECK_CLOCK,
            title,
            CheckStatus.WARN,
            observed=observed,
            required=required,
            detail=f"usable but near a limit or overdue for a new round: {reasons}",
            sources=sources,
        )
    held = set(offset.reasons)
    only_no_sample = held == {OffsetReason.NO_SAMPLE}
    if OffsetReason.OFFSET_UNRESOLVED in held and held <= _UNRESOLVED_COMPANIONS:
        # The estimate is below the alarm, but its uncertainty reaches it: the check cannot say
        # PASS (the clock may be past the alarm) and cannot say FAIL (it may not be).
        worst = _ms_text(offset.max_abs_offset_ns)
        return _result(
            CHECK_CLOCK,
            title,
            CheckStatus.UNKNOWN,
            observed=observed,
            required=required,
            detail=(
                f"{reasons}: the true offset may be as large as {worst} ms (offset plus "
                "uncertainty), which cannot be told apart from the alarm, so entries stay blocked. "
                f"{_unresolved_cause(offset)}"
            ),
            sources=sources,
        )
    return _result(
        CHECK_CLOCK,
        title,
        CheckStatus.UNKNOWN if only_no_sample else CheckStatus.FAIL,
        observed=observed,
        required=required,
        detail=(
            f"the offset could not be measured ({reasons}); fix the network, then repeat"
            if only_no_sample
            else (
                f"{reasons}. Fix: sync the router's clock (RouterOS /system/ntp/client, "
                "BX-TIME-04), repeat"
            )
        ),
        sources=sources,
    )


# --- account configuration ------------------------------------------------------------------------


def check_position_mode(facts: ExchangeFacts) -> CheckResult:
    """BX-DC-13: one-way position mode (INV-14); hedge mode is a FAIL."""
    title = "Position mode is one-way"
    required = "dualSidePosition false (one-way)"
    sources = ("BX-DC-13", "BX-ACC-01", "INV-14")
    config = facts.account_config
    if config is None:
        return _unknown(
            CHECK_POSITION_MODE,
            title,
            required,
            sources,
            facts.failure("account_config"),
            operation="account_config",
        )
    if config.is_one_way:
        return _result(
            CHECK_POSITION_MODE,
            title,
            CheckStatus.PASS,
            observed="one-way",
            required=required,
            sources=sources,
        )
    return _result(
        CHECK_POSITION_MODE,
        title,
        CheckStatus.FAIL,
        observed="hedge mode (dualSidePosition true)",
        required=required,
        detail=(
            "Fix in the Binance app: switch Position Mode to One-way (needs no open order or "
            "position, USD-M and COIN-M share the setting). The program has no tool for it."
        ),
        sources=sources,
    )


def check_asset_mode(facts: ExchangeFacts) -> CheckResult:
    """BX-DC-13: single-asset margin mode; multi-assets mode is a FAIL."""
    title = "Asset mode is single-asset"
    required = "multiAssetsMargin false (single-asset)"
    sources = ("BX-DC-13", "BX-ACC-02", "INV-14")
    config = facts.account_config
    if config is None:
        return _unknown(
            CHECK_ASSET_MODE,
            title,
            required,
            sources,
            facts.failure("account_config"),
            operation="account_config",
        )
    if config.is_single_asset:
        return _result(
            CHECK_ASSET_MODE,
            title,
            CheckStatus.PASS,
            observed="single-asset",
            required=required,
            sources=sources,
        )
    return _result(
        CHECK_ASSET_MODE,
        title,
        CheckStatus.FAIL,
        observed="multi-assets mode (multiAssetsMargin true)",
        required=required,
        detail=(
            "Fix in the Binance app: switch Asset Mode to Single-Asset. Isolated margin and "
            "multi-assets mode exclude each other (BX-ACC-02)."
        ),
        sources=sources,
    )


def check_can_trade(facts: ExchangeFacts) -> CheckResult:
    """BX-DC-13: the account may trade (``canTrade``); false is a FAIL."""
    title = "Account is allowed to trade"
    required = "canTrade true"
    sources = ("BX-DC-13", "BX-ACC-10")
    config = facts.account_config
    if config is None:
        return _unknown(
            CHECK_CAN_TRADE,
            title,
            required,
            sources,
            facts.failure("account_config"),
            operation="account_config",
        )
    if config.can_trade:
        return _result(
            CHECK_CAN_TRADE,
            title,
            CheckStatus.PASS,
            observed="canTrade true",
            required=required,
            sources=sources,
        )
    return _result(
        CHECK_CAN_TRADE,
        title,
        CheckStatus.FAIL,
        observed="canTrade false",
        required=required,
        detail="The exchange reports that this account cannot trade; resolve it at the exchange.",
        sources=sources,
    )


# --- symbol configuration ------------------------------------------------------------------------


def _configs_by_symbol(facts: ExchangeFacts) -> Mapping[str, SymbolConfig] | None:
    if facts.symbol_configs is None:
        return None
    return {config.symbol: config for config in facts.symbol_configs}


def _no_scope(check_id: str, title: str, required: str, sources: tuple[str, ...]) -> CheckResult:
    return _result(
        check_id,
        title,
        CheckStatus.UNKNOWN,
        observed="no symbol in scope",
        required=required,
        detail=(
            "The account uses no symbol and none was named, so there is nothing to read. Name "
            "the symbols the program will trade: exchange status --symbols BTCUSDT,ETHUSDT"
        ),
        sources=sources,
    )


_MARGIN_NAMES_CHARS: Final = 150
"""Most characters of one list in ``BX-DC-13.margin_type``. The check shows up to three lists (the
types read, the symbols not listed, the symbols with a type this code does not know) and a check
holds at most ``MAX_TEXT_CHARS``: three lists of at most this many characters, each with its
"and N more" and label, stay under it. Engineering bound, no document id."""
_MARGIN_INFO_NOTE: Final = (
    "Information only, not a requirement: the program sets the margin type itself in Phase 5, so "
    "CROSSED and ISOLATED both pass and nothing is asked of you."
)
_MARGIN_UNLISTED: Final = (
    "The exchange did not list these symbols in symbolConfig, so their margin type is not known."
)
_MARGIN_FIELD: Final = "symbolConfig.marginType"
"""The field name under which the parser notes a margin type it does not know (BX-DC-18)."""
_MARGIN_UNRECOGNISED: Final = (
    "The exchange sent a margin type this code does not know (BX-DC-18); it is read as UNKNOWN, "
    "never as ISOLATED or CROSSED."
)
_MARGIN_NOTED: Final = "The value is listed under READ NOTES."
_MARGIN_NOT_NOTED: Final = "No read note recorded the value."
_MARGIN_NOT_READ: Final = "A margin type that was not read cannot pass: UNKNOWN is never PASS."


def check_margin_type(facts: ExchangeFacts) -> CheckResult:
    """BX-DC-13.margin_type: the margin type of each symbol in scope, as information only.

    The requirement "ISOLATED on every symbol" is void (answer "ISOLATED requirement 2026-10-10"):
    the program sets margin type and leverage itself in Phase 5, so CROSSED and ISOLATED are both
    PASS and the text never asks the user to change anything at the exchange. What is still
    judged is whether the type was READ. A symbol the exchange did not list, or whose type is
    outside the known enumeration (the value is then a read note, BX-DC-18), is UNKNOWN, never
    PASS; so is a ``symbolConfig`` read that failed or a scope with no symbol.
    """
    title = "Margin type of the symbols in scope (information)"
    required = "the margin type of every symbol in scope can be read (no value is required)"
    sources = ("BX-DC-13", "BX-ACC-03", ANSWER_MARGIN_TYPE)
    scope = facts.margin_scope
    if not scope:
        return _no_scope(CHECK_MARGIN_TYPE, title, required, sources)
    by_symbol = _configs_by_symbol(facts)
    if by_symbol is None:
        return _unknown(
            CHECK_MARGIN_TYPE,
            title,
            required,
            sources,
            facts.failure("symbol_config"),
            operation="symbol_config",
        )
    read = [
        f"{s} {by_symbol[s].margin_type.value}"
        for s in scope
        if s in by_symbol and by_symbol[s].margin_type is not MarginType.UNKNOWN
    ]
    unlisted = [s for s in scope if s not in by_symbol]
    unrecognised = [
        s for s in scope if s in by_symbol and by_symbol[s].margin_type is MarginType.UNKNOWN
    ]
    if not unlisted and not unrecognised:
        return _result(
            CHECK_MARGIN_TYPE,
            title,
            CheckStatus.PASS,
            observed=listed(read, max_chars=_MARGIN_NAMES_CHARS),
            required=required,
            detail=_MARGIN_INFO_NOTE,
            sources=sources,
        )
    parts = [listed(read, max_chars=_MARGIN_NAMES_CHARS)] if read else []
    reasons = []
    if unlisted:
        parts.append(
            f"not listed by the exchange: {listed(unlisted, max_chars=_MARGIN_NAMES_CHARS)}"
        )
        reasons.append(_MARGIN_UNLISTED)
    if unrecognised:
        parts.append(f"type not recognised: {listed(unrecognised, max_chars=_MARGIN_NAMES_CHARS)}")
        noted = any(item.field == _MARGIN_FIELD for item in facts.diagnostics.unknown_values)
        reasons.append(f"{_MARGIN_UNRECOGNISED} {_MARGIN_NOTED if noted else _MARGIN_NOT_NOTED}")
    return _result(
        CHECK_MARGIN_TYPE,
        title,
        CheckStatus.UNKNOWN,
        observed="; ".join(parts),
        required=required,
        detail=" ".join((*reasons, _MARGIN_NOT_READ)),
        sources=sources,
    )


@dataclass(frozen=True, slots=True)
class LeverageCaps:
    """The leverage caps an open position is judged against (BX-DC-13; P4 R13, decision D11).

    The cap of a contract family is min(``global_cap``, the family's entry of ``family_caps``); a
    family without an entry has the global cap alone. ``source`` names where the numbers come
    from and is printed with them: the limit set, or ``LEVERAGE_FLAG_SOURCE`` (``flag``).
    """

    global_cap: int
    family_caps: Mapping[ContractFamily, int]
    source: str

    def __post_init__(self) -> None:
        """Refuse a cap that is not a whole number of at least 1, and freeze the family caps."""
        caps = dict(self.family_caps)
        if (
            type(self.global_cap) is not int
            or self.global_cap < 1
            or type(self.source) is not str
            or not self.source
            or any(type(family) is not ContractFamily or not family.is_known for family in caps)
            or any(type(cap) is not int or cap < 1 for cap in caps.values())
        ):
            raise ValueError("leverage caps are whole numbers of at least 1 for known families")
        object.__setattr__(self, "family_caps", MappingProxyType(caps))

    @classmethod
    def flag(cls, cap: int) -> "LeverageCaps":
        """The user's ``--max-leverage``: one cap for every family."""
        return cls(global_cap=cap, family_caps={}, source=LEVERAGE_FLAG_SOURCE)

    def bounds(self, family: ContractFamily) -> tuple[int, int]:
        """The least and the greatest cap a position of ``family`` can have.

        Both are min(global cap, family cap) for a known family. For ``UNKNOWN`` they are the
        tightest cap of any family and the global cap: a leverage at or below the first is
        within whatever the family is, one above the second is above it.
        """
        if family.is_known:
            cap = min(self.global_cap, self.family_caps.get(family, self.global_cap))
            return cap, cap
        return min((self.global_cap, *self.family_caps.values())), self.global_cap

    def text(self) -> str:
        """The caps as the report prints them."""
        if not self.family_caps:
            return f"{self.global_cap}x"
        caps = _LIST_SEPARATOR.join(
            f"{family.value} {self.bounds(family)[0]}x" for family in self.family_caps
        )
        return f"{caps} (global {self.global_cap}x)"


_USD_M_FAMILIES: Final = MappingProxyType(
    {
        ContractType.PERPETUAL: ContractFamily.CRYPTO_PERPETUAL,
        ContractType.TRADIFI_PERPETUAL: ContractFamily.TRADIFI_PERPETUAL,
        ContractType.CURRENT_QUARTER: ContractFamily.QUARTERLY_DELIVERY,
        ContractType.NEXT_QUARTER: ContractFamily.QUARTERLY_DELIVERY,
    }
)
"""The family of a USD-M contract from its ``contractType`` alone (the USD-M rows of
``trader_domain.contract_family``). It approximates ``classify_contract``, which also needs an
underlying the family admits: the listing read by the status run (``InstrumentSpec``) carries no
``underlyingType``, so the check says that its family comes from the type alone
(``_FAMILY_BY_TYPE``). The two differ only on rows ``classify_contract`` calls UNKNOWN: a perpetual
or a quarterly on an underlying it does not admit (none listed: LIVE 2026-10-10 lists perpetuals on
COIN and INDEX only and quarterlies on coins only) takes the crypto cap here instead of the UNKNOWN
band, and a TradFi type on a coin takes the TradFi cap, the tighter one. Every other type is
UNKNOWN."""
_FAMILY_BY_TYPE: Final = "; the family from the listing's contractType alone"
"""Appended to the required text whenever a family cap takes part (see ``_USD_M_FAMILIES``)."""
_LEVERAGE_NAMES_CHARS: Final = 200
"""Most characters of one list in ``BX-DC-13.leverage_cap``. The observed text holds at most two
lists, each with its label and "and N more", and a check holds at most ``MAX_TEXT_CHARS``.
Engineering bound, no document id."""
_LEVERAGE_FLAT_NOTE: Final = (
    "Only open positions are judged. A flat symbol's leverage is information: the program sets "
    "a symbol's leverage itself, and only while it is flat (Phase 5), so nothing is asked of you."
)
_LEVERAGE_ABOVE_NOTE: Final = (
    "An open position runs above its cap. It is foreign (BX-DC-13.foreign_state): reported and "
    "never touched (RD-Q-30); the program changes a symbol's leverage only while it is flat "
    "(Phase 5). A flat symbol's leverage is information only."
)
_LEVERAGE_NOT_JUDGED: Final = (
    "A position that may be open and cannot be judged is UNKNOWN, never a pass."
)


def _family_of(facts: ExchangeFacts, symbol: str) -> ContractFamily:
    """The family of ``symbol`` from the listing read in this run; UNKNOWN when it says none."""
    spec = None if facts.exchange_info is None else facts.exchange_info.spec(symbol)
    if spec is None:
        return ContractFamily.UNKNOWN
    return _USD_M_FAMILIES.get(spec.contract_type, ContractFamily.UNKNOWN)


@dataclass(frozen=True, slots=True)
class _LeverageSeen:
    """The symbols in scope, sorted by what the leverage check can say about each."""

    above: list[str]
    within: list[str]
    unjudged: list[str]
    flat: list[str]


def _leverage_seen(facts: ExchangeFacts, caps: LeverageCaps) -> _LeverageSeen:
    """Sort each symbol in scope: flat (information only), or open and above, within or unjudged.

    A symbol whose positions were not read is "maybe open": within when its leverage is at or below
    every cap it can have, unjudged otherwise (never above: that needs an open position).
    """
    by_symbol = _configs_by_symbol(facts)
    unread = "not read" if by_symbol is None else "not reported"
    opened = None if facts.positions is None else {p.symbol for p in facts.positions if p.is_open}
    seen = _LeverageSeen(above=[], within=[], unjudged=[], flat=[])
    for symbol in facts.margin_scope:
        config = None if by_symbol is None else by_symbol.get(symbol)
        is_open = None if opened is None else symbol in opened
        item = f"{symbol} leverage {unread}" if config is None else f"{symbol} {config.leverage}x"
        if is_open is False:
            seen.flat.append(item)
        elif config is None:
            seen.unjudged.append(item)
        else:
            low, high = caps.bounds(_family_of(facts, symbol))
            if config.leverage <= low:
                seen.within.append(f"{item} (cap {low}x)")
            elif config.leverage > high and is_open:
                seen.above.append(f"{item} (cap {high}x)")
            elif config.leverage > high:
                seen.unjudged.append(f"{item} above the cap {high}x, open or flat not read")
            else:
                seen.unjudged.append(f"{item}, family not known (cap {low}x to {high}x)")
    return seen


def _leverage_unknown_detail(facts: ExchangeFacts, *, configs_read: bool) -> str:
    """Why some positions were not judged: the failed reads, then the rule."""
    reasons = [
        f"{operation}: {_failure_summary(facts, operation)}."
        for operation, missing in (
            ("positions", facts.positions is None),
            ("symbol_config", not configs_read),
            ("exchange_info", facts.exchange_info is None),
        )
        if missing
    ]
    return " ".join((*reasons, _LEVERAGE_NOT_JUDGED))


def check_leverage_cap(facts: ExchangeFacts, caps: LeverageCaps | None) -> CheckResult:
    """BX-DC-13: no OPEN position in scope runs above its leverage cap (P4 R13, decision D11).

    An open position is judged against min(global cap, family cap) of its contract family
    (``LeverageCaps.bounds``; the family comes from the ``contractType`` of the listing read in
    this run, ``_USD_M_FAMILIES``): FAIL only when it is above. The leverage of a flat symbol is
    information and never a verdict, and no text asks the user to change a setting: the program
    sets a symbol's leverage itself, and only while it is flat (answer "Account setup
    2026-10-10"; the writes are Phase 5).

    UNKNOWN, never a pass (F2): no caps, no symbol in scope, or a symbol that may be open and
    cannot be judged (the positions or its leverage were not read, or its family is not known and
    the leverage lies between the tightest and the global cap).
    """
    title = "Leverage of the open positions is within the cap"
    sources = ("BX-DC-13", "BX-ACC-04", "RK-L09", ANSWER_ACCOUNT_SETUP)
    if caps is None:
        return _result(
            CHECK_LEVERAGE_CAP,
            title,
            CheckStatus.UNKNOWN,
            observed="no cap configured; the leverage is not judged",
            required="every open position at most its cap (a Risk limit, RK-L09)",
            detail=(
                "No cap was handed to this report (exchange status takes the caps from the limit "
                "set, and hands none when they cannot be read), so the leverage shown is not "
                "judged. Pass --max-leverage N to judge it. UNKNOWN is never a pass."
            ),
            sources=sources,
        )
    required = f"every open position at most its cap ({caps.source}): {caps.text()}"
    if caps.family_caps:
        required += _FAMILY_BY_TYPE
    if not facts.margin_scope:
        return _no_scope(CHECK_LEVERAGE_CAP, title, required, sources)
    seen = _leverage_seen(facts, caps)
    if seen.above:
        status, detail, names = CheckStatus.FAIL, _LEVERAGE_ABOVE_NOTE, seen.above
        label = "open above the cap"
    elif seen.unjudged:
        detail = _leverage_unknown_detail(facts, configs_read=facts.symbol_configs is not None)
        status, label, names = CheckStatus.UNKNOWN, "not judged", seen.unjudged
    else:
        status, detail, names = CheckStatus.PASS, _LEVERAGE_FLAT_NOTE, seen.within
        label = "open within the cap"
        if facts.positions is None:
            label = "open or flat not read, within the cap"
    shown = f"{label}: {listed(names, max_chars=_LEVERAGE_NAMES_CHARS)}"
    parts = [shown if names else "no open position"]
    if seen.flat:
        parts.append(f"flat (information): {listed(seen.flat, max_chars=_LEVERAGE_NAMES_CHARS)}")
    return _result(
        CHECK_LEVERAGE_CAP,
        title,
        status,
        observed="; ".join(parts),
        required=required,
        detail=detail,
        sources=sources,
    )


def check_auto_add_margin(facts: ExchangeFacts) -> CheckResult:
    """RK-07: ``isAutoAddMargin`` is off on every symbol in scope (the effect is RV)."""
    title = "Auto-add margin is off on the symbols in scope"
    required = "isAutoAddMargin false"
    sources = ("RK-07", "BX-ACC-03")
    if not facts.margin_scope:
        return _no_scope(CHECK_AUTO_ADD_MARGIN, title, required, sources)
    by_symbol = _configs_by_symbol(facts)
    if by_symbol is None:
        return _unknown(
            CHECK_AUTO_ADD_MARGIN,
            title,
            required,
            sources,
            facts.failure("symbol_config"),
            operation="symbol_config",
        )
    on = [s for s in facts.margin_scope if s in by_symbol and by_symbol[s].is_auto_add_margin]
    unsaid = [
        s
        for s in facts.margin_scope
        if s not in by_symbol or by_symbol[s].is_auto_add_margin is None
    ]
    if on:
        return _result(
            CHECK_AUTO_ADD_MARGIN,
            title,
            CheckStatus.FAIL,
            observed=f"auto-add margin ON: {listed(on)}",
            required=required,
            detail="Turn auto-add margin off in the Binance app; the program has no tool for it.",
            sources=sources,
        )
    if unsaid:
        return _result(
            CHECK_AUTO_ADD_MARGIN,
            title,
            CheckStatus.UNKNOWN,
            observed=f"not reported for: {listed(unsaid)}",
            required=required,
            detail="The exchange did not send isAutoAddMargin for these symbols.",
            sources=sources,
        )
    return _result(
        CHECK_AUTO_ADD_MARGIN,
        title,
        CheckStatus.PASS,
        observed="off",
        required=required,
        sources=sources,
    )


# --- foreign orders and positions ------------------------------------------------------------


def _position_text(position: Position) -> str:
    size = format_decimal(abs(position.position_amount))
    return f"{position.symbol} {position.direction.value} {size}"


def _order_counts(facts: ExchangeFacts) -> tuple[Counter[str], Counter[str]]:
    working = facts.working_orders
    if working is None:
        return Counter(), Counter()
    return (
        Counter(order.symbol for order in working.normal),
        Counter(algo.symbol for algo in working.algo),
    )


def check_foreign_state(facts: ExchangeFacts, options: StatusOptions) -> CheckResult:
    """BX-DC-13, RD-Q-30: no position and no working order (either store) in the traded scope."""
    title = "No foreign orders or positions on the traded symbols"
    required = "no open position and no working order (normal or algo) in the traded scope"
    sources = ("BX-DC-13", "RD-Q-30", "BX-DC-06")
    missing = [
        operation
        for operation, value in (
            ("positions", facts.positions),
            ("open_orders", facts.working_orders),
        )
        if value is None
    ]
    if missing:
        reasons = "; ".join(f"{op}: {_failure_summary(facts, op)}" for op in missing)
        return _result(
            CHECK_FOREIGN_STATE,
            title,
            CheckStatus.UNKNOWN,
            observed="not read: " + ", ".join(missing),
            required=required,
            detail=f"{reasons}. A failed read is never read as 'none there' (BX-DC-06).",
            sources=sources,
        )
    traded = set(options.symbols)

    def in_scope(symbol: str) -> bool:
        return not traded or symbol in traded

    positions = [p for p in facts.positions or () if p.is_open]
    normal, algo = _order_counts(facts)
    scoped_positions = [p for p in positions if in_scope(p.symbol)]
    scoped_orders = sorted(s for s in (set(normal) | set(algo)) if in_scope(s))
    outside = sorted(
        {p.symbol for p in positions if not in_scope(p.symbol)}
        | {s for s in (set(normal) | set(algo)) if not in_scope(s)}
    )
    where = "the account" if not traded else listed(sorted(traded))
    if not scoped_positions and not scoped_orders:
        note = (
            f"Outside the traded scope, reported and never touched: {listed(outside)}."
            if outside
            else ""
        )
        return _result(
            CHECK_FOREIGN_STATE,
            title,
            CheckStatus.PASS,
            observed=f"none on {where} (both order stores read)",
            required=required,
            detail=note,
            sources=sources,
        )
    parts = []
    if scoped_positions:
        parts.append("positions: " + listed([_position_text(p) for p in scoped_positions]))
    if scoped_orders:
        parts.append(
            "working orders: "
            + listed([f"{s} normal {normal[s]} algo {algo[s]}" for s in scoped_orders])
        )
    return _result(
        CHECK_FOREIGN_STATE,
        title,
        CheckStatus.FAIL,
        observed="; ".join(parts),
        required=required,
        detail=(
            "Phase 2 places no order, so these are foreign. They are frozen, reported and never "
            "touched (RD-Q-30); close them yourself at the exchange, then repeat."
        ),
        sources=sources,
    )


# --- the COIN-M side (BX-DC-13, BX-ACC-01) ---------------------------------------------------
#
# USD-M and COIN-M share the position mode, one IP weight pool and one order pool (binance.md fact
# 9), so BX-DC-13 wants the COIN-M side flat. The facts come from ``BinanceAdapter.coin_m_holdings``
# (two signed GETs on the COIN-M host). Only a read that succeeded and found nothing is PASS.

_COINM_TITLE: Final = "COIN-M side is flat"
_COINM_REQUIRED: Final = "no COIN-M position and no COIN-M working order (position mode is shared)"
_COINM_SOURCES: Final = ("BX-DC-13", "BX-ACC-01", "RD-Q-30", "BX-PROBE-23")
_COINM_NAMES_CHARS: Final = 150
"""Most characters of one list in ``BX-DC-13.coinm_flat``. The observed text holds two lists (the
positions and the orders), each with its label, and a check holds at most ``MAX_TEXT_CHARS``.
Engineering bound, no document id."""
_COINM_FLAT_NOTE: Final = (
    "Read with openOrders (no symbol) and positionRisk on the COIN-M host. The edge of this read: "
    "positionRisk lists the TRADING contracts, so a position on a contract in settlement would "
    "not show; and the exchange's page does not say in so many words that openOrders without a "
    "symbol means every symbol (BX-PROBE-23)."
)
_COINM_FAIL_ADVICE: Final = (
    "Position mode is shared between USD-M and COIN-M (BX-ACC-01), so this side is part of the "
    "account the program works in. The program does not trade COIN-M and will not until this side "
    "is flat or you say otherwise; it never touches these (RD-Q-30). Close them yourself in the "
    "Binance app, then repeat."
)
_COINM_UNKNOWN_ASKED: Final = (
    " Whether the key's Enable Futures permission covers COIN-M is answered by this very read "
    "(BX-PROBE-23): a refusal or an error here means the answer could not be shown."
)
_COINM_UNKNOWN_NOT_ASKED: Final = (
    " The COIN-M read was not made, so nothing is known about COIN-M or about whether the key may "
    "read it (BX-PROBE-23)."
)
_COINM_UNKNOWN_ADVICE: Final = (
    " A failed read is never 'flat' (BX-DC-06): look at COIN-M in the Binance app, where positions "
    "and open orders must be empty (RD-Q-30), then repeat."
)
_COINM_STATUS_HINTS: Final = MappingProxyType(
    {
        HTTP_UNAUTHORIZED: "HTTP 401: the host did not accept the key; it may not be allowed on "
        "the COIN-M host",
        HTTP_FORBIDDEN: "HTTP 403: a permission refusal, or the exchange's WAF limit (BX-ERR-01); "
        "this read cannot tell them apart",
    }
)
"""What an HTTP status without an error code usually means on the COIN-M read (a pointer, not a
diagnosis, like ``REFUSAL_HINTS``)."""


def _coin_m_position_text(position: CoinMPosition) -> str:
    """``BTCUSD_PERP BOTH -3``: the symbol, the side the exchange gave and its signed quantity."""
    amount = format_decimal(position.position_amount)
    return f"{position.symbol} {position.position_side.value} {amount}"


def _coin_m_order_texts(orders: tuple[CoinMOrder, ...]) -> list[str]:
    """One ``BTCUSD_PERP 2`` per symbol with working orders, in symbol order."""
    counts = Counter(order.symbol for order in orders)
    return [f"{symbol} {counts[symbol]}" for symbol in sorted(counts)]


def _coin_m_unknown_detail(failure: ReadFailure | None) -> str:
    """Why the COIN-M side is not known: the failure, what it may mean, what to do."""
    reason = _NO_FAILURE_RECORDED if failure is None else failure.summary
    asked = failure is not None and failure.attempted
    hint = ""
    if failure is not None and failure.outcome is not None:
        code = failure.exchange_code
        status = failure.outcome.http_status
        said = REFUSAL_HINTS.get(code) if code is not None else None
        if said is None and status is not None:
            said = _COINM_STATUS_HINTS.get(status)
        hint = "" if said is None else f" Usually: {said}."
    return _clip(
        f"{OP_COIN_M}: {reason}.{hint}"
        f"{_COINM_UNKNOWN_ASKED if asked else _COINM_UNKNOWN_NOT_ASKED}{_COINM_UNKNOWN_ADVICE}"
    )


def check_coinm_flat(facts: ExchangeFacts) -> CheckResult:
    """BX-DC-13, RD-Q-30: the COIN-M side holds no position and no working order.

    * PASS: the COIN-M read succeeded and every position row has quantity zero (an empty array
      too) and no order works. A one-way account has BOTH rows; a hedge-mode account has BOTH, LONG
      and SHORT rows, and each is judged by its own quantity.
    * FAIL: some position row has a quantity, or some order works. The symbols are listed, and the
      text says that position mode is shared and that the program does not trade COIN-M until the
      side is flat or the user says otherwise.
    * UNKNOWN: the read failed, was refused (the key may not be allowed on the COIN-M host: HTTP
      401/403, a permission code), was not made, or had a shape this code does not understand. A
      failed read is never "flat" (BX-DC-06). The text says that the question of the key's COIN-M
      permission is answered by this very read, and the probe BX-PROBE-23 records the answer.
    """
    holdings = facts.coin_m
    if holdings is None:
        return _result(
            CHECK_COINM_FLAT,
            _COINM_TITLE,
            CheckStatus.UNKNOWN,
            observed="not read",
            required=_COINM_REQUIRED,
            detail=_coin_m_unknown_detail(facts.failure(OP_COIN_M)),
            sources=_COINM_SOURCES,
        )
    held = holdings.held_positions
    if holdings.is_flat:
        return _result(
            CHECK_COINM_FLAT,
            _COINM_TITLE,
            CheckStatus.PASS,
            observed=(
                f"{_count_of(len(holdings.positions), 'position row')}, none with a quantity; "
                "no working order"
            ),
            required=_COINM_REQUIRED,
            detail=_COINM_FLAT_NOTE,
            sources=_COINM_SOURCES,
        )
    parts = []
    if held:
        shown = listed([_coin_m_position_text(p) for p in held], max_chars=_COINM_NAMES_CHARS)
        parts.append(f"positions: {shown}")
    if holdings.working_orders:
        orders = listed(_coin_m_order_texts(holdings.working_orders), max_chars=_COINM_NAMES_CHARS)
        parts.append(f"working orders: {orders}")
    return _result(
        CHECK_COINM_FLAT,
        _COINM_TITLE,
        CheckStatus.FAIL,
        observed="; ".join(parts),
        required=_COINM_REQUIRED,
        detail=_COINM_FAIL_ADVICE,
        sources=_COINM_SOURCES,
    )


# --- trading restrictions of the exchange (apiTradingStatus) ---------------------------------

_TRADING_STATUS_TITLE: Final = "apiTradingStatus shows no lock"
_TRADING_STATUS_REQUIRED: Final = (
    "apiTradingStatus reports no locked entry and no planned recovery time still ahead"
)
_TRADING_STATUS_SOURCES: Final = ("BX-DC-13", "BX-ACC-10")
_TRADING_STATUS_NAMES_CHARS: Final = 300
"""Most characters of the list of blocking entries in ``BX-DC-13.api_trading_status``. One entry
is at most about 280 characters (a 64-character symbol, a 128-character indicator name and the
words), the observed text holds one list, and a check holds at most ``MAX_TEXT_CHARS``.
Engineering bound, no document id."""
_TRADING_STATUS_UNREAD: Final = (
    " A failed read is never read as 'no lock': look at the account in the Binance app."
)
_TRADING_STATUS_ADVICE: Final = (
    "Nothing in this program can lift or shorten it. Look at the account in the Binance app, "
    "then repeat once the exchange has lifted it."
)


def recovery_text(entry: TradingIndicator, now_ms: int) -> str:
    """When the exchange plans to lift the block of ``entry``, judged at ``now_ms``."""
    recover = entry.planned_recover_time_ms
    if recover is None:
        return "no recovery time given"
    if entry.recovery_pending(now_ms):
        return f"recovers {format_utc_ms(recover)}"
    return f"planned recovery {format_utc_ms(recover)} has passed"


def figures_text(entry: TradingIndicator) -> str:
    """``value 0.05, trigger 0.995``, or an empty text when the exchange gave no pair."""
    if entry.value is None or entry.trigger_value is None:
        return ""
    return f"value {format_decimal(entry.value)}, trigger {format_decimal(entry.trigger_value)}"


def _indicator_text(entry: TradingIndicator, now_ms: int) -> str:
    """``BTCUSDT UFR locked, recovers 2026-10-10 05:00:00 UTC (value 0.05, trigger 0.995)``."""
    state = "locked" if entry.is_locked else "not locked"
    figures = figures_text(entry)
    shown = f" ({figures})" if figures else ""
    return f"{entry.scope} {entry.indicator} {state}, {recovery_text(entry, now_ms)}{shown}"


def _blocked_until(blocking: Sequence[TradingIndicator], now_ms: int) -> str:
    """The sentence that says until when the exchange blocks trading, from the blocking entries."""
    ahead = [
        entry.planned_recover_time_ms
        for entry in blocking
        if entry.planned_recover_time_ms is not None and entry.recovery_pending(now_ms)
    ]
    open_ended = any(not entry.recovery_pending(now_ms) for entry in blocking)
    if not ahead:
        return (
            "Trading is blocked by the exchange, and no recovery time ahead of now is given, so "
            "it stays blocked until the exchange lifts the lock."
        )
    latest = format_utc_ms(max(ahead))
    if open_ended:
        return (
            "Trading is blocked by the exchange until the planned recovery times (the latest is "
            f"{latest}); an entry that is locked with no recovery time ahead stays blocked until "
            "the exchange lifts it."
        )
    return f"Trading is blocked by the exchange until the planned recovery time ({latest})."


def check_api_trading_status(facts: ExchangeFacts) -> CheckResult:
    """BX-DC-13: ``apiTradingStatus`` shows no lock and no cooling-off.

    * PASS: the read succeeded and no entry is locked and none has a planned recovery time still
      ahead of the read (an empty ``indicators`` object passes: that is what the exchange said).
    * FAIL: some entry has ``isLocked`` true, or a planned recovery time ahead of the read, even
      when it is not locked. Every blocking entry is named with its symbol (or ``ACCOUNT``), its
      indicator and its planned recovery time, and the text says that the exchange blocks trading
      until then.
    * UNKNOWN: the read failed, was not attempted, or had a shape this code does not understand
      (a failed read is never "no lock", BX-DC-06).

    "Ahead" is judged in exchange time at the moment the read completed (``as_of_utc_ns`` of the
    model, the host clock corrected by the measured offset): a recovery time equal to that moment
    has passed.
    """
    status = facts.trading_status
    if status is None:
        return _unknown(
            CHECK_TRADING_STATUS,
            _TRADING_STATUS_TITLE,
            _TRADING_STATUS_REQUIRED,
            _TRADING_STATUS_SOURCES,
            facts.failure("api_trading_status"),
            operation="api_trading_status",
            extra=_TRADING_STATUS_UNREAD,
        )
    now_ms = status.as_of_ms
    blocking = status.blocking()
    total = len(status.indicators)
    if not blocking:
        return _result(
            CHECK_TRADING_STATUS,
            _TRADING_STATUS_TITLE,
            CheckStatus.PASS,
            observed=(
                "the exchange reports no indicator"
                if total == 0
                else f"{_count_of(total, 'indicator')}, none locked, no recovery time ahead"
            ),
            required=_TRADING_STATUS_REQUIRED,
            sources=_TRADING_STATUS_SOURCES,
        )
    names = [_indicator_text(entry, now_ms) for entry in blocking]
    return _result(
        CHECK_TRADING_STATUS,
        _TRADING_STATUS_TITLE,
        CheckStatus.FAIL,
        observed=_clip(
            f"{len(blocking)} of {_count_of(total, 'indicator')} block trading: "
            f"{listed(names, max_chars=_TRADING_STATUS_NAMES_CHARS)}"
        ),
        required=_TRADING_STATUS_REQUIRED,
        detail=_clip(f"{_blocked_until(blocking, now_ms)} {_TRADING_STATUS_ADVICE}"),
        sources=_TRADING_STATUS_SOURCES,
    )


# --- API key restrictions -------------------------------------------------------------------------
#
# Four checks read the flags of ``GET /sapi/v1/account/apiRestrictions`` (BX-SEC-05) and a fifth
# states the key model. Every flag has a STANCE per key model: the verdict when the exchange says
# true, the verdict when it says false and the verdict when it says nothing. ``_STANCES`` is the
# whole matrix. A flag of the core set that the exchange did not send is UNKNOWN under every model,
# whatever the stance, and a held permission is a WARN, never a silent PASS. Only the two flags
# outside the core set (``enableVanillaOptions``, ``enableFixApiTrade``) may be unsaid without an
# UNKNOWN: that is an information note.

ANSWER_KEY_MODEL: Final = "Key model 2026-10-10"
"""The id of the user answer that recorded the single-key models (spec/readme-answers.md)."""

_ONLY_EXPLICIT_FALSE: Final = (
    "Only an explicit false passes; a flag the exchange did not send is not 'off'."
)
_TRANSFER_FAIL_DETAIL: Final = (
    "Remove the permission at the exchange (API Management) before any use. The program never "
    "changes it. accountConfig.canWithdraw is not evidence (BX-SEC-06)."
)
_TRANSFER_CLEAN_DETAIL: Final = (
    "As the exchange reports them; the field semantics are not independently proven."
)
_SCOPE_FAIL_DETAIL: Final = "Remove these permissions at the exchange (API Management)."
_FUTURES_FAIL_DETAIL_SEPARATE: Final = (
    "A key with the futures permission could place futures orders; this program cannot send one "
    "(live lock), but a read key must not be able to. Remove 'Enable Futures' at the exchange "
    "(API Management), then repeat. If reads stop working without it (-2015), report that as the "
    "answer to BX-PROBE-15 instead of leaving the permission on."
)
_OTHER_TRADING_FAIL_DETAIL: Final = (
    "Remove these permissions at the exchange (API Management): this software has no code for "
    "them, and this key model allows no trading permission beyond the ones it names."
)


@dataclass(frozen=True, slots=True)
class _Stance:
    """The verdict of one flag under one key model: when the exchange says true, false or nothing.

    ``unsaid`` is the verdict when the exchange did not send the flag. It is UNKNOWN for every flag
    of the core set (a flag that was not sent is never "off"); a flag outside the core set may use
    PASS there, which is an information note and not a judgement.
    """

    on: CheckStatus
    off: CheckStatus
    unsaid: CheckStatus = CheckStatus.UNKNOWN


_MUST_BE_OFF: Final = _Stance(on=CheckStatus.FAIL, off=CheckStatus.PASS)
"""Withdrawals, internal transfer, portfolio margin (every model); everything under the READ key."""
_HELD: Final = _Stance(on=CheckStatus.WARN, off=CheckStatus.PASS)
"""SINGLE_KEY_FULL_TRADING: held by the user's decision. ON is a WARN; OFF is information."""
_EXPECTED_ON: Final = _Stance(on=CheckStatus.PASS, off=CheckStatus.WARN)
"""SINGLE_KEY_FUTURES, ``enableFutures``: the one key trades futures, so ON is expected."""
_FUTURES_NEEDED: Final = _Stance(on=CheckStatus.WARN, off=CheckStatus.WARN)
"""SINGLE_KEY_FULL_TRADING, ``enableFutures``: ON is held by the user's decision (a WARN, like every
held permission) and OFF is a WARN too: the product trades futures only."""
_OFF_IF_SENT: Final = _Stance(on=CheckStatus.FAIL, off=CheckStatus.PASS, unsaid=CheckStatus.PASS)
"""``enableVanillaOptions`` and ``enableFixApiTrade`` under SEPARATE_READ_TRADE and
SINGLE_KEY_FUTURES: other trading permissions must be off. Outside the core set, so an unsaid flag
is a note."""
_UNDECIDED: Final = _Stance(on=CheckStatus.WARN, off=CheckStatus.PASS, unsaid=CheckStatus.PASS)
"""The same two flags under SINGLE_KEY_FULL_TRADING: no decision of the user names them and this
software has no code for them, so ON is a WARN (to be seen and decided) and OFF is information."""


@dataclass(frozen=True, slots=True)
class _Flag:
    """One field of ``ApiRestrictions``: how the exchange spells it, what it lets a key do."""

    name: str
    capability: str
    read: Callable[[ApiRestrictions], bool | None]


_WITHDRAWALS: Final = _Flag("enableWithdrawals", "withdraw funds", lambda r: r.enable_withdrawals)
_INTERNAL_TRANSFER: Final = _Flag(
    "enableInternalTransfer", "make internal transfers", lambda r: r.enable_internal_transfer
)
_UNIVERSAL_TRANSFER: Final = _Flag(
    "permitsUniversalTransfer", "make universal transfers", lambda r: r.permits_universal_transfer
)
_SPOT_AND_MARGIN: Final = _Flag(
    "enableSpotAndMarginTrading",
    "trade spot and margin",
    lambda r: r.enable_spot_and_margin_trading,
)
_MARGIN: Final = _Flag("enableMargin", "use margin", lambda r: r.enable_margin)
_PORTFOLIO_MARGIN: Final = _Flag(
    "enablePortfolioMarginTrading",
    "trade on a portfolio margin account",
    lambda r: r.enable_portfolio_margin_trading,
)
_FUTURES: Final = _Flag("enableFutures", "place futures orders", lambda r: r.enable_futures)
_VANILLA_OPTIONS: Final = _Flag(
    "enableVanillaOptions", "trade vanilla options", lambda r: r.enable_vanilla_options
)
_FIX_API_TRADE: Final = _Flag(
    "enableFixApiTrade", "trade through the FIX API", lambda r: r.enable_fix_api_trade
)

_TRANSFER_FLAGS: Final = (_WITHDRAWALS, _INTERNAL_TRANSFER, _UNIVERSAL_TRANSFER)
_SCOPE_FLAGS: Final = (_SPOT_AND_MARGIN, _MARGIN, _PORTFOLIO_MARGIN)
_FUTURES_FLAGS: Final = (_FUTURES,)
_OTHER_TRADING_FLAGS: Final = (_VANILLA_OPTIONS, _FIX_API_TRADE)


def _stances(*, held: _Stance, futures: _Stance, other: _Stance) -> Mapping[_Flag, _Stance]:
    """The stance of every flag for a model; the first three never change (M§56, INV-15)."""
    return MappingProxyType(
        {
            _WITHDRAWALS: _MUST_BE_OFF,
            _INTERNAL_TRANSFER: _MUST_BE_OFF,
            _PORTFOLIO_MARGIN: _MUST_BE_OFF,
            _UNIVERSAL_TRANSFER: held,
            _SPOT_AND_MARGIN: held,
            _MARGIN: held,
            _FUTURES: futures,
            _VANILLA_OPTIONS: other,
            _FIX_API_TRADE: other,
        }
    )


_STANCES: Final[Mapping[ExchangeKeyModel, Mapping[_Flag, _Stance]]] = MappingProxyType(
    {
        ExchangeKeyModel.SEPARATE_READ_TRADE: _stances(
            held=_MUST_BE_OFF, futures=_MUST_BE_OFF, other=_OFF_IF_SENT
        ),
        ExchangeKeyModel.SINGLE_KEY_FUTURES: _stances(
            held=_MUST_BE_OFF, futures=_EXPECTED_ON, other=_OFF_IF_SENT
        ),
        ExchangeKeyModel.SINGLE_KEY_FULL_TRADING: _stances(
            held=_HELD, futures=_FUTURES_NEEDED, other=_UNDECIDED
        ),
    }
)
"""The verdict matrix: key model by flag. SEPARATE_READ_TRADE is the original design, exactly."""

_SEVERITY: Final = (CheckStatus.FAIL, CheckStatus.UNKNOWN, CheckStatus.WARN, CheckStatus.PASS)
"""The worst verdict of a check's flags wins: FAIL, then UNKNOWN, then WARN, then PASS."""


@dataclass(frozen=True, slots=True)
class _Reading:
    """One flag as the exchange reported it, with its stance under the model in force."""

    flag: _Flag
    value: bool | None
    stance: _Stance

    @property
    def status(self) -> CheckStatus:
        """The stance's verdict for true, false or "not said" (UNKNOWN for every core flag)."""
        if self.value is None:
            return self.stance.unsaid
        return self.stance.on if self.value else self.stance.off


@dataclass(frozen=True, slots=True)
class _Frame:
    """The words that do not depend on the flags: id, title, requirement and sources."""

    check_id: str
    title: str
    required: str
    sources: tuple[str, ...]


def _readings(
    restrictions: ApiRestrictions, key_model: ExchangeKeyModel, flags: Sequence[_Flag]
) -> tuple[_Reading, ...]:
    stances = _STANCES[key_model]
    return tuple(_Reading(flag, flag.read(restrictions), stances[flag]) for flag in flags)


def _worst(readings: Sequence[_Reading]) -> CheckStatus:
    """The worst verdict of the readings. An empty list raises: nothing was judged (fail closed)."""
    return min((reading.status for reading in readings), key=_SEVERITY.index)


def _all_must_be_off(key_model: ExchangeKeyModel, flags: Sequence[_Flag]) -> bool:
    stances = _STANCES[key_model]
    return all(stances[flag] == _MUST_BE_OFF for flag in flags)


def _sources(base: tuple[str, ...], key_model: ExchangeKeyModel) -> tuple[str, ...]:
    """The sources of a check; a single-key model adds the answer that recorded the departure."""
    return (*base, ANSWER_KEY_MODEL) if key_model.is_single_key else base


def _restrictions_unknown(frame: _Frame, facts: ExchangeFacts) -> CheckResult:
    return _unknown(
        frame.check_id,
        frame.title,
        frame.required,
        frame.sources,
        facts.failure("api_permissions"),
        operation="api_permissions",
        extra=(
            f". Whether a futures key may call this endpoint is unproven ({_RV_PROBE_15}); "
            "UNKNOWN is never read as 'no permission'."
        ),
    )


def _all_off_result(
    frame: _Frame,
    readings: Sequence[_Reading],
    *,
    clean_observed: str,
    fail_detail: str,
    clean_detail: str = "",
) -> CheckResult:
    """The verdict when every flag of the check must be explicitly false (the original design).

    A flag that is true is a FAIL, a flag the exchange did not send is UNKNOWN, and only all-false
    passes.
    """
    if any(reading.stance != _MUST_BE_OFF for reading in readings):
        raise ValueError("a flag with another stance than must-be-off needs the listed verdict")
    on = [reading.flag.name for reading in readings if reading.value is True]
    unsaid = [reading.flag.name for reading in readings if reading.value is None]
    if on:
        return _result(
            frame.check_id,
            frame.title,
            CheckStatus.FAIL,
            observed="ON: " + ", ".join(on),
            required=frame.required,
            detail=fail_detail,
            sources=frame.sources,
        )
    if unsaid:
        return _result(
            frame.check_id,
            frame.title,
            CheckStatus.UNKNOWN,
            observed="not reported: " + ", ".join(unsaid),
            required=frame.required,
            detail=_ONLY_EXPLICIT_FALSE,
            sources=frame.sources,
        )
    return _result(
        frame.check_id,
        frame.title,
        CheckStatus.PASS,
        observed=clean_observed,
        required=frame.required,
        detail=clean_detail,
        sources=frame.sources,
    )


_SUFFIX: Final = MappingProxyType(
    {
        (_MUST_BE_OFF, True): " (NOT ALLOWED)",
        (_MUST_BE_OFF, False): "",
        (_HELD, True): " (held by the user's decision)",
        (_HELD, False): " (info: not held)",
        (_EXPECTED_ON, True): " (expected)",
        (_EXPECTED_ON, False): " (expected on, but off)",
        (_FUTURES_NEEDED, True): " (held by the user's decision)",
        (_FUTURES_NEEDED, False): " (needed, but off)",
        (_OFF_IF_SENT, True): " (NOT ALLOWED)",
        (_OFF_IF_SENT, False): "",
        (_UNDECIDED, True): " (named by no decision)",
        (_UNDECIDED, False): " (info: not held)",
    }
)
_INFO_UNSAID: Final = " (info: outside the core set)"
"""Written after ``not reported`` for a flag whose stance does not make an unsaid value UNKNOWN."""


def _reading_text(reading: _Reading) -> str:
    """``enableMargin true (held by the user's decision)``: the flag, its state, its stance."""
    if reading.value is None:
        info = _INFO_UNSAID if reading.stance.unsaid is CheckStatus.PASS else ""
        return f"{reading.flag.name} not reported{info}"
    state = "true" if reading.value else "false"
    return f"{reading.flag.name} {state}{_SUFFIX[(reading.stance, reading.value)]}"


_SENTENCES: Final = MappingProxyType(
    {
        (_HELD, True): (
            "{name} is ON: the exchange reports that the key can {capability}. This software has "
            "no code for that capability; the permission is held by the user's decision "
            "({answer})."
        ),
        (_FUTURES_NEEDED, True): (
            "{name} is ON: the exchange reports that the key can {capability}. This software has "
            "no code for that capability; the permission is held by the user's decision "
            "({answer})."
        ),
        (_FUTURES_NEEDED, False): (
            "{name} is OFF: this key cannot place futures orders once an order path exists; the "
            "product trades futures only. Turn 'Enable Futures' on at the exchange (API "
            "Management) before that path exists."
        ),
        (_UNDECIDED, True): (
            "{name} is ON: the exchange reports that the key can {capability}. This software has "
            "no code for that capability and no decision of the user names it ({answer}), so it "
            "is to be seen and decided."
        ),
        (_EXPECTED_ON, True): (
            "{name} is ON, as this model expects: the exchange reports that the key can "
            "{capability} once an order path exists. This software places no order today."
        ),
        (_EXPECTED_ON, False): (
            "{name} is OFF: reads may still work, but the later order path will need it. Turn "
            "'Enable Futures' on at the exchange (API Management) before that path exists, or "
            "choose another key model."
        ),
    }
)
_UNSAID_SENTENCE: Final = (
    "{name} was not reported by the exchange. It is outside the core set of flags that are "
    "judged, so this is information and not a verdict."
)


def _sentence(reading: _Reading) -> str:
    """The plain sentence a reading owes the reader, or an empty text if it owes none."""
    if reading.value is None:
        template = _UNSAID_SENTENCE if reading.stance.unsaid is CheckStatus.PASS else ""
    else:
        template = _SENTENCES.get((reading.stance, reading.value), "")
    return template.format(
        name=reading.flag.name, capability=reading.flag.capability, answer=ANSWER_KEY_MODEL
    )


def _listed_result(
    frame: _Frame,
    readings: Sequence[_Reading],
    *,
    fail_detail: str | None = None,
    clean_detail: str = "",
) -> CheckResult:
    """The verdict when some flag is held or expected: every flag listed with its stance.

    FAIL (a flag that is never allowed) beats UNKNOWN (a flag not sent) beats WARN (a held
    permission, or an expected one that is missing) beats PASS. A held permission that is OFF is an
    information line inside ``observed``; it is not judged. ``fail_detail`` is required by a check
    whose flags can be a FAIL under the model; a FAIL that has none is an error, not a bare FAIL.
    """
    status = _worst(readings)
    observed = "; ".join(_reading_text(reading) for reading in readings)
    if status is CheckStatus.FAIL:
        if fail_detail is None:
            raise ValueError("a FAIL needs the text that says how to fix it")
        names = ", ".join(r.flag.name for r in readings if r.status is CheckStatus.FAIL)
        detail = f"{fail_detail} Not allowed: {names}."
    elif status is CheckStatus.UNKNOWN:
        names = ", ".join(r.flag.name for r in readings if r.status is CheckStatus.UNKNOWN)
        detail = (
            f"Not reported: {names}. A flag the exchange did not send is neither 'off' nor "
            "'held'; only an explicit value is judged."
        )
    else:
        notes = " ".join(text for text in (_sentence(r) for r in readings) if text)
        detail = notes or clean_detail
    return _result(
        frame.check_id,
        frame.title,
        status,
        observed=observed,
        required=frame.required,
        detail=detail,
        sources=frame.sources,
    )


def check_key_transfer_flags(facts: ExchangeFacts, key_model: ExchangeKeyModel) -> CheckResult:
    """BX-DC-14: withdrawal and internal transfer are explicitly off under every key model.

    Universal transfer is explicitly off too, except under SINGLE_KEY_FULL_TRADING, where the user
    holds it by decision: ON is then a WARN (never a silent PASS) and OFF is information.
    """
    strict = _all_must_be_off(key_model, _TRANSFER_FLAGS)
    frame = _Frame(
        CHECK_KEY_TRANSFER_FLAGS,
        title=(
            "API key has no withdrawal or transfer permission"
            if strict
            else "API key has no withdrawal or internal-transfer permission"
        ),
        required=(
            "enableWithdrawals, enableInternalTransfer, permitsUniversalTransfer all false"
            if strict
            else "enableWithdrawals and enableInternalTransfer false; permitsUniversalTransfer is "
            f"held by the user's decision ({ANSWER_KEY_MODEL})"
        ),
        sources=_sources(("BX-DC-14", "BX-SEC-05", "BX-SEC-06", _RV_PROBE_15), key_model),
    )
    restrictions = facts.restrictions
    if restrictions is None:
        return _restrictions_unknown(frame, facts)
    readings = _readings(restrictions, key_model, _TRANSFER_FLAGS)
    if strict:
        return _all_off_result(
            frame,
            readings,
            clean_observed="all three false",
            fail_detail=_TRANSFER_FAIL_DETAIL,
            clean_detail=_TRANSFER_CLEAN_DETAIL,
        )
    return _listed_result(
        frame, readings, fail_detail=_TRANSFER_FAIL_DETAIL, clean_detail=_TRANSFER_CLEAN_DETAIL
    )


def check_key_trading_scope(facts: ExchangeFacts, key_model: ExchangeKeyModel) -> CheckResult:
    """BX-DC-14: portfolio-margin trading is explicitly off under every key model.

    Spot and margin trading and margin are explicitly off too, except under
    SINGLE_KEY_FULL_TRADING, where the user holds them by decision: ON is a WARN, OFF information.
    """
    strict = _all_must_be_off(key_model, _SCOPE_FLAGS)
    frame = _Frame(
        CHECK_KEY_TRADING_SCOPE,
        title=(
            "API key has no spot, margin or portfolio-margin trading"
            if strict
            else "API key has no portfolio-margin trading (spot and margin are held)"
        ),
        required=(
            "enableSpotAndMarginTrading, enableMargin, enablePortfolioMarginTrading all false"
            if strict
            else "enablePortfolioMarginTrading false; enableSpotAndMarginTrading and enableMargin "
            f"are held by the user's decision ({ANSWER_KEY_MODEL})"
        ),
        sources=_sources(("BX-DC-14", "BX-SEC-05", _RV_PROBE_15), key_model),
    )
    restrictions = facts.restrictions
    if restrictions is None:
        return _restrictions_unknown(frame, facts)
    readings = _readings(restrictions, key_model, _SCOPE_FLAGS)
    if strict:
        return _all_off_result(
            frame, readings, clean_observed="all three false", fail_detail=_SCOPE_FAIL_DETAIL
        )
    return _listed_result(frame, readings, fail_detail=_SCOPE_FAIL_DETAIL)


_FUTURES_TITLES: Final = MappingProxyType(
    {
        ExchangeKeyModel.SEPARATE_READ_TRADE: "READ key has no futures permission",
        ExchangeKeyModel.SINGLE_KEY_FUTURES: "API key has the futures permission (single key)",
        ExchangeKeyModel.SINGLE_KEY_FULL_TRADING: (
            "API key futures permission (the product trades futures only)"
        ),
    }
)
_FUTURES_REQUIRED: Final = MappingProxyType(
    {
        ExchangeKeyModel.SEPARATE_READ_TRADE: (
            "enableFutures false (a read key reads only, SC-D03 (2))"
        ),
        ExchangeKeyModel.SINGLE_KEY_FUTURES: (
            f"enableFutures true (the one key trades futures, {ANSWER_KEY_MODEL})"
        ),
        ExchangeKeyModel.SINGLE_KEY_FULL_TRADING: (
            "enableFutures: ON is held by the user's decision (a WARN); OFF is a WARN too, the "
            f"product trades futures only ({ANSWER_KEY_MODEL})"
        ),
    }
)


def check_key_futures_permission(facts: ExchangeFacts, key_model: ExchangeKeyModel) -> CheckResult:
    """The futures permission of the key, judged by the key model.

    SEPARATE_READ_TRADE (SC-D03 (2)): the READ key reads only, so ``enableFutures`` must be
    explicitly false; true is a FAIL (the live lock would then be the only barrier to an order,
    SAFE-05, F4). SINGLE_KEY_FUTURES: true is expected (PASS, with a note that the key can place
    futures orders once an order path exists) and false is a WARN. SINGLE_KEY_FULL_TRADING: true is
    a WARN (held by decision) and false is a WARN too, because the product trades futures only and
    a key that cannot place futures orders cannot serve it. Under every model a flag the exchange
    did not send, or a restrictions read that failed, is UNKNOWN, never "off".
    """
    frame = _Frame(
        CHECK_KEY_FUTURES,
        title=_FUTURES_TITLES[key_model],
        required=_FUTURES_REQUIRED[key_model],
        sources=_sources(("SC-D03", "BX-DC-14", "BX-SEC-04", _RV_PROBE_15), key_model),
    )
    restrictions = facts.restrictions
    if restrictions is None:
        return _restrictions_unknown(frame, facts)
    readings = _readings(restrictions, key_model, _FUTURES_FLAGS)
    if _all_must_be_off(key_model, _FUTURES_FLAGS):
        return _all_off_result(
            frame,
            readings,
            clean_observed="enableFutures false",
            fail_detail=_FUTURES_FAIL_DETAIL_SEPARATE,
        )
    return _listed_result(frame, readings)


_OTHER_TRADING_STRICT_TITLE: Final = "API key has no options or FIX trading permission"
_OTHER_TRADING_STRICT_REQUIRED: Final = (
    "enableVanillaOptions and enableFixApiTrade false when the exchange reports them (other "
    "trading permissions must be off)"
)
_OTHER_TRADING_TITLES: Final = MappingProxyType(
    {
        ExchangeKeyModel.SEPARATE_READ_TRADE: _OTHER_TRADING_STRICT_TITLE,
        ExchangeKeyModel.SINGLE_KEY_FUTURES: _OTHER_TRADING_STRICT_TITLE,
        ExchangeKeyModel.SINGLE_KEY_FULL_TRADING: (
            "API key options and FIX trading permissions (named by no decision)"
        ),
    }
)
_OTHER_TRADING_REQUIRED: Final = MappingProxyType(
    {
        ExchangeKeyModel.SEPARATE_READ_TRADE: _OTHER_TRADING_STRICT_REQUIRED,
        ExchangeKeyModel.SINGLE_KEY_FUTURES: _OTHER_TRADING_STRICT_REQUIRED,
        ExchangeKeyModel.SINGLE_KEY_FULL_TRADING: (
            "enableVanillaOptions and enableFixApiTrade: no decision of the user names them, so "
            f"ON is a WARN to be decided ({ANSWER_KEY_MODEL})"
        ),
    }
)


def check_key_other_trading_permissions(
    facts: ExchangeFacts, key_model: ExchangeKeyModel
) -> CheckResult:
    """BX-DC-14: ``enableVanillaOptions`` and ``enableFixApiTrade`` (other trading permissions).

    No decision of the user names either, and this software has no code for either. ON is a FAIL
    under SEPARATE_READ_TRADE and SINGLE_KEY_FUTURES (other trading permissions must be off) and a
    WARN under SINGLE_KEY_FULL_TRADING (it states that no code and no decision exist, so the
    permission is to be seen and decided). OFF is PASS. A field the exchange did not send is
    outside the core set: an information note, never UNKNOWN, so it never makes the exit code 3. A
    restrictions read that failed (which includes a field that is present and not a boolean) is
    UNKNOWN like the other key checks.
    """
    frame = _Frame(
        CHECK_KEY_OTHER_TRADING,
        title=_OTHER_TRADING_TITLES[key_model],
        required=_OTHER_TRADING_REQUIRED[key_model],
        sources=_sources(("BX-DC-14", "BX-SEC-05", _RV_PROBE_15), key_model),
    )
    restrictions = facts.restrictions
    if restrictions is None:
        return _restrictions_unknown(frame, facts)
    readings = _readings(restrictions, key_model, _OTHER_TRADING_FLAGS)
    return _listed_result(frame, readings, fail_detail=_OTHER_TRADING_FAIL_DETAIL)


_KEY_MODEL_ONE_KEY: Final = (
    "One key carries trading permissions: any process that can read the Vault can place orders at "
    "the exchange once an order path exists (Phase 5)."
)
_KEY_MODEL_CAPABILITIES: Final = MappingProxyType(
    {
        ExchangeKeyModel.SINGLE_KEY_FUTURES: (
            "This key may hold spot, margin and transfer capabilities that this software never "
            "uses (see the flags above); under this model they must stay off on this key."
        ),
        ExchangeKeyModel.SINGLE_KEY_FULL_TRADING: (
            "This key may hold spot, margin and transfer capabilities that this software never "
            "uses (see the flags above)."
        ),
    }
)
_KEY_MODEL_LOCK: Final = (
    "The software live lock (RD-Q-03) still refuses every order. A user departure from SC-D03, "
    f"answer '{ANSWER_KEY_MODEL}'. This WARN cannot be silenced and is never a PASS."
)
_KEY_MODEL_ANY_IP: Final = (
    "ipRestrict is false: the key works from any IP address. The private key stays in the Vault; "
    "an IP allow-list is optional."
)
"""Added to the detail when the exchange reports ``ipRestrict`` false. Information only."""


def check_key_model(key_model: ExchangeKeyModel, *, ip_restrict: bool | None) -> CheckResult | None:
    """BX-DC-14: say plainly that one key carries trading permissions (single-key models only).

    Under both single-key models the result is a WARN, always. ``ip_restrict`` (the exchange's
    ``ipRestrict``, or None when it was not read or not said) can only add one information
    sentence to the detail when it is False; no read result and no setting can turn the check into
    a PASS or remove it. Under SEPARATE_READ_TRADE there is no such statement to make and the
    check is absent (``None``).
    """
    if not key_model.is_single_key:
        return None
    parts = [_KEY_MODEL_ONE_KEY, _KEY_MODEL_CAPABILITIES[key_model], _KEY_MODEL_LOCK]
    if ip_restrict is False:
        parts.append(_KEY_MODEL_ANY_IP)
    return _result(
        CHECK_KEY_MODEL,
        "One API key carries trading permissions",
        CheckStatus.WARN,
        observed=f"key model {key_model.value}: one key reads and carries trading permissions",
        required="separate READ and TRADE keys (SC-D03); one key is a recorded user departure",
        detail=" ".join(parts),
        sources=("SC-D03", "BX-DC-14", "RD-Q-03", ANSWER_KEY_MODEL),
    )


# --- SQLite ---------------------------------------------------------------------------------------


def check_sqlite(record: SqliteGradeRecord | None, failure_text: str | None = None) -> CheckResult:
    """DP-HC01: the SQLite release grade (PASS, WARN or BLOCKER)."""
    title = "SQLite release grade of the Store"
    required = "PASS, or WARN with the single-writer invariants verified (never BLOCKER)"
    sources = ("DP-HC01", "AR-D-07", "GL-1.10")
    if record is None:
        return _result(
            CHECK_SQLITE,
            title,
            CheckStatus.UNKNOWN,
            observed="grade not available",
            required=required,
            detail=failure_text or "the grade could not be computed",
            sources=sources,
        )
    version = record.version or "unreadable"
    observed = f"SQLite {version}: {record.grade.value}" + (
        f" ({record.label})" if record.label else ""
    )
    reasons = "; ".join(record.reasons)
    if record.grade is SqliteGrade.PASS:
        return _result(
            CHECK_SQLITE,
            title,
            CheckStatus.PASS,
            observed=observed,
            required=required,
            sources=sources,
        )
    if record.grade is SqliteGrade.WARN:
        return _result(
            CHECK_SQLITE,
            title,
            CheckStatus.WARN,
            observed=observed,
            required=required,
            detail=reasons,
            sources=sources,
        )
    return _result(
        CHECK_SQLITE,
        title,
        CheckStatus.FAIL,
        observed=observed,
        required=required,
        detail=reasons,
        sources=sources,
    )


# --- public probe (exchange ping) ------------------------------------------------------------


def check_ping_time(facts: PublicFacts) -> CheckResult:
    """The public time endpoint answered with a time."""
    title = "Public server time is readable"
    required = "GET /fapi/v1/time answers with a positive time"
    sources = ("BX-TIME-03", "BX-ENV-01")
    if facts.server_time_ms is None:
        return _unknown(
            CHECK_PING_TIME,
            title,
            required,
            sources,
            facts.failure("server_time"),
            operation="server_time",
        )
    return _result(
        CHECK_PING_TIME,
        title,
        CheckStatus.PASS,
        observed="answered",
        required=required,
        sources=sources,
    )


def _listing_notes(diagnostics: ReadDiagnostics) -> str:
    """Skipped symbols and unknown values of the listing, as sentences (empty if there are none)."""
    notes: list[str] = []
    if diagnostics.skipped_symbols:
        notes.append(
            f"{len(diagnostics.skipped_symbols)} symbols could not be parsed and are left out "
            f"(not tradable here): {listed(diagnostics.skipped_symbols)}."
        )
    unknown = unknown_value_texts(diagnostics)
    if unknown:
        notes.append(
            f"{len(unknown)} values this code does not know were read as UNKNOWN, never as "
            f"success (BX-DC-18): {listed(unknown)}."
        )
    return " ".join(notes)


def delivery_date(symbol: str) -> date | None:
    """The date in the ``_YYMMDD`` suffix of a delivery contract's symbol, or None.

    ``BTCUSDT_260925`` is the contract that delivers on 2026-09-25. None for a symbol without such
    a suffix, and for a suffix that is six digits but no calendar date.
    """
    prefix, separator, suffix = symbol.rpartition(_DELIVERY_SEPARATOR)
    if not (prefix and separator and len(suffix) == _DELIVERY_DIGITS):
        return None
    if not (suffix.isascii() and suffix.isdigit()):
        return None
    try:
        return date(
            _DELIVERY_YEAR_BASE + int(suffix[:_DELIVERY_YEAR_END]),
            int(suffix[_DELIVERY_YEAR_END:_DELIVERY_MONTH_END]),
            int(suffix[_DELIVERY_MONTH_END:]),
        )
    except ValueError:
        return None


def _exchange_date(exchange_ms: int | None) -> date | None:
    """The UTC calendar date of an exchange time in ms, or None without one (or an absurd one)."""
    if exchange_ms is None:
        return None
    try:
        return utc_datetime_from_ns(exchange_ms * NS_PER_MS).date()
    except OverflowError:
        return None


@dataclass(frozen=True, slots=True)
class ListingCrossCheck:
    """The listing laid against the live book. Every tuple is sorted; none is cut here.

    * ``trading``: symbols the listing calls TRADING.
    * ``without_live_row``: TRADING symbols that have no usable row in the book.
    * ``not_listed``: live rows whose symbol is not in the listing and is not an expired delivery
      contract (an unknown symbol, or a delivery contract that has not expired yet).
    * ``expired``: live rows of delivery contracts (``_YYMMDD``) dated before the exchange date.
    * ``undecided``: live rows that are not in the listing and carry a delivery date, when no
      exchange time is known, so expired cannot be told from not yet expired.
    * ``quiet``: TRADING symbols whose row time is older than ``BOOK_OLD_AFTER_MS`` (information,
      never a verdict); None without an exchange time.
    * ``newest_age_ms``: exchange time minus the newest ``time`` of ALL rows of the book (negative
      when that row is stamped after the time read); None without an exchange time or without rows.
      A book whose newest row is older than ``BOOK_LIVE_WITHIN_MS`` is not live.
    """

    trading: tuple[str, ...]
    without_live_row: tuple[str, ...]
    not_listed: tuple[str, ...]
    expired: tuple[str, ...]
    undecided: tuple[str, ...]
    quiet: int | None
    newest_age_ms: int | None


def cross_check_listing(
    info: ExchangeInfo,
    book: BookTickers,
    *,
    skipped: Collection[str] = (),
    exchange_ms: int | None,
) -> ListingCrossCheck:
    """Lay the listing against the live book (BX-FLT-01, BX-DC-16). Pure; reads no clock.

    A symbol that the listing could not parse and left out (``skipped``) still counts as listed:
    the exchange does list it, this code merely cannot use it. A live row may belong to a symbol of
    any listed status; only a TRADING symbol must have one (a SETTLING symbol has none).
    """
    listed_symbols = {spec.symbol for spec in info.symbols} | set(skipped)
    trading = {spec.symbol for spec in info.symbols if spec.status is SymbolStatus.TRADING}
    rows = {row.symbol: row for row in book.rows}
    today = _exchange_date(exchange_ms)
    not_listed: list[str] = []
    expired: list[str] = []
    undecided: list[str] = []
    for symbol in sorted(rows.keys() - listed_symbols):
        due = delivery_date(symbol)
        if due is None:
            not_listed.append(symbol)
        elif today is None:
            undecided.append(symbol)
        elif due < today:
            expired.append(symbol)
        else:
            not_listed.append(symbol)
    quiet = None
    newest_age_ms = None
    if exchange_ms is not None:
        quiet = sum(
            1
            for symbol in trading & rows.keys()
            if exchange_ms - rows[symbol].time_ms > BOOK_OLD_AFTER_MS
        )
        newest = max((row.time_ms for row in book.rows), default=None)
        newest_age_ms = None if newest is None else exchange_ms - newest
    return ListingCrossCheck(
        trading=tuple(sorted(trading)),
        without_live_row=tuple(sorted(trading - rows.keys())),
        not_listed=tuple(not_listed),
        expired=tuple(expired),
        undecided=tuple(undecided),
        quiet=quiet,
        newest_age_ms=newest_age_ms,
    )


def _names(symbols: tuple[str, ...]) -> str:
    """A list of symbols for a sentence of ``PING.exchange_info``: capped by count and by length."""
    return listed(symbols, max_chars=_LISTING_NAMES_CHARS)


def _clip(text: str) -> str:
    """``text`` cut to what a check may hold (``MAX_TEXT_CHARS``), with "..." if it was cut."""
    if len(text) <= MAX_TEXT_CHARS:
        return text
    return text[: MAX_TEXT_CHARS - len(_ELLIPSIS)].rstrip() + _ELLIPSIS


def _book_notes(cross: ListingCrossCheck, diagnostics: ReadDiagnostics) -> str:
    """Information that never changes the verdict: expired contracts, quiet books, unread rows."""
    notes: list[str] = []
    if cross.expired:
        notes.append(
            f"{_count_of(len(cross.expired), 'expired delivery contract')} still in the book: "
            f"{_names(cross.expired)}."
        )
    if cross.quiet is None:
        notes.append("The age of the book rows could not be judged (no exchange time was read).")
    else:
        notes.append(
            f"{cross.quiet} of {len(cross.trading)} TRADING symbols have a book time older than "
            f"{BOOK_OLD_AFTER_MINUTES} minutes (information only: a TradFi perpetual is quiet "
            "outside its market hours)."
        )
    if diagnostics.skipped_book_rows:
        notes.append(
            f"{len(diagnostics.skipped_book_rows)} book rows could not be read and were not used "
            f"(see READ NOTES): {listed(diagnostics.skipped_book_rows)}."
        )
    return " ".join(notes)


def _unconfirming_book(book: BookTickers, cross: ListingCrossCheck) -> str | None:
    """Why the book cannot confirm the listing at all, or None when it can be compared.

    The comparison (``cross_check_listing``) is only worth something when the book is live and the
    listing has something to confirm: a book with no row, or whose newest row is older than
    ``BOOK_LIVE_WITHIN_MS`` (a second stale public body), and a listing with no TRADING symbol
    (where "every TRADING symbol has a row" is vacuously true), prove nothing. Without an exchange
    time the age of the book is not judged (``cross.newest_age_ms`` is None, see ``_book_notes``).
    """
    if not book.rows:
        return "The live book answered with no row at all, so it cannot confirm the listing."
    if cross.newest_age_ms is not None and cross.newest_age_ms > BOOK_LIVE_WITHIN_MS:
        return (
            f"The newest row of the live book is {format_age(cross.newest_age_ms)} old (a live "
            f"book is never older than {format_age(BOOK_LIVE_WITHIN_MS)}): the book may be a stale "
            "copy and confirms nothing."
        )
    if not cross.trading:
        return (
            "The listing has no symbol in status TRADING, so a live row for every TRADING symbol "
            "would be true of any book and confirms nothing."
        )
    return None


def _listing_result(
    check_id: str,
    facts: ListingSource,
    info: ExchangeInfo,
    book: BookTickers,
    cross: ListingCrossCheck,
) -> CheckResult:
    """The verdict of the cross-check (see ``check_listing``)."""
    observed = f"{len(info.symbols)} symbols, {len(cross.trading)} in status TRADING"
    notes = " ".join(
        part
        for part in (_book_notes(cross, facts.diagnostics), _listing_notes(facts.diagnostics))
        if part
    )
    unconfirmed = _unconfirming_book(book, cross)
    if unconfirmed is not None:
        # Before the WARN: a WARN does not stop a run (PASSING_STATUSES), and a comparison against
        # a book that is not live names the wrong symbols.
        return _result(
            check_id,
            _LISTING_TITLE,
            CheckStatus.UNKNOWN,
            observed=_clip(f"{observed}; {len(book.rows)} book rows, listing not confirmed"),
            required=_LISTING_REQUIRED,
            detail=_clip(
                f"{unconfirmed} Do not size an order from the listing; repeat later. {notes}"
            ),
            sources=_LISTING_SOURCES,
        )
    problems: list[str] = []
    if cross.without_live_row:
        problems.append(
            f"{_count_of(len(cross.without_live_row), 'TRADING symbol')} in the listing with no "
            f"live book row: {_names(cross.without_live_row)}."
        )
    if cross.not_listed:
        problems.append(
            f"{_count_of(len(cross.not_listed), 'live book row')} not in the listing and not an "
            f"expired delivery contract: {_names(cross.not_listed)}."
        )
    if problems:
        return _result(
            check_id,
            _LISTING_TITLE,
            CheckStatus.WARN,
            observed=_clip(
                f"{observed}; {len(cross.without_live_row)} of them without a live row, "
                f"{len(cross.not_listed)} live rows not in the listing"
            ),
            required=_LISTING_REQUIRED,
            detail=_clip(
                " ".join(problems)
                + " The listing may be stale: do not size an order from it; repeat later. "
                + notes
            ),
            sources=_LISTING_SOURCES,
        )
    if cross.undecided:
        return _result(
            check_id,
            _LISTING_TITLE,
            CheckStatus.UNKNOWN,
            observed=_clip(f"{observed}; {len(book.rows)} live book rows"),
            required=_LISTING_REQUIRED,
            detail=_clip(
                f"No exchange time was read, so {len(cross.undecided)} live book rows that are not "
                "in the listing and carry a delivery date cannot be told from unknown symbols: "
                f"{_names(cross.undecided)}. {notes}"
            ),
            sources=_LISTING_SOURCES,
        )
    return _result(
        check_id,
        _LISTING_TITLE,
        CheckStatus.PASS,
        observed=_clip(
            f"{observed}; every TRADING symbol has a live book row; {len(book.rows)} live book "
            f"rows, {len(cross.expired)} of them expired delivery contracts"
        ),
        required=_LISTING_REQUIRED,
        detail=_clip(notes),
        sources=_LISTING_SOURCES,
    )


def check_listing(facts: ListingSource, check_id: str) -> CheckResult:
    """The listing (``exchangeInfo``) answers and parses, and the live book confirms it.

    Not the age of the listing: ``exchangeInfo.serverTime`` is a fixed stamp that follows no
    clock (17.5 hours behind on 2026-10-10 while the content was current), so a lag derived from
    it would warn for ever. The content is judged instead, against the live ``bookTicker``:

    * PASS: the listing parses with at least one symbol, the book is live (its newest row is no
      older than ``BOOK_LIVE_WITHIN_MS``), the listing has a TRADING symbol, every symbol the
      listing calls TRADING has a live book row, and every live row is a listed symbol or an
      expired delivery contract (a ``_YYMMDD`` suffix dated before the exchange date). A TRADING
      symbol with an old book time is NOT a failure (a TradFi perpetual off hours); how many there
      are is information.
    * WARN: a TRADING symbol has no live row, or a live row is neither listed nor expired. The
      exact symbols are named (a capped list and a count): the listing may be stale, so no order
      may be sized from it.
    * UNKNOWN: the listing or the live book could not be read or parsed (never PASS); the book has
      no row or is not live, or the listing has no TRADING symbol (nothing is confirmed); or
      expired contracts cannot be told from unknown symbols because no exchange time was read.
    * FAIL: the listing answered with no symbol at all.

    The skipped symbols and unknown values the adapter noticed are named in the result (BX-DC-18);
    they do not change the status.
    """
    info = facts.exchange_info
    if info is None:
        return _unknown(
            check_id,
            _LISTING_TITLE,
            _LISTING_REQUIRED,
            _LISTING_SOURCES,
            facts.failure("exchange_info"),
            operation="exchange_info",
        )
    if not info.symbols:
        return _result(
            check_id,
            _LISTING_TITLE,
            CheckStatus.FAIL,
            observed="0 symbols",
            required=_LISTING_REQUIRED,
            detail="The exchange answered with no symbol; treat the answer as unusable.",
            sources=_LISTING_SOURCES,
        )
    book = facts.book_tickers
    if book is None:
        failure = facts.failure("book_tickers")
        reason = _NO_FAILURE_RECORDED if failure is None else failure.summary
        trading = sum(1 for spec in info.symbols if spec.status is SymbolStatus.TRADING)
        return _result(
            check_id,
            _LISTING_TITLE,
            CheckStatus.UNKNOWN,
            observed=f"{len(info.symbols)} symbols, {trading} in status TRADING; no live book read",
            required=_LISTING_REQUIRED,
            detail=_clip(
                f"book_tickers: {reason}. Without live data the listing cannot be confirmed: do "
                f"not size an order from it; repeat later. {_listing_notes(facts.diagnostics)}"
            ).strip(),
            sources=_LISTING_SOURCES,
        )
    cross = cross_check_listing(
        info,
        book,
        skipped=facts.diagnostics.skipped_symbols,
        exchange_ms=facts.server_time_ms,
    )
    return _listing_result(check_id, facts, info, book, cross)


def check_ping_info(facts: PublicFacts) -> CheckResult:
    """``PING.exchange_info``: the listing of the keyless probe, confirmed by the live book."""
    return check_listing(facts, CHECK_PING_INFO)


def check_status_listing(facts: ExchangeFacts) -> CheckResult:
    """``BX-FLT-01.listing_live``: the same cross-check inside ``exchange status``."""
    return check_listing(facts, CHECK_LISTING_LIVE)
