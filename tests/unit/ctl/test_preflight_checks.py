"""The checks of the Binance preflight (BX-DC-13, BX-DC-14, DP-HC01, DP-HC05) one by one.

Each check is a pure function of what was read. The rules under test: a fact that was not read is
UNKNOWN and never PASS; a flag the exchange did not send is UNKNOWN and never "off"; only an
explicit False passes; both order stores count; every status other than PASS says why.
"""

import itertools
from collections.abc import Callable

import pytest
from hypothesis import example, given
from hypothesis import strategies as st

from tests.unit.ctl.support import clean_facts, ok_offset, read_failure, sqlite_record
from tests.unit.exchange_core.support import (
    AS_OF_NS,
    account_config_fields,
    make_algo,
    make_instrument,
    make_order,
    make_position,
    restrictions_fields,
    symbol_config_fields,
)
from trader.store.grade import SqliteGrade
from trader.sys.preflight import checks
from trader.sys.preflight.facts import REFUSAL_HINTS, ExchangeFacts, PublicFacts, StatusOptions
from trader.sys.preflight.model import MAX_TEXT_CHARS, PASSING_STATUSES, CheckResult, CheckStatus
from trader_domain.clock import (
    NS_PER_MS,
    NS_PER_S,
    ClockOffsetEstimator,
    ClockOffsetPolicy,
    ClockOffsetState,
    FakeProbe,
    FakeTimeSource,
    ManualClock,
    OffsetReason,
)
from trader_domain.contract_family import ContractFamily
from trader_domain.exchange_models import (
    AccountConfig,
    ApiRestrictions,
    ExchangeInfo,
    SymbolConfig,
    WorkingOrders,
)
from trader_domain.key_model import ExchangeKeyModel

NO_OPTIONS = StatusOptions()
SEPARATE = ExchangeKeyModel.SEPARATE_READ_TRADE
"""The original design. Every test of the key checks in this file that does not name another model
is a regression test of it: the same assertions as before the key model existed."""
ALARM_NS = 500 * NS_PER_MS  # BX-CFG-03 time.offset_alarm_ms, amended from 300 on 2026-10-10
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
        offset_ns=600 * NS_PER_MS,
    )
    result = checks.check_clock(estimate, None)
    assert result.status is CheckStatus.FAIL
    assert "OFFSET_ALARM" in result.detail
    assert "+600 ms" in result.observed
    assert "Fix" in result.detail
    # The product runs in a container on the router (Linux port, task L5): the container shares
    # the router's clock, so the fix is the router's NTP client, never a Windows service.
    assert "sync the router's clock (RouterOS /system/ntp/client, BX-TIME-04)" in result.detail
    assert "Windows" not in result.detail


def test_the_clock_refusal_hint_names_the_router_ntp_client() -> None:
    """BX-SEC-07 and BX-TIME-02: -1021 means the clock; the fix is where the clock is kept."""
    hint = REFUSAL_HINTS[-1021]
    assert "RouterOS /system/ntp/client" in hint
    assert "BX-TIME-02, BX-TIME-04" in hint
    assert "Windows" not in hint


def test_clock_unresolved_alarm_is_unknown_and_never_a_pass() -> None:
    # The estimate (-300 ms) is under the alarm but +/-225 ms reaches it (finding F1).
    estimate = ok_offset(
        state=ClockOffsetState.NO_TRADE,
        reasons=(OffsetReason.OFFSET_UNRESOLVED,),
        offset_ns=-300 * NS_PER_MS,
        uncertainty_ns=225 * NS_PER_MS,
    )
    result = checks.check_clock(estimate, None)
    assert result.status is CheckStatus.UNKNOWN
    assert result.status not in PASSING_STATUSES
    assert "-300 ms" in result.observed
    assert "OFFSET_UNRESOLVED" in result.detail
    assert "525 ms" in result.detail  # |offset| + uncertainty
    # 300 - 225 = 75 ms is proven: the PC clock is off, and the fix is named (review F1).
    assert "at least 75 ms off the exchange clock" in result.detail
    assert "RouterOS /system/ntp/client" in result.detail
    assert "BX-TIME-04" in result.detail


def test_clock_unresolved_names_the_round_trip_as_the_limit_with_the_report_numbers() -> None:
    # The user's PC (2026-10-10): the shortest round trip to fapi is 291 ms, so a sample is known to
    # +/-146 ms; with the PC clock 380 ms off, |offset| + uncertainty reaches the 500 ms alarm.
    estimate = ok_offset(
        state=ClockOffsetState.NO_TRADE,
        reasons=(OffsetReason.OFFSET_UNRESOLVED,),
        offset_ns=-380 * NS_PER_MS,
        uncertainty_ns=146 * NS_PER_MS,
        rtt_ns=291 * NS_PER_MS,
    )
    result = checks.check_clock(estimate, None)
    assert result.status is CheckStatus.UNKNOWN
    detail = result.detail
    assert "round trip to the exchange (291 ms at its shortest) leaves the offset" in detail
    assert "+/-146 ms" in detail  # what the round trip leaves open: the figure in `observed`
    assert "+/-146 ms" in result.observed
    assert "526 ms" in detail  # |offset| + uncertainty, as before
    assert "distance to the exchange" in detail  # told for the part the round trip leaves open
    # The PC is proven at least 380 - 146 = 234 ms off: no "not a fault of this PC" (review F1),
    # the proven figure and the fix instead.
    assert "at least 234 ms off the exchange clock" in detail
    assert "sync the router's clock (RouterOS /system/ntp/client, BX-TIME-04)" in detail
    assert "not a fault of this PC" not in detail
    # The old text blamed a connection set-up; nothing here is about a connection any more.
    assert "connection" not in detail
    assert "set-up" not in detail


