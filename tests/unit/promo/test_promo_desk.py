"""The L0 promotion desk composition (learning plan LE13, slice r5d): trader_domain.promo_desk.

Synthetic requests with known answers, at desk level: the LE13 test list (the M§37 golden held on
drawdown_noworse, CC3 held on cvar_noworse with its Fraction-checked tail, a missing key of each
kernel and of the evaluation interval refused with SYS.POLICY_INCOMPLETE on every evaluation, the
approval switch, a stage skip that is impossible), the LE13 mutation catalogue as executed source
mutants of the desk (LM24, promotion on hypothetical rows, the loss hold removed) plus one mutant
per desk guard, each overlapping single mutant measured beside the combined one (lesson 46), the
record's row groups pinned as a partition of promo_gate's Criterion with every row the verdict
kernel graded found in the record (R13), LR-T01 at L0 (the demotion pin holds a version under P1
until the horizon and the same snapshot passes under P2 one second after it, with the floor and
the post-demotion rows),
LR-T04 at L0 (each RK-28 flag alone holds a raise with stage, c and count kept; the move is made
at the first evaluation after release), the millisecond time bridge at its boundary, the
persistence count rule and the e-value consistency check, the request refusals and a static scan
of the module's imports and names.

Slice r6b (the round-5 review MINORs) adds: the e-value map checked when the request is built on a
DWELL evaluation of each covered gate (R3, the overlap with step 4 measured per lesson 46), the
timing against the pins (R14), the version without a champion (R9, LR-24), the floor equal to its
policy value (R8), ``counted`` as the spacing decision (R10) with the public contract slice r6c
imports pinned, a loss event with a failed criterion held on the criterion (step 7, R6, R13) and
the first ULID character of the snapshot id; each new guard and reading has its named source
mutant.

Every test here is UNRUN-PENDING-LINUX: no test runs on the Windows host (AGENTS lesson 82).
"""

import ast
import sys
import types
from collections.abc import Mapping
from dataclasses import fields, replace
from decimal import Decimal
from fractions import Fraction
from pathlib import Path
from typing import Any, Final

import pytest

from tests.architecture.rules.scope import LATER_PHASE_CLASSES
from trader_domain import promo_criteria, promo_desk, promo_gate
from trader_domain.promo_alloc import LossEventFlags, alloc_policy_from_values
from trader_domain.promo_criteria import Gate, GateCode, GateEvidence, GateTiming
from trader_domain.promo_desk import (
    ACTOR_SYSTEM,
    COVERED_GATES,
    DeskError,
    DeskReason,
    DeskRefusal,
    DeskRow,
    DeskVerdict,
    EvaluationTrigger,
    PromotionRecord,
    PromotionRequest,
    evaluate_promotion,
)
from trader_domain.promo_gate import (
    Criterion,
    EvidenceFlag,
    EvidenceRow,
    GateRefusal,
    NicheMetrics,
    PromoGateError,
    PromoPolicy,
    PromotionCase,
    PromotionVerdict,
    RowOutcome,
    cvar_r,
)
from trader_domain.promo_pin import DemotionPin, PolicyValue, demotion_pin
from trader_domain.promo_stage import (
    STAGES,
    LiveSubState,
    MoveFacts,
    MoveRefusal,
    Stage,
    StageError,
    StageRefusal,
)

D = Decimal
NS: Final = 1_000_000_000
DAY_NS: Final = 86_400 * NS
NS_PER_MS: Final = 1_000_000
ME: Final = "ver_a"
SNAPSHOT: Final = "evs_01JC3QZ8X0V5K9M2N4P6R8T0W2"
NOW_NS: Final = 10_000_000 * NS
INTERVAL_NS: Final = 86_400 * NS

VS_CHAMPION_KEYS: Final[Mapping[str, PolicyValue]] = {
    "promo.gate.vs_champion.noworse_metrics": D("0.10"),
    "promo.gate.vs_champion.noworse_metrics.drawdown": "REQUIRED",
    "promo.gate.vs_champion.noworse_metrics.tail_cvar": "REQUIRED",
    "promo.gate.vs_champion.noworse_metrics.fee_slippage_drag": "REQUIRED",
    "promo.gate.vs_champion.noworse_metrics.stability": "REQUIRED",
    "promo.gate.vs_champion.noworse_metrics.regime_robustness": "REQUIRED",
    "promo.gate.vs_champion.min_improvement": D(0),
    "promo.tail_q": D("0.05"),
    "promo.max_concurrent_challengers": 3,
    "promo.ci_level": D("0.95"),
    "promo.require_user_approval": False,
}
"""The verdict kernel's keys at the owner's proposed defaults (LR 8.3 as amended by plan 5.9)."""

GATE_KEYS: Final[Mapping[str, PolicyValue]] = {
    "promo.gate.paper_to_shadow.min_trades": D(100),
    "promo.gate.paper_to_shadow.min_days": D(14),
    "promo.gate.paper_to_shadow.min_distinct_regimes": D(2),
    "promo.gate.paper_to_shadow.min_expectancy_lcb_R": D("-0.10"),
    "promo.gate.paper_to_shadow.max_drawdown_fraction": D("0.15"),
    "promo.gate.paper_to_shadow.max_slippage_model_error": D("0.50"),
    "promo.gate.paper_to_shadow.max_unresolved_incidents": D(0),
    "promo.gate.shadow_to_controlled_live.min_trades": D(100),
    "promo.gate.shadow_to_controlled_live.min_days": D(30),
    "promo.gate.shadow_to_controlled_live.min_distinct_regimes": D(2),
    "promo.gate.shadow_to_controlled_live.min_expectancy_lcb_R": D("0.0"),
    "promo.gate.shadow_to_controlled_live.max_drawdown_fraction": D("0.12"),
    "promo.gate.shadow_to_controlled_live.max_slippage_model_error": D("0.35"),
    "promo.gate.shadow_to_controlled_live.max_unresolved_incidents": D(0),
    "promo.persistence_windows": D(3),
    "promo.eval_interval_s": D(86400),
    "promo.min_dwell_s.PAPER": D(604800),
    "promo.min_dwell_s.SHADOW": D(1209600),
    "promo.min_dwell_s.CONTROLLED_LIVE": D(1814400),
    "promo.cooldown_s.after_demotion": D(1209600),
}
"""The two covered gates (plan 5.9 PAPER forward floors, LR 8.3 SHADOW row) and their timing."""

ALLOC_KEYS: Final[Mapping[str, PolicyValue]] = {
    "promo.alloc.CONTROLLED_LIVE.cap_fraction": D("0.10"),
    "promo.alloc.FULL_LIVE.cap_fraction": D("1.00"),
    "promo.handover.champion_share": D("0.5"),
}
"""A staged share below 1.00 (LR-T04 keeps shares below 1.00 to exercise the mechanism)."""

POLICY: Final[Mapping[str, PolicyValue]] = {**VS_CHAMPION_KEYS, **GATE_KEYS, **ALLOC_KEYS}

PAPER_ROWS: Final = (
    "evidence_present",
    "evidence_admissible",
    "evidence_after_demotion",
    "min_trades",
    "min_days",
    "min_distinct_regimes",
    "min_expectancy_lcb_R",
    "max_drawdown_fraction",
    "max_slippage_model_error",
    "max_unresolved_incidents",
    "e_value_absolute",
    "drawdown_noworse",
    "cvar_noworse",
    "cost_drag_noworse",
    "stability_noworse",
    "regime_robustness_noworse",
    "paired_primary",
    "e_bh_selected",
    "loss_event_inactive",
)
"""The record rows of a fully graded paper_to_shadow evaluation, in the LR 8.5 record order:
evidence, absolute, vs-champion, loss_event_inactive (spelled independently)."""
SHADOW_ROWS: Final = tuple(name for name in PAPER_ROWS if name != "e_value_absolute")

NO_EVENT: Final = LossEventFlags(
    daily_latch=False,
    weekly_latch=False,
    breach_grace=False,
    breach_action=False,
    loss_state=False,
    warn_zone=False,
)
FLAG_NAMES: Final = tuple(flag.name for flag in fields(LossEventFlags))


def _metrics(**changed: Any) -> NicheMetrics:
    base = NicheMetrics(
        drawdown=D("0.10"),
        cvar=D("1.0"),
        cost_drag=D("0.20"),
        stability=D("0.70"),
        regime_robustness=D("0.05"),
        sharpe=D("1.2"),
        net_return=D("0.30"),
    )
    return replace(base, **changed)


PAPER_EVIDENCE: Final = GateEvidence(
    trades=120,
    span_ns=30 * DAY_NS,
    distinct_regimes=3,
    unresolved_incidents=0,
    expectancy_lcb_r=D("0.05"),
    drawdown_fraction=D("0.08"),
    slippage_model_error=D("0.20"),
    e_value=D(25),
)
SHADOW_EVIDENCE: Final = replace(PAPER_EVIDENCE, span_ns=40 * DAY_NS, e_value=None)

PAPER_FIELDS: Final[Mapping[str, Any]] = {
    "version_id": ME,
    "policy_ref": "pol_p0",
    "evidence_snapshot_id": SNAPSHOT,
    "trigger": EvaluationTrigger.EVAL_INTERVAL,
    "current_values": POLICY,
    "pins": (),
    "gate": Gate.PAPER_TO_SHADOW,
    "stage": Stage.PAPER,
    "timing": GateTiming(now_ns=NOW_NS, stage_entered_ns=0),
    "min_n_floor": 1,
    "persistence_count": 2,
    "previous_counted_ns": None,
    "gate_evidence": PAPER_EVIDENCE,
    "challenger": _metrics(),
    "champion": _metrics(),
    "paired_lcb": D("0.02"),
    "e_values": {ME: D(25)},
    "evidence_rows": (EvidenceRow(1_000), EvidenceRow(2_000)),
    "loss_flags": NO_EVENT,
    "applied_share": D(1),
    "previous_alloc_policy": alloc_policy_from_values(POLICY),
    "move_facts": MoveFacts(live_authorized=False, go_live_approved=False),
    "user_approved": False,
}
"""A paper_to_shadow request that passes every criterion with persistence: count 2 + 1 = 3."""

SHADOW_FIELDS: Final[Mapping[str, Any]] = {
    **PAPER_FIELDS,
    "gate": Gate.SHADOW_TO_CONTROLLED_LIVE,
    "stage": Stage.SHADOW,
    "gate_evidence": SHADOW_EVIDENCE,
    "move_facts": MoveFacts(live_authorized=True, go_live_approved=True),
}
"""A shadow_to_controlled_live request with both GO LIVE facts given."""


def _with(changes: Mapping[str, PolicyValue], *, drop: str | None = None) -> dict[str, PolicyValue]:
    values = {**POLICY, **changes}
    if drop is not None:
        del values[drop]
    return values


def _request(**changed: Any) -> PromotionRequest:
    return PromotionRequest(**{**PAPER_FIELDS, **changed})


def _shadow(**changed: Any) -> PromotionRequest:
    return PromotionRequest(**{**SHADOW_FIELDS, **changed})


def _row(record: PromotionRecord, name: str) -> DeskRow:
    (row,) = (row for row in record.rows if row.name == name)
    return row


def _names(record: PromotionRecord) -> tuple[str, ...]:
    return tuple(row.name for row in record.rows)


def _failed(record: PromotionRecord) -> tuple[str, ...]:
    return tuple(row.name for row in record.rows if row.outcome is RowOutcome.FAILED)


def _refusal(error: pytest.ExceptionInfo[DeskError]) -> tuple[str, str]:
    return error.value.code.value, error.value.field


def _event(name: str) -> LossEventFlags:
    return replace(NO_EVENT, **{name: True})


# --- the healthy controls -----------------------------------------------------------------------


