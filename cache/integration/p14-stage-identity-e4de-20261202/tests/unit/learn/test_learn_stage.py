"""LE10 learn_stage: S0 pre-registration, the replay screen and the S0-S4 ladder (PLAN 5.5).

The S1 and S2 verdicts come from the real producers (evaluate_study, evaluate_paper_stage) on
concrete paired windows. Every refusal control uses an external constructor or the actual
producer, and the mutant tests remove each guard in turn and pin the exact outcome the same
control then reaches (lesson 81).

Every state tracks one registered variant; every stage verdict names its registration and
variant, and advance refuses one of another registration (PREREG_MISMATCH) or another variant
(VARIANT_MISMATCH), including the passed S1 of variant A beside the paper trades of variant B
(review r2a [0]). The foreign verdicts come from the same real producers with only their
identity changed. Tests run only on Linux.
"""

from collections.abc import Callable
from decimal import Decimal
from functools import cache
from typing import Any, Final

import pytest
from pydantic import ValidationError

import trader_domain.learn_gate as gate_module
import trader_domain.learn_stage as stage_module
from trader_domain.brain_pack import RegimeBucket
from trader_domain.contract_family import ContractFamily
from trader_domain.lab_vocab import INT64_MAX
from trader_domain.learn_adapt import CellKey, ParamChange, ParamSpec, Proposer
from trader_domain.learn_gate import (
    DAY_NS,
    GatePolicy,
    GridPoint,
    LoosenEvidence,
    PairedEpisode,
    PaperVerdict,
    SlippageEvidence,
    StudyVerdict,
    evaluate_paper_stage,
    evaluate_study,
)
from trader_domain.learn_seq import ELondBudget
from trader_domain.learn_stage import (
    EvidenceBook,
    PairingKey,
    PreRegistration,
    ProbationRecord,
    ProbationRefusal,
    ProbationVerdict,
    ReplayRefusal,
    ReplayResult,
    ReplayScreenVerdict,
    Stage,
    StageEvidence,
    StagePolicy,
    StageRefusal,
    StageRefusedError,
    StageState,
    StageVerdict,
    advance,
    evaluate_probation,
    register,
    screen_replay,
)
from trader_domain.learn_vocab import Direction

D = Decimal
HASH: Final = "ab" * 32
RESULT_SHA: Final = "cd" * 32
BASE: Final = 100 * DAY_NS
"""The S1 window opens on day 100; the registration is one nanosecond earlier."""
OLD_RULE: Final = "rv_" + "0" * 26
NEW_RULE: Final = "rv_" + "1" * 26
OTHER_RULE: Final = "rv_" + "2" * 26
PAIRING: Final = PairingKey(kind="STUDY", ref="study-0001")
FOREIGN_PAIRINGS: Final = (
    PairingKey(kind="STUDY", ref="study-0002"),
    PairingKey(kind="EPISODE_SLOT", ref="study-0001"),
)
SYMBOLS: Final = ("BTCUSDT", "ETHUSDT", "SOLUSDT", "XRPUSDT", "ADAUSDT", "DOGEUSDT")
PERIOD_D: Final = (D("1.5"), D("1.0"), D("-0.5"), D("1.0"))
PAPER_D: Final = (D("1.0"), D("0.5"))
CHAMPION_R: Final = D("0.25")
GATE: Final = GatePolicy(
    policy_hash=HASH,
    fdr_alpha=D("0.10"),
    lambda_cap=D("0.75"),
    clip_r=D(3),
    s1_min_obs=100,
    s1_min_symbols=5,
    s1_min_regimes=2,
    s1_min_per_regime=20,
    s1_min_days=3,
    step_rel_max=D("0.20"),
    grid_steps=1,
    concentration_symbol=D("0.20"),
    concentration_day=D("0.25"),
    trim=D("0.05"),
    max_excluded_share=D("0.30"),
    stress_multiple=D(2),
    s2_min_trades=50,
    s2_min_n_eff=40,
    s2_min_days=2,
    s2_cs_alpha=D("0.05"),
    s2_cs_lower_floor=D("-0.05"),
    s2_slippage_multiple=D("1.5"),
    s2_frequency_band=D("0.5"),
)
POLICY: Final = StagePolicy(
    policy_hash=HASH,
    replay_min_mean_d=D("-0.02"),
    replay_cost_multiple=D(2),
    probation_min_trades=50,
    probation_min_days=5,
)
PROPOSER: Final = Proposer(
    kind="CODE", provider=None, model=None, cli_version=None, episode_ref=None, actor_ref="weekly"
)
CHANGE: Final = ParamChange(
    rule_version_id=OLD_RULE,
    new_rule_version_id=NEW_RULE,
    new_version_label="v1.1",
    name="entry.z_min",
    old=D("0.5"),
    new=D("0.4"),
    predicted_frequency_before=None,
    predicted_frequency_after=None,
)
PREREG_GOLDEN_SHA256: Final = "3d93e6d3be982ee350e1ef8bc20dfe04ec207b099f21ec722e82030416df5253"


def prereg(**changes: Any) -> PreRegistration:
    values: dict[str, Any] = {
        "schema_version": 1,
        "lineage_id": "lin-trend",
        "scope": CHANGE,
        "before": D("0.5"),
        "after": D("0.4"),
        "policy_hash": HASH,
        "proposer": PROPOSER,
        "variants": (NEW_RULE,),
        "pairing_key": PAIRING,
        "book": "LIVE",
        "registered_ns": BASE - 1,
        "window_open_ns": BASE,
    }
    return PreRegistration(**(values | changes))


PREREG: Final = prereg()
OTHER_PREREG: Final = prereg(registered_ns=BASE - 2)
"""A genuine other registration of the same change: its hash differs from PREREG's."""
TWO_VARIANTS: Final = prereg(variants=(NEW_RULE, OTHER_RULE))
"""One study registering two variants; a state tracks one of them."""


def replay_result(**changes: Any) -> ReplayResult:
    values: dict[str, Any] = {
        "result_sha256": RESULT_SHA,
        "prereg_hash": PREREG.prereg_hash,
        "variant_ref": NEW_RULE,
        "pairing_key": PAIRING,
        "policy_hash": HASH,
        "cost_multiple": D(2),
        "paired_mean_d": D("0.01"),
        "own_expectancy": D("0.03"),
    }
    return ReplayResult(**(values | changes))


# --- real S1/S2 producers on concrete windows --------------------------------------------------


