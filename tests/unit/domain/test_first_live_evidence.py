"""Original mode/source coordinates and native P16 gate reuse, without fabricated gate results.

The small receipts below are DATA construction inputs, not claims that an owner
issued them. Native publication tests separately check actual FULL journal ACKs.
"""

from decimal import Decimal

import pytest

from tests.unit.domain.test_paper_report import report_bindings
from tests.unit.risk.support import make_intent
from trader.adapters.paper.first_live import OriginalP16Gate
from trader_domain.exec_ids import DispatchKey, DispatchPurpose
from trader_domain.first_live_evidence import (
    FirstLiveEvidenceArtifact,
    FirstLiveEvidenceBatch,
    FirstLiveGateMeasurements,
    FirstLiveMode,
    FirstLiveModeInterval,
    FirstLiveSource,
    OriginalAuditReference,
)
from trader_domain.learn_observations import PaperObservation, PaperObservationCut
from trader_domain.learn_records import TrainingOrigin
from trader_domain.paper_readiness import ReadinessStatus
from trader_domain.paper_report import PaperReportWindow
from trader_domain.paper_results import PaperResultQuality
from trader_domain.promo_criteria import TEMPLATE_LR83, Gate, GateEvidence, GateStatus, GateTiming
from trader_domain.risk_intent import RiskBook
from trader_domain.venue_models import VenueScope
from trader_domain.venues import VenueId


def reference(identity: str) -> OriginalAuditReference:
    return OriginalAuditReference(
        artifact_id=identity, action="FIXTURE_SOURCE", audit_sequence=7, payload_sha256="7" * 64
    )


def forward_window() -> PaperReportWindow:
    return PaperReportWindow(
        window_ref="forward:window",
        from_utc_ns=1500,
        through_utc_ns=2500,
        as_of_ns=3000,
        available_ns=2500,
        matured_ns=2500,
        complete_history=None,
        coverage_reason="TRAINING_OBSERVATION_CUT",
    )


def assignment(mode: FirstLiveMode) -> FirstLiveModeInterval:
    return FirstLiveModeInterval(
        version_id="brk_vol@v1.2#9f3a1c22",
        niche_id="niche:one",
        stage=mode.value,
        stage_entered_ns=1500,
        revision=2,
        current_niche_revision=2,
        original_audit_sequence=7,
        payload_sha256="7" * 64,
        prm_record_id="prm_00000000000000000000000000",
        observed_utc_ns=3000,
    )


def source(mode: FirstLiveMode) -> FirstLiveSource:
    common = {
        "source": reference("fixture:forward"),
        "version_id": assignment(mode).version_id,
        "disposition": "INCLUDED",
        "reason": None,
        "recorded_ns": 2000,
        "observed_utc_ns": 1000,
        "available_utc_ns": 2000,
    }
    if mode is FirstLiveMode.OBSERVE:
        return FirstLiveSource.model_validate(
            {
                **common,
                "kind": "OBSERVE_COUNTERFACTUAL",
                "original_intent": None,
                "paper_dispatch": None,
                "paper_scope": None,
                "paper": None,
            },
            strict=True,
        )
    intent = make_intent(strategy_version_id=assignment(mode).version_id, created_utc_ns=500)
    row = PaperObservation(
        example_id="forward:example",
        trade_id="forward:trade",
        trade_intent_id=intent.intent_id,
        decision_id=intent.decision_id,
        book=RiskBook.PAPER,
        venue=VenueId.BINANCE,
        key=intent.instrument_key,
        origin=TrainingOrigin.BRAIN_PLAN,
        lineage_id="lineage:one",
        plan_id="plan:one",
        plan_family_id="family:one",
        rule_version=None,
        cluster_id="cluster:BTC",
        cost_model_version="cost:one",
        trigger_event_t=900,
        net_r=Decimal(1),
        source_event_id="paper:forward",
        source_sha256="6" * 64,
        recorded_ns=2000,
        closed_utc_ns=1000,
        paper_cut=PaperObservationCut(event_id="paper:forward", sequence=1, revision=1),
        quality=PaperResultQuality.COMPLETE,
        quality_flags=(),
        exclusions=(),
    )
    return FirstLiveSource.model_validate(
        {
            **common,
            "kind": "PARALLEL_PAPER_TWIN",
            "original_intent": intent,
            "paper_dispatch": DispatchKey(intent.intent_id, DispatchPurpose.PRIMARY, 0, 0),
            "paper_scope": VenueScope(
                book=RiskBook.PAPER, venue_id=VenueId.BINANCE, segment=intent.venue
            ),
            "paper": row,
        },
        strict=True,
    )