def test_a_healthy_paper_version_is_promoted_with_every_row_in_record_order() -> None:
    record = evaluate_promotion(_request())

    assert (record.verdict, record.reason) == (DeskVerdict.PROMOTE, DeskReason.CRITERIA_PASSED)
    assert (record.from_stage, record.requested_stage, record.stage_after) == (
        Stage.PAPER,
        Stage.SHADOW,
        Stage.SHADOW,
    )
    assert _names(record) == PAPER_ROWS
    assert {row.outcome for row in record.rows} == {RowOutcome.PASSED}
    assert all(row.required for row in record.rows)
    assert not any(row.floor_applied for row in record.rows)
    assert (record.persistence_count, record.counted) == (3, True)
    assert (record.sub_state, record.move_refusals, record.waivers) == (None, (), ())
    assert (record.pins_used, record.overridden_keys) == ((), ())
    assert (record.version_id, record.policy_ref) == (ME, "pol_p0")
    assert (record.evidence_snapshot_id, record.trigger) == (
        SNAPSHOT,
        EvaluationTrigger.EVAL_INTERVAL,
    )
    assert record.actor == ACTOR_SYSTEM == "SYSTEM"
    assert Fraction(record.allocation_applied) == Fraction(record.unclamped_share) == 1
    assert record.clamped is False
    assert record.alloc_policy_in_force == alloc_policy_from_values(POLICY)
    trades = _row(record, "min_trades")
    assert (trades.observed, trades.bound) == (D(120), D(100))
    e_value = _row(record, "e_value_absolute")
    assert e_value.observed == D(25)
    assert e_value.bound is not None
    assert Fraction(e_value.bound) == 1 - Fraction(95, 100)


def test_a_healthy_shadow_version_enters_controlled_live_in_probation_at_its_cap() -> None:
    record = evaluate_promotion(_shadow())

    assert (record.verdict, record.reason) == (DeskVerdict.PROMOTE, DeskReason.CRITERIA_PASSED)
    assert (record.from_stage, record.stage_after) == (Stage.SHADOW, Stage.CONTROLLED_LIVE)
    assert record.sub_state is LiveSubState.PROBATION
    assert _names(record) == SHADOW_ROWS
    assert Fraction(record.allocation_applied) == Fraction(1, 10)
    assert record.alloc_policy_in_force == alloc_policy_from_values(POLICY)


def test_the_same_request_twice_gives_equal_records() -> None:
    first = evaluate_promotion(_request())
    second = evaluate_promotion(_request())
    held = evaluate_promotion(_shadow(loss_flags=_event("daily_latch")))

    assert first == second
    assert held == evaluate_promotion(_shadow(loss_flags=_event("daily_latch")))
    assert held != first


def test_the_request_copies_its_mappings_so_a_later_change_cannot_reach_the_evaluation() -> None:
    values = dict(POLICY)
    e_values = {ME: D(25)}
    request = _request(current_values=values, e_values=e_values, persistence_count=0)
    values["promo.persistence_windows"] = D(1)
    e_values[ME] = D(24)

    record = evaluate_promotion(request)

    # three windows still apply (a leaked 1 would PROMOTE) and no E_VALUE_MISMATCH is raised
    assert (record.verdict, record.reason) == (DeskVerdict.HOLD, DeskReason.PERSISTENCE_PENDING)
    assert record.persistence_count == 1


# --- LE13: the M§37 golden and CC3 --------------------------------------------------------------


def test_m37_golden_sharpe_up_return_up_drawdown_far_up_is_held_on_drawdown_noworse() -> None:
    golden = _metrics(sharpe=D("2.4"), net_return=D("0.90"), drawdown=D("0.35"))

    record = evaluate_promotion(_request(challenger=golden))

    assert (record.verdict, record.reason) == (DeskVerdict.HOLD, DeskReason.CRITERIA_FAILED)
    assert _failed(record) == ("drawdown_noworse",)
    row = _row(record, "drawdown_noworse")
    assert row.bound is not None
    assert (row.observed, Fraction(row.bound)) == (D("0.35"), Fraction(10, 100) * Fraction(11, 10))
    assert record.persistence_count == 0
    assert record.stage_after is Stage.PAPER
    # the same challenger with the champion's drawdown is promoted: the drawdown alone held it
    same = replace(golden, drawdown=D("0.10"))
    assert evaluate_promotion(_request(challenger=same)).verdict is DeskVerdict.PROMOTE


def _cvar_oracle(outcomes: list[Decimal], q: Fraction) -> Fraction:
    worst = -(-q.numerator * len(outcomes) // q.denominator)
    tail = sorted(Fraction(value) for value in outcomes)[:worst]
    return -sum(tail, Fraction(0)) / worst


def test_cc3_a_better_mean_with_three_percent_gap_losses_of_minus_6r_is_not_promoted() -> None:
    champion_r = [D(-1)] * 40 + [D("1.5")] * 60
    challenger_r = [D(-6)] * 3 + [D(-1)] * 37 + [D("1.85")] * 58 + [D("1.35")] * 2
    champion_mean = sum((Fraction(value) for value in champion_r), Fraction(0)) / 100
    challenger_mean = sum((Fraction(value) for value in challenger_r), Fraction(0)) / 100
    assert challenger_mean - champion_mean == Fraction(5, 100)
    assert sum(1 for value in challenger_r if value == D(-6)) == 3
    champion_cvar = cvar_r(champion_r, D("0.05"))
    challenger_cvar = cvar_r(challenger_r, D("0.05"))
    assert Fraction(champion_cvar) == _cvar_oracle(champion_r, Fraction(5, 100)) == 1
    assert Fraction(challenger_cvar) == _cvar_oracle(challenger_r, Fraction(5, 100)) == 4

    record = evaluate_promotion(
        _request(
            challenger=_metrics(cvar=challenger_cvar, net_return=D("0.55")),
            champion=_metrics(cvar=champion_cvar, net_return=D("0.50")),
            paired_lcb=D("0.01"),
        )
    )

    assert (record.verdict, record.reason) == (DeskVerdict.HOLD, DeskReason.CRITERIA_FAILED)
    assert _failed(record) == ("cvar_noworse",)
    row = _row(record, "cvar_noworse")
    assert row.bound is not None
    assert Fraction(row.bound) == Fraction(11, 10)


# --- LE13: a missing policy key -----------------------------------------------------------------

MISSING_KEYS: Final = (
    "promo.tail_q",
    "promo.gate.paper_to_shadow.min_trades",
    "promo.handover.champion_share",
    "promo.eval_interval_s",
)
"""One key read by each consumer: the verdict kernel, the gate criteria, the allocation kernel
and the desk's own read of the evaluation interval (R2)."""


@pytest.mark.parametrize("key", MISSING_KEYS)
@pytest.mark.parametrize("dwell_met", [True, False])
def test_a_missing_key_is_policy_incomplete_naming_it_on_every_evaluation(
    key: str, dwell_met: bool
) -> None:
    """R1: every key is read before the dwell branch, so the DWELL_NOT_MET evaluation refuses a
    missing key too. Control: the complete policy at the same timing gives a record."""
    timing = GateTiming(now_ns=NOW_NS, stage_entered_ns=0 if dwell_met else NOW_NS)
    complete = _request(timing=timing)
    incomplete = _request(timing=timing, current_values=_with({}, drop=key))
    expected = DeskReason.CRITERIA_PASSED if dwell_met else DeskReason.DWELL_NOT_MET
    assert evaluate_promotion(complete).reason is expected

    with pytest.raises(PromoGateError) as error:
        evaluate_promotion(incomplete)

    assert (error.value.code, error.value.key) == (GateRefusal.POLICY_INCOMPLETE, key)


# --- LE13: the approval switch ------------------------------------------------------------------


def test_the_approval_switch_holds_until_the_user_taps_and_never_upgrades_a_held_version() -> None:
    switched_on = _with({"promo.require_user_approval": True})

    pending = evaluate_promotion(_request(current_values=switched_on))
    approved = evaluate_promotion(_request(current_values=switched_on, user_approved=True))
    off = evaluate_promotion(_request())
    off_tapped = evaluate_promotion(_request(user_approved=True))
    held = evaluate_promotion(
        _request(
            current_values=switched_on,
            user_approved=True,
            challenger=_metrics(drawdown=D("0.35")),
        )
    )

    assert (pending.verdict, pending.reason) == (DeskVerdict.HOLD, DeskReason.APPROVAL_PENDING)
    assert (pending.stage_after, pending.persistence_count) == (Stage.PAPER, 3)
    assert {row.outcome for row in pending.rows} == {RowOutcome.PASSED}
    assert (approved.verdict, approved.reason) == (DeskVerdict.PROMOTE, DeskReason.USER_APPROVED)
    assert approved.stage_after is Stage.SHADOW
    assert (off.verdict, off.reason) == (DeskVerdict.PROMOTE, DeskReason.CRITERIA_PASSED)
    assert (off_tapped.verdict, off_tapped.reason) == (off.verdict, off.reason)
    assert (held.verdict, held.reason) == (DeskVerdict.HOLD, DeskReason.CRITERIA_FAILED)


# --- LE13: a stage skip is impossible -----------------------------------------------------------

COVERED: Final = (Gate.PAPER_TO_SHADOW, Gate.SHADOW_TO_CONTROLLED_LIVE)
UNCOVERED: Final = (
    Gate.LAB_TO_PAPER,
    Gate.OBSERVE_TO_PAPER,
    Gate.CONTROLLED_LIVE_TO_FULL_LIVE,
)
MISMATCHED: Final = tuple(
    (gate, stage)
    for gate in COVERED
    for stage in Stage
    if stage.value != promo_criteria._HELD_STAGE[gate]
)


def test_the_covered_gates_are_exactly_the_two_vs_champion_gates() -> None:
    assert COVERED_GATES == COVERED
    assert set(COVERED) | set(UNCOVERED) == set(Gate)
    assert len(MISMATCHED) == 2 * (len(Stage) - 1)


@pytest.mark.parametrize("stage", list(Stage))
@pytest.mark.parametrize("gate", UNCOVERED)
def test_an_uncovered_gate_is_refused_at_every_stage(gate: Gate, stage: Stage) -> None:
    request = _request(gate=gate, stage=stage)

    with pytest.raises(DeskError) as error:
        evaluate_promotion(request)

    assert _refusal(error) == ("GATE_NOT_COVERED", "gate")


@pytest.mark.parametrize(("gate", "stage"), MISMATCHED)
def test_a_stage_that_is_not_the_held_stage_of_its_gate_is_refused(
    gate: Gate, stage: Stage
) -> None:
    request = _request(gate=gate, stage=stage)

    with pytest.raises(DeskError) as error:
        evaluate_promotion(request)

    assert _refusal(error) == ("STAGE_MISMATCH", "stage")
    assert error.value.code is DeskRefusal.STAGE_MISMATCH
    assert str(error.value) == "promotion desk refused: STAGE_MISMATCH (stage)"


@pytest.mark.parametrize("gate", COVERED)
def test_every_covered_gate_requests_exactly_the_next_rung_of_its_held_stage(gate: Gate) -> None:
    held = Stage(promo_criteria._HELD_STAGE[gate])
    next_rung = Stage(STAGES[STAGES.index(held.value) + 1])
    base = PAPER_FIELDS if gate is Gate.PAPER_TO_SHADOW else SHADOW_FIELDS

    record = evaluate_promotion(PromotionRequest(**base))

    assert (record.from_stage, record.requested_stage) == (held, next_rung)
    assert (record.verdict, record.stage_after) == (DeskVerdict.PROMOTE, next_rung)


# --- the request --------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("version_id", ""),
        ("version_id", 7),
        ("policy_ref", ""),
        ("evidence_snapshot_id", "evs_" + "0" * 25),
        ("evidence_snapshot_id", "evs_" + "0" * 27),
        ("evidence_snapshot_id", "evs_01JC3QZ8X0V5K9M2N4P6R8T0WI"),
        ("evidence_snapshot_id", "evs_01jc3qz8x0v5k9m2n4p6r8t0w2"),
        ("evidence_snapshot_id", "prm_01JC3QZ8X0V5K9M2N4P6R8T0W2"),
        ("evidence_snapshot_id", SNAPSHOT + "\n"),
        ("evidence_snapshot_id", None),
        ("trigger", "EVAL_INTERVAL"),
        ("current_values", [("promo.tail_q", D("0.05"))]),
        ("pins", []),
        ("pins", (None,)),
        ("gate", "paper_to_shadow"),
        ("stage", "PAPER"),
        ("timing", None),
        ("min_n_floor", True),
        ("persistence_count", D(2)),
        ("previous_counted_ns", True),
        ("gate_evidence", None),
        ("challenger", None),
        ("champion", "champion"),
        ("paired_lcb", 0.02),
        ("e_values", None),
        ("evidence_rows", [EvidenceRow(1_000)]),
        ("evidence_rows", (1_000,)),
        ("loss_flags", None),
        ("applied_share", 1),
        ("previous_alloc_policy", None),
        ("move_facts", None),
        ("user_approved", 1),
    ],
)
def test_a_request_field_of_another_type_is_refused_naming_it(field: str, value: object) -> None:
    changed: dict[str, Any] = {**PAPER_FIELDS, field: value}

    with pytest.raises(DeskError) as error:
        PromotionRequest(**changed)

    assert _refusal(error) == ("INPUT", field)