def study_slots(*, symbols: int = 6, offset: int = BASE) -> list[PairedEpisode]:
    """120 paired slots over 5 UTC days from ``offset``: the healthy S1 window of the gate tests."""
    return [
        PairedEpisode(
            episode_ref=f"ep-{i:04d}",
            at_ns=offset + (i % 5) * DAY_NS + i,
            symbol=SYMBOLS[i % symbols],
            regime_bucket=(RegimeBucket.UP_NORMAL, RegimeBucket.RANGE_NORMAL)[i % 2],
            cluster_id=f"cl-{i:04d}",
            r_variant=PERIOD_D[i // 30] + CHAMPION_R,
            r_champion=CHAMPION_R,
            exclusion=None,
        )
        for i in range(120)
    ]


def study_verdict(
    episodes: list[PairedEpisode],
    *,
    prereg_hash: str = PREREG.prereg_hash,
    variant_ref: str = NEW_RULE,
) -> StudyVerdict:
    spec = ParamSpec(
        name="entry.z_min",
        lo=D(0),
        hi=D(1),
        grid_step=D("0.1"),
        default=D(0),
        direction_when_raised=Direction.TIGHTEN,
        frequency_proxy=False,
    )
    return evaluate_study(
        episodes,
        policy=GATE,
        budget=ELondBudget(alpha=D("0.10")),
        overlap_lags=0,
        evidence=LoosenEvidence(
            grid_point=GridPoint(spec=spec, value=D("0.4")),
            neighbour_centres=(D("0.1"), D("0.2")),
            long_mean=D("0.5"),
            recent_mean=D("0.4"),
            change_point=None,
            estimate_share=D(0),
        ),
        prereg_hash=prereg_hash,
        variant_ref=variant_ref,
    )


@cache
def s1(prereg_hash: str = PREREG.prereg_hash, variant_ref: str = NEW_RULE) -> StudyVerdict:
    got = study_verdict(study_slots(), prereg_hash=prereg_hash, variant_ref=variant_ref)
    assert got.passed is True
    assert (got.window_start_ns, got.window_end_ns) == (BASE, BASE + 4 * DAY_NS + 119)
    assert (got.prereg_hash, got.variant_ref) == (prereg_hash, variant_ref)
    return got


def paper_verdict(s1_verdict: StudyVerdict) -> PaperVerdict:
    """The healthy paper window after ``s1_verdict``, of that verdict's own registration and
    variant (the producer refuses any other)."""
    days = (BASE // DAY_NS + 10, BASE // DAY_NS + 11)
    slots = [
        PairedEpisode(
            episode_ref=f"pp-{i:04d}",
            at_ns=days[(i // 2) % 2] * DAY_NS + i,
            symbol=SYMBOLS[i % 6],
            regime_bucket=RegimeBucket.UP_NORMAL,
            cluster_id=f"pc-{i:04d}",
            r_variant=PAPER_D[i % 2] + CHAMPION_R,
            r_champion=CHAMPION_R,
            exclusion=None,
        )
        for i in range(60)
    ]
    return evaluate_paper_stage(
        slots,
        policy=GATE,
        s1=s1_verdict,
        overlap_lags=0,
        slippage=SlippageEvidence(paper=D("1.2"), model=D(1)),
        predicted_trades_per_day=D(30),
        protection_incidents=0,
        prereg_hash=s1_verdict.prereg_hash,
        variant_ref=s1_verdict.variant_ref,
    )


@cache
def s2(prereg_hash: str = PREREG.prereg_hash, variant_ref: str = NEW_RULE) -> PaperVerdict:
    got = paper_verdict(s1(prereg_hash, variant_ref))
    assert got.passed is True
    assert (got.prereg_hash, got.variant_ref) == (prereg_hash, variant_ref)
    return got


S2_END: Final = (BASE // DAY_NS + 11) * DAY_NS + 59
S3_AT: Final = S2_END + 1


def probation(*, registration: PreRegistration = PREREG, **changes: Any) -> ProbationVerdict:
    values: dict[str, Any] = {
        "prereg_hash": registration.prereg_hash,
        "variant_ref": NEW_RULE,
        "start_ns": S3_AT,
        "end_ns": S3_AT + 5 * DAY_NS,
        "book_trades": 50,
        "alarms": 0,
    }
    return evaluate_probation(
        ProbationRecord(**(values | changes)), prereg=registration, policy=POLICY
    )


def bound(
    verdict: StageVerdict,
    source: EvidenceBook,
    *,
    key: PairingKey = PAIRING,
    prereg_hash: str | None = None,
) -> StageEvidence:
    return StageEvidence(
        prereg_hash=PREREG.prereg_hash if prereg_hash is None else prereg_hash,
        pairing_key=key,
        source=source,
        verdict=verdict,
    )


def healthy_evidence(
    stage: Stage, registration: PreRegistration = PREREG, variant: str = NEW_RULE
) -> StageEvidence:
    """The passed verdict of ``stage`` from its real producer, bound to ``registration`` (the
    verdicts measured ``variant``)."""
    book = EvidenceBook(registration.book)
    if stage is Stage.S0_PROPOSED:
        verdict: StageVerdict = screen_replay(
            replay_result(prereg_hash=registration.prereg_hash, variant_ref=variant),
            prereg=registration,
            policy=POLICY,
        )
        source = EvidenceBook.HYPOTHETICAL
    elif stage is Stage.S1_SHADOW:
        verdict, source = s1(registration.prereg_hash, variant), EvidenceBook.HYPOTHETICAL
    elif stage is Stage.S2_PAPER:
        verdict, source = s2(registration.prereg_hash, variant), EvidenceBook.PAPER
    else:
        verdict = probation(registration=registration, variant_ref=variant)
        source = book
    return bound(verdict, source, prereg_hash=registration.prereg_hash)


STEP_AT: Final = {
    Stage.S0_PROPOSED: BASE,
    Stage.S1_SHADOW: BASE + 4 * DAY_NS + 119,
    Stage.S2_PAPER: S3_AT,
    Stage.S3_PROBATION: S3_AT + 5 * DAY_NS,
}


def step(state: StageState, registration: PreRegistration = PREREG) -> StageState:
    target = tuple(Stage)[tuple(Stage).index(state.stage) + 1]
    return advance(
        state,
        target=target,
        prereg=registration,
        policy=POLICY,
        evidence=healthy_evidence(state.stage, registration, state.variant_ref),
        at_ns=STEP_AT[state.stage],
    )


def reached(
    stage: Stage, registration: PreRegistration = PREREG, variant: str = NEW_RULE
) -> StageState:
    state = register(registration, policy=POLICY, variant_ref=variant)
    while state.stage is not stage:
        state = step(state, registration)
    return state


def refusal_of(action: Callable[[], object]) -> StageRefusal | str:
    """The single StageRefusal an action raises; 'ACCEPTED' or the error type otherwise."""
    try:
        action()
    except StageRefusedError as error:
        return error.reason
    except ValueError as error:
        return type(error).__name__
    return "ACCEPTED"


# --- S0 pre-registration -----------------------------------------------------------------------


def test_preregistration_hash_is_the_canonical_sha256_golden() -> None:
    assert PREREG.prereg_hash == PREREG.digest() == PREREG_GOLDEN_SHA256
    assert PreRegistration.from_bytes(PREREG.canonical_bytes()) == PREREG
    assert prereg(registered_ns=BASE - 2).prereg_hash != PREREG.prereg_hash


def test_a_cell_scope_registration_roundtrips_and_binds_its_lineage() -> None:
    cell = CellKey(
        lineage_id="lin-trend",
        family=ContractFamily.CRYPTO_PERPETUAL,
        regime_bucket=RegimeBucket.UP_NORMAL,
    )
    got = prereg(scope=cell, before=D("0.5"), after=D(1))
    assert PreRegistration.from_bytes(got.canonical_bytes()) == got
    assert isinstance(PreRegistration.from_bytes(got.canonical_bytes()).scope, CellKey)
    with pytest.raises(ValidationError, match="registered lineage"):
        prereg(scope=cell.model_copy(update={"lineage_id": "lin-other"}), after=D(1))


@pytest.mark.parametrize(("registered", "window"), [(BASE, BASE), (BASE + 1, BASE), (0, 0)])
def test_a_registration_at_or_after_its_window_open_is_refused(
    registered: int, window: int
) -> None:
    with pytest.raises(ValidationError, match="strictly before its window opens"):
        prereg(registered_ns=registered, window_open_ns=window)


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"variants": (NEW_RULE, NEW_RULE)}, "occur once"),
        ({"variants": (OTHER_RULE, NEW_RULE)}, "sorted order"),
        ({"variants": ()}, "at least 1"),
        ({"variants": tuple(f"rv_{i}" + "3" * 25 for i in range(5))}, "at most 4"),
        ({"before": D("0.4")}, "changes its value|exact values"),
        ({"after": D("0.3")}, "exact values"),
        ({"variants": (OTHER_RULE,)}, "registered variant"),
        ({"book": "HYPOTHETICAL"}, "PAPER"),
    ],
)
def test_preregistration_refuses_an_incomplete_or_inconsistent_registration(
    changes: dict[str, Any], message: str
) -> None:
    with pytest.raises(ValidationError, match=message):
        prereg(**changes)


def test_four_variants_are_the_cap() -> None:
    variants = tuple(sorted((NEW_RULE, *(f"rv_{i}" + "3" * 25 for i in range(3)))))
    assert len(prereg(variants=variants).variants) == 4


def test_register_enters_s0_at_the_registration_time() -> None:
    state = register(PREREG, policy=POLICY, variant_ref=NEW_RULE)
    assert (state.stage, state.m_state, state.entered_ns, state.evidence_digests) == (
        Stage.S0_PROPOSED,
        None,
        BASE - 1,
        (),
    )
    assert (state.prereg_hash, state.variant_ref) == (PREREG.prereg_hash, NEW_RULE)
    other = POLICY.model_copy(update={"policy_hash": "ef" * 32})
    assert (
        refusal_of(lambda: register(PREREG, policy=other, variant_ref=NEW_RULE))
        is StageRefusal.POLICY_MISMATCH
    )


def test_register_tracks_one_of_the_registered_variants() -> None:
    for variant in TWO_VARIANTS.variants:
        state = register(TWO_VARIANTS, policy=POLICY, variant_ref=variant)
        assert (state.prereg_hash, state.variant_ref) == (TWO_VARIANTS.prereg_hash, variant)
    assert OTHER_RULE not in PREREG.variants
    assert unregistered_variant_control() is StageRefusal.VARIANT_MISMATCH


def test_stage_refusal_is_a_closed_catalogue() -> None:
    assert [reason.value for reason in StageRefusal] == [
        "STAGE_SKIP",
        "WRONG_EVIDENCE_STAGE",
        "PREREG_MISMATCH",
        "VARIANT_MISMATCH",
        "PAIRING_KEY_MISMATCH",
        "POLICY_MISMATCH",
        "HYPOTHETICAL_OR_PAPER_FOR_LIVE",
        "SOURCE_MISMATCH",
        "VERDICT_NOT_PASSED",
        "EVIDENCE_BEFORE_WINDOW",
        "EVIDENCE_NOT_CHAINED",
        "TIME_ORDER",
    ]


# --- S0 replay screen --------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("mean", "own", "cost", "refusals"),
    [
        (D("0.01"), D("0.03"), D(2), ()),
        (D("-0.02"), D(0), D(2), ()),
        (D("-0.0200000001"), D(0), D(2), (ReplayRefusal.MEAN_D_BELOW_FLOOR,)),
        (D("-0.02"), D("-0.0000001"), D(2), (ReplayRefusal.OWN_EXPECTANCY_NEGATIVE,)),
        (None, D("0.03"), D(2), (ReplayRefusal.MEAN_D_BELOW_FLOOR,)),
        (D("0.01"), None, D(2), (ReplayRefusal.OWN_EXPECTANCY_NEGATIVE,)),
        (D("0.01"), D("0.03"), D(1), (ReplayRefusal.COST_STRESS_MISMATCH,)),
        (
            None,
            None,
            D(3),
            (
                ReplayRefusal.COST_STRESS_MISMATCH,
                ReplayRefusal.MEAN_D_BELOW_FLOOR,
                ReplayRefusal.OWN_EXPECTANCY_NEGATIVE,
            ),
        ),
    ],
)
def test_replay_screen_goldens(
    mean: Decimal | None, own: Decimal | None, cost: Decimal, refusals: tuple[ReplayRefusal, ...]
) -> None:
    got = screen_replay(
        replay_result(paired_mean_d=mean, own_expectancy=own, cost_multiple=cost),
        prereg=PREREG,
        policy=POLICY,
    )
    assert (got.passed, got.refusals) == (not refusals, refusals)
    assert (got.paired_mean_d, got.own_expectancy, got.result_sha256) == (mean, own, RESULT_SHA)
    assert (got.prereg_hash, got.variant_ref, got.policy_hash, got.stage) == (
        PREREG.prereg_hash,
        NEW_RULE,
        HASH,
        "S0",
    )


