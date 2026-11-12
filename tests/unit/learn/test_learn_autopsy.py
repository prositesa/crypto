"""LE11 AI autopsy policy (learn_autopsy): selection, two-pass order, SKIPPED_BUDGET, code override.

Every expected value is written here by hand or computed by an independent oracle (the sample
bucket is recomputed with hashlib from the documented domain string). Each control is a function
that runs its subject on concrete inputs and returns what it measured; every control is shown
GREEN on the real subject and RED on at least one named mutant (lesson 81).
"""

import hashlib
import itertools
from collections.abc import Callable
from decimal import Decimal
from fractions import Fraction

import pytest
from pydantic import BaseModel, ValidationError

from trader_domain.brain_catalog import ProviderId
from trader_domain.contract_family import ContractFamily, ContractVenue
from trader_domain.exchange_models import PositionDirection
from trader_domain.lab_vocab import LabModel
from trader_domain.learn_adapt import Proposer
from trader_domain.learn_autopsy import (
    AUTOPSY_QUOTA_PRIORITY,
    REVIEWER_ROLE,
    WIN_SAMPLE_DOMAIN,
    AiVerdict,
    AutopsyJob,
    AutopsyOrderError,
    AutopsyReview,
    AutopsySelection,
    AutopsySkipped,
    AutopsyStage,
    BudgetDecision,
    CodeVerdict,
    MergedClaims,
    Pass1Input,
    Pass1Record,
    Pass2Request,
    SelectionReason,
    admit_pass2,
    in_win_sample,
    merge_claims,
    merge_review,
    record_pass1,
    require_no_statistic,
    require_no_verdict,
    require_outcome_blind,
    select_for_autopsy,
    start_autopsy,
    structural_findings,
    win_sample_bucket,
)
from trader_domain.learn_records import (
    C1_CODES,
    C1Report,
    CauseCheck,
    CauseCode,
    FrozenContext,
    FrozenPlan,
    LossClass,
    MultiplierRecord,
    TradeIdentity,
    TradeOutcome,
    TrainingOrigin,
)
from trader_domain.manage_vocab import Truth
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_sizing import KellyPhase
from trader_domain.venues import InstrumentKey, VenueId

D = Decimal
R = SelectionReason
HASH = "a" * 64
BODY = "0" * 26
ORACLE_DOMAIN = b"trader.learn.autopsy.win_sample.v1\n"


def identity(trade_id: str = "trade-1", cluster_id: str = "cluster") -> TradeIdentity:
    return TradeIdentity(
        trade_id=trade_id,
        book=RiskBook.PAPER,
        venue=VenueId.BINANCE,
        key=InstrumentKey(ContractVenue.USD_M, "BTCUSDT"),
        family=ContractFamily.CRYPTO_PERPETUAL,
        side=PositionDirection.LONG,
        origin=TrainingOrigin.RULE,
        lineage_id="lineage",
        strategy_version_id="strategy",
        rule_version="rv_" + BODY,
        plan_id="plan",
        plan_family_id=None,
        decision_id="decision",
        trade_intent_id="intent",
        limit_set_hash=HASH,
        adapt_set_id="ads_" + BODY,
        brain_weight_snapshot_hash=HASH,
        fill_model_version="fill-v1",
        cost_model_version="cost-v1",
        cluster_id=cluster_id,
    )


def plan() -> FrozenPlan:
    return FrozenPlan(
        trigger_spec_hash=HASH,
        planned_entry=D(100),
        planned_stop=D(90),
        planned_tps=(D(110),),
        invalidation_spec_hash=HASH,
        valid_until_ns=100,
        planned_r=D(1),
        requested_risk_fraction=D("0.01"),
        approved_risk_fraction=D("0.01"),
        multiplier_chain=(
            MultiplierRecord(name="m_learn", value=D(1), source_ref="adapt-snapshot"),
        ),
        kelly_phase=KellyPhase.BOOTSTRAP,
        kelly_state_ref="kelly-state",
    )


def reviewer() -> Proposer:
    return Proposer(
        kind="AI",
        provider=ProviderId.CLAUDE_CLI,
        model="observed-model",
        cli_version="1",
        episode_ref="episode-1",
        actor_ref="trade-reviewer",
    )


