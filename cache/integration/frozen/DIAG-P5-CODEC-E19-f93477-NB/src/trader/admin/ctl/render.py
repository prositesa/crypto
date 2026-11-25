"""Plain-text rendering of the preflight reports and of the facts behind them.

Owner document: DEPLOYMENT_DESKTOP.md 8.3 (every failure prints the check name, the measured value
    and the fix), research/binance.md BX-DC-13 and BX-DC-14 (what is checked), SECURITY.md
    section 12 (nothing that is a secret is printed), README RD-Q-30 (foreign state is reported).
Filled in: Phase 2 (AR-P-02); the key model section was added in the Phase 2 follow-up of
    2026-10-10 (answer "Key model 2026-10-10").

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
from collections.abc import Mapping, Sequence
from types import MappingProxyType
from typing import Final

from trader.adapters.base.interface import ReadDiagnostics
from trader.adapters.binance.budget import BAN_MAXIMUM_S, BAN_MINIMUM_S, THROTTLE_DEFAULT_S
from trader.admin.ctl.exit_codes import EXIT_OK, EXIT_UNVERIFIED, exit_code_for
from trader.admin.ctl.preflight.checks import (
    ANSWER_KEY_MODEL,
    UTC_TEXT_FORMAT,
    figures_text,
    format_age,
    format_decimal,
    listed,
    ns_to_ms,
    recovery_text,
    unknown_value_texts,
)
from trader.admin.ctl.preflight.facts import ExchangeFacts, PublicFacts, ReadFailure
from trader.admin.ctl.preflight.model import (
    CheckResult,
    CheckStatus,
    NotVerified,
    PreflightReport,
    ProbeAnswer,
)
from trader.admin.ctl.preflight.runner import PublicRun, StatusRun
from trader.admin.ctl.wiring import ReadKeyInfo
from trader.config.keys import SEC_EXCHANGE_KEY_MODEL
from trader_domain.clock import NS_PER_MS, NS_PER_S, OffsetEstimate, utc_datetime_from_ns
from trader_domain.exchange_models import (
    AccountConfig,
    AlgoOrder,
    ApiRestrictions,
    ApiTradingStatus,
    Balance,
    BookTickers,
    CoinMHoldings,
    CoinMOrder,
    CoinMPosition,
    ExchangeInfo,
    Order,
    Position,
    SymbolConfig,
    SymbolStatus,
    TradingIndicator,
    WorkingOrders,
)
from trader_domain.key_model import ExchangeKeyModel
from trader_domain.outcomes import HTTP_TEAPOT_BAN

LINE_WIDTH: Final = 100
"""Columns of a report line. Engineering bound, no document id."""
MAX_ROWS: Final = 25
"""Most rows of one table (balances, positions, orders) before "and N more"."""
TIME_FORMAT: Final = UTC_TEXT_FORMAT
INDENT: Final = "  "
DETAIL_INDENT: Final = "           "
ITEM_INDENT: Final = "      "
NOT_READ: Final = "not read"
_REPLACEMENT: Final = "?"
_ASSET_COLUMN: Final = 12
_SYMBOL_COLUMN: Final = 14
_FIELD_COLUMN: Final = 22
_INDICATOR_COLUMN: Final = 8
_LOCK_COLUMN: Final = 12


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


def _coin_m_position_row(position: CoinMPosition) -> str:
    return (
        f"{INDENT}{position.symbol:<{_SYMBOL_COLUMN}}position  {position.position_side.value:<6}"
        f"quantity {format_decimal(position.position_amount)}"
    )


def _coin_m_order_row(order: CoinMOrder) -> str:
    number = "" if order.order_id is None else f"  order {order.order_id}"
    side = order.position_side.value
    return f"{INDENT}{order.symbol:<{_SYMBOL_COLUMN}}working order  {side}{number}"


def coin_m_lines(holdings: CoinMHoldings | None, failure: ReadFailure | None) -> list[str]:
    """The COIN-M side as the exchange reports it: rows with a quantity and the working orders.

    A flat row is counted, not listed. A side that was not read is "not read" with the reason,
    never "none" (BX-DC-06).
    """
    lines = _title("COIN-M SIDE (COIN-M host; position mode is shared with USD-M)")
    if holdings is None:
        return lines + _not_read(failure)
    held = sorted(holdings.held_positions, key=lambda p: (p.symbol, p.position_side.value))
    orders = sorted(holdings.working_orders, key=lambda o: (o.symbol, o.order_id or 0))
    lines.append(
        f"{INDENT}{len(holdings.positions)} position rows, {len(held)} with a quantity; "
        f"{len(orders)} working orders"
    )
    rows = [_coin_m_position_row(p) for p in held] + [_coin_m_order_row(o) for o in orders]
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


def _indicator_row(entry: TradingIndicator, now_ms: int) -> str:
    state = "LOCKED" if entry.is_locked else "not locked"
    figures = figures_text(entry)
    shown = f"  ({figures})" if figures else ""
    marker = "  BLOCKS TRADING" if entry.blocks_trading(now_ms) else ""
    return (
        f"{INDENT}{entry.scope:<{_SYMBOL_COLUMN}}{entry.indicator:<{_INDICATOR_COLUMN}}"
        f"{state:<{_LOCK_COLUMN}}{recovery_text(entry, now_ms)}{shown}{marker}"
    )


def trading_status_lines(status: ApiTradingStatus | None, failure: ReadFailure | None) -> list[str]:
    """The entries of GET /fapi/v1/apiTradingStatus, those that block trading first."""
    lines = _title("TRADING STATUS (apiTradingStatus, as the exchange reports it)")
    if status is None:
        return lines + _not_read(failure)
    now_ms = status.as_of_ms
    blocking = len(status.blocking())
    if not status.indicators:
        return [*lines, f"{INDENT}the exchange reports no indicator"]
    lines.append(f"{INDENT}{len(status.indicators)} indicators, {blocking} blocking trading")
    ordered = sorted(
        status.indicators,
        key=lambda e: (not e.blocks_trading(now_ms), e.scope, e.indicator),
    )
    lines.extend(_indicator_row(entry, now_ms) for entry in ordered[:MAX_ROWS])
    return lines + _more(min(len(ordered), MAX_ROWS), len(ordered))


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
        ("enableVanillaOptions", restrictions.enable_vanilla_options),
        ("enableFixApiTrade", restrictions.enable_fix_api_trade),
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


_STAMP_OBSERVATION: Final = (
    "an observation only, not a freshness proof: Binance has been seen to serve a fixed stamp "
    "here while the content was current, so the check compares the listing with the live book"
)


def _stamp_text(lag_ms: int | None) -> str:
    """The ``exchangeInfo.serverTime`` observation: how far the stamp is from the exchange clock."""
    if lag_ms is None:
        return (
            "listing stamp (exchangeInfo.serverTime): not determined (no usable clock offset or "
            f"no time in the answer); {_STAMP_OBSERVATION}"
        )
    side = "behind" if lag_ms >= 0 else "ahead of"
    return (
        f"listing stamp (exchangeInfo.serverTime): {format_age(abs(lag_ms))} {side} the exchange "
        f"clock; {_STAMP_OBSERVATION}"
    )


def diagnostics_lines(
    diagnostics: ReadDiagnostics, failure: ReadFailure | None, *, listing: bool
) -> list[str]:
    """What the reads noticed and this code did not understand (BX-DC-18, review finding F5).

    Always printed, with "none" when nothing was noticed, so that silence cannot be mistaken for
    "not looked at". ``listing`` adds the facts of the listing reads: the stamp of ``exchangeInfo``
    as an observation (it is NOT used to judge the listing), the symbols that were left out of the
    listing and the rows that were left out of the live book.
    """
    lines = _title("READ NOTES (what this code did not understand)")
    if failure is not None:
        return lines + _not_read(failure)
    unknown = unknown_value_texts(diagnostics)
    if unknown:
        lines += _wrapped(
            f"unknown enumeration values: {len(unknown)}; read as UNKNOWN, never as success: "
            + listed(unknown)
        )
    else:
        lines.append(f"{INDENT}unknown enumeration values: none")
    if not listing:
        return lines
    lines += _wrapped(_stamp_text(diagnostics.info_lag_ms))
    skipped = diagnostics.skipped_symbols
    if skipped:
        lines += _wrapped(
            f"symbols left out of the listing: {len(skipped)}; not tradable here: {listed(skipped)}"
        )
    else:
        lines.append(f"{INDENT}symbols left out of the listing: none")
    rows = diagnostics.skipped_book_rows
    if rows:
        lines += _wrapped(f"rows left out of the live book: {len(rows)}; not used: {listed(rows)}")
    else:
        lines.append(f"{INDENT}rows left out of the live book: none")
    return lines


def book_lines(book: BookTickers | None, failure: ReadFailure | None) -> list[str]:
    """Size of the live order books the listing is confirmed against."""
    lines = _title("LIVE BOOK (best bid and ask of every symbol, public)")
    if book is None:
        return lines + _not_read(failure)
    lines.append(f"{INDENT}{len(book.rows)} symbols with a live book row")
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


def _hold_off_seconds(failure: ReadFailure) -> int:
    """The wait this failure asks for: its ``Retry-After``, else the least that can help.

    Without a ``Retry-After`` a ban (HTTP 418) counts as the shortest documented ban (BX-RL-03) and
    anything else as one request-weight window (BX-RL-01). Bounded to the longest documented ban.
    """
    given = failure.retry_after_s
    if given is None:
        banned = failure.outcome is not None and failure.outcome.http_status == HTTP_TEAPOT_BAN
        given = BAN_MINIMUM_S if banned else THROTTLE_DEFAULT_S
    return min(given, BAN_MAXIMUM_S)


def wait_lines(failures: Mapping[str, ReadFailure], created_utc_ns: int) -> list[str]:
    """Tell the person how long to hold off when the exchange limited or banned this IP (SAFE-03).

    The budget that refuses requests during a ban lives in the process, and every run of a command
    is a new process, so a re-run would send fresh requests into an active ban. Nothing is written
    to disk; the only protection is this notice. The moment is the report's own (UTC), which is
    never earlier than the answer, so the time shown is never too early.
    """
    holding = [failure for failure in failures.values() if failure.must_hold_off]
    if not holding:
        return []
    longest = max(holding, key=_hold_off_seconds)
    seconds = _hold_off_seconds(longest)
    until = utc_datetime_from_ns(created_utc_ns + seconds * NS_PER_S).strftime(TIME_FORMAT)
    status = None if longest.outcome is None else longest.outcome.http_status
    banned = status == HTTP_TEAPOT_BAN
    shown = "" if status is None else f" (HTTP {status})"
    lines = _title("WAIT BEFORE RUNNING AGAIN")
    lines += _wrapped(
        f"The exchange {'banned' if banned else 'limited'} this IP address{shown}. Do not run "
        f"any command that contacts the exchange again before {until}."
    )
    if longest.retry_after_s is not None:
        lines += _wrapped(f"The exchange asked for a wait of {seconds} s (its Retry-After).")
    else:
        floor = (
            "a ban lasts from 2 minutes to 3 days, BX-RL-03"
            if banned
            else "the request-weight window is 60 s, BX-RL-01"
        )
        lines += _wrapped(
            f"The exchange sent no Retry-After, so {seconds} s is only a minimum ({floor}). If the "
            "next run is refused too, wait longer."
        )
    lines += _wrapped(
        "This program does not remember the wait between runs: a new run starts with no ban in "
        "memory and would send requests into it. Whether requests sent during a ban lengthen it "
        "is not established; do not find out."
    )
    return lines


def _warned_ids(report: PreflightReport) -> list[str]:
    """The ids of the checks that ended WARN, in report order."""
    return [check.check_id for check in report.with_status(CheckStatus.WARN)]


def verdict_lines(report: PreflightReport) -> list[str]:
    """The result, the exit code and the sentences that say how far the result reaches.

    A WARN passes, but a pass that hides one is not honest (SAFE-05): the head says "PASSED with
    WARN" and every verdict names the WARN checks.
    """
    code = exit_code_for(report)
    counts = report.counts()
    total = len(report.checks)
    summary = _count_summary(report)
    warned = _warned_ids(report)
    if code == EXIT_OK:
        passed = counts[CheckStatus.PASS] + counts[CheckStatus.WARN]
        label = "PASSED with WARN" if warned else "PASSED"
        head = f"{label}: {passed} of {total} checks passed ({summary})."
    elif code == EXIT_UNVERIFIED:
        head = (
            f"NOT VERIFIED: nothing failed, but {counts[CheckStatus.UNKNOWN]} of {total} checks "
            f"could not be verified ({summary}). UNKNOWN is never a pass."
        )
    else:
        head = f"FAILED: {counts[CheckStatus.FAIL]} of {total} checks failed ({summary})."
    lines = _title("RESULT")
    lines += _wrapped(head)
    if warned:
        lines += _wrapped(f"WARN (it passes; read its reason under CHECKS): {', '.join(warned)}.")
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


def _key_line(key: ReadKeyInfo, key_model: ExchangeKeyModel) -> list[str]:
    role = "exchange key" if key_model.is_single_key else "read key"
    return _wrapped(
        f"{role} '{key.label}' ({key.algorithm}), public-key fingerprint {key.short_fingerprint}"
        "...; its API key id is stored and is never shown"
    )


_KEY_MODEL_SUMMARY: Final = MappingProxyType(
    {
        ExchangeKeyModel.SEPARATE_READ_TRADE: (
            "this key is the READ key (SECURITY SC-D03): it reads only, so every trading and "
            "transfer permission must be off."
        ),
        ExchangeKeyModel.SINGLE_KEY_FUTURES: (
            "one key reads and may trade Futures (a recorded departure from SC-D03, answer "
            f"'{ANSWER_KEY_MODEL}'). Spot and Margin trading, Margin, Universal Transfer, Options "
            "and FIX API trading must be off (FAIL otherwise)."
        ),
        ExchangeKeyModel.SINGLE_KEY_FULL_TRADING: (
            "one key keeps every trading permission by your decision (a recorded departure from "
            f"SC-D03, answer '{ANSWER_KEY_MODEL}'): Reading, Futures, Spot and Margin trading, "
            "Margin, Universal Transfer. Each one that is on is a WARN, and so is Futures when it "
            "is off (the product trades futures only). Options and FIX API trading are named by "
            "no decision of yours: each one that is on is a WARN, to be seen and decided."
        ),
    }
)
_KEY_MODEL_EVERY: Final = (
    "Under every key model withdrawals, internal transfer and portfolio margin must be off "
    "(FAIL otherwise)."
)
_KEY_MODEL_SINGLE_KEY: Final = (
    "Any process that can read the Vault can place orders at the exchange once an order path "
    "exists. The software live lock still refuses every order. The WARN BX-DC-14.key_model says "
    "so in the checks and cannot be silenced."
)
_KEY_MODEL_IN_FORCE: Final = (
    f"The model comes from the configuration key {SEC_EXCHANGE_KEY_MODEL.name}. Until the stored "
    "configuration is read (Phase 5) the model in force is the default, "
    f"{ExchangeKeyModel.SINGLE_KEY_FULL_TRADING.value}. There is deliberately no command-line "
    "switch for it."
)


def key_model_lines(key_model: ExchangeKeyModel) -> list[str]:
    """The key model in force and what it means for the permissions of the key."""
    lines = _title(f"KEY MODEL ({SEC_EXCHANGE_KEY_MODEL.name})")
    lines += _wrapped(f"{key_model.value}: {_KEY_MODEL_SUMMARY[key_model]}")
    lines += _wrapped(_KEY_MODEL_EVERY)
    if key_model.is_single_key:
        lines += _wrapped(_KEY_MODEL_SINGLE_KEY)
    lines += _wrapped(_KEY_MODEL_IN_FORCE)
    return lines


def finish(lines: Sequence[str]) -> list[str]:
    """Make every line safe for any console (the last step before anything is printed)."""
    return [safe_text(line) for line in lines]


# --- the two reports ---------------------------------------------------------------------------


def status_report_lines(run: StatusRun, key: ReadKeyInfo) -> list[str]:
    """The full ``exchange status`` output as lines."""
    facts = run.facts
    report = run.report
    lines = _header(report) + _key_line(key, run.key_model)
    lines += key_model_lines(run.key_model)
    lines += clock_lines(facts.offset, facts.failure("server_time_offset"))
    lines += account_mode_lines(facts.account_config, facts.failure("account_config"))
    lines += balance_lines(facts)
    lines += position_lines(facts.positions, facts.failure("positions"))
    lines += order_lines(facts.working_orders, facts.failure("open_orders"))
    lines += coin_m_lines(facts.coin_m, facts.failure("coin_m_holdings"))
    lines += symbol_lines(facts)
    lines += trading_status_lines(facts.trading_status, facts.failure("api_trading_status"))
    lines += restriction_lines(facts.restrictions, facts.failure("api_permissions"))
    lines += exchange_info_lines(facts.exchange_info, facts.failure("exchange_info"))
    lines += book_lines(facts.book_tickers, facts.failure("book_tickers"))
    lines += diagnostics_lines(facts.diagnostics, facts.failure("diagnostics"), listing=True)
    lines += _checks_section(report)
    lines += not_verified_lines(report.not_verified)
    lines += probe_lines(report.probes)
    lines += wait_lines(facts.failures, report.created_utc_ns)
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
    lines += book_lines(facts.book_tickers, facts.failure("book_tickers"))
    lines += diagnostics_lines(facts.diagnostics, facts.failure("diagnostics"), listing=True)
    lines += _checks_section(report)
    lines += not_verified_lines(report.not_verified)
    lines += wait_lines(facts.failures, report.created_utc_ns)
    lines += verdict_lines(report)
    return finish(lines)