def test_replay_floor_is_the_policy_field() -> None:
    tight = POLICY.model_copy(update={"replay_min_mean_d": D("0.02")})
    got = screen_replay(replay_result(), prereg=PREREG, policy=tight)
    assert got.refusals == (ReplayRefusal.MEAN_D_BELOW_FLOOR,)


@pytest.mark.parametrize(
    ("changes", "reason"),
    [
        ({"prereg_hash": "ef" * 32}, StageRefusal.PREREG_MISMATCH),
        ({"pairing_key": FOREIGN_PAIRINGS[0]}, StageRefusal.PAIRING_KEY_MISMATCH),
        ({"pairing_key": FOREIGN_PAIRINGS[1]}, StageRefusal.PAIRING_KEY_MISMATCH),
        ({"policy_hash": "ef" * 32}, StageRefusal.POLICY_MISMATCH),
        ({"variant_ref": OTHER_RULE}, StageRefusal.VARIANT_MISMATCH),
    ],
)
def test_replay_screen_refuses_a_result_bound_elsewhere(
    changes: dict[str, Any], reason: StageRefusal
) -> None:
    result = replay_result(**changes)
    assert refusal_of(lambda: screen_replay(result, prereg=PREREG, policy=POLICY)) is reason


# --- the S0..S4 ladder -------------------------------------------------------------------------


