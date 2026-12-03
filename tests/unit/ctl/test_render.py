"""The console text of the two reports: complete, honest about what was not read, safe to print.

The renderer is pure. These tests build real runs over the synthetic adapter and read the lines.
"""

import asyncio
import re

import pytest
from hypothesis import given
from hypothesis import strategies as st

from tests.unit.ctl.support import (
    FINGERPRINT,
    ScenarioAdapter,
    key_info,
    new_clock,
    sqlite_record,
)
from tests.unit.exchange_core.support import (
    make_algo,
    make_balance,
    make_order,
    make_position,
    restrictions_fields,
)
from trader.admin.ctl import render
from trader.sys.preflight import (
    PublicRun,
    StatusOptions,
    StatusRun,
    run_exchange_status,
    run_public_probe,
)
from trader.sys.preflight.checks import LeverageCaps
from trader.sys.preflight.report import ConfiguredStatusOptions
from trader_domain.exchange_models import ApiRestrictions
from trader_domain.key_model import ExchangeKeyModel

NAMED = StatusOptions(symbols=("BTCUSDT", "ETHUSDT"))
SECTIONS = (
    "CLOCK (this PC against the exchange)",
    "ACCOUNT MODES",
    "BALANCES",
    "OPEN POSITIONS",
    "WORKING ORDERS (both stores)",
    "SYMBOLS IN SCOPE",
    "TRADING STATUS (apiTradingStatus, as the exchange reports it)",
    "API KEY RESTRICTIONS (as the exchange reports them)",
    "CHECKS",
    "NOT VERIFIED BY THIS RUN",
    "PROBE ANSWERS",
    "RESULT",
)
API_KEY_ID = "ZZ" + "k" * 62


def _status(adapter: ScenarioAdapter, options: StatusOptions = NAMED) -> StatusRun:
    return asyncio.run(
        run_exchange_status(
            adapter, adapter.clock, options, sqlite_record, ExchangeKeyModel.SEPARATE_READ_TRADE
        )
    )


def _lines(adapter: ScenarioAdapter, options: StatusOptions = NAMED) -> list[str]:
    return render.status_report_lines(_status(adapter, options), key_info(API_KEY_ID))


def _text(adapter: ScenarioAdapter, options: StatusOptions = NAMED) -> str:
    return "\n".join(_lines(adapter, options))


def _flat(text: str) -> str:
    """The text with every run of white space (line breaks included) as one space."""
    return " ".join(text.split())


# --- safe_text ------------------------------------------------------------------------------------


def test_control_characters_become_question_marks() -> None:
    assert render.safe_text("a\x1b[31mred\x07\nline\tTab") == "a?[31mred??line?Tab"


def test_non_ascii_becomes_a_visible_escape() -> None:
    assert render.safe_text("BTC币USDT") == "BTC\\u5e01USDT"
    assert render.safe_text("\U0001f600") == "\\U0001f600"


@given(st.text())
def test_safe_text_is_always_printable_ascii(text: str) -> None:
    cleaned = render.safe_text(text)
    assert all(0x20 <= ord(char) < 0x7F for char in cleaned)
    cleaned.encode("cp1256", errors="strict")
    cleaned.encode("cp437", errors="strict")


def test_plain_text_is_unchanged() -> None:
    plain = "Position mode is one-way (BX-DC-13): 3x at 100.50"
    assert render.safe_text(plain) == plain


# --- a full status report ------------------------------------------------------------------------


def test_a_clean_report_has_every_section_in_order() -> None:
    text = _text(ScenarioAdapter(new_clock()))
    positions = [text.index(section) for section in SECTIONS]
    assert positions == sorted(positions)


