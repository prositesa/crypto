"""The hard limits become the user's (Phase 4 plan, task R1): tests K1 to K12 (K8 from R11-C6),
and the keys of the aggregate layer across venues (multi-venue plan task MV14, slice MV14a).

``risk.limits.*`` is class H with AI reach NEVER and no tool (master prompt M§10, M§25, M§38;
RULES-PRECEDENCE void row 1 and resolved item 2), its rows are accepted from a HUMAN actor only
(plan decision D-23), every Phase 4 key carries the label of the proposed defaults, the technical
ranges hold at their edges, the ten consistency rules each fire alone and the defaults satisfy all
of them.

The expected values are typed in here from section 5 of the plan and its amendment 1, NOT read back
from ``keys.py``: a changed default, a lost label or a key that slipped in without a decision fails.
``test_defaults.py`` (coverage of every default) and ``test_properties.py`` (the Python type of
every key) take their Phase 4 rows from the table below, and the aggregate keys' rows from
``AGGREGATE_DEFAULTS`` (typed in from task MV14 of .cache/mv-design/PLAN.md; its escalation and
contagion keys are removed by Phase 4 plan amendment 7 and stay unregistered).
"""

import ast
import json
import tomllib
from collections.abc import Mapping, Sequence
from decimal import Decimal
from fractions import Fraction
from types import MappingProxyType
from typing import Final

import pytest
from pydantic import ValidationError

from tests.conftest import PROJECT_ROOT
from tests.unit.config.support import GOVERNOR, SYSTEM, row, valid_bootstrap
from trader.config import (
    ConfigError,
    ConfigRow,
    IssueKind,
    Settings,
    build_settings,
    default_registry,
)
from trader.config import keys as k
from trader.config.consistency import LIMIT_ORDERINGS, check_consistency
from trader.config.deferred import DEFERRED_KEYS
from trader.config.registry import FORBIDDEN_NAME_RE, NAMESPACE_RULES, AnyKey, Key
from trader.config.vocab import AiReach, KeyClass
from trader_domain.risk_aggregate import AggregatePolicy
from trader_domain.risk_limits import (
    AGGREGATE_KEYS,
    HARD_LIMIT_ORDERINGS,
    DrawdownAction,
    LimitSetStatus,
    LockScope,
    RiskLimitSet,
)
from trader_domain.venues import VenueId

D = Decimal
REGISTRY: Final = default_registry()
LABEL: Final = (
    "proposed default, not financial advice, to be calibrated; SIMULATION and PAPER only "
    "(RULES-PRECEDENCE resolved 2)"
)
EXPORT: Final = PROJECT_ROOT / "config" / "settings" / "defaults.export.toml"
FAMILIES: Final = (
    "crypto_perpetual",
    "quarterly_delivery",
    "tradifi_perpetual",
    "coin_m_perpetual",
    "coin_m_delivery",
)
ALL_FAMILY_NAMES: Final = (
    "CRYPTO_PERPETUAL",
    "QUARTERLY_DELIVERY",
    "TRADIFI_PERPETUAL",
    "COIN_M_PERPETUAL",
    "COIN_M_DELIVERY",
)


def family(name: str, limit: str) -> str:
    return f"risk.limits.family.{name}.{limit}"


# --- section 5 of the plan and amendment 1, typed in ---------------------------------------------
_FAMILY_RISK: Final = ("0.015", "0.005", "0.0075", "0.0075", "0.005")
_FAMILY_LEVERAGE: Final = (5, 5, 3, 3, 3)
_FAMILY_SPREAD: Final = (
    "15",
    "25",
    "30",
    "20",
    "20",
)  # amendment 1: crypto, quarterly, TradFi, COIN-M

