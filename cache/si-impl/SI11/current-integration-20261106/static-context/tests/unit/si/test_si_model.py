"""SIProposal v1, the classes and outcomes, measurability and the priority score (si-design
4.9, 4.10 F3, 4.10.1, 4.16; task SI11).

The measurability goldens are worked by hand from the plan's formula (n = 12.4 sigma^2 / mde^2
per arm, 6.2 sigma_d^2 / mde^2 paired, rounded up); the score goldens from 4.16's formula.
"""

import dataclasses
from decimal import Decimal

import pytest

from tests.unit.si.si_builders import evidence, gain, plan, primary, proposal, taint
from trader_domain.si_model import (
    CLASS_ORDER,
    IDENTITY_KINDS,
    KINDS_NEEDING_DECISION_DIFF,
    KINDS_WITHOUT_GAIN,
    NEW_TOP_LEVEL_PACKAGE_CLASS,
    NON_GOALS_MAX_CHARS,
    RISK_NOTE_MAX_CHARS,
    STATEMENT_MAX_CHARS,
    SUMMARY_MAX_CHARS,
    TITLE_MAX_CHARS,
    UNKNOWN_PATH_CLASS,
    ChangeClass,
    ChangeMode,
    CostEstimate,
    EvidenceKind,
    Flag,
    GainClaim,
    Outcome,
    Problem,
    ProposalKind,
    ProposalSource,
    Proposer,
    Taint,
    Tier,
    UtcWindow,
    change_mode,
    class_rank,
    highest_class,
    judged_class,
    measurability_factor,
    measurability_n,
    measured_claim,
    priority_score,
    under_claimed,
)

D = Decimal


# ---------------------------------------------------------------------------------------------
# The closed lists
# ---------------------------------------------------------------------------------------------


def test_the_proposal_enums_are_the_plans_lists_verbatim() -> None:
    assert [kind.value for kind in ProposalKind] == [
        "FIX_FAILURE", "SPEED", "EXEC_QUALITY", "RISK_LOGIC", "RECON", "PROTECTION",
        "PERSISTENCE", "DATA_SOURCE", "TOOL", "FEATURE", "STRATEGY_CODE", "BRAIN_PROMPT",
        "PORTAL", "DEPENDENCY", "REFACTOR", "TEST_ONLY", "SAFE_BOX",
    ]  # fmt: skip
    assert [source.value for source in ProposalSource] == [
        "DETECTOR_TICKET", "BRAIN_REVIEW", "LAB_CANDIDATE", "COUNCIL", "HUMAN_LEAD",
    ]  # fmt: skip
    assert [kind.value for kind in EvidenceKind] == [
        "LOG_SIGNATURE", "METRIC_SERIES", "TRADE_SET", "DECISION_SET", "MISSED_SET",
        "LAB_TRIAL", "INCIDENT", "TEST_RESULT", "RELEASE", "TAPE_STAT", "KNOWLEDGE_CARD",
    ]  # fmt: skip
    assert [taint_.value for taint_ in Taint] == ["SYSTEM", "BRAIN", "EXTERNAL"]
    assert [claim.value for claim in GainClaim] == ["MEASURED", "UNMEASURED"]
    assert [tier.value for tier in Tier] == [
        "T0_SAFETY", "T1_FAILURE", "T2_EDGE", "T3_CAPABILITY", "T4_HYGIENE",
    ]  # fmt: skip


def test_the_classes_rank_as_the_plans_table_read_bottom_up() -> None:
    assert [change_class.value for change_class in CLASS_ORDER] == [
        "LIGHT", "SERVICE", "CORE_PROCESS", "CORE", "IMAGE", "SAFE_BOX", "LOCKED",
    ]  # fmt: skip
    assert set(CLASS_ORDER) == set(ChangeClass)
    assert [class_rank(change_class) for change_class in CLASS_ORDER] == list(range(7))
    assert UNKNOWN_PATH_CLASS is ChangeClass.CORE
    assert NEW_TOP_LEVEL_PACKAGE_CLASS is ChangeClass.SAFE_BOX