SNAPSHOT_TAIL: Final = SNAPSHOT[5:]
"""The 25 ULID characters of SNAPSHOT after its first one."""


@pytest.mark.parametrize("first", ["8", "Z"])
def test_a_snapshot_id_whose_first_ulid_character_is_above_7_is_refused(first: str) -> None:
    """A ULID is 128 bits in 26 base32 characters, so its first one carries 3 bits (0 to 7).
    Controls: 0 and 7 are accepted. Mutant ``snapshot_first_char_open`` is measured below."""
    accepted = [f"evs_{character}{SNAPSHOT_TAIL}" for character in "07"]
    refused = {**PAPER_FIELDS, "evidence_snapshot_id": f"evs_{first}{SNAPSHOT_TAIL}"}
    records = [evaluate_promotion(_request(evidence_snapshot_id=sid)) for sid in accepted]

    assert accepted[0] == SNAPSHOT
    assert [record.evidence_snapshot_id for record in records] == accepted
    with pytest.raises(DeskError) as error:
        PromotionRequest(**refused)
    assert _refusal(error) == ("INPUT", "evidence_snapshot_id")


def test_only_a_request_is_evaluated() -> None:
    not_a_request: Any = dict(PAPER_FIELDS)

    with pytest.raises(DeskError) as error:
        evaluate_promotion(not_a_request)

    assert _refusal(error) == ("INPUT", "request")


def test_a_kernel_refusal_propagates_unchanged() -> None:
    missing_fact = _shadow(move_facts=MoveFacts(live_authorized=None, go_live_approved=True))
    wrong_share = _request(applied_share=D("0.5"))
    held_wrong_share = _request(
        applied_share=D("0.5"), timing=GateTiming(now_ns=NOW_NS, stage_entered_ns=NOW_NS)
    )

    with pytest.raises(StageError) as stage_error:
        evaluate_promotion(missing_fact)
    with pytest.raises(PromoGateError) as share_error:
        evaluate_promotion(wrong_share)
    with pytest.raises(PromoGateError) as held_error:
        evaluate_promotion(held_wrong_share)

    assert (stage_error.value.code, stage_error.value.field) == (
        StageRefusal.FACT_MISSING,
        "live_authorized",
    )
    # c is 1 off the live tiers (LR-45): applied 0.5 at PAPER is refused on every path
    assert (share_error.value.code, share_error.value.key) == (GateRefusal.INPUT, None)
    assert (held_error.value.code, held_error.value.key) == (GateRefusal.INPUT, None)


# --- dwell, REJECT and the ladder ---------------------------------------------------------------


def test_dwell_not_met_is_hold_with_no_row_graded_and_the_count_kept() -> None:
    request = _request(timing=GateTiming(now_ns=NOW_NS, stage_entered_ns=NOW_NS - 1))

    record = evaluate_promotion(request)

    assert (record.verdict, record.reason) == (DeskVerdict.HOLD, DeskReason.DWELL_NOT_MET)
    assert record.reason.value == GateCode.DWELL_NOT_MET.value == "PROMO.DWELL_NOT_MET"
    assert (record.rows, record.waivers, record.move_refusals) == ((), (), ())
    assert (record.persistence_count, record.counted) == (2, True)
    assert (record.stage_after, record.sub_state) == (Stage.PAPER, None)
    assert Fraction(record.allocation_applied) == 1
    assert record.alloc_policy_in_force == alloc_policy_from_values(POLICY)


@pytest.mark.parametrize(
    ("rows", "reason"),
    [
        ((), DeskReason.EVIDENCE_EMPTY),
        (
            (EvidenceRow(1_000), EvidenceRow(2_000, frozenset({EvidenceFlag.HYPOTHETICAL}))),
            DeskReason.EVIDENCE_INADMISSIBLE,
        ),
        (
            (EvidenceRow(1_000, frozenset({EvidenceFlag.LEAKY_REPLAY})),),
            DeskReason.EVIDENCE_INADMISSIBLE,
        ),
        (
            (EvidenceRow(1_000, frozenset({EvidenceFlag.QUALITY_FLAGGED})),),
            DeskReason.EVIDENCE_INADMISSIBLE,
        ),
    ],
)
def test_inadmissible_or_missing_evidence_is_reject_with_the_count_reset(
    rows: tuple[EvidenceRow, ...], reason: DeskReason
) -> None:
    record = evaluate_promotion(_request(evidence_rows=rows))

    assert (record.verdict, record.reason) == (DeskVerdict.REJECT, reason)
    assert record.persistence_count == 0
    assert record.stage_after is Stage.PAPER
    # the evidence rows and the absolute rows graded before the verdict; no vs-champion row
    assert _names(record) == PAPER_ROWS[:11]


def test_a_live_move_without_the_go_live_facts_is_held_with_every_refusal_listed() -> None:
    neither = evaluate_promotion(
        _shadow(move_facts=MoveFacts(live_authorized=False, go_live_approved=False))
    )
    authorized = evaluate_promotion(
        _shadow(move_facts=MoveFacts(live_authorized=True, go_live_approved=False))
    )

    assert (neither.verdict, neither.reason) == (DeskVerdict.HOLD, DeskReason.MOVE_REFUSED)
    assert neither.move_refusals == (
        MoveRefusal.LIVE_NOT_AUTHORIZED,
        MoveRefusal.GO_LIVE_NOT_APPROVED,
    )
    assert (neither.stage_after, neither.persistence_count, neither.sub_state) == (
        Stage.SHADOW,
        3,
        None,
    )
    assert Fraction(neither.allocation_applied) == 1
    assert authorized.move_refusals == (MoveRefusal.GO_LIVE_NOT_APPROVED,)


VS_CHAMPION_ROWS: Final = PAPER_ROWS[11:17]
"""The five veto rows and paired_primary: NOT_APPLIED in a niche without a champion."""


def test_without_a_champion_the_version_is_promoted_on_the_absolute_gates() -> None:
    """R9, LR-24: with no champion the veto and paired rows are NOT_APPLIED yet required, the
    version is promoted on the absolute gates and e-BH, and an e-BH failure still holds it.
    Mutants ``not_applied_unrequired`` and LM24 are measured below."""
    promoted = evaluate_promotion(_request(champion=None))
    held = evaluate_promotion(_shadow(champion=None, **E_BH_ONLY))

    assert (promoted.verdict, promoted.reason) == (DeskVerdict.PROMOTE, DeskReason.CRITERIA_PASSED)
    assert (promoted.stage_after, promoted.persistence_count) == (Stage.SHADOW, 3)
    assert _names(promoted) == PAPER_ROWS
    assert [
        (row.outcome, row.required, row.floor_applied, row.bound)
        for row in promoted.rows
        if row.name in VS_CHAMPION_ROWS
    ] == [(RowOutcome.NOT_APPLIED, True, False, None)] * len(VS_CHAMPION_ROWS)
    assert {row.outcome for row in promoted.rows if row.name not in VS_CHAMPION_ROWS} == {
        RowOutcome.PASSED
    }
    assert _row(promoted, "paired_primary").observed == PAPER_FIELDS["paired_lcb"]
    assert (held.verdict, held.reason) == (DeskVerdict.HOLD, DeskReason.CRITERIA_FAILED)
    assert _failed(held) == ("e_bh_selected",)
    assert (held.persistence_count, held.stage_after) == (0, Stage.SHADOW)
    assert {_row(held, name).outcome for name in VS_CHAMPION_ROWS} == {RowOutcome.NOT_APPLIED}


# --- persistence (LR 8.2, LR-32 count rule) -----------------------------------------------------


def test_an_absolute_pass_with_a_vs_champion_failure_resets_the_count_to_zero() -> None:
    """8.2: all criteria pass in consecutive evaluations. The gate advanced the count on the
    absolute rows alone (2 + 1 = 3, PASSED); the desk resets it. Mutant ``count_kept`` keeps 3."""
    golden = _request(challenger=_metrics(drawdown=D("0.35")))
    absolute = promo_criteria.evaluate_gate(
        Gate.PAPER_TO_SHADOW,
        POLICY,
        PAPER_EVIDENCE,
        PAPER_FIELDS["timing"],
        min_n_floor=1,
        persistence_count=2,
        counted=True,
    )
    assert (absolute.code, absolute.persistence_count) == (GateCode.CRITERIA_PASSED, 3)

    record = evaluate_promotion(golden)

    assert record.persistence_count == 0
    assert _failed(record) == ("drawdown_noworse",)
    assert {row.outcome for row in record.rows if row.name in PAPER_ROWS[3:11]} == {
        RowOutcome.PASSED
    }


@pytest.mark.parametrize(
    "trigger", [EvaluationTrigger.TRADE_COMPLETED, EvaluationTrigger.STRATEGY_EVALUATION]
)
def test_a_refresh_trigger_adds_no_count(trigger: EvaluationTrigger) -> None:
    refreshed = evaluate_promotion(_request(trigger=trigger, persistence_count=1))
    interval = evaluate_promotion(_request(persistence_count=1))
    at_the_window = evaluate_promotion(_request(trigger=trigger, persistence_count=2))

    assert (refreshed.persistence_count, refreshed.counted) == (1, False)
    assert refreshed.reason is DeskReason.PERSISTENCE_PENDING
    assert (interval.persistence_count, interval.counted) == (2, True)
    # one count short of the window, a refresh never completes it
    assert (at_the_window.persistence_count, at_the_window.reason) == (
        2,
        DeskReason.PERSISTENCE_PENDING,
    )


def test_an_interval_evaluation_closer_than_the_interval_adds_no_count() -> None:
    close = evaluate_promotion(
        _request(persistence_count=1, previous_counted_ns=NOW_NS - INTERVAL_NS + 1)
    )
    spaced = evaluate_promotion(
        _request(persistence_count=1, previous_counted_ns=NOW_NS - INTERVAL_NS)
    )

    assert (close.persistence_count, close.counted) == (1, False)
    assert (spaced.persistence_count, spaced.counted) == (2, True)


COUNTED_CASES: Final[tuple[Mapping[str, Any], ...]] = (
    {"timing": GateTiming(now_ns=NOW_NS, stage_entered_ns=NOW_NS)},
    {"challenger": _metrics(drawdown=D("0.35"))},
    {},
)
"""A DWELL_NOT_MET, a CRITERIA_FAILED and a PROMOTE evaluation, each spaced (EVAL_INTERVAL with
no previous counted evaluation)."""


def test_counted_is_the_spacing_decision_not_a_count_added() -> None:
    """R10: ``counted`` is true on the DWELL_NOT_MET record (count kept at 2) and on the
    CRITERIA_FAILED record (count reset to 0) as on the PROMOTE one (count 3); the core
    advances previous_counted_ns only where the count increased. Mutant
    ``counted_as_count_increase`` is measured below."""
    before = PAPER_FIELDS["persistence_count"]

    dwell, failed, promoted = (evaluate_promotion(_request(**case)) for case in COUNTED_CASES)

    assert before == 2
    assert (dwell.reason, dwell.counted, dwell.persistence_count) == (
        DeskReason.DWELL_NOT_MET,
        True,
        2,
    )
    assert (failed.reason, failed.counted, failed.persistence_count) == (
        DeskReason.CRITERIA_FAILED,
        True,
        0,
    )
    assert (promoted.reason, promoted.counted, promoted.persistence_count) == (
        DeskReason.CRITERIA_PASSED,
        True,
        3,
    )
    increased = [record.persistence_count > before for record in (dwell, failed, promoted)]
    assert increased == [False, False, True]