def test_a_report_built_without_leverage_caps_cannot_say_passed() -> None:
    """F2: with no caps (``leverage_caps_in_force`` gives None) the leverage cap is an UNKNOWN
    check, not a note (the COIN-M side is read and passes). ``exchange status`` hands in the
    limit set's caps (P4 R13), so only a report built without them, like this one, has it."""
    text = _text(ScenarioAdapter(new_clock()))
    flat = _flat(text)
    assert "PASSED" not in text
    assert "NOT VERIFIED: nothing failed, but 1 of 16 checks could not be verified" in flat
    assert "(15 PASS, 1 UNKNOWN)" in flat
    assert "exit code 3" in text
    assert "[PASS]    BX-DC-13.coinm_flat" in text
    assert "[PASS]    BX-DC-13.api_trading_status" in text
    assert "[UNKNOWN] BX-DC-13.leverage_cap" in text
    assert "Pass --max-leverage N" in flat
    assert "not a statement that the account is ready" in flat
    assert "only reads" in flat


LIMIT_SET_CAPS = LeverageCaps(global_cap=5, family_caps={}, source="the limit set (SYNTHETIC)")
"""Caps a caller hands in with ``ConfiguredStatusOptions`` (P4 R13); the numbers are SYNTHETIC."""


def test_a_clean_report_with_the_caps_of_the_limit_set_passes() -> None:
    """P4 R13: caps handed in judge the leverage; a clean account passes."""
    options = ConfiguredStatusOptions(symbols=NAMED.symbols, leverage_caps=LIMIT_SET_CAPS)
    text = _text(ScenarioAdapter(new_clock()), options)
    flat = _flat(text)
    assert "[PASS]    BX-DC-13.leverage_cap" in text
    assert "PASSED" in text
    assert "(16 PASS)" in flat
    assert "exit code 0" in text
    assert "observed: no open position; flat (information): BTCUSDT 3x, ETHUSDT 3x" in flat
    assert "Binance app" not in text


def test_the_notes_are_printed_in_full_and_do_not_hold_a_mandatory_item() -> None:
    text = _text(ScenarioAdapter(new_clock()))
    for item_id in ("NV-FLAG-MEANING", "NV-STORE-HANDLES", "NV-CLOCK-THRESHOLDS"):
        assert item_id in text
    for moved in ("NV-COINM-FLAT", "NV-TRADING-STATUS", "NV-LEVERAGE-CAP"):
        assert moved not in text
    assert "why not:" in text
    assert "to close:" in text
    assert "3 items are listed under NOT VERIFIED" in _flat(text)


def test_only_the_short_fingerprint_of_the_public_key_is_shown() -> None:
    text = _text(ScenarioAdapter(new_clock()))
    assert FINGERPRINT[: render_short()] in text
    assert FINGERPRINT not in text
    assert API_KEY_ID not in text


def render_short() -> int:
    return len(key_info(API_KEY_ID).short_fingerprint)


def test_every_line_fits_the_width() -> None:
    adapter = ScenarioAdapter(new_clock())
    adapter.normal_orders = tuple(make_order(order_id=1000 + n) for n in range(40))
    assert max(len(line) for line in _lines(adapter)) <= render.LINE_WIDTH


def test_all_lines_are_printable_ascii() -> None:
    adapter = ScenarioAdapter(new_clock())
    adapter.position_rows = (make_position(symbol="币安USDT"),)
    for line in _lines(adapter):
        assert all(0x20 <= ord(char) < 0x7F for char in line), line


def test_the_report_can_be_written_to_a_legacy_console_encoding() -> None:
    adapter = ScenarioAdapter(new_clock())
    adapter.position_rows = (make_position(symbol="币安USDT"),)
    adapter.normal_orders = (make_order(symbol="币安USDT"),)
    text = _text(adapter, StatusOptions())
    text.encode("cp1256", errors="strict")
    assert "\\u5e01" in text
    assert "\x1b" not in text


# --- facts that were not read --------------------------------------------------------------------


