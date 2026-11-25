"""Actual Settings/ManualClock DATA: no socket, permission, approval or native-clock proof."""

from typing import cast

import pytest

from tests.unit.config.support import GOVERNOR, SYSTEM, row, valid_bootstrap
from trader.config import ConfigError, build_settings, default_registry
from trader.config.deferred import DEFERRED_KEYS
from trader.config.keys import (
    EXEC_GATE_READ_TIMEOUT_MS,
    EXEC_GATE_WRITE_TIMEOUT_MS,
    MAX_SAFE_INT,
    PHASE_5_GATE_KEYS,
)
from trader.config.settings import Settings
from trader.config.vocab import AiReach, KeyClass
from trader.sys.service.gate_timeouts import GateTimeoutRefusedError, GateTimeouts
from trader_domain.clock import NS_PER_MS, ManualClock


def test_documented_defaults_and_human_namespace_do_not_change_existing_report_wait() -> None:
    registry = default_registry()
    settings = build_settings(valid_bootstrap(), [])
    assert PHASE_5_GATE_KEYS == (EXEC_GATE_READ_TIMEOUT_MS, EXEC_GATE_WRITE_TIMEOUT_MS)
    observed_report = (
        settings.values["exec.report_wait_ms"]
        if "exec.report_wait_ms" in settings.values
        else next(item.default for item in DEFERRED_KEYS if item.name == "exec.report_wait_ms")
    )
    assert observed_report == 8000
    for key in PHASE_5_GATE_KEYS:
        assert settings.get(key) == 6000
        assert sum(item.name == key.name for item in registry.keys) == 1
        rule = registry.rule_for(key.name)
        assert rule is not None
        assert rule.prefix == "exec.gate."
        assert rule.cls is KeyClass.H
        assert rule.ai_reach is AiReach.NEVER
        assert rule.human_rows_only
        with pytest.raises(ConfigError):
            registry.check_ai_read(key.name)
        with pytest.raises(ConfigError):
            registry.check_ai_write(key.name, tool="set_config", role="RISK_GOVERNOR")
        for actor in (SYSTEM, GOVERNOR):
            with pytest.raises(ConfigError):
                build_settings(valid_bootstrap(), [row(key, "7000", actor=actor)])


def test_real_human_settings_and_same_clock_form_fresh_independent_deadlines() -> None:
    settings = build_settings(
        valid_bootstrap(),
        [row(EXEC_GATE_READ_TIMEOUT_MS, "1200"), row(EXEC_GATE_WRITE_TIMEOUT_MS, "9000")],
    )
    clock = ManualClock(0, start_monotonic_ns=17)
    owner = GateTimeouts.from_settings(settings, clock)
    assert owner.clock is clock
    clock.advance_ns(29)
    assert owner.read_deadline_ns() == 46 + 1200 * NS_PER_MS
    clock.advance_ns(31)
    assert owner.write_deadline_ns() == 77 + 9000 * NS_PER_MS
    clock.step_utc_ns(-1_000_000_000)
    assert owner.read_deadline_ns() == 77 + 1200 * NS_PER_MS


@pytest.mark.parametrize("wire", ["0", "-1", "true", "1.5", '"6000"', "null", "9007199254740992"])
def test_both_gate_keys_refuse_invalid_human_kinds_or_existing_integer_bound(wire: str) -> None:
    for key in PHASE_5_GATE_KEYS:
        with pytest.raises(ConfigError):
            build_settings(valid_bootstrap(), [row(key, wire)])


def test_native_maximum_registered_integer_uses_exact_arithmetic_without_truncation() -> None:
    settings = build_settings(
        valid_bootstrap(), [row(key, str(MAX_SAFE_INT)) for key in PHASE_5_GATE_KEYS]
    )
    clock = ManualClock(0, start_monotonic_ns=2**63 - 1)
    owner = GateTimeouts.from_settings(settings, clock)
    assert owner.read_deadline_ns() == 2**63 - 1 + MAX_SAFE_INT * NS_PER_MS
    assert owner.write_deadline_ns() == 2**63 - 1 + MAX_SAFE_INT * NS_PER_MS


@pytest.mark.parametrize("reading", [True, -1, 1.5])
def test_malformed_clock_data_never_creates_a_deadline(reading: object) -> None:
    settings = build_settings(valid_bootstrap(), [])
    clock = ManualClock(0, start_monotonic_ns=cast("int", reading))
    owner = GateTimeouts.from_settings(settings, clock)
    with pytest.raises(GateTimeoutRefusedError, match="GATE_CLOCK_REFUSED"):
        owner.read_deadline_ns()


class ReadingClockData(ManualClock):
    def __init__(self) -> None:
        super().__init__(0)
        self.reading = 100
        self.calls = 0

    def monotonic_ns(self) -> int:
        self.calls += 1
        return self.reading


def test_no_constructor_clock_stamp_one_read_per_deadline_and_shared_rollback_fence() -> None:
    clock = ReadingClockData()
    owner = GateTimeouts.from_settings(build_settings(valid_bootstrap(), []), clock)
    assert clock.calls == 0
    assert owner.read_deadline_ns() == 100 + 6000 * NS_PER_MS
    assert clock.calls == 1
    clock.reading = 99
    with pytest.raises(GateTimeoutRefusedError, match="GATE_CLOCK_REFUSED"):
        owner.write_deadline_ns()
    assert clock.calls == 2


def test_missing_or_unsafe_actual_settings_never_select_a_fallback() -> None:
    original = build_settings(valid_bootstrap(), [])
    for invalid in (False, 0, MAX_SAFE_INT + 1):
        settings = Settings(
            original.bootstrap,
            {**original.values, EXEC_GATE_READ_TIMEOUT_MS.name: invalid},
            original.versions,
        )
        with pytest.raises(GateTimeoutRefusedError, match="GATE_TIMEOUT_REFUSED"):
            GateTimeouts.from_settings(settings, ManualClock(0))
    missing = Settings(original.bootstrap, {}, original.versions)
    with pytest.raises(ConfigError):
        GateTimeouts.from_settings(missing, ManualClock(0))