def test_the_flags_are_the_plans_list_and_the_router_act() -> None:
    assert [flag.value for flag in Flag] == [
        "DEP", "TEST_WEAKENING", "PERMISSION_WIDENING", "MIGRATION", "SEAM",
        "INJECTION_SUSPECT", "ENV_DETECTION", "REACH_AROUND", "TIME_BOMB", "SIZE",
        "SAFEBOX_IMITATION", "NEEDS_ROUTER_ACT",
    ]  # fmt: skip


def test_the_outcomes_hold_void_paused_and_unmeasured() -> None:
    assert [outcome.value for outcome in Outcome] == [
        "PASS", "RED", "FAIL", "FLAKY", "INCONCLUSIVE", "NOT_EXERCISED", "VOID_PAUSED",
        "VOID_MARKET", "USER_ABORTED", "UNPROVEN", "UNMEASURED", "NO_GAIN", "PENDING",
    ]  # fmt: skip


def test_the_kind_rule_sets_are_the_plans() -> None:
    assert (
        frozenset({ProposalKind.FIX_FAILURE, ProposalKind.REFACTOR, ProposalKind.SPEED})
        == KINDS_WITHOUT_GAIN
    )
    assert (
        frozenset(
            {
                ProposalKind.RISK_LOGIC,
                ProposalKind.EXEC_QUALITY,
                ProposalKind.PROTECTION,
                ProposalKind.RECON,
            }
        )
        == KINDS_NEEDING_DECISION_DIFF
    )
    assert IDENTITY_KINDS == KINDS_WITHOUT_GAIN


# ---------------------------------------------------------------------------------------------
# Classes
# ---------------------------------------------------------------------------------------------


def test_the_highest_class_wins() -> None:
    assert highest_class([ChangeClass.LIGHT, ChangeClass.CORE, ChangeClass.SERVICE]) is (
        ChangeClass.CORE
    )
    assert highest_class([ChangeClass.IMAGE, ChangeClass.CORE]) is ChangeClass.IMAGE
    assert highest_class([ChangeClass.SAFE_BOX, ChangeClass.LOCKED]) is ChangeClass.LOCKED
    with pytest.raises(ValueError, match="no class"):
        highest_class([])


@pytest.mark.parametrize("claimed", [None, *ChangeClass])
def test_the_judged_class_is_the_computed_one_whatever_the_claim(
    claimed: ChangeClass | None,
) -> None:
    assert judged_class(ChangeClass.CORE, claimed) is ChangeClass.CORE


def test_an_under_claim_is_named_and_an_over_claim_is_not() -> None:
    assert under_claimed(ChangeClass.CORE, ChangeClass.LIGHT)
    assert not under_claimed(ChangeClass.CORE, ChangeClass.CORE)
    assert not under_claimed(ChangeClass.CORE, ChangeClass.SAFE_BOX)
    assert not under_claimed(ChangeClass.CORE, None)


def test_a_class_is_a_change_class() -> None:
    with pytest.raises(TypeError):
        class_rank("CORE")  # type: ignore[arg-type]
    with pytest.raises(TypeError):
        judged_class(ChangeClass.CORE, "LIGHT")  # type: ignore[arg-type]


@pytest.mark.parametrize("kind", list(ProposalKind))
def test_identity_kinds_are_refactor_speed_and_crash_fix(kind: ProposalKind) -> None:
    expected = ChangeMode.IDENTITY if kind in IDENTITY_KINDS else ChangeMode.BEHAVIOUR
    assert change_mode(kind) is expected


# ---------------------------------------------------------------------------------------------
# SIProposal v1
# ---------------------------------------------------------------------------------------------


def test_a_valid_proposal_is_built_and_knows_its_mode() -> None:
    built = proposal()
    assert built.mode is ChangeMode.BEHAVIOUR
    assert proposal(kind=ProposalKind.REFACTOR, gain=None).mode is ChangeMode.IDENTITY
    assert built.cost_estimate.build_hours == D("0.5")


