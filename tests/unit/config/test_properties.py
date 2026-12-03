"""Property tests: whatever the input, the loader returns a result or raises ``ConfigError``.

The fail-closed contract is "no input crashes the loader and no bad input starts it". Hypothesis
searches for an input that raises any other exception, or that is accepted when it should not be.
"""

import json
import math
from collections.abc import Callable, Mapping
from decimal import Decimal
from enum import StrEnum
from types import MappingProxyType
from typing import Final

import pytest
from hypothesis import example, given
from hypothesis import strategies as st

from tests.unit.config.support import bootstrap_text, raw_row, row, valid_bootstrap
from tests.unit.config.test_kraken_keys import KR1_DEFAULTS
from tests.unit.config.test_map_keys import MAP_DEFAULTS
from tests.unit.config.test_protection_keys import DEFAULTS as PHASE_5_PROTECTION_DEFAULTS
from tests.unit.config.test_recon_keys import EXPECTED as RECON_DEFAULTS
from tests.unit.config.test_risk_keys import AGGREGATE_DEFAULTS, PHASE_4_DEFAULTS
from tests.unit.config.test_tool_keys import DEFAULTS as PHASE_5_TOOL_DEFAULTS
from trader.config import ConfigError, IssueKind, build_settings, default_registry, parse_bootstrap
from trader.config import keys as k
from trader.config.brain_keys import EnsembleMode, RoutingMode
from trader.config.keys import decimal_key
from trader.config.registry import AnyKey, DefaultKind, Registry
from trader.config.vocab import (
    BookSnapshotLimit,
    ConfirmPolicy,
    DepthSpeed,
    ExchangeEnv,
    IsolationLevel,
    MarkPriceSpeed,
    PlanClass,
    PositionPolicy,
)
from trader_domain.key_model import ExchangeKeyModel
from trader_domain.market_models import StreamHost

REGISTRY = default_registry()
KEYS = REGISTRY.keys
MAX_SAFE_INT = 2**53 - 1

# --- the Python type each key hands to the code ------------------------------------------------
# Typed in from the documents, NOT read back from ``key.default``: a default may have a different
# type from the legal values. ``sec.gov.max_loosen_step_fraction`` defaults to the string "OFF"
# and otherwise takes a positive number (SECURITY.md SC-14.2, SC-D04 rule 7; RD-Q-06, RD-Q-10), so
# "same type as the default" is the wrong oracle for it. A key without a row here fails
# ``test_the_type_table_names_exactly_the_registered_keys``: a new key needs a typing decision.
OFF: Final = "OFF"
OFF_OR_POSITIVE_NUMBER_KEY: Final = "sec.gov.max_loosen_step_fraction"

