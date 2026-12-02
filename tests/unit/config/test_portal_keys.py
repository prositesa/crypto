"""Approved P17 defaults, strict rows and display-only benchmark boundaries.

The independent table is transcribed from FN0 and its closing amendments:
SIMPLIFY-P17-P20, PHASE-1-4-GAPS, DESIGN-CONTINUITY and BENCHMARK-PERCENT-30M.
Registration is not runtime adoption, timing calibration or phase acceptance.
"""

import json
from collections.abc import Mapping
from decimal import Decimal
from types import MappingProxyType
from typing import Final

import pytest

from tests.unit.config.support import GOVERNOR, raw_row, row, valid_bootstrap
from trader.config import ConfigError, IssueKind, build_settings, default_registry
from trader.config import keys as k
from trader.config.phase_gate import evaluate_phase_exit, exit_names, live_lock_open
from trader.config.vocab import AiReach, KeyClass
from trader_domain.portal_candle_reads import DEFAULT_CHART_POLICY
from trader_domain.portal_devices import DAY_MS, DEFAULT_DEVICE_POLICY
from trader_domain.portal_security import DEFAULT_REQUEST_POLICY
from trader_domain.portal_stream import DEFAULT_POLICY as STREAM_POLICY
from trader_domain.portal_watch_leases import DEFAULT_POLICY as WATCH_POLICY
from trader_domain.risk_aggregate import AggregatePolicy
from trader_domain.risk_limits import LimitSetStatus, RiskLimitSet

REGISTRY: Final = default_registry()
PORTAL_DEFAULTS: Final[Mapping[str, object]] = MappingProxyType(
    {
        "runtime.dash.allowed_clients": ("192.168.0.100", "10.77.0.2"),
        "runtime.dash.device_idle_days": 30,
        "runtime.dash.device_max_days": 180,
        "runtime.dash.max_devices": 4,
        "runtime.dash.pair_code_ttl_s": 600,
        "runtime.dash.pair_max_failures": 5,
        "runtime.dash.pair_lockout_s": 900,
        "runtime.dash.sse.max_hz_desktop": 5,
        "runtime.dash.sse.max_hz_phone": 2,
        "runtime.dash.sse.heartbeat_s": 5,
        "runtime.dash.sse.client_dead_s": 15,
        "runtime.dash.stale_ms.mark": 3000,
        "runtime.dash.stale_ms.book": 2000,
        "runtime.dash.view_watch.max_symbols": 2,
        "runtime.dash.view_watch.lease_s": 60,
        "runtime.dash.chart.weight_per_min": 120,
        "exec.manual.confirm_dialog": True,
        "exec.manual.max_per_min": 20,
        "ui.numerals": "latn",
        "ui.timezone": "Asia/Riyadh",
        "ui.theme": "light",
        "ui.trade_theme": "light",
        "ui.color_up": "green",
        "bench.daily_pct": Decimal(10),
        "bench.target_equity_usd": Decimal(30_000_000),
    }
)
_PORTAL_KEY_COUNT: Final = 25
_EXIT_NAMES: Final = ("vp10_pass", "regression_green", "docs_updated", "user_approval")
_TIMING_NAMES: Final = (
    "runtime.dash.device_idle_days",
    "runtime.dash.device_max_days",
    "runtime.dash.pair_code_ttl_s",
    "runtime.dash.pair_lockout_s",
    "runtime.dash.sse.max_hz_desktop",
    "runtime.dash.sse.max_hz_phone",
    "runtime.dash.sse.heartbeat_s",
    "runtime.dash.sse.client_dead_s",
    "runtime.dash.stale_ms.mark",
    "runtime.dash.stale_ms.book",
    "runtime.dash.view_watch.lease_s",
    "runtime.dash.chart.weight_per_min",
    "exec.manual.max_per_min",
)


def test_only_approved_portal_rows_are_added_with_exact_typed_defaults() -> None:
    assert len(k.PHASE_17_KEYS) == len(PORTAL_DEFAULTS) == _PORTAL_KEY_COUNT
    assert {key.name for key in k.PHASE_17_KEYS} == set(PORTAL_DEFAULTS)
    settings = build_settings(valid_bootstrap())
    for name, expected in PORTAL_DEFAULTS.items():
        assert settings.values[name] == expected
        assert type(settings.values[name]) is type(expected)
        assert settings.versions[name] == 0


