"""Start posture (D-14, D-15) and the phase gate: AR-P-01 exit checks and the software live lock."""

import itertools
import json
import re

import pytest
from hypothesis import given
from hypothesis import strategies as st

from tests.conftest import PROJECT_ROOT
from tests.unit.config.support import valid_bootstrap
from trader.config import ConfigError, IssueKind, build_settings
from trader.config import keys as k
from trader.config.phase_gate import evaluate_phase_exit, exit_names, live_lock_open
from trader.config.posture import (
    CODE_CONSTANTS,
    START_POSTURE,
    Posture,
    validate_posture,
    verify_start_posture,
)
from trader.config.vocab import REAL_MONEY_RUNGS, Rung


# --- posture --------------------------------------------------------------------------------
def test_the_only_posture_a_start_may_have_is_unauthorized_with_ceiling_shadow() -> None:
    posture = verify_start_posture(live_authorized=False, ceiling=Rung.SHADOW)
    assert posture == START_POSTURE
    assert (posture.live_authorized, posture.ceiling) == (False, Rung.SHADOW)


@pytest.mark.parametrize(
    ("authorized", "ceiling"),
    [
        (authorized, ceiling)
        for authorized, ceiling in itertools.product((False, True), Rung)
        if (authorized, ceiling) != (False, Rung.SHADOW)
    ],
)
def test_every_other_posture_refuses_the_start(authorized: bool, ceiling: Rung) -> None:
    with pytest.raises(ConfigError) as caught:
        verify_start_posture(live_authorized=authorized, ceiling=ceiling)
    assert caught.value.kinds == {IssueKind.CONTRADICTORY_MODE}


def test_authorization_never_survives_a_restart_even_when_it_is_self_consistent() -> None:
    """ "Authorized, real-money ceiling" is consistent in itself; a START still refuses it."""
    validate_posture(Posture(live_authorized=True, ceiling=Rung.FULL_LIVE))
    with pytest.raises(ConfigError) as caught:
        verify_start_posture(live_authorized=True, ceiling=Rung.FULL_LIVE)
    assert "never survives a restart" in str(caught.value)


@pytest.mark.parametrize("ceiling", sorted(REAL_MONEY_RUNGS))
def test_a_real_money_ceiling_without_authorization_is_a_contradiction(ceiling: Rung) -> None:
    with pytest.raises(ConfigError) as caught:
        validate_posture(Posture(live_authorized=False, ceiling=ceiling))
    assert caught.value.kinds == {IssueKind.CONTRADICTORY_MODE}


@pytest.mark.parametrize("ceiling", [r for r in Rung if r not in REAL_MONEY_RUNGS])
def test_authorization_with_a_ceiling_below_real_money_is_a_contradiction(ceiling: Rung) -> None:
    with pytest.raises(ConfigError):
        validate_posture(Posture(live_authorized=True, ceiling=ceiling))


def test_a_consistent_authorized_posture_is_valid_for_the_phase_that_grants_it() -> None:
    for ceiling in REAL_MONEY_RUNGS:
        validate_posture(Posture(live_authorized=True, ceiling=ceiling))


def test_the_first_run_stage_is_observe_and_is_not_a_real_money_rung() -> None:
    assert CODE_CONSTANTS.first_run_stage is Rung.OBSERVE
    assert CODE_CONSTANTS.first_run_stage not in REAL_MONEY_RUNGS
    assert CODE_CONSTANTS.ceiling_at_start not in REAL_MONEY_RUNGS


# --- phase gate: the exit checks of AR-P-01 ------------------------------------------------------
PHASE_1_RESULTS = {
    "vp07_recorded": True,
    "ar_vp01_pass": True,
    "vp08_pass": True,
    "boundary_test": True,
    "single_writer_test": True,
    "regression_green": True,
    "docs_updated": True,
    "user_approval": True,
}


def test_phase_1_has_the_five_exit_names_of_ar_p_01_and_the_three_common_ones() -> None:
    assert set(exit_names(1)) == set(PHASE_1_RESULTS)
    assert {
        "vp07_recorded",
        "ar_vp01_pass",
        "vp08_pass",
        "boundary_test",
        "single_writer_test",
    } <= set(exit_names(1))