def test_the_full_ladder_steps_once_per_stage_to_one_up_level() -> None:
    state = register(PREREG, policy=POLICY, variant_ref=NEW_RULE)
    seen = [(state.stage, state.m_state)]
    for _ in range(4):
        state = step(state)
        seen.append((state.stage, state.m_state))
    assert seen == [
        (Stage.S0_PROPOSED, None),
        (Stage.S1_SHADOW, None),
        (Stage.S2_PAPER, None),
        (Stage.S3_PROBATION, D("0.5")),
        (Stage.S4_ACTIVE, D(1)),
    ]
    assert len(state.evidence_digests) == 4
    assert state.entered_ns == S3_AT + 5 * DAY_NS
    assert state.window_end_ns == S3_AT + 5 * DAY_NS
    assert (state.prereg_hash, state.variant_ref) == (PREREG.prereg_hash, NEW_RULE)


def test_a_paper_book_registration_climbs_on_paper_probation_rows() -> None:
    paper_book = prereg(book="PAPER")
    assert reached(Stage.S4_ACTIVE, paper_book).m_state == D(1)


@pytest.mark.parametrize("variant", TWO_VARIANTS.variants)
def test_each_registered_variant_climbs_on_its_own_verdicts(variant: str) -> None:
    state = reached(Stage.S4_ACTIVE, TWO_VARIANTS, variant)
    assert (state.m_state, state.variant_ref) == (D(1), variant)


@pytest.mark.parametrize(
    ("current", "target"),
    [
        (Stage.S0_PROPOSED, Stage.S2_PAPER),
        (Stage.S0_PROPOSED, Stage.S4_ACTIVE),
        (Stage.S1_SHADOW, Stage.S3_PROBATION),
        (Stage.S2_PAPER, Stage.S4_ACTIVE),
        (Stage.S2_PAPER, Stage.S1_SHADOW),
        (Stage.S3_PROBATION, Stage.S3_PROBATION),
        (Stage.S4_ACTIVE, Stage.S4_ACTIVE),
    ],
)
def test_no_stage_is_skipped_or_repeated(current: Stage, target: Stage) -> None:
    state = reached(current)
    evidence = healthy_evidence(current if current is not Stage.S4_ACTIVE else Stage.S3_PROBATION)
    got = refusal_of(
        lambda: advance(
            state, target=target, prereg=PREREG, policy=POLICY, evidence=evidence, at_ns=S3_AT
        )
    )
    assert got is StageRefusal.STAGE_SKIP


def test_a_later_stage_verdict_cannot_carry_an_earlier_step() -> None:
    state = reached(Stage.S1_SHADOW)
    got = refusal_of(
        lambda: advance(
            state,
            target=Stage.S2_PAPER,
            prereg=PREREG,
            policy=POLICY,
            evidence=healthy_evidence(Stage.S2_PAPER),
            at_ns=S3_AT,
        )
    )
    assert got is StageRefusal.WRONG_EVIDENCE_STAGE


@pytest.mark.parametrize("current", list(Stage)[:4])
@pytest.mark.parametrize("key", FOREIGN_PAIRINGS)
def test_lm19_evidence_paired_under_another_key_is_refused_at_every_step(
    current: Stage, key: PairingKey
) -> None:
    state = reached(current)
    healthy = healthy_evidence(current)
    foreign = bound(healthy.verdict, healthy.source, key=key)
    got = refusal_of(
        lambda: advance(
            state,
            target=tuple(Stage)[tuple(Stage).index(current) + 1],
            prereg=PREREG,
            policy=POLICY,
            evidence=foreign,
            at_ns=STEP_AT[current],
        )
    )
    assert got is StageRefusal.PAIRING_KEY_MISMATCH


@pytest.mark.parametrize("source", [EvidenceBook.HYPOTHETICAL, EvidenceBook.PAPER])
def test_lm18_hypothetical_or_paper_rows_never_carry_a_live_up_move(source: EvidenceBook) -> None:
    state = reached(Stage.S3_PROBATION)
    got = refusal_of(
        lambda: advance(
            state,
            target=Stage.S4_ACTIVE,
            prereg=PREREG,
            policy=POLICY,
            evidence=bound(probation(), source),
            at_ns=STEP_AT[Stage.S3_PROBATION],
        )
    )
    assert got is StageRefusal.HYPOTHETICAL_OR_PAPER_FOR_LIVE


@pytest.mark.parametrize(
    ("book", "current", "source"),
    [
        ("PAPER", Stage.S3_PROBATION, EvidenceBook.HYPOTHETICAL),
        ("PAPER", Stage.S3_PROBATION, EvidenceBook.LIVE),
        ("LIVE", Stage.S2_PAPER, EvidenceBook.HYPOTHETICAL),
        ("LIVE", Stage.S2_PAPER, EvidenceBook.LIVE),
        ("LIVE", Stage.S1_SHADOW, EvidenceBook.PAPER),
        ("LIVE", Stage.S0_PROPOSED, EvidenceBook.LIVE),
    ],
)
def test_every_step_reads_its_own_book_only(
    book: str, current: Stage, source: EvidenceBook
) -> None:
    registration = prereg(book=book)
    state = reached(current, registration)
    healthy = healthy_evidence(current, registration)
    got = refusal_of(
        lambda: advance(
            state,
            target=tuple(Stage)[tuple(Stage).index(current) + 1],
            prereg=registration,
            policy=POLICY,
            evidence=bound(healthy.verdict, source, prereg_hash=registration.prereg_hash),
            at_ns=STEP_AT[current],
        )
    )
    assert got is StageRefusal.SOURCE_MISMATCH