@pytest.mark.parametrize(
    "changes",
    [
        {"v": 2},
        {"v": True},
        {"id": "sip_0123456789ABCDEFGHJKMNPQR"},
        {"id": "sip_0123456789ABCDEFGHJKMNPQRI"},
        {"id": "sip_0123456789abcdefghjkmnpqrs"},
        {"id": "pid_0123456789ABCDEFGHJKMNPQRS"},
        {"created_utc_ns": -1},
        {"title_en": "x" * (TITLE_MAX_CHARS + 1)},
        {"title_ar": "ع" * (TITLE_MAX_CHARS + 1)},
        {"title_en": "   "},
        {"risk_note": "x" * (RISK_NOTE_MAX_CHARS + 1)},
        {"prereg_sha256": "AB" * 32},
        {"prereg_sha256": "ab" * 31},
    ],
)
def test_a_malformed_proposal_field_is_refused(changes: dict[str, object]) -> None:
    with pytest.raises(ValueError):  # noqa: PT011 - each case names a different field
        proposal(**changes)


@pytest.mark.parametrize(
    "changes",
    [
        {"id": 7},
        {"created_utc_ns": "1"},
        {"source": "COUNCIL"},
        {"kind": "FEATURE"},
        {"class_claimed": "CORE"},
        {"title_en": None},
        {"proposer": ("CLAUDE_CLI", "m", "1", "d")},
        {"gain": {"claim": "MEASURED"}},
        {"taint": "BRAIN"},
    ],
)
def test_a_wrongly_typed_proposal_field_is_refused(changes: dict[str, object]) -> None:
    with pytest.raises(TypeError):
        proposal(**changes)


@pytest.mark.parametrize("kind", sorted(KINDS_WITHOUT_GAIN))
def test_fix_failure_refactor_and_speed_carry_no_gain_field(kind: ProposalKind) -> None:
    assert proposal(kind=kind, gain=None).gain is None
    with pytest.raises(ValueError, match="no gain field"):
        proposal(kind=kind)


@pytest.mark.parametrize("kind", sorted(KINDS_NEEDING_DECISION_DIFF))
def test_the_four_decision_kinds_need_an_expected_decision_diff(kind: ProposalKind) -> None:
    with pytest.raises(ValueError, match="expected_decision_diff"):
        proposal(kind=kind)
    built = proposal(kind=kind, plan=plan(expected_decision_diff=("decision.code",)))
    assert built.plan.expected_decision_diff == ("decision.code",)


def test_other_kinds_may_have_no_gain_and_no_decision_diff() -> None:
    assert proposal(kind=ProposalKind.TEST_ONLY, gain=None).gain is None
    assert proposal(kind=ProposalKind.PORTAL).plan.expected_decision_diff is None


def test_the_problem_cites_evidence_and_caps_its_statement() -> None:
    with pytest.raises(ValueError, match="EvidenceRef"):
        Problem("A statement.", ())
    with pytest.raises(ValueError, match="statement"):
        Problem("x" * (STATEMENT_MAX_CHARS + 1), (evidence(),))
    with pytest.raises(TypeError):
        Problem("A statement.", [evidence()])  # type: ignore[arg-type]


@pytest.mark.parametrize(
    "changes",
    [
        {"ref_id": ""},
        {"ref_id": "a b"},
        {"unit": "x" * 129},
        {"quote_sha256": "zz" * 32},
        {"claimed_value": D("NaN")},
    ],
)
def test_a_malformed_evidence_ref_is_refused(changes: dict[str, object]) -> None:
    with pytest.raises(ValueError):  # noqa: PT011 - each case names a different field
        evidence(**changes)


def test_an_evidence_ref_is_typed() -> None:
    with pytest.raises(TypeError):
        evidence(kind="INCIDENT")
    with pytest.raises(TypeError):
        evidence(claimed_value=1.5)
    with pytest.raises(TypeError):
        evidence(window_utc=(1, 2))


def test_a_utc_window_does_not_end_before_it_starts() -> None:
    assert UtcWindow(5, 5).end_ms == 5
    with pytest.raises(ValueError, match="ends before"):
        UtcWindow(6, 5)
    with pytest.raises(ValueError, match="outside"):
        UtcWindow(-1, 5)


