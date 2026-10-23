"""The canary verdict, the rollback triggers and the probation verdict (si-design 4.13, C11,
4.10 F3, P11; task SI11)."""

from decimal import Decimal

import pytest

from tests.unit.si.si_builders import canary, lifecycle, perf, watch
from trader_domain.si_model import ChangeMode, GainClaim, Outcome, ProposalKind
from trader_domain.si_promotion import (
    TRIGGER_ORDER,
    CanaryReason,
    CanaryVerdict,
    Horizon,
    ProbationFacts,
    ProbationReason,
    ProbationVerdict,
    RollbackTrigger,
    Sustained,
    canary_verdict,
    drill_n,
    fired_triggers,
    perf_triggers,
    probation_verdict,
    rollback_trigger,
)

D = Decimal
BEHAVIOUR = ChangeMode.BEHAVIOUR
IDENTITY = ChangeMode.IDENTITY


# ---------------------------------------------------------------------------------------------
# The canary: si-design 4.13
# ---------------------------------------------------------------------------------------------


def test_a_complete_canary_passes() -> None:
    assert canary_verdict(canary()) == CanaryVerdict(Outcome.PASS, ())


def test_the_drill_set_size_per_kind() -> None:
    assert drill_n(ProposalKind.EXEC_QUALITY) == 5
    assert drill_n(ProposalKind.PROTECTION) == 4
    assert {drill_n(kind) for kind in ProposalKind} == {3, 4, 5}
    with pytest.raises(TypeError):
        drill_n("PROTECTION")  # type: ignore[arg-type]


@pytest.mark.parametrize(
    ("changes", "reason"),
    [
        ({"categorical_refusals": 1}, CanaryReason.CATEGORICAL_REFUSAL),
        ({"release_backstops": 1}, CanaryReason.RELEASE_BACKSTOP),
        ({"human_only_trips": 1}, CanaryReason.HUMAN_ONLY_TRIP),
    ],
)
def test_a_refusal_a_backstop_or_a_human_only_trip_fails_the_canary(
    changes: dict[str, object], reason: CanaryReason
) -> None:
    assert canary_verdict(canary(**changes)) == CanaryVerdict(Outcome.FAIL, (reason,))
    both = canary(**changes, user_rollback=True, market_backstop_trip=True)
    assert canary_verdict(both).outcome is Outcome.FAIL


def test_his_rollback_aborts_and_a_market_backstop_trip_voids() -> None:
    aborted = canary_verdict(canary(user_rollback=True, market_backstop_trip=True, hours=D(0)))
    assert aborted == CanaryVerdict(Outcome.USER_ABORTED, (CanaryReason.USER_ROLLBACK,))
    voided = canary_verdict(canary(market_backstop_trip=True))
    assert voided == CanaryVerdict(Outcome.VOID_MARKET, (CanaryReason.MARKET_BACKSTOP_TRIP,))


def test_a_short_canary_waits_and_is_unproven_at_24_hours() -> None:
    assert canary_verdict(canary(hours=D("0.5"))) == CanaryVerdict(
        Outcome.PENDING, (CanaryReason.TOO_SHORT,)
    )
    two = canary(lifecycles=(lifecycle(), lifecycle()))
    assert canary_verdict(two) == CanaryVerdict(Outcome.PENDING, (CanaryReason.LIFECYCLES,))
    late = canary(lifecycles=(lifecycle(), lifecycle()), hours=D(24))
    assert canary_verdict(late) == CanaryVerdict(Outcome.UNPROVEN, (CanaryReason.LIFECYCLES,))
    nearly = canary(lifecycles=(lifecycle(), lifecycle()), hours=D("23.9"))
    assert canary_verdict(nearly).outcome is Outcome.PENDING


def test_a_lifecycle_without_a_verified_stop_does_not_count() -> None:
    unverified = canary(lifecycles=(lifecycle(), lifecycle(), lifecycle(stop_verified=False)))
    assert canary_verdict(unverified).reasons == (CanaryReason.LIFECYCLES,)


def test_exec_quality_needs_five_lifecycles_of_two_fills() -> None:
    five = tuple(lifecycle() for _ in range(5))
    assert canary_verdict(canary(kind=ProposalKind.EXEC_QUALITY, lifecycles=five)).outcome is (
        Outcome.PASS
    )
    thin = (*five[:4], lifecycle(fills=1))
    assert canary_verdict(canary(kind=ProposalKind.EXEC_QUALITY, lifecycles=thin)).reasons == (
        CanaryReason.LIFECYCLES,
    )
    four = canary(kind=ProposalKind.EXEC_QUALITY, lifecycles=five[:4])
    assert canary_verdict(four).outcome is Outcome.PENDING


