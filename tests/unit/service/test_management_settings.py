"""P11 management profile and review settings must precede their native consumer.

The other seven numeric management policies remain L0 default-only. These checks
exercise the existing registry and Settings loader; they grant no phase result,
configuration-generation authority or permission to execute a management command.
"""

import asyncio
from dataclasses import replace
from decimal import Decimal
from pathlib import Path
from typing import Final

import pytest
from pydantic import TypeAdapter, ValidationError

from tests.unit.config.support import row, valid_bootstrap
from tests.unit.position.support import FILL_NS, make_facts, make_filters, make_profile
from tests.unit.position.test_entry_profile import LONG_FILL, QUANTITY, long_decision
from tests.unit.position.test_manager_recover import _reduction_trade
from tests.unit.position.test_native_journal import _core, _deadline, _KnownEntryPort, _manager
from trader.config import ConfigError, IssueKind, build_settings, default_registry
from trader.config.registry import DefaultKind, Registry
from trader.config.settings import Settings
from trader.config.vocab import AiReach, KeyClass
from trader.positions.native_journal import management_record_bytes
from trader.sys.service.management_settings import management_settings
from trader_domain.canonical_json import canonical_bytes
from trader_domain.clock import NS_PER_S
from trader_domain.exchange_models import PositionDirection
from trader_domain.manage_entry import entry_exit_profile
from trader_domain.manage_eval import decide_manage, session_close_due, start_state, trail_placed
from trader_domain.manage_params import (
    MANAGE_FIXED_NUMBERS,
    MANAGE_SPEC_NAMES,
    break_even_spec,
    funding_policy,
    trail_spec,
)
from trader_domain.manage_vocab import ExitProfile, ManageAction, ManageReason, SessionPolicy

EDITABLE_DEFAULTS: Final[tuple[tuple[str, object, str, tuple[str, ...]], ...]] = (
    ("manage.be_r", Decimal("1.0"), '"1.0"', ("1.0", "true", '"1e0"')),
    ("manage.funding.tau_s", 600, "600", ('"600"', "600.0", "true")),
    ("manage.trail.activate_r", Decimal("1.5"), '"1.5"', ("1.5", "true", '"1.5e0"')),
    ("manage.trail.m", Decimal(3), '"3"', ("3", "true", '"3e0"')),
    ("manage.tradfi.weekend_hold", False, "false", ("0", '"false"', "null")),
    ("manage.btc_shock_be", True, "true", ("1", '"true"', "null")),
    ("manage.review.interval_s", 14400, "14400", ('"14400"', "14400.0", "true")),
    ("manage.review.max_per_day", 24, "24", ('"24"', "24.0", "true")),
)


@pytest.mark.parametrize(
    ("name", "expected", "wire", "invalid_wires"),
    EDITABLE_DEFAULTS,
    ids=(
        "be_r",
        "funding_tau_s",
        "trail_activate_r",
        "trail_m",
        "weekend_hold",
        "btc_shock_be",
        "review_interval_s",
        "review_max_per_day",
    ),
)
def test_editable_management_keys_resolve_with_strict_defaults_and_no_ai_access(
    name: str,
    expected: object,
    wire: str,
    invalid_wires: tuple[str, ...],
) -> None:
    registry = default_registry()
    key = registry.resolve(name)
    assert sum(item.name == name for item in registry.keys) == 1
    assert key.cls is KeyClass.H
    assert key.default.kind is DefaultKind.VALUE
    assert key.default.value == expected
    assert type(key.default.value) is type(expected)
    rule = registry.rule_for(name)
    assert rule is not None
    assert rule.ai_reach is AiReach.NEVER

    settings = build_settings(valid_bootstrap())
    actual = settings.get(key)
    assert actual == expected
    assert type(actual) is type(expected)
    assert settings.version_of(key) == 0
    parsed = registry.parse_value(key, wire)
    assert parsed == expected
    assert type(parsed) is type(expected)
    for invalid in invalid_wires:
        with pytest.raises(ConfigError):
            registry.parse_value(key, invalid)

    with pytest.raises(ConfigError) as read_error:
        registry.check_ai_read(name)
    assert read_error.value.kinds == {IssueKind.CLASS_VIOLATION}
    with pytest.raises(ConfigError) as write_error:
        registry.check_ai_write(name, tool="config.set", role="RISK_GOVERNOR")
    assert write_error.value.kinds == {IssueKind.CLASS_VIOLATION}


@pytest.mark.parametrize(
    ("name", "wire"),
    [
        ("manage.be_r", '"1.05"'),
        ("manage.be_r", '"0.9"'),
        ("manage.be_r", '"2.1"'),
        ("manage.funding.tau_s", "301"),
        ("manage.funding.tau_s", "299"),
        ("manage.funding.tau_s", "1801"),
        ("manage.trail.activate_r", '"1.55"'),
        ("manage.trail.activate_r", '"1.4"'),
        ("manage.trail.activate_r", '"3.1"'),
        ("manage.trail.m", '"2.1"'),
        ("manage.trail.m", '"1.75"'),
        ("manage.trail.m", '"4.25"'),
    ],
)
def test_settings_loader_reuses_the_original_four_param_spec_grids(name: str, wire: str) -> None:
    registry = default_registry()
    with pytest.raises(ConfigError):
        build_settings(valid_bootstrap(), (row(registry.resolve(name), wire),))