@pytest.mark.parametrize("name", [*PORTAL_DEFAULTS, "ui.locale"])
def test_portal_configuration_is_h_and_never_ai_readable_or_writable(name: str) -> None:
    key, rule = REGISTRY.resolve(name), REGISTRY.rule_for(name)
    assert rule is not None
    assert (key.cls, rule.ai_reach) == (KeyClass.H, AiReach.NEVER)
    with pytest.raises(ConfigError) as read:
        REGISTRY.check_ai_read(name, tool="get_risk_limits")
    assert read.value.kinds == {IssueKind.CLASS_VIOLATION}
    with pytest.raises(ConfigError) as write:
        REGISTRY.check_ai_write(name, tool="set_active_universe", role="RISK_GOVERNOR")
    assert write.value.kinds == {IssueKind.CLASS_VIOLATION}
    with pytest.raises(ConfigError) as load:
        build_settings(
            valid_bootstrap(), [row(key, json.dumps(str(key.default.value)), actor=GOVERNOR)]
        )
    assert IssueKind.CLASS_VIOLATION in load.value.kinds


@pytest.mark.parametrize("locale", ["ar", "en"])
def test_locale_accepts_both_approved_languages(locale: str) -> None:
    settings = build_settings(valid_bootstrap(), [row(k.UI_LOCALE, json.dumps(locale))])
    assert settings.get(k.UI_LOCALE) == locale
    assert settings.version_of(k.UI_LOCALE) == 1
    assert build_settings(valid_bootstrap()).get(k.UI_LOCALE) == "ar"


@pytest.mark.parametrize("value", ['"AR"', '"fr"', '" ar"', '""', "1", "true", "null"])
def test_locale_refuses_invalid_language_case_and_non_string(value: str) -> None:
    with pytest.raises(ConfigError) as caught:
        build_settings(valid_bootstrap(), [row(k.UI_LOCALE, value)])
    assert caught.value.kinds <= {IssueKind.INVALID_VALUE, IssueKind.WRONG_TYPE}


@pytest.mark.parametrize(
    "name", [name for name, value in PORTAL_DEFAULTS.items() if type(value) is int]
)
@pytest.mark.parametrize("value", ['"1"', "1.0", "true", "null", "0", "-1"])
def test_count_and_time_rows_are_positive_strict_integers(name: str, value: str) -> None:
    with pytest.raises(ConfigError) as caught:
        REGISTRY.parse_value(REGISTRY.resolve(name), value)
    assert caught.value.kinds <= {IssueKind.INVALID_VALUE, IssueKind.WRONG_TYPE}


@pytest.mark.parametrize("name", ["bench.daily_pct", "bench.target_equity_usd"])
@pytest.mark.parametrize("value", ["10", "10.0", '"1e9"', '"NaN"', "true", '"-1"'])
def test_benchmarks_require_finite_plain_nonnegative_decimal_strings(name: str, value: str) -> None:
    with pytest.raises(ConfigError):
        REGISTRY.parse_value(REGISTRY.resolve(name), value)


@pytest.mark.parametrize(
    "value", ["[]", '["192.168.0.100","192.168.0.100"]', '["0.0.0.0/0"]', '["010.77.0.2"]', "[1]"]
)
def test_portal_clients_are_distinct_nonempty_canonical_ipv4_addresses(value: str) -> None:
    with pytest.raises(ConfigError):
        REGISTRY.parse_value(k.RUNTIME_DASH_ALLOWED_CLIENTS, value)