PUBLIC_NAMES: Final = frozenset(
    {
        "ACTOR_SYSTEM",
        "COVERED_GATES",
        "DeskError",
        "DeskReason",
        "DeskRefusal",
        "DeskRow",
        "DeskVerdict",
        "EvaluationTrigger",
        "PromotionRecord",
        "PromotionRequest",
        "evaluate_promotion",
    }
)
RECORD_FIELDS: Final = (
    "version_id",
    "from_stage",
    "requested_stage",
    "stage_after",
    "trigger",
    "policy_ref",
    "pins_used",
    "overridden_keys",
    "evidence_snapshot_id",
    "rows",
    "waivers",
    "verdict",
    "reason",
    "move_refusals",
    "persistence_count",
    "counted",
    "sub_state",
    "actor",
    "allocation_applied",
    "unclamped_share",
    "clamped",
    "alloc_policy_in_force",
)
"""The LR 8.5 record fields in their order (slice r6c imports the record)."""


def test_the_public_contract_slice_r6c_imports_is_unchanged() -> None:
    """The names of ``__all__``, the record and row fields, the enum members and the error
    slots, spelled independently: a rename or a removal turns this RED for review."""
    assert len(promo_desk.__all__) == len(PUBLIC_NAMES)
    assert set(promo_desk.__all__) == PUBLIC_NAMES
    assert tuple(field.name for field in fields(PromotionRecord)) == RECORD_FIELDS
    assert tuple(field.name for field in fields(DeskRow)) == (
        "name",
        "required",
        "floor_applied",
        "observed",
        "bound",
        "outcome",
    )
    assert [member.value for member in DeskVerdict] == ["PROMOTE", "HOLD", "REJECT", "DEMOTE"]
    assert [member.value for member in DeskRefusal] == [
        "GATE_NOT_COVERED",
        "STAGE_MISMATCH",
        "E_VALUE_MISMATCH",
        "INPUT",
    ]
    assert [member.value for member in EvaluationTrigger] == [
        "EVAL_INTERVAL",
        "TRADE_COMPLETED",
        "STRATEGY_EVALUATION",
    ]
    assert [member.value for member in DeskReason] == [
        "CRITERIA_PASSED",
        "USER_APPROVED",
        "PROMO.DWELL_NOT_MET",
        "CRITERIA_FAILED",
        "PERSISTENCE_PENDING",
        "LOSS_EVENT_ACTIVE",
        "MOVE_REFUSED",
        "APPROVAL_PENDING",
        "EVIDENCE_EMPTY",
        "EVIDENCE_INADMISSIBLE",
        "EVIDENCE_PRE_DEMOTION",
    ]
    assert DeskError.__slots__ == ("code", "field")


# --- the e-value consistency check (step 4, R3) -------------------------------------------------


@pytest.mark.parametrize(
    ("e_values", "stage_entered_ns"),
    [
        ({ME: D(24)}, 0),
        ({ME: D(24)}, NOW_NS),
        ({ME: D(24), "ver_b": D(25)}, NOW_NS),
    ],
)
def test_a_paper_e_value_that_is_not_the_version_s_e_bh_value_is_refused(
    e_values: Mapping[str, Decimal], stage_entered_ns: int
) -> None:
    """A version absent from the map is refused earlier, when the request is built (R3; the
    tests of the e-value map below)."""
    request = _request(
        e_values=e_values, timing=GateTiming(now_ns=NOW_NS, stage_entered_ns=stage_entered_ns)
    )

    with pytest.raises(DeskError) as error:
        evaluate_promotion(request)

    assert _refusal(error) == ("E_VALUE_MISMATCH", "gate_evidence.e_value")


def test_the_e_value_check_compares_numbers_and_only_on_the_gate_that_grades_it() -> None:
    same_number = evaluate_promotion(_request(e_values={ME: D("25.0")}))
    shadow = evaluate_promotion(_shadow(e_values={ME: D(25)}))

    assert same_number.verdict is DeskVerdict.PROMOTE
    assert SHADOW_EVIDENCE.e_value is None
    assert shadow.verdict is DeskVerdict.PROMOTE


DWELL_TIMING: Final = GateTiming(now_ns=NOW_NS, stage_entered_ns=NOW_NS)
"""Dwell not met at both covered gates: the evaluation reaches no verdict kernel."""
GATE_BASES: Final = (
    pytest.param(PAPER_FIELDS, id="paper_to_shadow"),
    pytest.param(SHADOW_FIELDS, id="shadow_to_controlled_live"),
)
BAD_E_VALUES: Final = (
    pytest.param({ME: D("sNaN")}, id="snan"),
    pytest.param({ME: 25.0}, id="float"),
    pytest.param({ME: D(-1)}, id="negative"),
    pytest.param({ME: D(25), "": D(1)}, id="empty_key"),
    pytest.param({ME: D(25), 7: D(1)}, id="int_key"),
    pytest.param({"ver_b": D(25)}, id="missing_version"),
)
VALID_E_VALUES: Final[Mapping[str, Decimal]] = {ME: D(25), "ver_b": D(0)}
"""The version's own e-value and another version's at the lower bound 0 of the domain."""


@pytest.mark.parametrize("e_values", BAD_E_VALUES)
@pytest.mark.parametrize("base", GATE_BASES)
def test_an_invalid_e_value_map_is_refused_on_a_dwell_evaluation_of_each_gate(
    base: Mapping[str, Any], e_values: Mapping[object, object]
) -> None:
    """R3: every key a non-empty str, every value an exact finite Decimal that is not negative,
    the version among the keys; checked when the request is built, so the DWELL_NOT_MET
    evaluation, which reaches no verdict kernel, refuses it too. Control: the same DWELL request
    with a valid map is held DWELL_NOT_MET."""
    valid = PromotionRequest(**{**base, "timing": DWELL_TIMING, "e_values": VALID_E_VALUES})
    refused: dict[str, Any] = {**base, "timing": DWELL_TIMING, "e_values": e_values}
    record = evaluate_promotion(valid)
    assert (record.verdict, record.reason) == (DeskVerdict.HOLD, DeskReason.DWELL_NOT_MET)

    with pytest.raises(DeskError) as error:
        PromotionRequest(**refused)

    assert _refusal(error) == ("INPUT", "e_values")


# --- LR-T01 at L0: the demotion pin (LR-44) -----------------------------------------------------

T_DEMOTE_NS: Final = 5_000_000 * NS
T_DEMOTE_MS: Final = 5_000_000_000
HORIZON_NS: Final = T_DEMOTE_NS + 1_209_600 * NS
"""max(cooldown 1209600 s, PAPER dwell 604800 s) of P1 after the demotion."""

P1: Final[Mapping[str, PolicyValue]] = {
    **POLICY,
    "promo.require_user_approval": True,
    "promo.alloc.FULL_LIVE.cap_fraction": D("0.80"),
}
LOOSER: Final[Mapping[str, PolicyValue]] = {
    "promo.cooldown_s.after_demotion": D(0),
    "promo.min_dwell_s.PAPER": D(0),
    "promo.min_dwell_s.SHADOW": D(0),
    "promo.min_dwell_s.CONTROLLED_LIVE": D(0),
    "promo.persistence_windows": D(1),
    "promo.eval_interval_s": D(3600),
    "promo.ci_level": D("0.90"),
    "promo.gate.paper_to_shadow.min_trades": D(40),
    "promo.gate.paper_to_shadow.min_days": D(7),
    "promo.gate.paper_to_shadow.min_distinct_regimes": D(1),
    "promo.gate.paper_to_shadow.min_expectancy_lcb_R": D("-0.20"),
    "promo.gate.paper_to_shadow.max_drawdown_fraction": D("0.25"),
    "promo.gate.paper_to_shadow.max_slippage_model_error": "NOT_REQUIRED",
    "promo.gate.paper_to_shadow.max_unresolved_incidents": D(1),
    "promo.gate.shadow_to_controlled_live.min_trades": D(90),
    "promo.gate.shadow_to_controlled_live.min_days": D(20),
    "promo.gate.shadow_to_controlled_live.min_distinct_regimes": D(1),
    "promo.gate.shadow_to_controlled_live.min_expectancy_lcb_R": "NOT_REQUIRED",
    "promo.gate.shadow_to_controlled_live.max_drawdown_fraction": D("0.20"),
    "promo.gate.shadow_to_controlled_live.max_slippage_model_error": D("0.50"),
    "promo.gate.shadow_to_controlled_live.max_unresolved_incidents": D(1),
    "promo.gate.vs_champion.noworse_metrics": D("0.20"),
    "promo.gate.vs_champion.min_improvement": D("-0.01"),
    "promo.tail_q": D("0.10"),
    "promo.max_concurrent_challengers": 4,
    "promo.require_user_approval": False,
    "promo.alloc.CONTROLLED_LIVE.cap_fraction": D("0.20"),
    "promo.alloc.FULL_LIVE.cap_fraction": D("1.00"),
    "promo.handover.champion_share": D("0.75"),
}
"""Each key of P1 that can move, moved in its LOOSEN direction (LR-T01): durations 0, the
persistence windows 1, ``min_*`` and ``ci_level`` lowered, thresholds and caps raised, two
criteria NOT_REQUIRED, the approval tap OFF. The no-worse members stay REQUIRED (M§37)."""
P2: Final[Mapping[str, PolicyValue]] = {**P1, **LOOSER}

LR_T01_SNAPSHOT: Final = GateEvidence(
    trades=45,
    span_ns=10 * DAY_NS,
    distinct_regimes=2,
    unresolved_incidents=1,
    expectancy_lcb_r=D("-0.15"),
    drawdown_fraction=D("0.20"),
    slippage_model_error=D("0.60"),
    e_value=D(15),
)
"""Passes P2 (40, 7 days, 1 regime, -0.20, 0.25, slippage waived, 1 incident, e * 0.10 = 1.5)
and fails P1 (100, 14 days, -0.10, 0.15, 0.50, 0 incidents, e * 0.05 = 0.75, e-BH at 20)."""


def _pin_p1() -> DemotionPin:
    return demotion_pin("pol_p1", P1, T_DEMOTE_NS, "PAPER")


def _t01_timing(now_ns: int, last_demotion_ns: int | None = T_DEMOTE_NS) -> GateTiming:
    return GateTiming(
        now_ns=now_ns, stage_entered_ns=T_DEMOTE_NS, last_demotion_ns=last_demotion_ns
    )


def _lr_t01_fields(now_ns: int) -> dict[str, Any]:
    """The LR-T01 request fields of version V, demoted under P1 and evaluated under P2."""
    return {
        **PAPER_FIELDS,
        "policy_ref": "pol_p2",
        "current_values": P2,
        "pins": (_pin_p1(),),
        "timing": _t01_timing(now_ns),
        "persistence_count": 0,
        "gate_evidence": LR_T01_SNAPSHOT,
        "e_values": {ME: D(15)},
        "evidence_rows": (EvidenceRow(T_DEMOTE_MS + 1), EvidenceRow(T_DEMOTE_MS + 2)),
        "previous_alloc_policy": alloc_policy_from_values(P1),
    }


def _lr_t01(now_ns: int, **changed: Any) -> PromotionRequest:
    return PromotionRequest(**{**_lr_t01_fields(now_ns), **changed})


