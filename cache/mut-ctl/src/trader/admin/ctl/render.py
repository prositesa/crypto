"""Plain-text rendering of the preflight reports and of the facts behind them.

Owner document: DEPLOYMENT_DESKTOP.md 8.3 (every failure prints the check name, the measured value
    and the fix), research/binance.md BX-DC-13 and BX-DC-14 (what is checked), SECURITY.md
    section 12 (nothing that is a secret is printed), README RD-Q-30 (foreign state is reported).
Filled in: Phase 2 (AR-P-02).

Rules of this module:

* Pure: it takes finished reports and facts and returns lines. It reads no clock, no file, no
  network and no Vault.
* ASCII only. The console of this PC may use a legacy code page (PYTHONUTF8 is unset), and an
  exchange symbol may contain any character (BX-ENV-07). Every line goes through ``safe_text``:
  control characters (an escape sequence in a name would drive the terminal) become ``?`` and
  non-ASCII characters become backslash escapes.
* No secret and no account identifier: the models carry neither (the API key id and the account
  group id are never passed here), and the only key fact shown is the short fingerprint of the
  PUBLIC key.
* A fact that was not read is shown as "not read" with the reason, never as "none".
"""

import textwrap
from collections.abc import Sequence
from typing import Final

from trader.admin.ctl.exit_codes import EXIT_OK, EXIT_UNVERIFIED, exit_code_for
from trader.admin.ctl.wiring import ReadKeyInfo
from trader.sys.preflight.checks import format_decimal, ns_to_ms
from trader.sys.preflight.facts import ExchangeFacts, PublicFacts, ReadFailure
from trader.sys.preflight.model import (
    CheckResult,
    CheckStatus,
    NotVerified,
    PreflightReport,
    ProbeAnswer,
)
from trader.sys.preflight.runner import PublicRun, StatusRun
from trader_domain.clock import NS_PER_MS, OffsetEstimate, utc_datetime_from_ns
from trader_domain.exchange_models import (
    AccountConfig,
    AlgoOrder,
    ApiRestrictions,
    Balance,
    ExchangeInfo,
    Order,
    Position,
    SymbolConfig,
    SymbolStatus,
    WorkingOrders,
)

LINE_WIDTH: Final = 100
"""Columns of a report line. Engineering bound, no document id."""
MAX_ROWS: Final = 25
"""Most rows of one table (balances, positions, orders) before "and N more"."""
TIME_FORMAT: Final = "%Y-%m-%d %H:%M:%S UTC"
INDENT: Final = "  "
DETAIL_INDENT: Final = "           "
ITEM_INDENT: Final = "      "
NOT_READ: Final = "not read"
_REPLACEMENT: Final = "?"
_ASSET_COLUMN: Final = 12
_SYMBOL_COLUMN: Final = 14
_FIELD_COLUMN: Final = 22


def safe_text(text: str) -> str:
    """``text`` made safe for any console: no control character, nothing outside ASCII."""
    printable = "".join(char if char.isprintable() else _REPLACEMENT for char in text)
    return printable.encode("ascii", "backslashreplace").decode("ascii")


def _wrapped(text: str, *, indent: str = INDENT, hanging: str | None = None) -> list[str]:
    """``text`` wrapped to the line width, the first line after ``indent``."""
    subsequent = indent if hanging is None else hanging
    lines = textwrap.wrap(
        text,
        width=LINE_WIDTH,
        initial_indent=indent,
        subsequent_indent=subsequent,
        break_long_words=True,
        break_on_hyphens=False,
    )
    return lines or [indent.rstrip()]


def _title(text: str) -> list[str]:
    return ["", text]


def _failure_text(failure: ReadFailure | None) -> str:
    return "no reason recorded" if failure is None else failure.summary


def _not_read(failure: ReadFailure | None) -> list[str]:
    return _wrapped(f"{NOT_READ}: {_failure_text(failure)}")


def _more(shown: int, total: int) -> list[str]:
    extra = total - shown
    return [f"{INDENT}... and {extra} more"] if extra > 0 else []