def test_all_results_true_passes_phase_1() -> None:
    verdict = evaluate_phase_exit(1, PHASE_1_RESULTS)
    assert verdict.passed
    assert (verdict.missing, verdict.failed, verdict.unexpected) == ((), (), ())


PHASE_4_NAMES = (
    "invariants_green",
    "property_cases",
    "regression_green",
    "docs_updated",
    "user_approval",
)


def test_phase_4_registration_requires_evidence_and_does_not_record_acceptance() -> None:
    assert exit_names(4) == PHASE_4_NAMES
    absent = evaluate_phase_exit(4, {})
    assert not absent.passed
    assert absent.missing == PHASE_4_NAMES
    assert evaluate_phase_exit(4, dict.fromkeys(PHASE_4_NAMES, True)).passed


@pytest.mark.parametrize("name", PHASE_4_NAMES)
def test_no_phase_4_evidence_or_human_approval_can_be_omitted(name: str) -> None:
    results = dict.fromkeys(PHASE_4_NAMES, True)
    del results[name]
    verdict = evaluate_phase_exit(4, results)
    assert not verdict.passed
    assert verdict.missing == (name,)


def test_phase_4_example_count_is_evidence_for_a_result_not_a_truthy_gate_value() -> None:
    verdict = evaluate_phase_exit(
        4, {**dict.fromkeys(PHASE_4_NAMES, True), "property_cases": 10000}
    )
    assert not verdict.passed
    assert verdict.failed == ("property_cases",)


# --- Phase 5: AR-P-05 plus the Phase 5 plan's acceptance -------------------------------------
PHASE_5_AR_NAMES = (
    "duplicate_orders",
    "unprotected_after_recovery",
    "live_writes_enabled",
    "required_sim_contracts",
)
PHASE_5_NAMES = (
    *PHASE_5_AR_NAMES,
    "categorical_gate_refusals",
    "p_file_limits",
    "router_arm64_green",
    "container_checks_green",
    "hardening_h1_pass",
    "hardening_h2_pass",
    "hardening_h3_pass",
    "hardening_h4_pass",
    "hardening_h5_pass",
    "verifier_v_pass",
    "user_acceptance_checks",
    "regression_green",
    "docs_updated",
    "user_approval",
)
AR_P_05_ROW = "| AR-P-05 |"


def _ar_p_05_exit_cell() -> str:
    text = (PROJECT_ROOT / "docs" / "ARCHITECTURE.md").read_text(encoding="utf-8")
    rows = [line for line in text.splitlines() if line.startswith(AR_P_05_ROW)]
    assert len(rows) == 1
    return rows[0].rstrip().rstrip("|").rsplit("|", 1)[1]


def test_phase_5_registration_requires_evidence_and_does_not_record_acceptance() -> None:
    assert exit_names(5) == PHASE_5_NAMES
    absent = evaluate_phase_exit(5, {})
    assert not absent.passed
    assert absent.missing == PHASE_5_NAMES
    assert evaluate_phase_exit(5, dict.fromkeys(PHASE_5_NAMES, True)).passed


def test_phase_5_names_are_the_ar_p_05_exit_cell_in_order_then_the_plan_and_common_ones() -> None:
    """AR-P-05 is the owner of the first four names; the plan's acceptance adds, never removes."""
    cell = _ar_p_05_exit_cell()
    assert tuple(re.findall(r"`([a-z_]+)` =", cell)) == PHASE_5_AR_NAMES
    assert k.PHASE_5_AR_EXIT_NAMES == PHASE_5_AR_NAMES
    assert exit_names(5)[: len(PHASE_5_AR_NAMES)] == PHASE_5_AR_NAMES
    assert exit_names(5)[-len(k.COMMON_EXIT_NAMES) :] == k.COMMON_EXIT_NAMES
    assert len(set(exit_names(5))) == len(exit_names(5))
    assert [k.phase_exit_key_name(5, name) for name in exit_names(5)] == [
        f"phase.05.exit.{name}" for name in PHASE_5_NAMES
    ]


