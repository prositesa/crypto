"""The checks of the Binance preflight, as pure functions of the facts that were read.

Owner document: research/binance.md BX-DC-13 (one-way, single-asset, isolated margin, leverage
    cap, no foreign orders or positions on traded symbols, ``canTrade``), BX-DC-14 (API
    restrictions: withdrawal and transfer permission, trading scope), BX-DC-10 and DP-HC05 (clock),
    RISK_PORTFOLIO.md RK-07 (auto-add margin off), DEPLOYMENT_DESKTOP.md 8.3 (DP-HC01 SQLite grade;
    every failure prints the check name, the measured value and the fix), README RD-Q-30 (foreign
    orders and positions are frozen, reported and never touched).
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
* A mandatory item of BX-DC-13 that Phase 2 cannot read (the COIN-M side, ``apiTradingStatus``) or
  cannot judge (a leverage cap nobody configured) is an UNKNOWN check, not a note: a report must
  never look complete while a mandatory check was not made (F2).
* How the permission flags of the key are judged depends on the key model (SC-D03 and the answer
  "Key model 2026-10-10", ``ExchangeKeyModel``). SEPARATE_READ_TRADE, the original design: the key
  that ``exchange status`` reads with is the READ key, so its futures, spot, margin and transfer
  permissions must be explicitly off and ``enableFutures`` true is a FAIL (F4, SAFE-05). The two
  single-key models are a recorded user departure: Futures (SINGLE_KEY_FUTURES) or every trading
  permission (SINGLE_KEY_FULL_TRADING) may be on, a held permission is a WARN and never a silent
  PASS, and ``BX-DC-14.key_model`` is a WARN that nothing can silence. Under every model
  withdrawals, internal transfer and portfolio margin are FAIL and a flag the exchange did not send
  is UNKNOWN.
"""

from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from decimal import Decimal
from types import MappingProxyType
from typing import Final

from trader.adapters.base.interface import ReadDiagnostics
from trader.store.grade import SqliteGrade, SqliteGradeRecord
from trader.sys.preflight.facts import (
    ExchangeFacts,
    PublicFacts,
    ReadFailure,
    StatusOptions,
)
from trader.sys.preflight.model import CheckResult, CheckStatus
from trader_domain.clock import (
    NS_PER_MS,
    ClockOffsetState,
    OffsetEstimate,
    OffsetReason,
)
from trader_domain.exchange_models import (
    ApiRestrictions,
    MarginType,
    Position,
    SymbolConfig,
    SymbolStatus,
)
from trader_domain.key_model import ExchangeKeyModel

CHECK_CLOCK: Final = "DP-HC05"
CHECK_POSITION_MODE: Final = "BX-DC-13.position_mode"
CHECK_ASSET_MODE: Final = "BX-DC-13.asset_mode"
CHECK_CAN_TRADE: Final = "BX-DC-13.can_trade"
CHECK_MARGIN_TYPE: Final = "BX-DC-13.margin_type"
CHECK_LEVERAGE_CAP: Final = "BX-DC-13.leverage_cap"
CHECK_AUTO_ADD_MARGIN: Final = "RK-07.auto_add_margin"
CHECK_FOREIGN_STATE: Final = "BX-DC-13.foreign_state"
CHECK_COINM_FLAT: Final = "BX-DC-13.coinm_flat"
CHECK_TRADING_STATUS: Final = "BX-DC-13.api_trading_status"
CHECK_KEY_TRANSFER_FLAGS: Final = "BX-DC-14.no_withdrawal_or_transfer"
CHECK_KEY_TRADING_SCOPE: Final = "BX-DC-14.trading_scope"
CHECK_KEY_FUTURES: Final = "BX-DC-14.futures_permission"
CHECK_KEY_MODEL: Final = "BX-DC-14.key_model"
CHECK_SQLITE: Final = "DP-HC01"
CHECK_PING_TIME: Final = "PING.server_time"
CHECK_PING_INFO: Final = "PING.exchange_info"

MAX_LISTED: Final = 10
"""Most names listed in one line of a report before "and N more". Engineering bound."""