def forward_batch(
    mode: FirstLiveMode, *, independent_count: int | None = 1
) -> FirstLiveEvidenceBatch:
    interval, window, bindings, row = (
        assignment(mode),
        forward_window(),
        report_bindings(),
        source(mode),
    )
    gate = (
        Gate.OBSERVE_TO_PAPER if mode is FirstLiveMode.OBSERVE else Gate.SHADOW_TO_CONTROLLED_LIVE
    )
    # Explicit tiny test policy; production always supplies its original pinned policy/floor.
    values = dict(TEMPLATE_LR83)
    for name, value in (
        ("min_trades", Decimal(1)),
        ("min_days", Decimal(0)),
        ("min_distinct_regimes", Decimal(1)),
        ("min_expectancy_lcb_R", "NOT_REQUIRED"),
        ("max_drawdown_fraction", "NOT_REQUIRED"),
        ("max_slippage_model_error", "NOT_REQUIRED"),
    ):
        values[f"promo.gate.{gate.value}.{name}"] = value
    values["promo.persistence_windows"] = Decimal(1)
    values["promo.cooldown_s.after_demotion"] = Decimal(0)
    values["promo.min_dwell_s.SHADOW"] = Decimal(0)
    measurements = FirstLiveGateMeasurements.model_validate(
        {
            "source": reference("fixture:metrics"),
            "assignment": interval,
            "window": window,
            "bindings": bindings,
            "source_refs": (row.source,),
            "policy_values": tuple(values.items()),
            "min_n_floor": 1,
            "persistence_count": 0,
            "counted": True,
            "timing": GateTiming(3000, 1500),
            "evidence": GateEvidence(1, 1000, 1, 0),
            "fresh_n_eff": None,
            "independently_thinned_count": independent_count,
        },
        strict=True,
    )
    return FirstLiveEvidenceBatch(
        mode_interval=interval,
        window=window,
        bindings=bindings,
        sources=(row,),
        measurements=measurements,
    )


@pytest.mark.parametrize("mode", list(FirstLiveMode))
def test_original_native_gate_evaluation_and_mode_artifact_round_trip(mode: FirstLiveMode) -> None:
    batch = forward_batch(mode)
    assert batch.missing == ()
    evaluated = OriginalP16Gate().evaluate(batch)
    assert evaluated.status is GateStatus.PASSED  # Produced by the ORIGINAL released kernel.
    artifact = FirstLiveEvidenceArtifact(
        artifact_id="fixture:gate",
        kind="OBSERVE_GATE_EVALUATED_V1"
        if mode is FirstLiveMode.OBSERVE
        else "SHADOW_GATE_EVALUATED_V1",
        version_id=batch.mode_interval.version_id,
        niche_id="niche:one",
        mode=mode,
        requested_window=batch.window,
        stage_assignment=batch.mode_interval,
        batch=batch,
        evaluation=evaluated,
    )
    restored = FirstLiveEvidenceArtifact.from_bytes(artifact.canonical_bytes())
    assert restored.status is ReadinessStatus.PASS
    assert restored.evaluation == evaluated
    assert restored.batch is not None
    assert restored.batch.window.complete_history is None  # No invented universal-history census.


def test_original_window_binding_refuses_another_window() -> None:
    batch = forward_batch(FirstLiveMode.SHADOW)
    other_window = PaperReportWindow.model_validate(
        {**dict(batch.window), "window_ref": "other:window"}, strict=True
    )
    with pytest.raises(ValueError, match="another mode/version/window"):
        FirstLiveEvidenceArtifact(
            artifact_id="fixture:gate",
            kind="SHADOW_GATE_EVALUATED_V1",
            version_id=batch.mode_interval.version_id,
            niche_id="niche:one",
            mode=FirstLiveMode.SHADOW,
            requested_window=other_window,
            stage_assignment=batch.mode_interval,
            batch=batch,
            evaluation=None,
        )


def test_recorded_cut_is_strict_and_event_time_is_not_substituted() -> None:
    batch = forward_batch(FirstLiveMode.SHADOW)
    assert batch.sources[0].observed_utc_ns < batch.mode_interval.stage_entered_ns
    assert batch.sources[0].recorded_ns > batch.mode_interval.stage_entered_ns
    row = batch.sources[0]
    assert row.paper is not None
    paper = PaperObservation.model_validate({**dict(row.paper), "recorded_ns": 1500}, strict=True)
    at_cut = FirstLiveSource.model_validate(
        {**dict(row), "recorded_ns": 1500, "paper": paper}, strict=True
    )
    with pytest.raises(ValueError, match="recorded before/at its actual stage cut"):
        FirstLiveEvidenceBatch.model_validate({**dict(batch), "sources": (at_cut,)}, strict=True)


def test_counterfactual_cannot_become_shadow_evidence_and_missing_context_stays_unknown() -> None:
    batch = forward_batch(FirstLiveMode.SHADOW)
    cf = source(FirstLiveMode.OBSERVE)
    with pytest.raises(ValueError, match="not SHADOW gate evidence"):
        FirstLiveEvidenceBatch.model_validate(
            {**dict(batch), "sources": (cf,), "measurements": None}, strict=True
        )
    row = FirstLiveSource.model_validate(
        {**dict(batch.sources[0]), "original_intent": None}, strict=True
    )
    missing = FirstLiveEvidenceBatch.model_validate(
        {**dict(batch), "sources": (row,), "measurements": None}, strict=True
    )
    assert "original_intent" in missing.missing


def test_raw_trade_count_does_not_prove_the_actual_independent_floor() -> None:
    batch = forward_batch(FirstLiveMode.SHADOW, independent_count=None)
    assert "independent_observation_floor" in batch.missing
    facts = batch.measurements
    assert facts is not None
    below = FirstLiveGateMeasurements.model_validate(
        {
            **dict(facts),
            "min_n_floor": 5,
            "fresh_n_eff": Decimal(2),
            "independently_thinned_count": 100,
        },
        strict=True,
    )
    assert (
        below.independent_floor_met is False
    )  # A known low n_eff cannot be overwritten by a count.
