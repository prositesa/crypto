"""The checks of the Binance preflight (BX-DC-13, BX-DC-14, DP-HC01, DP-HC05) one by one.

Each check is a pure function of what was read. The rules under test: a fact that was not read is
UNKNOWN and never PASS; a flag the exchange did not send is UNKNOWN and never "off"; only an
explicit False passes; both order stores count; every status other than PASS says why.
"""

import itertools

import pytest

from tests.unit.ctl.support import clean_facts, ok_offset, read_failure, sqlite_record
from tests.unit.exchange_core.support import (
    AS_OF_NS,
    account_config_fields,
    make_algo,
    make_order,
    make_position,
    restrictions_fields,
    symbol_config_fields,
)
from trader.store.grade import SqliteGrade
from trader.sys.preflight import checks
from trader.sys.preflight.facts import PublicFacts, StatusOptions
from trader.sys.preflight.model import CheckResult, CheckStatus
from trader_domain.clock import NS_PER_MS, ClockOffsetState, OffsetReason
from trader_domain.exchange_models import (
    AccountConfig,
    ApiRestrictions,
    SymbolConfig,
    WorkingOrders,
)

NO_OPTIONS = StatusOptions()
UNREAD = "AUTH_OR_CLOCK (test), HTTP 401, code -2015"


def _statuses(results: list[CheckResult]) -> list[CheckStatus]:
    return [result.status for result in results]


def _restrictions(**overrides: object) -> ApiRestrictions:
    return ApiRestrictions(**restrictions_fields(**overrides))


def _working(*, normal: bool = False, algo: bool = False, symbol: str = "BTCUSDT") -> WorkingOrders:
    return WorkingOrders(
        normal=(make_order(symbol=symbol),) if normal else (),
        algo=(make_algo(symbol=symbol),) if algo else (),
        as_of_utc_ns=AS_OF_NS,
    )


# --- clock (DP-HC05) ---------------------------------------------------------------------------


def test_clock_ok_passes() -> None:
    assert checks.check_clock(ok_offset(), None).status is CheckStatus.PASS


def test_clock_degraded_warns_and_says_why() -> None:
    estimate = ok_offset(state=ClockOffsetState.DEGRADED, reasons=(OffsetReason.RESYNC_OVERDUE,))
    result = checks.check_clock(estimate, None)
    assert result.status is CheckStatus.WARN
    assert "RESYNC_OVERDUE" in result.detail


def test_clock_over_the_alarm_fails_with_the_fix() -> None:
    estimate = ok_offset(
        state=ClockOffsetState.NO_TRADE,
        reasons=(OffsetReason.OFFSET_ALARM,),
        offset_ns=400 * NS_PER_MS,
    )
    result = checks.check_clock(estimate, None)
    assert result.status is CheckStatus.FAIL
    assert "OFFSET_ALARM" in result.detail
    assert "+400 ms" in result.observed
    assert "Fix" in result.detail


def test_clock_with_no_sample_is_unknown_not_fail() -> None:
    estimate = ok_offset(
        state=ClockOffsetState.NO_TRADE,
        reasons=(OffsetReason.NO_SAMPLE,),
        offset_ns=None,
        uncertainty_ns=None,
        rtt_ns=None,
        sample_age_ns=None,
        samples_usable=0,
        samples_held=0,
    )
    result = checks.check_clock(estimate, None)
    assert result.status is CheckStatus.UNKNOWN
    assert "no usable sample" in result.observed


def test_clock_not_read_is_unknown_and_carries_the_reason_of_the_failed_read() -> None:
    result = checks.check_clock(None, read_failure("server_time_offset", UNREAD))
    assert result.status is CheckStatus.UNKNOWN
    assert UNREAD in result.detail
    assert result.observed == "not read"


def test_clock_not_read_without_a_recorded_failure_is_still_unknown() -> None:
    result = checks.check_clock(None, None)
    assert result.status is CheckStatus.UNKNOWN
    assert "internal error" in result.detail


def test_nanoseconds_round_half_away_from_zero() -> None:
    assert checks.ns_to_ms(1_500_000) == 2
    assert checks.ns_to_ms(-1_500_000) == -2
    assert checks.ns_to_ms(1_499_999) == 1
    assert checks.ns_to_ms(0) == 0


# --- account configuration -----------------------------------------------


def test_one_way_passes_and_hedge_fails() -> None:
    assert checks.check_position_mode(clean_facts()).status is CheckStatus.PASS
    hedge = AccountConfig(**account_config_fields(dual_side_position=True))
    result = checks.check_position_mode(clean_facts(account_config=hedge))
    assert result.status is CheckStatus.FAIL
    assert "hedge" in result.observed
    assert "Binance app" in result.detail