def test_lr_t01_the_pin_holds_v_and_the_snapshot_passes_p2_after_the_horizon() -> None:
    assert _pin_p1().horizon_ns == HORIZON_NS
    assert T_DEMOTE_MS * NS_PER_MS == T_DEMOTE_NS

    pinned = evaluate_promotion(_lr_t01(T_DEMOTE_NS + NS))
    after = evaluate_promotion(_lr_t01(HORIZON_NS + NS))

    assert (pinned.verdict, pinned.reason) == (DeskVerdict.HOLD, DeskReason.DWELL_NOT_MET)
    assert pinned.pins_used == ("pol_p1",)
    assert pinned.overridden_keys == tuple(sorted(LOOSER))
    assert (pinned.rows, pinned.persistence_count) == ((), 0)
    assert pinned.alloc_policy_in_force == alloc_policy_from_values(P1)
    assert (after.verdict, after.reason) == (DeskVerdict.PROMOTE, DeskReason.CRITERIA_PASSED)
    assert (after.pins_used, after.overridden_keys) == ((), ())
    assert (after.stage_after, after.persistence_count) == (Stage.SHADOW, 1)
    assert after.waivers == ("max_slippage_model_error",)
    waived = _row(after, "max_slippage_model_error")
    assert (waived.required, waived.outcome, waived.observed) == (
        False,
        RowOutcome.NOT_APPLIED,
        D("0.60"),
    )
    assert after.alloc_policy_in_force == alloc_policy_from_values(P2)


def test_lr_t01_the_snapshot_fails_p1_and_passes_p2_without_a_pin() -> None:
    """Controls: the same snapshot under P1 alone is held on eight criteria, and a version W with
    no pin is graded under P2 at once (LR-T01 d), so the pin alone held V."""
    under_p1 = evaluate_promotion(_lr_t01(HORIZON_NS + NS, current_values=P1, pins=()))
    unpinned = evaluate_promotion(_lr_t01(T_DEMOTE_NS + NS, pins=()))

    assert (under_p1.verdict, under_p1.reason) == (DeskVerdict.HOLD, DeskReason.CRITERIA_FAILED)
    assert _failed(under_p1) == (
        "min_trades",
        "min_days",
        "min_expectancy_lcb_R",
        "max_drawdown_fraction",
        "max_slippage_model_error",
        "max_unresolved_incidents",
        "e_value_absolute",
        "e_bh_selected",
    )
    assert (unpinned.verdict, unpinned.pins_used) == (DeskVerdict.PROMOTE, ())


def test_lr_t01_the_evidence_floor_still_applies_after_the_horizon() -> None:
    """A min_n_floor of 46 is above P2's 40 trades and the snapshot's 45: the floor raises all
    three sample-size bounds (R8), and the version is held."""
    floored = evaluate_promotion(_lr_t01(HORIZON_NS + NS, min_n_floor=46))
    plain = evaluate_promotion(_lr_t01(HORIZON_NS + NS))

    assert (floored.verdict, floored.reason) == (DeskVerdict.HOLD, DeskReason.CRITERIA_FAILED)
    trades = _row(floored, "min_trades")
    assert (trades.outcome, trades.bound, trades.floor_applied) == (
        RowOutcome.FAILED,
        D(46),
        True,
    )
    assert _row(floored, "min_days").floor_applied is True
    assert _row(floored, "min_distinct_regimes").floor_applied is True
    assert _row(floored, "max_drawdown_fraction").floor_applied is False
    assert floored.persistence_count == 0
    assert not any(row.floor_applied for row in plain.rows)


@pytest.mark.parametrize("recorded_ms", [T_DEMOTE_MS, T_DEMOTE_MS - 1])
def test_lr_t01_a_row_recorded_at_or_before_the_demotion_is_reject(recorded_ms: int) -> None:
    rows = (EvidenceRow(recorded_ms), EvidenceRow(T_DEMOTE_MS + 2))

    record = evaluate_promotion(_lr_t01(HORIZON_NS + NS, evidence_rows=rows))

    assert (record.verdict, record.reason) == (DeskVerdict.REJECT, DeskReason.EVIDENCE_PRE_DEMOTION)
    assert record.persistence_count == 0
    assert _row(record, "evidence_after_demotion").outcome is RowOutcome.FAILED


def test_lr_t01_replay_of_the_same_request_reproduces_every_record() -> None:
    for now_ns in (T_DEMOTE_NS + NS, HORIZON_NS, HORIZON_NS + NS):
        assert evaluate_promotion(_lr_t01(now_ns)) == evaluate_promotion(_lr_t01(now_ns))


def test_a_floor_equal_to_the_policy_value_is_not_applied() -> None:
    """R8 at its boundary: P2 sets min_trades to 40, so a min_n_floor of 40 bounds the row at 40
    with floor_applied false, while it raises min_days (7) and min_distinct_regimes (1).
    Mutant ``floor_at_equality`` (``>`` made ``>=``) is measured below."""
    assert P2["promo.gate.paper_to_shadow.min_trades"] == D(40)

    record = evaluate_promotion(_lr_t01(HORIZON_NS + NS, min_n_floor=40))

    trades = _row(record, "min_trades")
    assert (trades.bound, trades.outcome, trades.floor_applied) == (
        D(40),
        RowOutcome.PASSED,
        False,
    )
    assert _row(record, "min_days").floor_applied is True
    assert _row(record, "min_distinct_regimes").floor_applied is True


# --- the timing against the pins (R14) ----------------------------------------------------------


def test_pins_need_a_last_demotion_at_or_after_the_demotion_of_each_pin() -> None:
    """R14: a pin records one demotion, so pins without a last demotion, or a pin demoted after
    it, are refused INPUT naming ``timing``. Controls: the last demotion equal to the pin's (the
    LR-T01 request) and after it are graded, and no pin needs no last demotion."""
    now_ns = HORIZON_NS + NS
    assert _pin_p1().demoted_at_ns == T_DEMOTE_NS
    no_demotion = {**_lr_t01_fields(now_ns), "timing": _t01_timing(now_ns, None)}
    before_the_pin = {**_lr_t01_fields(now_ns), "timing": _t01_timing(now_ns, T_DEMOTE_NS - 1)}

    equal = evaluate_promotion(_lr_t01(now_ns))
    later = evaluate_promotion(_lr_t01(now_ns, timing=_t01_timing(now_ns, T_DEMOTE_NS + 1)))
    unpinned = evaluate_promotion(_lr_t01(now_ns, pins=(), timing=_t01_timing(now_ns, None)))

    for record in (equal, later, unpinned):
        assert (record.verdict, record.reason) == (DeskVerdict.PROMOTE, DeskReason.CRITERIA_PASSED)
    for refused in (no_demotion, before_the_pin):
        with pytest.raises(DeskError) as error:
            PromotionRequest(**refused)
        assert _refusal(error) == ("INPUT", "timing")


# --- LR-T04 at L0: the loss-event hold (LR-47) --------------------------------------------------

RAISED_CAP: Final[Mapping[str, PolicyValue]] = _with(
    {"promo.alloc.CONTROLLED_LIVE.cap_fraction": D("0.20")}
)


def _lr_t04(**changed: Any) -> PromotionRequest:
    kwargs: dict[str, Any] = {"current_values": RAISED_CAP, **changed}
    return _shadow(**kwargs)


@pytest.mark.parametrize("flag", FLAG_NAMES)
def test_lr_t04_each_loss_event_flag_alone_holds_the_move_with_stage_c_and_count_kept(
    flag: str,
) -> None:
    clear = evaluate_promotion(_lr_t04())

    held = evaluate_promotion(_lr_t04(loss_flags=_event(flag)))

    assert (held.verdict, held.reason) == (DeskVerdict.HOLD, DeskReason.LOSS_EVENT_ACTIVE)
    assert _failed(held) == ("loss_event_inactive",)
    assert _names(held) == SHADOW_ROWS
    assert (held.stage_after, held.requested_stage) == (Stage.SHADOW, Stage.CONTROLLED_LIVE)
    assert Fraction(held.allocation_applied) == Fraction(held.unclamped_share) == 1
    assert held.clamped is False
    # the count the evaluation reached is intact, the same as without the event
    assert held.persistence_count == clear.persistence_count == 3
    assert (held.sub_state, held.move_refusals) == (None, ())
    # R6: a held raise keeps the allocation policy in force before it
    assert held.alloc_policy_in_force == alloc_policy_from_values(POLICY)
    assert clear.alloc_policy_in_force == alloc_policy_from_values(RAISED_CAP)


@pytest.mark.parametrize("flag", FLAG_NAMES)
def test_lr_t04_after_release_the_move_is_made_at_the_first_evaluation(flag: str) -> None:
    held = evaluate_promotion(_lr_t04(loss_flags=_event(flag)))
    released = _lr_t04(
        persistence_count=held.persistence_count,
        previous_counted_ns=NOW_NS,
        timing=GateTiming(now_ns=NOW_NS + INTERVAL_NS, stage_entered_ns=0),
        previous_alloc_policy=held.alloc_policy_in_force,
        applied_share=held.allocation_applied,
    )

    record = evaluate_promotion(released)

    assert (record.verdict, record.reason) == (DeskVerdict.PROMOTE, DeskReason.CRITERIA_PASSED)
    assert (record.stage_after, record.sub_state) == (Stage.CONTROLLED_LIVE, LiveSubState.PROBATION)
    assert (record.persistence_count, record.counted) == (4, True)
    assert Fraction(record.allocation_applied) == Fraction(2, 10)
    assert record.alloc_policy_in_force == alloc_policy_from_values(RAISED_CAP)
    assert _row(record, "loss_event_inactive").outcome is RowOutcome.PASSED


def test_a_move_that_does_not_raise_c_is_not_held_by_a_loss_event() -> None:
    """PAPER to SHADOW keeps c = 1 (LR-45): LR-47 holds only a raise."""
    record = evaluate_promotion(_request(loss_flags=_event("daily_latch")))

    assert (record.verdict, record.stage_after) == (DeskVerdict.PROMOTE, Stage.SHADOW)
    assert _row(record, "loss_event_inactive").outcome is RowOutcome.PASSED


def test_persistence_is_decided_before_the_loss_hold() -> None:
    """8.2: the persistence check comes before the loss-event question."""
    record = evaluate_promotion(_lr_t04(loss_flags=_event("loss_state"), persistence_count=0))

    assert (record.verdict, record.reason) == (DeskVerdict.HOLD, DeskReason.PERSISTENCE_PENDING)
    assert record.persistence_count == 1
    assert _row(record, "loss_event_inactive").outcome is RowOutcome.FAILED


LOSS_AND_FAILED: Final[Mapping[str, Any]] = {
    "loss_flags": _event("daily_latch"),
    "challenger": _metrics(drawdown=D("0.35")),
}
"""A raise inside a loss event whose challenger also fails drawdown_noworse."""


def test_a_loss_event_with_a_failed_criterion_is_held_on_the_criterion_never_refused() -> None:
    """Step 7, R6, R13: the verdict kernel's code is CRITERIA_FAILED (criteria before the loss
    event) while its loss_event_inactive row is FAILED; step 6 decides HOLD CRITERIA_FAILED with
    count 0 and the agreement check of step 7, which only a verdict reaching the move meets, is
    not run. Mutant ``held_check_hoisted`` is measured below."""
    record = evaluate_promotion(_lr_t04(**LOSS_AND_FAILED))

    assert (record.verdict, record.reason) == (DeskVerdict.HOLD, DeskReason.CRITERIA_FAILED)
    assert (record.persistence_count, record.stage_after) == (0, Stage.SHADOW)
    assert _failed(record) == ("drawdown_noworse", "loss_event_inactive")
    assert Fraction(record.allocation_applied) == 1
    assert (record.clamped, record.move_refusals, record.sub_state) == (False, (), None)


# --- the time bridge (R4) -----------------------------------------------------------------------

Q_MS: Final = 7_000_000
ON_BOUNDARY_NS: Final = Q_MS * NS_PER_MS
OFF_BOUNDARY_NS: Final = Q_MS * NS_PER_MS + 1
BRIDGE_CASES: Final = (
    (ON_BOUNDARY_NS, Q_MS, False),
    (ON_BOUNDARY_NS, Q_MS + 1, True),
    (OFF_BOUNDARY_NS, Q_MS, False),
    (OFF_BOUNDARY_NS, Q_MS + 1, True),
)
"""(demotion ns, row ms, admitted): a row is admitted iff ``row_ms * 10**6 > demotion_ns``."""