def report(**incidents: Truth) -> C1Report:
    return C1Report(
        checks=tuple(
            CauseCheck(cause=cause, incident=incidents.get(cause.value, Truth.FALSE))
            for cause in C1_CODES
        )
    )


def budget(used: int, *, cap: int = 20, at: int = 10, trade_id: str = "trade-1") -> BudgetDecision:
    return BudgetDecision(
        trade_id=trade_id,
        provider=ProviderId.CLAUDE_CLI,
        priority="LOWEST",
        used_today=used,
        max_per_day=cap,
        decided_ns=at,
    )


def bad_selection() -> AutopsySelection:
    return select_for_autopsy(
        identity(), realised_r=D(-2), loss_class=LossClass.BAD_LOSS, win_sample_rate=D("0.20")
    )


def blind_input() -> Pass1Input:
    return Pass1Input(
        identity=identity(),
        plan=plan(),
        pack_hash=HASH,
        evidence_refs=("pack-1", "answer-final"),
        decision_ns=5,
    )


def pass1_record(stored_ns: int = 20) -> Pass1Record:
    return Pass1Record(
        trade_id="trade-1",
        input_digest=blind_input().digest(),
        reviewer=reviewer(),
        answer_ref="pass1-answer",
        answer_hash="b" * 64,
        stored_ns=stored_ns,
    )


CODE = CodeVerdict(
    c1=report(SLIPPAGE=Truth.TRUE, RISK_ERROR=Truth.TRUE, NEWS=Truth.UNKNOWN),
    loss_class=LossClass.BAD_LOSS,
)


def pass2_request(pass1_hash: str, requested_ns: int) -> Pass2Request:
    return Pass2Request(
        trade_id="trade-1",
        pass1_hash=pass1_hash,
        requested_ns=requested_ns,
        realised_r=D(-2),
        code=CODE,
    )


def stored_job() -> AutopsyJob:
    job = start_autopsy(bad_selection(), budget(3))
    assert isinstance(job, AutopsyJob)
    return record_pass1(job, blind_input(), pass1_record())


# --- (1) selection goldens, sample determinism and rate -----------------------------------------

SelectFn = Callable[[TradeIdentity, Decimal | None, LossClass | None, Decimal], SelectionReason]


def real_select(
    who: TradeIdentity, realised: Decimal | None, loss: LossClass | None, rate: Decimal
) -> SelectionReason:
    return select_for_autopsy(
        who, realised_r=realised, loss_class=loss, win_sample_rate=rate
    ).reason


SELECTION_CASES: tuple[tuple[Decimal | None, LossClass | None, Decimal], ...] = (
    (D(-2), LossClass.BAD_LOSS, D(0)),
    (None, LossClass.BAD_LOSS, D(0)),
    (D(-1), LossClass.GOOD_LOSS, D(1)),
    (D(1), None, D(0)),
    (D(5), None, D(0)),
    (D("0.999"), None, D(1)),
    (D("0.5"), None, D(0)),
    (D(0), None, D(1)),
    (D(-1), None, D(1)),
    (None, None, D(1)),
)
SELECTION_GOLDEN = (
    R.BAD_LOSS,
    R.BAD_LOSS,
    R.GOOD_LOSS,
    R.WIN_AT_LEAST_1R,
    R.WIN_AT_LEAST_1R,
    R.SAMPLED_WIN,
    R.UNSAMPLED_WIN,
    R.FLAT,
    R.UNCLASSIFIED_LOSS,
    R.UNKNOWN_RESULT,
)


def selection_control(select: SelectFn) -> tuple[SelectionReason, ...]:
    return tuple(select(identity(), r, loss, rate) for r, loss, rate in SELECTION_CASES)


def mutant_strict_one_r(
    who: TradeIdentity, realised: Decimal | None, loss: LossClass | None, rate: Decimal
) -> SelectionReason:
    """Mutant: only wins strictly above 1R are always reviewed."""
    if realised == 1 and loss is None:
        return R.SAMPLED_WIN if in_win_sample(who, Fraction(rate)) else R.UNSAMPLED_WIN
    return real_select(who, realised, loss, rate)