EXCHANGE_INFO_REFRESH_S: Final = 900
"""BX-CFG-17: ``exchange_info.refresh_s``, how often the listing is read again (default 900 s)."""
EXCHANGE_INFO_STALE_PERIODS: Final = 4
"""A listing older than this many refresh periods is reported as possibly cached. Engineering bound:
no document says how old a listing may be (the real answer of 2026-10-09 was 9.3 hours old,
docs/evidence/phase-2/public-probes.md probes 7 and 8)."""
_MS_PER_SECOND: Final = 1_000
_MS_PER_MINUTE: Final = 60 * _MS_PER_SECOND
_MS_PER_HOUR: Final = 60 * _MS_PER_MINUTE
_TENTHS: Final = 10
EXCHANGE_INFO_MAX_LAG_MS: Final = (
    EXCHANGE_INFO_REFRESH_S * EXCHANGE_INFO_STALE_PERIODS * _MS_PER_SECOND
)
"""The listing age (exchange time now minus ``exchangeInfo.serverTime``) above which
``PING.exchange_info`` warns. A parameter of ``check_ping_info``; this is its default."""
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


def unknown_value_texts(diagnostics: ReadDiagnostics) -> list[str]:
    """One ``operation: field=value`` per enumeration value this code did not know (BX-DC-18)."""
    return [f"{item.operation}: {item.field}={item.value}" for item in diagnostics.unknown_values]


