"""Native evidence/gate round trips, real numeric range and missing promotion facts."""

from dataclasses import replace
from decimal import Decimal

import pytest
from pydantic import TypeAdapter

from trader_domain import paper_gate
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.lab_vocab import MAX_REF_CHARS, Ref
from trader_domain.learn_records import TrainingOrigin
from trader_domain.live_ladder import ConsistencyThresholds, SampleSummary, backtest_consistency
from trader_domain.paper_evidence import PaperOutcomeKind, PaperTrade, build_episodes
from trader_domain.paper_gate import PaperGateFacts, PaperGateThresholds
from trader_domain.paper_readiness import ReadinessStatus
from trader_domain.paper_report import (
    PAPER_GATE_EVALUATED_V1,
    PaperFamilyMember,
    PaperGateArtifact,
    PaperGateMeasurements,
    PaperRegisteredFamily,
    PaperReportBindings,
    PaperReportCoverage,
    PaperReportSource,
    PaperReportWindow,
    PaperStressSource,
)
from trader_domain.risk_intent import RiskBook


def report_bindings() -> PaperReportBindings:
    return PaperReportBindings(
        policy_ref="policy:one",
        policy_sha256="1" * 64,
        model_ref="model:one",
        model_version="model:v1",
        spec_ref="spec:one",
        spec_sha256="2" * 64,
        version_id="brk_vol@v1.2#9f3a1c22",
        niche_ref="niche:one",
        champion_state="ABSENT",
        champion_ref=None,
        source_origin=TrainingOrigin.RULE,
        book=RiskBook.PAPER,
        cost_model_version="cost:one",
        fill_model_version="fill:v2",
        calibration_version="calibration:one",
        stress_2x=PaperStressSource(
            source_ref="stress:original",
            payload_sha256="3" * 64,
            book=RiskBook.PAPER,
            lineage_ref="lineage:one",
            cost_model_version="cost:one",
            fill_model_version="fill:v2",
            calibration_version="calibration:one",
            multiplier=2,
        ),
        sampling_convention="reader-group-order-then-exclusions",
        calendar_convention="exchange-whole-days",
        unit_convention="clipped-net-R-per-cluster-hour-episode",
        multiple_testing="ABSOLUTE",
        multiple_testing_source_ref="LE1:absolute",
        family=None,
    )


def report_window() -> PaperReportWindow:
    return PaperReportWindow(
        window_ref="window:original",
        from_utc_ns=0,
        through_utc_ns=2_000,
        as_of_ns=3_000,
        available_ns=2_000,
        matured_ns=2_000,
        complete_history=True,
        coverage_reason=None,
    )


def report_thresholds() -> PaperGateThresholds:
    return PaperGateThresholds(
        min_trades=2,
        min_n_eff=Decimal(1),
        min_days=1,
        min_regimes=1,
        eprocess_alpha=Decimal("0.05"),
        elond=False,
        slip_ratio_max=Decimal("1.5"),
    )


def report_facts() -> PaperGateFacts:
    consistent = backtest_consistency(
        ConsistencyThresholds(-2.33, 2),
        SampleSummary(0.5, 1.0, 2),
        SampleSummary(0.4, 1.0, 2),
        2.0,
    )
    return PaperGateFacts(
        "lineage:one",
        Decimal(2),
        1,
        Decimal(20),
        None,
        None,
        None,
        None,
        Decimal(3),
        Decimal(2),
        0,
        consistent,
    )


def report_measurements(
    facts: PaperGateFacts,
    bindings: PaperReportBindings,
    sources: tuple[PaperReportSource, ...] = (),
) -> PaperGateMeasurements:
    return PaperGateMeasurements(
        source_ref="LE1:original-measurements",
        payload_sha256="5" * 64,
        window_ref="window:original",
        from_utc_ns=0,
        through_utc_ns=2_000,
        as_of_ns=3_000,
        bindings=bindings,
        sources=sources,
        facts=facts,
    )