RISK_LIMIT_DEFAULTS: Final[Mapping[str, object]] = MappingProxyType(
    {
        # per trade
        "risk.limits.max_risk_per_trade_fraction": D("0.005"),
        "risk.limits.initial_risk_fraction": D("0.0025"),
        "risk.limits.probe_risk_fraction": D("0.001"),
        "risk.limits.kelly_fraction": D("0.25"),
        "risk.limits.vol_multiplier_floor": D("0.25"),
        # exposure
        "risk.limits.max_position_notional_fraction": D("0.25"),
        "risk.limits.max_underlying_notional_fraction": D("0.25"),
        "risk.limits.max_gross_exposure_fraction": D("1.5"),
        "risk.limits.max_net_exposure_fraction": D("1.0"),
        "risk.limits.max_coin_collateral_fraction": D("1.0"),
        "risk.limits.max_open_risk_fraction": D("0.015"),
        "risk.limits.max_cluster_risk_fraction": D("0.010"),
        "risk.limits.max_sector_risk_fraction": D("0.0075"),
        "risk.limits.allowed_families": ALL_FAMILY_NAMES,  # amendment 1: every pair, all families
        "risk.limits.max_open_positions": 6,
        "risk.limits.max_portfolio_cvar_fraction": D("0.04"),
        "risk.limits.max_stress_loss_fraction": D("0.12"),
        "risk.limits.max_position_stress_fraction": D("0.03"),
        "risk.limits.max_margin_fraction": D("0.60"),
        # the family caps
        **{
            family(f, "max_risk_fraction"): D(v)
            for f, v in zip(FAMILIES, _FAMILY_RISK, strict=True)
        },
        **{family(f, "max_leverage"): v for f, v in zip(FAMILIES, _FAMILY_LEVERAGE, strict=True)},
        **{
            family(f, "max_spread_bps"): D(v) for f, v in zip(FAMILIES, _FAMILY_SPREAD, strict=True)
        },
        # leverage and liquidation
        "risk.limits.max_leverage": 5,
        "risk.limits.min_liq_buffer_ratio": D("3.0"),
        "risk.limits.min_liq_sigma_multiple": D("4.0"),
        "risk.limits.min_liq_distance_fraction": D("0.08"),
        "risk.limits.allowed_margin_types": ("ISOLATED",),
        # loss limits and the kill switch
        "risk.limits.daily_loss_fraction": D("0.02"),
        "risk.limits.max_drawdown_fraction": D("0.10"),
        "risk.limits.drawdown_breach_action": DrawdownAction.FLATTEN,  # the user's default
        "risk.limits.loss_velocity_fraction": D("0.015"),
        "risk.limits.loss_velocity_window_s": 3600,
        "risk.limits.max_consecutive_losses": 10,
        "risk.limits.data_outage_trip_s": 1800,
        "risk.limits.data_outage_trip_episodes": 6,
        "risk.limits.ai_invalid_trip_count": 5,
        "risk.limits.ai_malformed_trip_count": 3,
        "risk.limits.engine_fault_trip_count": 20,
        # families and time
        "risk.limits.min_time_to_delivery_s": 172_800,
        "risk.limits.tradfi_closed_session_entries": False,
        "risk.limits.tradfi_pre_close_cutoff_s": 1800,  # the user's default: 30 minutes
        "risk.limits.controlled_live_capital_fraction": D("0.10"),
        # liquidity (amendment 1)
        "risk.limits.min_quote_volume_24h": D("5000000"),
        "risk.limits.max_notional_share_of_volume_24h": D("0.001"),
        "risk.limits.max_notional_share_of_depth": D("0.10"),
        "risk.limits.new_listing_cooldown_hours": 72,
    }
)
RISK_INV_DEFAULTS: Final[Mapping[str, object]] = MappingProxyType(
    {
        "risk.inv.stats_timeframe": "1h",
        "risk.inv.vol_half_life_bars": 24,
        "risk.inv.vol_reference_days": 30,
        "risk.inv.min_1h_bars": 720,
        "risk.inv.max_zero_range_share": D("0.20"),
        "risk.inv.sigma_floor.crypto": D("0.005"),
        "risk.inv.sigma_floor.tradfi": D("0.003"),
        "risk.inv.corr_1h_bars": 720,
        "risk.inv.corr_1h_min_bars": 500,
        "risk.inv.corr_1d_bars": 180,
        "risk.inv.corr_1d_min_bars": 120,
        "risk.inv.cluster_rho": D("0.60"),
        "risk.inv.cvar_alpha": D("0.975"),
        "risk.inv.cvar_max_days": 499,
        "risk.inv.cvar_min_days": 250,
        "risk.inv.lambda_d": D("0.94"),
        "risk.inv.cvar_tail_multiplier": D("1.4"),
        "risk.inv.stress_floor.crypto": D("0.30"),
        "risk.inv.stress_floor.equity": D("0.12"),
        "risk.inv.stress_floor.commodity": D("0.10"),
        "risk.inv.stress_floor.fx": D("0.10"),
        "risk.inv.stress_floor.premarket": D("0.30"),
        "risk.inv.slippage_k": D("2.0"),
        "risk.inv.funding_intervals": 3,
        "risk.inv.stop_min_atr_multiple": D("1.5"),
        "risk.inv.stop_min_cost_multiple": D("4"),
        "risk.inv.kelly_n_min": 50,
        "risk.inv.kelly_confidence": D("0.90"),
        "risk.inv.kelly_step_up_fraction": D("0.25"),
        "risk.inv.kelly_step_up_period_s": 604_800,
        "risk.inv.kelly_recent_trades": 100,
        "risk.inv.martingale_window_s": 86_400,
        "risk.inv.verdict_max_age_ms": 3000,
        "risk.inv.brake.drawdown_start": D("0.03"),
        "risk.inv.brake.drawdown_floor": D("0.25"),
        "risk.inv.brake.day_multiplier": D("0.5"),
        "risk.inv.brake.day_trigger_share": D("0.5"),
        "risk.inv.brake.streak_losses": 5,
        "risk.inv.brake.streak_multiplier": D("0.5"),
        "risk.inv.brake.resume_multiplier": D("0.5"),
        "risk.inv.brake.resume_trades": 5,
        "risk.inv.brake.session_multiplier": D("0.5"),
        "risk.inv.brake.session_window_s": 3600,
        "risk.inv.trip.ai_window_s": 3600,
        "risk.inv.trip.engine_window_s": 600,
    }
)
OTHER_DEFAULTS: Final[Mapping[str, object]] = MappingProxyType(
    {
        "paper.starting_equity_usd": D("10000"),  # the user's default: 10,000 USD
        "paper.fee.taker_rate": D("0.0005"),
        "paper.fee.maker_rate": D("0.0002"),
        "data.max_age_ms.depth_snapshot": 5000,
        "data.max_age_ms.instrument_spec": 3_600_000,
        "recon.account_max_age_ms": 10_000,
        "exec.risk.max_verdict_age_ms": 30_000,  # user APPROVAL-VALIDITY-30S-20261122 (was 15000)
        "exec.intent.ttl_s": 60,  # moved unchanged from the deferred table
        "risk.guard.facts_max_age_ms": 10_000,  # user GUARD-AGE-10S-20261121 (was 3000)
        "risk.guard.fence_margin": D("0.02"),
        "risk.guard.authority_margin_ms": 2000,
    }
)
PHASE_4_DEFAULTS: Final[Mapping[str, object]] = MappingProxyType(
    {**RISK_LIMIT_DEFAULTS, **RISK_INV_DEFAULTS, **OTHER_DEFAULTS}
)
LIMIT_NAMES: Final = sorted(RISK_LIMIT_DEFAULTS)
PHASE_4_NAMES: Final = sorted(PHASE_4_DEFAULTS)
MOVED_FROM_THE_DEFERRED_TABLE: Final = ("exec.intent.ttl_s", "exec.risk.max_verdict_age_ms")


def refused(rows: Sequence[ConfigRow]) -> ConfigError:
    with pytest.raises(ConfigError) as caught:
        build_settings(valid_bootstrap(), rows, registry=REGISTRY)
    return caught.value


def accepted(rows: Sequence[ConfigRow]) -> Settings:
    return build_settings(valid_bootstrap(), rows, registry=REGISTRY)


@pytest.fixture(scope="module")
def defaults() -> Settings:
    return accepted([])


def json_of(key: AnyKey, value: object) -> str:
    """The JSON text a row holds for ``value`` (the registry's own strict serialisation)."""
    return REGISTRY.adapter(key).dump_json(value).decode("utf-8")


# --- the table and the registry -------------------------------------------------------------------
def test_the_table_names_exactly_the_phase_4_keys_once_each() -> None:
    assert len(RISK_LIMIT_DEFAULTS) == 58
    assert len(RISK_INV_DEFAULTS) == 45
    assert len(PHASE_4_DEFAULTS) == 114
    names = [key.name for key in k.PHASE_4_KEYS]
    assert len(names) == len(set(names))
    assert set(names) == set(PHASE_4_DEFAULTS)
    registered = [key.name for key in k.REGISTERED_KEYS]
    for name in PHASE_4_DEFAULTS:
        assert registered.count(name) == 1, name
    earlier = (
        k.STEP_1B_KEYS,
        k.PHASE_2_KEYS,
        k.PHASE_3_KEYS,
        k.PHASE_3_HUB_KEYS,
        k.PHASE_3_HISTORY_KEYS,
    )
    for group in earlier:
        assert not set(PHASE_4_DEFAULTS) & {key.name for key in group}
    assert {key.name for key in k.RISK_LIMIT_KEYS} == set(RISK_LIMIT_DEFAULTS)
    assert {key.name for key in k.RISK_INV_KEYS} == set(RISK_INV_DEFAULTS)


@pytest.mark.parametrize("name", PHASE_4_NAMES)
def test_every_phase_4_default_equals_section_5_of_the_plan(defaults: Settings, name: str) -> None:
    expected = PHASE_4_DEFAULTS[name]
    actual = defaults.values[name]
    assert actual == expected
    assert type(actual) is type(expected)
    assert defaults.versions[name] == 0
    if isinstance(expected, Decimal):
        assert str(actual) == str(expected)  # the exact spelling of the plan (0.010, 0.60)


def test_the_defaults_allow_every_family_and_only_isolated_margin(defaults: Settings) -> None:
    """Amendment 1 (the bot trades every pair); readme-answers 'Phase 4 plan and its defaults'."""
    families = defaults.values["risk.limits.allowed_families"]
    assert isinstance(families, tuple)
    assert {member.value for member in families} == set(ALL_FAMILY_NAMES)
    assert "UNKNOWN" not in families
    assert defaults.values["risk.limits.allowed_margin_types"] == ("ISOLATED",)


# --- K1, K11: the row --------------------------------------------------------------------------
def test_k1_the_risk_limits_row_is_class_h_never_and_has_no_tool() -> None:
    rule = REGISTRY.rule_for("risk.limits.max_leverage")
    assert rule is not None
    assert rule.prefix == "risk.limits."
    assert rule.owner == "RISK_PORTFOLIO"
    assert rule.cls is KeyClass.H
    assert rule.ai_reach is AiReach.NEVER
    assert rule.write_tool is None
    assert rule.write_roles == frozenset()
    assert rule.read_tools == frozenset()
    assert "RULES-PRECEDENCE resolved 2" in rule.note
    for name in LIMIT_NAMES:
        assert REGISTRY.rule_for(name) is rule, name
        assert REGISTRY.resolve(name).cls is KeyClass.H, name