def test_a_failed_s1_verdict_never_steps_to_paper() -> None:
    failed = study_verdict(study_slots(symbols=4))
    assert failed.passed is False
    state = reached(Stage.S1_SHADOW)
    got = refusal_of(
        lambda: advance(
            state,
            target=Stage.S2_PAPER,
            prereg=PREREG,
            policy=POLICY,
            evidence=bound(failed, EvidenceBook.HYPOTHETICAL),
            at_ns=STEP_AT[Stage.S1_SHADOW],
        )
    )
    assert got is StageRefusal.VERDICT_NOT_PASSED


def test_a_failed_replay_screen_never_opens_s1() -> None:
    failed = screen_replay(replay_result(own_expectancy=None), prereg=PREREG, policy=POLICY)
    state = register(PREREG, policy=POLICY, variant_ref=NEW_RULE)
    got = refusal_of(
        lambda: advance(
            state,
            target=Stage.S1_SHADOW,
            prereg=PREREG,
            policy=POLICY,
            evidence=bound(failed, EvidenceBook.HYPOTHETICAL),
            at_ns=BASE,
        )
    )
    assert got is StageRefusal.VERDICT_NOT_PASSED


@pytest.mark.parametrize(
    "verdict",
    [
        ReplayScreenVerdict(
            stage="S0",
            prereg_hash=PREREG.prereg_hash,
            variant_ref=NEW_RULE,
            policy_hash=HASH,
            result_sha256=RESULT_SHA,
            passed=True,
            refusals=(),
            cost_multiple=D(2),
            paired_mean_d=None,
            own_expectancy=D("0.03"),
        ),
        ProbationVerdict(
            stage="S3",
            prereg_hash=PREREG.prereg_hash,
            variant_ref=NEW_RULE,
            policy_hash=HASH,
            passed=True,
            refusals=(),
            m_state=D("0.5"),
            book_trades=49,
            elapsed_ns=5 * DAY_NS,
            alarms=0,
            start_ns=S3_AT,
            end_ns=S3_AT + 5 * DAY_NS,
        ),
    ],
    ids=["replay-unmeasured-mean", "probation-49-trades"],
)
def test_a_hand_built_passed_flag_without_its_numbers_is_refused(verdict: StageVerdict) -> None:
    current = Stage.S0_PROPOSED if verdict.stage == "S0" else Stage.S3_PROBATION
    source = EvidenceBook.HYPOTHETICAL if current is Stage.S0_PROPOSED else EvidenceBook.LIVE
    state = reached(current)
    got = refusal_of(
        lambda: advance(
            state,
            target=tuple(Stage)[tuple(Stage).index(current) + 1],
            prereg=PREREG,
            policy=POLICY,
            evidence=bound(verdict, source),
            at_ns=STEP_AT[current],
        )
    )
    assert got is StageRefusal.VERDICT_NOT_PASSED


def test_shadow_evidence_from_before_the_registered_window_is_refused() -> None:
    early = study_verdict(study_slots(offset=BASE - DAY_NS))
    assert early.passed is True
    state = reached(Stage.S1_SHADOW)
    got = refusal_of(
        lambda: advance(
            state,
            target=Stage.S2_PAPER,
            prereg=PREREG,
            policy=POLICY,
            evidence=bound(early, EvidenceBook.HYPOTHETICAL),
            at_ns=STEP_AT[Stage.S1_SHADOW],
        )
    )
    assert got is StageRefusal.EVIDENCE_BEFORE_WINDOW


def test_paper_evidence_chained_to_another_s1_study_is_refused() -> None:
    other_s1 = study_verdict(study_slots(offset=BASE + 1))
    other_paper = paper_verdict(other_s1)
    assert other_paper.passed is True
    assert other_paper.s1_window_end_ns != s1().window_end_ns
    state = reached(Stage.S2_PAPER)
    got = refusal_of(
        lambda: advance(
            state,
            target=Stage.S3_PROBATION,
            prereg=PREREG,
            policy=POLICY,
            evidence=bound(other_paper, EvidenceBook.PAPER),
            at_ns=S3_AT,
        )
    )
    assert got is StageRefusal.EVIDENCE_NOT_CHAINED


PAPER_FRESH_REFUSAL: Final = (
    "DATA_NOT_FRESH is carried exactly when the paper window starts at or before the S1 window end"
)


def stale_paper_input() -> dict[str, Any]:
    """External S2 fields claiming a passed window that starts AT the S1 end (not fresh)."""
    return s2().model_dump() | {"window_start_ns": s1().window_end_ns}


def stale_paper_control() -> StageRefusal | str:
    fields = stale_paper_input()
    return refusal_of(lambda: PaperVerdict(**fields))


def test_an_external_stale_passed_paper_verdict_is_refused() -> None:
    state = reached(Stage.S2_PAPER)
    fields = stale_paper_input()
    assert fields["s1_window_end_ns"] == state.window_end_ns == s1().window_end_ns
    assert BASE <= fields["window_start_ns"] == state.window_end_ns
    assert (fields["passed"], fields["refusals"]) == (True, ())
    with pytest.raises(ValidationError, match=PAPER_FRESH_REFUSAL):
        PaperVerdict(**fields)
    assert stale_paper_control() == "ValidationError"
    # The real producer's fresh S2 verdict still advances at the same step.
    assert s2().window_start_ns > state.window_end_ns
    assert step(state).stage is Stage.S3_PROBATION


