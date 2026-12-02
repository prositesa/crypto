"""Actual FULL Store gate artifacts retain their original report, origin and audit receipt."""

import hashlib
from decimal import Decimal
from pathlib import Path
from typing import Literal

import pytest
from pydantic import ValidationError

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.lab.test_lab_ledger import delivery
from tests.unit.store import test_lab as lab_fixtures
from trader.store import core_database_settings
from trader.store.audit_db import AuditContext, AuditHead, AuditLog
from trader.store.repos.base import RepositoryError
from trader.store.repos.lab import LabRepository, RegisteredBatch
from trader.store.repos.lab_gate import LabGateRepository
from trader.store.writer_thread import WriterThread
from trader_domain import lab_gate
from trader_domain.clock import ManualClock
from trader_domain.lab_gate import LabGateLimits, LabGateResult, LabPromoValues
from trader_domain.lab_gate_report import (
    LabChampionState,
    LabGateBindings,
    LabGatePolicySnapshot,
    LabGateQuality,
    LabGateStatus,
    decode_report,
)
from trader_domain.lab_ledger import FailedTrial, TrialDelivery
from trader_domain.lab_records import ReportRecord
from trader_domain.latency_model import Profile

BYTE_ALLOCATION = 1024 * 1024
ORIGIN_RECORD_ALLOCATION = 64
AUDIT_ROW_ALLOCATION = 64
AUDIT_GROWTH = 3
lab_migration = lab_fixtures.lab_migration
lab_owner = lab_fixtures.lab_owner


def repository(
    owner: WriterThread,
    *,
    max_payload_bytes: int = BYTE_ALLOCATION,
    max_audit_rows: int = AUDIT_ROW_ALLOCATION,
) -> LabGateRepository:
    return LabGateRepository(
        owner,
        max_origin_records=ORIGIN_RECORD_ALLOCATION,
        max_origin_bytes=BYTE_ALLOCATION,
        max_payload_bytes=max_payload_bytes,
        max_audit_rows=max_audit_rows,
    )


def committed(owner: WriterThread) -> tuple[LabRepository, RegisteredBatch]:
    lab = LabRepository(owner)
    registered = lab.register(lab_fixtures.batch())
    lab.ingest(registered.batch_id, lab_fixtures.outcomes())
    lab.stage(registered.batch_id, "DONE")
    lab.stage(registered.batch_id, "RETIRED")
    return lab, registered


def missing_policy() -> LabGatePolicySnapshot:
    return LabGatePolicySnapshot(
        promo=LabPromoValues(
            min_trades=None,
            min_n_eff=None,
            min_days=None,
            min_regimes=None,
            min_symbols=None,
            oos_lcb_min_r=None,
            wf_positive_fraction=None,
            wf_degradation=None,
            param_stability=None,
            dsr_family=None,
            dsr_global=None,
            pbo_max=None,
            mc_dd_p95_max=None,
            mc_p_mean_le0_max=None,
            baseline_p_max=None,
            concentration_symbol=None,
            concentration_day=None,
            concentration_regime=None,
            year_positive_fraction=None,
            gross_over_stress_cost_min=None,
        ),
        limits=LabGateLimits(max_drawdown_fraction=None),
        policy_ref="synthetic-policy-v1",
        policy_sha256="d" * 64,
        evaluator_ref="synthetic-evaluator-v1",
    )