def native_artifact(facts: PaperGateFacts | None = None) -> PaperGateArtifact:
    rows = tuple(
        PaperTrade(
            "lineage:one",
            "RULE",
            RiskBook.PAPER,
            "cluster:BTC",
            "BTCUSDT",
            stamp,
            Decimal("1.25"),
            PaperOutcomeKind.PAPER_TRADE,
        )
        for stamp in (1_800_000_000_000, 1_800_086_400_000)
    )
    evidence = build_episodes(rows, RiskBook.PAPER)
    original_facts = report_facts() if facts is None else facts
    thresholds = report_thresholds()
    verdict = paper_gate.evaluate_paper_gate(evidence, "lineage:one", original_facts, thresholds)
    bindings = report_bindings()
    return PaperGateArtifact(
        kind=PAPER_GATE_EVALUATED_V1,
        artifact_id="artifact:paper:one",
        lineage_ref="lineage:one",
        window=report_window(),
        bindings=bindings,
        measurements=report_measurements(original_facts, bindings),
        evidence=evidence,
        facts=original_facts,
        thresholds=thresholds,
        verdict=verdict,
        sources=(),
        after_id="",
        limit=100,
        returned_rows=0,
        duplicate_rows=0,
    )


@pytest.mark.parametrize(
    "e_value", [Decimal(20), Decimal("1.000000000000E+88"), Decimal("1E+999999999")]
)
def test_native_gate_decimal_range_and_original_episode_quantum_round_trip(
    e_value: Decimal,
) -> None:
    artifact = native_artifact(replace(report_facts(), e_value=e_value))
    assert artifact.status is ReadinessStatus.PASS
    raw = artifact.canonical_bytes()
    restored = PaperGateArtifact.from_bytes(raw)
    assert restored.canonical_bytes() == raw
    assert restored.facts is not None
    assert restored.facts.e_value == e_value
    assert restored.evidence is not None
    assert restored.evidence.lineages[0].episodes[0].mean_net_r.as_tuple().exponent == -12
    assert restored.evidence.lineages[0].episodes[0].mean_net_r == Decimal("1.25")


def test_native_binary64_statistic_is_exact_data_without_a_json_float() -> None:
    artifact = native_artifact()
    assert artifact.facts is not None
    assert artifact.facts.consistency is not None
    original = artifact.facts.consistency.z
    assert original is not None
    raw = artifact.canonical_bytes()
    payload = loads_strict(raw)  # The original strict JSON reader refuses every JSON float.
    assert isinstance(payload, dict)
    facts = payload["facts"]
    assert isinstance(facts, dict)
    consistency = facts["consistency"]
    assert isinstance(consistency, dict)
    assert consistency["z"] == original.hex()
    restored = PaperGateArtifact.from_bytes(raw)
    assert restored.facts is not None
    assert restored.facts.consistency is not None
    assert restored.facts.consistency.z is not None
    assert restored.facts.consistency.z.hex() == original.hex()


def test_actual_nonfinite_consistency_result_and_empty_evidence_stay_unknown() -> None:
    unknown = backtest_consistency(
        ConsistencyThresholds(-2.33, 2),
        SampleSummary(0.5, 1e200, 2),
        SampleSummary(0.4, 1.0, 2),
        2.0,
    )
    artifact = native_artifact(replace(report_facts(), consistency=unknown))
    assert artifact.status is ReadinessStatus.UNKNOWN
    assert (
        PaperGateArtifact.from_bytes(artifact.canonical_bytes()).status is ReadinessStatus.UNKNOWN
    )
    empty = PaperGateArtifact.model_validate(
        {**dict(artifact), "evidence": None, "facts": None, "verdict": None}, strict=True
    )
    restored = PaperGateArtifact.from_bytes(empty.canonical_bytes())
    assert restored.status is ReadinessStatus.UNKNOWN
    assert restored.evidence is None
    assert restored.verdict is None