def test_removing_the_paper_freshness_guard_accepts_stale_external_input(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    assert stale_paper_control() == "ValidationError"
    monkeypatch.setattr(gate_module, "_paper_fresh", lambda *_: None)
    assert stale_paper_control() == "ACCEPTED"


def test_probation_from_before_its_stage_and_steps_before_their_evidence_are_refused() -> None:
    state = reached(Stage.S3_PROBATION)

    def go(evidence: StageEvidence, at_ns: int) -> StageRefusal | str:
        return refusal_of(
            lambda: advance(
                state,
                target=Stage.S4_ACTIVE,
                prereg=PREREG,
                policy=POLICY,
                evidence=evidence,
                at_ns=at_ns,
            )
        )

    early = bound(probation(start_ns=S3_AT - 1, end_ns=S3_AT + 5 * DAY_NS), EvidenceBook.LIVE)
    assert go(early, S3_AT + 5 * DAY_NS) is StageRefusal.EVIDENCE_NOT_CHAINED
    healthy = bound(probation(), EvidenceBook.LIVE)
    assert go(healthy, S3_AT + 5 * DAY_NS - 1) is StageRefusal.TIME_ORDER
    assert go(healthy, S3_AT + 5 * DAY_NS) == "ACCEPTED"


@pytest.mark.parametrize(
    ("evidence_hash", "verdict_hash"),
    [(OTHER_PREREG.prereg_hash, None), (None, OTHER_PREREG.prereg_hash)],
    ids=["binding", "verdict"],
)
def test_evidence_for_another_registration_is_refused(
    evidence_hash: str | None, verdict_hash: str | None
) -> None:
    state = reached(Stage.S3_PROBATION)
    verdict = probation(registration=PREREG if verdict_hash is None else OTHER_PREREG)
    assert verdict_hash is None or verdict.prereg_hash == verdict_hash
    evidence = bound(verdict, EvidenceBook.LIVE, prereg_hash=evidence_hash)
    got = refusal_of(
        lambda: advance(
            state,
            target=Stage.S4_ACTIVE,
            prereg=PREREG,
            policy=POLICY,
            evidence=evidence,
            at_ns=STEP_AT[Stage.S3_PROBATION],
        )
    )
    assert got is StageRefusal.PREREG_MISMATCH


def test_a_state_of_another_registration_or_policy_is_refused() -> None:
    state = reached(Stage.S1_SHADOW)
    other = prereg(registered_ns=BASE - 2)
    evidence = healthy_evidence(Stage.S1_SHADOW)
    assert (
        refusal_of(
            lambda: advance(
                state,
                target=Stage.S2_PAPER,
                prereg=other,
                policy=POLICY,
                evidence=evidence,
                at_ns=STEP_AT[Stage.S1_SHADOW],
            )
        )
        is StageRefusal.PREREG_MISMATCH
    )
    foreign_policy = POLICY.model_copy(update={"policy_hash": "ef" * 32})
    assert (
        refusal_of(
            lambda: advance(
                state,
                target=Stage.S2_PAPER,
                prereg=PREREG,
                policy=foreign_policy,
                evidence=evidence,
                at_ns=STEP_AT[Stage.S1_SHADOW],
            )
        )
        is StageRefusal.POLICY_MISMATCH
    )


# --- round 6: the verdict identity (registration and variant) ----------------------------------


def unregistered_variant_control() -> StageRefusal | str:
    """register refuses a variant its registration does not name."""
    return refusal_of(lambda: register(PREREG, policy=POLICY, variant_ref=OTHER_RULE))


def unregistered_state_control() -> StageRefusal | str:
    """External S0 state and replay verdict agreeing on an unregistered variant cannot step
    to S1. Only the state's registration-membership check can refuse that coherent pair."""
    genuine = register(PREREG, policy=POLICY, variant_ref=NEW_RULE)
    state = StageState(**(genuine.model_dump() | {"variant_ref": OTHER_RULE}))
    replay = screen_replay(replay_result(), prereg=PREREG, policy=POLICY)
    verdict = ReplayScreenVerdict(**(replay.model_dump() | {"variant_ref": OTHER_RULE}))
    evidence = bound(verdict, EvidenceBook.HYPOTHETICAL)
    return refusal_of(
        lambda: advance(
            state,
            target=Stage.S1_SHADOW,
            prereg=PREREG,
            policy=POLICY,
            evidence=evidence,
            at_ns=STEP_AT[Stage.S0_PROPOSED],
        )
    )


def foreign_verdict_control(
    current: Stage, verdict: StageVerdict, registration: PreRegistration = PREREG
) -> StageRefusal | str:
    """One step of the healthy NEW_RULE state of ``registration`` on ``verdict``, bound (as the
    caller's claim) to that registration, its pairing key and the stage's own book."""
    state = reached(current, registration)
    source = healthy_evidence(current, registration).source
    return refusal_of(
        lambda: advance(
            state,
            target=tuple(Stage)[tuple(Stage).index(current) + 1],
            prereg=registration,
            policy=POLICY,
            evidence=bound(verdict, source, prereg_hash=registration.prereg_hash),
            at_ns=STEP_AT[current],
        )
    )


def replay_of_another_registration_control() -> StageRefusal | str:
    verdict = screen_replay(
        replay_result(prereg_hash=OTHER_PREREG.prereg_hash), prereg=OTHER_PREREG, policy=POLICY
    )
    return foreign_verdict_control(Stage.S0_PROPOSED, verdict)


def s1_of_another_registration_control() -> StageRefusal | str:
    return foreign_verdict_control(Stage.S1_SHADOW, s1(OTHER_PREREG.prereg_hash))


def s2_of_another_registration_control() -> StageRefusal | str:
    return foreign_verdict_control(Stage.S2_PAPER, s2(OTHER_PREREG.prereg_hash))


def probation_of_another_registration_control() -> StageRefusal | str:
    return foreign_verdict_control(Stage.S3_PROBATION, probation(registration=OTHER_PREREG))


def replay_of_another_variant_control() -> StageRefusal | str:
    verdict = screen_replay(
        replay_result(prereg_hash=TWO_VARIANTS.prereg_hash, variant_ref=OTHER_RULE),
        prereg=TWO_VARIANTS,
        policy=POLICY,
    )
    return foreign_verdict_control(Stage.S0_PROPOSED, verdict, TWO_VARIANTS)


def s1_of_another_variant_control() -> StageRefusal | str:
    """Review r2a [0]: the state tracks NEW_RULE; the passed S1 verdict measured OTHER_RULE."""
    verdict = s1(TWO_VARIANTS.prereg_hash, OTHER_RULE)
    return foreign_verdict_control(Stage.S1_SHADOW, verdict, TWO_VARIANTS)


def s2_of_another_variant_control() -> StageRefusal | str:
    """The state reached S2 on NEW_RULE's S1; the paper trades are OTHER_RULE's (after its own
    passed S1 of the same window)."""
    verdict = s2(TWO_VARIANTS.prereg_hash, OTHER_RULE)
    return foreign_verdict_control(Stage.S2_PAPER, verdict, TWO_VARIANTS)


def probation_of_another_variant_control() -> StageRefusal | str:
    verdict = probation(registration=TWO_VARIANTS, variant_ref=OTHER_RULE)
    return foreign_verdict_control(Stage.S3_PROBATION, verdict, TWO_VARIANTS)


def replay_of_an_unregistered_variant_control() -> StageRefusal | str:
    result = replay_result(variant_ref=OTHER_RULE)
    return refusal_of(lambda: screen_replay(result, prereg=PREREG, policy=POLICY))


def probation_of_an_unregistered_variant_control() -> StageRefusal | str:
    return refusal_of(lambda: probation(variant_ref=OTHER_RULE))


IDENTITY_CONTROLS: Final[dict[str, tuple[Callable[[], StageRefusal | str], StageRefusal]]] = {
    "unregistered-variant": (unregistered_variant_control, StageRefusal.VARIANT_MISMATCH),
    "unregistered-state": (unregistered_state_control, StageRefusal.VARIANT_MISMATCH),
    "replay-unregistered-variant": (
        replay_of_an_unregistered_variant_control,
        StageRefusal.VARIANT_MISMATCH,
    ),
    "probation-unregistered-variant": (
        probation_of_an_unregistered_variant_control,
        StageRefusal.VARIANT_MISMATCH,
    ),
    "replay-other-registration": (
        replay_of_another_registration_control,
        StageRefusal.PREREG_MISMATCH,
    ),
    "s1-other-registration": (s1_of_another_registration_control, StageRefusal.PREREG_MISMATCH),
    "s2-other-registration": (s2_of_another_registration_control, StageRefusal.PREREG_MISMATCH),
    "probation-other-registration": (
        probation_of_another_registration_control,
        StageRefusal.PREREG_MISMATCH,
    ),
    "s1-other-variant": (s1_of_another_variant_control, StageRefusal.VARIANT_MISMATCH),
    "s2-other-variant": (s2_of_another_variant_control, StageRefusal.VARIANT_MISMATCH),
    "replay-other-variant": (replay_of_another_variant_control, StageRefusal.VARIANT_MISMATCH),
    "probation-other-variant": (
        probation_of_another_variant_control,
        StageRefusal.VARIANT_MISMATCH,
    ),
}


@pytest.mark.parametrize("name", sorted(IDENTITY_CONTROLS))
def test_a_verdict_or_state_of_another_registration_or_variant_is_refused(name: str) -> None:
    control, reason = IDENTITY_CONTROLS[name]
    assert control() is reason


def test_the_foreign_verdicts_differ_from_the_healthy_ones_in_identity_only() -> None:
    """Preconditions of the identity controls: each foreign verdict is the real producer's
    passed verdict on the same window, differing from the healthy one only in its identity."""
    healthy_replay = screen_replay(replay_result(), prereg=PREREG, policy=POLICY)
    healthy_s1, healthy_s2, healthy_probation = s1(), s2(), probation()
    identity = {"prereg_hash", "variant_ref"}
    pairs: tuple[tuple[StageVerdict, StageVerdict], ...] = (
        (
            screen_replay(
                replay_result(prereg_hash=OTHER_PREREG.prereg_hash),
                prereg=OTHER_PREREG,
                policy=POLICY,
            ),
            healthy_replay,
        ),
        (
            screen_replay(
                replay_result(prereg_hash=TWO_VARIANTS.prereg_hash, variant_ref=OTHER_RULE),
                prereg=TWO_VARIANTS,
                policy=POLICY,
            ),
            healthy_replay,
        ),
        (s1(OTHER_PREREG.prereg_hash), healthy_s1),
        (s1(TWO_VARIANTS.prereg_hash, OTHER_RULE), healthy_s1),
        (s2(OTHER_PREREG.prereg_hash), healthy_s2),
        (s2(TWO_VARIANTS.prereg_hash, OTHER_RULE), healthy_s2),
        (probation(registration=OTHER_PREREG), healthy_probation),
        (probation(registration=TWO_VARIANTS, variant_ref=OTHER_RULE), healthy_probation),
    )
    for foreign, healthy in pairs:
        assert foreign.passed is True
        changed = {
            key for key, value in foreign.model_dump().items() if healthy.model_dump()[key] != value
        }
        assert changed <= identity
        assert changed
    assert OTHER_PREREG.prereg_hash != PREREG.prereg_hash
    assert TWO_VARIANTS.variants == (NEW_RULE, OTHER_RULE)


def test_a_step_time_is_native_integer_nanoseconds() -> None:
    state = reached(Stage.S3_PROBATION)
    evidence = healthy_evidence(Stage.S3_PROBATION)
    bads: tuple[Any, ...] = (True, D(STEP_AT[Stage.S3_PROBATION]), -1, 1 << 63)
    for bad in bads:
        with pytest.raises(ValueError, match="native integer nanoseconds"):
            advance(
                state,
                target=Stage.S4_ACTIVE,
                prereg=PREREG,
                policy=POLICY,
                evidence=evidence,
                at_ns=bad,
            )


def test_stage_state_carries_its_exact_m_state_and_evidence_count() -> None:
    state = reached(Stage.S3_PROBATION)
    with pytest.raises(ValidationError, match="exact m_state"):
        StageState(**(state.model_dump() | {"m_state": D(1)}))
    with pytest.raises(ValidationError, match="one passed evidence per step"):
        StageState(**(state.model_dump() | {"evidence_digests": state.evidence_digests[:2]}))


# --- S3 probation exit -------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("changes", "refusals"),
    [
        ({}, ()),
        ({"book_trades": 500, "end_ns": S3_AT + 5 * DAY_NS}, ()),
        ({"book_trades": 49}, (ProbationRefusal.TRADES_BELOW_FLOOR,)),
        (
            {"book_trades": 500, "end_ns": S3_AT + 5 * DAY_NS - 1},
            (ProbationRefusal.DAYS_BELOW_FLOOR,),
        ),
        ({"alarms": 1}, (ProbationRefusal.ALARM_RAISED,)),
        ({"alarms": None}, (ProbationRefusal.ALARM_RAISED,)),
    ],
)
def test_probation_lasts_the_max_of_trades_and_days_without_an_alarm(
    changes: dict[str, Any], refusals: tuple[ProbationRefusal, ...]
) -> None:
    got = probation(**changes)
    assert (got.passed, got.refusals, got.m_state) == (not refusals, refusals, D("0.5"))