def mutant_sampled_bad_loss(
    who: TradeIdentity, realised: Decimal | None, loss: LossClass | None, rate: Decimal
) -> SelectionReason:
    """Mutant: a BAD_LOSS is only reviewed when it falls in the win sample."""
    if loss is LossClass.BAD_LOSS and not in_win_sample(who, Fraction(rate)):
        return R.UNSAMPLED_WIN
    return real_select(who, realised, loss, rate)


def test_selection_goldens_and_mutants() -> None:
    assert selection_control(real_select) == SELECTION_GOLDEN
    assert selection_control(mutant_strict_one_r) != SELECTION_GOLDEN
    assert selection_control(mutant_sampled_bad_loss) != SELECTION_GOLDEN
    selected = {R.BAD_LOSS, R.WIN_AT_LEAST_1R, R.SAMPLED_WIN}
    chosen = tuple(
        select_for_autopsy(identity(), realised_r=r, loss_class=loss, win_sample_rate=rate).selected
        for r, loss, rate in SELECTION_CASES
    )
    assert chosen == tuple(reason in selected for reason in SELECTION_GOLDEN)


def test_a_loss_class_on_a_positive_result_is_refused() -> None:
    with pytest.raises(ValueError, match="a loss class names a loss"):
        select_for_autopsy(
            identity(), realised_r=D(1), loss_class=LossClass.BAD_LOSS, win_sample_rate=D(1)
        )


def test_a_supplied_reason_is_recomputed_never_trusted() -> None:
    chosen = select_for_autopsy(
        identity(), realised_r=D("0.5"), loss_class=None, win_sample_rate=D(0)
    )
    assert chosen.reason is R.UNSAMPLED_WIN
    forged = chosen.model_copy(update={"reason": R.SAMPLED_WIN})
    with pytest.raises(ValidationError, match="never a supplied one"):
        AutopsySelection.model_validate(forged)


def oracle_bucket(who: TradeIdentity) -> Fraction:
    digest = hashlib.sha256(ORACLE_DOMAIN + who.canonical_bytes()).digest()
    return Fraction(int.from_bytes(digest, "big"), 2**256)


POPULATION = tuple(identity(f"trade-{index}") for index in range(2000))
SampleFn = Callable[[TradeIdentity, Fraction], bool]


def sample_control(sample: SampleFn) -> tuple[int, int, bool, bool, int, int]:
    """(selected at 20%, oracle-agreeing count, repeat equal, rate 0 empty, rate 1 count, n)."""
    rate = Fraction(1, 5)
    first = tuple(sample(who, rate) for who in POPULATION)
    second = tuple(sample(who, rate) for who in POPULATION)
    oracle = tuple(oracle_bucket(who) < rate for who in POPULATION)
    agree = sum(1 for got, want in zip(first, oracle, strict=True) if got == want)
    empty = not any(sample(who, Fraction(0)) for who in POPULATION[:200])
    full = sum(1 for who in POPULATION[:200] if sample(who, Fraction(1)))
    return sum(first), agree, first == second, empty, full, len(POPULATION)


def sample_ok(measured: tuple[int, int, bool, bool, int, int]) -> bool:
    count, agree, repeat, empty, full, n = measured
    # 2000 Bernoulli(0.2) draws: sd ~ 17.9; the band is about +/-3.4 sd around 400.
    return 340 <= count <= 460 and agree == n and repeat and empty and full == 200


def mutant_inverted(who: TradeIdentity, rate: Fraction) -> bool:
    """Mutant: the sample keeps the complement (about 80%)."""
    return win_sample_bucket(who) >= rate


_COUNTER = itertools.count()


def mutant_unseeded(_who: TradeIdentity, rate: Fraction) -> bool:
    """Mutant: a call-order draw instead of the identity's hash bucket."""
    return Fraction(next(_COUNTER) * 7919 % 1000, 1000) < rate


def test_sample_determinism_and_rate_with_mutants() -> None:
    assert WIN_SAMPLE_DOMAIN == ORACLE_DOMAIN
    assert sample_ok(sample_control(in_win_sample))
    assert not sample_ok(sample_control(mutant_inverted))
    assert not sample_ok(sample_control(mutant_unseeded))