# Class H switches (SC-14.2, DP section 6, AI_PROVIDERS). The AR-P-01 exit checks are NOT keys: a
# ``phase.<nn>.exit.<name>`` name is refused as unknown (SWSC-02 of the Step 1b review).
_BOOL_KEYS: Final = (
    "privacy.external_absolute_values",
    "provider.claude_cli.enabled",
    "provider.codex_cli.enabled",
    "provider.agy_cli.enabled",
    "provider.ollama.enabled",
    "provider.anthropic_api.enabled",
    "provider.openai_api.enabled",
    "provider.gemini_api.enabled",
    "provider.grok_cli.enabled",  # brain plan B0: the provider ids of 2026-10-15
    "provider.copilot_cli.enabled",
    "provider.kimi_cli.enabled",
    "provider.vibe_cli.enabled",
    "notify.toast.enabled",
    "notify.telegram.enabled",
    "notify.email.enabled",
    "notify.offpc.accepted",
    "setup.complete",
    "trigger.session_filter.enabled",
    "stream.compression",  # Phase 3 hub (task T11), decision D5
    # Brain PLAN5.4: literal B7/B8 type declarations.
    "ai.early.enabled",
    "budget.claude_cli.ramp",
    "budget.agy_cli.ramp",
    "budget.codex_cli.ramp",
    "budget.grok_cli.ramp",
    "budget.kimi_cli.ramp",
    "budget.copilot_cli.ramp",
    "budget.ollama.ramp",
    "exec.entry.resting_allowed",  # P5 E2: EXECUTION EX-34, RD-Q-33 (a switch)
    "exec.manual.symbol_lock",  # P5 E11: HUMAN boolean switch
)
_INT_KEYS: Final = (  # durations, counts, pages, steps (SC-14.2, AI_AGENT.md, DP section 6)
    "phase.live_requires",
    "sec.keycheck.interval_min",
    "sec.gov.loosen_min_interval_s",
    "sec.gov.loosen_effect_delay_s",
    "sec.authority.recheck_interval_s",
    "sec.episode.max_denied_calls",
    "sec.lockdown.max_violations",
    "sec.lockdown.window_h",
    "sec.audit.full_verify_interval_h",
    "sec.log.failed_episode_retention_h",
    "ai_outage.flatten_after_s",
    "ai.aal.recover_hold_s",  # AI-HEALTH-PRODUCER-20261121: seconds
    "ai.health.evidence_max_age_s",  # AI-HEALTH-PRODUCER-20261121: seconds
    "setup.step",
    "runtime.db.busy_timeout_ms",
    "runtime.db.wal_autocheckpoint_pages",
    "runtime.heartbeat.interval_s",  # Linux plan L8: heartbeat interval in seconds
    "exec.recv_window_ms",  # BX-CFG-02, BX-TIME-01 (milliseconds)
    "time.offset_alarm_ms",  # BX-CFG-03 (milliseconds)
    "time.resync_interval_s",  # BX-CFG-03 (seconds)
    "venue.kraken.ws_ping_s",  # Kraken plan KR4: WebSocket protocol ping interval (seconds)
    "data.max_age_ms.book_top",  # Phase 3 data quality thresholds (MARKET_INTELLIGENCE section 11)
    "data.max_age_ms.book_top_throttled",
    "data.max_age_ms.mark",
    "data.max_age_ms.mark_rest",
    "data.max_age_ms.bar_close",
    "data.max_msg_age_ms",
    "data.conn_silence_ms",
    "data.first_msg_deadline_ms",
    "data.reconnect_storm_n",
    "data.reconnect_storm_window_s",
    "data.lag_window_s",
    "data.lag_warn_ms",
    "data.max_lag_ms",
    "data.enter_hold_ms.lag",
    "data.lag_baseline_s",
    "data.lag_excess_warn_ms",
    "data.lag_excess_fail_ms",
    "data.rest_rtt_warn_ms",
    "data.rest_rtt_fail_ms",
    "data.loop_lag_warn_ms",
    "data.loop_lag_fail_ms",
    "data.silence_k",
    "data.silence_cap_s",
    "data.activity_window_s",
    "data.verify_interval_s",
    "data.verify_max_age_s",
    "data.verify_grace_ms",
    "data.verify_grace_throttled_ms",
    "data.warn_dev_bps",
    "data.max_dev_bps",
    "data.enter_hold_ms.dev",
    "data.clear_hold_s",
    "data.backfill_deadline_s",
    "data.exchange_info.refresh_s",  # Phase 3 hub (task T10), decision D15
    "stream.rotate_after_h",  # Phase 3 hub (task T11), BX-CFG-09
    "stream.reconnect.backoff_initial_ms",
    "stream.reconnect.backoff_max_ms",
    "stream.reconnect.max_per_h",  # BX-RL-06
    "stream.silence_abort_s",  # decision D6
    "book.max_symbols",  # Phase 3 local order books (task T12)
    "book.max_resyncs_per_hour",
    "book.resync_cooloff_s",
    "book.align_deadline_s",
    "book.verify_max_age_s",
    "book.min_levels",
    "intel.history.min_days",  # Phase 3 candle history (task T14)
    "intel.history.weight_per_min",
    "intel.history.concurrency",
    # Brain PLAN5.4: literal B7/B8 type declarations.
    "ai.early.cadence_s",
    "episode.max_repair",
    "ensemble.pool.min_ok",
    "ai.early.cycle_offset_s",
    "ai.early.forecast_deadline_s",
    "ai.max_concurrent_calls",
    "ai.journal.pack_retention_days",
    "budget.claude_cli.max_calls_hour",
    "budget.claude_cli.max_calls_5h",
    "budget.claude_cli.max_calls_day",
    "budget.claude_cli.max_calls_week",
    "budget.claude_cli.min_gap_s",
    "budget.claude_cli.max_parallel",
    "budget.agy_cli.max_calls_hour",
    "budget.agy_cli.max_calls_5h",
    "budget.agy_cli.max_calls_day",
    "budget.agy_cli.max_calls_week",
    "budget.agy_cli.min_gap_s",
    "budget.agy_cli.max_parallel",
    "budget.codex_cli.max_calls_hour",
    "budget.codex_cli.max_calls_5h",
    "budget.codex_cli.max_calls_day",
    "budget.codex_cli.max_calls_week",
    "budget.codex_cli.min_gap_s",
    "budget.codex_cli.max_parallel",
    "budget.grok_cli.max_calls_hour",
    "budget.grok_cli.max_calls_5h",
    "budget.grok_cli.max_calls_day",
    "budget.grok_cli.max_calls_week",
    "budget.grok_cli.min_gap_s",
    "budget.grok_cli.max_parallel",
    "budget.kimi_cli.max_calls_hour",
    "budget.kimi_cli.max_calls_5h",
    "budget.kimi_cli.max_calls_day",
    "budget.kimi_cli.max_calls_week",
    "budget.kimi_cli.min_gap_s",
    "budget.kimi_cli.max_parallel",
    "budget.copilot_cli.max_calls_hour",
    "budget.copilot_cli.max_calls_5h",
    "budget.copilot_cli.max_calls_day",
    "budget.copilot_cli.max_calls_week",
    "budget.copilot_cli.min_gap_s",
    "budget.copilot_cli.max_parallel",
    "budget.ollama.max_calls_hour",
    "budget.ollama.max_calls_5h",
    "budget.ollama.max_calls_day",
    "budget.ollama.max_calls_week",
    "budget.ollama.min_gap_s",
    "budget.ollama.max_parallel",
    "ai.pack.bars.5m",
    "ai.pack.bars.15m",
    "ai.pack.bars.1h",
    "ai.pack.bars.4h",
    "ai.pack.bars.1d",
    "exec.entry.gtd_s",  # P5 E2: EXECUTION EX-34 (seconds)
    "exec.entry.gtx_ttl_s",  # P5 E2, C-12/C-13 (seconds)
    "exec.report_wait_ms",  # P5 E11: existing EX-03 caller report wait (milliseconds)
    "exec.intake.ai_max_per_min",  # P5 E18: integer intents per minute
    "exec.intent.max_revisions",
    "exec.settle_window_ms",
    "exec.indeterminate.recheck_ms",
    "exec.indeterminate.max_wait_s",
    "exec.retry.entry_attempts",
    "exec.retry.reduce_only_attempts",
    "exec.fault.unknown_trip_count",
    "exec.fault.unknown_trip_window_s",
    "exec.gate.read_timeout_ms",
    "exec.gate.write_timeout_ms",
    "exec.recv_window_write_ms",  # P5 C-04/E3 milliseconds, distinct from the read window
    "exec.acceptance_margin_ms",  # P5 E3 acceptance horizon, milliseconds
    "paper.seed",  # P5 E15 deterministic fill-model integer seed
    "exec.journal.db_timeout_ms",  # P5 E5: EXECUTION EX-16 (milliseconds)
    "exec.journal.db_retry_s",  # P5 E5: EXECUTION EX-16 (seconds)
    "exec.ejournal.prealloc_mb",  # P5 E5: EXECUTION EX-15 (megabytes)
    "exec.ejournal.spare_files",  # P5 E5: EXECUTION EX-15 (a count)
    "exec.ejournal.retain_days",  # P5 E5: EXECUTION EX-18 (days)
    "stream.user.keepalive_s",  # P5 E9, L-G (seconds)
    "stream.user.silence_s",  # P5 E9, L-F (seconds)
)
_FLOAT_KEYS: Final = (  # ratios are floats, never money (GL 0.5); BX-CFG-14
    "rate.ip_weight_fraction",
    "rate.order_fraction",
    "data.global_warn_frac",  # MI-Q08 and Phase 3 rule MD-52
    "data.global_stale_frac",
    "data.candle_vol_tol_frac",  # MI-D03
)
_STR_KEYS: Final = (  # fixed literals and bounded identifiers (DP section 6, BX-CFG-16)
    "ui.locale",
    "universe.eligible.require_status",
    "runtime.harness.identity",
    "runtime.harness.root",
    "book.watch_symbols",  # comma separated symbols (Phase 3, task T12)
    # Brain PLAN5.4: literal B7/B8 type declarations.
    "provider.claude_cli.models.forecaster",
    "provider.claude_cli.models.advisor",
    "provider.claude_cli.models.final",
    "provider.agy_cli.models.forecaster",
    "provider.agy_cli.models.advisor",
    "provider.agy_cli.models.final",
    "provider.codex_cli.models.forecaster",
    "provider.codex_cli.models.advisor",
    "provider.codex_cli.models.final",
    "provider.grok_cli.models.forecaster",
    "provider.grok_cli.models.advisor",
    "provider.grok_cli.models.final",
    "provider.kimi_cli.models.forecaster",
    "provider.kimi_cli.models.advisor",
    "provider.kimi_cli.models.final",
    "provider.copilot_cli.models.forecaster",
    "provider.copilot_cli.models.advisor",
    "provider.copilot_cli.models.final",
    "provider.ollama.models.forecaster",
    "provider.ollama.models.advisor",
    "provider.ollama.models.final",
    "exec.entry.remainder_policy",  # P5 E2: EXECUTION EX-32, a fixed literal of two values
)
_LIST_KEYS: Final = (
    "ai.early.symbols",
    "ai.early.horizons_s",  # JSON arrays of strings arrive as tuples (GL 0.5, UD-03, BX-CFG-16)
    "trigger.session_filter.windows_utc",
    "universe.eligible.contract_types",
    "universe.eligible.quote_assets",
    "universe.active_set",
)
_ENUM_KEYS: Final[Mapping[str, type[StrEnum]]] = MappingProxyType(
    {
        "sec.isolation.level": IsolationLevel,
        "sec.gov.confirm_policy": ConfirmPolicy,
        "sec.exchange_key.model": ExchangeKeyModel,  # SECURITY SC-D03, "Key model 2026-10-10"
        "ai.plan_class.claude_cli": PlanClass,
        "ai.plan_class.codex_cli": PlanClass,
        "ai.plan_class.agy_cli": PlanClass,
        "ai_outage.position_policy": PositionPolicy,
        "exchange.env": ExchangeEnv,
        "stream.coinm_host": StreamHost,  # Phase 3 task T11, decision D7
        "stream.markprice_speed_s": MarkPriceSpeed,  # decision D9
        "stream.depth_speed_ms": DepthSpeed,
        "book.snapshot_limit": BookSnapshotLimit,  # task T12
    }
)
# Phase 4 (task R1): the type of each typed-in default of section 5 of the Phase 4 plan (Decimal for
# the hard limits and the fractional method constants, int, bool, a tuple for the two lists, the
# DrawdownAction member, the literal "1h"); typed in there, not read back from ``key.default``.
_PHASE_4_TYPES: Final[Mapping[str, type]] = MappingProxyType(
    {name: type(value) for name, value in PHASE_4_DEFAULTS.items()}
)
# Exactly one Python type per key. The check is ``type(x) is T``: a bool is not an int here.
EXPECTED_TYPES: Final[Mapping[str, type]] = MappingProxyType(
    {
        **dict.fromkeys(_BOOL_KEYS, bool),
        **dict.fromkeys(_INT_KEYS, int),
        **dict.fromkeys(_FLOAT_KEYS, float),
        **dict.fromkeys(_STR_KEYS, str),
        **dict.fromkeys(_LIST_KEYS, tuple),
        "exec.retry.backoff_ms": tuple,  # E11 integer array, not a _LIST_KEYS string array
        **_ENUM_KEYS,
        **_PHASE_4_TYPES,
        **{name: type(value) for name, value in MAP_DEFAULTS.items()},  # task MV2
        **{name: type(value) for name, value in AGGREGATE_DEFAULTS.items()},  # task MV14
        **{name: type(value) for name, value in KR1_DEFAULTS.items()},  # task KR1
        **{name: type(value) for name, value in PHASE_5_PROTECTION_DEFAULTS.items()},  # P5 E12
        **{name: type(value) for name, value in PHASE_5_TOOL_DEFAULTS.items()},  # P5 E14
        **{name: type(value) for name, value in RECON_DEFAULTS.items()},  # P5 E13
        "paper.latency.source": str,  # P5 E15: literal MEASURED_REST_RTT
        "paper.impact.coefficient": Decimal,  # P5 E15: pure book walk, fixed zero
        "paper.queue.ahead_factor": Decimal,  # P5 E15: fixed unit queue factor
        "paper.fault.rate": Decimal,  # P5 E15: bounded event/reply fault probability
        "ensemble.mode": EnsembleMode,
        "ensemble.local.weight_cap": Decimal,
        "ensemble.candidate.min_edge": Decimal,
        "debate.rounds": int,
        "debate.max_per_day": int,
        "debate.dedupe_s": int,
        "debate.drift_sigma": Decimal,
        "episode.timeout_s.advisor": int,
        "episode.timeout_s.final": int,
        "routing.mode": RoutingMode,
        "ensemble.pool.w_clim_initial": Decimal,
        "ensemble.weights.min_n_eff": int,
        "ensemble.weights.shrink_n0": int,
        "ensemble.weights.half_life_days": int,
        "ensemble.weights.step_cap": Decimal,
    }
)