@pytest.mark.parametrize("name", PHASE_5_NAMES)
def test_no_phase_5_evidence_or_human_approval_can_be_omitted(name: str) -> None:
    results = dict.fromkeys(PHASE_5_NAMES, True)
    del results[name]
    verdict = evaluate_phase_exit(5, results)
    assert not verdict.passed
    assert verdict.missing == (name,)


@pytest.mark.parametrize("name", PHASE_5_NAMES)
def test_a_false_phase_5_result_fails_the_gate(name: str) -> None:
    verdict = evaluate_phase_exit(5, {**dict.fromkeys(PHASE_5_NAMES, True), name: False})
    assert not verdict.passed
    assert verdict.failed == (name,)


def test_phase_5_measured_values_are_evidence_not_a_passed_result() -> None:
    """Recording the measurement (0 duplicates, live writes false, a case count) instead of the
    check's result fails closed: only the boolean true passes, and false never reads as "off"."""
    measured: dict[str, object] = {
        "duplicate_orders": 0,
        "unprotected_after_recovery": 0,
        "live_writes_enabled": False,
        "required_sim_contracts": 87,
        "categorical_gate_refusals": 0,
    }
    verdict = evaluate_phase_exit(5, {**dict.fromkeys(PHASE_5_NAMES, True), **measured})
    assert not verdict.passed
    assert verdict.failed == tuple(name for name in PHASE_5_NAMES if name in measured)


def test_registering_phase_5_does_not_open_the_live_lock() -> None:
    """Phase 5 exit names are names only: passed rows for 1..5 are far from the lock (AR-D-04)."""
    assert not live_lock_open({1, 2, 3, 4, 5}, k.LIVE_LOCK_PHASE)
    assert k.REQUIRED_EXIT_RESULT is True


PHASE_5_REPORT = PROJECT_ROOT / "docs" / "evidence" / "phase-5" / "report.md"
PHASE_5_EVIDENCE = PHASE_5_REPORT.with_name("exit-evidence.json")
EXIT_ROW = re.compile(r"\| ([a-z0-9_]+) \| ([^|\n]+) \|")
# The approved 51-item closing amendment supersedes the old three-column
# AMENDMENT 5 narrative. The short report indexes the structured evidence;
# retained obligations remain explicit without claiming transferred P6 work.
AMENDMENT_5_SCOPE = {
    "hardening_h1_pass": ("hardening", ("hardening/financial", "approved mutations")),
    "hardening_h2_pass": ("hardening", ("real-child kill/recovery", "final scope")),
    "hardening_h3_pass": ("native_h3", ("keyed/OS/egress", "G06")),
    "hardening_h4_pass": ("hardening", ("D1-D7", "unchanged controls")),
    "hardening_h5_pass": ("hardening", ("Known mutations", "current coverage", "undefined roles")),
    "verifier_v_pass": (
        "root",
        ("Shared validator joins original whole", "no relabelled whole run"),
    ),
}


def _report_exit_rows() -> dict[str, str]:
    """The exact current two-column Exit rows table, without a format fallback."""
    text = PHASE_5_REPORT.read_text(encoding="utf-8")
    heading = "\n## Exit rows\n"
    assert text.count(heading) == 1
    section = text.split(heading, 1)[1].split("\n## ", 1)[0]
    table = [line for line in section.splitlines() if line.startswith("|")]
    assert table[:2] == [
        "| Exit key | Retained proof and final obligation |",
        "|---|---|",
    ]
    rows: dict[str, str] = {}
    for line in table[2:]:
        match = EXIT_ROW.fullmatch(line)
        assert match is not None, line
        assert match[1] not in rows
        rows[match[1]] = match[2].strip()
    return rows