def test_the_bucket_binds_the_whole_identity() -> None:
    assert win_sample_bucket(identity()) == oracle_bucket(identity())
    assert win_sample_bucket(identity(cluster_id="other")) != win_sample_bucket(identity())
    with pytest.raises(ValueError, match="share in"):
        in_win_sample(identity(), Fraction(6, 5))


# --- (2) two-pass order ---------------------------------------------------------------------------

AdmitFn = Callable[[AutopsyJob, Pass2Request], AutopsyJob]


def outcome(action: Callable[[], object]) -> str:
    try:
        result = action()
    except AutopsyOrderError as error:
        return f"REFUSED: {error}"
    return f"ADMITTED: {result.stage.value}" if isinstance(result, AutopsyJob) else "OTHER"


def order_control(admit: AdmitFn) -> tuple[str, ...]:
    budgeted = start_autopsy(bad_selection(), budget(3))
    assert isinstance(budgeted, AutopsyJob)
    stored = stored_job()
    assert stored.pass1 is not None
    good_hash = stored.pass1.digest()
    return (
        outcome(lambda: admit(budgeted, pass2_request(good_hash, 30))),
        outcome(lambda: admit(stored, pass2_request("c" * 64, 30))),
        outcome(lambda: admit(stored, pass2_request(good_hash, 20))),
        outcome(lambda: admit(stored, pass2_request(good_hash, 19))),
        outcome(lambda: admit(stored, pass2_request(good_hash, 21))),
    )


ORDER_GOLDEN = (
    "REFUSED: pass 2 is admitted only after a stored pass 1",
    "REFUSED: pass 2 holds the stored pass 1 hash",
    "REFUSED: pass 2 is strictly later than the stored pass 1",
    "REFUSED: pass 2 is strictly later than the stored pass 1",
    "ADMITTED: PASS2_ADMITTED",
)


def mutant_admit_unordered(job: AutopsyJob, request: Pass2Request) -> AutopsyJob:
    """Mutant: pass 2 is accepted whatever was stored before it."""
    return AutopsyJob.model_construct(
        selection=job.selection,
        budget=job.budget,
        stage=AutopsyStage.PASS2_ADMITTED,
        pass1=job.pass1,
        pass2=request,
    )


def mutant_admit_same_time(job: AutopsyJob, request: Pass2Request) -> AutopsyJob:
    """Mutant: pass 2 at the pass 1 storage time is accepted (not strictly later)."""
    if job.pass1 is not None and request.requested_ns == job.pass1.stored_ns:
        return mutant_admit_unordered(job, request)
    return admit_pass2(job, request)


def test_pass_order_golden_and_mutants() -> None:
    assert order_control(admit_pass2) == ORDER_GOLDEN
    assert order_control(mutant_admit_unordered) != ORDER_GOLDEN
    assert order_control(mutant_admit_same_time) != ORDER_GOLDEN


def test_a_job_built_out_of_order_is_refused_on_revalidation() -> None:
    budgeted = start_autopsy(bad_selection(), budget(3))
    assert isinstance(budgeted, AutopsyJob)
    early = mutant_admit_unordered(budgeted, pass2_request(HASH, 30))
    with pytest.raises(ValidationError, match="the stage names exactly the passes already stored"):
        AutopsyJob.model_validate(early)
    stored = stored_job()
    assert stored.pass1 is not None
    late = mutant_admit_unordered(stored, pass2_request(stored.pass1.digest(), 20))
    with pytest.raises(ValidationError, match="strictly later"):
        AutopsyJob.model_validate(late)


def test_pass1_is_stored_once_and_binds_its_blind_input() -> None:
    with pytest.raises(AutopsyOrderError, match="stored once, first"):
        record_pass1(stored_job(), blind_input(), pass1_record())
    job = start_autopsy(bad_selection(), budget(3))
    assert isinstance(job, AutopsyJob)
    foreign = pass1_record().model_copy(update={"input_digest": "d" * 64})
    with pytest.raises(ValueError, match="binds its outcome-blind input"):
        record_pass1(job, blind_input(), foreign)
    with pytest.raises(ValidationError, match="after its budget was granted"):
        record_pass1(job, blind_input(), pass1_record(stored_ns=9))