@pytest.mark.parametrize(
    "changes",
    [
        {"summary": ""},
        {"summary": "x" * (SUMMARY_MAX_CHARS + 1)},
        {"non_goals": "x" * (NON_GOALS_MAX_CHARS + 1)},
        {"areas": ("risk", "risk")},
        {"venues": ("",)},
        {"new_egress_hosts": ("API.example.com",)},
        {"new_egress_hosts": ("localhost",)},
        {"new_dependencies": ("httpx 1",)},
        {"est_changed_lines": -1},
        {"expected_decision_diff": ("a", "a")},
    ],
)
def test_a_malformed_plan_is_refused(changes: dict[str, object]) -> None:
    with pytest.raises(ValueError):  # noqa: PT011 - each case names a different field
        plan(**changes)


def test_a_plan_is_typed() -> None:
    with pytest.raises(TypeError):
        plan(areas=["risk"])
    with pytest.raises(TypeError):
        plan(migration="NONE")
    with pytest.raises(TypeError):
        plan(venues=(3,))
    assert plan(new_egress_hosts=("api.example.com",)).new_egress_hosts == ("api.example.com",)


@pytest.mark.parametrize(
    "changes",
    [
        {"mde": D(0)},
        {"mde": D(-1)},
        {"horizon_events": 0},
        {"horizon_days_max": 0},
        {"metric_id": "slippage"},
    ],
)
def test_a_malformed_primary_metric_is_refused(changes: dict[str, object]) -> None:
    with pytest.raises(ValueError):  # noqa: PT011 - each case names a different field
        primary(**changes)


def test_the_gain_alpha_is_fixed_and_guardrails_are_metric_ids() -> None:
    with pytest.raises(ValueError, match=r"0\.05"):
        gain(alpha=D("0.10"))
    with pytest.raises(ValueError, match="metric id"):
        gain(guardrails=("reject rate",))
    with pytest.raises(ValueError, match="duplicate"):
        gain(guardrails=("EXEC.REJECT_RATE", "EXEC.REJECT_RATE"))
    with pytest.raises(TypeError):
        gain(guardrails=["EXEC.REJECT_RATE"])
    with pytest.raises(TypeError):
        gain(primary="EXEC.FILL_RATIO")


def test_the_proposer_fields_are_tokens() -> None:
    with pytest.raises(ValueError, match=r"proposer\.model"):
        Proposer("CLAUDE_CLI", "", "2.1.0", "dis_01")
    with pytest.raises(TypeError):
        Proposer("CLAUDE_CLI", "m", 2, "dis_01")  # type: ignore[arg-type]


def test_a_cost_estimate_is_positive() -> None:
    with pytest.raises(ValueError, match="positive"):
        CostEstimate(0, 0)
    with pytest.raises(ValueError, match="outside"):
        CostEstimate(-1, 10)
    assert CostEstimate(0, 90).build_hours == D("1.5")


def test_taint_covers_every_text_field_and_names_external_text() -> None:
    assert not taint().external
    assert taint(non_goals=Taint.EXTERNAL).external
    with pytest.raises(TypeError):
        taint(summary="BRAIN")  # type: ignore[arg-type]


# ---------------------------------------------------------------------------------------------
# Measurability (4.10 F3)
# ---------------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("sigma", "mde", "paired", "n"),
    [
        ("1", "0.5", False, 50),  # 12.4 x 1 / 0.25 = 49.6
        ("1", "0.5", True, 25),  # 6.2 x 1 / 0.25 = 24.8
        ("5", "1", False, 310),  # 12.4 x 25 = 310 exactly: no rounding up
        ("10", "1", True, 620),  # 6.2 x 100 = 620 exactly
        ("4", "1", False, 199),  # 12.4 x 16 = 198.4
        ("4", "1", True, 100),  # 6.2 x 16 = 99.2
        ("0.1", "0.01", False, 1240),  # 12.4 x 0.01 / 0.0001
        ("1", "3", False, 2),  # 12.4 / 9 = 1.377...
        ("0.001", "1", True, 1),  # 6.2E-6, rounded up to one event
    ],
)
def test_measurability_goldens(sigma: str, mde: str, *, paired: bool, n: int) -> None:
    assert measurability_n(D(sigma), D(mde), paired=paired) == n


def test_measurability_inputs_are_positive_decimals() -> None:
    with pytest.raises(ValueError, match="sigma"):
        measurability_n(D(0), D(1), paired=False)
    with pytest.raises(ValueError, match="mde"):
        measurability_n(D(1), D(-1), paired=False)
    with pytest.raises(TypeError):
        measurability_n(1.0, D(1), paired=False)  # type: ignore[arg-type]
    with pytest.raises(TypeError):
        measurability_n(D(1), D(1), paired=1)  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="finite"):
        measurability_n(D("Infinity"), D(1), paired=False)