def test_k11_no_namespace_rule_names_the_void_limit_tools() -> None:
    void = {"set_risk_limits", "get_risk_limits"}
    for rule in NAMESPACE_RULES:
        assert rule.write_tool not in void, rule.prefix
        assert not rule.read_tools & void, rule.prefix
    rows = [rule for rule in NAMESPACE_RULES if rule.prefix == "risk.limits."]
    assert len(rows) == 1


# --- K2: no AI path reads or writes a hard limit --------------------------------------------------
@pytest.mark.parametrize("name", LIMIT_NAMES)
def test_k2_no_ai_tool_or_role_reads_or_writes_a_hard_limit(name: str) -> None:
    for tool in ("set_risk_limits", "get_risk_limits", ""):
        with pytest.raises(ConfigError) as read:
            REGISTRY.check_ai_read(name, tool=tool)
        assert read.value.kinds == {IssueKind.CLASS_VIOLATION}
        assert read.value.reason_codes == ("SYS.CLASS_VIOLATION",)
        for role in ("RISK_GOVERNOR", "FINAL_DECISION", ""):
            with pytest.raises(ConfigError) as write:
                REGISTRY.check_ai_write(name, tool=tool, role=role)
            assert write.value.kinds == {IssueKind.CLASS_VIOLATION}
            assert write.value.reason_codes == ("SYS.CLASS_VIOLATION",)


# --- K3: HUMAN rows only ------------------------------------------------------------------------
@pytest.mark.parametrize("name", LIMIT_NAMES)
def test_k3_ai_and_system_rows_of_a_hard_limit_are_refused_and_a_human_row_is_accepted(
    name: str,
) -> None:
    key = REGISTRY.resolve(name)
    text = json_of(key, key.default.value)
    for actor in (SYSTEM, GOVERNOR):
        error = refused([row(key, text, actor=actor)])
        assert error.kinds == {IssueKind.CLASS_VIOLATION}, actor.kind
        assert error.reason_codes == ("SYS.CLASS_VIOLATION",)
    settings = accepted([row(key, text)])  # HUMAN is the row default
    assert settings.version_of(key) == 1


def test_k3_a_system_row_stays_accepted_for_the_other_class_h_keys_of_phase_4() -> None:
    """The HUMAN-only rule is the hard limits' alone (D-23); class H elsewhere keeps SYSTEM rows."""
    key = k.PAPER_STARTING_EQUITY_USD
    settings = accepted([row(key, '"25000"', actor=SYSTEM)])
    assert settings.values[key.name] == D("25000")


def test_k3_a_human_row_changes_a_hard_limit() -> None:
    key = k.RISK_MAX_RISK_PER_TRADE_FRACTION
    settings = accepted([row(key, '"0.004"')])
    assert settings.values[key.name] == D("0.004")
    assert settings.version_of(key) == 1


@pytest.mark.parametrize("key", k.RISK_GUARD_KEYS, ids=lambda key: key.name)
def test_guard_fence_policy_is_human_owned_with_no_ai_access(key: AnyKey) -> None:
    rule = REGISTRY.rule_for(key.name)
    assert rule is not None
    assert (key.cls, rule.ai_reach, rule.human_rows_only) == (KeyClass.H, AiReach.NEVER, True)
    assert rule.read_tools == frozenset()
    assert rule.write_tool is None
    text = json_of(key, key.default.value)
    for actor in (SYSTEM, GOVERNOR):
        assert refused([row(key, text, actor=actor)]).kinds == {IssueKind.CLASS_VIOLATION}
    assert accepted([row(key, text)]).version_of(key) == 1
    with pytest.raises(ConfigError):
        REGISTRY.check_ai_read(key.name, tool="get_risk_limits")
    with pytest.raises(ConfigError):
        REGISTRY.check_ai_write(key.name, tool="set_risk_limits", role="RISK_GOVERNOR")


@pytest.mark.parametrize("name", sorted(RISK_INV_DEFAULTS))
def test_a_method_constant_takes_no_row_from_anyone(name: str) -> None:
    key = REGISTRY.resolve(name)
    assert key.cls is KeyClass.C
    error = refused([row(key, json_of(key, key.default.value))])
    assert error.kinds == {IssueKind.CONSTANT_ROW}


# --- K4: the label and the class ------------------------------------------------------------------
def test_k4_the_label_is_the_one_of_the_plan() -> None:
    assert k.PROPOSED_LIMIT_LABEL == LABEL
    assert "PROPOSED" not in LABEL  # test_documented_names refuses an upper-case PROPOSED


@pytest.mark.parametrize("name", PHASE_4_NAMES)
def test_k4_every_phase_4_key_carries_the_label_and_the_class_of_its_namespace(name: str) -> None:
    key = REGISTRY.resolve(name)
    rule = REGISTRY.rule_for(name)
    assert rule is not None
    assert key.source.startswith(f"{LABEL}. "), name
    assert len(key.source) > len(LABEL) + 2  # a reason follows the label
    if name.startswith("risk.limits."):
        assert (key.cls, rule.ai_reach) == (KeyClass.H, AiReach.NEVER)
    elif name.startswith("risk.inv."):
        assert (key.cls, rule.ai_reach) == (KeyClass.C, AiReach.READ)
    else:
        assert (key.cls, rule.ai_reach) == (KeyClass.H, AiReach.NEVER)


# --- K5: the technical ranges at their edges ----------------------------------------------------
_SHARE: Final = (
    ['"1"', '"1.0"', '"0.000001"', '"0.5"'],
    ['"0"', '"0.0"', '"1.0000001"', '"-0.1"', "0.5", "1", '"NaN"', '"Infinity"', "NaN",
     "Infinity", '"1e-3"', '".5"', "true", "null", '""'],
)  # fmt: skip
_EXPOSURE: Final = (
    ['"125"', '"0.01"', '"1.5"'],
    ['"0"', '"125.0001"', '"-1"', "1.5", '"NaN"', "Infinity"],
)
_COIN_COLLATERAL: Final = (
    ['"0.0000001"', '"1.0"', '"10"'],
    ['"0"', '"-0.1"', '"10.0000001"', '"NaN"', '"Infinity"', "1", "true"],
)
_FENCE_MARGIN: Final = (
    ['"0"', '"0.02"', '"0.999999999"'],
    ['"-0.0000001"', '"1"', '"1.01"', '"NaN"', "0.02", "true"],
)
_KELLY: Final = (['"0.5"', '"0.0001"'], ['"0.5001"', '"0"', '"1"', "0.25", '"NaN"'])
_BUFFER: Final = (['"1.0001"', '"10"'], ['"1"', '"1.0"', '"0.5"', "3", '"NaN"'])
_POSITIVE_DECIMAL: Final = (
    ['"0.0001"', '"4"', '"1000000000"'],
    ['"0"', '"-1"', "4", '"1e9"', '"NaN"', "Infinity"],
)
_FEE: Final = (['"0"', '"0.0005"', '"1"'], ['"-0.0001"', '"1.0001"', "0.0005", '"NaN"'])
_LEVERAGE: Final = (["1", "125"], ["0", "126", "-1", "true", "1.0", '"5"', "5.5", "NaN"])
_POSITIVE_INT: Final = (
    ["1", str(k.MAX_SAFE_INT)],
    ["0", "-1", "true", "false", "1.0", '"1"', "1e3", str(k.MAX_SAFE_INT + 1), "NaN"],
)
_FAMILY_LIST: Final = (
    ['["CRYPTO_PERPETUAL"]', json.dumps(list(ALL_FAMILY_NAMES)), '["COIN_M_DELIVERY"]'],
    ["[]", '["UNKNOWN"]', '["CRYPTO_PERPETUAL", "CRYPTO_PERPETUAL"]', '["crypto_perpetual"]',
     '"CRYPTO_PERPETUAL"', "null", '["SPOT"]', "[1]"],
)  # fmt: skip
_MARGIN_LIST: Final = (
    ['["ISOLATED"]', '["ISOLATED", "CROSSED"]', '["CROSSED"]'],
    ["[]", '["UNKNOWN"]', '["ISOLATED", "ISOLATED"]', '["isolated"]', '"ISOLATED"'],
)
_DRAWDOWN: Final = (['"FLATTEN"', '"BLOCK_ONLY"'], ['"flatten"', '"CLOSE"', '""', "1", "true"])
_BOOL: Final = (["true", "false"], ["1", "0", '"false"', "null"])
_TIMEFRAME: Final = (['"1h"'], ['"4h"', '"1H"', '"60m"', "1"])