def test_a_failed_read_is_shown_as_not_read_with_its_reason_and_never_as_none() -> None:
    from trader_domain.outcomes import ExchangeReadError, classify_read_outcome  # noqa: PLC0415

    adapter = ScenarioAdapter(new_clock())
    adapter.errors["positions"] = ExchangeReadError(
        "positions", classify_read_outcome(fault_phase="READ")
    )
    lines = _lines(adapter)
    start = lines.index("OPEN POSITIONS")
    block = lines[start + 1 : start + 3]
    assert block[0].startswith("  not read: INDETERMINATE")
    assert "none" not in " ".join(block)
    assert any("[UNKNOWN]" in line and "foreign_state" in line for line in lines)
    assert "NOT VERIFIED: nothing failed" in "\n".join(lines)
    assert "exit code 3" in "\n".join(lines)


def test_a_missing_account_snapshot_and_balances_say_so() -> None:
    from trader_domain.outcomes import ExchangeReadError, classify_read_outcome  # noqa: PLC0415

    adapter = ScenarioAdapter(new_clock())
    for name in ("balances", "account_snapshot"):
        adapter.errors[name] = ExchangeReadError(name, classify_read_outcome(fault_phase="WRITE"))
    text = _text(adapter)
    assert "totals not read:" in text
    assert "assets not read:" in text


def test_a_refused_key_prints_every_dependent_section_as_not_read() -> None:
    from trader_domain.outcomes import ExchangeReadError, classify_read_outcome  # noqa: PLC0415

    adapter = ScenarioAdapter(new_clock())
    adapter.errors["account_config"] = ExchangeReadError(
        "account_config", classify_read_outcome(http_status=401, exchange_code=-2015)
    )
    text = _text(adapter)
    assert text.count("not read:") >= 4
    assert "not attempted: stopped after account_config" in text
    assert "BX-PROBE-14 [NOT_ACCEPTED]" in text
    assert "exit code 3" in text


# --- the content of the sections -----------------------------------------------------------------


def test_positions_and_both_order_stores_are_listed() -> None:
    adapter = ScenarioAdapter(new_clock())
    adapter.position_rows = (make_position(symbol="ETHUSDT"),)
    adapter.normal_orders = (make_order(symbol="BTCUSDT"),)
    adapter.algo_orders = (make_algo(symbol="BTCUSDT"),)
    text = _text(adapter)
    assert "ETHUSDT       SHORT size 0.5" in text
    assert "normal store 1   algo store 1" in text
    assert "BTCUSDT       normal  BUY" in text
    assert "BTCUSDT       algo    SELL" in text
    assert "[closePosition]" in text
    assert "FAILED: 1 of 16 checks failed" in text
    assert "exit code 1" in text


def test_a_flat_position_row_is_not_listed_as_open() -> None:
    adapter = ScenarioAdapter(new_clock())
    adapter.position_rows = (make_position(symbol="ETHUSDT", position_amount="0"),)
    lines = _lines(adapter)
    assert lines[lines.index("OPEN POSITIONS") + 1] == "  none"


def test_zero_balances_are_counted_not_listed() -> None:
    adapter = ScenarioAdapter(new_clock())
    adapter.balance_rows = (
        make_balance(asset="USDT"),
        make_balance(asset="BNB", wallet_balance="0", available_balance="0"),
        make_balance(asset="ETH", wallet_balance="0", available_balance="0"),
    )
    lines = _lines(adapter)
    block = "\n".join(lines[lines.index("BALANCES") : lines.index("OPEN POSITIONS")])
    assert "USDT        wallet 1000" in block
    assert "BNB" not in block
    assert "ETH" not in block
    assert "(2 assets with a zero balance are not listed)" in block


def test_an_account_with_only_zero_balances_says_so() -> None:
    adapter = ScenarioAdapter(new_clock())
    adapter.balance_rows = (make_balance(asset="USDT", wallet_balance="0", available_balance="0"),)
    assert "no asset holds a balance" in _text(adapter)