def test_protection_needs_four_lifecycles_of_three_placements() -> None:
    four = tuple(lifecycle() for _ in range(4))
    assert canary_verdict(canary(kind=ProposalKind.PROTECTION, lifecycles=four)).outcome is (
        Outcome.PASS
    )
    thin = (*four[:3], lifecycle(placements=2))
    assert canary_verdict(canary(kind=ProposalKind.PROTECTION, lifecycles=thin)).outcome is (
        Outcome.PENDING
    )


def test_risk_logic_and_recon_need_their_counters() -> None:
    assert canary_verdict(canary(kind=ProposalKind.RISK_LOGIC, risk_decisions=50)).outcome is (
        Outcome.PASS
    )
    assert canary_verdict(canary(kind=ProposalKind.RISK_LOGIC, risk_decisions=49)).reasons == (
        CanaryReason.KIND_COUNTERS,
    )
    recon = {"kind": ProposalKind.RECON}
    assert canary_verdict(canary(**recon, recon_passes=12, recon_full_passes=1)).outcome is (
        Outcome.PASS
    )
    assert canary_verdict(canary(**recon, recon_passes=11, recon_full_passes=1)).reasons == (
        CanaryReason.KIND_COUNTERS,
    )
    assert canary_verdict(canary(**recon, recon_passes=12, recon_full_passes=0)).reasons == (
        CanaryReason.KIND_COUNTERS,
    )


def test_the_venue_4xx_rate_and_the_heartbeat_are_conditions() -> None:
    assert canary_verdict(canary(venue_4xx=2)).outcome is Outcome.PASS
    assert canary_verdict(canary(venue_4xx=3)).reasons == (CanaryReason.VENUE_4XX,)
    assert canary_verdict(canary(venue_requests=0, venue_4xx=0)).outcome is Outcome.PASS
    assert canary_verdict(canary(heartbeat_healthy=False)).reasons == (CanaryReason.HEARTBEAT,)
    late = canary(heartbeat_healthy=False, venue_4xx=50, hours=D(30))
    assert canary_verdict(late) == CanaryVerdict(
        Outcome.UNPROVEN, (CanaryReason.VENUE_4XX, CanaryReason.HEARTBEAT)
    )


def test_canary_inputs() -> None:
    with pytest.raises(ValueError, match="recon_full_passes"):
        canary(recon_passes=1, recon_full_passes=2)
    with pytest.raises(ValueError, match="venue_4xx"):
        canary(venue_requests=1, venue_4xx=2)
    with pytest.raises(TypeError):
        canary(kind="FEATURE")
    with pytest.raises(TypeError):
        canary(lifecycles=[lifecycle()])
    with pytest.raises(TypeError):
        canary(user_rollback=0)
    with pytest.raises(ValueError, match="negative"):
        canary(hours=D(-1))
    with pytest.raises(TypeError):
        lifecycle(fills=1.0)
    with pytest.raises(TypeError):
        canary_verdict(watch())  # type: ignore[arg-type]


# ---------------------------------------------------------------------------------------------
# The rollback triggers: si-design 4.13
# ---------------------------------------------------------------------------------------------


def test_the_trigger_order_is_the_tables_without_p11() -> None:
    assert [trigger.value for trigger in TRIGGER_ORDER] == [
        "H1", "H2", "H3", "S1", "S2", "P1", "P2", "P3", "P4", "P5", "P6", "P7", "P8", "P9",
        "P10", "R1", "R2", "R3",
    ]  # fmt: skip


def test_a_calm_watch_fires_nothing() -> None:
    assert fired_triggers(watch(), mode=BEHAVIOUR) == ()
    assert rollback_trigger(watch(), mode=BEHAVIOUR) is None


@pytest.mark.parametrize(
    ("field", "trigger"),
    [
        ("gate_failed", RollbackTrigger.H1),
        ("changed_service_exit", RollbackTrigger.H2),
        ("crash_loop", RollbackTrigger.H3),
        ("sbox_release_suspect", RollbackTrigger.S1),
        ("core_fault", RollbackTrigger.S2),
        ("primary_worse", RollbackTrigger.P9),
        ("guardrail_breach", RollbackTrigger.P10),
        ("nightly_red", RollbackTrigger.R2),
        ("user_tap", RollbackTrigger.R3),
    ],
)
def test_each_reported_trigger_rolls_back(field: str, trigger: RollbackTrigger) -> None:
    assert rollback_trigger(watch(**{field: True}), mode=BEHAVIOUR) is trigger