# The range class of every Phase 4 key, typed in from the plan (task R1: "technical ranges only").
_SHARE_NAMES: Final = (
    "risk.limits.max_risk_per_trade_fraction", "risk.limits.initial_risk_fraction",
    "risk.limits.probe_risk_fraction", "risk.limits.vol_multiplier_floor",
    "risk.limits.max_open_risk_fraction", "risk.limits.max_cluster_risk_fraction",
    "risk.limits.max_sector_risk_fraction", "risk.limits.max_portfolio_cvar_fraction",
    "risk.limits.max_stress_loss_fraction", "risk.limits.max_position_stress_fraction",
    "risk.limits.max_margin_fraction", "risk.limits.min_liq_distance_fraction",
    "risk.limits.daily_loss_fraction", "risk.limits.max_drawdown_fraction",
    "risk.limits.loss_velocity_fraction", "risk.limits.controlled_live_capital_fraction",
    "risk.limits.max_notional_share_of_volume_24h", "risk.limits.max_notional_share_of_depth",
    *(family(f, "max_risk_fraction") for f in FAMILIES),
    "risk.inv.max_zero_range_share", "risk.inv.sigma_floor.crypto", "risk.inv.sigma_floor.tradfi",
    "risk.inv.cluster_rho", "risk.inv.cvar_alpha", "risk.inv.lambda_d",
    "risk.inv.stress_floor.crypto", "risk.inv.stress_floor.equity",
    "risk.inv.stress_floor.commodity", "risk.inv.stress_floor.fx",
    "risk.inv.stress_floor.premarket", "risk.inv.kelly_confidence",
    "risk.inv.kelly_step_up_fraction", "risk.inv.brake.drawdown_start",
    "risk.inv.brake.drawdown_floor", "risk.inv.brake.day_multiplier",
    "risk.inv.brake.day_trigger_share", "risk.inv.brake.streak_multiplier",
    "risk.inv.brake.resume_multiplier", "risk.inv.brake.session_multiplier",
)  # fmt: skip
_EXPOSURE_NAMES: Final = (
    "risk.limits.max_position_notional_fraction",
    "risk.limits.max_underlying_notional_fraction",
    "risk.limits.max_gross_exposure_fraction",
    "risk.limits.max_net_exposure_fraction",
)
_POSITIVE_DECIMAL_NAMES: Final = (
    "risk.limits.min_liq_sigma_multiple",
    "risk.limits.min_quote_volume_24h",
    *(family(f, "max_spread_bps") for f in FAMILIES),
    "risk.inv.cvar_tail_multiplier",
    "risk.inv.slippage_k",
    "risk.inv.stop_min_atr_multiple",
    "risk.inv.stop_min_cost_multiple",
    "paper.starting_equity_usd",
)
_LEVERAGE_NAMES: Final = (
    "risk.limits.max_leverage",
    *(family(f, "max_leverage") for f in FAMILIES),
)
_POSITIVE_INT_NAMES: Final = (
    "risk.limits.max_open_positions", "risk.limits.loss_velocity_window_s",
    "risk.limits.max_consecutive_losses", "risk.limits.data_outage_trip_s",
    "risk.limits.data_outage_trip_episodes", "risk.limits.ai_invalid_trip_count",
    "risk.limits.ai_malformed_trip_count", "risk.limits.engine_fault_trip_count",
    "risk.limits.min_time_to_delivery_s", "risk.limits.tradfi_pre_close_cutoff_s",
    "risk.limits.new_listing_cooldown_hours",
    "risk.inv.vol_half_life_bars", "risk.inv.vol_reference_days", "risk.inv.min_1h_bars",
    "risk.inv.corr_1h_bars", "risk.inv.corr_1h_min_bars", "risk.inv.corr_1d_bars",
    "risk.inv.corr_1d_min_bars", "risk.inv.cvar_max_days", "risk.inv.cvar_min_days",
    "risk.inv.funding_intervals", "risk.inv.kelly_n_min", "risk.inv.kelly_step_up_period_s",
    "risk.inv.kelly_recent_trades", "risk.inv.martingale_window_s",
    "risk.inv.verdict_max_age_ms", "risk.inv.brake.streak_losses",
    "risk.inv.brake.resume_trades", "risk.inv.brake.session_window_s",
    "risk.inv.trip.ai_window_s", "risk.inv.trip.engine_window_s",
    "data.max_age_ms.depth_snapshot", "data.max_age_ms.instrument_spec",
    "recon.account_max_age_ms", "exec.risk.max_verdict_age_ms", "exec.intent.ttl_s",
    "risk.guard.facts_max_age_ms",
)  # fmt: skip
RANGES: Final[Mapping[str, tuple[list[str], list[str]]]] = MappingProxyType(
    {
        **dict.fromkeys(_SHARE_NAMES, _SHARE),
        **dict.fromkeys(_EXPOSURE_NAMES, _EXPOSURE),
        **dict.fromkeys(_POSITIVE_DECIMAL_NAMES, _POSITIVE_DECIMAL),
        **dict.fromkeys(_LEVERAGE_NAMES, _LEVERAGE),
        **dict.fromkeys(_POSITIVE_INT_NAMES, _POSITIVE_INT),
        "risk.limits.kelly_fraction": _KELLY,
        "risk.limits.max_coin_collateral_fraction": _COIN_COLLATERAL,
        "risk.guard.fence_margin": _FENCE_MARGIN,
        "risk.guard.authority_margin_ms": (
            ["0", "2000", str(k.MAX_SAFE_INT)],
            ["-1", "true", "1.0", '"2000"', str(k.MAX_SAFE_INT + 1)],
        ),
        "risk.limits.min_liq_buffer_ratio": _BUFFER,
        "paper.fee.taker_rate": _FEE,
        "paper.fee.maker_rate": _FEE,
        "risk.limits.allowed_families": _FAMILY_LIST,
        "risk.limits.allowed_margin_types": _MARGIN_LIST,
        "risk.limits.drawdown_breach_action": _DRAWDOWN,
        "risk.limits.tradfi_closed_session_entries": _BOOL,
        "risk.inv.stats_timeframe": _TIMEFRAME,
    }
)


def test_k5_every_phase_4_key_has_exactly_one_range_class() -> None:
    groups = (_SHARE_NAMES, _EXPOSURE_NAMES, _POSITIVE_DECIMAL_NAMES, _LEVERAGE_NAMES)
    names = [name for group in (*groups, _POSITIVE_INT_NAMES) for name in group]
    assert len(names) == len(set(names))
    assert set(RANGES) == set(PHASE_4_DEFAULTS)