def test_missing_stress_champion_registration_and_maturity_never_upgrade_to_clear() -> None:
    artifact = native_artifact()
    assert artifact.verdict is not None
    assert artifact.verdict.overall is ReadinessStatus.PASS
    for changes in (
        {"stress_2x": None},
        {"champion_state": None},
        {"multiple_testing": "E_BH", "family": None},
    ):
        bindings = PaperReportBindings.model_validate(
            {**dict(artifact.bindings), **changes}, strict=True
        )
        assert artifact.measurements is not None
        measured = PaperGateMeasurements.model_validate(
            {**dict(artifact.measurements), "bindings": bindings}, strict=True
        )
        changed = PaperGateArtifact.model_validate(
            {**dict(artifact), "bindings": bindings, "measurements": measured}, strict=True
        )
        assert (
            PaperGateArtifact.from_bytes(changed.canonical_bytes()).status
            is ReadinessStatus.UNKNOWN
        )
    future_maturity = PaperReportWindow.model_validate(
        {**dict(artifact.window), "matured_ns": artifact.window.as_of_ns + 1}, strict=True
    )
    changed = PaperGateArtifact.model_validate(
        {**dict(artifact), "window": future_maturity}, strict=True
    )
    assert changed.status is ReadinessStatus.UNKNOWN


def test_external_paper_bindings_refuse_another_book_or_stress_lineage() -> None:
    artifact = native_artifact()
    with pytest.raises(ValueError, match="PAPER"):
        PaperReportBindings.model_validate(
            {**dict(artifact.bindings), "book": RiskBook.LIVE}, strict=True
        )
    original = artifact.bindings.stress_2x
    assert original is not None
    different = PaperStressSource.model_validate(
        {**dict(original), "lineage_ref": "other"}, strict=True
    )
    bindings = PaperReportBindings.model_validate(
        {**dict(artifact.bindings), "stress_2x": different}, strict=True
    )
    with pytest.raises(ValueError, match="STRESS2 source belongs to another lineage"):
        PaperGateArtifact.model_validate({**dict(artifact), "bindings": bindings}, strict=True)


def test_ebh_retains_the_full_original_family_and_requires_the_exact_registered_candidate() -> None:
    artifact = native_artifact()
    assert artifact.bindings.version_id == "brk_vol@v1.2#9f3a1c22"
    actual = PaperFamilyMember(
        version_id="brk_vol@v1.2#9f3a1c22",
        lineage_ref="lineage:one",
        source_ref="registration:candidate",
    )
    other = PaperFamilyMember(
        version_id="brk_vol@v1.3#9f3a1c22",
        lineage_ref="lineage:two",
        source_ref="registration:other",
    )
    for members, complete, expected in (
        ((), True, ReadinessStatus.UNKNOWN),
        ((other,), True, ReadinessStatus.UNKNOWN),
        ((actual, other), None, ReadinessStatus.UNKNOWN),
        ((actual, other), True, ReadinessStatus.PASS),
    ):
        family = PaperRegisteredFamily(
            family_ref="family:original",
            batch_ref="batch:original",
            registration_source_ref="registration:original",
            members=members,
            complete=complete,
        )
        bindings = PaperReportBindings.model_validate(
            {**dict(artifact.bindings), "multiple_testing": "E_BH", "family": family}, strict=True
        )
        assert artifact.measurements is not None
        measured = PaperGateMeasurements.model_validate(
            {**dict(artifact.measurements), "bindings": bindings}, strict=True
        )
        changed = PaperGateArtifact.model_validate(
            {**dict(artifact), "bindings": bindings, "measurements": measured}, strict=True
        )
        restored = PaperGateArtifact.from_bytes(changed.canonical_bytes())
        assert restored.status is expected
        assert restored.bindings.family == family


