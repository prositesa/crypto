"""Phase 9 exit evidence is a gate input, never a Settings default or acceptance row."""

import pytest

from tests.unit.config.support import valid_bootstrap
from trader.config import build_settings, keys
from trader.config.phase_gate import (
    evaluate_phase_exit,
    exit_names,
    live_lock_open,
    unmet_formal_exit_dependencies,
)


def test_phase9_registers_its_documented_checks_without_passing_an_empty_gate() -> None:
    expected = (
        "aal_scenarios_pass",
        "invented_decisions",
        *keys.COMMON_EXIT_NAMES,
    )
    assert exit_names(9) == expected
    missing = evaluate_phase_exit(9, {})
    assert missing.phase == 9
    assert not missing.passed
    assert missing.missing == expected
    assert missing.failed == ()
    assert missing.unexpected == ()


@pytest.mark.parametrize("name", ["aal_scenarios_pass", "invented_decisions"])
def test_each_documented_phase9_result_requires_an_actual_passed_boolean(name: str) -> None:
    results = dict.fromkeys(exit_names(9), True)
    del results[name]
    absent = evaluate_phase_exit(9, results)
    assert not absent.passed
    assert absent.missing == (name,)
    rejected = evaluate_phase_exit(9, {**results, name: False})
    assert not rejected.passed
    assert rejected.failed == (name,)


@pytest.mark.parametrize("name", ["aal_scenarios_pass", "invented_decisions"])
@pytest.mark.parametrize("value", ["all", 0, 1, None])
def test_raw_measurements_and_truthy_values_are_not_phase9_passed_results(
    name: str, value: object
) -> None:
    results: dict[str, object] = dict.fromkeys(exit_names(9), True)
    results[name] = value
    verdict = evaluate_phase_exit(9, results)
    assert not verdict.passed
    assert verdict.failed == (name,)


def test_only_the_complete_known_phase9_evidence_can_pass_without_opening_live() -> None:
    results = dict.fromkeys(exit_names(9), True)
    assert evaluate_phase_exit(9, results).passed
    extra = evaluate_phase_exit(9, {**results, "unexplained": True})
    assert not extra.passed
    assert extra.unexpected == ("unexplained",)
    assert unmet_formal_exit_dependencies(9, ()) == ()
    assert not live_lock_open((9,), keys.LIVE_LOCK_PHASE)


def test_phase9_registration_preserves_existing_phases_and_creates_no_settings_defaults() -> None:
    for phase, names in (
        (1, keys.PHASE_1_EXIT_NAMES),
        (4, keys.PHASE_4_EXIT_NAMES),
        (5, keys.PHASE_5_EXIT_NAMES),
    ):
        assert exit_names(phase) == (*names, *keys.COMMON_EXIT_NAMES)
    settings = build_settings(valid_bootstrap())
    assert not any(".exit." in name for name in settings.values)