# --- pass 1 is outcome-blind by type --------------------------------------------------------------


class PlantedOutcome(LabModel):
    trade_id: str
    outcome: TradeOutcome


class PlantedNetR(LabModel):
    trade_id: str
    net_r: Decimal


class PlantedNested(LabModel):
    trade_id: str
    context: FrozenContext


class PlantedLossEnum(LabModel):
    trade_id: str
    label: LossClass | None


PLANTED: tuple[type[BaseModel], ...] = (
    Pass1Input,
    PlantedOutcome,
    PlantedNetR,
    PlantedNested,
    PlantedLossEnum,
)


def blind_control(check: Callable[[type[BaseModel]], None]) -> tuple[bool, ...]:
    """True where the check refuses the planted type."""
    refused: list[bool] = []
    for model in PLANTED:
        try:
            check(model)
        except TypeError:
            refused.append(True)
        else:
            refused.append(False)
    return tuple(refused)


BLIND_GOLDEN = (False, True, True, True, True)


def mutant_top_level_names(model: type[BaseModel]) -> None:
    """Mutant: only top-level field names are checked; no type or nested walk."""
    if any("outcome" in name or name == "net_r" for name in model.model_fields):
        raise TypeError(model.__name__)


def test_pass1_input_is_outcome_blind_by_type_with_mutant() -> None:
    assert blind_control(require_outcome_blind) == BLIND_GOLDEN
    assert blind_control(mutant_top_level_names) != BLIND_GOLDEN
    assert set(Pass1Input.model_fields) == {
        "identity",
        "plan",
        "pack_hash",
        "evidence_refs",
        "decision_ns",
    }
    with pytest.raises(ValidationError, match="Extra inputs are not permitted"):
        Pass1Input.model_validate({**blind_input().model_dump(), "net_r": D(1)})


# --- (3) budget: lowest priority, SKIPPED_BUDGET never fabricated ---------------------------------

StartFn = Callable[[AutopsySelection, BudgetDecision], object]


def budget_control(start: StartFn) -> tuple[str, ...]:
    measured: list[str] = []
    for used in (0, 19, 20, 25):
        result = start(bad_selection(), budget(used))
        if isinstance(result, AutopsySkipped):
            measured.append(
                f"{result.kind}:{result.selection_reason.value}:{sorted(type(result).model_fields)}"
            )
        elif isinstance(result, AutopsyJob):
            measured.append(f"JOB:{result.stage.value}")
        else:
            measured.append(f"OTHER:{type(result).__name__}")
    return tuple(measured)


SKIP = "SKIPPED_BUDGET:BAD_LOSS:['budget', 'kind', 'selection_reason', 'trade_id']"
BUDGET_GOLDEN = ("JOB:BUDGETED", "JOB:BUDGETED", SKIP, SKIP)


def mutant_fabricated_review(selection: AutopsySelection, decision: BudgetDecision) -> object:
    """Mutant: a denied budget yields an invented review instead of SKIPPED_BUDGET."""
    if not decision.granted:
        invented = AiVerdict(
            primary_cause=CauseCode.NORMAL_LOSS,
            contributing_causes=(),
            loss_class=LossClass.GOOD_LOSS,
            text="Looks like a normal loss.",
        )
        return AutopsyReview.model_construct(
            trade_id=selection.identity.trade_id,
            pass1_hash=HASH,
            pass2_hash=HASH,
            reviewer=reviewer(),
            code=CODE,
            ai=invented,
            merged=merge_claims(CODE, invented),
        )
    return start_autopsy(selection, decision)


def mutant_ignores_cap(selection: AutopsySelection, decision: BudgetDecision) -> object:
    """Mutant: the daily cap is not enforced."""
    return start_autopsy(selection, decision.model_copy(update={"used_today": 0}))


def test_budget_skip_golden_and_mutants() -> None:
    assert budget_control(start_autopsy) == BUDGET_GOLDEN
    assert budget_control(mutant_fabricated_review) != BUDGET_GOLDEN
    assert budget_control(mutant_ignores_cap) != BUDGET_GOLDEN
    assert AUTOPSY_QUOTA_PRIORITY == "LOWEST"
    assert REVIEWER_ROLE == "TRADE_REVIEWER"