def complete_policy() -> LabGatePolicySnapshot:
    return LabGatePolicySnapshot(
        promo=LabPromoValues(
            min_trades=1,
            min_n_eff=1,
            min_days=1,
            min_regimes=1,
            min_symbols=1,
            oos_lcb_min_r=Decimal("0.1"),
            wf_positive_fraction=Decimal("0.5"),
            wf_degradation=Decimal("0.5"),
            param_stability=Decimal("0.5"),
            dsr_family=Decimal("0.5"),
            dsr_global=Decimal("0.5"),
            pbo_max=Decimal("0.5"),
            mc_dd_p95_max=Decimal("0.2"),
            mc_p_mean_le0_max=Decimal("0.1"),
            baseline_p_max=Decimal("0.05"),
            concentration_symbol=Decimal("0.5"),
            concentration_day=Decimal("0.5"),
            concentration_regime=Decimal("0.5"),
            year_positive_fraction=Decimal("0.5"),
            gross_over_stress_cost_min=Decimal(2),
        ),
        limits=LabGateLimits(max_drawdown_fraction=Decimal("0.1")),
        policy_ref="synthetic-policy-complete",
        policy_sha256="e" * 64,
        evaluator_ref="synthetic-evaluator-v1",
    )


def complete_bindings(registered: RegisteredBatch, as_of: int) -> LabGateBindings:
    return LabGateBindings(
        window=registered.jobs[0].experiment.window,
        as_of_ns=as_of,
        available_utc_ns=as_of,
        matured_utc_ns=as_of,
        quality=LabGateQuality.COMPLETE,
        candidate_version="synthetic-candidate-v1",
        candidate_spec_sha256="a" * 64,
        niche_ref="synthetic-niche",
        champion_version="synthetic-champion-v1",
        champion_spec_sha256="b" * 64,
        cost_profile=Profile.STRESS,
        stress_cost_multiplier=Decimal(2),
        calibration_ref="synthetic-calibration",
        units_ref="synthetic-units",
        calendar_ref="synthetic-calendar",
        sampling_ref="synthetic-sampling",
        dataset_s8_ref="synthetic-dataset-s8",
    )


@pytest.fixture
def numerical_calls(
    monkeypatch: pytest.MonkeyPatch,
) -> list[tuple[ReportRecord, LabPromoValues, LabGateLimits]]:
    calls: list[tuple[ReportRecord, LabPromoValues, LabGateLimits]] = []
    original = lab_gate.evaluate

    def evaluate(
        report: ReportRecord, promo: LabPromoValues, limits: LabGateLimits
    ) -> LabGateResult:
        calls.append((report, promo, limits))
        return original(report, promo, limits)

    monkeypatch.setattr("trader.store.repos.lab_gate.lab_gate.evaluate", evaluate)
    return calls


def no_evaluation(
    _report: ReportRecord, _promo: LabPromoValues, _limits: LabGateLimits
) -> LabGateResult:
    raise AssertionError("an original stored gate or failed outcome must not be reevaluated")


def append_unrelated(owner: WriterThread) -> AuditHead:
    return owner.call(
        lambda writer: AuditLog(writer, owner.clock).append(
            "SYNTHETIC_OTHER_COMPONENT", {"value": "unrelated"}, AuditContext("SYSTEM", "test")
        )
    )


