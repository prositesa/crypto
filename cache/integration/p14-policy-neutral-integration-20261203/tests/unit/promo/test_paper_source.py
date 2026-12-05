"""P13 codec/measurement fixtures consumed as DATA, never synthetic publisher authority.

The source owner's native_artifact computes its verdict with the original PaperGate.
These controlled documents are not receipts of an actual supplier or audited publication.
Linux integration is UNRUN pending the ordinary P13 source merge and qualification.
"""

from dataclasses import replace
from decimal import Decimal

import pytest

from tests.unit.domain.test_paper_report import native_artifact, report_facts
from tests.unit.paper.test_report_publication import observation
from trader.learn.promote.models import PromotionInput, SourceDocument, SourceKind, SourceReference
from trader.learn.promote.paper_source import PaperSourceContext, PaperSourceError, load_paper_gate
from trader_domain import paper_gate, promo_gate
from trader_domain.paper_readiness import ReadinessStatus
from trader_domain.paper_report import (
    PaperFamilyMember,
    PaperGateArtifact,
    PaperGateMeasurements,
    PaperRegisteredFamily,
    PaperReportBindings,
    PaperReportSource,
    PaperReportWindow,
)
from trader_domain.promo_criteria import Gate
from trader_domain.promo_desk import EvaluationTrigger


def _included_sources() -> tuple[PaperReportSource, ...]:
    first = observation("first")
    second = type(first).model_validate(
        {**dict(observation("second", second=True)), "net_r": Decimal("1.25")}, strict=True
    )
    return tuple(
        PaperReportSource(
            observation=row, outcome_ref=row.trade_id, disposition="INCLUDED", reason=None
        )
        for row in (first, second)
    )


def _with_sources(
    artifact: PaperGateArtifact, sources: tuple[PaperReportSource, ...]
) -> PaperGateArtifact:
    assert artifact.measurements is not None
    measured = PaperGateMeasurements.model_validate(
        {**dict(artifact.measurements), "sources": sources}, strict=True
    )
    return PaperGateArtifact.model_validate(
        {**dict(artifact), "sources": sources, "measurements": measured}, strict=True
    )


def _artifact() -> PaperGateArtifact:
    return _with_sources(native_artifact(), _included_sources())


def _document(artifact: PaperGateArtifact) -> SourceDocument:
    return SourceDocument(
        reference=SourceReference(
            kind=SourceKind.PAPER_GATE,
            artifact_id=artifact.artifact_id,
            audit_sequence=2,
            payload_sha256=artifact.payload_sha256(),
        ),
        action="PAPER_GATE_EVALUATED_V1",
        actor="SYSTEM",
        payload_json=artifact.canonical_bytes().decode("ascii"),
    )


def _request(source: SourceDocument) -> PromotionInput:
    family = SourceReference(
        kind=SourceKind.FAMILY,
        artifact_id="family:original",
        audit_sequence=1,
        payload_sha256="f" * 64,
    )
    return PromotionInput(
        version_id="brk_vol@v1.2#9f3a1c22",
        niche_id="niche:one",
        trigger=EvaluationTrigger.EVAL_INTERVAL,
        gate=Gate.PAPER_TO_SHADOW,
        policy_ref="policy:one",
        recorded_ns=4_000,
        family_id="family:original",
        candidate_ids=("brk_vol@v1.2#9f3a1c22", "brk_vol@v1.3#9f3a1c22"),
        sources=(family, source.reference),
    )


def _context() -> PaperSourceContext:
    return PaperSourceContext("lineage:one", "1" * 64, None)


def test_original_pass_rows_and_later_evaluation_keep_the_same_data_without_new_stage() -> None:
    original = _artifact()
    source = _document(original)
    loaded = load_paper_gate(source, _request(source), _context())
    assert loaded.status.value == "PASS"
    assert loaded.artifact == original
    assert loaded.verdict == original.verdict
    assert loaded.reference == source.reference
    assert loaded.family is None  # ABSOLUTE PAPER is not the original e-BH FAMILY source.
    assert set(loaded.__dataclass_fields__) == {"reference", "artifact"}


@pytest.mark.parametrize(("e_value", "expected"), [(Decimal(0), "FAIL"), (None, "UNKNOWN")])
def test_original_fail_or_unknown_is_retained_without_fabricating_recording_evidence(
    e_value: Decimal | None, expected: str
) -> None:
    original = native_artifact(replace(report_facts(), e_value=e_value))
    source = _document(original)
    context = replace(_context(), last_demotion_ns=2_000)
    loaded = load_paper_gate(source, _request(source), context)
    assert loaded.status.value == expected
    assert loaded.verdict == original.verdict
    assert loaded.artifact.sources == ()