def has_the_documented_type(name: str, value: object) -> bool:
    """True when ``value`` is the Python type the documents give the key ``name``.

    ``sec.gov.max_loosen_step_fraction`` is the one union: the string "OFF" or a finite float
    greater than zero. Every other key has exactly one type in ``EXPECTED_TYPES``.
    """
    if name == OFF_OR_POSITIVE_NUMBER_KEY:
        if isinstance(value, str):
            return type(value) is str and value == OFF
        return type(value) is float and math.isfinite(value) and value > 0
    return type(value) is EXPECTED_TYPES[name]


json_scalars = st.one_of(
    st.none(),
    st.booleans(),
    st.integers(min_value=-(2**70), max_value=2**70),
    st.floats(allow_nan=False, allow_infinity=False),
    st.text(max_size=80),
)
json_values = st.recursive(
    json_scalars,
    lambda children: st.one_of(
        st.lists(children, max_size=4),
        st.dictionaries(st.text(max_size=8), children, max_size=3),
    ),
    max_leaves=10,
)


def outcome(action: Callable[[], object]) -> tuple[object, ConfigError | None]:
    """Run ``action``; return ``(result, None)`` or ``(None, the ConfigError)``.

    Any other exception propagates and fails the test: that is the property under test.
    """
    try:
        return action(), None
    except ConfigError as error:
        return None, error


