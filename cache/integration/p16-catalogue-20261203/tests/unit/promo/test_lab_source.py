"""Original Core FULL LAB publications consumed without research/forward-book conflation.

Only P12's pure controlled trial inputs are reused. This module registers no migration
fixture: the preview's real Core registry already contains migrations 6, 7 and 9.
No controlled publication here is an actual research or phase-acceptance result.
"""

from collections.abc import Iterator
from dataclasses import replace
from decimal import Decimal
from pathlib import Path

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.lab.test_lab_gate import PROMO
from tests.unit.lab.test_lab_ledger import delivery, jobs, policy, registration
from trader.learn.promote.lab_source import LabSourceContext, LabSourceError, load_lab_gate
from trader.learn.promote.models import PromotionInput, SourceDocument, SourceKind, SourceReference
from trader.store import core_database_settings
from trader.store.repos.lab import LabRepository, RegisteredBatch
from trader.store.repos.lab_gate import LabGateRepository, StoredLabGateReport
from trader.store.writer_thread import WriterThread
from trader_domain import lab_gate, lab_stats
from trader_domain.clock import ManualClock
from trader_domain.lab_gate import LabGateLimits, LabPromoValues
from trader_domain.lab_gate_report import (
    LabGateBindings,
    LabGateOrigin,
    LabGatePolicySnapshot,
    LabGateQuality,
)
from trader_domain.lab_ledger import FailedTrial, TrialDelivery
from trader_domain.lab_spec import JobSpec
from trader_domain.latency_model import Profile
from trader_domain.promo_criteria import Gate
from trader_domain.promo_desk import EvaluationTrigger
from trader_domain.risk_intent import RiskBook


@pytest.fixture
def owner(tmp_path: Path) -> Iterator[WriterThread]:
    writer = WriterThread(
        core_database_settings(tmp_path, busy_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS),
        ManualClock(10_000),
    )
    try:
        yield writer
    finally:
        writer.close()


def _publisher(owner: WriterThread) -> LabGateRepository:
    return LabGateRepository(
        owner,
        max_origin_records=64,
        max_origin_bytes=262_144,
        max_payload_bytes=262_144,
        max_audit_rows=64,
    )


def _publish(
    owner: WriterThread, *, missing: bool = False, failed: bool = False
) -> tuple[StoredLabGateReport, LabSourceContext]:
    lab = LabRepository(owner)
    batch = lab.register(
        RegisteredBatch(
            registration=registration(),
            jobs=jobs(),
            policy=policy(),
            deadline_utc_ns=9_000_000_000_000_000_000,
        )
    )
    first, second = batch.jobs
    lab.ingest(
        batch.batch_id,
        (delivery(first), FailedTrial(job=second, outcome="FAILED", reason="controlled failure")),
    )
    trial = second if failed else first
    original = lab.origin_for(batch.batch_id, trial.trial_ref, max_records=64, max_bytes=262_144)
    origin = LabGateOrigin(
        batch_id=batch.batch_id,
        trial_ref=trial.trial_ref,
        event_id=original.event_id,
        ingest_audit_sequence=original.ingest_audit.sequence,
        ingest_audit_hash=original.ingest_audit.row_hash,
        ingested_utc_ns=original.ingested_utc_ns,
        job=original.outcome.job,
        seal=original.outcome.seal if isinstance(original.outcome, TrialDelivery) else None,
    )
    context = LabSourceContext(trial.experiment.rule_spec_sha256, "e" * 64, origin)
    bindings = (
        LabGateBindings()
        if missing
        else LabGateBindings(
            window=trial.experiment.window,
            as_of_ns=10_000,
            available_utc_ns=10_000,
            matured_utc_ns=10_000,
            quality=LabGateQuality.COMPLETE,
            candidate_version="strategy@v1.0#01234567",
            candidate_spec_sha256=trial.experiment.rule_spec_sha256,
            niche_ref="niche:one",
            champion_version="champion@v1.0#89abcdef",
            champion_spec_sha256="b" * 64,
            cost_profile=Profile.STRESS,
            stress_cost_multiplier=Decimal(2),
            calibration_ref="controlled:calibration",
            units_ref="net-R",
            calendar_ref="UTC",
            sampling_ref="original-trial-sample",
            dataset_s8_ref="controlled:dataset-s8",
        )
    )
    stored = _publisher(owner).publish_trial(
        batch.batch_id,
        trial.trial_ref,
        LabGatePolicySnapshot(
            promo=LabPromoValues(**PROMO),
            limits=LabGateLimits(max_drawdown_fraction=Decimal("0.10")),
            policy_ref="policy:one",
            policy_sha256="e" * 64,
            evaluator_ref="controlled:original-evaluator",
        ),
        bindings,
    )
    return stored, context