def _report_exit_evidence() -> tuple[dict[str, object], dict[str, dict[str, object]]]:
    """The v1 authority's explicit obligations and formal flags, never component counts."""
    evidence: object = json.loads(PHASE_5_EVIDENCE.read_text(encoding="utf-8"))
    assert isinstance(evidence, dict)
    assert evidence["schema"] == "phase-exit-evidence/v1"
    assert evidence["phase"] == 5
    assert type(evidence["formal_phase_closed"]) is bool
    raw_rows: object = evidence["rows"]
    assert isinstance(raw_rows, list)
    rows: dict[str, dict[str, object]] = {}
    for row in raw_rows:
        assert isinstance(row, dict)
        required = {
            "key",
            "status",
            "established",
            "remaining",
            "evidence_group",
            "formal_phase_pass",
        }
        assert required <= set(row)
        assert set(row) <= required | {"current_receipt", "current_terminal"}
        for field in ("current_receipt", "current_terminal"):
            if field in row:
                _assert_evidence_reference(row[field])
        name = row["key"]
        assert isinstance(name, str)
        assert name not in rows
        for field in ("status", "established", "evidence_group"):
            assert isinstance(row[field], str)
            assert row[field].strip()
        assert isinstance(row["remaining"], str)
        assert type(row["formal_phase_pass"]) is bool
        if not row["formal_phase_pass"]:
            assert row["remaining"].strip()
        rows[name] = row
    return evidence, rows


def _assert_evidence_reference(reference: object) -> None:
    assert isinstance(reference, dict)
    assert set(reference) == {"path", "sha256"}
    assert isinstance(reference["path"], str)
    assert reference["path"].strip()
    assert isinstance(reference["sha256"], str)
    assert re.fullmatch(r"[0-9a-f]{64}", reference["sha256"])


def test_the_phase_5_report_lists_every_exit_name_in_registry_order() -> None:
    report = PHASE_5_REPORT.read_text(encoding="utf-8")
    evidence, rows = _report_exit_evidence()
    assert tuple(_report_exit_rows()) == tuple(rows) == exit_names(5) == PHASE_5_NAMES
    assert len(rows) == 18
    assert "machine-readable authority is `exit-evidence.json`" in report
    # A retained component GREEN/status/count is not a formal exit result.
    results = {name: row["formal_phase_pass"] for name, row in rows.items()}
    verdict = evaluate_phase_exit(5, results)
    closed = evidence["formal_phase_closed"]
    assert type(closed) is bool
    assert verdict.passed is closed
    status = "CLOSED" if closed else "OPEN"
    assert f"Status: **{status}**." in report


@pytest.mark.parametrize("name", sorted(AMENDMENT_5_SCOPE))
def test_the_report_carries_amendment_5_scope_for_hardening_and_the_verifier(name: str) -> None:
    """Retain the actual P5 scope under the approved closing amendment and its evidence."""
    obligation = _report_exit_rows()[name]
    evidence, rows = _report_exit_evidence()
    group, required = AMENDMENT_5_SCOPE[name]
    assert rows[name]["evidence_group"] == group
    for item in required:
        assert item in obligation
    groups = evidence["groups"]
    assert isinstance(groups, dict)
    references = groups[group]
    assert isinstance(references, list)
    assert references
    for reference in references:
        assert isinstance(reference, dict)
        assert isinstance(reference["path"], str)
        assert reference["path"].strip()
        assert isinstance(reference["sha256"], str)
        assert re.fullmatch(r"[0-9a-f]{64}", reference["sha256"])
    approved = evidence["approved_simplification"]
    assert isinstance(approved, dict)
    assert approved["id"] == "SIMPLIFY-P5-CLOSURE-20261127"
    assert approved["all_51_items_and_eight_recommended_answers"] is True


@pytest.mark.parametrize("name", sorted(PHASE_1_RESULTS))
def test_a_false_result_fails_the_gate(name: str) -> None:
    verdict = evaluate_phase_exit(1, {**PHASE_1_RESULTS, name: False})
    assert not verdict.passed
    assert verdict.failed == (name,)


@pytest.mark.parametrize("name", sorted(PHASE_1_RESULTS))
def test_a_missing_result_fails_the_gate(name: str) -> None:
    results = {key: value for key, value in PHASE_1_RESULTS.items() if key != name}
    verdict = evaluate_phase_exit(1, results)
    assert not verdict.passed
    assert verdict.missing == (name,)


@pytest.mark.parametrize("value", [1, "true", "True", None, 1.0, [True], "yes"])
def test_only_the_boolean_true_passes_never_a_truthy_stand_in(value: object) -> None:
    verdict = evaluate_phase_exit(1, {**PHASE_1_RESULTS, "vp08_pass": value})
    assert not verdict.passed
    assert verdict.failed == ("vp08_pass",)