def test_decode_consumes_original_verdict_without_another_gate_evaluation(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    artifact = native_artifact()
    raw = artifact.canonical_bytes()

    def forbidden(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("decoding repeated the original gate")

    monkeypatch.setattr(paper_gate, "evaluate_paper_gate", forbidden)
    assert PaperGateArtifact.from_bytes(raw).verdict == artifact.verdict


def test_training_scan_witness_is_not_a_new_full_history_gate_or_missing_measurement_clear() -> (
    None
):
    original = native_artifact()
    window = PaperReportWindow.model_validate(
        {**dict(original.window), "complete_history": None}, strict=True
    )
    witness = PaperReportCoverage(
        coverage_scope="TRAINING_OBSERVATION_CUT",
        scan_complete=True,
        training_audit_highwater=42,
        pages=2,
        scanned_rows=2,
        next_cursor="last",
        has_more=False,
        max_pages=2,
        max_rows=100,
    )
    actual = PaperGateArtifact.model_validate(
        {**dict(original), "window": window, "coverage": witness}, strict=True
    )
    assert actual.status is ReadinessStatus.PASS
    assert actual.window.complete_history is None
    restored = PaperGateArtifact.from_bytes(actual.canonical_bytes())
    assert restored.coverage == witness
    assert restored.status is ReadinessStatus.PASS
    unavailable = PaperGateArtifact.model_validate(
        {**dict(actual), "facts": None, "verdict": None, "measurements": None}, strict=True
    )
    assert unavailable.status is ReadinessStatus.UNKNOWN


def test_legacy_v1_without_coverage_keeps_original_unknown_and_bytes() -> None:
    original = native_artifact()
    window = PaperReportWindow.model_validate(
        {**dict(original.window), "complete_history": None}, strict=True
    )
    current = PaperGateArtifact.model_validate({**dict(original), "window": window}, strict=True)
    payload = current.payload()
    assert "coverage" not in payload
    # Exact original44e3 V1 derived metadata before the extra census was removed.
    payload["missing"] = ["complete_history"]
    payload["status"] = "UNKNOWN"
    original_bytes = canonical_bytes(payload)
    decoded = PaperGateArtifact.from_bytes(original_bytes)
    assert decoded.coverage is None
    assert decoded.window.complete_history is None
    assert decoded.status is ReadinessStatus.UNKNOWN
    assert decoded.canonical_bytes() == original_bytes


@pytest.mark.parametrize("cost_ref", ["cost/model@v1#original source", "c" * MAX_REF_CHARS])
def test_original_native_opaque_refs_round_trip_without_rewriting(cost_ref: str) -> None:
    original = native_artifact()
    native_ref = TypeAdapter(Ref).validate_python(cost_ref, strict=True)
    stress = original.bindings.stress_2x
    measurements = original.measurements
    assert stress is not None
    assert measurements is not None
    bindings = PaperReportBindings.model_validate(
        {
            **dict(original.bindings),
            "cost_model_version": native_ref,
            "stress_2x": PaperStressSource.model_validate(
                {**dict(stress), "cost_model_version": native_ref}, strict=True
            ),
        },
        strict=True,
    )
    measured = PaperGateMeasurements.model_validate(
        {
            **dict(measurements),
            "bindings": bindings,
            "source_ref": "audit/source@v1#original source",
        },
        strict=True,
    )
    artifact = PaperGateArtifact.model_validate(
        {**dict(original), "bindings": bindings, "measurements": measured}, strict=True
    )
    restored = PaperGateArtifact.from_bytes(artifact.canonical_bytes())
    assert restored.bindings.cost_model_version == cost_ref
    assert restored.measurements is not None
    assert restored.measurements.source_ref == "audit/source@v1#original source"
    assert restored.canonical_bytes() == artifact.canonical_bytes()


def test_original_v1_document_id_over_native_lab_limit_keeps_unknown_and_bytes() -> None:
    original = native_artifact()
    window = PaperReportWindow.model_validate(
        {**dict(original.window), "complete_history": None}, strict=True
    )
    current = PaperGateArtifact.model_validate(
        {
            **dict(original),
            "artifact_id": "a" * 180,
            "window": window,
            "evidence": None,
            "facts": None,
            "verdict": None,
            "measurements": None,
        },
        strict=True,
    )
    payload = current.payload()
    missing = payload["missing"]
    assert isinstance(missing, list)
    missing.append("complete_history")  # Original V1 derived metadata.
    original_bytes = canonical_bytes(payload)
    restored = PaperGateArtifact.from_bytes(original_bytes)
    assert restored.artifact_id == "a" * 180
    assert restored.status is ReadinessStatus.UNKNOWN
    assert restored.canonical_bytes() == original_bytes