def _selected_settings(*, weekend_hold: bool = True, btc_shock_be: bool = False) -> Settings:
    registry = default_registry()
    supplied = (
        ("manage.be_r", '"1.7"'),
        ("manage.funding.tau_s", "900"),
        ("manage.trail.activate_r", '"2.2"'),
        ("manage.trail.m", '"2.75"'),
        ("manage.tradfi.weekend_hold", "true" if weekend_hold else "false"),
        ("manage.btc_shock_be", "true" if btc_shock_be else "false"),
    )
    return build_settings(
        valid_bootstrap(), tuple(row(registry.resolve(name), wire) for name, wire in supplied)
    )


@pytest.mark.parametrize(
    ("name", "wire"),
    [
        ("manage.review.interval_s", "0"),
        ("manage.review.interval_s", "-1"),
        ("manage.review.max_per_day", "0"),
        ("manage.review.max_per_day", "25"),
    ],
)
def test_review_settings_preserve_positive_cadence_and_the_shared_daily_cap(
    name: str, wire: str
) -> None:
    with pytest.raises(ConfigError):
        build_settings(valid_bootstrap(), (row(default_registry().resolve(name), wire),))


def test_review_queue_reads_the_supplied_settings_without_changing_entry_profile() -> None:
    registry = default_registry()
    baseline = management_settings(build_settings(valid_bootstrap()))
    selected = management_settings(
        build_settings(
            valid_bootstrap(),
            (
                row(registry.resolve("manage.review.interval_s"), "21600"),
                row(registry.resolve("manage.review.max_per_day"), "12"),
            ),
        )
    )
    assert (baseline.review_interval_ns, baseline.review_max_per_day) == (14400 * NS_PER_S, 24)
    assert (selected.review_interval_ns, selected.review_max_per_day) == (21600 * NS_PER_S, 12)
    assert selected.parameter_values == baseline.parameter_values
    assert selected.tradfi_weekend_hold == baseline.tradfi_weekend_hold
    assert selected.btc_shock_be == baseline.btc_shock_be


def _profile(*, weekend_hold: bool = True, btc_shock_be: bool = False) -> ExitProfile:
    selected = management_settings(
        _selected_settings(weekend_hold=weekend_hold, btc_shock_be=btc_shock_be)
    )
    result = entry_exit_profile(
        long_decision(),
        values=selected.parameter_values,
        tradfi_weekend_hold=selected.tradfi_weekend_hold,
        btc_shock_be=selected.btc_shock_be,
        fill_price=LONG_FILL,
        fill_quantity=QUANTITY,
        fill_side=PositionDirection.LONG,
        tradfi_session=True,
    )
    assert isinstance(result, ExitProfile)
    return result


def test_actual_supplied_settings_reach_the_original_actual_fill_profile() -> None:
    snapshot = _selected_settings()
    selected = management_settings(snapshot)
    assert tuple(value.name for value in selected.parameter_values) == MANAGE_SPEC_NAMES
    assert [value.value for value in selected.parameter_values] == [
        Decimal("1.7"),
        Decimal(900),
        Decimal("2.2"),
        Decimal("2.75"),
    ]
    profile = _profile()
    assert profile.entry_price == LONG_FILL
    assert profile.quantity == QUANTITY
    assert profile.entry_price != Decimal(long_decision().entry.price)
    assert profile.break_even.trigger_r == Decimal("1.7")
    assert (profile.trail.start_r, profile.trail.atr_multiple) == (Decimal("2.2"), Decimal("2.75"))
    assert profile.funding.lead_s == 900
    assert profile.session == SessionPolicy(pre_close_s=900, weekend_hold=True)
    assert profile.btc_shock_be is False
    assert selected.fixed_numbers is MANAGE_FIXED_NUMBERS
    assert selected.stop_interval_ns == 60 * NS_PER_S
    for name in selected.fixed_numbers:
        with pytest.raises(ConfigError) as absent:
            default_registry().resolve(name)
        assert absent.value.kinds == {IssueKind.UNKNOWN_KEY}


def test_a_missing_snapshot_value_is_not_replaced_by_the_l0_default() -> None:
    registry = Registry(tuple(key for key in default_registry().keys if key.name != "manage.be_r"))
    snapshot = build_settings(valid_bootstrap(), registry=registry)
    with pytest.raises(ConfigError) as absent:
        management_settings(snapshot)
    assert absent.value.kinds == {IssueKind.MISSING_REQUIRED}