def test_an_unexplained_result_name_fails_the_gate() -> None:
    verdict = evaluate_phase_exit(1, {**PHASE_1_RESULTS, "extra_check": True})
    assert not verdict.passed
    assert verdict.unexpected == ("extra_check",)


def test_no_results_at_all_fails_every_exit_check() -> None:
    verdict = evaluate_phase_exit(1, {})
    assert not verdict.passed
    assert set(verdict.missing) == set(PHASE_1_RESULTS)


@pytest.mark.parametrize("phase", [0, 2, 19, 20, 21, -1])
def test_a_phase_without_registered_exit_checks_cannot_be_evaluated(phase: int) -> None:
    with pytest.raises(ConfigError) as caught:
        evaluate_phase_exit(phase, PHASE_1_RESULTS)
    assert caught.value.kinds == {IssueKind.UNKNOWN_KEY}


def test_the_exit_names_are_the_documented_ones_in_order() -> None:
    five = [f"phase.01.exit.{name}" for name in k.PHASE_1_EXIT_NAMES]
    common = [f"phase.01.exit.{name}" for name in k.COMMON_EXIT_NAMES]
    assert [k.phase_exit_key_name(1, name) for name in exit_names(1)] == five + common
    assert len(five) == 5  # AR-P-01: vp07_recorded, ar_vp01_pass, vp08_pass, ...
    assert k.phase_exit_key_name(1, "x") == "phase.01.exit.x"
    assert k.phase_exit_key_name(12, "x") == "phase.12.exit.x"


def test_the_required_result_is_the_boolean_true_and_the_settings_do_not_decide_it() -> None:
    """SWSC-02: the requirement is a code constant; a fresh ``Settings`` neither holds nor changes
    it, so there is no configuration route to a passed gate."""
    assert k.REQUIRED_EXIT_RESULT is True
    settings = build_settings(valid_bootstrap())
    assert not [name for name in settings.values if ".exit." in name]
    # Every result False: the verdict is the same whatever the settings are.
    verdict = evaluate_phase_exit(1, dict.fromkeys(PHASE_1_RESULTS, False))
    assert not verdict.passed
    assert set(verdict.failed) == set(PHASE_1_RESULTS)


# --- the software live lock (AR-D-04, RD-Q-03) ---------------------------------------------------
ALL_19 = set(range(1, 20))


def test_the_lock_opens_only_with_a_passed_row_for_every_phase_1_to_19() -> None:
    assert live_lock_open(ALL_19, 19)
    assert live_lock_open(list(ALL_19), 19)
    assert live_lock_open(tuple(ALL_19), 19)
    assert live_lock_open(ALL_19 | {20, 21}, 19)


def test_an_empty_gate_table_keeps_the_lock_closed() -> None:
    assert not live_lock_open(set(), 19)


@pytest.mark.parametrize("missing", range(1, 20))
def test_one_missing_phase_keeps_the_lock_closed(missing: int) -> None:
    assert not live_lock_open(ALL_19 - {missing}, 19)


def test_phases_one_to_eighteen_are_not_enough() -> None:
    assert not live_lock_open(set(range(1, 19)), 19)


@pytest.mark.parametrize("requires", [-1, 0, 1, 5, 18, 21, 100])
def test_a_lock_height_below_the_decision_or_above_the_roadmap_never_opens(requires: int) -> None:
    assert not live_lock_open(set(range(1, 101)), requires)


def test_a_stricter_lock_needs_phase_20_as_well() -> None:
    assert not live_lock_open(ALL_19, 20)
    assert live_lock_open(ALL_19 | {20}, 20)


@given(st.sets(st.integers(min_value=-2, max_value=25)))
def test_the_lock_is_open_exactly_when_all_of_1_to_19_are_present(passed: set[int]) -> None:
    assert live_lock_open(passed, 19) == all(phase in passed for phase in range(1, 20))