def test_clock_unresolved_without_a_round_trip_figure_still_says_what_it_can() -> None:
    estimate = ok_offset(
        state=ClockOffsetState.NO_TRADE,
        reasons=(OffsetReason.OFFSET_UNRESOLVED,),
        offset_ns=-300 * NS_PER_MS,
        uncertainty_ns=225 * NS_PER_MS,
        rtt_ns=None,
    )
    result = checks.check_clock(estimate, None)
    assert result.status is CheckStatus.UNKNOWN
    assert "(? ms at its shortest)" in result.detail


def test_clock_unresolved_with_nothing_proven_is_the_distance_to_the_exchange() -> None:
    # Only here is "not a fault of this PC" true: the estimate (+100 ms) is nearer to zero than its
    # uncertainty (+/-420 ms), so a PC clock at zero is inside the measurement.
    estimate = ok_offset(
        state=ClockOffsetState.NO_TRADE,
        reasons=(OffsetReason.OFFSET_UNRESOLVED,),
        offset_ns=100 * NS_PER_MS,
        uncertainty_ns=420 * NS_PER_MS,
        rtt_ns=840 * NS_PER_MS,
    )
    assert checks.proven_offset_ms(estimate) == 0
    result = checks.check_clock(estimate, None)
    assert result.status is CheckStatus.UNKNOWN
    detail = result.detail
    assert "520 ms" in detail
    assert "That is the distance to the exchange" in detail
    assert "does not show a fault of this PC" in detail
    assert "RouterOS" not in detail
    assert "at least" not in detail


def test_clock_unresolved_with_a_proven_offset_says_so_for_either_sign() -> None:
    for sign in (1, -1):
        estimate = ok_offset(
            state=ClockOffsetState.NO_TRADE,
            reasons=(OffsetReason.OFFSET_UNRESOLVED,),
            offset_ns=sign * 360 * NS_PER_MS,
            uncertainty_ns=148 * NS_PER_MS,
            rtt_ns=294 * NS_PER_MS,
        )
        detail = checks.check_clock(estimate, None).detail
        assert "at least 212 ms off the exchange clock" in detail  # review F1: 360 - 148
        assert "BX-TIME-04" in detail
        assert "not a fault of this PC" not in detail
        assert "round trip to the exchange (294 ms at its shortest)" in detail


@pytest.mark.parametrize(
    ("offset_ns", "uncertainty_ns", "proven_ms"),
    [
        (200 * NS_PER_MS + 999_999, 200 * NS_PER_MS, 0),  # under a whole ms proven: none claimed
        (201 * NS_PER_MS, 200 * NS_PER_MS, 1),
        (-(210 * NS_PER_MS + 999_999), 200 * NS_PER_MS, 10),  # a lower bound is rounded down
        (200 * NS_PER_MS, 200 * NS_PER_MS, 0),  # exactly at the uncertainty: nothing proven
        (150 * NS_PER_MS, 200 * NS_PER_MS, 0),  # inside the uncertainty
        (0, 0, 0),
    ],
)
def test_the_proven_offset_is_the_distance_from_zero_to_the_nearest_end_of_the_bound(
    offset_ns: int, uncertainty_ns: int, proven_ms: int
) -> None:
    estimate = ok_offset(offset_ns=offset_ns, uncertainty_ns=uncertainty_ns)
    assert checks.proven_offset_ms(estimate) == proven_ms


@pytest.mark.parametrize("proven", [True, False])
def test_the_unresolved_text_fits_a_check_with_every_companion_reason_and_huge_numbers(
    proven: bool,
) -> None:
    big = 10**15  # ns: about 11.5 days, the widest number a report could ever print
    estimate = ok_offset(
        state=ClockOffsetState.NO_TRADE,
        reasons=tuple(sorted(checks._UNRESOLVED_COMPANIONS, key=lambda reason: reason.value)),
        offset_ns=-big if proven else NS_PER_MS,
        uncertainty_ns=NS_PER_MS if proven else big,
        rtt_ns=big,
    )
    result = checks.check_clock(estimate, None)
    assert result.status is CheckStatus.UNKNOWN
    assert ("at least" in result.detail) is proven
    assert len(result.detail) <= MAX_TEXT_CHARS


def test_the_proven_offset_of_an_estimate_without_a_sample_is_zero() -> None:
    estimate = ok_offset(offset_ns=None, uncertainty_ns=None, rtt_ns=None)
    assert checks.proven_offset_ms(estimate) == 0