def test_original_core_report_origin_and_audit_receipt_survive_retirement_and_reopen(
    lab_owner: WriterThread,
    data_dir: Path,
    clock: ManualClock,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    lab, registered = committed(lab_owner)
    first = registered.jobs[0]
    origin = lab.origin_for(
        registered.batch_id,
        first.trial_ref,
        max_records=ORIGIN_RECORD_ALLOCATION,
        max_bytes=BYTE_ALLOCATION,
    )
    result = lab.get(registered.batch_id).result
    assert result is not None
    assert isinstance(origin.outcome, TrialDelivery)
    original_report = next(row for row in origin.outcome.records if isinstance(row, ReportRecord))
    assert result.reports[0] != original_report
    policy, bindings = missing_policy(), LabGateBindings()
    stored = repository(lab_owner).publish_trial(
        registered.batch_id, first.trial_ref, policy, bindings
    )
    snapshot = stored.document.snapshot
    assert snapshot.core_report == result.reports[0]
    assert snapshot.registered_batch_json == registered.canonical_bytes().decode("ascii")
    assert snapshot.origin.job == first
    assert snapshot.origin.seal == origin.outcome.seal
    assert snapshot.origin.event_id == origin.event_id
    assert snapshot.origin.ingest_audit_sequence == origin.ingest_audit.sequence
    assert snapshot.origin.ingest_audit_hash == origin.ingest_audit.row_hash
    assert snapshot.origin.ingested_utc_ns == origin.ingested_utc_ns
    assert stored.document.status is LabGateStatus.UNKNOWN
    rows = lab_owner.call(
        lambda writer: writer.query(
            "SELECT action,input_ref,payload_json,payload_hash,row_hash,ts_utc_ns "
            "FROM audit_log WHERE seq=?",
            (stored.audit.sequence,),
        )
    )
    assert len(rows) == 1
    action, input_ref, payload, payload_hash, row_hash, timestamp = rows[0]
    assert action == "LAB_GATE_EVALUATED_V1"
    assert input_ref == stored.document.input_ref
    assert payload == stored.document.canonical_bytes().decode("ascii")
    assert payload_hash == hashlib.sha256(stored.document.canonical_bytes()).hexdigest()
    assert stored.payload_sha256 == payload_hash
    assert stored.audit.row_hash == row_hash
    assert stored.published_utc_ns == timestamp
    clock.advance_ns(1)
    latest = append_unrelated(lab_owner)
    assert latest.sequence > stored.audit.sequence > origin.ingest_audit.sequence
    lab_owner.close()
    monkeypatch.setattr("trader.store.repos.lab_gate.lab_gate.evaluate", no_evaluation)
    reopened = WriterThread(
        core_database_settings(data_dir, busy_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS), clock
    )
    try:
        gates = repository(reopened)
        assert (
            gates.read_at(stored.audit.sequence, expected_artifact_id=stored.document.artifact_id)
            == stored
        )
        assert gates.publish_trial(registered.batch_id, first.trial_ref, policy, bindings) == stored
        assert LabRepository(reopened).get(registered.batch_id).stages == ("DONE", "RETIRED")
        assert reopened.call(lambda writer: AuditLog(writer, clock).head()) == latest
        refreshed = gates.publish_trial(
            registered.batch_id,
            first.trial_ref,
            policy,
            LabGateBindings(as_of_ns=clock.now_utc_ns()),
        )
        assert refreshed.document.evaluation_id == stored.document.evaluation_id
        assert refreshed.document.artifact_id != stored.document.artifact_id
        assert refreshed.document.gate_result == stored.document.gate_result
        assert gates.read_at(stored.audit.sequence) == stored
    finally:
        reopened.close()


def test_exact_retry_and_binding_refresh_reuse_original_numeric_gate_without_mutating_unknown(
    lab_owner: WriterThread,
    clock: ManualClock,
    numerical_calls: list[tuple[ReportRecord, LabPromoValues, LabGateLimits]],
) -> None:
    lab, registered = committed(lab_owner)
    gates, policy = repository(lab_owner), missing_policy()
    trial_ref = registered.jobs[0].trial_ref
    first = gates.publish_trial(registered.batch_id, trial_ref, policy, LabGateBindings())
    assert len(numerical_calls) == 1
    result = lab.get(registered.batch_id).result
    assert result is not None
    assert numerical_calls == [(result.reports[0], policy.promo, policy.limits)]
    head = lab_owner.call(lambda writer: AuditLog(writer, clock).head())
    assert gates.publish_trial(registered.batch_id, trial_ref, policy, LabGateBindings()) == first
    assert len(numerical_calls) == 1
    assert lab_owner.call(lambda writer: AuditLog(writer, clock).head()) == head
    refreshed = gates.publish_trial(
        registered.batch_id, trial_ref, policy, complete_bindings(registered, clock.now_utc_ns())
    )
    assert len(numerical_calls) == 1
    assert refreshed.document.evaluation_id == first.document.evaluation_id
    assert refreshed.document.artifact_id != first.document.artifact_id
    assert refreshed.document.input_ref != first.document.input_ref
    assert refreshed.document.gate_result == first.document.gate_result
    assert refreshed.audit.sequence > first.audit.sequence
    assert gates.read_at(first.audit.sequence) == first
    assert first.document.status is LabGateStatus.UNKNOWN


@pytest.mark.parametrize("change", ["policy", "evaluator"])
def test_changed_policy_or_evaluator_publishes_new_immutable_numerical_evaluation(
    lab_owner: WriterThread,
    numerical_calls: list[tuple[ReportRecord, LabPromoValues, LabGateLimits]],
    change: str,
) -> None:
    _, registered = committed(lab_owner)
    gates, policy, bindings = repository(lab_owner), missing_policy(), LabGateBindings()
    trial_ref = registered.jobs[0].trial_ref
    first = gates.publish_trial(registered.batch_id, trial_ref, policy, bindings)
    if change == "policy":
        updated = policy.model_copy(
            update={
                "promo": policy.promo.model_copy(update={"min_trades": 2}),
                "policy_ref": "synthetic-policy-v2",
                "policy_sha256": "f" * 64,
            }
        )
    else:
        updated = policy.model_copy(update={"evaluator_ref": "synthetic-evaluator-v2"})
    later = gates.publish_trial(registered.batch_id, trial_ref, updated, bindings)
    assert len(numerical_calls) == 2
    assert numerical_calls[-1][1:] == (updated.promo, updated.limits)
    assert later.document.evaluation_id != first.document.evaluation_id
    assert later.document.artifact_id != first.document.artifact_id
    assert later.document.snapshot.origin == first.document.snapshot.origin
    assert gates.read_at(first.audit.sequence) == first
    assert gates.publish_trial(registered.batch_id, trial_ref, updated, bindings) == later
    assert len(numerical_calls) == 2


@pytest.mark.parametrize("terminal", ["FAILED", "ABORTED"])
def test_failed_or_aborted_original_has_unknown_artifact_without_evaluation_after_reopen(
    lab_owner: WriterThread,
    data_dir: Path,
    clock: ManualClock,
    monkeypatch: pytest.MonkeyPatch,
    terminal: Literal["FAILED", "ABORTED"],
) -> None:
    lab = LabRepository(lab_owner)
    registered = lab.register(lab_fixtures.batch())
    first, second = registered.jobs
    failed = FailedTrial(job=second, outcome=terminal, reason="synthetic original worker failure")
    lab.ingest(registered.batch_id, (delivery(first), failed))
    lab.stage(registered.batch_id, "DONE")
    lab.stage(registered.batch_id, "RETIRED")
    origin = lab.origin_for(
        registered.batch_id, second.trial_ref, max_records=0, max_bytes=BYTE_ALLOCATION
    )
    monkeypatch.setattr("trader.store.repos.lab_gate.lab_gate.evaluate", no_evaluation)
    policy, bindings = missing_policy(), LabGateBindings()
    stored = repository(lab_owner).publish_trial(
        registered.batch_id, second.trial_ref, policy, bindings
    )
    assert stored.document.status is LabGateStatus.UNKNOWN
    assert stored.document.gate_result is None
    assert stored.document.snapshot.core_report is None
    assert stored.document.snapshot.origin.seal is None
    assert stored.document.snapshot.origin.event_id == origin.event_id
    lab_owner.close()
    reopened = WriterThread(
        core_database_settings(data_dir, busy_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS), clock
    )
    try:
        assert (
            repository(reopened).publish_trial(
                registered.batch_id, second.trial_ref, policy, bindings
            )
            == stored
        )
        assert (
            LabRepository(reopened)
            .origin_for(
                registered.batch_id, second.trial_ref, max_records=0, max_bytes=BYTE_ALLOCATION
            )
            .outcome
            == failed
        )
    finally:
        reopened.close()


def test_before_commit_failure_rolls_back_artifact_then_reopen_can_publish_once(
    lab_owner: WriterThread, data_dir: Path, clock: ManualClock
) -> None:
    _, registered = committed(lab_owner)
    before = lab_owner.call(lambda writer: AuditLog(writer, clock).head())

    def fail() -> None:
        raise RuntimeError("synthetic gate artifact rollback")

    with pytest.raises(RuntimeError, match="artifact rollback"):
        repository(lab_owner).publish_trial(
            registered.batch_id,
            registered.jobs[0].trial_ref,
            missing_policy(),
            LabGateBindings(),
            before_commit=fail,
        )
    assert lab_owner.call(lambda writer: AuditLog(writer, clock).head()) == before
    lab_owner.close()
    reopened = WriterThread(
        core_database_settings(data_dir, busy_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS), clock
    )
    try:
        assert reopened.call(
            lambda writer: writer.query(
                "SELECT COUNT(*) FROM audit_log WHERE action=?", ("LAB_GATE_EVALUATED_V1",)
            )
        ) == [(0,)]
        stored = repository(reopened).publish_trial(
            registered.batch_id, registered.jobs[0].trial_ref, missing_policy(), LabGateBindings()
        )
        assert stored.audit.sequence == before.sequence + 1
        assert repository(reopened).read_at(stored.audit.sequence) == stored
    finally:
        reopened.close()


def test_payload_bound_refuses_publication_and_read_without_partial_artifact(
    lab_owner: WriterThread, clock: ManualClock
) -> None:
    _, registered = committed(lab_owner)
    before = lab_owner.call(lambda writer: AuditLog(writer, clock).head())
    with pytest.raises(RepositoryError, match=r"^LAB_GATE_PAYLOAD_LIMIT$"):
        repository(lab_owner, max_payload_bytes=1).publish_trial(
            registered.batch_id, registered.jobs[0].trial_ref, missing_policy(), LabGateBindings()
        )
    assert lab_owner.call(lambda writer: AuditLog(writer, clock).head()) == before
    stored = repository(lab_owner).publish_trial(
        registered.batch_id, registered.jobs[0].trial_ref, missing_policy(), LabGateBindings()
    )
    with pytest.raises(RepositoryError, match=r"^LAB_GATE_PAYLOAD_LIMIT$"):
        repository(lab_owner, max_payload_bytes=len(stored.document.canonical_bytes()) - 1).read_at(
            stored.audit.sequence
        )
    assert repository(lab_owner).read_at(stored.audit.sequence) == stored


def test_search_bound_is_visible_before_evaluation_but_direct_sequence_read_survives_growth(
    lab_owner: WriterThread,
    clock: ManualClock,
    numerical_calls: list[tuple[ReportRecord, LabPromoValues, LabGateLimits]],
) -> None:
    _, registered = committed(lab_owner)
    policy, bindings = missing_policy(), LabGateBindings()
    stored = repository(lab_owner).publish_trial(
        registered.batch_id, registered.jobs[0].trial_ref, policy, bindings
    )
    for _ in range(AUDIT_GROWTH):
        append_unrelated(lab_owner)
    narrow = repository(lab_owner, max_audit_rows=1)
    before = lab_owner.call(lambda writer: AuditLog(writer, clock).head())
    assert len(numerical_calls) == 1
    with pytest.raises(RepositoryError, match=r"^LAB_GATE_SEARCH_LIMIT$"):
        narrow.publish_trial(registered.batch_id, registered.jobs[0].trial_ref, policy, bindings)
    origin_sequence = stored.document.snapshot.origin.ingest_audit_sequence
    admitted = repository(
        lab_owner,
        max_audit_rows=stored.audit.sequence - origin_sequence + 1,
    )
    assert (
        admitted.publish_trial(registered.batch_id, registered.jobs[0].trial_ref, policy, bindings)
        == stored
    )
    with pytest.raises(RepositoryError, match=r"^LAB_GATE_SEARCH_LIMIT$"):
        admitted.publish_trial(
            registered.batch_id,
            registered.jobs[0].trial_ref,
            policy,
            LabGateBindings(as_of_ns=clock.now_utc_ns()),
        )
    assert (
        narrow.read_at(stored.audit.sequence, expected_artifact_id=stored.document.artifact_id)
        == stored
    )
    assert len(numerical_calls) == 1
    assert lab_owner.call(lambda writer: AuditLog(writer, clock).head()) == before


@pytest.mark.parametrize(
    ("case", "expected"),
    [
        ("missing", LabGateStatus.UNKNOWN),
        ("unknown-quality", LabGateStatus.UNKNOWN),
        ("future-available", LabGateStatus.INSUFFICIENT_DATA),
        ("future-matured", LabGateStatus.INSUFFICIENT_DATA),
        ("future-window", LabGateStatus.INSUFFICIENT_DATA),
        ("incomplete-quality", LabGateStatus.INSUFFICIENT_DATA),
    ],
)
def test_missing_unknown_or_future_binding_facts_never_become_pass(
    lab_owner: WriterThread, clock: ManualClock, case: str, expected: LabGateStatus
) -> None:
    _, registered = committed(lab_owner)
    as_of = clock.now_utc_ns()
    bindings = complete_bindings(registered, as_of)
    before_window_end = registered.jobs[0].experiment.window.end_ns - 1
    changes: dict[str, dict[str, object]] = {
        "missing": {"candidate_version": None},
        "unknown-quality": {"quality": LabGateQuality.UNKNOWN},
        "future-available": {"available_utc_ns": as_of + 1},
        "future-matured": {"matured_utc_ns": as_of + 1},
        "future-window": {
            "as_of_ns": before_window_end,
            "available_utc_ns": before_window_end,
            "matured_utc_ns": before_window_end,
        },
        "incomplete-quality": {"quality": LabGateQuality.INCOMPLETE},
    }
    changed = bindings.model_copy(update=changes[case])
    stored = repository(lab_owner).publish_trial(
        registered.batch_id, registered.jobs[0].trial_ref, complete_policy(), changed
    )
    assert stored.document.status is expected
    assert stored.document.status is not LabGateStatus.PASS
    assert stored.document.gate_result is not None
    assert repository(lab_owner).read_at(stored.audit.sequence) == stored


@pytest.mark.parametrize(
    ("state", "version", "spec", "known"),
    [
        (LabChampionState.ABSENT, None, None, True),
        (LabChampionState.PRESENT, "synthetic-champion-v1", "b" * 64, True),
        (None, "synthetic-champion-v1", "b" * 64, True),
        (None, None, None, False),
        (None, "synthetic-champion-v1", None, False),
        (None, None, "b" * 64, False),
    ],
)
def test_known_champion_absence_or_presence_retains_original_numeric_gate(
    lab_owner: WriterThread,
    clock: ManualClock,
    state: LabChampionState | None,
    version: str | None,
    spec: str | None,
    known: bool,
) -> None:
    _, registered = committed(lab_owner)
    bindings = LabGateBindings.model_validate(
        {
            **complete_bindings(registered, clock.now_utc_ns()).model_dump(mode="python"),
            "champion_state": state,
            "champion_version": version,
            "champion_spec_sha256": spec,
        }
    )
    stored = repository(lab_owner).publish_trial(
        registered.batch_id, registered.jobs[0].trial_ref, complete_policy(), bindings
    )
    numeric = stored.document.gate_result
    assert numeric is not None
    if known:
        assert stored.document.status.value == numeric.verdict.value
        assert stored.document.status is not LabGateStatus.UNKNOWN
    else:
        assert stored.document.status is LabGateStatus.UNKNOWN
    assert repository(lab_owner).read_at(stored.audit.sequence) == stored


@pytest.mark.parametrize(
    ("state", "version", "spec"),
    [
        (LabChampionState.ABSENT, "synthetic-champion-v1", None),
        (LabChampionState.ABSENT, None, "b" * 64),
        (LabChampionState.ABSENT, "synthetic-champion-v1", "b" * 64),
        (LabChampionState.PRESENT, None, None),
        (LabChampionState.PRESENT, "synthetic-champion-v1", None),
        (LabChampionState.PRESENT, None, "b" * 64),
    ],
)
def test_explicit_champion_state_refuses_conflicting_or_incomplete_references(
    state: LabChampionState, version: str | None, spec: str | None
) -> None:
    with pytest.raises(ValidationError, match="champion"):
        LabGateBindings(champion_state=state, champion_version=version, champion_spec_sha256=spec)


@pytest.mark.parametrize("legacy_champion_known", [False, True])
def test_legacy_bytes_ids_and_retry_survive_reopen_then_known_absence_reuses_gate(
    lab_owner: WriterThread,
    data_dir: Path,
    clock: ManualClock,
    monkeypatch: pytest.MonkeyPatch,
    legacy_champion_known: bool,
) -> None:
    _, registered = committed(lab_owner)
    policy = complete_policy()
    legacy_bindings = complete_bindings(registered, clock.now_utc_ns())
    if not legacy_champion_known:
        legacy_bindings = LabGateBindings.model_validate(
            {
                **legacy_bindings.model_dump(mode="python"),
                "champion_version": None,
                "champion_spec_sha256": None,
            }
        )
    stored = repository(lab_owner).publish_trial(
        registered.batch_id, registered.jobs[0].trial_ref, policy, legacy_bindings
    )
    payload = lab_owner.call(
        lambda writer: writer.query(
            "SELECT payload_json FROM audit_log WHERE seq=?", (stored.audit.sequence,)
        )
    )[0][0]
    assert isinstance(payload, str)
    original_bytes = payload.encode("ascii")
    assert b'"champion_state":' not in original_bytes
    original_numeric = stored.document.gate_result
    assert original_numeric is not None
    expected_legacy_status = (
        LabGateStatus(original_numeric.verdict.value)
        if legacy_champion_known
        else LabGateStatus.UNKNOWN
    )
    assert stored.document.status is expected_legacy_status
    lab_owner.close()
    monkeypatch.setattr("trader.store.repos.lab_gate.lab_gate.evaluate", no_evaluation)
    reopened = WriterThread(
        core_database_settings(data_dir, busy_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS), clock
    )
    try:
        decoded = decode_report(original_bytes, max_bytes=BYTE_ALLOCATION)
        assert decoded.canonical_bytes() == original_bytes
        assert decoded.snapshot.bindings.champion_state is None
        assert (decoded.artifact_id, decoded.evaluation_id, decoded.input_ref, decoded.status) == (
            stored.document.artifact_id,
            stored.document.evaluation_id,
            stored.document.input_ref,
            expected_legacy_status,
        )
        gates = repository(reopened)
        assert (
            gates.publish_trial(
                registered.batch_id, registered.jobs[0].trial_ref, policy, legacy_bindings
            )
            == stored
        )
        known_absent = LabGateBindings.model_validate(
            {
                **legacy_bindings.model_dump(mode="python"),
                "champion_state": LabChampionState.ABSENT,
                "champion_version": None,
                "champion_spec_sha256": None,
            }
        )
        refreshed = gates.publish_trial(
            registered.batch_id, registered.jobs[0].trial_ref, policy, known_absent
        )
        numeric = refreshed.document.gate_result
        assert numeric is not None
        assert numeric == stored.document.gate_result
        assert refreshed.document.status.value == numeric.verdict.value
        assert refreshed.document.evaluation_id == decoded.evaluation_id
        assert refreshed.document.artifact_id != decoded.artifact_id
        assert b'"champion_state":"ABSENT"' in refreshed.document.canonical_bytes()
        assert gates.read_at(stored.audit.sequence).document.canonical_bytes() == original_bytes
    finally:
        reopened.close()