def _yes_no(*, flag: bool) -> str:
    return "yes" if flag else "no"


def _flag_text(*, flag: bool | None) -> str:
    if flag is None:
        return "not reported"
    return "true" if flag else "false"


# --- sections of the facts -----------------------------------------------------------------------


def clock_lines(offset: OffsetEstimate | None, failure: ReadFailure | None) -> list[str]:
    """The measured offset of this PC against the exchange, its uncertainty and its state."""
    lines = _title("CLOCK (this PC against the exchange)")
    if offset is None:
        return lines + _not_read(failure)
    if offset.offset_ns is None or offset.uncertainty_ns is None:
        lines.append(f"{INDENT}no usable sample; state {offset.state.value}")
    else:
        lines.append(
            f"{INDENT}offset {ns_to_ms(offset.offset_ns):+d} ms (exchange minus this PC), "
            f"uncertainty +/-{ns_to_ms(offset.uncertainty_ns)} ms"
        )
        lines.append(f"{INDENT}state {offset.state.value}")
    if offset.reasons:
        lines += _wrapped("reasons: " + ", ".join(reason.value for reason in offset.reasons))
    lines.append(f"{INDENT}samples usable {offset.samples_usable} of {offset.samples_held} held")
    return lines


def account_mode_lines(config: AccountConfig | None, failure: ReadFailure | None) -> list[str]:
    """Position mode, asset mode and the trading flag of the account."""
    lines = _title("ACCOUNT MODES")
    if config is None:
        return lines + _not_read(failure)
    lines.append(f"{INDENT}position mode  {'one-way' if config.is_one_way else 'HEDGE'}")
    lines.append(f"{INDENT}asset mode     {'single-asset' if config.is_single_asset else 'MULTI'}")
    lines.append(f"{INDENT}can trade      {_yes_no(flag=config.can_trade)}")
    return lines


def _balance_row(balance: Balance) -> str:
    return (
        f"{INDENT}{balance.asset:<{_ASSET_COLUMN}}"
        f"wallet {format_decimal(balance.wallet_balance)}"
        f"   available {format_decimal(balance.available_balance)}"
    )


def balance_lines(facts: ExchangeFacts) -> list[str]:
    """Totals of the account and the assets that hold something."""
    lines = _title("BALANCES")
    account = facts.account
    if account is not None:
        lines.append(
            f"{INDENT}totals  wallet {format_decimal(account.total_wallet_balance)}"
            f"   margin {format_decimal(account.total_margin_balance)}"
            f"   available {format_decimal(account.available_balance)}"
        )
        if account.total_unrealized_pnl is not None:
            lines.append(f"{INDENT}unrealized PnL {format_decimal(account.total_unrealized_pnl)}")
    else:
        lines += _wrapped(
            "totals " + NOT_READ + ": " + _failure_text(facts.failure("account_snapshot"))
        )
    balances = facts.balances
    if balances is None:
        return lines + _wrapped(
            "assets " + NOT_READ + ": " + _failure_text(facts.failure("balances"))
        )
    held = sorted(
        (b for b in balances if b.wallet_balance != 0 or b.available_balance != 0),
        key=lambda balance: balance.asset,
    )
    lines.extend(_balance_row(balance) for balance in held[:MAX_ROWS])
    lines += _more(min(len(held), MAX_ROWS), len(held))
    empty = len(balances) - len(held)
    if not held:
        lines.append(f"{INDENT}no asset holds a balance")
    if empty:
        lines.append(f"{INDENT}({empty} assets with a zero balance are not listed)")
    return lines


def _position_row(position: Position) -> str:
    liquidation = (
        "none" if position.liquidation_price == 0 else format_decimal(position.liquidation_price)
    )
    return (
        f"{INDENT}{position.symbol:<{_SYMBOL_COLUMN}}{position.direction.value:<6}"
        f"size {format_decimal(abs(position.position_amount))}"
        f"  entry {format_decimal(position.entry_price)}"
        f"  mark {format_decimal(position.mark_price)}"
        f"  uPnL {format_decimal(position.unrealized_pnl)}"
        f"  liquidation {liquidation}"
    )