@given(st.text(max_size=400))
def test_parse_bootstrap_returns_or_raises_config_error_on_any_text(text: str) -> None:
    result, error = outcome(lambda: parse_bootstrap(text))
    assert (result is None) == (error is not None)
    if error is not None:
        assert error.issues


@given(st.binary(max_size=300))
def test_any_bytes_decoded_as_text_never_crash_the_parser(data: bytes) -> None:
    result, error = outcome(lambda: parse_bootstrap(data.decode("utf-8", errors="replace")))
    assert (result is None) == (error is not None)


@given(st.sampled_from(KEYS), st.text(max_size=200))
def test_parse_value_returns_or_raises_config_error_on_any_json_text(
    key: AnyKey, text: str
) -> None:
    _, error = outcome(lambda: REGISTRY.parse_value(key, text))
    assert error is None or error.issues


# No @settings here: an explicit max_examples would override the profile (dev 100, ci and gate 500,
# thorough 10000; tests/conftest.py), so "thorough" would not be thorough for this property.
@example(key=k.SEC_GOV_MAX_LOOSEN_STEP_FRACTION, value=1)  # F1: a number for the "OFF"-default key
@example(key=k.SEC_GOV_MAX_LOOSEN_STEP_FRACTION, value="OFF")
@given(st.sampled_from(KEYS), json_values)
def test_a_value_is_accepted_only_if_it_has_the_documented_type_of_the_key(
    key: AnyKey, value: object
) -> None:
    accepted, error = outcome(lambda: REGISTRY.parse_value(key, json.dumps(value)))
    if error is None:
        assert has_the_documented_type(key.name, accepted), key.name