def test_weekend_flag_controls_only_the_frozen_weekend_session_policy() -> None:
    profile = _profile(weekend_hold=True)
    facts = make_facts(
        session_close_ns=FILL_NS + 900 * NS_PER_S,
        session_close_weekend=True,
        now_ns=FILL_NS,
    )
    assert not session_close_due(profile, facts)
    assert session_close_due(_profile(weekend_hold=False), facts)
    assert session_close_due(profile, replace(facts, session_close_weekend=False))
    later_settings = management_settings(build_settings(valid_bootstrap()))
    assert later_settings.tradfi_weekend_hold is False
    assert profile.session is not None
    assert profile.session.weekend_hold is True


def test_btc_flag_controls_the_frozen_rule_without_changing_the_observed_shock() -> None:
    disabled = _profile(btc_shock_be=False)
    enabled = _profile(btc_shock_be=True)
    mark = LONG_FILL + (LONG_FILL - disabled.stop)
    facts = make_facts(mark=mark, btc_shock_down=True, cluster_longs=2)
    state = trail_placed(start_state(disabled, fill_ns=FILL_NS))
    off = decide_manage(disabled, state, facts, make_filters())
    on = decide_manage(enabled, state, facts, make_filters())
    assert off.is_hold
    assert [step.reason for step in on.steps] == [ManageReason.BTC_SHOCK_TIGHTEN]
    assert facts.btc_shock_down is True
    drift = decide_manage(disabled, state, replace(facts, cluster_cap_drift=True), make_filters())
    assert ManageReason.CLUSTER_DRIFT_TIGHTEN in {step.reason for step in drift.steps}
    ordinary = decide_manage(
        disabled,
        state,
        replace(facts, mark=LONG_FILL + 2 * (LONG_FILL - disabled.stop)),
        make_filters(),
    )
    assert ManageReason.BREAK_EVEN in {step.reason for step in ordinary.steps}
    assert all(step.action is not ManageAction.CLOSE for step in on.steps)


def test_only_the_new_true_flag_is_omitted_from_the_original_profile_wire() -> None:
    legacy: dict[str, object] = {
        "side": "LONG",
        "entry_price": "100.00",
        "stop": "98.00",
        "quantity": "10.000",
        "take_profits": [],
        "break_even": {"trigger_r": "1"},
        "trail": {"start_r": "1.5", "atr_multiple": "3", "exchange_trail": True},
        "time_stop": {
            "hard_hold_ns": 14_400_000_000_000,
            "soft_fraction": "0.5",
            "soft_mfe_r": "0.5",
            "expiry_close_ns": None,
        },
        "funding": {"lead_s": 600, "close_fraction": "0.10", "hard_fraction": "0.25"},
        "session": None,
    }
    adapter = TypeAdapter(ExitProfile)
    original = canonical_bytes(legacy)
    assert canonical_bytes(adapter.dump_python(make_profile(), mode="json")) == original
    restored = adapter.validate_json(original, strict=True)
    assert restored.btc_shock_be is True
    assert canonical_bytes(adapter.dump_python(restored, mode="json")) == original
    original_false = canonical_bytes({**legacy, "btc_shock_be": False})
    held = adapter.validate_json(original_false, strict=True)
    assert held.btc_shock_be is False
    assert canonical_bytes(adapter.dump_python(held, mode="json")) == original_false
    for invalid in ("false", 0, None):
        with pytest.raises(ValidationError):
            adapter.validate_json(canonical_bytes({**legacy, "btc_shock_be": invalid}), strict=True)


def test_false_flag_and_weekend_policy_survive_actual_core_full_and_reopen(tmp_path: Path) -> None:
    """Real Core codec/Writer control, using the existing declared known-entry fixture."""

    async def scenario() -> None:
        selected = management_settings(_selected_settings())
        original = _reduction_trade()
        profile = replace(
            original.profile,
            break_even=break_even_spec(selected.parameter_values),
            trail=trail_spec(
                selected.parameter_values, exchange_trail=original.profile.trail.exchange_trail
            ),
            funding=funding_policy(selected.parameter_values),
            btc_shock_be=selected.btc_shock_be,
            session=SessionPolicy(pre_close_s=900, weekend_hold=selected.tradfi_weekend_hold),
        )
        trade = replace(original, profile=profile)
        journal, owner = await _core(tmp_path)
        try:
            deadline = _deadline(owner)
            manager = _manager(journal, _KnownEntryPort(journal, deadline))
            opened = await manager.open(trade, journal_deadline_ns=deadline)
            assert opened.trade.profile.btc_shock_be is False
            assert b'"btc_shock_be":false' in management_record_bytes(opened)
        finally:
            await owner.close()
        reopened, current = await _core(tmp_path)
        try:
            deadline = _deadline(current)
            manager = _manager(reopened, _KnownEntryPort(reopened, deadline))
            restored = await reopened.load_async(trade.trade_ref, deadline_ns=deadline)
            assert restored == opened
            assert restored is not None
            assert restored.trade.profile.btc_shock_be is False
            assert restored.trade.profile.session == profile.session
            changed = replace(trade, profile=replace(profile, btc_shock_be=True))
            with pytest.raises(ValueError, match="different frozen entry profile"):
                await manager.open(changed, journal_deadline_ns=deadline)
        finally:
            await current.close()

    asyncio.run(scenario())