def test_long_tables_are_cut_with_a_count() -> None:
    adapter = ScenarioAdapter(new_clock())
    adapter.normal_orders = tuple(make_order(order_id=1000 + n) for n in range(30))
    text = _text(adapter)
    assert "normal store 30" in text
    assert text.count("BTCUSDT       normal  BUY") == 25
    assert "... and 5 more" in text


def test_unreported_restriction_flags_are_printed_as_not_reported() -> None:
    adapter = ScenarioAdapter(new_clock())
    adapter.restrictions = ApiRestrictions(**restrictions_fields(enable_withdrawals=None))
    text = _text(adapter)
    assert "enableWithdrawals             not reported" in text
    assert "[UNKNOWN] BX-DC-14.no_withdrawal_or_transfer" in text


def test_options_and_fix_flags_are_listed_among_the_restrictions_as_the_exchange_reports_them() -> (
    None
):
    """The key model warning sends the reader to "the flags above": every judged flag is there."""
    adapter = ScenarioAdapter(new_clock())
    adapter.restrictions = ApiRestrictions(
        **restrictions_fields(enable_vanilla_options=True, enable_fix_api_trade=None)
    )
    section = _text(adapter).split("API KEY RESTRICTIONS")[1].split("EXCHANGE INFO")[0]
    flat = " ".join(section.split())
    assert "enableVanillaOptions true" in flat
    assert "enableFixApiTrade not reported" in flat


def test_a_failing_check_prints_what_was_required_and_the_fix() -> None:
    adapter = ScenarioAdapter(new_clock())
    adapter.restrictions = ApiRestrictions(**restrictions_fields(enable_withdrawals=True))
    lines = _lines(adapter)
    block = "\n".join(lines)
    assert "[FAIL]" in block
    assert "observed: ON: enableWithdrawals" in block
    assert "required: enableWithdrawals, enableInternalTransfer" in block
    assert "why/fix:  Remove the permission at the exchange" in block


def test_the_clock_section_shows_offset_uncertainty_and_state() -> None:
    adapter = ScenarioAdapter(new_clock(), true_offset_ns=40_000_000)
    text = _text(adapter)
    assert re.search(r"offset \+4[01] ms \(exchange minus this PC\)", text)
    assert "state OK" in text


# --- the keyless report --------------------------------------------------------------------------


def _public(adapter: ScenarioAdapter) -> PublicRun:
    return asyncio.run(run_public_probe(adapter, adapter.clock))


def test_the_ping_report_names_what_it_proves_and_what_it_does_not() -> None:
    adapter = ScenarioAdapter(new_clock())
    text = "\n".join(render.ping_report_lines(_public(adapter)))
    assert "no key was loaded and nothing was signed" in text
    assert "SERVER TIME" in text
    assert "EXCHANGE INFO" in text
    assert "1 symbols, 1 in status TRADING" in text
    assert "NV-PING-KEY" in text
    assert "NV-PING-ACCOUNT" in text
    assert "exchange status" not in text  # P6R-08: the key checks belong to the SafeBox.
    assert "PASSED: 3 of 3 checks passed" in text
    assert "ACCOUNT MODES" not in text
    assert "BALANCES" not in text


def test_a_ping_with_no_answer_is_not_a_pass() -> None:
    from trader_domain.outcomes import ExchangeReadError, classify_read_outcome  # noqa: PLC0415

    adapter = ScenarioAdapter(new_clock())
    adapter.errors["server_time_ms"] = ExchangeReadError(
        "server_time_ms", classify_read_outcome(fault_phase="CONNECT")
    )
    text = "\n".join(render.ping_report_lines(_public(adapter)))
    assert "SERVER TIME\n  not read:" in text
    assert "exit code 3" in text


@pytest.mark.parametrize(
    ("fingerprint_chars"),
    [16],
)
def test_the_fingerprint_display_length_is_the_documented_constant(fingerprint_chars: int) -> None:
    from trader.admin.ctl.wiring import FINGERPRINT_SHORT_CHARS  # noqa: PLC0415

    assert fingerprint_chars == FINGERPRINT_SHORT_CHARS