@pytest.mark.parametrize("name", PHASE_4_NAMES)
def test_k5_a_value_inside_the_range_is_accepted(name: str) -> None:
    key = REGISTRY.resolve(name)
    for text in RANGES[name][0]:
        REGISTRY.parse_value(key, text)


@pytest.mark.parametrize("name", PHASE_4_NAMES)
def test_k5_a_value_outside_the_range_or_of_another_type_is_refused(name: str) -> None:
    key = REGISTRY.resolve(name)
    for text in RANGES[name][1]:
        with pytest.raises(ConfigError) as caught:
            REGISTRY.parse_value(key, text)
        assert caught.value.kinds <= {
            IssueKind.WRONG_TYPE,
            IssueKind.INVALID_VALUE,
            IssueKind.MALFORMED_ROW,
        }, text


def test_k5_a_decimal_keeps_its_digits_and_never_becomes_a_float() -> None:
    key = REGISTRY.resolve("risk.limits.max_cluster_risk_fraction")
    value = REGISTRY.parse_value(key, '"0.010"')
    assert type(value) is Decimal
    assert str(value) == "0.010"
    error = refused([row(key, "0.01")])  # a JSON number in a money field
    assert error.kinds <= {IssueKind.WRONG_TYPE, IssueKind.INVALID_VALUE}


def test_k5_the_bounds_are_the_ones_of_the_plan() -> None:
    assert k.LEVERAGE_MAX == 125
    assert str(k.EXPOSURE_MAX) == "125"
    assert str(k.KELLY_FRACTION_MAX) == "0.5"
    assert str(k.LIQ_BUFFER_RATIO_FLOOR) == "1"


# --- K6: each consistency rule fires alone --------------------------------------------------------
PER_TRADE: Final = "risk.limits.max_risk_per_trade_fraction"
# (rule of task R1, the key that must not exceed, the key it is compared with), typed in.
ORDERINGS: Final = (
    (1, "risk.limits.probe_risk_fraction", "risk.limits.initial_risk_fraction"),
    (1, "risk.limits.initial_risk_fraction", PER_TRADE),
    (2, PER_TRADE, "risk.limits.max_cluster_risk_fraction"),
    (2, "risk.limits.max_cluster_risk_fraction", "risk.limits.max_open_risk_fraction"),
    (3, PER_TRADE, "risk.limits.daily_loss_fraction"),
    (3, "risk.limits.daily_loss_fraction", "risk.limits.max_drawdown_fraction"),
    *((4, PER_TRADE, family(f, "max_risk_fraction")) for f in FAMILIES),
    (5, PER_TRADE, "risk.limits.max_position_stress_fraction"),
    (5, "risk.limits.max_position_stress_fraction", "risk.limits.max_stress_loss_fraction"),
    (6, PER_TRADE, "risk.limits.max_portfolio_cvar_fraction"),
    (7, "risk.limits.max_position_notional_fraction", "risk.limits.max_gross_exposure_fraction"),
    (7, "risk.limits.max_net_exposure_fraction", "risk.limits.max_gross_exposure_fraction"),
    *((9, family(f, "max_leverage"), "risk.limits.max_leverage") for f in FAMILIES),
    (10, "data.max_age_ms.depth_snapshot", "exec.risk.max_verdict_age_ms"),
)
ORDERING_IDS: Final = [f"rule{rule}-{smaller}" for rule, smaller, _ in ORDERINGS]


def _above(value: object) -> object:
    """A value just above ``value`` of the same kind (an int one more, a decimal 1E-9 more)."""
    if isinstance(value, int):
        return value + 1
    assert isinstance(value, Decimal)
    return value + D("1E-9")


@pytest.mark.parametrize(("rule", "smaller", "larger"), ORDERINGS, ids=ORDERING_IDS)
def test_k6_each_ordering_gives_one_contradiction_naming_its_key(
    rule: int, smaller: str, larger: str
) -> None:
    bound = PHASE_4_DEFAULTS[larger]
    issues = check_consistency({smaller: _above(bound), larger: bound})
    assert [(issue.kind, issue.key) for issue in issues] == [(IssueKind.CONTRADICTION, smaller)]
    assert f"rule {rule} " in issues[0].detail
    assert larger in issues[0].detail
    assert check_consistency({smaller: bound, larger: bound}) == []  # equal is allowed
    assert check_consistency({smaller: _above(bound)}) == []  # a rule needs all its keys


def test_k6_rule_8_the_gross_exposure_fits_the_margin_budget_at_the_leverage_cap() -> None:
    gross, leverage, margin = (
        "risk.limits.max_gross_exposure_fraction",
        "risk.limits.max_leverage",
        "risk.limits.max_margin_fraction",
    )
    budget = {leverage: 5, margin: D("0.60")}
    issues = check_consistency({gross: D("3.000000001"), **budget})
    assert [(issue.kind, issue.key) for issue in issues] == [(IssueKind.CONTRADICTION, gross)]
    assert "rule 8 " in issues[0].detail
    assert check_consistency({gross: D("3.0"), **budget}) == []  # exactly 5 x 0.60
    assert check_consistency({gross: D(100), leverage: 5}) == []  # a rule needs all its keys


def test_k6_a_contradiction_refuses_the_start_and_names_the_key() -> None:
    error = refused([row(k.RISK_DAILY_LOSS_FRACTION, '"0.11"')])  # above the 10% drawdown
    assert error.kinds == {IssueKind.CONTRADICTION}
    assert [issue.key for issue in error.issues] == ["risk.limits.daily_loss_fraction"]
    assert "0.11" not in str(error)  # messages never carry a value


def test_k6_a_rule_reads_only_numbers() -> None:
    """A test registry may hand in anything; only an int or a finite decimal is compared."""
    for odd in (True, D("NaN"), D("Infinity"), "0.5", None, 0.5):
        assert check_consistency({PER_TRADE: odd, "risk.limits.daily_loss_fraction": D(0)}) == []


# --- K6 in L0: every limit set obeys the same rules 1 to 9 (review finding F1) -------------------
LIMIT_DEFAULTS: Final = MappingProxyType(
    {name: value for name, value in PHASE_4_DEFAULTS.items() if name.startswith("risk.limits.")}
)
HARD_ORDERINGS: Final = [ordering for ordering in ORDERINGS if ordering[0] != 10]
MARGIN_BREAK: Final = (8, "risk.limits.max_gross_exposure_fraction", D("3.000000001"))
"""Rule 8 broken alone at the defaults: 5 x 0.60 = 3 is the largest consistent gross cap."""
BREAKS: Final = [
    *(
        (rule, smaller, _above(PHASE_4_DEFAULTS[larger]))
        for rule, smaller, larger in HARD_ORDERINGS
    ),
    MARGIN_BREAK,
]
"""One key moved just past its bound, for each ordering of rules 1 to 9."""


def test_k6_l0_holds_exactly_the_typed_in_rules_1_to_9() -> None:
    assert [(o.rule, o.smaller, o.larger) for o in HARD_LIMIT_ORDERINGS] == HARD_ORDERINGS
    assert [(o.rule, o.smaller, o.larger) for o in LIMIT_ORDERINGS] == [
        *ORDERINGS,
        (11, "risk.limits.fast.max_open_positions", "risk.limits.max_open_positions"),
        (12, "risk.limits.fast.daily_loss_fraction", "risk.limits.daily_loss_fraction"),
    ]


