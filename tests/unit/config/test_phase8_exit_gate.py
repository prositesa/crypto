"""P8 registration requires actual results and does not grant settings or LIVE authority."""

import pytest

from tests.unit.config.support import valid_bootstrap
from trader.config import build_settings, keys
from trader.config.phase_gate import evaluate_phase_exit, exit_names, live_lock_open

_NAMES = (*keys.PHASE_8_EXIT_NAMES, *keys.COMMON_EXIT_NAMES)


def test_registration_without_evidence_keeps_phase_8_open() -> None:
    verdict = evaluate_phase_exit(8, {})
    assert not verdict.passed
    assert verdict.missing == _NAMES
    assert verdict.failed == ()
    assert verdict.unexpected == ()
    assert len(exit_names(8)) == len(set(exit_names(8))) == 13


@pytest.mark.parametrize("name", _NAMES)
def test_each_required_result_including_common_approval_must_be_present(name: str) -> None:
    results = dict.fromkeys(_NAMES, True)
    del results[name]
    verdict = evaluate_phase_exit(8, results)
    assert not verdict.passed
    assert verdict.missing == (name,)
    assert verdict.failed == ()


@pytest.mark.parametrize("name", _NAMES)
def test_each_false_result_keeps_phase_8_open(name: str) -> None:
    verdict = evaluate_phase_exit(8, {**dict.fromkeys(_NAMES, True), name: False})
    assert not verdict.passed
    assert verdict.missing == ()
    assert verdict.failed == (name,)


@pytest.mark.parametrize("value", [0, 1, None, "true"])
def test_metrics_and_truthy_values_are_not_acceptance_results(value: object) -> None:
    name = "approved_tree_install_green"
    verdict = evaluate_phase_exit(8, {**dict.fromkeys(_NAMES, True), name: value})
    assert not verdict.passed
    assert verdict.failed == (name,)


def test_an_unregistered_extra_result_is_refused() -> None:
    verdict = evaluate_phase_exit(
        8, {**dict.fromkeys(_NAMES, True), "phase6_formally_closed": True}
    )
    assert not verdict.passed
    assert verdict.unexpected == ("phase6_formally_closed",)


def test_gate_metadata_does_not_create_settings_results_or_open_live() -> None:
    settings = build_settings(valid_bootstrap())
    assert not any(".exit." in name for name in settings.values)
    verdict = evaluate_phase_exit(8, dict.fromkeys(_NAMES, True))
    assert verdict.passed
    assert not live_lock_open({8}, keys.LIVE_LOCK_PHASE)
    all_required = set(range(1, keys.LIVE_LOCK_PHASE + 1))
    assert not live_lock_open(all_required - {8}, keys.LIVE_LOCK_PHASE)
    assert not live_lock_open(all_required - {6}, keys.LIVE_LOCK_PHASE)