# --- lesson 81: each guard removed turns its control RED ----------------------------------------


def skip_control() -> StageRefusal | str:
    state = reached(Stage.S0_PROPOSED)
    return refusal_of(
        lambda: advance(
            state,
            target=Stage.S2_PAPER,
            prereg=PREREG,
            policy=POLICY,
            evidence=healthy_evidence(Stage.S0_PROPOSED),
            at_ns=BASE,
        )
    )


def lm19_control() -> StageRefusal | str:
    state = reached(Stage.S1_SHADOW)
    return refusal_of(
        lambda: advance(
            state,
            target=Stage.S2_PAPER,
            prereg=PREREG,
            policy=POLICY,
            evidence=bound(s1(), EvidenceBook.HYPOTHETICAL, key=FOREIGN_PAIRINGS[0]),
            at_ns=STEP_AT[Stage.S1_SHADOW],
        )
    )


def lm18_control() -> StageRefusal | str:
    state = reached(Stage.S3_PROBATION)
    return refusal_of(
        lambda: advance(
            state,
            target=Stage.S4_ACTIVE,
            prereg=PREREG,
            policy=POLICY,
            evidence=bound(probation(), EvidenceBook.PAPER),
            at_ns=STEP_AT[Stage.S3_PROBATION],
        )
    )


