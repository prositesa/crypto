"""Native codec/loader DATA controls; fixture receipts assert no production owner authority."""

from dataclasses import replace
from decimal import Decimal
from typing import NoReturn

import pytest

from tests.unit.domain.test_first_live_evidence import forward_batch
from tests.unit.domain.test_first_live_evidence import source as native_source
from trader.adapters.paper.first_live import OriginalP16Gate
from trader.learn.promote.desk_sources import (
    ForwardStageEvidence,
    MissingOwner,
    OwnerReceipt,
    RegisteredStrategy,
)
from trader.learn.promote.first_live_source import (
    FirstLiveSourceContext,
    FirstLiveSourceError,
    load_first_live_source,
)
from trader.learn.promote.models import PromotionInput, SourceDocument, SourceKind, SourceReference
from trader_domain.canonical_json import canonical_bytes, canonical_sha256
from trader_domain.first_live_evidence import (
    FirstLiveEvidenceArtifact,
    FirstLiveEvidenceBatch,
    FirstLiveGateMeasurements,
    FirstLiveMode,
    FirstLiveSource,
)
from trader_domain.paper_readiness import ReadinessStatus
from trader_domain.paper_report import PaperReportBindings
from trader_domain.promo_criteria import Gate, GateEvidence
from trader_domain.promo_desk import EvaluationTrigger
from trader_domain.promo_stage import Stage


def artifact(batch: FirstLiveEvidenceBatch) -> FirstLiveEvidenceArtifact:
    mode = FirstLiveMode(batch.mode_interval.stage)
    return FirstLiveEvidenceArtifact(
        artifact_id="fixture:first-live",
        kind="OBSERVE_GATE_EVALUATED_V1"
        if mode is FirstLiveMode.OBSERVE
        else "SHADOW_GATE_EVALUATED_V1",
        version_id=batch.mode_interval.version_id,
        niche_id=batch.mode_interval.niche_id,
        mode=mode,
        requested_window=batch.window,
        stage_assignment=batch.mode_interval,
        batch=batch,
        evaluation=None if batch.missing else OriginalP16Gate().evaluate(batch),
    )


def case(
    original: FirstLiveEvidenceArtifact,
) -> tuple[SourceDocument, PromotionInput, FirstLiveSourceContext]:
    kind = SourceKind.OBSERVE if original.mode is FirstLiveMode.OBSERVE else SourceKind.SHADOW
    reference = SourceReference(
        kind=kind,
        artifact_id=original.artifact_id,
        audit_sequence=9,
        payload_sha256=canonical_sha256(original.payload()),
    )
    request = PromotionInput(
        version_id=original.version_id,
        niche_id=original.niche_id,
        trigger=EvaluationTrigger.STRATEGY_EVALUATION,
        gate=Gate.SHADOW_TO_CONTROLLED_LIVE,
        policy_ref="policy:one",
        recorded_ns=4000,
        family_id="family:one",
        candidate_ids=(original.version_id,),
        sources=(
            SourceReference(
                kind=SourceKind.FAMILY,
                artifact_id="family:one",
                audit_sequence=1,
                payload_sha256="1" * 64,
            ),
            reference,
        ),
    )
    registry = RegisteredStrategy(
        receipt=OwnerReceipt(
            SourceReference(
                kind=SourceKind.STRATEGY,
                artifact_id=original.version_id,
                audit_sequence=2,
                payload_sha256="2" * 64,
            ),
            500,
        ),
        version_id=original.version_id,
        niche_id=original.niche_id,
        lineage_ref="lineage:one",
        spec_sha256="2" * 64,
        initial_stage=Stage.LAB,
        registered_utc_ns=500,
        champion_ref=None,
        lab_reference=None,
        lab_origin=None,
        paper_reference=None,
    )
    return (
        SourceDocument(
            reference=reference,
            action=original.kind,
            actor="SYSTEM",
            payload_json=original.canonical_bytes().decode("ascii"),
        ),
        request,
        FirstLiveSourceContext(registry, "1" * 64, None, 3500),
    )