@pytest.mark.parametrize(
    ("n", "rate", "claim"),
    [
        (50, "2", GainClaim.MEASURED),  # 25 days
        (60, "2", GainClaim.MEASURED),  # exactly 30 days
        (61, "2", GainClaim.UNMEASURED),  # 30.5 days: "more than 30 days"
        (50, "1", GainClaim.UNMEASURED),  # 50 days
        (1, "0", GainClaim.UNMEASURED),  # no events at all
        (3, "0.1", GainClaim.MEASURED),  # exactly 30 days at a slow rate
    ],
)
def test_a_claim_needing_more_than_30_days_is_unmeasured(
    n: int, rate: str, claim: GainClaim
) -> None:
    assert measured_claim(n, D(rate)) is claim


def test_measured_claim_inputs() -> None:
    with pytest.raises(ValueError, match="outside"):
        measured_claim(0, D(1))
    with pytest.raises(ValueError, match="negative"):
        measured_claim(5, D(-1))


@pytest.mark.parametrize(
    ("claim", "age", "factor"),
    [
        (GainClaim.MEASURED, None, "1"),
        (None, None, "1"),
        (GainClaim.UNMEASURED, None, "0.5"),
        (GainClaim.MEASURED, "10", "0.5"),
        (GainClaim.UNMEASURED, "0", "0.25"),
        (GainClaim.MEASURED, "29.99", "0.5"),
        (GainClaim.MEASURED, "30", "1"),
    ],
)
def test_measurability_factor(claim: GainClaim | None, age: str | None, factor: str) -> None:
    days = None if age is None else D(age)
    assert measurability_factor(claim, no_gain_age_days=days) == D(factor)


def test_measurability_factor_inputs() -> None:
    with pytest.raises(ValueError, match="negative"):
        measurability_factor(None, no_gain_age_days=D(-1))
    with pytest.raises(TypeError):
        measurability_factor("MEASURED", no_gain_age_days=None)  # type: ignore[arg-type]


# ---------------------------------------------------------------------------------------------
# The priority score (4.16)
# ---------------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("days", "score"),
    [("0", "0.24"), ("10", "0.36"), ("20", "0.48"), ("100", "0.48")],
)
def test_priority_score_goldens(days: str, score: str) -> None:
    value = priority_score(
        p_success=D("0.6"),
        council_support=D("0.8"),
        measurability=D(1),
        sessions=D(1),
        build_hours=D(1),
        days_waiting=D(days),
    )
    assert value == D(score)


def test_an_unmeasured_claim_halves_the_score() -> None:
    def score(measurability: Decimal) -> Decimal:
        return priority_score(
            p_success=D("0.5"),
            council_support=D(1),
            measurability=measurability,
            sessions=D(2),
            build_hours=D("0.5"),
            days_waiting=D(0),
        )

    assert score(D(1)) == D("0.2")
    assert score(measurability_factor(GainClaim.UNMEASURED, no_gain_age_days=None)) == D("0.1")


@pytest.mark.parametrize(
    "changes",
    [
        {"p_success": D("1.01")},
        {"council_support": D(-1)},
        {"measurability": D(2)},
        {"sessions": D(-1)},
        {"build_hours": D(-1)},
        {"days_waiting": D(-1)},
        {"sessions": D(0), "build_hours": D(0)},
    ],
)
def test_priority_score_inputs_are_checked(changes: dict[str, Decimal]) -> None:
    arguments = {
        "p_success": D("0.5"),
        "council_support": D("0.5"),
        "measurability": D(1),
        "sessions": D(1),
        "build_hours": D(1),
        "days_waiting": D(0),
    }
    arguments.update(changes)
    with pytest.raises(ValueError):  # noqa: PT011 - each case names a different input
        priority_score(**arguments)


def test_dataclass_replace_keeps_the_checks() -> None:
    built = proposal()
    with pytest.raises(ValueError, match="title_en"):
        dataclasses.replace(built, title_en="")