def prereg_after_window_control() -> StageRefusal | str:
    return refusal_of(lambda: prereg(registered_ns=BASE, window_open_ns=BASE))


def test_each_control_sees_its_refusal_on_the_healthy_module() -> None:
    assert skip_control() is StageRefusal.STAGE_SKIP
    assert lm19_control() is StageRefusal.PAIRING_KEY_MISMATCH
    assert lm18_control() is StageRefusal.HYPOTHETICAL_OR_PAPER_FOR_LIVE
    assert prereg_after_window_control() == "ValidationError"


EVIDENCE_COUNT_REFUSAL: Final = "every reached stage carries one passed evidence per step"


@pytest.mark.parametrize(
    ("mutants", "control", "healthy"),
    [
        (
            # The skip has two deliberate guards (see the next test): both are removed here.
            (("_check_next", lambda *_: None), ("_one_evidence_per_step", lambda *_: True)),
            skip_control,
            StageRefusal.STAGE_SKIP,
        ),
        ((("_check_pairing", lambda *_: None),), lm19_control, StageRefusal.PAIRING_KEY_MISMATCH),
        (
            (("_check_source", lambda *_: None),),
            lm18_control,
            StageRefusal.HYPOTHETICAL_OR_PAPER_FOR_LIVE,
        ),
        (
            (("_registered_before_window", lambda *_: True),),
            prereg_after_window_control,
            "ValidationError",
        ),
    ],
    ids=["skip-and-evidence-count", "lm19", "lm18", "prereg-after-window"],
)
def test_removing_a_guard_turns_its_control_red(
    monkeypatch: pytest.MonkeyPatch,
    mutants: tuple[tuple[str, Callable[..., object]], ...],
    control: Callable[[], StageRefusal | str],
    healthy: StageRefusal | str,
) -> None:
    assert control() == healthy
    for guard, mutant in mutants:
        monkeypatch.setattr(stage_module, guard, mutant)
    assert control() == "ACCEPTED"


IDENTITY_GUARDS: Final = {
    "unregistered-variant": "_check_variant_registered",
    "unregistered-state": "_check_variant_registered",
    "replay-unregistered-variant": "_check_variant_registered",
    "probation-unregistered-variant": "_check_variant_registered",
    "replay-other-registration": "_check_verdict_registration",
    "s1-other-registration": "_check_verdict_registration",
    "s2-other-registration": "_check_verdict_registration",
    "probation-other-registration": "_check_verdict_registration",
    "s1-other-variant": "_check_variant",
    "s2-other-variant": "_check_variant",
    "replay-other-variant": "_check_variant",
    "probation-other-variant": "_check_variant",
}
"""The one named guard each identity control reaches first; deleting it accepts the control."""


def test_every_identity_control_names_its_guard() -> None:
    assert sorted(IDENTITY_GUARDS) == sorted(IDENTITY_CONTROLS)
    assert all(callable(getattr(stage_module, name)) for name in IDENTITY_GUARDS.values())


@pytest.mark.parametrize("name", sorted(IDENTITY_CONTROLS))
def test_removing_an_identity_guard_accepts_its_control(
    monkeypatch: pytest.MonkeyPatch, name: str
) -> None:
    """Lesson 81: each identity binding is the only refusal its control reaches."""
    control, reason = IDENTITY_CONTROLS[name]
    assert control() is reason
    monkeypatch.setattr(stage_module, IDENTITY_GUARDS[name], lambda *_: None)
    assert control() == "ACCEPTED"


def test_the_old_s1_s2_only_variant_guard_misses_replay_and_probation(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    original = stage_module._check_variant

    def s1_s2_only(state: StageState, verdict: StageVerdict) -> None:
        if isinstance(verdict, StudyVerdict | PaperVerdict):
            original(state, verdict)

    monkeypatch.setattr(stage_module, "_check_variant", s1_s2_only)
    for name in ("replay-other-variant", "probation-other-variant"):
        control, _ = IDENTITY_CONTROLS[name]
        assert control() == "ACCEPTED"
    for name in ("s1-other-variant", "s2-other-variant"):
        control, reason = IDENTITY_CONTROLS[name]
        assert control() is reason


def test_the_evidence_count_invariant_is_the_deliberate_second_skip_guard(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Without the evidence-count invariant, _check_next alone still refuses the skip.
    with monkeypatch.context() as patch:
        patch.setattr(stage_module, "_one_evidence_per_step", lambda *_: True)
        assert skip_control() is StageRefusal.STAGE_SKIP
    # Without _check_next, the skipped state is refused by StageState's invariant instead.
    monkeypatch.setattr(stage_module, "_check_next", lambda *_: None)
    state = reached(Stage.S0_PROPOSED)
    with pytest.raises(ValidationError, match=EVIDENCE_COUNT_REFUSAL):
        advance(
            state,
            target=Stage.S2_PAPER,
            prereg=PREREG,
            policy=POLICY,
            evidence=healthy_evidence(Stage.S0_PROPOSED),
            at_ns=BASE,
        )


@pytest.mark.parametrize("field", ["book_trades", "alarms"])
def test_probation_counts_are_native_non_negative_int64(field: str) -> None:
    assert INT64_MAX == 9223372036854775807
    values: dict[str, Any] = {
        "prereg_hash": PREREG.prereg_hash,
        "variant_ref": NEW_RULE,
        "start_ns": S3_AT,
        "end_ns": S3_AT + 5 * DAY_NS,
        "book_trades": 50,
        "alarms": 0,
    }
    for good in (0, INT64_MAX):
        assert getattr(ProbationRecord(**(values | {field: good})), field) == good
    bads: tuple[Any, ...] = (-1, INT64_MAX + 1, True, D(1))
    for bad in bads:
        with pytest.raises(ValidationError):
            ProbationRecord(**(values | {field: bad}))
    passed = probation()
    with pytest.raises(ValidationError):
        ProbationVerdict(**(passed.model_dump() | {field: -1}))