def _document(owner: WriterThread, stored: StoredLabGateReport) -> SourceDocument:
    rows = owner.call(
        lambda writer: writer.query(
            "SELECT action,actor,payload_json,payload_hash FROM audit_log WHERE seq=?",
            (stored.audit.sequence,),
        )
    )
    action, actor, payload, digest = rows[0]
    assert type(action) is str
    assert type(actor) is str
    assert type(payload) is str
    assert type(digest) is str
    return SourceDocument(
        reference=SourceReference(
            kind=SourceKind.LAB_GATE,
            artifact_id=stored.document.artifact_id,
            audit_sequence=stored.audit.sequence,
            payload_sha256=digest,
        ),
        action=action,
        actor=actor,
        payload_json=payload,
    )


def _request(source: SourceDocument) -> PromotionInput:
    # This separate forward family deliberately has one strategy, while LAB has two trials.
    family = SourceReference(
        kind=SourceKind.FAMILY,
        artifact_id="forward-family:one",
        audit_sequence=1,
        payload_sha256="f" * 64,
    )
    return PromotionInput(
        version_id="strategy@v1.0#01234567",
        niche_id="niche:one",
        trigger=EvaluationTrigger.EVAL_INTERVAL,
        gate=Gate.LAB_TO_PAPER,
        policy_ref="policy:one",
        recorded_ns=10_001,
        family_id="forward-family:one",
        candidate_ids=("strategy@v1.0#01234567",),
        sources=(family, source.reference),
    )


def test_actual_publisher_report_scope_and_all_research_trials_survive_consumption(
    owner: WriterThread,
) -> None:
    stored, context = _publish(owner)
    source = _document(owner, stored)
    loaded = load_lab_gate(source, _request(source), context)
    assert loaded.status == stored.document.status
    assert loaded.gate_result == stored.document.gate_result
    assert loaded.report == stored.document.snapshot.core_report
    assert loaded.origin == context.origin
    assert loaded.reference == source.reference
    batch = RegisteredBatch.from_bytes(loaded.registered_batch_json.encode("ascii"))
    assert tuple(job.trial_ref for job in batch.jobs) == ("trial-0001", "trial-0002")
    assert loaded.origin.batch_id == batch.batch_id
    assert loaded.origin.batch_id != "forward-family:one"
    assert loaded.scope == context.origin.job.context
    assert loaded.scope.hypothetical is True
    assert loaded.scope.book is RiskBook.BACKTEST


@pytest.mark.parametrize(("missing", "failed"), [(True, False), (False, True)])
def test_missing_bindings_or_failed_research_stay_original_unknown(
    owner: WriterThread, missing: bool, failed: bool
) -> None:
    stored, context = _publish(owner, missing=missing, failed=failed)
    source = _document(owner, stored)
    loaded = load_lab_gate(source, _request(source), context)
    assert loaded.status.value == "UNKNOWN"
    assert loaded.gate_result == stored.document.gate_result
    assert loaded.report == stored.document.snapshot.core_report
    if failed:
        assert loaded.report is None
        assert loaded.origin.seal is None