# --- Phase 6: the existing eleven effective exit rows, followed by the unchanged common three ---
PHASE_6_NAMES = (
    "phase5_default_path_pass",
    "shared_203_206_prerequisites_pass",
    "schema_startup_binding_pass",
    "early_portal_security_reads_pass",
    "trade_market_streams_pass",
    "provider_mechanisms_pass",
    "version_cohort_schema_release_pass",
    "lockdown_violations",
    "selected_projects_reconciled",
    "final_train_integrated_acceptance_pass",
    "deployment_run_sync_pass",
    "regression_green",
    "docs_updated",
    "user_approval",
)


def test_phase_6_registration_requires_every_effective_exit_and_records_no_acceptance() -> None:
    assert exit_names(6) == PHASE_6_NAMES
    assert len(set(exit_names(6))) == 14
    absent = evaluate_phase_exit(6, {})
    assert not absent.passed
    assert absent.missing == PHASE_6_NAMES
    assert (absent.failed, absent.unexpected) == ((), ())
    assert evaluate_phase_exit(6, dict.fromkeys(PHASE_6_NAMES, True)).passed
    settings = build_settings(valid_bootstrap())
    assert not [name for name in settings.values if name.startswith("phase.06.exit.")]


@pytest.mark.parametrize("name", PHASE_6_NAMES)
def test_no_phase_6_evidence_or_existing_common_approval_can_be_omitted(name: str) -> None:
    results = dict.fromkeys(PHASE_6_NAMES, True)
    del results[name]
    verdict = evaluate_phase_exit(6, results)
    assert not verdict.passed
    assert verdict.missing == (name,)
    assert (verdict.failed, verdict.unexpected) == ((), ())


@pytest.mark.parametrize("name", PHASE_6_NAMES)
def test_a_false_phase_6_result_fails_the_gate(name: str) -> None:
    verdict = evaluate_phase_exit(6, {**dict.fromkeys(PHASE_6_NAMES, True), name: False})
    assert not verdict.passed
    assert verdict.failed == (name,)
    assert (verdict.missing, verdict.unexpected) == ((), ())


def test_phase_6_raw_zero_and_project_counts_are_evidence_not_passed_results() -> None:
    measured: dict[str, object] = {"lockdown_violations": 0, "selected_projects_reconciled": 17}
    verdict = evaluate_phase_exit(6, {**dict.fromkeys(PHASE_6_NAMES, True), **measured})
    assert not verdict.passed
    assert verdict.failed == ("lockdown_violations", "selected_projects_reconciled")
    assert (verdict.missing, verdict.unexpected) == ((), ())


@pytest.mark.parametrize("value", [0, 1, 0.0, 1.0, "true", None, [True], {"passed": True}])
def test_phase_6_lockdown_requires_a_boolean_result_not_a_metric_or_truthy_value(
    value: object,
) -> None:
    verdict = evaluate_phase_exit(
        6, {**dict.fromkeys(PHASE_6_NAMES, True), "lockdown_violations": value}
    )
    assert not verdict.passed
    assert verdict.failed == ("lockdown_violations",)


@pytest.mark.parametrize("name", ["auth_soak_days", "real_accounts_signed_in"])
def test_void_soak_or_deferred_account_results_are_not_phase_6_exit_names(name: str) -> None:
    verdict = evaluate_phase_exit(6, {**dict.fromkeys(PHASE_6_NAMES, True), name: True})
    assert not verdict.passed
    assert verdict.unexpected == (name,)
    assert (verdict.missing, verdict.failed) == ((), ())


def test_passing_phase_6_still_requires_every_phase_through_19_for_live() -> None:
    assert evaluate_phase_exit(6, dict.fromkeys(PHASE_6_NAMES, True)).passed
    assert not live_lock_open({6}, 19)
    assert not live_lock_open(set(range(1, 7)), 19)
    assert not live_lock_open(set(range(1, 20)) - {6}, 19)
    assert not live_lock_open(set(range(1, 20)) - {19}, 19)
    assert live_lock_open(set(range(1, 20)), 19)


# --- Phase 7: required result names, never prefilled acceptance -------------------------------
PHASE_7_NAMES = (
    "claude_parser_scenarios_green",
    "runner_scenarios_green",
    "os_no_tools_secrets_green",
    "genuine_mutations_green",
    "approved_tree_install_green",
    "install_restart_activation_rollback_green",
    "official_portal_account_canary_status_green",
    "router_native_container_green",
    "b12_claude_read_only_cycle_green",
    "regression_green",
    "docs_updated",
    "user_approval",
)