def listed(names: list[str] | tuple[str, ...]) -> str:
    """Comma-joined names, at most ``MAX_LISTED``, then "and N more"."""
    shown = ", ".join(names[:MAX_LISTED])
    extra = len(names) - MAX_LISTED
    return shown if extra <= 0 else f"{shown} and {extra} more"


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
        worst = "?" if offset.max_abs_offset_ns is None else str(ns_to_ms(offset.max_abs_offset_ns))
        return _result(
            CHECK_CLOCK,
            title,
            CheckStatus.UNKNOWN,
            observed=observed,
            required=required,
            detail=(
                f"{reasons}: the true offset may be as large as {worst} ms (offset plus "
                "uncertainty), which cannot be told apart from the alarm, so entries stay blocked. "
                "Every probe includes the time to open its connection, which widens the "
                "uncertainty. Repeat; if it persists the measurement needs a shorter round trip "
                "(the request time without the connection set-up)."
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
            else f"{reasons}. Fix: start the Windows Time service and sync (BX-TIME-04), repeat"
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


def check_margin_type(facts: ExchangeFacts) -> CheckResult:
    """BX-DC-13: isolated margin on every symbol in scope (INV-14); crossed is a FAIL."""
    title = "Margin type is ISOLATED on the symbols in scope"
    required = "marginType ISOLATED for every symbol in scope"
    sources = ("BX-DC-13", "BX-ACC-03", "INV-14")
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
    crossed = [
        s for s in scope if s in by_symbol and by_symbol[s].margin_type is MarginType.CROSSED
    ]
    unreadable = [
        s for s in scope if s not in by_symbol or by_symbol[s].margin_type is MarginType.UNKNOWN
    ]
    if crossed:
        return _result(
            CHECK_MARGIN_TYPE,
            title,
            CheckStatus.FAIL,
            observed=f"CROSSED: {listed(crossed)}",
            required=required,
            detail=(
                "Fix in the Binance app: set Isolated margin on these symbols (needs no open "
                "order or position on them). The program has no tool for it."
            ),
            sources=sources,
        )
    if unreadable:
        return _result(
            CHECK_MARGIN_TYPE,
            title,
            CheckStatus.UNKNOWN,
            observed=f"margin type not reported for: {listed(unreadable)}",
            required=required,
            detail="The exchange did not list these symbols, or sent a type this code lacks.",
            sources=sources,
        )
    return _result(
        CHECK_MARGIN_TYPE,
        title,
        CheckStatus.PASS,
        observed=f"ISOLATED: {listed(list(scope))}",
        required=required,
        sources=sources,
    )


def check_leverage_cap(facts: ExchangeFacts, cap: int | None) -> CheckResult:
    """BX-DC-13: leverage of every symbol in scope is at most ``cap``.

    The hard cap is a Risk limit (RK-L09) that does not exist in Phase 2. Without one the leverage
    is not judged, and a check that was not made is UNKNOWN, never a pass (F2): the user supplies
    the cap with ``--max-leverage``.
    """
    title = "Leverage is within the cap"
    sources = ("BX-DC-13", "BX-ACC-04", "RK-L09")
    if cap is None:
        return _result(
            CHECK_LEVERAGE_CAP,
            title,
            CheckStatus.UNKNOWN,
            observed="no cap configured; the leverage is not judged",
            required="leverage at most the hard cap (a Risk limit, RK-L09)",
            detail=(
                "No hard cap exists yet (RK-L09 is a Risk limit that Phase 2 does not have), so "
                "the leverage shown is not judged. Pass --max-leverage N to judge it. UNKNOWN is "
                "never a pass."
            ),
            sources=sources,
        )
    required = f"leverage at most {cap}x"
    if not facts.margin_scope:
        return _no_scope(CHECK_LEVERAGE_CAP, title, required, sources)
    by_symbol = _configs_by_symbol(facts)
    if by_symbol is None:
        return _unknown(
            CHECK_LEVERAGE_CAP,
            title,
            required,
            sources,
            facts.failure("symbol_config"),
            operation="symbol_config",
        )
    missing = [s for s in facts.margin_scope if s not in by_symbol]
    over = [s for s in facts.margin_scope if s in by_symbol and by_symbol[s].leverage > cap]
    seen = ", ".join(
        f"{s} {by_symbol[s].leverage}x" for s in facts.margin_scope[:MAX_LISTED] if s in by_symbol
    )
    if over:
        return _result(
            CHECK_LEVERAGE_CAP,
            title,
            CheckStatus.FAIL,
            observed=f"above the cap: {listed(over)} ({seen})",
            required=required,
            detail="Lower the leverage in the Binance app; the program has no tool for it.",
            sources=sources,
        )
    if missing:
        return _result(
            CHECK_LEVERAGE_CAP,
            title,
            CheckStatus.UNKNOWN,
            observed=f"leverage not reported for: {listed(missing)}",
            required=required,
            detail="The exchange did not list these symbols.",
            sources=sources,
        )
    return _result(
        CHECK_LEVERAGE_CAP,
        title,
        CheckStatus.PASS,
        observed=seen,
        required=required,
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


# --- mandatory facts that Phase 2 has no read for --------------------------------------------
#
# BX-DC-13 lists them as preflight checks. A check that was not made must not leave the verdict
# looking complete (F2), so each is a CheckResult that is UNKNOWN until a read exists. The
# replacement is a function of the facts, exactly like its neighbours.


def check_coinm_flat() -> CheckResult:
    """BX-DC-13, RD-Q-30: the COIN-M side holds no position and no order (no read in Phase 2)."""
    return _result(
        CHECK_COINM_FLAT,
        "COIN-M side is flat",
        CheckStatus.UNKNOWN,
        observed="not read: the Phase 2 adapter has no COIN-M read",
        required="no COIN-M position and no COIN-M working order (position mode is shared)",
        detail=(
            "Position mode is shared between USD-M and COIN-M (BX-ACC-01) and this adapter reads "
            "USD-M only. Look at COIN-M in the Binance app: positions and open orders must be "
            "empty (RD-Q-30). This stays UNKNOWN, so the exit code is 3, until a COIN-M read "
            "exists in a later phase."
        ),
        sources=("BX-DC-13", "BX-ACC-01", "RD-Q-30"),
    )


def check_api_trading_status() -> CheckResult:
    """BX-DC-13: ``apiTradingStatus`` shows no lock or cooling-off. Not readable in Phase 2."""
    return _result(
        CHECK_TRADING_STATUS,
        "apiTradingStatus shows no lock",
        CheckStatus.UNKNOWN,
        observed="not read: the Phase 2 adapter has no apiTradingStatus read",
        required="apiTradingStatus reports no trading lock and no cooling-off",
        detail=(
            "The Phase 2 adapter has no read for GET /fapi/v1/apiTradingStatus (BX-ACC-10). "
            "Check the account in the Binance app. This stays UNKNOWN, so the exit code is 3, "
            "until that read exists in a later phase."
        ),
        sources=("BX-DC-13", "BX-ACC-10"),
    )


# --- API key restrictions -------------------------------------------------------------------------
#
# Three checks read the flags of ``GET /sapi/v1/account/apiRestrictions`` (BX-SEC-05) and a fourth
# states the key model. Every flag has a STANCE per key model: the verdict when the exchange says
# true and the verdict when it says false. ``_STANCES`` is the whole matrix. A flag the exchange did
# not send is UNKNOWN under every model, whatever the stance, and a held permission is a WARN, never
# a silent PASS.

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
_FUTURES_FAIL_DETAIL_OTHER: Final = (
    "The permission is not allowed under this key model; change it at the exchange "
    "(API Management)."
)


@dataclass(frozen=True, slots=True)
class _Stance:
    """The verdict of one flag under one key model: when the exchange says true, and when false."""

    on: CheckStatus
    off: CheckStatus


_MUST_BE_OFF: Final = _Stance(on=CheckStatus.FAIL, off=CheckStatus.PASS)
"""Withdrawals, internal transfer, portfolio margin (every model); everything under the READ key."""
_HELD: Final = _Stance(on=CheckStatus.WARN, off=CheckStatus.PASS)
"""SINGLE_KEY_FULL_TRADING: held by the user's decision. ON is a WARN; OFF is information."""
_EXPECTED_ON: Final = _Stance(on=CheckStatus.PASS, off=CheckStatus.WARN)
"""SINGLE_KEY_FUTURES, ``enableFutures``: the one key trades futures, so ON is expected."""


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

_TRANSFER_FLAGS: Final = (_WITHDRAWALS, _INTERNAL_TRANSFER, _UNIVERSAL_TRANSFER)
_SCOPE_FLAGS: Final = (_SPOT_AND_MARGIN, _MARGIN, _PORTFOLIO_MARGIN)
_FUTURES_FLAGS: Final = (_FUTURES,)


def _stances(*, held: _Stance, futures: _Stance) -> Mapping[_Flag, _Stance]:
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
        }
    )


_STANCES: Final[Mapping[ExchangeKeyModel, Mapping[_Flag, _Stance]]] = MappingProxyType(
    {
        ExchangeKeyModel.SEPARATE_READ_TRADE: _stances(held=_MUST_BE_OFF, futures=_MUST_BE_OFF),
        ExchangeKeyModel.SINGLE_KEY_FUTURES: _stances(held=_MUST_BE_OFF, futures=_EXPECTED_ON),
        ExchangeKeyModel.SINGLE_KEY_FULL_TRADING: _stances(held=_HELD, futures=_HELD),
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
        """UNKNOWN when the exchange did not say; else the stance's verdict for true or false."""
        if self.value is None:
            return CheckStatus.UNKNOWN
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
    }
)


def _reading_text(reading: _Reading) -> str:
    """``enableMargin true (held by the user's decision)``: the flag, its state, its stance."""
    if reading.value is None:
        return f"{reading.flag.name} not reported"
    state = "true" if reading.value else "false"
    return f"{reading.flag.name} {state}{_SUFFIX[(reading.stance, reading.value)]}"


def _sentence(reading: _Reading) -> str:
    """The plain sentence a reading owes the reader, or an empty text if it owes none."""
    name = reading.flag.name
    capability = reading.flag.capability
    if reading.value is True and reading.stance == _HELD:
        return (
            f"{name} is ON: the exchange reports that the key can {capability}. This software has "
            f"no code for that capability; the permission is held by the user's decision "
            f"({ANSWER_KEY_MODEL})."
        )
    if reading.value is True and reading.stance == _EXPECTED_ON:
        return (
            f"{name} is ON, as this model expects: the exchange reports that the key can "
            f"{capability} once an order path exists. This software places no order today."
        )
    if reading.value is False and reading.stance == _EXPECTED_ON:
        return (
            f"{name} is OFF: reads may still work, but the later order path will need it. Turn "
            "'Enable Futures' on at the exchange (API Management) before that path exists, or "
            "choose another key model."
        )
    return ""


def _listed_result(
    frame: _Frame,
    readings: Sequence[_Reading],
    *,
    fail_detail: str,
    clean_detail: str = "",
) -> CheckResult:
    """The verdict when some flag is held or expected: every flag listed with its stance.

    FAIL (a flag that is never allowed) beats UNKNOWN (a flag not sent) beats WARN (a held
    permission, or an expected one that is missing) beats PASS. A held permission that is OFF is an
    information line inside ``observed``; it is not judged.
    """
    status = _worst(readings)
    observed = "; ".join(_reading_text(reading) for reading in readings)
    if status is CheckStatus.FAIL:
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
            "API key futures permission (held by the user's decision)"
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
            f"enableFutures as reported: ON is a WARN, OFF is information ({ANSWER_KEY_MODEL})"
        ),
    }
)