def position_lines(
    positions: tuple[Position, ...] | None, failure: ReadFailure | None
) -> list[str]:
    """The open positions (a flat row of the exchange is not listed)."""
    lines = _title("OPEN POSITIONS")
    if positions is None:
        return lines + _not_read(failure)
    opened = sorted((p for p in positions if p.is_open), key=lambda p: p.symbol)
    if not opened:
        return [*lines, f"{INDENT}none"]
    lines.extend(_position_row(position) for position in opened[:MAX_ROWS])
    return lines + _more(min(len(opened), MAX_ROWS), len(opened))


def _flags(*, reduce_only: bool, close_position: bool) -> str:
    names = [
        name for name, on in (("reduceOnly", reduce_only), ("closePosition", close_position)) if on
    ]
    return f"  [{', '.join(names)}]" if names else ""


def _order_row(order: Order) -> str:
    return (
        f"{INDENT}{order.symbol:<{_SYMBOL_COLUMN}}normal  {order.side.value:<5}"
        f"{order.order_type.value:<20}qty {format_decimal(order.original_quantity)}"
        f" (filled {format_decimal(order.executed_quantity)})"
        f"  price {format_decimal(order.price)}"
        f"{_flags(reduce_only=order.reduce_only, close_position=order.close_position)}"
    )


def _algo_row(order: AlgoOrder) -> str:
    return (
        f"{INDENT}{order.symbol:<{_SYMBOL_COLUMN}}algo    {order.side.value:<5}"
        f"{order.order_type.value:<20}qty {format_decimal(order.quantity)}"
        f"  trigger {format_decimal(order.trigger_price)}  status {order.status.value}"
        f"{_flags(reduce_only=order.reduce_only, close_position=order.close_position)}"
    )


def order_lines(working: WorkingOrders | None, failure: ReadFailure | None) -> list[str]:
    """The working orders of BOTH stores (the normal store and the algo store)."""
    lines = _title("WORKING ORDERS (both stores)")
    if working is None:
        return lines + _not_read(failure)
    lines.append(f"{INDENT}normal store {len(working.normal)}   algo store {len(working.algo)}")
    rows = [_order_row(o) for o in sorted(working.normal, key=lambda o: (o.symbol, o.order_id))]
    rows += [_algo_row(o) for o in sorted(working.algo, key=lambda o: (o.symbol, o.algo_id))]
    lines.extend(rows[:MAX_ROWS])
    return lines + _more(min(len(rows), MAX_ROWS), len(rows))


def _symbol_row(config: SymbolConfig) -> str:
    flag = config.is_auto_add_margin
    auto = "not reported" if flag is None else _yes_no(flag=flag)
    return (
        f"{INDENT}{config.symbol:<{_SYMBOL_COLUMN}}margin {config.margin_type.value:<9}"
        f"leverage {config.leverage}x  auto-add margin {auto}"
    )


def symbol_lines(facts: ExchangeFacts) -> list[str]:
    """Margin type and leverage of the symbols in scope."""
    lines = _title("SYMBOLS IN SCOPE")
    if not facts.margin_scope:
        return [*lines, f"{INDENT}none (the account uses no symbol and none was named)"]
    if facts.symbol_configs is None:
        return lines + _not_read(facts.failure("symbol_config"))
    by_symbol = {config.symbol: config for config in facts.symbol_configs}
    rows = [
        _symbol_row(by_symbol[symbol])
        if symbol in by_symbol
        else f"{INDENT}{symbol:<{_SYMBOL_COLUMN}}not listed by the exchange"
        for symbol in facts.margin_scope
    ]
    lines.extend(rows[:MAX_ROWS])
    return lines + _more(min(len(rows), MAX_ROWS), len(rows))