def test_a_pass_without_original_included_recording_rows_is_refused() -> None:
    source = _document(native_artifact())
    with pytest.raises(PaperSourceError) as error:
        load_paper_gate(source, _request(source), _context())
    assert error.value.code == "PAPER_GATE_INCLUDED_RECORDING_BINDING_REQUIRED"


@pytest.mark.parametrize("demotion", [2_000, 2_001])
def test_included_recording_at_or_before_demotion_is_refused(demotion: int) -> None:
    source = _document(_artifact())
    with pytest.raises(PaperSourceError) as error:
        load_paper_gate(source, _request(source), replace(_context(), last_demotion_ns=demotion))
    assert error.value.code == "PAPER_GATE_EVIDENCE_PRE_DEMOTION"


def test_window_start_at_demotion_and_older_excluded_rows_do_not_refuse_fresh_rows() -> None:
    original = _artifact()
    old = observation("old", unknown=True)
    excluded = PaperReportSource(
        observation=type(old).model_validate(
            {**dict(old), "recorded_ns": 0, "closed_utc_ns": 0}, strict=True
        ),
        outcome_ref=old.trade_id,
        disposition="EXCLUDED",
        reason="UNKNOWN",
    )
    original = _with_sources(original, (*original.sources, excluded))
    window = PaperReportWindow.model_validate(
        {**dict(original.window), "from_utc_ns": 1_999}, strict=True
    )
    assert original.measurements is not None
    measured = PaperGateMeasurements.model_validate(
        {**dict(original.measurements), "from_utc_ns": 1_999}, strict=True
    )
    artifact = PaperGateArtifact.model_validate(
        {**dict(original), "window": window, "measurements": measured}, strict=True
    )
    source = _document(artifact)
    loaded = load_paper_gate(source, _request(source), replace(_context(), last_demotion_ns=1_999))
    assert loaded.status.value == "PASS"
    assert loaded.artifact.sources[-1].observation.recorded_ns == 0
    assert loaded.artifact.window.from_utc_ns == 1_999


def test_future_outcome_recording_is_refused_without_using_exchange_trigger_time() -> None:
    original = _artifact()
    row = original.sources[0]
    changed = type(row.observation).model_validate(
        {**dict(row.observation), "recorded_ns": 3_001}, strict=True
    )
    changed_row = PaperReportSource.model_validate(
        {**dict(row), "observation": changed}, strict=True
    )
    source = _document(_with_sources(original, (changed_row, original.sources[1])))
    with pytest.raises(PaperSourceError) as error:
        load_paper_gate(source, _request(source), _context())
    assert error.value.code == "PAPER_GATE_OUTCOME_NOT_AVAILABLE_AS_OF"


@pytest.mark.parametrize(
    ("changes", "code"),
    [
        ({"version_id": "brk_vol@v1.3#9f3a1c22"}, "PAPER_GATE_VERSION_MISMATCH"),
        ({"niche_id": "niche:other"}, "PAPER_GATE_NICHE_MISMATCH"),
        ({"policy_ref": "policy:other"}, "PAPER_GATE_POLICY_MISMATCH"),
        ({"recorded_ns": 2_999}, "PAPER_GATE_SOURCE_NOT_AVAILABLE_AS_OF"),
    ],
)
def test_known_request_identity_and_future_cut_mismatches_refuse(
    changes: dict[str, object], code: str
) -> None:
    source = _document(_artifact())
    request = PromotionInput.model_validate({**dict(_request(source)), **changes}, strict=True)
    with pytest.raises(PaperSourceError) as error:
        load_paper_gate(source, request, _context())
    assert error.value.code == code


@pytest.mark.parametrize(
    ("context", "code"),
    [
        (PaperSourceContext("lineage:other", "1" * 64, None), "PAPER_GATE_LINEAGE_MISMATCH"),
        (PaperSourceContext("lineage:one", "2" * 64, None), "PAPER_GATE_POLICY_HASH_MISMATCH"),
        (
            PaperSourceContext("lineage:one", "1" * 64, "champion:one"),
            "PAPER_GATE_CHAMPION_STATE_MISMATCH",
        ),
        (PaperSourceContext("lineage:one", "1" * 64, None, -1), "PAPER_GATE_DEMOTION_TIME_REFUSED"),
    ],
)
def test_known_original_context_mismatches_refuse(context: PaperSourceContext, code: str) -> None:
    source = _document(_artifact())
    with pytest.raises(PaperSourceError) as error:
        load_paper_gate(source, _request(source), context)
    assert error.value.code == code