def test_existing_domain_policy_defaults_match_registered_values_without_claiming_adoption() -> (
    None
):
    settings = build_settings(valid_bootstrap())
    values = settings.values
    assert values["runtime.dash.allowed_clients"] == DEFAULT_REQUEST_POLICY.allowed_clients
    assert (
        settings.get(k.RUNTIME_DASH_DEVICE_IDLE_DAYS) * DAY_MS
        == DEFAULT_DEVICE_POLICY.device_idle_ms
    )
    assert (
        settings.get(k.RUNTIME_DASH_DEVICE_MAX_DAYS) * DAY_MS == DEFAULT_DEVICE_POLICY.device_max_ms
    )
    assert values["runtime.dash.max_devices"] == DEFAULT_DEVICE_POLICY.max_devices
    assert values["runtime.dash.pair_max_failures"] == DEFAULT_DEVICE_POLICY.pair_max_failures
    assert (
        settings.get(k.RUNTIME_DASH_PAIR_CODE_TTL_S) * 1000
        == DEFAULT_DEVICE_POLICY.pair_code_ttl_ms
    )
    assert (
        settings.get(k.RUNTIME_DASH_PAIR_LOCKOUT_S) * 1000 == DEFAULT_DEVICE_POLICY.pair_lockout_ms
    )
    assert values["runtime.dash.sse.max_hz_desktop"] == STREAM_POLICY.book_hz_desktop
    assert values["runtime.dash.sse.max_hz_phone"] == STREAM_POLICY.book_hz_phone
    assert settings.get(k.RUNTIME_DASH_SSE_HEARTBEAT_S) * 1000 == STREAM_POLICY.heartbeat_ms
    assert settings.get(k.RUNTIME_DASH_SSE_CLIENT_DEAD_S) * 1000 == STREAM_POLICY.client_dead_ms
    assert values["runtime.dash.view_watch.max_symbols"] == WATCH_POLICY.max_symbols
    assert settings.get(k.RUNTIME_DASH_VIEW_WATCH_LEASE_S) * 1000 == WATCH_POLICY.lease_ms
    assert values["runtime.dash.chart.weight_per_min"] == DEFAULT_CHART_POLICY.weight_per_min
    for name in _TIMING_NAMES:
        assert "UNQUALIFIED calibration candidate" in REGISTRY.resolve(name).source


@pytest.mark.parametrize("amount", ["0", "1000000000"])
def test_benchmark_changes_and_absence_do_not_change_real_risk_policies(amount: str) -> None:
    baseline = build_settings(valid_bootstrap())
    changed = build_settings(
        valid_bootstrap(),
        [
            row(k.BENCH_DAILY_PCT, json.dumps(amount)),
            row(k.BENCH_TARGET_EQUITY_USD, json.dumps(amount)),
        ],
    )
    absent = {
        name: value for name, value in baseline.values.items() if not name.startswith("bench.")
    }
    assert changed.get(k.BENCH_DAILY_PCT) == Decimal(amount)
    assert changed.get(k.BENCH_TARGET_EQUITY_USD) == Decimal(amount)
    expected_limits = RiskLimitSet.from_values(absent, status=LimitSetStatus.REGISTRY_DEFAULT)
    expected_aggregate = AggregatePolicy.from_values(absent)
    for values in (baseline.values, changed.values):
        assert (
            RiskLimitSet.from_values(values, status=LimitSetStatus.REGISTRY_DEFAULT)
            == expected_limits
        )
        assert AggregatePolicy.from_values(values) == expected_aggregate


def test_exit_names_are_required_results_and_registration_creates_no_passed_gate() -> None:
    assert k.PHASE_17_EXIT_NAMES == ("vp10_pass",)
    assert exit_names(17) == _EXIT_NAMES
    absent = evaluate_phase_exit(17, {})
    assert not absent.passed
    assert absent.missing == _EXIT_NAMES
    assert evaluate_phase_exit(17, dict.fromkeys(_EXIT_NAMES, True)).passed
    assert not live_lock_open({17}, k.LIVE_LOCK_PHASE)
    values = build_settings(valid_bootstrap()).values
    assert not any(name.startswith("phase.17.exit.") for name in values)
    for name in _EXIT_NAMES:
        for value in ("true", "false"):
            with pytest.raises(ConfigError) as caught:
                build_settings(valid_bootstrap(), [raw_row(k.phase_exit_key_name(17, name), value)])
            assert caught.value.kinds == {IssueKind.UNKNOWN_KEY}


@pytest.mark.parametrize(
    "name",
    [
        "bench.daily_usd",
        "notify.email.to",
        "notify.email.from",
        "notify.smtp.host",
        "notify.smtp.port",
        "notify.smtp.tls",
    ],
)
def test_retired_benchmark_and_smtp_configuration_are_not_registered(name: str) -> None:
    with pytest.raises(ConfigError) as caught:
        REGISTRY.resolve(name)
    assert caught.value.kinds == {IssueKind.UNKNOWN_KEY}