def _bridge_fields(demoted_ns: int, row_ms: int) -> dict[str, Any]:
    return {
        **PAPER_FIELDS,
        "current_values": _with({"promo.cooldown_s.after_demotion": D(0)}),
        "timing": GateTiming(now_ns=NOW_NS, stage_entered_ns=0, last_demotion_ns=demoted_ns),
        "evidence_rows": (EvidenceRow(row_ms),),
    }


@pytest.mark.parametrize(("demoted_ns", "row_ms", "admitted"), BRIDGE_CASES)
def test_the_millisecond_bridge_admits_exactly_the_rows_recorded_after_the_demotion(
    demoted_ns: int, row_ms: int, admitted: bool
) -> None:
    assert (row_ms * NS_PER_MS > demoted_ns) is admitted

    record = evaluate_promotion(PromotionRequest(**_bridge_fields(demoted_ns, row_ms)))

    expected = (
        (DeskVerdict.PROMOTE, DeskReason.CRITERIA_PASSED)
        if admitted
        else (DeskVerdict.REJECT, DeskReason.EVIDENCE_PRE_DEMOTION)
    )
    assert (record.verdict, record.reason) == expected


# --- executed source mutants (LE13 mutation catalogue and the desk's own guards) ----------------

MODULE: Final = Path(promo_desk.__file__)
DECISION_HOLD_DROPPED: Final = (
    "graded.code is GateCode.CRITERIA_FAILED or criteria_held",
    "graded.code is GateCode.CRITERIA_FAILED",
)
"""Step 6 no longer holds on the verdict kernel's HOLD (a veto, paired primary or e-BH failed)."""
MOVE_GUARD_DROPPED: Final = (
    "if not awaiting and verdict.verdict is not Verdict.PROMOTE:",
    "if False:",
)
"""Step 8 no longer refuses a kernel verdict that is neither PROMOTE nor AWAIT_APPROVAL."""
REJECT_BRANCH_DROPPED: Final = ("if verdict.verdict is Verdict.REJECT:", "if False:")
E_VALUE_CALL_REMOVED: Final = ("    _check_e_value(request)\n", "")
"""Step 4 removed: no e-value of the request is compared with the graded one."""
E_VALUES_VERSION_UNCHECKED: Final = (
    "return not covered or (_is_text(version) and version in e_values)",
    "return True",
)
"""The request's membership check removed: a covered gate's version may be absent (R3)."""
HELD_CHECK_IN_MOVE: Final = (
    "if share.held is not (verdict.code is VerdictCode.LOSS_EVENT_ACTIVE):",
    "if False:",
)
HELD_CHECK_BEFORE_DECIDE: Final = (
    "    decision = _decide(evaluation, graded, verdict)\n",
    (
        "    hoisted = share_in_force(\n"
        "        before, after, applied=request.applied_share, flags=request.loss_flags\n"
        "    )\n"
        "    if hoisted.held is not (verdict.code is VerdictCode.LOSS_EVENT_ACTIVE):\n"
        '        _refuse(DeskRefusal.INPUT, "loss_flags")\n'
        "    decision = _decide(evaluation, graded, verdict)\n"
    ),
)
"""The agreement check of step 7 run before step 6 decides, for every verdict."""
MUTANTS: Final[Mapping[str, tuple[tuple[str, str], ...]]] = {
    "lm24_vs_champion_dropped": (DECISION_HOLD_DROPPED, MOVE_GUARD_DROPPED),
    "lm24_decision_only": (DECISION_HOLD_DROPPED,),
    "move_guard_only": (MOVE_GUARD_DROPPED,),
    "reject_ignored": (REJECT_BRANCH_DROPPED, MOVE_GUARD_DROPPED),
    "reject_branch_only": (REJECT_BRANCH_DROPPED,),
    "vs_champion_short": (
        (
            "frozenset(Criterion) - _EVIDENCE - {Criterion.LOSS_EVENT_INACTIVE}",
            "frozenset(Criterion) - _EVIDENCE - {Criterion.LOSS_EVENT_INACTIVE, Criterion.E_BH}",
        ),
    ),
    "loss_hold_removed": (
        ("raises_allocation=raises", "raises_allocation=False"),
        ("if share.held is not (verdict.code is VerdictCode.LOSS_EVENT_ACTIVE):", "if False:"),
    ),
    "raise_forced_false": (("raises_allocation=raises", "raises_allocation=False"),),
    "count_kept": (
        (
            "DeskReason.CRITERIA_FAILED, 0)",
            "DeskReason.CRITERIA_FAILED, graded.persistence_count)",
        ),
    ),
    "bridge_ceil": (("demoted // _NS_PER_MS", "-(-demoted // _NS_PER_MS)"),),
    "bridge_true_division": (("demoted // _NS_PER_MS", "demoted / _NS_PER_MS"),),
    "interval_read_removed": (
        (
            (
                "    if type(value) is not Decimal:\n"
                "        raise PromoGateError(GateRefusal.POLICY_INCOMPLETE, EVAL_INTERVAL_KEY)\n"
            ),
            "",
        ),
    ),
    "e_value_check_removed": (E_VALUE_CALL_REMOVED,),
    "stage_check_removed": (
        (
            '    if stage is not move[0]:\n        _refuse(DeskRefusal.STAGE_MISMATCH, "stage")\n',
            "",
        ),
    ),
    "e_values_entries_unchecked": (
        ("if not (_is_text(key) and _is_e_value(value)):", "if False:"),
    ),
    "e_values_version_unchecked": (E_VALUES_VERSION_UNCHECKED,),
    "e_values_version_and_e_value_check_removed": (
        E_VALUES_VERSION_UNCHECKED,
        E_VALUE_CALL_REMOVED,
    ),
    "e_value_sign_strict": (
        ("value.is_finite() and value >= 0", "value.is_finite() and value > 0"),
    ),
    "timing_pins_unchecked": (
        ("return not pinned or (last is not None and max(pinned) <= last)", "return True"),
    ),
    "pin_boundary_strict": (("max(pinned) <= last", "max(pinned) < last"),),
    "snapshot_first_char_open": (("[0-7][0-9A-HJKMNP-TV-Z]{25}", "[0-9A-HJKMNP-TV-Z]{26}"),),
    "floor_at_equality": (
        ("Decimal(request.min_n_floor) > value", "Decimal(request.min_n_floor) >= value"),
    ),
    "counted_as_count_increase": (
        (
            "counted=evaluation.counted,",
            "counted=evaluation.counted and decision.count > request.persistence_count,",
        ),
    ),
    "not_applied_unrequired": (
        (
            "        required=True,\n",
            "        required=row.outcome is not RowOutcome.NOT_APPLIED,\n",
        ),
    ),
    "held_check_hoisted": (HELD_CHECK_IN_MOVE, HELD_CHECK_BEFORE_DECIDE),
}
"""Each mutant: its exact source replacements. Every snippet occurs once in the module."""


def _module_from(source: str, name: str, monkeypatch: pytest.MonkeyPatch) -> types.ModuleType:
    module = types.ModuleType(name)
    module.__file__ = str(MODULE)
    monkeypatch.setitem(sys.modules, name, module)
    exec(compile(source, str(MODULE), "exec"), module.__dict__)  # noqa: S102
    return module


def _mutated(name: str) -> str:
    source = MODULE.read_text(encoding="utf-8")
    for old, new in MUTANTS[name]:
        source = source.replace(old, new)
    return source


def _original(monkeypatch: pytest.MonkeyPatch) -> types.ModuleType:
    source = MODULE.read_text(encoding="utf-8")
    return _module_from(source, "promo_desk_original_copy", monkeypatch)


def _mutant(name: str, monkeypatch: pytest.MonkeyPatch) -> types.ModuleType:
    return _module_from(_mutated(name), f"promo_desk_mutant_{name}", monkeypatch)


def _request_in(module: types.ModuleType, base: Mapping[str, Any], **changed: Any) -> Any:
    """A request of ``module``'s own classes; the kernels' classes are shared."""
    kwargs = {**base, **changed}
    kwargs["trigger"] = module.EvaluationTrigger(kwargs["trigger"].value)
    return module.PromotionRequest(**kwargs)


def _outcome(module: types.ModuleType, base: Mapping[str, Any], **changed: Any) -> tuple[str, str]:
    record = module.evaluate_promotion(_request_in(module, base, **changed))
    return record.verdict.value, record.reason.value


def _refused(module: types.ModuleType, base: Mapping[str, Any], **changed: Any) -> tuple[str, str]:
    """The code and field of ``module``'s own DeskError for this request."""
    request = _request_in(module, base, **changed)
    with pytest.raises(module.DeskError) as error:
        module.evaluate_promotion(request)
    return error.value.code.value, error.value.field


def _spy_verdicts(
    module: types.ModuleType, monkeypatch: pytest.MonkeyPatch
) -> list[PromotionVerdict]:
    """Record every verdict the real kernel returns to ``module``'s evaluation, unchanged."""
    seen: list[PromotionVerdict] = []
    kernel = promo_gate.promotion_verdict

    def spy(policy: PromoPolicy, case: PromotionCase) -> PromotionVerdict:
        verdict = kernel(policy, case)
        seen.append(verdict)
        return verdict

    monkeypatch.setattr(module, "promotion_verdict", spy)
    return seen


CRITERION_NAMES: Final = frozenset(criterion.value for criterion in Criterion)


def _recorded_kernel_rows(record: Any) -> tuple[tuple[object, ...], ...]:
    """The record rows that come from the verdict kernel (no gate criterion shares a name)."""
    return tuple(
        (row.name, row.required, row.floor_applied, row.observed, row.bound, row.outcome)
        for row in record.rows
        if row.name in CRITERION_NAMES
    )


def _graded_kernel_rows(verdict: PromotionVerdict) -> tuple[tuple[object, ...], ...]:
    return tuple(
        (row.criterion.value, True, False, row.observed, row.bound, row.outcome)
        for row in verdict.rows
    )


def _unrecorded(record: Any, verdict: PromotionVerdict) -> tuple[str, ...]:
    """The rows the verdict kernel graded that are missing from the record."""
    recorded = set(_recorded_kernel_rows(record))
    return tuple(
        row.criterion.value
        for row in verdict.rows
        if (row.criterion.value, True, False, row.observed, row.bound, row.outcome) not in recorded
    )


def _groups(module: types.ModuleType) -> tuple[frozenset[Criterion], ...]:
    return (
        module._EVIDENCE,
        module._VS_CHAMPION,
        frozenset({Criterion.LOSS_EVENT_INACTIVE}),
    )


def _partition_gaps(module: types.ModuleType) -> tuple[str, ...]:
    """The criteria that are not in exactly one of ``module``'s three row groups."""
    groups = _groups(module)
    return tuple(
        criterion.value
        for criterion in Criterion
        if sum(criterion in group for group in groups) != 1
    )


@pytest.mark.parametrize("name", sorted(MUTANTS))
def test_each_mutant_snippet_occurs_once_and_the_mutant_compiles(name: str) -> None:
    source = MODULE.read_text(encoding="utf-8")
    for old, new in MUTANTS[name]:
        assert source.count(old) == 1, old
        assert old != new
    mutated = _mutated(name)

    assert mutated != source
    compile(mutated, str(MODULE), "exec")


E_BH_ONLY: Final[Mapping[str, Any]] = {"e_values": {ME: D(15)}}
"""On shadow_to_controlled_live only e-BH fails: 15 * 0.05 * 1 < 1, every other row passes."""