def _with_family(artifact: PaperGateArtifact) -> PaperGateArtifact:
    family = PaperRegisteredFamily(
        family_ref="family:original",
        batch_ref="batch:original",
        registration_source_ref="registration:original",
        members=(
            PaperFamilyMember(
                version_id="brk_vol@v1.2#9f3a1c22",
                lineage_ref="lineage:one",
                source_ref="registration:candidate",
            ),
            PaperFamilyMember(
                version_id="brk_vol@v1.3#9f3a1c22",
                lineage_ref="lineage:two",
                source_ref="registration:other",
            ),
        ),
        complete=True,
    )
    bindings = PaperReportBindings.model_validate(
        {**dict(artifact.bindings), "multiple_testing": "E_BH", "family": family}, strict=True
    )
    assert artifact.measurements is not None
    measured = PaperGateMeasurements.model_validate(
        {**dict(artifact.measurements), "bindings": bindings}, strict=True
    )
    return PaperGateArtifact.model_validate(
        {**dict(artifact), "bindings": bindings, "measurements": measured}, strict=True
    )


def test_original_family_keeps_every_candidate_and_refuses_winner_only_roster() -> None:
    source = _document(_with_family(_artifact()))
    loaded = load_paper_gate(source, _request(source), _context())
    assert loaded.family is not None
    assert loaded.family.members is not None
    assert tuple(member.version_id for member in loaded.family.members) == (
        "brk_vol@v1.2#9f3a1c22",
        "brk_vol@v1.3#9f3a1c22",
    )
    request = _request(source)
    narrowed = PromotionInput.model_validate(
        {**dict(request), "candidate_ids": ("brk_vol@v1.2#9f3a1c22",)}, strict=True
    )
    with pytest.raises(PaperSourceError) as error:
        load_paper_gate(source, narrowed, _context())
    assert error.value.code == "PAPER_GATE_CANDIDATE_ROSTER_MISMATCH"


def test_consumption_never_repeats_original_gate_or_champion_vetoes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    source = _document(_artifact())

    def forbidden(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("consumer recomputed original gate statistics")

    monkeypatch.setattr(paper_gate, "evaluate_paper_gate", forbidden)
    monkeypatch.setattr(promo_gate, "champion_vetoes", forbidden)
    monkeypatch.setattr(promo_gate, "e_bh", forbidden)
    loaded = load_paper_gate(source, _request(source), _context())
    assert loaded.status is ReadinessStatus.PASS


def test_loaded_source_requires_original_kind_action_and_requested_artifact_reference() -> None:
    original = _document(_artifact())
    cases = (
        (
            SourceDocument.model_validate({**dict(original), "action": "OTHER"}, strict=True),
            "PAPER_GATE_SOURCE_ACTION_REFUSED",
        ),
        (
            SourceDocument.model_validate(
                {
                    **dict(original),
                    "reference": SourceReference(
                        **{**dict(original.reference), "kind": SourceKind.OBSERVE}
                    ),
                },
                strict=True,
            ),
            "PAPER_GATE_SOURCE_KIND_REFUSED",
        ),
        (
            SourceDocument.model_validate(
                {
                    **dict(original),
                    "reference": SourceReference(
                        **{**dict(original.reference), "artifact_id": "artifact:other"}
                    ),
                },
                strict=True,
            ),
            "PAPER_GATE_ARTIFACT_MISMATCH",
        ),
    )
    for source, expected in cases:
        with pytest.raises(PaperSourceError) as error:
            load_paper_gate(source, _request(source), _context())
        assert error.value.code == expected
    different = SourceReference(**{**dict(original.reference), "audit_sequence": 3})
    request = _request(original)
    unrequested = PromotionInput.model_validate(
        {**dict(request), "sources": (request.sources[0], different)}, strict=True
    )
    with pytest.raises(PaperSourceError) as error:
        load_paper_gate(original, unrequested, _context())
    assert error.value.code == "PAPER_GATE_SOURCE_NOT_REQUESTED"


def test_missing_policy_binding_stays_original_unknown_without_defaulting_to_request() -> None:
    original = _artifact()
    bindings = PaperReportBindings.model_validate(
        {**dict(original.bindings), "policy_sha256": None}, strict=True
    )
    assert original.measurements is not None
    measured = PaperGateMeasurements.model_validate(
        {**dict(original.measurements), "bindings": bindings}, strict=True
    )
    artifact = PaperGateArtifact.model_validate(
        {**dict(original), "bindings": bindings, "measurements": measured}, strict=True
    )
    source = _document(artifact)
    loaded = load_paper_gate(source, _request(source), _context())
    assert loaded.status.value == "UNKNOWN"
    assert loaded.artifact.bindings.policy_sha256 is None