@pytest.mark.parametrize("mode", list(FirstLiveMode))
def test_original_evaluation_and_historical_assignment_are_read_without_regrading(
    mode: FirstLiveMode,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    original = artifact(forward_batch(mode))
    document, request, context = case(original)

    def forbidden(*_args: object, **_kwargs: object) -> NoReturn:
        pytest.fail("a read-only loader reran an original metric/gate")

    monkeypatch.setattr("trader_domain.promo_criteria.evaluate_gate", forbidden)
    monkeypatch.setattr("trader_domain.promo_gate.e_bh", forbidden)
    monkeypatch.setattr(OriginalP16Gate, "evaluate", forbidden)
    view = load_first_live_source(document, request, context)
    assert view.artifact.canonical_bytes() == original.canonical_bytes()
    assert view.evaluation == original.evaluation
    assert view.evaluation is view.artifact.evaluation
    assert view.status is ReadinessStatus.PASS
    assert isinstance(view.projection, ForwardStageEvidence)
    assert view.projection.receipt.reference is view.reference
    assert view.projection.receipt.observed_utc_ns == 3500  # Original audit UTC only.
    assert view.projection.lineage_ref == context.registry.lineage_ref
    assert view.projection.first_recorded_utc_ns == 2000
    assert view.projection.stage_entered_utc_ns == 1500
    assert view.projection.stage_assignment_ref == "prm_00000000000000000000000000"
    assert view.projection.fresh_n_eff == Decimal(1)
    assert view.projection.parallel_paper_basis == (
        view.projection.basis if mode is FirstLiveMode.SHADOW else None
    )


def test_unknown_owner_keeps_the_entire_native_artifact_without_fabricated_mode_or_cut() -> None:
    original = artifact(forward_batch(FirstLiveMode.OBSERVE))
    unknown = FirstLiveEvidenceArtifact.model_validate(
        {**dict(original), "stage_assignment": None, "batch": None, "evaluation": None}, strict=True
    )
    document, request, context = case(unknown)
    view = load_first_live_source(document, request, context)
    assert view.status is ReadinessStatus.UNKNOWN
    assert view.evaluation is None
    assert view.artifact.stage_assignment is None
    assert view.artifact.canonical_bytes() == unknown.canonical_bytes()
    assert isinstance(view.projection, MissingOwner)


def test_absent_actual_audit_utc_never_uses_request_window_or_stage_observed_time() -> None:
    original = artifact(forward_batch(FirstLiveMode.SHADOW))
    document, request, context = case(original)
    view = load_first_live_source(document, request, replace(context, source_recorded_utc_ns=None))
    assert view.status is ReadinessStatus.PASS  # Retain the producer's verdict as DATA.
    assert view.artifact.canonical_bytes() == original.canonical_bytes()
    assert isinstance(view.projection, MissingOwner)
    assert "original_audit_recorded_utc_ns" in view.missing_projection_fields


@pytest.mark.parametrize(
    "field", ["fill_model_version", "sampling_convention", "spec_sha256", "champion_state"]
)
def test_missing_comparison_or_binding_facts_preserve_native_status_but_do_not_invent_projection(
    field: str,
) -> None:
    batch = forward_batch(FirstLiveMode.SHADOW)
    changed = {**dict(batch.bindings), field: None}
    if field == "fill_model_version":
        changed["stress_2x"] = None
    bindings = PaperReportBindings.model_validate(changed, strict=True)
    assert batch.measurements is not None
    measurements = FirstLiveGateMeasurements.model_validate(
        {**dict(batch.measurements), "bindings": bindings}, strict=True
    )
    batch = FirstLiveEvidenceBatch.model_validate(
        {**dict(batch), "bindings": bindings, "measurements": measurements}, strict=True
    )
    original = artifact(batch)
    document, request, context = case(original)
    view = load_first_live_source(document, request, context)
    assert view.status is original.status
    assert isinstance(view.projection, MissingOwner)
    assert field in view.missing_projection_fields


@pytest.mark.parametrize(
    ("fresh", "thinned", "expected"),
    [(None, 1, Decimal(1)), (Decimal(2), 100, Decimal(2)), (None, None, None)],
)
def test_independent_count_is_native_and_never_raw_trades(
    fresh: Decimal | None, thinned: int | None, expected: Decimal | None
) -> None:
    batch = forward_batch(FirstLiveMode.SHADOW)
    assert batch.measurements is not None
    measurements = FirstLiveGateMeasurements.model_validate(
        {
            **dict(batch.measurements),
            "fresh_n_eff": fresh,
            "independently_thinned_count": thinned,
            "evidence": GateEvidence(1000, 1000, 1, 0),
        },
        strict=True,
    )
    batch = FirstLiveEvidenceBatch.model_validate(
        {**dict(batch), "measurements": measurements}, strict=True
    )
    original = artifact(batch)
    document, request, context = case(original)
    view = load_first_live_source(document, request, context)
    if expected is None:
        assert view.status is ReadinessStatus.UNKNOWN
        assert isinstance(view.projection, MissingOwner)
    else:
        assert isinstance(view.projection, ForwardStageEvidence)
        assert view.projection.fresh_n_eff == expected


def test_ordered_exclusions_remain_original_and_never_contribute_the_first_recorded_cut() -> None:
    batch = forward_batch(FirstLiveMode.SHADOW)
    excluded = native_source(FirstLiveMode.OBSERVE)
    before = FirstLiveSource.model_validate(
        {
            **dict(excluded),
            "disposition": "EXCLUDED",
            "reason": "BEFORE_STAGE",
            "recorded_ns": 1000,
        },
        strict=True,
    )
    after = FirstLiveSource.model_validate(
        {
            **dict(excluded),
            "disposition": "EXCLUDED",
            "reason": "QUALITY_FLAGGED",
            "recorded_ns": 2300,
            "available_utc_ns": 5000,
        },
        strict=True,
    )
    rows = (before, *batch.sources, after)
    assert batch.measurements is not None
    measurements = FirstLiveGateMeasurements.model_validate(
        {**dict(batch.measurements), "source_refs": tuple(row.source for row in rows)}, strict=True
    )
    batch = FirstLiveEvidenceBatch.model_validate(
        {**dict(batch), "sources": rows, "measurements": measurements}, strict=True
    )
    original = artifact(batch)
    document, request, context = case(original)
    view = load_first_live_source(document, request, context)
    assert view.artifact.batch is not None
    assert view.artifact.batch.sources == rows
    assert view.artifact.canonical_bytes() == original.canonical_bytes()
    assert isinstance(view.projection, ForwardStageEvidence)
    assert view.projection.first_recorded_utc_ns == 2000
    assert view.projection.parallel_paper_basis == view.projection.basis


@pytest.mark.parametrize(
    "mismatch",
    ["spec", "policy_hash", "champion", "lineage", "registry_version", "published_future"],
)
def test_known_current_registry_policy_champion_and_recording_mismatches_refuse(
    mismatch: str,
) -> None:
    document, request, context = case(artifact(forward_batch(FirstLiveMode.SHADOW)))
    if mismatch == "spec":
        context = replace(context, registry=replace(context.registry, spec_sha256="3" * 64))
    elif mismatch == "policy_hash":
        context = replace(context, policy_sha256="4" * 64)
    elif mismatch == "champion":
        context = replace(context, champion_ref="champion:one")
    elif mismatch == "lineage":
        context = replace(context, registry=replace(context.registry, lineage_ref="lineage:other"))
    elif mismatch == "registry_version":
        context = replace(
            context, registry=replace(context.registry, version_id="other@v1.0#abcdef01")
        )
    else:
        context = replace(context, source_recorded_utc_ns=4001)
    with pytest.raises(FirstLiveSourceError):
        load_first_live_source(document, request, context)


@pytest.mark.parametrize("mismatch", ["kind", "action", "artifact", "unrequested"])
def test_verified_source_coordinates_must_name_the_actual_requested_mode_artifact(
    mismatch: str,
) -> None:
    document, request, context = case(artifact(forward_batch(FirstLiveMode.SHADOW)))
    if mismatch == "action":
        document = SourceDocument.model_validate(
            {**dict(document), "action": "PAPER_GATE_EVALUATED_V1"}, strict=True
        )
    elif mismatch == "unrequested":
        request = request.model_copy(update={"sources": request.sources[:1]})
    else:
        reference = document.reference.model_copy(
            update={"kind": SourceKind.PAPER_GATE}
            if mismatch == "kind"
            else {"artifact_id": "fixture:other"}
        )
        document = SourceDocument.model_validate(
            {**dict(document), "reference": reference}, strict=True
        )
        request = request.model_copy(update={"sources": (*request.sources[:1], reference)})
    with pytest.raises(FirstLiveSourceError):
        load_first_live_source(document, request, context)


def test_native_failed_evaluation_is_retained_without_reclassifying_or_regrading() -> None:
    batch = forward_batch(FirstLiveMode.OBSERVE)
    assert batch.measurements is not None
    measurements = FirstLiveGateMeasurements.model_validate(
        {**dict(batch.measurements), "evidence": GateEvidence(1, 1000, 1, 1)}, strict=True
    )
    batch = FirstLiveEvidenceBatch.model_validate(
        {**dict(batch), "measurements": measurements}, strict=True
    )
    original = artifact(batch)
    assert original.status is ReadinessStatus.FAIL
    document, request, context = case(original)
    view = load_first_live_source(document, request, context)
    assert view.status is ReadinessStatus.FAIL
    assert view.evaluation == original.evaluation
    assert isinstance(view.projection, ForwardStageEvidence)
    assert view.projection.status is ReadinessStatus.FAIL


def test_registry_lineage_projection_preserves_missing_raw_supplier_field() -> None:
    batch = forward_batch(FirstLiveMode.SHADOW)
    row = batch.sources[0]
    assert row.paper is not None
    paper = row.paper.model_copy(update={"lineage_id": None})
    row = FirstLiveSource.model_validate({**dict(row), "paper": paper}, strict=True)
    batch = FirstLiveEvidenceBatch.model_validate({**dict(batch), "sources": (row,)}, strict=True)
    original = artifact(batch)
    document, request, context = case(original)
    view = load_first_live_source(document, request, context)
    assert isinstance(view.projection, ForwardStageEvidence)
    assert view.projection.lineage_ref == context.registry.lineage_ref
    assert view.artifact.batch is not None
    assert view.artifact.batch.sources[0].paper is not None
    assert view.artifact.batch.sources[0].paper.lineage_id is None


@pytest.mark.parametrize("invalid", ["at_stage_cut", "included_counterfactual"])
def test_native_codec_keeps_strict_stage_cut_and_parallel_paper_join_at_loader_boundary(
    invalid: str,
) -> None:
    original = artifact(forward_batch(FirstLiveMode.SHADOW))
    document, request, context = case(original)
    payload = original.payload()
    batch = payload["batch"]
    assert isinstance(batch, dict)
    rows = batch["sources"]
    assert isinstance(rows, list)
    row = rows[0]
    assert isinstance(row, dict)
    if invalid == "at_stage_cut":
        row["recorded_ns"] = 1500
        paper = row["paper"]
        assert isinstance(paper, dict)
        paper["recorded_ns"] = 1500
        expected = "recorded before/at its actual stage cut"
    else:
        row.update(
            kind="OBSERVE_COUNTERFACTUAL",
            original_intent=None,
            paper=None,
            paper_dispatch=None,
            paper_scope=None,
        )
        expected = "not SHADOW gate evidence"
    reference = document.reference.model_copy(update={"payload_sha256": canonical_sha256(payload)})
    document = SourceDocument(
        reference=reference,
        action=document.action,
        actor="SYSTEM",
        payload_json=canonical_bytes(payload).decode("ascii"),
    )
    request = request.model_copy(update={"sources": (*request.sources[:1], reference)})
    with pytest.raises(ValueError, match=expected):
        load_first_live_source(document, request, context)