class PlantedSkipWithVerdict(LabModel):
    kind: str
    trade_id: str
    verdict: LossClass


class PlantedSkipWithCause(LabModel):
    kind: str
    trade_id: str
    note: CauseCode


def test_skip_rows_carry_no_verdict_and_only_a_denied_budget() -> None:
    require_no_verdict(AutopsySkipped)
    for planted in (PlantedSkipWithVerdict, PlantedSkipWithCause):
        with pytest.raises(TypeError, match="forbidden fields"):
            require_no_verdict(planted)
    with pytest.raises(ValidationError, match="denied budget"):
        AutopsySkipped(trade_id="trade-1", selection_reason=R.BAD_LOSS, budget=budget(3))
    with pytest.raises(ValidationError, match="Extra inputs are not permitted"):
        AutopsySkipped.model_validate(
            {
                "trade_id": "trade-1",
                "selection_reason": R.BAD_LOSS,
                "budget": budget(20),
                "loss_class": LossClass.GOOD_LOSS,
            }
        )
    with pytest.raises(ValidationError, match="Input should be 'LOWEST'"):
        BudgetDecision.model_validate({**budget(0).model_dump(), "priority": "HIGH"})
    unselected = select_for_autopsy(
        identity(), realised_r=D("0.5"), loss_class=None, win_sample_rate=D(0)
    )
    with pytest.raises(ValueError, match="never reviewed or skipped"):
        start_autopsy(unselected, budget(20))


# --- (4) merging: the code verdict overrides the AI -----------------------------------------------

AI = AiVerdict(
    primary_cause=CauseCode.LATE_ENTRY,
    contributing_causes=(CauseCode.SLIPPAGE, CauseCode.NEWS, CauseCode.TREND_REVERSAL),
    loss_class=LossClass.GOOD_LOSS,
    text="Entry chased the move; fills were poor.",
)
MERGE_GOLDEN = MergedClaims(
    loss_class=LossClass.BAD_LOSS,
    code_causes=(CauseCode.SLIPPAGE, CauseCode.RISK_ERROR),
    confirmed_ai_causes=(CauseCode.SLIPPAGE,),
    overridden_ai_causes=(CauseCode.LATE_ENTRY,),
    advisory_ai_causes=(CauseCode.NEWS, CauseCode.TREND_REVERSAL),
    ai_loss_class_overridden=True,
)
MergeFn = Callable[[CodeVerdict, AiVerdict], MergedClaims]


def merge_control(merge: MergeFn) -> tuple[MergedClaims, MergedClaims]:
    agreeing = AiVerdict(
        primary_cause=CauseCode.SLIPPAGE,
        contributing_causes=(),
        loss_class=LossClass.BAD_LOSS,
        text="Slippage.",
    )
    return merge(CODE, AI), merge(CODE, agreeing)


AGREE_GOLDEN = MergedClaims(
    loss_class=LossClass.BAD_LOSS,
    code_causes=(CauseCode.SLIPPAGE, CauseCode.RISK_ERROR),
    confirmed_ai_causes=(CauseCode.SLIPPAGE,),
    overridden_ai_causes=(),
    advisory_ai_causes=(),
    ai_loss_class_overridden=False,
)


def mutant_ai_overrides(code: CodeVerdict, ai: AiVerdict) -> MergedClaims:
    """Mutant: the AI's loss class and causes replace the code verdict."""
    del code
    claimed = (ai.primary_cause, *ai.contributing_causes)
    return MergedClaims.model_construct(
        loss_class=ai.loss_class,
        code_causes=claimed,
        confirmed_ai_causes=claimed,
        overridden_ai_causes=(),
        advisory_ai_causes=(),
        ai_loss_class_overridden=False,
    )


def mutant_keeps_refuted_cause(code: CodeVerdict, ai: AiVerdict) -> MergedClaims:
    """Mutant: an AI cause the code measured clean is kept as advisory instead of overridden."""
    real = merge_claims(code, ai)
    return real.model_copy(
        update={
            "overridden_ai_causes": (),
            "advisory_ai_causes": (*real.overridden_ai_causes, *real.advisory_ai_causes),
        }
    )