def test_lm24_the_vs_champion_failure_dropped_from_the_pass_decision_promotes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Lesson 46: the kernel's HOLD is refused twice, by the decision of step 6 and by the move
    guard of step 8, so each single mutant and the combined one are measured. The decision
    dropped alone leaves the guard's INPUT refusal; the guard dropped alone is equivalent (the
    decision already holds, the guard sees only a verdict that is not HOLD); LM24 at full
    strength, both dropped, promotes the M§37 golden and an e-BH-only failure."""
    golden = _metrics(sharpe=D("2.4"), net_return=D("0.90"), drawdown=D("0.35"))
    original = _original(monkeypatch)
    decision_only = _mutant("lm24_decision_only", monkeypatch)
    guard_only = _mutant("move_guard_only", monkeypatch)
    mutant = _mutant("lm24_vs_champion_dropped", monkeypatch)

    assert _outcome(original, PAPER_FIELDS, challenger=golden) == ("HOLD", "CRITERIA_FAILED")
    assert _outcome(original, SHADOW_FIELDS, **E_BH_ONLY) == ("HOLD", "CRITERIA_FAILED")
    assert _refused(decision_only, PAPER_FIELDS, challenger=golden) == ("INPUT", "verdict")
    assert _refused(decision_only, SHADOW_FIELDS, **E_BH_ONLY) == ("INPUT", "verdict")
    assert _outcome(guard_only, PAPER_FIELDS, challenger=golden) == ("HOLD", "CRITERIA_FAILED")
    assert _outcome(guard_only, SHADOW_FIELDS, **E_BH_ONLY) == ("HOLD", "CRITERIA_FAILED")
    assert _outcome(mutant, PAPER_FIELDS, challenger=golden) == ("PROMOTE", "CRITERIA_PASSED")
    assert _outcome(mutant, SHADOW_FIELDS, **E_BH_ONLY) == ("PROMOTE", "CRITERIA_PASSED")


def test_the_reject_branch_ignored_promotes_on_hypothetical_rows(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Lesson 46, as LM24: the REJECT branch dropped alone leaves the move guard's INPUT refusal,
    the guard dropped alone is equivalent, and both dropped promote on hypothetical rows."""
    rows = (EvidenceRow(1_000, frozenset({EvidenceFlag.HYPOTHETICAL})),)
    original = _original(monkeypatch)
    branch_only = _mutant("reject_branch_only", monkeypatch)
    guard_only = _mutant("move_guard_only", monkeypatch)
    mutant = _mutant("reject_ignored", monkeypatch)
    rejected = ("REJECT", "EVIDENCE_INADMISSIBLE")

    assert _outcome(original, PAPER_FIELDS, evidence_rows=rows) == rejected
    assert _refused(branch_only, PAPER_FIELDS, evidence_rows=rows) == ("INPUT", "verdict")
    assert _outcome(guard_only, PAPER_FIELDS, evidence_rows=rows) == rejected
    assert _outcome(mutant, PAPER_FIELDS, evidence_rows=rows) == ("PROMOTE", "CRITERIA_PASSED")