def test_single_asset_passes_and_multi_assets_fails() -> None:
    assert checks.check_asset_mode(clean_facts()).status is CheckStatus.PASS
    multi = AccountConfig(**account_config_fields(multi_assets_margin=True))
    result = checks.check_asset_mode(clean_facts(account_config=multi))
    assert result.status is CheckStatus.FAIL
    assert "multi-assets" in result.observed


def test_can_trade_false_fails() -> None:
    assert checks.check_can_trade(clean_facts()).status is CheckStatus.PASS
    blocked = AccountConfig(**account_config_fields(can_trade=False))
    assert checks.check_can_trade(clean_facts(account_config=blocked)).status is CheckStatus.FAIL


@pytest.mark.parametrize(
    "check",
    [checks.check_position_mode, checks.check_asset_mode, checks.check_can_trade],
)
def test_unread_account_config_makes_every_mode_check_unknown(check: object) -> None:
    facts = clean_facts(
        account_config=None, failures={"account_config": read_failure("account_config")}
    )
    assert callable(check)
    result = check(facts)
    assert result.status is CheckStatus.UNKNOWN
    assert UNREAD in result.detail


# --- margin type, leverage, auto-add margin -----------------------------------------------------


def _configs(**by_symbol: dict[str, object]) -> tuple[SymbolConfig, ...]:
    return tuple(SymbolConfig(**symbol_config_fields(symbol=s, **o)) for s, o in by_symbol.items())


def test_isolated_on_every_symbol_in_scope_passes() -> None:
    result = checks.check_margin_type(clean_facts())
    assert result.status is CheckStatus.PASS
    assert "BTCUSDT" in result.observed
    assert "ETHUSDT" in result.observed


def test_one_crossed_symbol_fails_and_is_named() -> None:
    configs = _configs(BTCUSDT={"margin_type": "CROSSED"}, ETHUSDT={})
    result = checks.check_margin_type(clean_facts(symbol_configs=configs))
    assert result.status is CheckStatus.FAIL
    assert "BTCUSDT" in result.observed
    assert "ETHUSDT" not in result.observed


def test_a_symbol_the_exchange_did_not_list_is_unknown() -> None:
    configs = _configs(BTCUSDT={})
    result = checks.check_margin_type(clean_facts(symbol_configs=configs))
    assert result.status is CheckStatus.UNKNOWN
    assert "ETHUSDT" in result.observed


def test_an_unrecognised_margin_type_is_unknown_never_isolated() -> None:
    configs = _configs(BTCUSDT={"margin_type": "SOMETHING_NEW"}, ETHUSDT={})
    result = checks.check_margin_type(clean_facts(symbol_configs=configs))
    assert result.status is CheckStatus.UNKNOWN


def test_an_empty_scope_is_unknown_and_names_the_remedy() -> None:
    result = checks.check_margin_type(clean_facts(margin_scope=(), symbol_configs=None))
    assert result.status is CheckStatus.UNKNOWN
    assert "--symbols" in result.detail


def test_unread_symbol_config_is_unknown_for_all_three_symbol_checks() -> None:
    facts = clean_facts(
        symbol_configs=None, failures={"symbol_config": read_failure("symbol_config")}
    )
    assert checks.check_margin_type(facts).status is CheckStatus.UNKNOWN
    assert checks.check_leverage_cap(facts, 5).status is CheckStatus.UNKNOWN
    assert checks.check_auto_add_margin(facts).status is CheckStatus.UNKNOWN


def test_leverage_at_the_cap_passes_and_above_fails() -> None:
    configs = _configs(BTCUSDT={"leverage": 5}, ETHUSDT={"leverage": 3})
    assert checks.check_leverage_cap(clean_facts(symbol_configs=configs), 5).status is (
        CheckStatus.PASS
    )
    over = checks.check_leverage_cap(clean_facts(symbol_configs=configs), 4)
    assert over.status is CheckStatus.FAIL
    assert "BTCUSDT" in over.observed


def test_leverage_of_an_unlisted_symbol_is_unknown() -> None:
    configs = _configs(BTCUSDT={"leverage": 3})
    result = checks.check_leverage_cap(clean_facts(symbol_configs=configs), 5)
    assert result.status is CheckStatus.UNKNOWN


def test_auto_add_margin_on_fails_and_unsaid_is_unknown() -> None:
    on = _configs(BTCUSDT={"is_auto_add_margin": True}, ETHUSDT={})
    assert checks.check_auto_add_margin(clean_facts(symbol_configs=on)).status is CheckStatus.FAIL
    unsaid = _configs(BTCUSDT={"is_auto_add_margin": None}, ETHUSDT={})
    assert checks.check_auto_add_margin(clean_facts(symbol_configs=unsaid)).status is (
        CheckStatus.UNKNOWN
    )
    assert checks.check_auto_add_margin(clean_facts()).status is CheckStatus.PASS