def _l0_refusals(values: Mapping[str, object]) -> list[str]:
    """The rule messages with which ``RiskLimitSet`` refuses ``values`` ([] when it builds)."""
    try:
        RiskLimitSet.from_values(values, status=LimitSetStatus.USER_SET)
    except ValidationError as error:
        return sorted(
            part
            for item in error.errors()
            for part in str(item["msg"]).removeprefix("Value error, ").split("; ")
        )
    return []


def _registry_refusals(values: Mapping[str, object]) -> list[str]:
    return sorted(issue.detail for issue in check_consistency(values))


@pytest.mark.parametrize(
    ("rule", "smaller", "value"),
    BREAKS,
    ids=[*ORDERING_IDS[: len(HARD_ORDERINGS)], "rule8-gross"],
)
def test_k6_the_limit_set_and_the_registry_refuse_the_same_contradictions(
    rule: int, smaller: str, value: object
) -> None:
    """Parity: a full set of hard limits with one key moved past its bound is refused by the L0
    limit set with exactly the messages the registry gives, each naming the key and its rule."""
    values = {**LIMIT_DEFAULTS, smaller: value}
    refusals = _l0_refusals(values)
    assert refusals
    assert refusals == _registry_refusals(values)
    assert any(text.startswith(f"rule {rule} of the hard limits: {smaller} ") for text in refusals)


def test_k6_the_limit_set_and_the_registry_accept_the_defaults_alike() -> None:
    assert _l0_refusals(LIMIT_DEFAULTS) == _registry_refusals(LIMIT_DEFAULTS) == []


# --- K7: the defaults are consistent ------------------------------------------------------------
def test_k7_the_defaults_are_consistent_and_the_phase_3_rules_still_hold(
    defaults: Settings,
) -> None:
    assert check_consistency(defaults.values) == []
    assert build_settings(valid_bootstrap()).values == defaults.values  # the real registry too
    for _rule, smaller, larger in ORDERINGS:  # the oracle compares exact fractions itself
        left = PHASE_4_DEFAULTS[smaller]
        right = PHASE_4_DEFAULTS[larger]
        assert isinstance(left, int | Decimal)
        assert isinstance(right, int | Decimal)
        assert Fraction(left) <= Fraction(right), smaller
    gross = Fraction(D("1.5"))
    assert gross <= 5 * Fraction(D("0.60"))


# --- K8: every Phase 4 key is read outside trader.config (P4:476, 1119; task R11-C6) -------------
SOURCE_ROOT: Final = PROJECT_ROOT / "src"
CONFIG_ROOT: Final = SOURCE_ROOT / "trader" / "config"
KEY_CONSTANTS: Final[Mapping[str, str]] = MappingProxyType(
    {
        constant: value.name
        for constant, value in vars(k).items()
        if type(value) is Key and value.name in PHASE_4_DEFAULTS
    }
)
"""Each module constant of trader.config.keys that holds a Phase 4 key, and the key's name."""
KEYS_MODULE: Final = "trader.config.keys"


def _key_bindings(
    tree: ast.Module, constants_of: Mapping[str, str] = KEY_CONSTANTS
) -> tuple[dict[str, str], set[str]]:
    """The names one module binds to Phase 4 key constants of trader.config.keys (imported by
    name, with or without an alias) and the dotted names it binds to that module itself."""
    constants: dict[str, str] = {}
    modules: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.level == 0:
            if node.module == KEYS_MODULE:
                constants.update(
                    {
                        alias.asname or alias.name: constants_of[alias.name]
                        for alias in node.names
                        if alias.name in constants_of
                    }
                )
            elif node.module == "trader.config":
                modules.update(
                    alias.asname or alias.name for alias in node.names if alias.name == "keys"
                )
        elif isinstance(node, ast.Import):
            modules.update(
                alias.asname or alias.name for alias in node.names if alias.name == KEYS_MODULE
            )
    return constants, modules


def _reads_in(
    tree: ast.Module,
    names: Mapping[str, object] = PHASE_4_DEFAULTS,
    constants_of: Mapping[str, str] = KEY_CONSTANTS,
) -> set[str]:
    """The keys of ``names`` (the Phase 4 keys unless given) one module reads: a string constant
    equal to a key name, or a load of a key constant bound to trader.config.keys (a name imported
    from it, under its own name or an alias, or an attribute of that module).

    A docstring is prose, not a read; an import alone is not a read; a name or an attribute
    that only looks like a key constant is not one; and a constant used only for its registry
    default (``X.default``) is a key only defaulted, not read (K8 rule)."""
    docstrings = {
        id(node.body[0].value)
        for node in ast.walk(tree)
        if isinstance(node, ast.Module | ast.ClassDef | ast.FunctionDef | ast.AsyncFunctionDef)
        and node.body
        and isinstance(node.body[0], ast.Expr)
        and isinstance(node.body[0].value, ast.Constant)
    }
    defaulted = {
        id(node.value)
        for node in ast.walk(tree)
        if isinstance(node, ast.Attribute) and node.attr == "default"
    }
    constants, modules = _key_bindings(tree, constants_of)
    found: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and type(node.value) is str:
            if node.value in names and id(node) not in docstrings:
                found.add(node.value)
        elif (
            isinstance(node, ast.Name | ast.Attribute)
            and isinstance(node.ctx, ast.Load)
            and id(node) not in defaulted
        ):
            if isinstance(node, ast.Name):
                if node.id in constants:
                    found.add(constants[node.id])
            elif node.attr in constants_of and ast.unparse(node.value) in modules:
                found.add(constants_of[node.attr])
    return found


def _production_trees() -> list[tuple[str, ast.Module]]:
    """Every module of src/ outside src/trader/config, parsed."""
    return [
        (path.relative_to(PROJECT_ROOT).as_posix(), ast.parse(path.read_bytes(), str(path)))
        for path in sorted(SOURCE_ROOT.rglob("*.py"))
        if CONFIG_ROOT not in path.parents
    ]


class _ReadLog(dict[str, object]):
    """A values mapping that records every key read by item (``values[name]``)."""

    def __init__(self, values: Mapping[str, object]) -> None:
        super().__init__(values)
        self.read: set[str] = set()

    def __getitem__(self, key: str) -> object:
        self.read.add(key)
        return super().__getitem__(key)


def _consumed_by_the_limit_set(settings: Settings) -> set[str]:
    """The keys RiskLimitSet.from_values reads by their exact name from ``settings``."""
    values = _ReadLog(settings.values)
    RiskLimitSet.from_values(values, status=LimitSetStatus.REGISTRY_DEFAULT)
    return values.read


def _calls_the_limit_set(tree: ast.Module) -> bool:
    """True when the module takes ``RiskLimitSet.from_values`` (a call or a held reference)."""
    return any(
        isinstance(node, ast.Attribute)
        and node.attr == "from_values"
        and isinstance(node.value, ast.Name)
        and node.value.id == "RiskLimitSet"
        for node in ast.walk(tree)
    )


def test_k8_every_phase_4_key_is_read_outside_trader_config(defaults: Settings) -> None:
    """K8: each of the 114 keys is read by a production module outside src/trader/config (its
    exact name or its constant), or RiskLimitSet.from_values consumes it by its exact name in a
    production module that builds the set from the settings. The real unread set is empty.
    That each read reaches a decision term is the companion's to show: every non-limit key is
    changed by a test of tests/unit/ctl/test_risk_engine_wiring.py."""
    trees = _production_trees()
    reads: dict[str, set[str]] = {name: set() for name in PHASE_4_NAMES}
    for label, tree in trees:
        for name in _reads_in(tree):
            reads[name].add(label)
    builders = [
        label
        for label, tree in trees
        if _calls_the_limit_set(tree) and label != "src/trader_domain/risk_limits.py"
    ]
    assert "src/trader/admin/ctl/virtual_account.py" in builders
    consumed = _consumed_by_the_limit_set(defaults)
    assert consumed == set(LIMIT_NAMES)  # every hard limit, by its exact name, and nothing else
    unread = [name for name in PHASE_4_NAMES if not reads[name] and name not in consumed]
    assert unread == []
    # The keys of the other namespaces are read by name or constant, not through the set.
    assert all(reads[name] for name in PHASE_4_NAMES if not name.startswith("risk.limits."))