def test_the_first_trigger_in_the_table_acts() -> None:
    lag = perf(loop_lag_p99_ms=Sustained(D(80), D(20)))
    assert rollback_trigger(watch(gate_failed=True, perf=lag), mode=BEHAVIOUR) is (
        RollbackTrigger.H1
    )
    assert rollback_trigger(watch(sbox_release_suspect=True, user_tap=True), mode=BEHAVIOUR) is (
        RollbackTrigger.S1
    )
    both = watch(primary_worse=True, guardrail_breach=True)
    assert rollback_trigger(both, mode=BEHAVIOUR) is RollbackTrigger.P9
    assert fired_triggers(both, mode=BEHAVIOUR) == (RollbackTrigger.P9, RollbackTrigger.P10)


def test_no_gain_is_kept_never_rolled_back() -> None:
    kept = watch(no_gain=True)
    assert rollback_trigger(kept, mode=BEHAVIOUR) is None
    assert fired_triggers(kept, mode=BEHAVIOUR) == (RollbackTrigger.P11,)
    assert rollback_trigger(watch(no_gain=True, user_tap=True), mode=BEHAVIOUR) is (
        RollbackTrigger.R3
    )


def test_the_twin_diff_rolls_back_identity_kinds_only() -> None:
    assert rollback_trigger(watch(twin_diff=True), mode=IDENTITY) is RollbackTrigger.R1
    assert rollback_trigger(watch(twin_diff=True), mode=BEHAVIOUR) is None


def fires(**changes: object) -> frozenset[RollbackTrigger]:
    return perf_triggers(perf(**changes))


def test_p1_loop_lag_above_max_of_one_and_a_half_baseline_and_50_ms_for_15_minutes() -> None:
    assert fires(loop_lag_p99_ms=Sustained(D(51), D(15))) == {RollbackTrigger.P1}
    assert fires(loop_lag_p99_ms=Sustained(D(50), D(15))) == frozenset()
    assert fires(loop_lag_p99_ms=Sustained(D(51), D("14.9"))) == frozenset()
    slow = {"loop_lag_baseline_ms": D(40)}
    assert fires(**slow, loop_lag_p99_ms=Sustained(D(59), D(20))) == frozenset()
    assert fires(**slow, loop_lag_p99_ms=Sustained(D(61), D(20))) == {RollbackTrigger.P1}


def test_p2_fire_to_wire_over_at_least_200_fires() -> None:
    assert fires(fire_to_wire_p99_ms=D("25.1"), fire_to_wire_fires=200) == {RollbackTrigger.P2}
    assert fires(fire_to_wire_p99_ms=D("25.1"), fire_to_wire_fires=199) == frozenset()
    assert fires(fire_to_wire_p99_ms=D(25), fire_to_wire_fires=500) == frozenset()


@pytest.mark.parametrize(
    "changes",
    [
        {"rss_mb": D(391)},
        {"um_mb": D(1171)},
        {"um_high_share": Sustained(D("0.86"), D(5))},
        {"pressure_full_avg60_pct": D("1.01")},
        {"oom_kills": 1},
    ],
)
def test_p3_memory(changes: dict[str, object]) -> None:
    assert fires(**changes) == {RollbackTrigger.P3}


@pytest.mark.parametrize(
    "changes",
    [
        {"rss_mb": D(390)},
        {"um_mb": D(1170)},
        {"um_high_share": Sustained(D("0.86"), D(4))},
        {"um_high_share": Sustained(D("0.85"), D(60))},
        {"pressure_full_avg60_pct": D(1)},
    ],
)
def test_p3_near_misses(changes: dict[str, object]) -> None:
    assert fires(**changes) == frozenset()


def test_p4_cpu_and_p5_rest_weight() -> None:
    assert fires(cpu_pct=Sustained(D(31), D(30))) == {RollbackTrigger.P4}
    assert fires(cpu_pct=Sustained(D(31), D(29))) == frozenset()
    assert fires(rest_weight=Sustained(D(131), D(15))) == {RollbackTrigger.P5}
    assert fires(rest_weight=Sustained(D(130), D(15))) == frozenset()
    assert fires(status_418_429=1) == {RollbackTrigger.P5}


def test_p6_reconnects_and_p7_error_signatures() -> None:
    assert fires(ws_reconnects=D(4)) == {RollbackTrigger.P6}
    assert fires(ws_reconnects=D(3)) == frozenset()
    assert fires(ws_reconnects=D(1), ws_reconnects_baseline=D(0)) == {RollbackTrigger.P6}
    assert fires(error_signature_rate=D("6.01")) == {RollbackTrigger.P7}
    assert fires(error_signature_rate=D(6)) == frozenset()