# --- foreign orders and positions (BX-DC-13, RD-Q-30) ---------------------------------------------


def test_nothing_in_either_store_and_no_position_passes() -> None:
    result = checks.check_foreign_state(clean_facts(), NO_OPTIONS)
    assert result.status is CheckStatus.PASS
    assert "both order stores" in result.observed


def test_an_open_position_fails() -> None:
    facts = clean_facts(positions=(make_position(symbol="BTCUSDT"),))
    result = checks.check_foreign_state(facts, StatusOptions(symbols=("BTCUSDT",)))
    assert result.status is CheckStatus.FAIL
    assert "BTCUSDT SHORT 0.5" in result.observed
    assert "never touched" in result.detail


def test_a_flat_position_row_is_not_foreign() -> None:
    flat = make_position(symbol="BTCUSDT", position_amount="0")
    result = checks.check_foreign_state(clean_facts(positions=(flat,)), NO_OPTIONS)
    assert result.status is CheckStatus.PASS


def test_an_order_in_the_normal_store_alone_fails() -> None:
    facts = clean_facts(working_orders=_working(normal=True))
    result = checks.check_foreign_state(facts, NO_OPTIONS)
    assert result.status is CheckStatus.FAIL
    assert "normal 1 algo 0" in result.observed


def test_an_order_in_the_algo_store_alone_fails() -> None:
    facts = clean_facts(working_orders=_working(algo=True))
    result = checks.check_foreign_state(facts, NO_OPTIONS)
    assert result.status is CheckStatus.FAIL
    assert "normal 0 algo 1" in result.observed


def test_state_outside_the_named_symbols_passes_but_is_reported() -> None:
    facts = clean_facts(
        positions=(make_position(symbol="SOLUSDT"),),
        working_orders=_working(normal=True, symbol="DOGEUSDT"),
    )
    result = checks.check_foreign_state(facts, StatusOptions(symbols=("BTCUSDT", "ETHUSDT")))
    assert result.status is CheckStatus.PASS
    assert "SOLUSDT" in result.detail
    assert "DOGEUSDT" in result.detail


def test_without_named_symbols_the_whole_account_is_the_scope() -> None:
    facts = clean_facts(positions=(make_position(symbol="SOLUSDT"),))
    assert checks.check_foreign_state(facts, NO_OPTIONS).status is CheckStatus.FAIL


@pytest.mark.parametrize("missing", ["positions", "working_orders"])
def test_an_unread_store_is_unknown_never_none_there(missing: str) -> None:
    operation = "open_orders" if missing == "working_orders" else "positions"
    facts = clean_facts(**{missing: None}, failures={operation: read_failure(operation, UNREAD)})
    result = checks.check_foreign_state(facts, NO_OPTIONS)
    assert result.status is CheckStatus.UNKNOWN
    assert UNREAD in result.detail
    assert "BX-DC-06" in result.detail


# --- API key restrictions (BX-DC-14) -------------------------------------------

TRANSFER_FLAGS = ("enable_withdrawals", "enable_internal_transfer", "permits_universal_transfer")
TRADING_FLAGS = (
    "enable_spot_and_margin_trading",
    "enable_margin",
    "enable_portfolio_margin_trading",
)


def _expected(values: tuple[bool | None, ...]) -> CheckStatus:
    if any(value is True for value in values):
        return CheckStatus.FAIL
    if any(value is None for value in values):
        return CheckStatus.UNKNOWN
    return CheckStatus.PASS


@pytest.mark.parametrize("values", list(itertools.product((False, True, None), repeat=3)))
def test_transfer_flags_pass_only_when_all_three_are_explicitly_false(
    values: tuple[bool | None, ...],
) -> None:
    flags = dict(zip(TRANSFER_FLAGS, values, strict=True))
    facts = clean_facts(restrictions=_restrictions(**flags))
    assert checks.check_key_transfer_flags(facts).status is _expected(values)


@pytest.mark.parametrize("values", list(itertools.product((False, True, None), repeat=3)))
def test_trading_scope_passes_only_when_all_three_are_explicitly_false(
    values: tuple[bool | None, ...],
) -> None:
    flags = dict(zip(TRADING_FLAGS, values, strict=True))
    facts = clean_facts(restrictions=_restrictions(**flags))
    assert checks.check_key_trading_scope(facts).status is _expected(values)