def test_the_type_table_names_exactly_the_registered_keys() -> None:
    """A key without a typing decision, or a stale row, fails here instead of passing unchecked."""
    typed = {*EXPECTED_TYPES, OFF_OR_POSITIVE_NUMBER_KEY}
    assert len(typed) == len(EXPECTED_TYPES) + 1  # the union key is not also in the table
    assert typed == {key.name for key in KEYS}


@pytest.mark.parametrize(
    "key", [key for key in KEYS if key.default.kind is DefaultKind.VALUE], ids=lambda key: key.name
)
def test_the_default_of_every_key_has_the_documented_type(key: AnyKey) -> None:
    """Covers the keys that random JSON seldom gets accepted by (a bool key, an enum key)."""
    assert has_the_documented_type(key.name, key.default.value), key.name


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("sec.keycheck.interval_min", True),  # a bool is not an int
        ("sec.keycheck.interval_min", 1.0),
        ("sec.keycheck.interval_min", "1"),
        ("notify.toast.enabled", 1),  # 1 is not True
        ("ui.locale", b"en"),
        ("universe.active_set", ["BTCUSDT"]),  # a list, not the tuple the code receives
        ("sec.isolation.level", "L1"),  # the plain string, not the enum member
        ("sec.isolation.level", PlanClass.HIGH),  # another enum
        (OFF_OR_POSITIVE_NUMBER_KEY, "off"),
        (OFF_OR_POSITIVE_NUMBER_KEY, ""),
        (OFF_OR_POSITIVE_NUMBER_KEY, 0.0),
        (OFF_OR_POSITIVE_NUMBER_KEY, -0.5),
        (OFF_OR_POSITIVE_NUMBER_KEY, math.inf),
        (OFF_OR_POSITIVE_NUMBER_KEY, math.nan),
        (OFF_OR_POSITIVE_NUMBER_KEY, True),
        (OFF_OR_POSITIVE_NUMBER_KEY, 1),  # the key delivers a float, never an int
        (OFF_OR_POSITIVE_NUMBER_KEY, None),
    ],
)
def test_the_type_oracle_refuses_a_wrong_type(name: str, value: object) -> None:
    """The oracle must be able to fail: it is the only judge of the property test above."""
    assert not has_the_documented_type(name, value)


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("sec.keycheck.interval_min", 1),
        ("notify.toast.enabled", True),
        ("ui.locale", "en"),
        ("universe.active_set", ("BTCUSDT",)),
        ("sec.isolation.level", IsolationLevel.L1),
        (OFF_OR_POSITIVE_NUMBER_KEY, "OFF"),
        (OFF_OR_POSITIVE_NUMBER_KEY, 0.5),
        (OFF_OR_POSITIVE_NUMBER_KEY, 1.0),
    ],
)
def test_the_type_oracle_accepts_the_documented_type(name: str, value: object) -> None:
    assert has_the_documented_type(name, value)