def test_phase_7_registers_exact_names_without_configuration_results() -> None:
    assert exit_names(7) == PHASE_7_NAMES
    assert PHASE_7_NAMES[:-3] == k.PHASE_7_EXIT_NAMES
    assert PHASE_7_NAMES[-3:] == k.COMMON_EXIT_NAMES
    assert not [name for name in build_settings(valid_bootstrap()).values if ".exit." in name]


def test_phase_7_requires_every_exact_boolean_result() -> None:
    assert evaluate_phase_exit(7, dict.fromkeys(PHASE_7_NAMES, True)).passed
    assert evaluate_phase_exit(7, {}).missing == PHASE_7_NAMES
    for name in PHASE_7_NAMES:
        for value in (False, 0, 1, "true", None):
            verdict = evaluate_phase_exit(7, {**dict.fromkeys(PHASE_7_NAMES, True), name: value})
            assert not verdict.passed
            assert verdict.failed == (name,)
    verdict = evaluate_phase_exit(7, {**dict.fromkeys(PHASE_7_NAMES, True), "canary_pass": True})
    assert not verdict.passed
    assert verdict.unexpected == ("canary_pass",)


def test_passing_phase_7_preserves_predecessors_and_the_live_lock() -> None:
    assert evaluate_phase_exit(7, dict.fromkeys(PHASE_7_NAMES, True)).passed
    assert not live_lock_open({7}, 19)
    assert not live_lock_open(set(range(1, 8)), 19)
    assert not live_lock_open(set(range(1, 20)) - {6}, 19)
    assert live_lock_open(set(range(1, 20)), 19)


PHASE_12_NAMES = (
    "leakage_flags",
    "rerun_hash_equal",
    "shell_equivalence",
    "sim_parity",
    "survivorship_gap",
    "trials_without_ledger_row",
    "crash_suite_complete",
    "mutation_survivors",
    "regression_green",
    "docs_updated",
    "user_approval",
)


def test_phase_12_registration_records_no_acceptance() -> None:
    assert exit_names(12) == PHASE_12_NAMES
    missing = evaluate_phase_exit(12, {})
    assert not missing.passed
    assert missing.missing == PHASE_12_NAMES
    assert evaluate_phase_exit(12, dict.fromkeys(PHASE_12_NAMES, True)).passed


@pytest.mark.parametrize("name", PHASE_12_NAMES)
def test_phase_12_each_missing_or_nonboolean_fact_refuses(name: str) -> None:
    for wrong in (False, 1, None):
        facts: dict[str, object] = dict.fromkeys(PHASE_12_NAMES, True)
        facts[name] = wrong
        assert not evaluate_phase_exit(12, facts).passed
    absent = dict.fromkeys((key for key in PHASE_12_NAMES if key != name), True)
    assert not evaluate_phase_exit(12, absent).passed


PHASE_14_NAMES = (
    "autopsy_coverage",
    "live_parameter_write_paths_outside_adapt_activator",
    "adapt_rows_to_class_h_or_c",
    "adapt_upward_without_gate",
    "regression_green",
    "docs_updated",
    "user_approval",
)


def test_phase_14_registration_records_no_acceptance() -> None:
    assert exit_names(14) == PHASE_14_NAMES
    missing = evaluate_phase_exit(14, {})
    assert not missing.passed
    assert missing.missing == PHASE_14_NAMES
    assert evaluate_phase_exit(14, dict.fromkeys(PHASE_14_NAMES, True)).passed


@pytest.mark.parametrize("name", PHASE_14_NAMES)
def test_phase_14_each_missing_or_nonboolean_result_refuses(name: str) -> None:
    for wrong in (False, 1, None):
        facts: dict[str, object] = dict.fromkeys(PHASE_14_NAMES, True)
        facts[name] = wrong
        assert not evaluate_phase_exit(14, facts).passed
    absent = dict.fromkeys((key for key in PHASE_14_NAMES if key != name), True)
    assert not evaluate_phase_exit(14, absent).passed