def test_the_row_groups_partition_the_verdict_kernel_s_criteria(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """R13: evidence, vs-champion and loss_event_inactive partition promo_gate.Criterion, each
    pinned to its reviewed members (PAPER_ROWS, spelled independently); a criterion promo_gate
    adds turns this RED for review. Mutant control: a vs-champion group short of e-BH."""
    short = _mutant("vs_champion_short", monkeypatch)
    groups = _groups(promo_desk)

    assert _partition_gaps(promo_desk) == ()
    assert sum(len(group) for group in groups) == len(Criterion)
    assert [{criterion.value for criterion in group} for group in groups] == [
        set(PAPER_ROWS[:3]),
        set(PAPER_ROWS[11:18]),
        {PAPER_ROWS[18]},
    ]
    assert {*PAPER_ROWS[:3], *PAPER_ROWS[11:]} == CRITERION_NAMES
    assert _partition_gaps(short) == ("e_bh_selected",)


RECORD_CASES: Final = (
    pytest.param(PAPER_FIELDS, {}, id="promote"),
    pytest.param(
        PAPER_FIELDS,
        {"challenger": _metrics(sharpe=D("2.4"), net_return=D("0.90"), drawdown=D("0.35"))},
        id="golden",
    ),
    pytest.param(SHADOW_FIELDS, E_BH_ONLY, id="e_bh_only"),
    pytest.param(SHADOW_FIELDS, {"loss_flags": _event("daily_latch")}, id="loss_hold"),
    pytest.param(
        PAPER_FIELDS,
        {"current_values": _with({"promo.require_user_approval": True})},
        id="approval_pending",
    ),
    pytest.param(
        PAPER_FIELDS,
        {"evidence_rows": (EvidenceRow(1_000, frozenset({EvidenceFlag.HYPOTHETICAL})),)},
        id="reject",
    ),
)


@pytest.mark.parametrize(("base", "changed"), RECORD_CASES)
def test_every_row_the_verdict_kernel_graded_is_in_the_record(
    base: Mapping[str, Any], changed: Mapping[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    """R13: the record holds each row of the verdict the desk actually consumed, in its order."""
    seen = _spy_verdicts(promo_desk, monkeypatch)
    request = PromotionRequest(**{**base, **changed})

    record = evaluate_promotion(request)

    (verdict,) = seen
    assert verdict.rows
    assert _unrecorded(record, verdict) == ()
    assert _recorded_kernel_rows(record) == _graded_kernel_rows(verdict)


def test_a_row_group_short_of_a_kernel_criterion_drops_its_row_but_never_its_hold(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """R13, the review's failure path: a criterion the desk's row groups do not list fails (a
    vs-champion group without e_bh_selected stands for a criterion promo_gate adds later). The
    kernel's own HOLD still decides, so the version is held with count 0; the record check of
    the test above finds the dropped row."""
    original = _original(monkeypatch)
    short = _mutant("vs_champion_short", monkeypatch)
    seen_original = _spy_verdicts(original, monkeypatch)
    seen_short = _spy_verdicts(short, monkeypatch)

    kept = original.evaluate_promotion(_request_in(original, SHADOW_FIELDS, **E_BH_ONLY))
    dropped = short.evaluate_promotion(_request_in(short, SHADOW_FIELDS, **E_BH_ONLY))

    (verdict,) = seen_original
    (short_verdict,) = seen_short
    assert verdict.failed == short_verdict.failed == (Criterion.E_BH,)
    for record in (kept, dropped):
        assert (record.verdict.value, record.reason.value) == ("HOLD", "CRITERIA_FAILED")
        assert (record.persistence_count, record.stage_after) == (0, Stage.SHADOW)
    assert _failed(kept) == ("e_bh_selected",)
    assert _unrecorded(kept, verdict) == ()
    assert _failed(dropped) == ()
    assert _unrecorded(dropped, short_verdict) == ("e_bh_selected",)


def test_the_loss_hold_removed_promotes_into_a_live_tier_during_a_loss_event(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    flags = _event("daily_latch")
    original = _original(monkeypatch)
    mutant = _mutant("loss_hold_removed", monkeypatch)

    assert _outcome(original, SHADOW_FIELDS, loss_flags=flags) == ("HOLD", "LOSS_EVENT_ACTIVE")
    assert _outcome(mutant, SHADOW_FIELDS, loss_flags=flags) == ("PROMOTE", "CRITERIA_PASSED")


def test_the_held_check_refuses_a_verdict_that_disagrees_with_the_allocation_kernel(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """With the raise hidden from the verdict kernel alone, the held check of step 7 refuses:
    the loss hold needs both replacements of ``loss_hold_removed`` to disappear."""
    flags = _event("weekly_latch")
    mutant = _mutant("raise_forced_false", monkeypatch)
    request = _request_in(mutant, SHADOW_FIELDS, loss_flags=flags)
    clear = _request_in(mutant, SHADOW_FIELDS)

    with pytest.raises(mutant.DeskError) as error:
        mutant.evaluate_promotion(request)

    assert (error.value.code.value, error.value.field) == ("INPUT", "loss_flags")
    # without an event both kernels agree that nothing is held
    assert mutant.evaluate_promotion(clear).verdict.value == "PROMOTE"


def test_the_count_kept_on_a_vs_champion_failure_is_red(monkeypatch: pytest.MonkeyPatch) -> None:
    golden = _metrics(drawdown=D("0.35"))
    original = _original(monkeypatch)
    mutant = _mutant("count_kept", monkeypatch)

    kept = mutant.evaluate_promotion(_request_in(mutant, PAPER_FIELDS, challenger=golden))
    reset = original.evaluate_promotion(_request_in(original, PAPER_FIELDS, challenger=golden))

    assert (reset.verdict.value, reset.persistence_count) == ("HOLD", 0)
    assert (kept.verdict.value, kept.persistence_count) == ("HOLD", 3)


def test_a_ceiling_time_bridge_rejects_a_row_one_millisecond_after_an_off_boundary_demotion(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    original = _original(monkeypatch)
    mutant = _mutant("bridge_ceil", monkeypatch)

    for demoted_ns, row_ms, admitted in BRIDGE_CASES:
        base = _bridge_fields(demoted_ns, row_ms)
        expected = "PROMOTE" if admitted else "REJECT"
        assert _outcome(original, base)[0] == expected
    # on a millisecond boundary the ceiling equals the floor; one nanosecond later it does not
    assert _outcome(mutant, _bridge_fields(ON_BOUNDARY_NS, Q_MS + 1))[0] == "PROMOTE"
    assert _outcome(mutant, _bridge_fields(OFF_BOUNDARY_NS, Q_MS + 1)) == (
        "REJECT",
        "EVIDENCE_PRE_DEMOTION",
    )


def test_a_true_division_time_bridge_hands_the_verdict_kernel_a_float_and_is_refused(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    original = _original(monkeypatch)
    mutant = _mutant("bridge_true_division", monkeypatch)
    base = _bridge_fields(ON_BOUNDARY_NS, Q_MS + 1)
    request = _request_in(mutant, base)

    assert _outcome(original, base)[0] == "PROMOTE"
    with pytest.raises(PromoGateError) as error:
        mutant.evaluate_promotion(request)
    assert (error.value.code, error.value.key) == (GateRefusal.INPUT, None)


def test_the_interval_read_removed_leaves_promo_pin_s_untyped_value_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """R2, measured: without the desk's own read a missing ``promo.eval_interval_s`` reaches
    ``promo_pin.counts_toward_persistence`` as None, which raises a plain ValueError naming the
    key, not the typed SYS.POLICY_INCOMPLETE refusal."""
    mutant = _mutant("interval_read_removed", monkeypatch)
    missing = _with({}, drop="promo.eval_interval_s")
    request = _request_in(mutant, PAPER_FIELDS, current_values=missing)

    with pytest.raises(
        ValueError, match=r"^promo\.eval_interval_s: None is not a whole non-negative number"
    ) as error:
        mutant.evaluate_promotion(request)

    assert not isinstance(error.value, PromoGateError)
    # with the key present the mutant still evaluates
    assert _outcome(mutant, PAPER_FIELDS)[0] == "PROMOTE"


def test_the_e_value_check_removed_promotes_on_a_mismatched_e_value(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    original = _original(monkeypatch)
    mutant = _mutant("e_value_check_removed", monkeypatch)
    request = _request_in(original, PAPER_FIELDS, e_values={ME: D(24)})

    with pytest.raises(original.DeskError) as error:
        original.evaluate_promotion(request)

    assert error.value.code.value == "E_VALUE_MISMATCH"
    assert _outcome(mutant, PAPER_FIELDS, e_values={ME: D(24)}) == ("PROMOTE", "CRITERIA_PASSED")


def test_the_stage_check_removed_leaves_only_the_ladder_s_refusal(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Without STAGE_MISMATCH an OBSERVE version graded at paper_to_shadow is still not moved:
    the ladder refuses the skip (INV-13). The desk refuses the request before any grading."""
    original = _original(monkeypatch)
    mutant = _mutant("stage_check_removed", monkeypatch)
    request = _request_in(original, PAPER_FIELDS, stage=Stage.OBSERVE)

    with pytest.raises(original.DeskError) as error:
        original.evaluate_promotion(request)

    assert error.value.code.value == "STAGE_MISMATCH"
    skipped = mutant.evaluate_promotion(_request_in(mutant, PAPER_FIELDS, stage=Stage.OBSERVE))
    assert (skipped.verdict.value, skipped.reason.value) == ("HOLD", "MOVE_REFUSED")
    assert skipped.move_refusals == (MoveRefusal.STAGE_SKIP,)


# --- executed source mutants of slice r6b -------------------------------------------------------


def _built_refused(
    module: types.ModuleType, base: Mapping[str, Any], **changed: Any
) -> tuple[str, str]:
    """The code and field of ``module``'s own DeskError when its request is built."""
    kwargs = {**base, **changed}
    kwargs["trigger"] = module.EvaluationTrigger(kwargs["trigger"].value)
    request_class = module.PromotionRequest
    with pytest.raises(module.DeskError) as error:
        request_class(**kwargs)
    return error.value.code.value, error.value.field


DWELL: Final = ("HOLD", "PROMO.DWELL_NOT_MET")
ENTRY_BREACHES: Final[tuple[Mapping[object, object], ...]] = (
    {ME: D("sNaN")},
    {ME: 25.0},
    {ME: D(-1)},
    {ME: D(25), "": D(1)},
    {ME: D(25), 7: D(1)},
)
"""The e-value maps with an entry outside the domain; each holds the version's own key."""


def test_the_e_value_entries_unchecked_hold_an_invalid_map_on_a_dwell_evaluation(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """R3, measured: without the request's entry check a DWELL evaluation of
    shadow_to_controlled_live, which compares no e-value, holds every map of ENTRY_BREACHES, and
    at paper_to_shadow a float equal to the graded e-value passes step 4. On a dwell-met
    evaluation the verdict kernel's own e-BH check refuses the negative value (NEGATIVE_E): that
    overlap is why the DWELL evaluation is the measured one (lesson 46). The boundary: an e-value
    of 0 is in the domain, and mutant ``e_value_sign_strict`` refuses the valid control."""
    original = _original(monkeypatch)
    mutant = _mutant("e_values_entries_unchecked", monkeypatch)
    strict = _mutant("e_value_sign_strict", monkeypatch)
    negative = _request_in(mutant, SHADOW_FIELDS, e_values={ME: D(-1)})

    for e_values in ENTRY_BREACHES:
        changed = {"timing": DWELL_TIMING, "e_values": e_values}
        assert _built_refused(original, SHADOW_FIELDS, **changed) == ("INPUT", "e_values")
        assert _outcome(mutant, SHADOW_FIELDS, **changed) == DWELL
    assert _outcome(mutant, PAPER_FIELDS, timing=DWELL_TIMING, e_values={ME: 25.0}) == DWELL
    with pytest.raises(PromoGateError) as error:
        mutant.evaluate_promotion(negative)
    assert error.value.code is GateRefusal.NEGATIVE_E
    for base in (PAPER_FIELDS, SHADOW_FIELDS):
        valid = {"timing": DWELL_TIMING, "e_values": VALID_E_VALUES}
        assert _outcome(original, base, **valid) == DWELL
        assert _built_refused(strict, base, **valid) == ("INPUT", "e_values")


def test_the_version_check_and_the_e_value_check_overlap_on_a_missing_version(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """R3, lesson 46: at paper_to_shadow a missing version is refused by the request's
    membership check (INPUT e_values) and by step 4's own (E_VALUE_MISMATCH), so each single
    mutant and the combined one are measured. The request's check removed leaves step 4's
    mismatch at paper_to_shadow and holds the shadow_to_controlled_live version on DWELL; step 4
    removed alone leaves the request's refusal; both removed hold the paper version as well. On
    a dwell-met evaluation the verdict kernel's own case check refuses (INPUT)."""
    missing = {"timing": DWELL_TIMING, "e_values": {"ver_b": D(25)}}
    original = _original(monkeypatch)
    version_only = _mutant("e_values_version_unchecked", monkeypatch)
    step_4_only = _mutant("e_value_check_removed", monkeypatch)
    both = _mutant("e_values_version_and_e_value_check_removed", monkeypatch)
    dwell_met = _request_in(version_only, SHADOW_FIELDS, e_values={"ver_b": D(25)})

    for base in (PAPER_FIELDS, SHADOW_FIELDS):
        assert _built_refused(original, base, **missing) == ("INPUT", "e_values")
        assert _built_refused(step_4_only, base, **missing) == ("INPUT", "e_values")
    assert _refused(version_only, PAPER_FIELDS, **missing) == (
        "E_VALUE_MISMATCH",
        "gate_evidence.e_value",
    )
    assert _outcome(version_only, SHADOW_FIELDS, **missing) == DWELL
    assert _outcome(both, PAPER_FIELDS, **missing) == DWELL
    with pytest.raises(PromoGateError) as error:
        version_only.evaluate_promotion(dwell_met)
    assert (error.value.code, error.value.key) == (GateRefusal.INPUT, None)


def test_the_timing_check_removed_grades_pins_against_an_older_or_missing_demotion(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """R14, measured: without the check, pins with no last demotion, or a pin demoted after the
    last demotion, are graded and promoted. Mutant ``pin_boundary_strict`` refuses the healthy
    LR-T01 request, whose last demotion equals the pin's."""
    now_ns = HORIZON_NS + NS
    base = _lr_t01_fields(now_ns)
    original = _original(monkeypatch)
    unchecked = _mutant("timing_pins_unchecked", monkeypatch)
    strict = _mutant("pin_boundary_strict", monkeypatch)
    promoted = ("PROMOTE", "CRITERIA_PASSED")

    for last_demotion_ns in (None, T_DEMOTE_NS - 1):
        timing = _t01_timing(now_ns, last_demotion_ns)
        assert _built_refused(original, base, timing=timing) == ("INPUT", "timing")
        assert _outcome(unchecked, base, timing=timing) == promoted
    assert _outcome(original, base) == promoted
    assert _built_refused(strict, base) == ("INPUT", "timing")


def test_the_snapshot_id_with_an_open_first_character_accepts_8_and_z(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    original = _original(monkeypatch)
    mutant = _mutant("snapshot_first_char_open", monkeypatch)

    for first in "8Z":
        snapshot = f"evs_{first}{SNAPSHOT_TAIL}"
        changed = {"evidence_snapshot_id": snapshot}
        assert _built_refused(original, PAPER_FIELDS, **changed) == (
            "INPUT",
            "evidence_snapshot_id",
        )
        assert _request_in(mutant, PAPER_FIELDS, **changed).evidence_snapshot_id == snapshot


def test_a_floor_at_equality_marks_a_floor_that_raised_nothing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """R8: with ``>`` made ``>=`` the min_trades row of the floor-40 request under P2 is marked
    floored although the floor equals the policy value."""
    base = _lr_t01_fields(HORIZON_NS + NS)
    original = _original(monkeypatch)
    mutant = _mutant("floor_at_equality", monkeypatch)

    kept = original.evaluate_promotion(_request_in(original, base, min_n_floor=40))
    marked = mutant.evaluate_promotion(_request_in(mutant, base, min_n_floor=40))

    assert _row(kept, "min_trades").floor_applied is False
    assert _row(marked, "min_trades").floor_applied is True
    assert _row(kept, "min_trades").bound == _row(marked, "min_trades").bound == D(40)


def test_counted_as_a_count_increase_is_red_on_the_dwell_and_failed_records(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """R10: ``counted`` read as "a count was added" turns false on the DWELL_NOT_MET and the
    CRITERIA_FAILED record; the PROMOTE record is the same either way."""
    original = _original(monkeypatch)
    mutant = _mutant("counted_as_count_increase", monkeypatch)

    def counted(module: types.ModuleType) -> list[bool]:
        return [
            module.evaluate_promotion(_request_in(module, PAPER_FIELDS, **case)).counted
            for case in COUNTED_CASES
        ]

    assert counted(original) == [True, True, True]
    assert counted(mutant) == [False, False, True]


def test_a_not_applied_row_recorded_as_not_required_is_red(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """R9: without a champion the veto and paired rows stay required; LM24 at full strength
    promotes the e-BH failure of a niche without a champion too."""
    original = _original(monkeypatch)
    unrequired = _mutant("not_applied_unrequired", monkeypatch)
    dropped = _mutant("lm24_vs_champion_dropped", monkeypatch)

    def required(module: types.ModuleType) -> set[bool]:
        record = module.evaluate_promotion(_request_in(module, PAPER_FIELDS, champion=None))
        return {row.required for row in record.rows if row.name in VS_CHAMPION_ROWS}

    assert required(original) == {True}
    assert required(unrequired) == {False}
    assert _outcome(original, SHADOW_FIELDS, champion=None, **E_BH_ONLY) == (
        "HOLD",
        "CRITERIA_FAILED",
    )
    assert _outcome(dropped, SHADOW_FIELDS, champion=None, **E_BH_ONLY) == (
        "PROMOTE",
        "CRITERIA_PASSED",
    )


def test_the_held_check_hoisted_before_the_decision_refuses_a_held_failure(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Step 7, R6, R13: run before step 6 decides, the agreement check compares the allocation
    kernel's hold (the raise is held) with a CRITERIA_FAILED verdict and refuses INPUT naming
    ``loss_flags`` where the desk holds on the criterion. Where the verdict reaches the move the
    mutant agrees with the desk."""
    base = {**SHADOW_FIELDS, "current_values": RAISED_CAP}
    original = _original(monkeypatch)
    mutant = _mutant("held_check_hoisted", monkeypatch)
    event = {"loss_flags": _event("daily_latch")}

    assert _outcome(original, base, **LOSS_AND_FAILED) == ("HOLD", "CRITERIA_FAILED")
    assert _refused(mutant, base, **LOSS_AND_FAILED) == ("INPUT", "loss_flags")
    for module in (original, mutant):
        assert _outcome(module, base) == ("PROMOTE", "CRITERIA_PASSED")
        assert _outcome(module, base, **event) == ("HOLD", "LOSS_EVENT_ACTIVE")


# --- static: a pure L0 composition of the five lane kernels -------------------------------------

ALLOWED_IMPORTS: Final = frozenset(
    {
        "collections.abc",
        "dataclasses",
        "decimal",
        "enum",
        "re",
        "types",
        "typing",
        "trader_domain.promo_alloc",
        "trader_domain.promo_criteria",
        "trader_domain.promo_gate",
        "trader_domain.promo_pin",
        "trader_domain.promo_stage",
    }
)
FORBIDDEN_NAMES: Final = frozenset(
    {"float", "math", "random", "uuid", "time", "datetime", "secrets"}
)


def _static_findings(source: str) -> list[str]:
    findings: list[str] = []
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            findings += [
                f"import {alias.name}" for alias in node.names if alias.name not in ALLOWED_IMPORTS
            ]
        elif isinstance(node, ast.ImportFrom):
            if node.level or node.module not in ALLOWED_IMPORTS:
                findings.append(f"from {'.' * node.level}{node.module or ''}")
        elif isinstance(node, ast.Name) and node.id in FORBIDDEN_NAMES:
            findings.append(f"name {node.id}")
        elif isinstance(node, ast.Constant) and type(node.value) is float:
            findings.append("float literal")
        elif isinstance(node, ast.ClassDef) and node.name in LATER_PHASE_CLASSES:
            findings.append(f"class {node.name}")
    if "noqa" in source or "type: ignore" in source:
        findings.append("suppression")
    return sorted(findings)


@pytest.mark.parametrize(
    ("source", "expected"),
    [
        ("import math\n", ["import math"]),
        ("import re\nimport random\n", ["import random"]),
        ("from time import monotonic\n", ["from time"]),
        ("from trader_domain.clock import Clock\n", ["from trader_domain.clock"]),
        ("from trader.learn.promote import desk\n", ["from trader.learn.promote"]),
        ("from . import promo_gate\n", ["from ."]),
        ("x = float('1')\n", ["name float"]),
        ("x = 0.5\n", ["float literal"]),
        ("class Promo:\n    pass\n", ["class Promo"]),
        ("x = 1  # noqa: E501\n", ["suppression"]),
        ("from trader_domain.promo_gate import Verdict\n\nclass PromoDesk:\n    pass\n", []),
    ],
)
def test_the_static_scan_finds_each_planted_breach(source: str, expected: list[str]) -> None:
    assert _static_findings(source) == expected


def test_the_module_is_a_pure_composition_of_the_five_lane_kernels() -> None:
    assert MODULE.name == "promo_desk.py"
    assert MODULE.parent.name == "trader_domain"
    source = MODULE.read_text(encoding="utf-8")
    assert "def evaluate_promotion(" in source

    assert _static_findings(source) == []