def restriction_lines(
    restrictions: ApiRestrictions | None, failure: ReadFailure | None
) -> list[str]:
    """The flags of GET /sapi/v1/account/apiRestrictions, exactly as the exchange reports them."""
    lines = _title("API KEY RESTRICTIONS (as the exchange reports them)")
    if restrictions is None:
        return lines + _not_read(failure)
    flags = (
        ("enableReading", restrictions.enable_reading),
        ("enableWithdrawals", restrictions.enable_withdrawals),
        ("enableInternalTransfer", restrictions.enable_internal_transfer),
        ("permitsUniversalTransfer", restrictions.permits_universal_transfer),
        ("enableFutures", restrictions.enable_futures),
        ("enableSpotAndMarginTrading", restrictions.enable_spot_and_margin_trading),
        ("enableMargin", restrictions.enable_margin),
        ("enablePortfolioMarginTrading", restrictions.enable_portfolio_margin_trading),
        ("ipRestrict", restrictions.ip_restrict),
    )
    lines.extend(
        f"{INDENT}{name:<{_FIELD_COLUMN + 8}}{_flag_text(flag=flag)}" for name, flag in flags
    )
    return lines


def exchange_info_lines(info: ExchangeInfo | None, failure: ReadFailure | None) -> list[str]:
    """Size of the listing and the rate limits the exchange reports."""
    lines = _title("EXCHANGE INFO")
    if info is None:
        return lines + _not_read(failure)
    trading = sum(1 for spec in info.symbols if spec.status is SymbolStatus.TRADING)
    lines.append(f"{INDENT}{len(info.symbols)} symbols, {trading} in status TRADING")
    if info.rate_limits:
        text = ", ".join(
            f"{limit.rate_limit_type.value} {limit.limit} per {limit.interval_num} "
            f"{limit.interval.value}"
            for limit in info.rate_limits
        )
        lines += _wrapped("rate limits: " + text)
    return lines


# --- checks, unverified items, probes, verdict ---------------------------------------------------

_STATUS_TAG: Final = {
    CheckStatus.PASS: "[PASS]   ",
    CheckStatus.WARN: "[WARN]   ",
    CheckStatus.FAIL: "[FAIL]   ",
    CheckStatus.UNKNOWN: "[UNKNOWN]",
}


def check_lines(check: CheckResult) -> list[str]:
    """One check: the verdict, the id and title, what was observed, what is required, the fix."""
    lines = _wrapped(
        f"{_STATUS_TAG[check.status]} {check.check_id}  {check.title}",
        hanging=INDENT + DETAIL_INDENT,
    )
    lines += _wrapped(f"observed: {check.observed}", indent=INDENT + DETAIL_INDENT)
    if check.status is not CheckStatus.PASS:
        lines += _wrapped(f"required: {check.required}", indent=INDENT + DETAIL_INDENT)
        lines += _wrapped(f"why/fix:  {check.detail}", indent=INDENT + DETAIL_INDENT)
    elif check.detail:
        lines += _wrapped(f"note:     {check.detail}", indent=INDENT + DETAIL_INDENT)
    return lines


def not_verified_lines(items: Sequence[NotVerified]) -> list[str]:
    """What this run could NOT establish. These items do not change the verdict."""
    if not items:
        return []
    lines = _title("NOT VERIFIED BY THIS RUN (UNPROVEN; none of these is judged above)")
    for item in items:
        lines += _wrapped(f"- {item.item_id}: {item.statement}", hanging=ITEM_INDENT)
        lines += _wrapped(f"why not:  {item.reason}", indent=ITEM_INDENT)
        lines += _wrapped(f"to close: {item.to_close}", indent=ITEM_INDENT)
    return lines


def probe_lines(probes: Sequence[ProbeAnswer]) -> list[str]:
    """What this run found out about the probes of research/binance.md section 16."""
    if not probes:
        return []
    lines = _title("PROBE ANSWERS (only what this run observed)")
    for probe in probes:
        lines += _wrapped(
            f"{probe.probe_id} [{probe.result.value}] {probe.question}", hanging=ITEM_INDENT
        )
        lines += _wrapped(probe.detail, indent=ITEM_INDENT)
    return lines


def _count_summary(report: PreflightReport) -> str:
    counts = report.counts()
    return ", ".join(
        f"{counts[status]} {status.value}"
        for status in CheckStatus
        if counts[status] or status is CheckStatus.PASS
    )


