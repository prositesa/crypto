"""P19 registration offer; execution awaits adoption of the separate keys19 hunk.

The Boolean results below are synthetic unit inputs, never recorded acceptance.
Expected names are independent of the subject's constants and the mutable report.
"""

import pytest

from tests.unit.config.support import raw_row, valid_bootstrap
from trader.config import ConfigError, IssueKind, build_settings, default_registry, keys
from trader.config.phase_gate import (
    evaluate_phase_exit,
    exit_names,
    formal_exit_dependencies,
    live_lock_open,
    unmet_formal_exit_dependencies,
)

EXPECTED_PHASE_19_NAMES = (
    "data_volume_create_pass",
    "durability_failure_pass",
    "power_records_pass",
    "resume_protocol_pass",
    "supervisor_restart_pass",
    "snapshot_restore_pass",
    "guard_notice_pass",
    "kill_restart_coverage_pass",
    "portal_recovery_pass",
    "drill_pass_fraction",
    "selected_projects_reconciled",
    "final_train_integrated_acceptance_pass",
    "merge_release_sync_cleanup_pass",
    "regression_green",
    "docs_updated",
    "user_approval",
)


def _synthetic_results() -> dict[str, object]:
    return dict.fromkeys(EXPECTED_PHASE_19_NAMES, True)


def test_phase_19_registers_the_approved_closing_scope_and_unchanged_common_names() -> None:
    assert exit_names(19) == EXPECTED_PHASE_19_NAMES
    assert keys.COMMON_EXIT_NAMES == ("regression_green", "docs_updated", "user_approval")


def test_registration_supplies_no_passed_results() -> None:
    verdict = evaluate_phase_exit(19, {})
    assert not verdict.passed
    assert verdict.missing == EXPECTED_PHASE_19_NAMES
    assert (verdict.failed, verdict.unexpected) == ((), ())


def test_all_independently_supplied_boolean_results_can_satisfy_the_comparison() -> None:
    """This positive control supplies unit data only; no phase_gate row is written."""
    verdict = evaluate_phase_exit(19, _synthetic_results())
    assert verdict.passed
    assert (verdict.missing, verdict.failed, verdict.unexpected) == ((), (), ())


@pytest.mark.parametrize("name", EXPECTED_PHASE_19_NAMES)
def test_each_required_phase_19_or_common_result_must_be_present(name: str) -> None:
    results = _synthetic_results()
    del results[name]
    verdict = evaluate_phase_exit(19, results)
    assert not verdict.passed
    assert verdict.missing == (name,)
    assert (verdict.failed, verdict.unexpected) == ((), ())


@pytest.mark.parametrize("name", EXPECTED_PHASE_19_NAMES)
def test_each_false_phase_19_or_common_result_blocks_acceptance(name: str) -> None:
    verdict = evaluate_phase_exit(19, {**_synthetic_results(), name: False})
    assert not verdict.passed
    assert verdict.failed == (name,)
    assert (verdict.missing, verdict.unexpected) == ((), ())


@pytest.mark.parametrize(
    ("name", "measurement"),
    [
        ("drill_pass_fraction", 1.0),
        ("drill_pass_fraction", 1),
        ("drill_pass_fraction", 0),
        ("kill_restart_coverage_pass", 0),
        ("selected_projects_reconciled", 0),
        ("final_train_integrated_acceptance_pass", "PASS"),
        ("power_records_pass", None),
        ("resume_protocol_pass", {"passed": True}),
    ],
)
def test_measurements_or_status_data_never_replace_boolean_acceptance(
    name: str, measurement: object
) -> None:
    verdict = evaluate_phase_exit(19, {**_synthetic_results(), name: measurement})
    assert not verdict.passed
    assert verdict.failed == (name,)
    assert (verdict.missing, verdict.unexpected) == ((), ())


def test_an_unregistered_result_is_not_ignored_even_when_all_required_results_pass() -> None:
    verdict = evaluate_phase_exit(19, {**_synthetic_results(), "unregistered_evidence": True})
    assert not verdict.passed
    assert verdict.unexpected == ("unregistered_evidence",)
    assert (verdict.missing, verdict.failed) == ((), ())


def test_phase_19_results_have_no_configuration_values_or_defaults() -> None:
    settings = build_settings(valid_bootstrap())
    assert not [
        key.name for key in default_registry().keys if key.name.startswith("phase.19.exit.")
    ]
    for name in EXPECTED_PHASE_19_NAMES:
        assert f"phase.19.exit.{name}" not in settings.values
        assert f"phase.19.exit.{name}" not in settings.versions
    assert settings.start_posture.live_authorized is False


def test_a_configuration_row_cannot_manufacture_a_phase_19_passed_result() -> None:
    with pytest.raises(ConfigError) as caught:
        build_settings(valid_bootstrap(), [raw_row("phase.19.exit.drill_pass_fraction", "true")])
    assert caught.value.kinds == {IssueKind.UNKNOWN_KEY}


def test_phase_19_dependency_and_live_authority_remain_separate_from_registration() -> None:
    assert formal_exit_dependencies(19) == (5,)
    assert unmet_formal_exit_dependencies(19, ()) == (5,)
    assert unmet_formal_exit_dependencies(19, {5}) == ()
    assert not live_lock_open({19}, 19)
    assert not live_lock_open(set(range(1, 19)), 19)
    assert not live_lock_open(set(range(1, 20)) - {6}, 19)
    assert not live_lock_open(set(range(1, 20)), 18)