def check_key_futures_permission(facts: ExchangeFacts, key_model: ExchangeKeyModel) -> CheckResult:
    """The futures permission of the key, judged by the key model.

    SEPARATE_READ_TRADE (SC-D03 (2)): the READ key reads only, so ``enableFutures`` must be
    explicitly false; true is a FAIL (the live lock would then be the only barrier to an order,
    SAFE-05, F4). SINGLE_KEY_FUTURES: true is expected (PASS, with a note that the key can place
    futures orders once an order path exists) and false is a WARN. SINGLE_KEY_FULL_TRADING: true is
    a WARN, false is information. Under every model a flag the exchange did not send, or a
    restrictions read that failed, is UNKNOWN, never "off".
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
    return _listed_result(frame, readings, fail_detail=_FUTURES_FAIL_DETAIL_OTHER)


_KEY_MODEL_ONE_KEY: Final = (
    "One key carries trading permissions: any process that can read the Vault can place orders at "
    "the exchange once an order path exists (Phase 5)."
)
_KEY_MODEL_CAPABILITIES: Final = MappingProxyType(
    {
        ExchangeKeyModel.SINGLE_KEY_FUTURES: (
            "Spot, margin and transfer capabilities exist at the exchange that this software never "
            "uses; under this model they must stay off on this key."
        ),
        ExchangeKeyModel.SINGLE_KEY_FULL_TRADING: (
            "This key also holds spot, margin and transfer capabilities that this software never "
            "uses."
        ),
    }
)
_KEY_MODEL_LOCK: Final = (
    "The software live lock (RD-Q-03) still refuses every order. A recorded user departure from "
    f"SC-D03 (two keys), answer '{ANSWER_KEY_MODEL}'. This WARN cannot be silenced and is never "
    "a PASS."
)


def check_key_model(key_model: ExchangeKeyModel) -> CheckResult | None:
    """BX-DC-14: say plainly that one key carries trading permissions (single-key models only).

    Under both single-key models the result is a WARN, always: it takes no facts and no option, so
    no read result and no setting can turn it into a PASS or remove it. Under SEPARATE_READ_TRADE
    there is no such statement to make and the check is absent (``None``).
    """
    if not key_model.is_single_key:
        return None
    return _result(
        CHECK_KEY_MODEL,
        "One API key carries trading permissions",
        CheckStatus.WARN,
        observed=f"key model {key_model.value}: one key reads and carries trading permissions",
        required="separate READ and TRADE keys (SC-D03); one key is a recorded user departure",
        detail=(f"{_KEY_MODEL_ONE_KEY} {_KEY_MODEL_CAPABILITIES[key_model]} {_KEY_MODEL_LOCK}"),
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


def check_ping_info(facts: PublicFacts, max_lag_ms: int = EXCHANGE_INFO_MAX_LAG_MS) -> CheckResult:
    """The public exchangeInfo answered and parsed, with at least one symbol, and is not stale.

    A listing whose own time (``serverTime``) is more than ``max_lag_ms`` behind the exchange clock
    is a WARN: it may be a cached copy that still shows halted symbols as TRADING (review finding
    F5, BX-TIME-03). The skipped symbols and unknown values the adapter noticed are named in the
    result (BX-DC-18); they do not change the status.
    """
    title = "Public exchange info is readable"
    required = "GET /fapi/v1/exchangeInfo answers and parses, with at least one symbol"
    sources = ("BX-FLT-01", "BX-ENV-01", "BX-TIME-03", "BX-DC-18")
    info = facts.exchange_info
    if info is None:
        return _unknown(
            CHECK_PING_INFO,
            title,
            required,
            sources,
            facts.failure("exchange_info"),
            operation="exchange_info",
        )
    trading = sum(1 for spec in info.symbols if spec.status is SymbolStatus.TRADING)
    if not info.symbols:
        return _result(
            CHECK_PING_INFO,
            title,
            CheckStatus.FAIL,
            observed="0 symbols",
            required=required,
            detail="The exchange answered with no symbol; treat the answer as unusable.",
            sources=sources,
        )
    observed = f"{len(info.symbols)} symbols, {trading} in status TRADING"
    notes = _listing_notes(facts.diagnostics)
    lag = facts.diagnostics.info_lag_ms
    if lag is not None and lag > max_lag_ms:
        return _result(
            CHECK_PING_INFO,
            title,
            CheckStatus.WARN,
            observed=f"{observed}; the listing is {format_age(lag)} behind the exchange clock",
            required=f"{required}, from a listing not older than {format_age(max_lag_ms)}",
            detail=(
                "The time inside the answer (exchangeInfo.serverTime) is far behind the exchange "
                "clock, so this may be a cached copy: halted or settling symbols may still show "
                "TRADING and the limits may be old. Do not size an order from it; repeat later. "
                + notes
            ).strip(),
            sources=sources,
        )
    age_note = (
        "The age of the listing could not be determined (no usable clock offset, or no serverTime "
        "in the answer). "
        if lag is None
        else ""
    )
    return _result(
        CHECK_PING_INFO,
        title,
        CheckStatus.PASS,
        observed=observed,
        required=required,
        detail=f"{age_note}{notes}".strip(),
        sources=sources,
    )