def test_code_override_golden_and_mutants() -> None:
    assert merge_control(merge_claims) == (MERGE_GOLDEN, AGREE_GOLDEN)
    assert merge_control(mutant_ai_overrides) != (MERGE_GOLDEN, AGREE_GOLDEN)
    assert merge_control(mutant_keeps_refuted_cause) != (MERGE_GOLDEN, AGREE_GOLDEN)


def test_full_flow_and_a_review_overridden_by_ai_is_refused() -> None:
    stored = stored_job()
    assert stored.pass1 is not None
    admitted = admit_pass2(stored, pass2_request(stored.pass1.digest(), 21))
    with pytest.raises(AutopsyOrderError, match="only after pass 2 was admitted"):
        merge_review(stored, AI, reviewer())
    review = merge_review(admitted, AI, reviewer())
    assert review.merged == MERGE_GOLDEN
    assert review.role == "TRADE_REVIEWER"
    assert review.pass1_hash == stored.pass1.digest()
    assert admitted.pass2 is not None
    assert review.pass2_hash == admitted.pass2.digest()
    forged = AutopsyReview.model_construct(
        **{**dict(review), "merged": mutant_ai_overrides(CODE, AI)}
    )
    with pytest.raises(ValidationError, match="the code verdict overrides the AI"):
        AutopsyReview.model_validate(forged)
    with pytest.raises(ValidationError, match="TRADE_REVIEWER brain"):
        AutopsyReview.model_validate(
            {
                **dict(review),
                "reviewer": Proposer(
                    kind="CODE",
                    provider=None,
                    model=None,
                    cli_version=None,
                    episode_ref=None,
                    actor_ref="learner",
                ),
            }
        )


# --- the AI text carries no statistic or gate field -----------------------------------------------


class PlantedConfidence(LabModel):
    text: str
    confidence_pct: Decimal


class PlantedGate(LabModel):
    text: str
    gate_pass: bool


class PlantedNeutralNumber(LabModel):
    text: str
    extra: int


STAT_PLANTED: tuple[type[BaseModel], ...] = (
    AiVerdict,
    PlantedConfidence,
    PlantedGate,
    PlantedNeutralNumber,
)


def statistic_control(check: Callable[[type[BaseModel]], None]) -> tuple[bool, ...]:
    refused: list[bool] = []
    for model in STAT_PLANTED:
        try:
            check(model)
        except TypeError:
            refused.append(True)
        else:
            refused.append(False)
    return tuple(refused)


def mutant_names_only(model: type[BaseModel]) -> None:
    """Mutant: the statistic check reads names only, so a neutral number slips through."""
    found = structural_findings(
        model, types=frozenset(), fragments=("confidence", "gate", "stat", "p_value")
    )
    if found:
        raise TypeError(model.__name__)


def test_ai_verdict_has_no_statistic_or_gate_field_with_mutant() -> None:
    golden = (False, True, True, True)
    assert statistic_control(require_no_statistic) == golden
    assert statistic_control(mutant_names_only) != golden
    with pytest.raises(ValidationError, match="Extra inputs are not permitted"):
        AiVerdict.model_validate({**AI.model_dump(), "p_value": D("0.01")})
    with pytest.raises(ValidationError, match="printable ASCII"):
        AiVerdict.model_validate({**AI.model_dump(), "text": "café"})
    with pytest.raises(ValidationError, match="each AI cause occurs once"):
        AiVerdict.model_validate(
            {**AI.model_dump(), "contributing_causes": (CauseCode.LATE_ENTRY,)}
        )


def test_the_real_record_types_pass_their_structural_checks() -> None:
    require_outcome_blind(Pass1Input)
    require_no_statistic(AiVerdict)
    require_no_verdict(AutopsySkipped)
    assert structural_findings(Pass1Input, types=frozenset({TradeOutcome}), fragments=()) == []
    assert structural_findings(PlantedOutcome, types=frozenset({TradeOutcome}), fragments=()) == [
        "PlantedOutcome.outcome: TradeOutcome"
    ]