@pytest.mark.parametrize(
    ("changes", "expected"),
    [
        (
            {"version_id": "strategy@v1.1#01234567", "candidate_ids": ("strategy@v1.1#01234567",)},
            "LAB_GATE_VERSION_MISMATCH",
        ),
        ({"niche_id": "niche:other"}, "LAB_GATE_NICHE_MISMATCH"),
        ({"policy_ref": "policy:other"}, "LAB_GATE_POLICY_MISMATCH"),
        ({"recorded_ns": 9_999}, "LAB_GATE_SOURCE_NOT_AVAILABLE_AS_OF"),
    ],
)
def test_known_request_identity_or_future_as_of_mismatch_refuses(
    owner: WriterThread, changes: dict[str, object], expected: str
) -> None:
    stored, context = _publish(owner)
    source = _document(owner, stored)
    request = PromotionInput.model_validate({**dict(_request(source)), **changes}, strict=True)
    with pytest.raises(LabSourceError) as error:
        load_lab_gate(source, request, context)
    assert error.value.code == expected


@pytest.mark.parametrize(
    ("field", "value", "expected"),
    [
        ("candidate_spec_sha256", "c" * 64, "LAB_GATE_CANDIDATE_SPEC_MISMATCH"),
        ("policy_sha256", "f" * 64, "LAB_GATE_POLICY_HASH_MISMATCH"),
    ],
)
def test_known_original_spec_and_policy_hash_mismatches_refuse(
    owner: WriterThread, field: str, value: str, expected: str
) -> None:
    stored, context = _publish(owner)
    source = _document(owner, stored)
    changed = (
        replace(context, candidate_spec_sha256=value)
        if field == "candidate_spec_sha256"
        else replace(context, policy_sha256=value)
    )
    with pytest.raises(LabSourceError) as error:
        load_lab_gate(source, _request(source), changed)
    assert error.value.code == expected


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("batch_id", "f" * 64),
        ("trial_ref", "trial-other"),
        ("event_id", "event-other"),
        ("ingest_audit_sequence", 999),
        ("ingest_audit_hash", "0" * 64),
    ],
)
def test_exact_original_batch_trial_event_and_ingest_anchor_are_required(
    owner: WriterThread, field: str, value: str | int
) -> None:
    stored, context = _publish(owner)
    source = _document(owner, stored)
    # The mismatching expected source is external caller DATA, not a replacement artifact.
    values: dict[str, object] = {**dict(context.origin), field: value}
    if field == "trial_ref":
        values["job"] = JobSpec.model_validate(
            {**dict(context.origin.job), "trial_ref": value}, strict=True
        )
        values["seal"] = None
    changed = replace(context, origin=LabGateOrigin.model_validate(values, strict=True))
    with pytest.raises(LabSourceError) as error:
        load_lab_gate(source, _request(source), changed)
    assert error.value.code == "LAB_GATE_ORIGIN_MISMATCH"


def test_original_job_source_context_cannot_be_replaced_by_another_data_manifest(
    owner: WriterThread,
) -> None:
    stored, context = _publish(owner)
    source = _document(owner, stored)
    scope = type(context.origin.job.context).model_validate(
        {**dict(context.origin.job.context), "data_manifest_hash": "c" * 64}, strict=True
    )
    job = JobSpec.model_validate({**dict(context.origin.job), "context": scope}, strict=True)
    origin = LabGateOrigin.model_validate(
        {**dict(context.origin), "job": job, "seal": None}, strict=True
    )
    with pytest.raises(LabSourceError) as error:
        load_lab_gate(source, _request(source), replace(context, origin=origin))
    assert error.value.code == "LAB_GATE_ORIGIN_MISMATCH"


def test_consumption_does_not_repeat_original_gate_or_statistics(
    owner: WriterThread, monkeypatch: pytest.MonkeyPatch
) -> None:
    stored, context = _publish(owner)
    source = _document(owner, stored)

    def forbidden(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("original LAB result was reevaluated")

    monkeypatch.setattr(lab_gate, "evaluate", forbidden)
    monkeypatch.setattr(lab_stats, "raw_moments", forbidden)
    loaded = load_lab_gate(source, _request(source), context)
    assert loaded.gate_result == stored.document.gate_result
    assert loaded.report == stored.document.snapshot.core_report
