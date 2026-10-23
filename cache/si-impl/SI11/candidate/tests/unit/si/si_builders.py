"""Builders of valid SI11 values; each test changes only what it is about.

The defaults are the calm case: a proposal that passes every construction check, shadow
evidence that is a PASS, canary evidence that is a PASS, watch facts that fire no trigger.
"""

import dataclasses
from decimal import Decimal
from typing import Any, Final

from trader_domain.si_metrics import GainTest, MetricDirection
from trader_domain.si_model import (
    ChangeClass,
    ChangeMode,
    CostEstimate,
    EvidenceKind,
    EvidenceRef,
    GainClaim,
    GainSpec,
    Migration,
    PlanSpec,
    PrimaryMetric,
    Problem,
    ProposalKind,
    ProposalSource,
    Proposer,
    SIProposal,
    Taint,
    TextTaint,
    UtcWindow,
)
from trader_domain.si_promotion import (
    CanaryEvidence,
    CanaryLifecycle,
    PerfFacts,
    Sustained,
    WatchFacts,
)
from trader_domain.si_verdict import PrimaryBound, RunEnd, ShadowEvidence, SuiteBase, SuiteRun

PROPOSAL_ID: Final = "sip_0123456789ABCDEFGHJKMNPQRS"
SHA: Final = "ab" * 32
D = Decimal


def evidence(**changes: Any) -> EvidenceRef:
    base = EvidenceRef(
        kind=EvidenceKind.LOG_SIGNATURE,
        ref_id="sig_7f3a",
        window_utc=UtcWindow(1_700_000_000_000, 1_700_086_400_000),
        claimed_value=D("42"),
        unit="count",
        quote_sha256=SHA,
    )
    return dataclasses.replace(base, **changes)


def plan(**changes: Any) -> PlanSpec:
    base = PlanSpec(
        summary="Retry the funding read once on a timeout.",
        non_goals="",
        areas=("marketdata",),
        venues=("BINANCE_USDM",),
        new_dependencies=(),
        new_egress_hosts=(),
        migration=Migration.NONE,
        est_changed_lines=40,
        expected_decision_diff=None,
    )
    return dataclasses.replace(base, **changes)


def primary(**changes: Any) -> PrimaryMetric:
    base = PrimaryMetric(
        metric_id="EXEC.ENTRY_SLIPPAGE_BPS",
        direction=MetricDirection.DECREASE,
        mde=D("0.5"),
        horizon_events=200,
        horizon_days_max=21,
        test=GainTest.HL_CI,
    )
    return dataclasses.replace(base, **changes)


def gain(**changes: Any) -> GainSpec:
    base = GainSpec(claim=GainClaim.MEASURED, primary=primary(), guardrails=("EXEC.REJECT_RATE",))
    return dataclasses.replace(base, **changes)


def taint(value: Taint = Taint.BRAIN, **changes: Taint) -> TextTaint:
    base = TextTaint(value, value, value, value, value, value)
    return dataclasses.replace(base, **changes)


def proposal(**changes: Any) -> SIProposal:
    base = SIProposal(
        v=1,
        id=PROPOSAL_ID,
        created_utc_ns=1_700_000_000_000_000_000,
        proposer=Proposer("CLAUDE_CLI", "claude-opus", "2.1.0", "dis_01"),
        source=ProposalSource.BRAIN_REVIEW,
        kind=ProposalKind.FEATURE,
        title_ar="إعادة قراءة التمويل",
        title_en="Retry the funding read",
        problem=Problem("Funding reads time out twice a day.", (evidence(),)),
        plan=plan(),
        gain=gain(),
        class_claimed=None,
        risk_note="",
        cost_estimate=CostEstimate(sessions=1, build_minutes=30),
        taint=taint(),
    )
    return dataclasses.replace(base, **changes)


def shadow(**changes: Any) -> ShadowEvidence:
    base = ShadowEvidence(
        mode=ChangeMode.BEHAVIOUR,
        change_class=ChangeClass.CORE,
        window_h=D(74),
        decision_points=1000,
        calibration_divergent=0,
        safety_diffs=0,
        unexpected_diffs=0,
        new_exception_signatures=0,
        canonical_equal=True,
        cpu_ratio=D("1.00"),
        rss_ratio=D("1.00"),
        primary=PrimaryBound(margin=D("0.2"), lcb=D("-0.1")),
        exercise={"trader.risk.engine:evaluate": 25},
    )
    return dataclasses.replace(base, **changes)


def suite(**changes: Any) -> SuiteRun:
    base = SuiteRun(
        end=RunEnd.COMPLETE,
        passed=1000,
        failed=frozenset(),
        errors=frozenset(),
        skipped={"windows only": 3},
    )
    return dataclasses.replace(base, **changes)


def suite_base(**changes: Any) -> SuiteBase:
    base = SuiteBase(passed=1000, skipped={"windows only": 3})
    return dataclasses.replace(base, **changes)


def lifecycle(**changes: Any) -> CanaryLifecycle:
    base = CanaryLifecycle(stop_verified=True, fills=2, placements=3)
    return dataclasses.replace(base, **changes)


def canary(**changes: Any) -> CanaryEvidence:
    base = CanaryEvidence(
        kind=ProposalKind.FEATURE,
        hours=D(2),
        lifecycles=(lifecycle(), lifecycle(), lifecycle()),
        risk_decisions=0,
        recon_passes=0,
        recon_full_passes=0,
        categorical_refusals=0,
        release_backstops=0,
        human_only_trips=0,
        market_backstop_trip=False,
        venue_requests=100,
        venue_4xx=0,
        heartbeat_healthy=True,
        user_rollback=False,
    )
    return dataclasses.replace(base, **changes)


def calm(level: str = "0", minutes: str = "60") -> Sustained:
    return Sustained(D(level), D(minutes))


def perf(**changes: Any) -> PerfFacts:
    base = PerfFacts(
        loop_lag_p99_ms=calm("10"),
        loop_lag_baseline_ms=D(10),
        fire_to_wire_p99_ms=D(20),
        fire_to_wire_fires=500,
        fire_to_wire_baseline_ms=D(20),
        rss_mb=D(300),
        rss_baseline_mb=D(300),
        um_mb=D(900),
        um_baseline_mb=D(900),
        um_high_share=calm("0.5"),
        pressure_full_avg60_pct=D(0),
        oom_kills=0,
        cpu_pct=calm("20"),
        cpu_baseline_pct=D(20),
        rest_weight=calm("100"),
        rest_weight_baseline=D(100),
        status_418_429=0,
        ws_reconnects=D(1),
        ws_reconnects_baseline=D(1),
        error_signature_rate=D(2),
        error_signature_baseline_7d=D(2),
        slippage_fills=100,
        slippage_worse_bps=D(0),
        slippage_cost_ratio=D(1),
    )
    return dataclasses.replace(base, **changes)


def watch(**changes: Any) -> WatchFacts:
    base = WatchFacts(
        gate_failed=False,
        changed_service_exit=False,
        crash_loop=False,
        sbox_release_suspect=False,
        core_fault=False,
        perf=perf(),
        primary_worse=False,
        guardrail_breach=False,
        no_gain=False,
        twin_diff=False,
        nightly_red=False,
        user_tap=False,
    )
    return dataclasses.replace(base, **changes)