@pytest.mark.parametrize(
    ("source", "expected"),
    [
        ('X = "recon.account_max_age_ms"\n', {"recon.account_max_age_ms"}),
        ('"""recon.account_max_age_ms is prose here."""\n', set()),
        ('def f() -> None:\n    """exec.intent.ttl_s"""\n', set()),
        ("from trader.config.keys import EXEC_INTENT_TTL_S\n", set()),
        (
            "from trader.config.keys import EXEC_INTENT_TTL_S\nX = s.get(EXEC_INTENT_TTL_S)\n",
            {"exec.intent.ttl_s"},
        ),
        (
            "from trader.config.keys import EXEC_INTENT_TTL_S as TTL\nX = s.values[TTL.name]\n",
            {"exec.intent.ttl_s"},
        ),
        (
            "import trader.config.keys as k\nX = k.RISK_GUARD_FENCE_MARGIN\n",
            {"risk.guard.fence_margin"},
        ),
        ("import trader.config.keys as k\nX = k.RISK_GUARD_FENCE_MARGIN.default.value\n", set()),
        (
            "from trader.config.keys import RISK_MAX_LEVERAGE\nX = RISK_MAX_LEVERAGE.default\n",
            set(),
        ),
        ('X = "risk.limits.no_such_key"\n', set()),
        (
            "from trader.config import keys\nX = keys.EXEC_INTENT_TTL_S\n",
            {"exec.intent.ttl_s"},
        ),
        (
            "import trader.config.keys\nX = trader.config.keys.EXEC_INTENT_TTL_S\n",
            {"exec.intent.ttl_s"},
        ),
        ("import other as k\nX = k.EXEC_INTENT_TTL_S\n", set()),
        ("EXEC_INTENT_TTL_S = 60\nX = EXEC_INTENT_TTL_S\n", set()),
        ("from other import EXEC_INTENT_TTL_S\nX = EXEC_INTENT_TTL_S\n", set()),
    ],
    ids=[
        "literal",
        "docstring",
        "function-docstring",
        "import-only",
        "constant",
        "alias",
        "attribute",
        "attribute-default-only",
        "constant-default-only",
        "other-name",
        "module-from-package",
        "module-dotted",
        "attribute-of-another-module",
        "local-name",
        "name-from-another-module",
    ],
)
def test_k8_the_scan_counts_reads_and_never_prose_imports_or_defaults(
    source: str, expected: set[str]
) -> None:
    """The K8 scan is able to fail: it counts a name or a constant of trader.config.keys that
    is read, and never a docstring, a bare import, a key used only for its default, or a name
    or an attribute that only looks like a key constant."""
    assert _reads_in(ast.parse(source)) == expected


def test_k8_the_limit_set_defaults_no_hard_limit(defaults: Settings) -> None:
    """from_values takes each hard limit from the settings or refuses by name: a limit dropped
    from the settings is never filled with a default of the set's own."""
    values = dict(defaults.values)
    del values[PER_TRADE]
    with pytest.raises(ValueError, match=f"hard limits missing: {PER_TRADE}"):
        RiskLimitSet.from_values(values, status=LimitSetStatus.REGISTRY_DEFAULT)
    assert PER_TRADE in _consumed_by_the_limit_set(defaults)


# --- K9: the export is regenerated ----------------------------------------------------------------
def test_k9_the_export_holds_every_phase_4_key_with_its_label_and_default() -> None:
    text = EXPORT.read_text(encoding="utf-8")
    exported = tomllib.loads(text)["config"]
    lines = text.splitlines()
    for name, expected in PHASE_4_DEFAULTS.items():
        index = next(i for i, line in enumerate(lines) if line.startswith(f'"{name}" ='))
        assert lines[index - 1].startswith(f"# {name}: class "), name
        assert LABEL in lines[index - 1], name
        value = exported[name]
        if isinstance(expected, tuple):
            assert value == [str(member) for member in expected], name
        elif isinstance(expected, bool | int):
            assert value == expected, name
            assert type(value) is type(expected), name
        else:
            assert value == str(expected), name


@pytest.mark.parametrize("name", MOVED_FROM_THE_DEFERRED_TABLE)
def test_k9_the_two_moved_keys_left_the_deferred_table_with_their_defaults(name: str) -> None:
    assert name not in {row.name for row in DEFERRED_KEYS}
    assert REGISTRY.resolve(name).default.value == PHASE_4_DEFAULTS[name]


def test_k9_their_deferred_neighbours_stay_deferred() -> None:
    names = {row.name for row in DEFERRED_KEYS}
    assert {"paper.fee.*"} <= names
    for name, expected in (("exec.intent.max_revisions", 3), ("exec.report_wait_ms", 8000)):
        assert name not in names
        assert REGISTRY.resolve(name).default.value == expected


# --- K12: the exchange account setup is still never configuration --------------------------------
@pytest.mark.parametrize(
    "name",
    [
        "risk.limits.margin_type",
        "risk.limits.asset_mode",
        "risk.limits.position_mode",
        "risk.limits.margin_type.isolated",
        "risk.limits.family.coin_m_perpetual.asset_mode",
    ],
)
def test_k12_the_margin_type_and_asset_mode_segments_stay_forbidden(name: str) -> None:
    assert FORBIDDEN_NAME_RE.search(name)
    with pytest.raises(ConfigError) as caught:
        REGISTRY.resolve(name)
    assert caught.value.kinds == {IssueKind.FORBIDDEN_KEY}


def test_k12_the_allowed_margin_types_key_is_not_a_forbidden_segment() -> None:
    assert not FORBIDDEN_NAME_RE.search("risk.limits.allowed_margin_types")
    assert REGISTRY.resolve("risk.limits.allowed_margin_types").cls is KeyClass.H


# --- MV14: the keys of the aggregate layer across venues -----------------------------------------
AGG_LABEL: Final = (
    "proposed default, not financial advice, to be calibrated (multi-venue task MV14)"
)
_SWITCH_NAMES: Final[Mapping[str, str]] = MappingProxyType(
    {
        "BINANCE": "venue.binance.trading_enabled",
        "BYBIT": "venue.bybit.trading_enabled",
        "OKX": "venue.okx.trading_enabled",
        "KRAKEN": "venue.kraken.trading_enabled",
    }
)
"""The switch of each venue, typed in: the three of task MV14 and Kraken's (the Kraken plan: "a
venue.* switch"), for whichever members ``VenueId`` holds; a venue without a row here fails."""
AGGREGATE_DEFAULTS: Final[Mapping[str, object]] = MappingProxyType(
    {
        "risk.limits.agg.one_venue_per_underlying": True,  # MV14: true
        "exec.manual.lock_scope": LockScope.UNDERLYING,  # MV14: UNDERLYING, the tighter (Q11)
        # MV14 "the portal switch": ON once the venue is connected (readme :157); a venue that is
        # not connected and active never trades whatever its switch says.
        **{_SWITCH_NAMES[venue.value]: True for venue in VenueId},
    }
)
"""The keys of task MV14 with their defaults, typed in (Phase 4 plan amendment 7 removed the
escalation and contagion keys)."""
AGGREGATE_NAMES: Final = sorted(AGGREGATE_DEFAULTS)
REMOVED_BY_AMENDMENT_7: Final = (
    "risk.limits.agg.venue_drawdown_escalation",
    "risk.inv.agg.escalation_window_s",
    "risk.limits.agg.contagion_resume_multiplier",
)
AGGREGATE_RANGES: Final[Mapping[str, tuple[list[str], list[str]]]] = MappingProxyType(
    {
        **dict.fromkeys(
            (name for name in AGGREGATE_NAMES if name != "exec.manual.lock_scope"), _BOOL
        ),
        "exec.manual.lock_scope": (
            ['"SYMBOL"', '"UNDERLYING"'],
            ['"underlying"', '"COIN"', '""', "1", "true", "null"],
        ),
    }
)