def test_a_withdrawal_permission_fails_and_names_the_flag() -> None:
    facts = clean_facts(restrictions=_restrictions(enable_withdrawals=True))
    result = checks.check_key_transfer_flags(facts)
    assert result.status is CheckStatus.FAIL
    assert "enableWithdrawals" in result.observed
    assert "never changes" in result.detail


def test_the_account_can_withdraw_flag_is_not_evidence_about_the_key() -> None:
    account = AccountConfig(**account_config_fields(can_withdraw=True))
    facts = clean_facts(account_config=account)
    assert checks.check_key_transfer_flags(facts).status is CheckStatus.PASS
    unread = clean_facts(
        account_config=account,
        restrictions=None,
        failures={"api_permissions": read_failure("api_permissions")},
    )
    result = checks.check_key_transfer_flags(unread)
    assert result.status is CheckStatus.UNKNOWN
    assert "BX-PROBE-15" in result.detail


def test_unread_restrictions_are_unknown_for_both_key_checks() -> None:
    facts = clean_facts(
        restrictions=None, failures={"api_permissions": read_failure("api_permissions", UNREAD)}
    )
    assert checks.check_key_transfer_flags(facts).status is CheckStatus.UNKNOWN
    assert checks.check_key_trading_scope(facts).status is CheckStatus.UNKNOWN


def test_the_futures_permission_is_advisory_and_never_fails() -> None:
    off = checks.check_key_futures_permission(clean_facts())
    assert off.status is CheckStatus.PASS
    on = checks.check_key_futures_permission(
        clean_facts(restrictions=_restrictions(enable_futures=True))
    )
    assert on.status is CheckStatus.WARN
    unsaid = checks.check_key_futures_permission(
        clean_facts(restrictions=_restrictions(enable_futures=None))
    )
    assert unsaid.status is CheckStatus.WARN
    assert checks.check_key_futures_permission(clean_facts(restrictions=None)).status is (
        CheckStatus.WARN
    )


# --- SQLite grade (DP-HC01) ----------------------------------------------------------------------


def test_sqlite_pass_warn_blocker_and_missing() -> None:
    assert checks.check_sqlite(sqlite_record(SqliteGrade.PASS)).status is CheckStatus.PASS
    warn = checks.check_sqlite(sqlite_record(SqliteGrade.WARN))
    assert warn.status is CheckStatus.WARN
    assert "WAL_RESET_EXPOSURE" in warn.observed
    assert checks.check_sqlite(sqlite_record(SqliteGrade.BLOCKER)).status is CheckStatus.FAIL
    missing = checks.check_sqlite(None, "the grade could not be computed (OSError)")
    assert missing.status is CheckStatus.UNKNOWN
    assert "OSError" in missing.detail


# --- the keyless probe -----------------------------------------------


def test_ping_checks() -> None:
    from tests.unit.exchange_core.support import make_instrument  # noqa: PLC0415
    from trader_domain.exchange_models import ExchangeInfo  # noqa: PLC0415

    info = ExchangeInfo(symbols=(make_instrument(),), as_of_utc_ns=AS_OF_NS)
    good = PublicFacts(server_time_ms=1, offset=ok_offset(), exchange_info=info)
    assert checks.check_ping_time(good).status is CheckStatus.PASS
    assert "1 symbols, 1 in status TRADING" in checks.check_ping_info(good).observed
    empty = PublicFacts(
        server_time_ms=None,
        offset=None,
        exchange_info=ExchangeInfo(symbols=(), as_of_utc_ns=AS_OF_NS),
        failures={"server_time": read_failure("server_time", UNREAD)},
    )
    assert checks.check_ping_time(empty).status is CheckStatus.UNKNOWN
    assert checks.check_ping_info(empty).status is CheckStatus.FAIL
    missing = PublicFacts(server_time_ms=1, offset=None, exchange_info=None)
    assert checks.check_ping_info(missing).status is CheckStatus.UNKNOWN


# --- formatting helpers -----------------------------------------------


def test_decimals_print_as_plain_digits() -> None:
    from decimal import Decimal  # noqa: PLC0415

    assert checks.format_decimal(Decimal("1E+3")) == "1000"
    assert checks.format_decimal(Decimal("0.00000100")) == "0.000001"
    assert checks.format_decimal(Decimal("-0")) == "0"
    assert checks.format_decimal(Decimal("12.50")) == "12.5"


def test_long_lists_are_cut_with_a_count() -> None:
    names = [f"S{n}" for n in range(checks.MAX_LISTED + 3)]
    text = checks.listed(names)
    assert text.endswith("and 3 more")
    assert "S0" in text
    assert f"S{checks.MAX_LISTED}" not in text
    assert checks.listed(["A", "B"]) == "A, B"