@pytest.mark.parametrize(
    ("text", "expected"),
    [('"OFF"', "OFF"), ("1", 1.0), ("1.0", 1.0), ("0.5", 0.5), ("0.0001", 0.0001)],
)
def test_the_loosen_step_fraction_takes_off_or_a_positive_number(
    text: str, expected: object
) -> None:
    """SC-D04 rule 7 and RD-Q-06/RD-Q-10: OFF (no cap) or a positive fraction."""
    accepted = REGISTRY.parse_value(k.SEC_GOV_MAX_LOOSEN_STEP_FRACTION, text)
    assert accepted == expected
    assert has_the_documented_type(OFF_OR_POSITIVE_NUMBER_KEY, accepted)


@pytest.mark.parametrize(
    "text",
    ['"off"', '"Off"', '""', '"1"', "0", "0.0", "-1", "-0.5", "true", "false", "null", "[]", "{}"],
)
def test_the_loosen_step_fraction_refuses_everything_else(text: str) -> None:
    with pytest.raises(ConfigError):
        REGISTRY.parse_value(k.SEC_GOV_MAX_LOOSEN_STEP_FRACTION, text)


@given(json_values)
def test_a_bool_key_accepts_only_the_json_booleans(value: object) -> None:
    accepted, error = outcome(
        lambda: REGISTRY.parse_value(k.PRIVACY_EXTERNAL_ABSOLUTE_VALUES, json.dumps(value))
    )
    assert (error is None) == isinstance(value, bool)
    if error is None:
        assert accepted is value