def test_mv14_the_table_names_exactly_the_aggregate_keys_once_each() -> None:
    names = [key.name for key in k.AGGREGATE_LAYER_KEYS]
    assert tuple(names) == AGGREGATE_KEYS == tuple(AGGREGATE_DEFAULTS)
    registered = [key.name for key in k.REGISTERED_KEYS]
    for name in AGGREGATE_NAMES:
        assert registered.count(name) == 1, name
    assert not set(names) & {key.name for key in k.PHASE_4_KEYS}
    assert not set(names) & {key.name for key in k.RISK_LIMIT_KEYS}


@pytest.mark.parametrize("name", REMOVED_BY_AMENDMENT_7)
def test_mv14_the_escalation_and_contagion_keys_stay_unregistered(name: str) -> None:
    with pytest.raises(ConfigError) as caught:
        REGISTRY.resolve(name)
    assert caught.value.kinds == {IssueKind.UNKNOWN_KEY}


@pytest.mark.parametrize("name", AGGREGATE_NAMES)
def test_mv14_every_aggregate_default_is_the_plans_and_labelled(
    defaults: Settings, name: str
) -> None:
    expected = AGGREGATE_DEFAULTS[name]
    assert defaults.values[name] == expected
    assert type(defaults.values[name]) is type(expected)
    assert defaults.versions[name] == 0
    key = REGISTRY.resolve(name)
    assert key.source.startswith(f"{AGG_LABEL}. ")
    assert len(key.source) > len(AGG_LABEL) + 2


@pytest.mark.parametrize("name", AGGREGATE_NAMES)
def test_mv14_every_aggregate_key_is_class_h_and_never_reached_by_an_ai(name: str) -> None:
    key = REGISTRY.resolve(name)
    rule = REGISTRY.rule_for(name)
    assert rule is not None
    assert (key.cls, rule.ai_reach) == (KeyClass.H, AiReach.NEVER)
    expected_prefix = {"risk": "risk.limits.", "exec": "exec.", "venue": "venue."}
    assert rule.prefix == expected_prefix[name.split(".", 1)[0]]
    assert rule.human_rows_only is name.startswith("risk.limits.")
    for tool in ("get_risk_limits", ""):
        with pytest.raises(ConfigError) as read:
            REGISTRY.check_ai_read(name, tool=tool)
        assert read.value.kinds == {IssueKind.CLASS_VIOLATION}
    with pytest.raises(ConfigError) as write:
        REGISTRY.check_ai_write(name, tool="set_active_universe", role="RISK_GOVERNOR")
    assert write.value.kinds == {IssueKind.CLASS_VIOLATION}


def test_mv14_the_one_bet_rule_takes_human_rows_only_and_a_human_row_turns_it_off() -> None:
    key = k.RISK_AGG_ONE_VENUE_PER_UNDERLYING
    for actor in (SYSTEM, GOVERNOR):
        error = refused([row(key, "true", actor=actor)])
        assert error.kinds == {IssueKind.CLASS_VIOLATION}, actor.kind
    settings = accepted([row(key, "false")])
    assert settings.values[key.name] is False
    assert settings.version_of(key) == 1
    assert AggregatePolicy.from_values(settings.values).one_venue_per_underlying is False


def test_mv14_a_switch_and_the_lock_scope_take_a_human_row_and_reach_the_policy() -> None:
    switch = k.VENUE_SWITCH_KEYS[0]
    settings = accepted([row(switch, "false"), row(k.EXEC_MANUAL_LOCK_SCOPE, '"SYMBOL"')])
    built = AggregatePolicy.from_values(settings.values)
    assert built.enabled(VenueId.BINANCE) is False
    assert built.lock_scope is LockScope.SYMBOL
    assert all(built.enabled(venue) for venue in VenueId if venue is not VenueId.BINANCE)
    error = refused([row(switch, "true", actor=GOVERNOR)])
    assert error.kinds == {IssueKind.CLASS_VIOLATION}


@pytest.mark.parametrize("name", AGGREGATE_NAMES)
def test_mv14_a_value_inside_the_range_is_accepted_and_outside_refused(name: str) -> None:
    key = REGISTRY.resolve(name)
    inside, outside = AGGREGATE_RANGES[name]
    for text in inside:
        REGISTRY.parse_value(key, text)
    for text in outside:
        with pytest.raises(ConfigError) as caught:
            REGISTRY.parse_value(key, text)
        assert caught.value.kinds <= {
            IssueKind.WRONG_TYPE,
            IssueKind.INVALID_VALUE,
            IssueKind.MALFORMED_ROW,
        }, text


def test_mv14_k8_every_aggregate_key_is_read_outside_trader_config(defaults: Settings) -> None:
    """K8 for the aggregate keys: the L0 consumer ``AggregatePolicy.from_values`` (production code,
    src/trader_domain/risk_aggregate.py) reads every aggregate key by its exact name and nothing
    else; the two names the plan spells (the one-bet rule and the lock scope) are also found by the
    static scan in production code outside src/trader/config. The limit set still builds from the
    same settings and reads exactly its own keys (the one-bet rule is not one of them)."""
    values = _ReadLog(defaults.values)
    AggregatePolicy.from_values(values)
    assert values.read == set(AGGREGATE_NAMES)
    assert _consumed_by_the_limit_set(defaults) == set(LIMIT_NAMES)
    constants = MappingProxyType(
        {
            constant: value.name
            for constant, value in vars(k).items()
            if type(value) is Key and value.name in AGGREGATE_DEFAULTS
        }
    )
    reads: dict[str, set[str]] = {name: set() for name in AGGREGATE_NAMES}
    for label, tree in _production_trees():
        for name in _reads_in(tree, AGGREGATE_DEFAULTS, constants):
            reads[name].add(label)
    assert reads["risk.limits.agg.one_venue_per_underlying"]
    assert reads["exec.manual.lock_scope"]
    consumer = PROJECT_ROOT / "src" / "trader_domain" / "risk_aggregate.py"
    assert "def from_values" in consumer.read_text(encoding="utf-8")


def test_mv14_k9_the_export_holds_every_aggregate_key_with_its_label() -> None:
    text = EXPORT.read_text(encoding="utf-8")
    exported = tomllib.loads(text)["config"]
    lines = text.splitlines()
    for name, expected in AGGREGATE_DEFAULTS.items():
        index = next(i for i, line in enumerate(lines) if line.startswith(f'"{name}" ='))
        assert lines[index - 1].startswith(f"# {name}: class H, AI reach NEVER"), name
        assert AGG_LABEL in lines[index - 1], name
        assert exported[name] == (expected if type(expected) is bool else str(expected)), name
