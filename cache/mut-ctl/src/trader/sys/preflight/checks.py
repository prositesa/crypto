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
"""

from collections import Counter
from collections.abc import Mapping
from decimal import Decimal
from typing import Final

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

CHECK_CLOCK: Final = "DP-HC05"
CHECK_POSITION_MODE: Final = "BX-DC-13.position_mode"
CHECK_ASSET_MODE: Final = "BX-DC-13.asset_mode"
CHECK_CAN_TRADE: Final = "BX-DC-13.can_trade"
CHECK_MARGIN_TYPE: Final = "BX-DC-13.margin_type"
CHECK_LEVERAGE_CAP: Final = "BX-DC-13.leverage_cap"
CHECK_AUTO_ADD_MARGIN: Final = "RK-07.auto_add_margin"
CHECK_FOREIGN_STATE: Final = "BX-DC-13.foreign_state"
CHECK_KEY_TRANSFER_FLAGS: Final = "BX-DC-14.no_withdrawal_or_transfer"
CHECK_KEY_TRADING_SCOPE: Final = "BX-DC-14.trading_scope"
CHECK_KEY_FUTURES: Final = "BX-DC-14.futures_permission"
CHECK_SQLITE: Final = "DP-HC01"
CHECK_PING_TIME: Final = "PING.server_time"
CHECK_PING_INFO: Final = "PING.exchange_info"

MAX_LISTED: Final = 10
"""Most names listed in one line of a report before "and N more". Engineering bound."""
_HALF: Final = 2
_NO_FAILURE_RECORDED: Final = (
    "no answer and no failure recorded (internal error); treated as unknown"
)

_RV_PROBE_15: Final = "BX-PROBE-15"


# --- small helpers -------------------------------------------------------------------------------


def format_decimal(value: Decimal) -> str:
    """A Decimal as plain digits (no exponent), without trailing zeros."""
    text = format(value.normalize(), "f")
    return "0" if text in {"-0", ""} else text


def ns_to_ms(nanoseconds: int) -> int:
    """Nanoseconds to whole milliseconds, rounded half away from zero (integers only)."""
    sign = -1 if nanoseconds < 0 else 1
    return sign * ((abs(nanoseconds) + NS_PER_MS // _HALF) // NS_PER_MS)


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
    """DP-HC05: the measured clock offset is usable and below the alarm (BX-DC-10, BX-TIME-01)."""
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
    only_no_sample = set(offset.reasons) == {OffsetReason.NO_SAMPLE}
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


def check_leverage_cap(facts: ExchangeFacts, cap: int) -> CheckResult:
    """BX-DC-13: leverage of every symbol in scope is at most ``cap``."""
    title = "Leverage is within the cap"
    required = f"leverage at most {cap}x"
    sources = ("BX-DC-13", "BX-ACC-04", "RK-L09")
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


# --- API key restrictions -------------------------------------------------------------------------


def _restrictions_unknown(
    check_id: str, title: str, required: str, sources: tuple[str, ...], facts: ExchangeFacts
) -> CheckResult:
    return _unknown(
        check_id,
        title,
        required,
        sources,
        facts.failure("api_permissions"),
        operation="api_permissions",
        extra=(
            f". Whether a futures key may call this endpoint is unproven ({_RV_PROBE_15}); "
            "UNKNOWN is never read as 'no permission'."
        ),
    )


def _flag_names(flags: Mapping[str, bool | None], *, value: bool | None) -> list[str]:
    return [name for name, flag in flags.items() if flag is value]


def check_key_transfer_flags(facts: ExchangeFacts) -> CheckResult:
    """BX-DC-14: withdrawal, internal transfer and universal transfer are explicitly off."""
    title = "API key has no withdrawal or transfer permission"
    required = "enableWithdrawals, enableInternalTransfer, permitsUniversalTransfer all false"
    sources = ("BX-DC-14", "BX-SEC-05", "BX-SEC-06", _RV_PROBE_15)
    restrictions = facts.restrictions
    if restrictions is None:
        return _restrictions_unknown(CHECK_KEY_TRANSFER_FLAGS, title, required, sources, facts)
    flags: dict[str, bool | None] = {
        "enableWithdrawals": restrictions.enable_withdrawals,
        "enableInternalTransfer": restrictions.enable_internal_transfer,
        "permitsUniversalTransfer": restrictions.permits_universal_transfer,
    }
    on = _flag_names(flags, value=True)
    unsaid = _flag_names(flags, value=None)
    if on:
        return _result(
            CHECK_KEY_TRANSFER_FLAGS,
            title,
            CheckStatus.FAIL,
            observed="ON: " + ", ".join(on),
            required=required,
            detail=(
                "Remove the permission at the exchange (API Management) before any use. The "
                "program never changes it. accountConfig.canWithdraw is not evidence (BX-SEC-06)."
            ),
            sources=sources,
        )
    if unsaid or not restrictions.withdrawal_disabled:
        return _result(
            CHECK_KEY_TRANSFER_FLAGS,
            title,
            CheckStatus.UNKNOWN,
            observed="not reported: " + ", ".join(unsaid),
            required=required,
            detail="Only an explicit false passes; a flag the exchange did not send is not 'off'.",
            sources=sources,
        )
    return _result(
        CHECK_KEY_TRANSFER_FLAGS,
        title,
        CheckStatus.PASS,
        observed="all three false",
        required=required,
        detail="As the exchange reports them; the field semantics are not independently proven.",
        sources=sources,
    )


def check_key_trading_scope(facts: ExchangeFacts) -> CheckResult:
    """BX-DC-14: spot, margin and portfolio-margin trading are explicitly off on this key."""
    title = "API key has no spot, margin or portfolio-margin trading"
    required = "enableSpotAndMarginTrading, enableMargin, enablePortfolioMarginTrading all false"
    sources = ("BX-DC-14", "BX-SEC-05", _RV_PROBE_15)
    restrictions = facts.restrictions
    if restrictions is None:
        return _restrictions_unknown(CHECK_KEY_TRADING_SCOPE, title, required, sources, facts)
    flags: dict[str, bool | None] = {
        "enableSpotAndMarginTrading": restrictions.enable_spot_and_margin_trading,
        "enableMargin": restrictions.enable_margin,
        "enablePortfolioMarginTrading": restrictions.enable_portfolio_margin_trading,
    }
    on = _flag_names(flags, value=True)
    unsaid = _flag_names(flags, value=None)
    if on:
        return _result(
            CHECK_KEY_TRADING_SCOPE,
            title,
            CheckStatus.FAIL,
            observed="ON: " + ", ".join(on),
            required=required,
            detail="Remove these permissions at the exchange (API Management).",
            sources=sources,
        )
    if unsaid or not restrictions.trading_scope_clean:
        return _result(
            CHECK_KEY_TRADING_SCOPE,
            title,
            CheckStatus.UNKNOWN,
            observed="not reported: " + ", ".join(unsaid),
            required=required,
            detail="Only an explicit false passes; a flag the exchange did not send is not 'off'.",
            sources=sources,
        )
    return _result(
        CHECK_KEY_TRADING_SCOPE,
        title,
        CheckStatus.PASS,
        observed="all three false",
        required=required,
        sources=sources,
    )


def check_key_futures_permission(facts: ExchangeFacts) -> CheckResult:
    """Advisory for a READ key: the futures permission may allow futures orders. Never a FAIL."""
    title = "READ key: futures permission"
    required = "advisory: a read key should not be able to trade futures"
    sources = ("BX-DC-14", "BX-SEC-04", _RV_PROBE_15)
    restrictions: ApiRestrictions | None = facts.restrictions
    if restrictions is None or restrictions.enable_futures is None:
        return _result(
            CHECK_KEY_FUTURES,
            title,
            CheckStatus.WARN,
            observed="enableFutures not reported",
            required=required,
            detail="Could not be read; see the API restriction checks. Never counted as 'off'.",
            sources=sources,
        )
    if restrictions.enable_futures:
        return _result(
            CHECK_KEY_FUTURES,
            title,
            CheckStatus.WARN,
            observed="enableFutures true",
            required=required,
            detail=(
                "With the futures permission on, the exchange would accept an order signed with "
                "this key. This program cannot send one (live lock), but prefer a key whose "
                "futures permission is off if reads still work without it (unproven)."
            ),
            sources=sources,
        )
    return _result(
        CHECK_KEY_FUTURES,
        title,
        CheckStatus.PASS,
        observed="enableFutures false",
        required=required,
        sources=sources,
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


def check_ping_info(facts: PublicFacts) -> CheckResult:
    """The public exchangeInfo endpoint answered and parsed, with at least one symbol."""
    title = "Public exchange info is readable"
    required = "GET /fapi/v1/exchangeInfo answers and parses, with at least one symbol"
    sources = ("BX-FLT-01", "BX-ENV-01")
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
    return _result(
        CHECK_PING_INFO,
        title,
        CheckStatus.PASS,
        observed=f"{len(info.symbols)} symbols, {trading} in status TRADING",
        required=required,
        sources=sources,
    )