def test_a_real_round_on_the_slow_link_with_the_pc_380_ms_off_names_the_proof_and_the_fix() -> None:
    # The estimator, not a hand-made estimate: 291 ms round trip, PC 380 ms off (ahead or behind).
    # At the 500 ms default this is UNRESOLVED with the PC proven 234 ms (380 - 146) off.
    for sign in (1, -1):
        result = _check_after_a_round(sign * 380 * NS_PER_MS, 0, SLOW_LINK_RTT_NS)
        assert result.status is CheckStatus.UNKNOWN
        assert "OFFSET_UNRESOLVED" in result.detail
        assert "The PC clock is at least 234 ms off the exchange clock" in result.detail
        assert "sync the router's clock (RouterOS /system/ntp/client" in result.detail
        assert "not a fault of this PC" not in result.detail


@pytest.mark.parametrize(
    "definite",
    [
        OffsetReason.OFFSET_ALARM,
        OffsetReason.UNCERTAINTY_TOO_LARGE,
        OffsetReason.CLOCK_STEPPED,
        OffsetReason.SAMPLES_STALE,
        OffsetReason.INVALIDATED,
    ],
)
def test_clock_unresolved_next_to_a_definite_failure_is_still_a_fail(
    definite: OffsetReason,
) -> None:
    estimate = ok_offset(
        state=ClockOffsetState.NO_TRADE,
        reasons=(definite, OffsetReason.OFFSET_UNRESOLVED),
        offset_ns=-300 * NS_PER_MS,
        uncertainty_ns=225 * NS_PER_MS,
    )
    assert checks.check_clock(estimate, None).status is CheckStatus.FAIL