def verdict_lines(report: PreflightReport) -> list[str]:
    """The result, the exit code and the sentences that say how far the result reaches."""
    code = exit_code_for(report)
    counts = report.counts()
    total = len(report.checks)
    summary = _count_summary(report)
    if code == EXIT_OK:
        passed = counts[CheckStatus.PASS] + counts[CheckStatus.WARN]
        head = f"PASSED: {passed} of {total} checks passed ({summary})."
    elif code == EXIT_UNVERIFIED:
        head = (
            f"NOT VERIFIED: nothing failed, but {counts[CheckStatus.UNKNOWN]} of {total} checks "
            f"could not be verified ({summary}). UNKNOWN is never a pass."
        )
    else:
        head = f"FAILED: {counts[CheckStatus.FAIL]} of {total} checks failed ({summary})."
    lines = _title("RESULT")
    lines += _wrapped(head)
    lines += _wrapped(f"exit code {code}")
    lines += _wrapped(
        "This says only that the listed checks gave this result at this moment. It is not a "
        "statement that the account is ready."
    )
    if report.not_verified:
        lines += _wrapped(
            f"{len(report.not_verified)} items are listed under NOT VERIFIED: this run did not "
            "establish them and they are not part of the result."
        )
    lines += _wrapped(
        "This command only reads. It placed no order and changed nothing on the exchange or in "
        "your account."
    )
    return lines


def _checks_section(report: PreflightReport) -> list[str]:
    lines = _title("CHECKS")
    for check in report.checks:
        lines += check_lines(check)
    return lines


def _header(report: PreflightReport) -> list[str]:
    moment = utc_datetime_from_ns(report.created_utc_ns).strftime(TIME_FORMAT)
    return [report.subject, f"{INDENT}at {moment}"]


def _key_line(key: ReadKeyInfo) -> list[str]:
    return _wrapped(
        f"read key '{key.label}' ({key.algorithm}), public-key fingerprint {key.short_fingerprint}"
        "...; its API key id is stored and is never shown"
    )


def finish(lines: Sequence[str]) -> list[str]:
    """Make every line safe for any console (the last step before anything is printed)."""
    return [safe_text(line) for line in lines]


# --- the two reports ---------------------------------------------------------------------------


def status_report_lines(run: StatusRun, key: ReadKeyInfo) -> list[str]:
    """The full ``exchange status`` output as lines."""
    facts = run.facts
    report = run.report
    lines = _header(report) + _key_line(key)
    lines += clock_lines(facts.offset, facts.failure("server_time_offset"))
    lines += account_mode_lines(facts.account_config, facts.failure("account_config"))
    lines += balance_lines(facts)
    lines += position_lines(facts.positions, facts.failure("positions"))
    lines += order_lines(facts.working_orders, facts.failure("open_orders"))
    lines += symbol_lines(facts)
    lines += restriction_lines(facts.restrictions, facts.failure("api_permissions"))
    lines += _checks_section(report)
    lines += not_verified_lines(report.not_verified)
    lines += probe_lines(report.probes)
    lines += verdict_lines(report)
    return finish(lines)


def _server_time_lines(facts: PublicFacts) -> list[str]:
    lines = _title("SERVER TIME")
    if facts.server_time_ms is None:
        return lines + _not_read(facts.failure("server_time"))
    moment = utc_datetime_from_ns(facts.server_time_ms * NS_PER_MS).strftime(TIME_FORMAT)
    return [*lines, f"{INDENT}the exchange says {moment}"]


def ping_report_lines(run: PublicRun) -> list[str]:
    """The full ``exchange ping`` output as lines (no key, no account)."""
    facts = run.facts
    report = run.report
    lines = _header(report)
    lines += _wrapped("public endpoints only: no key was loaded and nothing was signed")
    lines += _server_time_lines(facts)
    lines += clock_lines(facts.offset, facts.failure("server_time_offset"))
    lines += exchange_info_lines(facts.exchange_info, facts.failure("exchange_info"))
    lines += _checks_section(report)
    lines += not_verified_lines(report.not_verified)
    lines += verdict_lines(report)
    return finish(lines)