def test_p8_slippage() -> None:
    assert fires(slippage_fills=50, slippage_worse_bps=D("3.01")) == {RollbackTrigger.P8}
    assert fires(slippage_fills=49, slippage_worse_bps=D("3.01")) == frozenset()
    assert fires(slippage_fills=50, slippage_worse_bps=D(3)) == frozenset()
    assert fires(slippage_fills=20, slippage_cost_ratio=D("1.51")) == {RollbackTrigger.P8}
    assert fires(slippage_fills=19, slippage_cost_ratio=D("1.51")) == frozenset()


def test_a_perf_trigger_reaches_rollback_trigger() -> None:
    hot = watch(perf=perf(oom_kills=2))
    assert rollback_trigger(hot, mode=BEHAVIOUR) is RollbackTrigger.P3


def test_watch_inputs() -> None:
    with pytest.raises(TypeError):
        watch(user_tap=1)
    with pytest.raises(TypeError):
        watch(perf=None)
    with pytest.raises(TypeError):
        perf(loop_lag_p99_ms=D(1))
    with pytest.raises(ValueError, match="negative"):
        perf(rss_mb=D(-1))
    with pytest.raises(ValueError, match="negative"):
        Sustained(D(1), D(-1))
    with pytest.raises(TypeError):
        fired_triggers(watch(), mode="BEHAVIOUR")  # type: ignore[arg-type]
    with pytest.raises(TypeError):
        perf_triggers(watch())  # type: ignore[arg-type]


# ---------------------------------------------------------------------------------------------
# Probation: si-design 4.13 and P11
# ---------------------------------------------------------------------------------------------

HORIZON = Horizon(events=200, days_max=21)


def measured(days: str, events: int, *, significant: bool) -> ProbationVerdict:
    return probation_verdict(
        ProbationFacts(GainClaim.MEASURED, D(days), events, HORIZON, significant)
    )


def test_a_measured_claim_passes_only_at_n_with_a_significant_gain() -> None:
    assert measured("10", 100, significant=True) == ProbationVerdict(
        Outcome.PENDING, (ProbationReason.OPEN,)
    )
    assert measured("10", 200, significant=True) == ProbationVerdict(Outcome.PASS, ())
    assert measured("10", 200, significant=False) == ProbationVerdict(
        Outcome.NO_GAIN, (ProbationReason.NOT_SIGNIFICANT,)
    )
    assert measured("21", 150, significant=True) == ProbationVerdict(
        Outcome.NO_GAIN, (ProbationReason.N_NOT_REACHED,)
    )
    assert measured("20.9", 150, significant=True).outcome is Outcome.PENDING


def test_an_unmeasured_claim_ends_unmeasured_at_14_days() -> None:
    def verdict(days: str) -> ProbationVerdict:
        return probation_verdict(
            ProbationFacts(GainClaim.UNMEASURED, D(days), 5, None, gain_significant=True)
        )

    assert verdict("13.9").outcome is Outcome.PENDING
    assert verdict("14") == ProbationVerdict(
        Outcome.UNMEASURED, (ProbationReason.UNMEASURED_CLAIM,)
    )


def test_a_change_without_a_gain_claim_passes_at_14_days() -> None:
    def verdict(days: str) -> Outcome:
        facts = ProbationFacts(None, D(days), 0, None, gain_significant=False)
        return probation_verdict(facts).outcome

    assert verdict("13") is Outcome.PENDING
    assert verdict("14") is Outcome.PASS


def test_probation_inputs() -> None:
    with pytest.raises(ValueError, match="horizon"):
        ProbationFacts(GainClaim.MEASURED, D(1), 0, None, gain_significant=False)
    with pytest.raises(ValueError, match="horizon"):
        ProbationFacts(GainClaim.UNMEASURED, D(1), 0, HORIZON, gain_significant=False)
    with pytest.raises(ValueError, match="positive"):
        Horizon(0, 5)
    with pytest.raises(TypeError):
        ProbationFacts("MEASURED", D(1), 0, HORIZON, gain_significant=False)  # type: ignore[arg-type]
    with pytest.raises(TypeError):
        ProbationFacts(GainClaim.MEASURED, D(1), 0, (200, 21), gain_significant=False)  # type: ignore[arg-type]
    with pytest.raises(TypeError):
        probation_verdict(HORIZON)  # type: ignore[arg-type]