def _check_after_a_round(
    true_offset_ns: int,
    handshake_ns: int,
    request_ns: int,
    policy: ClockOffsetPolicy | None = None,
) -> CheckResult:
    """DP-HC05 on the real estimator, over probes that each open a fresh connection."""
    clock = ManualClock(1_791_504_000 * NS_PER_S, start_monotonic_ns=7 * NS_PER_S)
    probe = FakeProbe(uplink_ns=handshake_ns + request_ns // 2, downlink_ns=request_ns // 2)
    source = FakeTimeSource(clock, true_offset_ns=true_offset_ns, probes=(probe,))
    estimator = ClockOffsetEstimator(clock, policy)
    estimator.measure_round(source)
    return checks.check_clock(estimator.estimate(), None)


# (alarm in ms or None for the default policy, true offset in ms), every offset at or beyond the
# alarm: the review scenario under the 300 ms proposal (a user may still set it) and the same shape
# scaled to the 500 ms default.
HANDSHAKE_CASES = [(300, ms) for ms in (-420, -350, -300, 300, 350, 420)] + [
    (None, ms) for ms in (-620, -550, -500, 500, 550, 620)
]


@pytest.mark.parametrize(("alarm_ms", "true_ms"), HANDSHAKE_CASES)
def test_clock_check_does_not_pass_with_a_300_ms_handshake_at_or_beyond_the_alarm(
    alarm_ms: int | None, true_ms: int
) -> None:
    # Review scenario: 300 ms handshake, 150 ms request, default 8-sample round. Before the fix an
    # offset at the 300 ms alarm gave PASS and one 120 ms beyond it gave WARN (counted as passed).
    policy = None if alarm_ms is None else ClockOffsetPolicy(offset_alarm_ms=alarm_ms)
    result = _check_after_a_round(true_ms * NS_PER_MS, 300 * NS_PER_MS, 150 * NS_PER_MS, policy)
    assert result.status not in PASSING_STATUSES
    assert result.status is (CheckStatus.FAIL if true_ms > 0 else CheckStatus.UNKNOWN)


@given(
    handshake_ns=st.integers(min_value=0, max_value=NS_PER_S),
    request_ns=st.integers(min_value=0, max_value=NS_PER_S),
    true_offset_ns=st.integers(min_value=-NS_PER_S, max_value=NS_PER_S),
)
@example(  # the review scenario scaled to the alarm: PC 120 ms past it
    handshake_ns=300 * NS_PER_MS, request_ns=150 * NS_PER_MS, true_offset_ns=-620 * NS_PER_MS
)
@example(handshake_ns=300 * NS_PER_MS, request_ns=150 * NS_PER_MS, true_offset_ns=-ALARM_NS)
def test_clock_check_never_passes_when_the_true_offset_is_at_or_beyond_the_alarm(
    handshake_ns: int, request_ns: int, true_offset_ns: int
) -> None:
    result = _check_after_a_round(true_offset_ns, handshake_ns, request_ns)
    if abs(true_offset_ns) >= ALARM_NS:
        assert result.status not in PASSING_STATUSES


def test_clock_check_still_passes_when_the_measurement_is_good_and_the_offset_small() -> None:
    result = _check_after_a_round(40 * NS_PER_MS, 0, 20 * NS_PER_MS)
    assert result.status is CheckStatus.PASS


# --- the slow link of the user's PC (2026-10-10): the check can pass ------------------------------

SLOW_LINK_RTT_NS = 291 * NS_PER_MS
"""Shortest measured round trip from the user's PC to ``fapi`` on a warm connection."""
CONNECTION_SETUP_NS = 47 * NS_PER_MS
"""What opening a fresh connection added to the shortest round trip (338 ms against 291 ms)."""
USER_PC_OFFSET_NS = 156 * NS_PER_MS
"""The exchange clock ahead of the PC by this much: the bound over 24 probes was +11 to +302 ms."""


def test_clock_check_passes_on_the_slow_link_with_the_offset_the_pc_really_has() -> None:
    # At the 300 ms proposal this exact link and offset read UNKNOWN (OFFSET_UNRESOLVED): 156 ms
    # plus the 146 ms the round trip leaves open is 302 ms.
    proposed = ClockOffsetPolicy(offset_alarm_ms=300)
    assert _check_after_a_round(USER_PC_OFFSET_NS, 0, SLOW_LINK_RTT_NS, proposed).status is (
        CheckStatus.UNKNOWN
    )
    result = _check_after_a_round(USER_PC_OFFSET_NS, 0, SLOW_LINK_RTT_NS)
    assert result.status is CheckStatus.PASS
    assert "+156 ms" in result.observed
    assert "state OK" in result.observed


def test_clock_check_passes_on_the_slow_link_when_every_probe_opens_a_connection() -> None:
    # 338 ms round trips (an old probe that opened a connection for every request); the set-up
    # biases the estimate toward "exchange ahead" by about 23 ms.
    result = _check_after_a_round(
        USER_PC_OFFSET_NS - CONNECTION_SETUP_NS // 2, CONNECTION_SETUP_NS, SLOW_LINK_RTT_NS
    )
    assert result.status is CheckStatus.PASS


@pytest.mark.parametrize("sign", [1, -1])
def test_clock_check_still_fails_on_the_slow_link_when_the_clock_is_really_off(sign: int) -> None:
    result = _check_after_a_round(sign * 600 * NS_PER_MS, 0, SLOW_LINK_RTT_NS)
    assert result.status is CheckStatus.FAIL
    assert "OFFSET_ALARM" in result.detail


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


def test_one_crossed_symbol_passes_and_is_reported_with_its_type() -> None:
    # The requirement "ISOLATED on every symbol" is void (answer "ISOLATED requirement 2026-10-10"):
    # CROSSED is information, never a FAIL. The full matrix is in test_margin_type_check.py.
    configs = _configs(BTCUSDT={"margin_type": "CROSSED"}, ETHUSDT={})
    result = checks.check_margin_type(clean_facts(symbol_configs=configs))
    assert result.status is CheckStatus.PASS
    assert "BTCUSDT CROSSED" in result.observed
    assert "ETHUSDT ISOLATED" in result.observed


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


def test_unread_symbol_config_is_unknown_for_the_symbol_checks_that_must_read_it() -> None:
    unread = {"failures": {"symbol_config": read_failure("symbol_config")}}
    facts = clean_facts(symbol_configs=None, **unread)
    assert checks.check_margin_type(facts).status is CheckStatus.UNKNOWN
    assert checks.check_auto_add_margin(facts).status is CheckStatus.UNKNOWN
    # The leverage cap judges open positions only (R13): an open one whose leverage was not read
    # is UNKNOWN with the reason; with every symbol flat nothing is judged and it passes.
    held = clean_facts(symbol_configs=None, positions=(make_position(symbol="BTCUSDT"),), **unread)
    result = checks.check_leverage_cap(held, LIMIT_CAPS)
    assert result.status is CheckStatus.UNKNOWN
    assert "BTCUSDT leverage not read" in result.observed
    assert UNREAD in result.detail
    flat = checks.check_leverage_cap(facts, LIMIT_CAPS)
    assert flat.status is CheckStatus.PASS
    assert "flat (information): BTCUSDT leverage not read" in flat.observed


# --- the leverage cap (BX-DC-13; P4 R13, decision D11) -------------------------------------------

LIMIT_CAPS = checks.LeverageCaps(
    global_cap=5,
    family_caps={
        ContractFamily.CRYPTO_PERPETUAL: 5,
        ContractFamily.QUARTERLY_DELIVERY: 5,
        ContractFamily.TRADIFI_PERPETUAL: 3,
        ContractFamily.COIN_M_PERPETUAL: 3,
        ContractFamily.COIN_M_DELIVERY: 3,
    },
    source="the limit set (test)",
)
"""The registry's leverage keys: 5x global, 5x crypto and quarterly, 3x TradFi and COIN-M."""


def _listing(**types: str) -> ExchangeInfo:
    """A listing with one instrument per symbol, of the given ``contractType``."""
    return ExchangeInfo(
        symbols=tuple(
            make_instrument(symbol=symbol, pair=symbol, contract_type=kind)
            for symbol, kind in types.items()
        ),
        as_of_utc_ns=AS_OF_NS,
    )


def _leverages(**by_symbol: int) -> tuple[SymbolConfig, ...]:
    """Symbol configurations with the given leverage per symbol."""
    return tuple(
        SymbolConfig(**symbol_config_fields(symbol=symbol, leverage=leverage))
        for symbol, leverage in by_symbol.items()
    )


def _held(*symbols: str, **leverage: int) -> ExchangeFacts:
    """Clean facts with an open position on ``symbols`` and the given leverage per symbol."""
    return clean_facts(
        positions=tuple(make_position(symbol=symbol) for symbol in symbols),
        symbol_configs=_leverages(**leverage),
        exchange_info=_listing(BTCUSDT="PERPETUAL", ETHUSDT="PERPETUAL"),
    )


def test_an_open_position_at_its_cap_passes_and_one_above_fails() -> None:
    at_cap = checks.check_leverage_cap(_held("BTCUSDT", BTCUSDT=5, ETHUSDT=3), LIMIT_CAPS)
    assert at_cap.status is CheckStatus.PASS
    assert "open within the cap: BTCUSDT 5x (cap 5x)" in at_cap.observed
    over = checks.check_leverage_cap(_held("BTCUSDT", BTCUSDT=6, ETHUSDT=3), LIMIT_CAPS)
    assert over.status is CheckStatus.FAIL
    assert over.observed.startswith("open above the cap: BTCUSDT 6x (cap 5x)")
    assert "CRYPTO_PERPETUAL 5x" in over.required
    assert "the limit set (test)" in over.required
    assert over.required.endswith("; the family from the listing's contractType alone")


def test_a_flat_symbol_above_the_cap_is_information_and_never_a_verdict() -> None:
    """R13: flat symbols' settings are shown as information; only an OPEN position can fail."""
    flat = checks.check_leverage_cap(_held("ETHUSDT", BTCUSDT=125, ETHUSDT=3), LIMIT_CAPS)
    assert flat.status is CheckStatus.PASS
    assert "flat (information): BTCUSDT 125x" in flat.observed
    assert "open within the cap: ETHUSDT 3x (cap 5x)" in flat.observed
    nothing_open = checks.check_leverage_cap(_held(BTCUSDT=125, ETHUSDT=125), LIMIT_CAPS)
    assert nothing_open.status is CheckStatus.PASS
    assert nothing_open.observed == (
        "no open position; flat (information): BTCUSDT 125x, ETHUSDT 125x"
    )
    # the same setting on an open position is judged
    held = checks.check_leverage_cap(_held("BTCUSDT", BTCUSDT=125, ETHUSDT=3), LIMIT_CAPS)
    assert held.status is CheckStatus.FAIL
    assert "flat (information): ETHUSDT 3x" in held.observed


def test_a_position_row_with_no_quantity_is_flat_for_the_leverage_cap() -> None:
    """positionRisk keeps a zero row (a symbol with only an order, or the empty side in hedge
    mode); only ``Position.is_open`` makes a symbol open, so a zero row never makes it fail."""
    zero = make_position(symbol="BTCUSDT", position_amount="0")
    facts = clean_facts(positions=(zero,), symbol_configs=_leverages(BTCUSDT=125, ETHUSDT=3))
    flat = checks.check_leverage_cap(facts, LIMIT_CAPS)
    assert flat.status is CheckStatus.PASS
    assert flat.observed == "no open position; flat (information): BTCUSDT 125x, ETHUSDT 3x"
    # hedge mode: an empty LONG row after an open SHORT row leaves the symbol open
    rows = (
        make_position(symbol="BTCUSDT", position_side="SHORT"),
        make_position(symbol="BTCUSDT", position_side="LONG", position_amount="0"),
    )
    hedged = clean_facts(
        positions=rows,
        symbol_configs=_leverages(BTCUSDT=125, ETHUSDT=3),
        exchange_info=_listing(BTCUSDT="PERPETUAL"),
    )
    held = checks.check_leverage_cap(hedged, LIMIT_CAPS)
    assert held.status is CheckStatus.FAIL
    assert held.observed == (
        "open above the cap: BTCUSDT 125x (cap 5x); flat (information): ETHUSDT 3x"
    )


def test_an_open_position_above_its_cap_fails_even_when_another_open_one_is_unjudged() -> None:
    """FAIL outranks UNKNOWN: a position that cannot be judged never hides one above its cap."""
    facts = clean_facts(
        positions=(make_position(symbol="BTCUSDT"), make_position(symbol="ETHUSDT")),
        symbol_configs=_leverages(BTCUSDT=6),
        exchange_info=_listing(BTCUSDT="PERPETUAL"),
    )
    result = checks.check_leverage_cap(facts, LIMIT_CAPS)
    assert result.status is CheckStatus.FAIL
    assert result.observed == "open above the cap: BTCUSDT 6x (cap 5x)"
    assert result.detail == checks._LEVERAGE_ABOVE_NOTE


def test_the_cap_of_an_open_position_is_the_cap_of_its_family() -> None:
    """min(global cap, family cap): a TradFi position at 4x is above its 3x even under a 5x cap."""
    listing = _listing(BTCUSDT="PERPETUAL", TSLAUSDT="TRADIFI_PERPETUAL")
    scope = ("BTCUSDT", "TSLAUSDT")

    def judged(symbol: str, leverage: int) -> CheckResult:
        facts = clean_facts(
            positions=(make_position(symbol=symbol),),
            symbol_configs=_leverages(**{s: leverage if s == symbol else 1 for s in scope}),
            margin_scope=scope,
            exchange_info=listing,
        )
        return checks.check_leverage_cap(facts, LIMIT_CAPS)

    assert judged("BTCUSDT", 4).status is CheckStatus.PASS
    tradfi = judged("TSLAUSDT", 4)
    assert tradfi.status is CheckStatus.FAIL
    assert "TSLAUSDT 4x (cap 3x)" in tradfi.observed
    assert judged("TSLAUSDT", 3).status is CheckStatus.PASS
    # a family cap above the global cap does not raise it
    loose = checks.LeverageCaps(
        global_cap=5, family_caps={ContractFamily.CRYPTO_PERPETUAL: 20}, source="test"
    )
    facts = _held("BTCUSDT", BTCUSDT=6, ETHUSDT=1)
    assert checks.check_leverage_cap(facts, loose).status is CheckStatus.FAIL
    assert loose.bounds(ContractFamily.CRYPTO_PERPETUAL) == (5, 5)
    assert loose.bounds(ContractFamily.TRADIFI_PERPETUAL) == (5, 5)  # no entry: the global cap


def test_the_printed_caps_are_the_caps_in_force() -> None:
    """The report prints min(global cap, family cap), never a family key above the global cap."""
    caps = checks.LeverageCaps(
        global_cap=5,
        family_caps={ContractFamily.CRYPTO_PERPETUAL: 20, ContractFamily.TRADIFI_PERPETUAL: 3},
        source="test",
    )
    assert caps.text() == "CRYPTO_PERPETUAL 5x, TRADIFI_PERPETUAL 3x (global 5x)"
    assert checks.LeverageCaps.flag(7).text() == "7x"


@pytest.mark.parametrize(
    ("kind", "family"),
    [
        ("PERPETUAL", ContractFamily.CRYPTO_PERPETUAL),
        ("TRADIFI_PERPETUAL", ContractFamily.TRADIFI_PERPETUAL),
        ("CURRENT_QUARTER", ContractFamily.QUARTERLY_DELIVERY),
        ("NEXT_QUARTER", ContractFamily.QUARTERLY_DELIVERY),
        ("CURRENT_MONTH", ContractFamily.UNKNOWN),
        ("PERPETUAL_DELIVERING", ContractFamily.UNKNOWN),
    ],
)
def test_the_family_comes_from_the_contract_type_of_the_listing(
    kind: str, family: ContractFamily
) -> None:
    """Only the named family has the 7x cap; an unmapped type is UNKNOWN (7x to 50x)."""
    tight = family if family.is_known else ContractFamily.CRYPTO_PERPETUAL
    caps = checks.LeverageCaps(
        global_cap=50,
        family_caps={f: 7 if f is tight else 50 for f in ContractFamily if f.is_known},
        source="test",
    )
    facts = clean_facts(
        positions=(make_position(symbol="BTCUSDT"),),
        symbol_configs=_configs(BTCUSDT={"leverage": 8}, ETHUSDT={"leverage": 1}),
        exchange_info=_listing(BTCUSDT=kind),
    )
    result = checks.check_leverage_cap(facts, caps)
    if family.is_known:
        assert result.status is CheckStatus.FAIL
        assert "BTCUSDT 8x (cap 7x)" in result.observed
    else:
        assert result.status is CheckStatus.UNKNOWN
        assert "BTCUSDT 8x, family not known (cap 7x to 50x)" in result.observed


def test_an_open_position_of_an_unknown_family_is_judged_only_when_every_family_agrees() -> None:
    """Not listed: within the tightest cap passes, above the global cap fails, else UNKNOWN."""

    def judged(leverage: int, listing: ExchangeInfo | None) -> CheckResult:
        failure = read_failure("exchange_info", UNREAD)
        facts = clean_facts(
            positions=(make_position(symbol="ETHUSDT"),),
            symbol_configs=_configs(BTCUSDT={"leverage": 1}, ETHUSDT={"leverage": leverage}),
            exchange_info=listing,
            failures={} if listing is not None else {"exchange_info": failure},
        )
        return checks.check_leverage_cap(facts, LIMIT_CAPS)

    unlisted = _listing(BTCUSDT="PERPETUAL")
    assert judged(3, unlisted).status is CheckStatus.PASS
    assert judged(6, unlisted).status is CheckStatus.FAIL
    between = judged(4, unlisted)
    assert between.status is CheckStatus.UNKNOWN
    assert "ETHUSDT 4x, family not known (cap 3x to 5x)" in between.observed
    at_global = judged(5, unlisted)  # within the crypto 5x, above the TradFi 3x: not known
    assert at_global.status is CheckStatus.UNKNOWN
    assert "ETHUSDT 5x, family not known (cap 3x to 5x)" in at_global.observed
    unread = judged(4, None)
    assert unread.status is CheckStatus.UNKNOWN
    assert f"exchange_info: {UNREAD}" in unread.detail


def test_positions_that_were_not_read_are_never_judged_flat() -> None:
    unread = {"positions": None, "failures": {"positions": read_failure("positions")}}
    configs = _configs(BTCUSDT={"leverage": 20}, ETHUSDT={"leverage": 3})
    above = checks.check_leverage_cap(clean_facts(symbol_configs=configs, **unread), LIMIT_CAPS)
    assert above.status is CheckStatus.UNKNOWN  # it may be open: never a pass, never a FAIL
    assert "BTCUSDT 20x above the cap 5x, open or flat not read" in above.observed
    assert f"positions: {UNREAD}" in above.detail
    within = checks.check_leverage_cap(clean_facts(**unread), LIMIT_CAPS)
    assert within.status is CheckStatus.PASS  # no setting is above any cap, open or flat
    assert within.observed.startswith("open or flat not read, within the cap: BTCUSDT 3x")


def test_leverage_of_an_unlisted_symbol_is_unknown_only_when_it_is_open() -> None:
    configs = _configs(BTCUSDT={"leverage": 3})
    flat = checks.check_leverage_cap(clean_facts(symbol_configs=configs), LIMIT_CAPS)
    assert flat.status is CheckStatus.PASS
    assert "ETHUSDT leverage not reported" in flat.observed
    held = clean_facts(symbol_configs=configs, positions=(make_position(symbol="ETHUSDT"),))
    result = checks.check_leverage_cap(held, LIMIT_CAPS)
    assert result.status is CheckStatus.UNKNOWN
    assert "not judged: ETHUSDT leverage not reported" in result.observed


def test_no_leverage_text_asks_the_user_to_change_a_setting() -> None:
    """R13 removes the app instruction: the program sets the leverage itself (Phase 5)."""
    results = [
        checks.check_leverage_cap(_held("BTCUSDT", BTCUSDT=125, ETHUSDT=125), LIMIT_CAPS),
        checks.check_leverage_cap(_held(BTCUSDT=125, ETHUSDT=125), LIMIT_CAPS),
        checks.check_leverage_cap(_held("BTCUSDT", BTCUSDT=1, ETHUSDT=1), LIMIT_CAPS),
        checks.check_leverage_cap(clean_facts(), None),
    ]
    assert [r.status for r in results][:3] == [
        CheckStatus.FAIL,
        CheckStatus.PASS,
        CheckStatus.PASS,
    ]
    for result in results:
        text = f"{result.observed} {result.required} {result.detail}"
        assert "Binance app" not in text
        assert "Lower the leverage" not in text
        assert checks.ANSWER_ACCOUNT_SETUP in result.sources
    assert "never touched" in results[0].detail
    assert "information" in results[1].detail


def test_a_long_scope_stays_within_the_text_bound() -> None:
    names = [f"{'X' * 30}{n:02d}USDT" for n in range(64)]
    for open_every_symbol in (True, False):
        facts = clean_facts(
            positions=tuple(make_position(symbol=s) for s in names) if open_every_symbol else (),
            symbol_configs=tuple(
                SymbolConfig(**symbol_config_fields(symbol=s, leverage=125)) for s in names
            ),
            margin_scope=tuple(names),
        )
        result = checks.check_leverage_cap(facts, LIMIT_CAPS)
        assert result.status is (CheckStatus.FAIL if open_every_symbol else CheckStatus.PASS)
        assert len(result.observed) <= MAX_TEXT_CHARS
        assert "more" in result.observed
        assert len(result.required) <= MAX_TEXT_CHARS


def test_leverage_caps_are_whole_numbers_for_known_families() -> None:
    assert checks.LeverageCaps.flag(7).family_caps == {}
    assert checks.LeverageCaps.flag(7).source == checks.LEVERAGE_FLAG_SOURCE
    assert checks.LeverageCaps.flag(7).bounds(ContractFamily.UNKNOWN) == (7, 7)
    assert LIMIT_CAPS.bounds(ContractFamily.UNKNOWN) == (3, 5)
    families = {ContractFamily.CRYPTO_PERPETUAL: 5}
    frozen = checks.LeverageCaps(global_cap=5, family_caps=families, source="test")
    families[ContractFamily.CRYPTO_PERPETUAL] = 50
    assert frozen.bounds(ContractFamily.CRYPTO_PERPETUAL) == (5, 5)
    with pytest.raises(TypeError):
        frozen.family_caps[ContractFamily.CRYPTO_PERPETUAL] = 50  # type: ignore[index]
    for bad in (
        {"global_cap": 0, "family_caps": {}, "source": "x"},
        {"global_cap": True, "family_caps": {}, "source": "x"},
        {"global_cap": 5, "family_caps": {}, "source": ""},
        {"global_cap": 5, "family_caps": {ContractFamily.UNKNOWN: 3}, "source": "x"},
        {"global_cap": 5, "family_caps": {"CRYPTO_PERPETUAL": 3}, "source": "x"},
        {"global_cap": 5, "family_caps": {ContractFamily.CRYPTO_PERPETUAL: 0}, "source": "x"},
        {"global_cap": 5, "family_caps": {ContractFamily.CRYPTO_PERPETUAL: 2.0}, "source": "x"},
    ):
        with pytest.raises(ValueError, match="leverage caps"):
            checks.LeverageCaps(**bad)  # type: ignore[arg-type]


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
    assert checks.check_key_transfer_flags(facts, SEPARATE).status is _expected(values)


@pytest.mark.parametrize("values", list(itertools.product((False, True, None), repeat=3)))
def test_trading_scope_passes_only_when_all_three_are_explicitly_false(
    values: tuple[bool | None, ...],
) -> None:
    flags = dict(zip(TRADING_FLAGS, values, strict=True))
    facts = clean_facts(restrictions=_restrictions(**flags))
    assert checks.check_key_trading_scope(facts, SEPARATE).status is _expected(values)


def test_a_withdrawal_permission_fails_and_names_the_flag() -> None:
    facts = clean_facts(restrictions=_restrictions(enable_withdrawals=True))
    result = checks.check_key_transfer_flags(facts, SEPARATE)
    assert result.status is CheckStatus.FAIL
    assert "enableWithdrawals" in result.observed
    assert "never changes" in result.detail


def test_the_account_can_withdraw_flag_is_not_evidence_about_the_key() -> None:
    account = AccountConfig(**account_config_fields(can_withdraw=True))
    facts = clean_facts(account_config=account)
    assert checks.check_key_transfer_flags(facts, SEPARATE).status is CheckStatus.PASS
    unread = clean_facts(
        account_config=account,
        restrictions=None,
        failures={"api_permissions": read_failure("api_permissions")},
    )
    result = checks.check_key_transfer_flags(unread, SEPARATE)
    assert result.status is CheckStatus.UNKNOWN
    assert "BX-PROBE-15" in result.detail


def test_unread_restrictions_are_unknown_for_both_key_checks() -> None:
    facts = clean_facts(
        restrictions=None, failures={"api_permissions": read_failure("api_permissions", UNREAD)}
    )
    assert checks.check_key_transfer_flags(facts, SEPARATE).status is CheckStatus.UNKNOWN
    assert checks.check_key_trading_scope(facts, SEPARATE).status is CheckStatus.UNKNOWN


@pytest.mark.parametrize(
    ("flag", "expected"),
    [(False, CheckStatus.PASS), (True, CheckStatus.FAIL), (None, CheckStatus.UNKNOWN)],
)
def test_a_read_key_passes_only_with_the_futures_permission_explicitly_off(
    flag: bool | None, expected: CheckStatus
) -> None:
    """SC-D03 (2), F4, SAFE-05: a read key reads only. True fails; not said is unknown, not off."""
    facts = clean_facts(restrictions=_restrictions(enable_futures=flag))
    assert checks.check_key_futures_permission(facts, SEPARATE).status is expected


def test_a_read_key_with_the_futures_permission_fails_with_the_fix_and_the_probe() -> None:
    result = checks.check_key_futures_permission(
        clean_facts(restrictions=_restrictions(enable_futures=True)), SEPARATE
    )
    assert result.status is CheckStatus.FAIL
    assert result.observed == "ON: enableFutures"
    assert "SC-D03" in result.sources
    assert "Remove 'Enable Futures'" in result.detail
    assert "BX-PROBE-15" in result.detail  # reads that stop working are the probe's answer


def test_unread_restrictions_make_the_futures_check_unknown_with_the_failure_reason() -> None:
    facts = clean_facts(
        restrictions=None, failures={"api_permissions": read_failure("api_permissions", UNREAD)}
    )
    result = checks.check_key_futures_permission(facts, SEPARATE)
    assert result.status is CheckStatus.UNKNOWN
    assert UNREAD in result.detail
    assert result.observed == "not read"


def test_the_futures_check_can_no_longer_be_a_warn_so_it_cannot_hide_behind_a_pass() -> None:
    for flag in (True, False, None):
        facts = clean_facts(restrictions=_restrictions(enable_futures=flag))
        assert checks.check_key_futures_permission(facts, SEPARATE).status is not CheckStatus.WARN
    assert checks.check_key_futures_permission(
        clean_facts(restrictions=None), SEPARATE
    ).status is not (CheckStatus.WARN)


# --- mandatory facts that were not read (F2) -----------------------------------------------------
# (apiTradingStatus and the COIN-M side were facts with no read at all; both are read now, see
# test_trading_status_check.py and test_coin_m_check.py)


@pytest.mark.parametrize(
    ("check", "check_id"),
    [
        (lambda: checks.check_coinm_flat(clean_facts(coin_m=None)), "BX-DC-13.coinm_flat"),
    ],
)
def test_a_mandatory_fact_with_no_read_is_an_unknown_check_never_a_pass(
    check: Callable[[], CheckResult], check_id: str
) -> None:
    result = check()
    assert result.check_id == check_id
    assert result.status is CheckStatus.UNKNOWN
    assert result.observed.startswith("not read")
    assert "never 'flat'" in result.detail
    assert "BX-DC-13" in result.sources


def test_the_leverage_check_without_a_cap_is_unknown_and_names_the_flag() -> None:
    result = checks.check_leverage_cap(clean_facts(), None)
    assert result.status is CheckStatus.UNKNOWN
    assert "--max-leverage" in result.detail
    assert "RK-L09" in result.required
    # a cap that exists is judged
    flagged = checks.check_leverage_cap(clean_facts(), checks.LeverageCaps.flag(5))
    assert flagged.status is CheckStatus.PASS
    assert flagged.required == "every open position at most its cap (--max-leverage): 5x"


def test_the_leverage_check_without_a_cap_is_unknown_even_with_nothing_in_scope() -> None:
    facts = clean_facts(margin_scope=(), symbol_configs=None)
    assert checks.check_leverage_cap(facts, None).status is CheckStatus.UNKNOWN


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
    from tests.unit.exchange_core.support import make_book, make_instrument  # noqa: PLC0415
    from trader_domain.exchange_models import ExchangeInfo  # noqa: PLC0415

    info = ExchangeInfo(symbols=(make_instrument(),), as_of_utc_ns=AS_OF_NS)
    good = PublicFacts(
        server_time_ms=1, offset=ok_offset(), exchange_info=info, book_tickers=make_book("BTCUSDT")
    )
    assert checks.check_ping_time(good).status is CheckStatus.PASS
    confirmed = checks.check_ping_info(good)
    assert confirmed.status is CheckStatus.PASS
    assert "1 symbols, 1 in status TRADING" in confirmed.observed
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
    unconfirmed = PublicFacts(server_time_ms=1, offset=ok_offset(), exchange_info=info)
    assert checks.check_ping_info(unconfirmed).status is CheckStatus.UNKNOWN  # no live read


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
