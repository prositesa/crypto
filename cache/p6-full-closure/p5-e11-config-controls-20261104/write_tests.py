from pathlib import Path
out=Path('C:/Users/NSDAA/CRYPTO/.cache/p6-full-closure/p5-e11-config-controls-20261104')
p=out/'files/tests/unit/config/test_e11_control_keys.py';p.parent.mkdir(parents=True,exist_ok=True);assert not p.exists()
p.write_bytes('''"""Actual E11 registry/schema custody; all row values are DATA, no execution authority."""

from typing import TYPE_CHECKING, Final

import pytest

from tests.unit.config.support import GOVERNOR, SYSTEM, row, valid_bootstrap
from trader.config import ConfigError, build_settings, default_registry
from trader.config.deferred import DEFERRED_KEYS
from trader.config.keys import (
    EXEC_REPORT_WAIT_MS,
    PHASE_5_CONTROL_KEYS,
    PHASE_5_REPORT_KEYS,
)
from trader.config.vocab import AiReach, KeyClass

if TYPE_CHECKING:
    from trader.config.rows import ActorRef

DEFAULTS: Final[dict[str, object]] = {
    "exec.intent.max_revisions": 3,
    "exec.settle_window_ms": 5000,
    "exec.indeterminate.recheck_ms": 1000,
    "exec.indeterminate.max_wait_s": 60,
    "exec.retry.entry_attempts": 0,
    "exec.retry.reduce_only_attempts": 3,
    "exec.retry.backoff_ms": (200, 400, 800),
    "exec.fault.unknown_trip_count": 3,
    "exec.fault.unknown_trip_window_s": 3600,
    "exec.manual.symbol_lock": True,
}


def test_existing_report_default_and_tuple_are_preserved_and_e11_is_single_definition() -> None:
    assert PHASE_5_REPORT_KEYS == (EXEC_REPORT_WAIT_MS,)
    assert EXEC_REPORT_WAIT_MS.default.value == 8000
    assert {key.name: key.default.value for key in PHASE_5_CONTROL_KEYS} == DEFAULTS
    assert not DEFAULTS.keys() & {key.name for key in DEFERRED_KEYS}
    deferred = {key.name: key.default for key in DEFERRED_KEYS}
    assert deferred["exec.http.write_timeout_ms"] == 10_000  # Separate E7/C-03 migration.


@pytest.mark.parametrize("name", tuple(DEFAULTS))
def test_original_documented_defaults_are_strictly_typed_h_never_ai(name: str) -> None:
    registry = default_registry()
    key = registry.resolve(name)
    value = DEFAULTS[name]
    assert sum(item.name == name for item in registry.keys) == 1
    assert key.cls is KeyClass.H
    assert type(key.default.value) is type(value)
    assert build_settings(valid_bootstrap(), []).get(key) == value
    rule = registry.rule_for(name)
    assert rule is not None
    assert rule.ai_reach is AiReach.NEVER
    with pytest.raises(ConfigError):
        registry.check_ai_read(name)
    with pytest.raises(ConfigError):
        registry.check_ai_write(name, tool="set_config", role="RISK_GOVERNOR")


@pytest.mark.parametrize(
    ("name", "wire", "expected"),
    [
        ("exec.intent.max_revisions", "0", 0),
        ("exec.settle_window_ms", "4000", 4000),
        ("exec.indeterminate.recheck_ms", "2000", 2000),
        ("exec.indeterminate.max_wait_s", "120", 120),
        ("exec.retry.entry_attempts", "0", 0),
        ("exec.retry.reduce_only_attempts", "0", 0),
        ("exec.retry.backoff_ms", "[100,200,300]", (100, 200, 300)),
        ("exec.fault.unknown_trip_count", "5", 5),
        ("exec.fault.unknown_trip_window_s", "7200", 7200),
        ("exec.manual.symbol_lock", "false", False),
    ],
)
def test_allowed_human_overrides_reach_actual_settings_without_coercion(
    name: str, wire: str, expected: object,
) -> None:
    key = default_registry().resolve(name)
    settings = build_settings(valid_bootstrap(), [row(key, wire)])
    assert settings.get(key) == expected
    assert type(settings.get(key)) is type(expected)


@pytest.mark.parametrize(
    ("name", "wire"),
    [
        ("exec.intent.max_revisions", "-1"),
        ("exec.intent.max_revisions", "true"),
        ("exec.settle_window_ms", "0"),
        ("exec.indeterminate.recheck_ms", '"1000"'),
        ("exec.indeterminate.max_wait_s", "1.0"),
        ("exec.retry.entry_attempts", "1"),
        ("exec.retry.entry_attempts", "false"),
        ("exec.retry.reduce_only_attempts", "-1"),
        ("exec.fault.unknown_trip_count", "0"),
        ("exec.fault.unknown_trip_window_s", "9007199254740992"),
        ("exec.manual.symbol_lock", "1"),
        ("exec.retry.backoff_ms", "[true,400,800]"),
        ("exec.retry.backoff_ms", "[200,1.0,800]"),
        ("exec.retry.backoff_ms", '[200,"400",800]'),
        ("exec.retry.backoff_ms", "[0,400,800]"),
        ("exec.retry.backoff_ms", "[-1,400,800]"),
        ("exec.retry.backoff_ms", "[200,400,9007199254740992]"),
        ("exec.retry.backoff_ms", "200"),
        ("exec.retry.backoff_ms", "null"),
    ],
)
def test_wrong_kinds_bounds_and_any_automatic_entry_retry_are_refused(name: str, wire: str) -> None:
    registry = default_registry()
    with pytest.raises(ConfigError):
        registry.parse_value(registry.resolve(name), wire)


@pytest.mark.parametrize("actor", [SYSTEM, GOVERNOR])
def test_manual_switch_accepts_only_human_rows_including_refusal_of_system(actor: ActorRef) -> None:
    key = default_registry().resolve("exec.manual.symbol_lock")
    rule = default_registry().rule_for(key.name)
    assert rule is not None
    assert rule.human_rows_only
    with pytest.raises(ConfigError):
        build_settings(valid_bootstrap(), [row(key, "false", actor=actor)])


@pytest.mark.parametrize(("settle", "protect", "allowed"), [(5000, 5000, True), (5001, 5000, False), (6000, 6000, True)])
def test_settlement_window_cannot_outlive_actual_configured_protection_deadline(
    settle: int, protect: int, *, allowed: bool,
) -> None:
    registry = default_registry()
    rows = [
        row(registry.resolve("exec.settle_window_ms"), str(settle)),
        row(registry.resolve("protect.verify_deadline_ms"), str(protect)),
    ]
    if allowed:
        settings = build_settings(valid_bootstrap(), rows)
        assert settings.values["exec.settle_window_ms"] == settle
        assert settings.values["protect.verify_deadline_ms"] == protect
    else:
        with pytest.raises(ConfigError):
            build_settings(valid_bootstrap(), rows)
'''.encode('utf-8'))
print('Focused actual registry/settings tests written; no imports/tests executed')