@given(json_values)
def test_an_int_key_accepts_only_json_integers_in_range(value: object) -> None:
    accepted, error = outcome(
        lambda: REGISTRY.parse_value(k.SEC_KEYCHECK_INTERVAL_MIN, json.dumps(value))
    )
    is_valid_int = (
        isinstance(value, int) and not isinstance(value, bool) and 1 <= value <= MAX_SAFE_INT
    )
    assert (error is None) == is_valid_int
    if error is None:
        assert accepted == value


@given(st.integers(min_value=-5, max_value=70_000))
def test_the_port_is_accepted_exactly_inside_the_user_range(port: int) -> None:
    _, error = outcome(lambda: parse_bootstrap(bootstrap_text(port=str(port))))
    # RFC 6335 user ports; 49152-65535 is the IANA dynamic range, 0 means "any port".
    assert (error is None) == (1024 <= port <= 49_151)


@given(st.permutations([1, 2, 3, 4, 5]))
def test_the_highest_version_wins_in_every_input_order(order: list[int]) -> None:
    rows = [row(k.SEC_KEYCHECK_INTERVAL_MIN, str(10 * v), version=v) for v in order]
    assert build_settings(valid_bootstrap(), rows).get(k.SEC_KEYCHECK_INTERVAL_MIN) == 50


@given(st.text(min_size=1, max_size=60))
def test_a_name_that_is_not_registered_is_never_accepted(name: str) -> None:
    registered = {key.name for key in KEYS}
    if name in registered or name.startswith("sec.target."):
        return
    with pytest.raises(ConfigError) as caught:
        build_settings(valid_bootstrap(), [raw_row(name, "1")])
    assert caught.value.kinds <= {
        IssueKind.UNKNOWN_KEY,
        IssueKind.FORBIDDEN_KEY,
        IssueKind.RESERVED_KEY,
    }


# --- the Decimal mechanism (code rule: money is never a float) ---------------------------------
MONEY = decimal_key("bench.test_amount", default=Decimal(3000), ge=Decimal(0), source="test")
MONEY_REGISTRY = Registry([MONEY])


@pytest.mark.parametrize("text", ['"1.50"', '"0"', '"3000"', '"0.10"', '"123456789.123456789"'])
def test_a_decimal_key_takes_a_plain_decimal_string(text: str) -> None:
    assert MONEY_REGISTRY.parse_value(MONEY, text) == Decimal(text.strip('"'))


def test_a_decimal_keeps_its_exact_digits() -> None:
    value = MONEY_REGISTRY.parse_value(MONEY, '"0.10"')
    assert isinstance(value, Decimal)
    assert str(value) == "0.10"  # not 0.1 and never a binary float


@pytest.mark.parametrize(
    "text",
    [
        "1.5",
        "1",
        "0.1",
        '"1e3"',
        '" 1"',
        '"1 "',
        '"+1"',
        '"-1"',
        '"NaN"',
        '"Infinity"',
        '""',
        "null",
        "true",
        '"1,5"',
    ],
)
def test_a_decimal_key_refuses_numbers_exponents_signs_and_blanks(text: str) -> None:
    with pytest.raises(ConfigError):
        MONEY_REGISTRY.parse_value(MONEY, text)


@given(st.decimals(allow_nan=False, allow_infinity=False, min_value=0, places=6, max_value=10**9))
def test_every_non_negative_decimal_string_round_trips_exactly(value: Decimal) -> None:
    text = json.dumps(format(value, "f"))
    assert MONEY_REGISTRY.parse_value(MONEY, text) == value
