"""LE11 AI autopsy policy (learn_autopsy): selection, two-pass order, SKIPPED_BUDGET, code override,
the review bound to its job, and the brains that voiced the decision.

Every expected value is written here by hand or computed by an independent oracle (the sample
bucket is recomputed with hashlib from the documented domain string). Each control is a function
that runs its subject on concrete inputs and returns what it measured; every control is shown
GREEN on the real subject and RED on at least one named mutant (lesson 81). The guard table runs
every ``_guard_*`` function of the module on a fully valid object or call with one field changed,
and a mutant that deletes exactly that guard turns exactly that row from REFUSED to ACCEPTED.

Every brain: the budget, pass-order, review and voicer flows run for each brain_catalog.ProviderId
member (Claude, Codex, Gemini through agy and through its API, the local model both as Qwen and as
Llama, Grok, Copilot, Kimi, Vibe and the two API ids). No helper falls back to a default provider.

The reviewed trade's TrainingExample is tests/unit/learn/test_records.py's training_example() with
this trade's identity and brains, revalidated by the original TrainingExample validator; another
trade's example (an identity that differs only in trade_id or cluster_id) is refused.
"""

import ast
import hashlib
import itertools
from collections.abc import Callable
from dataclasses import dataclass
from decimal import Decimal
from enum import IntEnum
from fractions import Fraction
from functools import partial
from pathlib import Path
from types import UnionType
from typing import Literal, Union, get_args, get_origin

import pytest
from pydantic import BaseModel, ValidationError

from tests.unit.learn.test_records import training_example
from trader_domain import learn_autopsy
from trader_domain.brain_catalog import LOCAL_ROLES, ProviderId, Role
from trader_domain.brain_outputs import ObjectionLevel, Stance
from trader_domain.contract_family import ContractFamily, ContractVenue
from trader_domain.exchange_models import PositionDirection
from trader_domain.lab_vocab import LabModel
from trader_domain.learn_adapt import Proposer
from trader_domain.learn_autopsy import (
    AUTOPSY_QUOTA_PRIORITY,
    NUMERIC_TYPES,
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
    Voicer,
    admit_pass2,
    in_win_sample,
    merge_claims,
    merge_review,
    record_pass1,
    require_no_statistic,
    require_no_verdict,
    require_outcome_blind,
    revalidate_review,
    select_for_autopsy,
    start_autopsy,
    structural_findings,
    voicers_of,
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
    RoleBrainRecord,
    TradeIdentity,
    TradeOutcome,
    TrainingExample,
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


# --- every brain: one provider and one model of it ------------------------------------------------


@dataclass(frozen=True)
class Brain:
    """One provider and one model of it: what a quota (per provider) and a voicer name."""

    provider: ProviderId
    model: str


LOCAL_QWEN = "qwen3.5:2b-q4_K_M"
"""The local Qwen, spelled as brain_ids documents a local ModelId."""
LOCAL_LLAMA = "llama-local-model"
"""Meta's Llama beside Qwen (P8-CODEX-COPILOT-LLAMA-20261112); its file is not chosen yet, so the
ModelId is a printable-ASCII label, not a claim about a downloaded model."""
EVERY_PROVIDER: tuple[ProviderId, ...] = tuple(ProviderId)
EVERY_PROVIDER_NAME = frozenset(
    {
        "CLAUDE_CLI",
        "CODEX_CLI",
        "AGY_CLI",
        "GEMINI_API",
        "OLLAMA",
        "GROK_CLI",
        "COPILOT_CLI",
        "KIMI_CLI",
        "VIBE_CLI",
        "ANTHROPIC_API",
        "OPENAI_API",
    }
)


def observed_model(provider: ProviderId) -> str:
    return f"{provider.value}-observed-model"


BRAINS: tuple[Brain, ...] = (
    *(Brain(p, observed_model(p)) for p in EVERY_PROVIDER if p is not ProviderId.OLLAMA),
    Brain(ProviderId.OLLAMA, LOCAL_QWEN),
    Brain(ProviderId.OLLAMA, LOCAL_LLAMA),
)


def brain_id(brain: Brain) -> str:
    return f"{brain.provider.value}:{brain.model}"


def other_brain(brain: Brain) -> Brain:
    """A brain of the next provider in ProviderId order: never the same provider or budget."""
    index = EVERY_PROVIDER.index(brain.provider)
    provider = EVERY_PROVIDER[(index + 1) % len(EVERY_PROVIDER)]
    return Brain(provider, observed_model(provider))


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


def reviewer(brain: Brain) -> Proposer:
    return Proposer(
        kind="AI",
        provider=brain.provider,
        model=brain.model,
        cli_version="1",
        episode_ref="episode-1",
        actor_ref="trade-reviewer",
    )


def code_reviewer() -> Proposer:
    return Proposer(
        kind="CODE",
        provider=None,
        model=None,
        cli_version=None,
        episode_ref=None,
        actor_ref="learner",
    )


def report(**incidents: Truth) -> C1Report:
    return C1Report(
        checks=tuple(
            CauseCheck(cause=cause, incident=incidents.get(cause.value, Truth.FALSE))
            for cause in C1_CODES
        )
    )


def budget(
    used: int, brain: Brain, *, cap: int = 20, at: int = 10, trade_id: str = "trade-1"
) -> BudgetDecision:
    return BudgetDecision(
        trade_id=trade_id,
        provider=brain.provider,
        priority="LOWEST",
        used_today=used,
        max_per_day=cap,
        decided_ns=at,
    )


def bad_selection() -> AutopsySelection:
    return select_for_autopsy(
        identity(), realised_r=D(-2), loss_class=LossClass.BAD_LOSS, win_sample_rate=D("0.20")
    )


def blind_input(who: TradeIdentity | None = None) -> Pass1Input:
    return Pass1Input(
        identity=identity() if who is None else who,
        plan=plan(),
        pack_hash=HASH,
        evidence_refs=("pack-1", "answer-final"),
        decision_ns=5,
    )


def pass1_record(
    brain: Brain,
    stored_ns: int = 20,
    *,
    trade_id: str = "trade-1",
    input_digest: str | None = None,
) -> Pass1Record:
    return Pass1Record(
        trade_id=trade_id,
        input_digest=blind_input().digest() if input_digest is None else input_digest,
        reviewer=reviewer(brain),
        answer_ref="pass1-answer",
        answer_hash="b" * 64,
        stored_ns=stored_ns,
    )


CODE = CodeVerdict(
    c1=report(SLIPPAGE=Truth.TRUE, RISK_ERROR=Truth.TRUE, NEWS=Truth.UNKNOWN),
    loss_class=LossClass.BAD_LOSS,
)
BAD_R = D(-2)


def pass2_request(
    pass1_hash: str,
    requested_ns: int,
    *,
    trade_id: str = "trade-1",
    realised_r: Decimal = BAD_R,
    code: CodeVerdict = CODE,
) -> Pass2Request:
    return Pass2Request(
        trade_id=trade_id,
        pass1_hash=pass1_hash,
        requested_ns=requested_ns,
        realised_r=realised_r,
        code=code,
    )


def budgeted_job(brain: Brain) -> AutopsyJob:
    job = start_autopsy(bad_selection(), budget(3, brain))
    assert isinstance(job, AutopsyJob)
    return job


def stored_job(brain: Brain) -> AutopsyJob:
    return record_pass1(budgeted_job(brain), blind_input(), pass1_record(brain))


def stored_hash(job: AutopsyJob) -> str:
    assert job.pass1 is not None
    return job.pass1.digest()


def admitted_job(brain: Brain) -> AutopsyJob:
    stored = stored_job(brain)
    return admit_pass2(stored, pass2_request(stored_hash(stored), 21))


def brain_record(role: Role, brain: Brain) -> RoleBrainRecord:
    """One decision-time brain answer, as the trade's TrainingExample.brains records it."""
    return RoleBrainRecord(
        role=role,
        provider=brain.provider,
        model=brain.model,
        cli_version="1",
        stance=Stance.LONG,
        probability_up=D(50),
        probability_flat=D(30),
        probability_down=D(20),
        p_tp_first_pct=D(60),
        objection_level=ObjectionLevel.NONE,
        stated_ev_r=None,
        confidence_pct=D(99),
        weight_in_force=D(1),
        latency_ns=1,
        dissent=False,
        self_critique_answer_refs=(),
        original_output_ref=f"answer-{role.value.lower()}",
    )


# The decision of the reviewed trade: the local model screens and forecasts (LOCAL_ROLES), Codex
# argues BULL, Gemini (agy) BEAR, Grok RISK, Kimi PORTFOLIO and Claude FINAL.
EXAMPLE_VOICES: tuple[tuple[Role, Brain], ...] = (
    (Role.FORECASTER, Brain(ProviderId.OLLAMA, LOCAL_QWEN)),
    (Role.SCREENER, Brain(ProviderId.OLLAMA, LOCAL_LLAMA)),
    (Role.BULL, Brain(ProviderId.CODEX_CLI, observed_model(ProviderId.CODEX_CLI))),
    (Role.BEAR, Brain(ProviderId.AGY_CLI, observed_model(ProviderId.AGY_CLI))),
    (Role.RISK, Brain(ProviderId.GROK_CLI, observed_model(ProviderId.GROK_CLI))),
    (Role.PORTFOLIO, Brain(ProviderId.KIMI_CLI, observed_model(ProviderId.KIMI_CLI))),
    (Role.FINAL, Brain(ProviderId.CLAUDE_CLI, observed_model(ProviderId.CLAUDE_CLI))),
)
EXAMPLE_BRAINS = tuple(brain_record(role, brain) for role, brain in EXAMPLE_VOICES)
EXAMPLE_VOICERS = tuple(
    Voicer(role=role, provider=brain.provider, model=brain.model) for role, brain in EXAMPLE_VOICES
)
DUPLICATE_ROLE_VOICERS = (
    Voicer(role=Role.FORECASTER, provider=ProviderId.OLLAMA, model=LOCAL_QWEN),
    Voicer(role=Role.FORECASTER, provider=ProviderId.OLLAMA, model=LOCAL_LLAMA),
)
ABSENT_BRAIN = Brain(ProviderId.GEMINI_API, observed_model(ProviderId.GEMINI_API))
FOREIGN_VOICERS = tuple(
    Voicer(role=Role.FINAL, provider=ABSENT_BRAIN.provider, model=ABSENT_BRAIN.model)
    if voicer.role is Role.FINAL
    else voicer
    for voicer in EXAMPLE_VOICERS
)
"""The example's voicers with FINAL named as a brain that is absent from the example."""

BASE_EXAMPLE = training_example()
"""tests/unit/learn/test_records.py's TrainingExample, built and validated by its own fixture."""


def trade_example(
    who: TradeIdentity | None = None, brains: tuple[RoleBrainRecord, ...] = EXAMPLE_BRAINS
) -> TrainingExample:
    """A trade's TrainingExample: the base example with ``who`` (default the reviewed trade-1) and
    ``brains``, revalidated by the original TrainingExample validator."""
    copied = BASE_EXAMPLE.model_copy(
        update={"identity": identity() if who is None else who, "brains": brains}
    )
    return TrainingExample.model_validate(copied)


OWN_EXAMPLE = trade_example()
"""The reviewed trade-1's own example, voiced by EXAMPLE_VOICES."""
TRADE2_VOICES: tuple[tuple[Role, Brain], ...] = (
    (Role.FORECASTER, Brain(ProviderId.OLLAMA, LOCAL_LLAMA)),
    (Role.BULL, Brain(ProviderId.COPILOT_CLI, observed_model(ProviderId.COPILOT_CLI))),
    (Role.FINAL, Brain(ProviderId.GEMINI_API, observed_model(ProviderId.GEMINI_API))),
)
TRADE2_EXAMPLE = trade_example(
    identity(trade_id="trade-2"),
    tuple(brain_record(role, brain) for role, brain in TRADE2_VOICES),
)
"""Another trade's example: its identity differs from trade-1's only in trade_id, its voicers
differ too (the round-3 cross-trade path)."""
TRADE2_VOICERS = tuple(
    Voicer(role=role, provider=brain.provider, model=brain.model) for role, brain in TRADE2_VOICES
)
OTHER_CLUSTER_EXAMPLE = trade_example(identity(cluster_id="other"))
"""An example with trade-1's brains whose identity differs from trade-1's only in cluster_id."""


def test_every_brain_is_covered_by_the_fixtures() -> None:
    assert {provider.name for provider in ProviderId} == EVERY_PROVIDER_NAME
    assert {brain.provider for brain in BRAINS} == set(ProviderId)
    assert len(BRAINS) == len(EVERY_PROVIDER_NAME) + 1
    local = [brain.model for brain in BRAINS if brain.provider is ProviderId.OLLAMA]
    assert local == [LOCAL_QWEN, LOCAL_LLAMA]
    assert {voicer.provider for voicer in EXAMPLE_VOICERS} >= {
        ProviderId.CODEX_CLI,
        ProviderId.AGY_CLI,
        ProviderId.OLLAMA,
    }
    assert {role for role, brain in EXAMPLE_VOICES if brain.provider is ProviderId.OLLAMA} <= (
        LOCAL_ROLES
    )
    assert all(other_brain(brain).provider is not brain.provider for brain in BRAINS)


# --- (1) selection goldens, sample determinism and rate -----------------------------------------

SelectFn = Callable[[TradeIdentity, Decimal | None, LossClass | None, Decimal], str]


def real_select(
    who: TradeIdentity, realised: Decimal | None, loss: LossClass | None, rate: Decimal
) -> str:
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
UNCLASSIFIED_LOSS = "REFUSED: a loss reaches the autopsy only with its LR-11 loss class"
UNKNOWN_RESULT = "REFUSED: an unknown result reaches the autopsy only with its LR-11 loss class"
SELECTION_GOLDEN: tuple[str, ...] = (
    R.BAD_LOSS,
    R.BAD_LOSS,
    R.GOOD_LOSS,
    R.WIN_AT_LEAST_1R,
    R.WIN_AT_LEAST_1R,
    R.SAMPLED_WIN,
    R.UNSAMPLED_WIN,
    R.FLAT,
    UNCLASSIFIED_LOSS,
    UNKNOWN_RESULT,
)


def selection_control(select: SelectFn) -> tuple[str, ...]:
    """The reason the subject gives each case, or REFUSED with the subject's own message."""
    measured: list[str] = []
    for realised, loss, rate in SELECTION_CASES:
        try:
            measured.append(select(identity(), realised, loss, rate))
        except ValueError as error:
            measured.append(f"REFUSED: {error}")
    return tuple(measured)


def mutant_strict_one_r(
    who: TradeIdentity, realised: Decimal | None, loss: LossClass | None, rate: Decimal
) -> str:
    """Mutant: only wins strictly above 1R are always reviewed."""
    if realised == 1 and loss is None:
        return R.SAMPLED_WIN if in_win_sample(who, Fraction(rate)) else R.UNSAMPLED_WIN
    return real_select(who, realised, loss, rate)


def mutant_sampled_bad_loss(
    who: TradeIdentity, realised: Decimal | None, loss: LossClass | None, rate: Decimal
) -> str:
    """Mutant: a BAD_LOSS is only reviewed when it falls in the win sample."""
    if loss is LossClass.BAD_LOSS and not in_win_sample(who, Fraction(rate)):
        return R.UNSAMPLED_WIN
    return real_select(who, realised, loss, rate)


def mutant_unclassified_dropped(
    who: TradeIdentity, realised: Decimal | None, loss: LossClass | None, rate: Decimal
) -> str:
    """Mutant (the round-2 behaviour): a loss or unknown result without its class is left out."""
    if loss is None and (realised is None or realised < 0):
        return "NOT_SELECTED"
    return real_select(who, realised, loss, rate)


def test_selection_goldens_and_mutants() -> None:
    assert selection_control(real_select) == SELECTION_GOLDEN
    assert selection_control(mutant_strict_one_r) != SELECTION_GOLDEN
    assert selection_control(mutant_sampled_bad_loss) != SELECTION_GOLDEN
    assert selection_control(mutant_unclassified_dropped) != SELECTION_GOLDEN
    selected = {R.BAD_LOSS, R.WIN_AT_LEAST_1R, R.SAMPLED_WIN}
    reviewable = tuple(
        (case, reason)
        for case, reason in zip(SELECTION_CASES, SELECTION_GOLDEN, strict=True)
        if not reason.startswith("REFUSED")
    )
    chosen = tuple(
        select_for_autopsy(identity(), realised_r=r, loss_class=loss, win_sample_rate=rate).selected
        for (r, loss, rate), _ in reviewable
    )
    assert chosen == tuple(reason in selected for _, reason in reviewable)


def test_a_forged_unclassified_loss_selection_is_refused_on_revalidation() -> None:
    flat = select_for_autopsy(identity(), realised_r=D(0), loss_class=None, win_sample_rate=D(0))
    assert flat.reason is R.FLAT
    for realised in (D(-1), None):
        forged = flat.model_copy(update={"realised_r": realised})
        with pytest.raises(ValidationError, match="only with its LR-11 loss class"):
            AutopsySelection.model_validate(forged)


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


# --- (2) two-pass order, for every brain ----------------------------------------------------------

AdmitFn = Callable[[AutopsyJob, Pass2Request], AutopsyJob]


def outcome(action: Callable[[], object]) -> str:
    try:
        result = action()
    except AutopsyOrderError as error:
        return f"REFUSED: {error}"
    return f"ADMITTED: {result.stage.value}" if isinstance(result, AutopsyJob) else "OTHER"


def order_control(admit: AdmitFn, brain: Brain) -> tuple[str, ...]:
    budgeted = budgeted_job(brain)
    stored = stored_job(brain)
    good_hash = stored_hash(stored)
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


@pytest.mark.parametrize("brain", BRAINS, ids=brain_id)
def test_pass_order_golden_and_mutants_for_every_brain(brain: Brain) -> None:
    assert order_control(admit_pass2, brain) == ORDER_GOLDEN
    assert order_control(mutant_admit_unordered, brain) != ORDER_GOLDEN
    assert order_control(mutant_admit_same_time, brain) != ORDER_GOLDEN
    admitted = admitted_job(brain)
    assert admitted.pass1 is not None
    assert admitted.pass1.reviewer.provider is brain.provider
    assert admitted.pass1.reviewer.model == brain.model
    assert admitted.budget.provider is brain.provider


@pytest.mark.parametrize("brain", BRAINS, ids=brain_id)
def test_a_job_built_out_of_order_is_refused_on_revalidation(brain: Brain) -> None:
    early = mutant_admit_unordered(budgeted_job(brain), pass2_request(HASH, 30))
    with pytest.raises(ValidationError, match="the stage names exactly the passes already stored"):
        AutopsyJob.model_validate(early)
    stored = stored_job(brain)
    late = mutant_admit_unordered(stored, pass2_request(stored_hash(stored), 20))
    with pytest.raises(ValidationError, match="strictly later"):
        AutopsyJob.model_validate(late)


@pytest.mark.parametrize("brain", BRAINS, ids=brain_id)
def test_pass1_is_stored_once_and_binds_its_blind_input(brain: Brain) -> None:
    with pytest.raises(AutopsyOrderError, match="stored once, first"):
        record_pass1(stored_job(brain), blind_input(), pass1_record(brain))
    job = budgeted_job(brain)
    foreign = pass1_record(brain).model_copy(update={"input_digest": "d" * 64})
    with pytest.raises(ValueError, match="binds its outcome-blind input"):
        record_pass1(job, blind_input(), foreign)
    with pytest.raises(ValidationError, match="after its budget was granted"):
        record_pass1(job, blind_input(), pass1_record(brain, 9))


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


class PlantedLiteralEnum(LabModel):
    trade_id: str
    label: Literal[LossClass.BAD_LOSS]


type OutcomeRows = tuple[TradeOutcome, ...]


class PlantedAlias(LabModel):
    trade_id: str
    rows: OutcomeRows


class PlantedDict(LabModel):
    trade_id: str
    by_leg: dict[str, TradeOutcome]


@dataclass(frozen=True)
class PlantedLeg:
    payload: TradeOutcome


class PlantedDataclass(LabModel):
    trade_id: str
    leg: PlantedLeg


BLIND_PLANTED: tuple[type[BaseModel], ...] = (
    Pass1Input,
    PlantedOutcome,
    PlantedNetR,
    PlantedNested,
    PlantedLossEnum,
    PlantedLiteralEnum,
    PlantedAlias,
    PlantedDict,
    PlantedDataclass,
)


def refused(check: Callable[[type[BaseModel]], None], model: type[BaseModel]) -> bool:
    """True where the structural check refuses the type."""
    try:
        check(model)
    except TypeError:
        return True
    return False


def blind_control(check: Callable[[type[BaseModel]], None]) -> tuple[bool, ...]:
    return tuple(refused(check, model) for model in BLIND_PLANTED)


BLIND_GOLDEN = (False, True, True, True, True, True, True, True, True)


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


# --- (3) budget: lowest priority, per provider, SKIPPED_BUDGET never fabricated -------------------

StartFn = Callable[[AutopsySelection, BudgetDecision], object]


def budget_control(start: StartFn, brain: Brain) -> tuple[str, ...]:
    measured: list[str] = []
    for used in (0, 19, 20, 25):
        result = start(bad_selection(), budget(used, brain))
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
        unreviewed = AutopsyJob.model_construct(
            selection=selection,
            budget=decision,
            stage=AutopsyStage.PASS2_ADMITTED,
            pass1=None,
            pass2=None,
        )
        return AutopsyReview.model_construct(
            trade_id=selection.identity.trade_id,
            job=unreviewed,
            pass1_hash=HASH,
            pass2_hash=HASH,
            reviewer=reviewer(Brain(decision.provider, observed_model(decision.provider))),
            code=CODE,
            ai=invented,
            merged=merge_claims(CODE, invented),
            voiced_by=EXAMPLE_VOICERS,
        )
    return start_autopsy(selection, decision)


def mutant_ignores_cap(selection: AutopsySelection, decision: BudgetDecision) -> object:
    """Mutant: the daily cap is not enforced."""
    return start_autopsy(selection, decision.model_copy(update={"used_today": 0}))


@pytest.mark.parametrize("brain", BRAINS, ids=brain_id)
def test_budget_skip_golden_and_mutants_for_every_brain(brain: Brain) -> None:
    assert budget_control(start_autopsy, brain) == BUDGET_GOLDEN
    assert budget_control(mutant_fabricated_review, brain) != BUDGET_GOLDEN
    assert budget_control(mutant_ignores_cap, brain) != BUDGET_GOLDEN
    assert AUTOPSY_QUOTA_PRIORITY == "LOWEST"
    assert REVIEWER_ROLE == "TRADE_REVIEWER"
    spent = start_autopsy(bad_selection(), budget(20, brain))
    assert isinstance(spent, AutopsySkipped)
    assert spent.budget.provider is brain.provider
    fresh = start_autopsy(bad_selection(), budget(0, other_brain(brain)))
    assert isinstance(fresh, AutopsyJob)
    assert fresh.budget.provider is other_brain(brain).provider


class PlantedSkipWithVerdict(LabModel):
    kind: str
    trade_id: str
    verdict: LossClass


class PlantedSkipWithCause(LabModel):
    kind: str
    trade_id: str
    note: CauseCode


@pytest.mark.parametrize("brain", BRAINS, ids=brain_id)
def test_skip_rows_carry_no_verdict_and_only_a_denied_budget(brain: Brain) -> None:
    require_no_verdict(AutopsySkipped)
    for planted in (PlantedSkipWithVerdict, PlantedSkipWithCause):
        with pytest.raises(TypeError, match="forbidden fields"):
            require_no_verdict(planted)
    with pytest.raises(ValidationError, match="denied budget"):
        AutopsySkipped(trade_id="trade-1", selection_reason=R.BAD_LOSS, budget=budget(3, brain))
    with pytest.raises(ValidationError, match="Extra inputs are not permitted"):
        AutopsySkipped.model_validate(
            {
                "trade_id": "trade-1",
                "selection_reason": R.BAD_LOSS,
                "budget": budget(20, brain),
                "loss_class": LossClass.GOOD_LOSS,
            }
        )
    with pytest.raises(ValidationError, match="Input should be 'LOWEST'"):
        BudgetDecision.model_validate({**budget(0, brain).model_dump(), "priority": "HIGH"})
    unselected = select_for_autopsy(
        identity(), realised_r=D("0.5"), loss_class=None, win_sample_rate=D(0)
    )
    with pytest.raises(ValueError, match="never reviewed or skipped"):
        start_autopsy(unselected, budget(20, brain))


# --- one provider's budget never admits another provider's pass 1 or review -----------------------

PROVIDER_RULE = "runs on the provider whose budget was granted"


def provider_outcome(action: Callable[[], object]) -> str:
    try:
        action()
    except ValueError as error:
        return "REFUSED" if PROVIDER_RULE in str(error) else f"REFUSED_ELSEWHERE: {error}"
    return "ADMITTED"


def isolation_control(brain: Brain) -> dict[str, str]:
    """Pass 1 and the review of a job budgeted on ``brain``'s provider, tried by every brain."""
    budgeted = budgeted_job(brain)
    admitted = admitted_job(brain)
    attempts: dict[str, Callable[[], object]] = {
        **{
            f"pass1:{brain_id(other)}": partial(
                record_pass1, budgeted, blind_input(), pass1_record(other)
            )
            for other in BRAINS
        },
        **{
            f"review:{brain_id(other)}": partial(
                merge_review, admitted, AI, reviewer(other), OWN_EXAMPLE
            )
            for other in BRAINS
        },
    }
    return {name: provider_outcome(action) for name, action in attempts.items()}


def isolation_golden(brain: Brain) -> dict[str, str]:
    """Only brains of the budgeted provider run a pass (both local models share OLLAMA's)."""
    return {
        f"{step}:{brain_id(other)}": "ADMITTED" if other.provider is brain.provider else "REFUSED"
        for other in BRAINS
        for step in ("pass1", "review")
    }


@pytest.mark.parametrize("brain", BRAINS, ids=brain_id)
def test_one_providers_budget_never_admits_another_providers_pass1_or_review(
    brain: Brain, monkeypatch: pytest.MonkeyPatch
) -> None:
    golden = isolation_golden(brain)
    own = 2 if brain.provider is ProviderId.OLLAMA else 1
    assert sum(1 for verdict in golden.values() if verdict == "ADMITTED") == 2 * own
    assert isolation_control(brain) == golden
    for guard, step in (
        ("_guard_job_pass1_on_budget_provider", "pass1:"),
        ("_guard_review_on_budget_provider", "review:"),
    ):
        with monkeypatch.context() as patch:
            patch.setattr(learn_autopsy, guard, _no_guard)
            opened = dict.fromkeys((name for name in golden if name.startswith(step)), "ADMITTED")
            assert isolation_control(brain) == {**golden, **opened}


# --- every validator guard: one changed field each, a mutant without exactly that guard ----------

LR11 = "a code GOOD_LOSS has every C1 check clean (LR-11)"
EXAMPLE_OF_TRADE = "the training example belongs to the reviewed trade"
GOOD_LOSS_CODE = CodeVerdict(c1=report(), loss_class=LossClass.GOOD_LOSS)
SAME_MERGE_CODE = CodeVerdict(
    c1=report(
        SLIPPAGE=Truth.TRUE,
        RISK_ERROR=Truth.TRUE,
        NEWS=Truth.UNKNOWN,
        STOP_TOO_WIDE=Truth.UNKNOWN,
    ),
    loss_class=LossClass.BAD_LOSS,
)
"""Not CODE, yet merged with AI exactly like CODE: STOP_TOO_WIDE is neither TRUE nor claimed."""
NO_REFUSAL = "(no refusal expected)"
GuardCase = tuple[str, str, Callable[[], object]]


def guard_outcome(action: Callable[[], object], expected: str) -> str:
    """REFUSED when the subject refuses with the guard's own message; otherwise what it did."""
    try:
        action()
    except ValueError as error:
        return "REFUSED" if expected in str(error) else f"REFUSED_ELSEWHERE: {error}"
    return "ACCEPTED"


def guard_cases(brain: Brain) -> tuple[GuardCase, ...]:
    """(guard, its own message, a fully valid object or call with exactly one field changed)."""
    budgeted = budgeted_job(brain)
    stored = stored_job(brain)
    good = stored_hash(stored)
    admitted = admit_pass2(stored, pass2_request(good, 21))
    review = merge_review(admitted, AI, reviewer(brain), OWN_EXAMPLE)
    other = other_brain(brain)
    unselected = select_for_autopsy(
        identity(), realised_r=D("0.5"), loss_class=None, win_sample_rate=D(0)
    )
    other_input = blind_input(identity(cluster_id="other"))
    return (
        (
            "_guard_code_good_loss_is_clean",
            LR11,
            lambda: CodeVerdict(c1=report(SLIPPAGE=Truth.TRUE), loss_class=LossClass.GOOD_LOSS),
        ),
        (
            "_guard_skip_budget_denied",
            "a skip records a denied budget",
            lambda: AutopsySkipped(
                trade_id="trade-1", selection_reason=R.BAD_LOSS, budget=budget(3, brain)
            ),
        ),
        (
            "_guard_skip_budget_of_trade",
            "the budget answer belongs to the skipped trade",
            lambda: AutopsySkipped(
                trade_id="trade-1",
                selection_reason=R.BAD_LOSS,
                budget=budget(20, brain, trade_id="trade-2"),
            ),
        ),
        (
            "_guard_skip_selected",
            "only a selected trade can be skipped for budget",
            lambda: AutopsySkipped(
                trade_id="trade-1", selection_reason=R.UNSAMPLED_WIN, budget=budget(20, brain)
            ),
        ),
        (
            "_guard_pass1_by_ai",
            "pass 1 is the TRADE_REVIEWER brain",
            lambda: Pass1Record.model_validate(
                {**dict(pass1_record(brain)), "reviewer": code_reviewer()}
            ),
        ),
        (
            "_guard_pass2_same_trade",
            "pass 2 belongs to the same trade as pass 1",
            lambda: admit_pass2(stored, pass2_request(good, 21, trade_id="trade-2")),
        ),
        (
            "_guard_pass2_holds_hash",
            "pass 2 holds the stored pass 1 hash",
            lambda: admit_pass2(stored, pass2_request("c" * 64, 21)),
        ),
        (
            "_guard_pass2_later",
            "pass 2 is strictly later than the stored pass 1",
            lambda: admit_pass2(stored, pass2_request(good, 20)),
        ),
        (
            "_guard_pass2_loss_class",
            "own loss class",
            lambda: admit_pass2(stored, pass2_request(good, 21, code=GOOD_LOSS_CODE)),
        ),
        (
            "_guard_pass2_realised_r",
            "own realised R",
            lambda: admit_pass2(stored, pass2_request(good, 21, realised_r=D(-3))),
        ),
        (
            "_guard_job_selected",
            "only a selected trade is reviewed",
            lambda: AutopsyJob.model_validate({**dict(budgeted), "selection": unselected}),
        ),
        (
            "_guard_job_budget_granted",
            "a review runs only on a granted budget",
            lambda: AutopsyJob.model_validate({**dict(budgeted), "budget": budget(20, brain)}),
        ),
        (
            "_guard_job_budget_of_trade",
            "a review runs only on its own trade",
            lambda: AutopsyJob.model_validate(
                {**dict(budgeted), "budget": budget(3, brain, trade_id="trade-2")}
            ),
        ),
        (
            "_guard_job_stage",
            "the stage names exactly the passes already stored",
            lambda: AutopsyJob.model_validate({**dict(stored), "stage": AutopsyStage.BUDGETED}),
        ),
        (
            "_guard_job_pass1_of_trade",
            "pass 1 belongs to the selected trade",
            lambda: AutopsyJob.model_validate(
                {**dict(stored), "pass1": pass1_record(brain, trade_id="trade-2")}
            ),
        ),
        (
            "_guard_job_pass1_on_budget_provider",
            "pass 1 runs on the provider whose budget was granted",
            lambda: record_pass1(budgeted, blind_input(), pass1_record(other)),
        ),
        (
            "_guard_job_pass1_after_budget",
            "pass 1 is stored after its budget was granted",
            lambda: record_pass1(budgeted, blind_input(), pass1_record(brain, 9)),
        ),
        (
            "_guard_record_pass1_identity",
            "pass 1 reviews the selected trade",
            lambda: record_pass1(
                budgeted, other_input, pass1_record(brain, input_digest=other_input.digest())
            ),
        ),
        (
            "_guard_record_pass1_binds_input",
            "the pass 1 record binds its outcome-blind input",
            lambda: record_pass1(
                budgeted, blind_input(), pass1_record(brain, input_digest="d" * 64)
            ),
        ),
        (
            "_guard_review_job_admitted",
            "a review belongs to a job whose pass 2 was admitted",
            lambda: AutopsyReview.model_validate({**dict(review), "job": stored}),
        ),
        (
            "_guard_review_trade_of_job",
            "the review belongs to its job's trade",
            lambda: AutopsyReview.model_validate({**dict(review), "trade_id": "trade-2"}),
        ),
        (
            "_guard_review_pass1_hash",
            "the review holds its job's stored pass 1 hash",
            lambda: AutopsyReview.model_validate({**dict(review), "pass1_hash": "c" * 64}),
        ),
        (
            "_guard_review_pass2_hash",
            "the review holds its job's admitted pass 2 hash",
            lambda: AutopsyReview.model_validate({**dict(review), "pass2_hash": "c" * 64}),
        ),
        (
            "_guard_review_code_of_pass2",
            "the review merges the code verdict its pass 2 revealed",
            lambda: AutopsyReview.model_validate({**dict(review), "code": SAME_MERGE_CODE}),
        ),
        (
            "_guard_review_on_budget_provider",
            "pass 2 runs on the provider whose budget was granted",
            lambda: AutopsyReview.model_validate({**dict(review), "reviewer": reviewer(other)}),
        ),
        (
            "_guard_review_merged_recomputed",
            "the code verdict overrides the AI; merged claims are recomputed",
            lambda: AutopsyReview.model_validate(
                {**dict(review), "merged": mutant_ai_overrides(CODE, AI)}
            ),
        ),
        (
            "_guard_review_voiced_by_someone",
            "the review records the brains that voiced the decision",
            lambda: AutopsyReview.model_validate({**dict(review), "voiced_by": ()}),
        ),
        (
            "_guard_review_voiced_by_roles_once",
            "each role voiced the decision once",
            lambda: AutopsyReview.model_validate(
                {**dict(review), "voiced_by": DUPLICATE_ROLE_VOICERS}
            ),
        ),
        (
            "_guard_review_example_of_trade",
            EXAMPLE_OF_TRADE,
            lambda: revalidate_review(review, trade_example(identity(trade_id="trade-2"))),
        ),
        (
            "_guard_review_voiced_by_example",
            "voiced_by is exactly the brains of the trade's own training example",
            lambda: revalidate_review(
                review.model_copy(update={"voiced_by": FOREIGN_VOICERS}), OWN_EXAMPLE
            ),
        ),
    )


def healthy_cases(brain: Brain) -> tuple[tuple[str, Callable[[], object]], ...]:
    """The unchanged valid objects and calls each guard row starts from."""
    stored = stored_job(brain)
    good = stored_hash(stored)
    admitted = admit_pass2(stored, pass2_request(good, 21))
    review = merge_review(admitted, AI, reviewer(brain), OWN_EXAMPLE)
    return (
        (
            "healthy:code_verdict",
            lambda: CodeVerdict(c1=report(), loss_class=LossClass.GOOD_LOSS),
        ),
        (
            "healthy:skip",
            lambda: AutopsySkipped(
                trade_id="trade-1", selection_reason=R.BAD_LOSS, budget=budget(20, brain)
            ),
        ),
        ("healthy:pass1_record", lambda: Pass1Record.model_validate(pass1_record(brain))),
        ("healthy:budgeted_job", lambda: AutopsyJob.model_validate(budgeted_job(brain))),
        ("healthy:stored_job", lambda: AutopsyJob.model_validate(stored)),
        (
            "healthy:record_pass1",
            lambda: record_pass1(budgeted_job(brain), blind_input(), pass1_record(brain)),
        ),
        ("healthy:admit_pass2", lambda: admit_pass2(stored, pass2_request(good, 21))),
        ("healthy:review", lambda: merge_review(admitted, AI, reviewer(brain), OWN_EXAMPLE)),
        ("healthy:stored_review", lambda: AutopsyReview.model_validate(review)),
        ("healthy:revalidate_review", lambda: revalidate_review(review, OWN_EXAMPLE)),
    )


GUARD_NAMES = (
    "_guard_code_good_loss_is_clean",
    "_guard_skip_budget_denied",
    "_guard_skip_budget_of_trade",
    "_guard_skip_selected",
    "_guard_pass1_by_ai",
    "_guard_pass2_same_trade",
    "_guard_pass2_holds_hash",
    "_guard_pass2_later",
    "_guard_pass2_loss_class",
    "_guard_pass2_realised_r",
    "_guard_job_selected",
    "_guard_job_budget_granted",
    "_guard_job_budget_of_trade",
    "_guard_job_stage",
    "_guard_job_pass1_of_trade",
    "_guard_job_pass1_on_budget_provider",
    "_guard_job_pass1_after_budget",
    "_guard_record_pass1_identity",
    "_guard_record_pass1_binds_input",
    "_guard_review_job_admitted",
    "_guard_review_trade_of_job",
    "_guard_review_pass1_hash",
    "_guard_review_pass2_hash",
    "_guard_review_code_of_pass2",
    "_guard_review_on_budget_provider",
    "_guard_review_merged_recomputed",
    "_guard_review_voiced_by_someone",
    "_guard_review_voiced_by_roles_once",
    "_guard_review_example_of_trade",
    "_guard_review_voiced_by_example",
)
HEALTHY_NAMES = (
    "healthy:code_verdict",
    "healthy:skip",
    "healthy:pass1_record",
    "healthy:budgeted_job",
    "healthy:stored_job",
    "healthy:record_pass1",
    "healthy:admit_pass2",
    "healthy:review",
    "healthy:stored_review",
    "healthy:revalidate_review",
)
GUARD_GOLDEN = {
    **dict.fromkeys(GUARD_NAMES, "REFUSED"),
    **dict.fromkeys(HEALTHY_NAMES, "ACCEPTED"),
}


def guard_control(brain: Brain) -> dict[str, str]:
    measured = {
        name: guard_outcome(action, expected) for name, expected, action in guard_cases(brain)
    }
    measured.update(
        {name: guard_outcome(action, NO_REFUSAL) for name, action in healthy_cases(brain)}
    )
    return measured


@pytest.mark.parametrize("brain", BRAINS, ids=brain_id)
def test_every_guard_refuses_its_one_changed_field(brain: Brain) -> None:
    module_guards = {name for name in vars(learn_autopsy) if name.startswith("_guard_")}
    assert module_guards == set(GUARD_NAMES)
    assert tuple(name for name, _, _ in guard_cases(brain)) == GUARD_NAMES
    assert tuple(name for name, _ in healthy_cases(brain)) == HEALTHY_NAMES
    assert merge_claims(SAME_MERGE_CODE, AI) == MERGE_GOLDEN
    assert guard_control(brain) == GUARD_GOLDEN


def _no_guard(*_args: object) -> None:
    """Mutant body: the guard is deleted and checks nothing."""


# Each deletion mutant runs on another brain in turn, so every provider meets the table.
GUARD_BRAINS = tuple(zip(GUARD_NAMES, itertools.cycle(BRAINS), strict=False))


@pytest.mark.parametrize(
    ("guard", "brain"),
    GUARD_BRAINS,
    ids=[f"{guard}-{brain_id(brain)}" for guard, brain in GUARD_BRAINS],
)
def test_deleting_one_guard_turns_exactly_its_own_row_red(
    guard: str, brain: Brain, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(learn_autopsy, guard, _no_guard)
    measured = guard_control(brain)
    assert measured != GUARD_GOLDEN
    assert measured == {**GUARD_GOLDEN, guard: "ACCEPTED"}


# --- a stored review re-proves the per-provider quota and the two-pass order ----------------------


def forged_review(
    review: AutopsyReview, answer: BudgetDecision, pass1: Pass1Record, pass2: Pass2Request
) -> Callable[[], object]:
    """The stored row with its job replaced by one built without validation, hashes consistent."""
    job = AutopsyJob.model_construct(
        selection=review.job.selection,
        budget=answer,
        stage=AutopsyStage.PASS2_ADMITTED,
        pass1=pass1,
        pass2=pass2,
    )
    row = {**dict(review), "job": job, "pass1_hash": pass1.digest(), "pass2_hash": pass2.digest()}
    return lambda: AutopsyReview.model_validate(row)


def stored_review_control(brain: Brain) -> dict[str, str]:
    review = merge_review(admitted_job(brain), AI, reviewer(brain), OWN_EXAMPLE)
    own = pass1_record(brain)
    foreign = pass1_record(other_brain(brain))
    admitted_pass2 = review.job.pass2
    assert admitted_pass2 is not None
    cases = (
        (
            "pass 1 on a foreign provider",
            "pass 1 runs on the provider whose budget was granted",
            forged_review(review, budget(3, brain), foreign, pass2_request(foreign.digest(), 21)),
        ),
        (
            "pass 2 not after pass 1",
            "pass 2 is strictly later than the stored pass 1",
            forged_review(review, budget(3, brain), own, pass2_request(own.digest(), 20)),
        ),
        (
            "a denied budget",
            "a review runs only on a granted budget",
            forged_review(review, budget(20, brain), own, admitted_pass2),
        ),
    )
    return {name: guard_outcome(action, expected) for name, expected, action in cases}


STORED_REVIEW_MUTANTS = (
    ("_guard_job_pass1_on_budget_provider", "pass 1 on a foreign provider"),
    ("_guard_pass2_later", "pass 2 not after pass 1"),
    ("_guard_job_budget_granted", "a denied budget"),
)
STORED_REVIEW_GOLDEN = dict.fromkeys((row for _, row in STORED_REVIEW_MUTANTS), "REFUSED")


@pytest.mark.parametrize("brain", BRAINS, ids=brain_id)
def test_revalidating_a_stored_review_proves_quota_and_order_with_mutants(
    brain: Brain, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert stored_review_control(brain) == STORED_REVIEW_GOLDEN
    for guard, row in STORED_REVIEW_MUTANTS:
        with monkeypatch.context() as patch:
            patch.setattr(learn_autopsy, guard, _no_guard)
            assert stored_review_control(brain) == {**STORED_REVIEW_GOLDEN, row: "ACCEPTED"}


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


# An AI "normal loss" against each code verdict LR-11 can produce, and against the two it cannot:
# learn_records.loss_class classes a loss GOOD only when every C1 check is FALSE, so a GOOD_LOSS
# beside a TRUE or an UNKNOWN check is refused before any merge.
NORMAL_AI = AiVerdict(
    primary_cause=CauseCode.NORMAL_LOSS,
    contributing_causes=(CauseCode.TREND_REVERSAL,),
    loss_class=LossClass.GOOD_LOSS,
    text="A normal loss inside the plan.",
)
NORMAL_CASES: tuple[tuple[dict[str, Truth], LossClass | None], ...] = (
    ({"SLIPPAGE": Truth.TRUE, "RISK_ERROR": Truth.TRUE, "NEWS": Truth.UNKNOWN}, LossClass.BAD_LOSS),
    ({}, LossClass.BAD_LOSS),
    ({}, LossClass.GOOD_LOSS),
    ({}, None),
    ({"SLIPPAGE": Truth.TRUE}, LossClass.GOOD_LOSS),
    ({"NEWS": Truth.UNKNOWN}, LossClass.GOOD_LOSS),
)
NL = CauseCode.NORMAL_LOSS
TR = CauseCode.TREND_REVERSAL
NORMAL_GOLDEN: tuple[MergedClaims | str, ...] = (
    # code BAD_LOSS with C1 incidents
    MergedClaims(
        loss_class=LossClass.BAD_LOSS,
        code_causes=(CauseCode.SLIPPAGE, CauseCode.RISK_ERROR),
        confirmed_ai_causes=(),
        overridden_ai_causes=(NL,),
        advisory_ai_causes=(TR,),
        ai_loss_class_overridden=True,
    ),
    # code BAD_LOSS, every C1 check clean (for example a low process score)
    MergedClaims(
        loss_class=LossClass.BAD_LOSS,
        code_causes=(),
        confirmed_ai_causes=(),
        overridden_ai_causes=(NL,),
        advisory_ai_causes=(TR,),
        ai_loss_class_overridden=True,
    ),
    # code GOOD_LOSS, every C1 check clean: the claim agrees with the code
    MergedClaims(
        loss_class=LossClass.GOOD_LOSS,
        code_causes=(),
        confirmed_ai_causes=(),
        overridden_ai_causes=(),
        advisory_ai_causes=(NL, TR),
        ai_loss_class_overridden=False,
    ),
    # a measured non-loss (loss_class None): there was no loss to call normal
    MergedClaims(
        loss_class=None,
        code_causes=(),
        confirmed_ai_causes=(),
        overridden_ai_causes=(NL,),
        advisory_ai_causes=(TR,),
        ai_loss_class_overridden=True,
    ),
    # GOOD_LOSS beside a TRUE check: LR-11 cannot produce it
    "REFUSED",
    # GOOD_LOSS beside an UNKNOWN check: LR-11 cannot produce it
    "REFUSED",
)


def normal_loss_case(incidents: dict[str, Truth], loss: LossClass | None) -> MergedClaims | str:
    try:
        code = CodeVerdict(c1=report(**incidents), loss_class=loss)
    except ValueError as error:
        return "REFUSED" if LR11 in str(error) else f"REFUSED_ELSEWHERE: {error}"
    return merge_claims(code, NORMAL_AI)


def normal_loss_control() -> tuple[MergedClaims | str, ...]:
    return tuple(normal_loss_case(incidents, loss) for incidents, loss in NORMAL_CASES)


def refutes_never(cause: CauseCode, measured: CodeVerdict) -> bool:
    """Mutant (the round-2 behaviour): a cause outside C1 is advisory whatever the code says."""
    del cause, measured
    return False


def refutes_on_bad_loss_only(cause: CauseCode, measured: CodeVerdict) -> bool:
    """Mutant: only a code BAD_LOSS refutes NORMAL_LOSS (a measured non-loss does not)."""
    return cause is CauseCode.NORMAL_LOSS and measured.loss_class is LossClass.BAD_LOSS


def refutes_without_incident(cause: CauseCode, measured: CodeVerdict) -> bool:
    """Mutant: the C1 clause is dropped; only the loss class refutes NORMAL_LOSS."""
    return cause is CauseCode.NORMAL_LOSS and measured.loss_class is not LossClass.GOOD_LOSS


@pytest.mark.parametrize("mutant", [refutes_never, refutes_on_bad_loss_only])
def test_an_ai_normal_loss_is_overridden_by_the_code_with_mutants(
    mutant: Callable[[CauseCode, CodeVerdict], bool], monkeypatch: pytest.MonkeyPatch
) -> None:
    assert normal_loss_control() == NORMAL_GOLDEN
    monkeypatch.setattr(learn_autopsy, "_refuted_by_code", mutant)
    assert normal_loss_control() != NORMAL_GOLDEN


def test_an_lr11_impossible_code_verdict_is_refused_with_mutant(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    assert normal_loss_control() == NORMAL_GOLDEN
    monkeypatch.setattr(learn_autopsy, "_guard_code_good_loss_is_clean", _no_guard)
    measured = normal_loss_control()
    assert measured[:4] == NORMAL_GOLDEN[:4]
    assert all(isinstance(item, MergedClaims) for item in measured[4:])


def impossible_override_control() -> tuple[tuple[CauseCode, ...], ...]:
    """What the merge overrides beside the two LR-11-impossible verdicts (guard deleted first)."""
    return tuple(
        merge_claims(
            CodeVerdict(c1=report(**incidents), loss_class=loss), NORMAL_AI
        ).overridden_ai_causes
        for incidents, loss in NORMAL_CASES[4:]
    )


def test_the_c1_clause_of_the_override_is_defence_in_depth_with_mutant(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(learn_autopsy, "_guard_code_good_loss_is_clean", _no_guard)
    assert impossible_override_control() == ((NL,), (NL,))
    monkeypatch.setattr(learn_autopsy, "_refuted_by_code", refutes_without_incident)
    assert impossible_override_control() == ((), ())


@pytest.mark.parametrize("brain", BRAINS, ids=brain_id)
def test_full_flow_and_a_review_overridden_by_ai_is_refused(brain: Brain) -> None:
    stored = stored_job(brain)
    admitted = admit_pass2(stored, pass2_request(stored_hash(stored), 21))
    with pytest.raises(AutopsyOrderError, match="only after pass 2 was admitted"):
        merge_review(stored, AI, reviewer(brain), OWN_EXAMPLE)
    review = merge_review(admitted, AI, reviewer(brain), OWN_EXAMPLE)
    assert review.merged == MERGE_GOLDEN
    assert review.role == "TRADE_REVIEWER"
    assert review.job == admitted
    assert review.pass1_hash == stored_hash(stored)
    assert admitted.pass2 is not None
    assert review.pass2_hash == admitted.pass2.digest()
    assert review.code == CODE
    assert review.reviewer.provider is brain.provider
    assert review.voiced_by == EXAMPLE_VOICERS
    assert AutopsyReview.from_bytes(review.canonical_bytes()) == review
    forged = AutopsyReview.model_construct(
        **{**dict(review), "merged": mutant_ai_overrides(CODE, AI)}
    )
    with pytest.raises(ValidationError, match="the code verdict overrides the AI"):
        AutopsyReview.model_validate(forged)
    with pytest.raises(ValidationError, match="TRADE_REVIEWER brain"):
        AutopsyReview.model_validate({**dict(review), "reviewer": code_reviewer()})


# --- voiced_by: the brains that voiced the decision, for every brain ------------------------------


def lone_voice_review(brain: Brain) -> tuple[AutopsyReview, TrainingExample]:
    """A review of trade-1, which ``brain`` alone voiced (as FORECASTER) and ``brain`` reviewed;
    the example is trade-1's own TrainingExample with that single brain."""
    example = trade_example(brains=(brain_record(Role.FORECASTER, brain),))
    return merge_review(admitted_job(brain), AI, reviewer(brain), example), example


@pytest.mark.parametrize("brain", BRAINS, ids=brain_id)
def test_voiced_by_round_trips_for_every_brain(brain: Brain) -> None:
    review, example = lone_voice_review(brain)
    expected = (Voicer(role=Role.FORECASTER, provider=brain.provider, model=brain.model),)
    assert example.identity == review.job.selection.identity == identity()
    assert review.voiced_by == expected
    restored = AutopsyReview.from_bytes(review.canonical_bytes())
    assert restored == review
    assert revalidate_review(restored, example) == review
    assert restored.voiced_by[0].provider is brain.provider
    assert restored.voiced_by[0].model == brain.model
    assert restored.reviewer.provider is brain.provider
    assert restored.job.budget.provider is brain.provider


# --- voiced_by is tied to the reviewed trade: another trade's example is refused -----------------


def cross_trade_control(brain: Brain) -> dict[str, str]:
    """Trade-1's review merged and revalidated beside its own example and beside examples whose
    identity differs only in trade_id (trade-2, with trade-2's voicers) or only in cluster_id."""
    admitted = admitted_job(brain)
    who = reviewer(brain)
    review = merge_review(admitted, AI, who, OWN_EXAMPLE)
    relabelled = review.model_copy(update={"voiced_by": TRADE2_VOICERS})
    cases: dict[str, Callable[[], object]] = {
        "merge:own": partial(merge_review, admitted, AI, who, OWN_EXAMPLE),
        "merge:trade-2": partial(merge_review, admitted, AI, who, TRADE2_EXAMPLE),
        "merge:other-cluster": partial(merge_review, admitted, AI, who, OTHER_CLUSTER_EXAMPLE),
        "revalidate:own": partial(revalidate_review, review, OWN_EXAMPLE),
        "revalidate:trade-2": partial(revalidate_review, relabelled, TRADE2_EXAMPLE),
        "revalidate:other-cluster": partial(revalidate_review, review, OTHER_CLUSTER_EXAMPLE),
    }
    return {name: guard_outcome(action, EXAMPLE_OF_TRADE) for name, action in cases.items()}


CROSS_TRADE_GOLDEN = {
    "merge:own": "ACCEPTED",
    "merge:trade-2": "REFUSED",
    "merge:other-cluster": "REFUSED",
    "revalidate:own": "ACCEPTED",
    "revalidate:trade-2": "REFUSED",
    "revalidate:other-cluster": "REFUSED",
}


def test_the_cross_trade_fixtures_change_one_identity_field_each() -> None:
    assert OWN_EXAMPLE.identity == identity()
    assert OWN_EXAMPLE.brains == EXAMPLE_BRAINS
    assert voicers_of(OWN_EXAMPLE.brains) == EXAMPLE_VOICERS
    assert TRADE2_EXAMPLE.identity != identity()
    assert TRADE2_EXAMPLE.identity.model_copy(update={"trade_id": "trade-1"}) == identity()
    assert voicers_of(TRADE2_EXAMPLE.brains) == TRADE2_VOICERS
    assert TRADE2_VOICERS != EXAMPLE_VOICERS
    assert OTHER_CLUSTER_EXAMPLE.identity != identity()
    assert OTHER_CLUSTER_EXAMPLE.identity.model_copy(update={"cluster_id": "cluster"}) == identity()
    assert OTHER_CLUSTER_EXAMPLE.brains == EXAMPLE_BRAINS
    for example in (OWN_EXAMPLE, TRADE2_EXAMPLE, OTHER_CLUSTER_EXAMPLE):
        assert TrainingExample.from_bytes(example.canonical_bytes()) == example


@pytest.mark.parametrize("brain", BRAINS, ids=brain_id)
def test_another_trades_example_never_voices_this_review_with_mutant(
    brain: Brain, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert cross_trade_control(brain) == CROSS_TRADE_GOLDEN
    monkeypatch.setattr(learn_autopsy, "_guard_review_example_of_trade", _no_guard)
    assert cross_trade_control(brain) == dict.fromkeys(CROSS_TRADE_GOLDEN, "ACCEPTED")
    # Without the guard, trade-2's voicers enter trade-1's review: the round-3 defect.
    leaked = merge_review(admitted_job(brain), AI, reviewer(brain), TRADE2_EXAMPLE)
    assert leaked.trade_id == "trade-1"
    assert leaked.voiced_by == TRADE2_VOICERS


def voice_control() -> tuple[tuple[ProviderId, str], ...]:
    """The (provider, model) each lone-voice review records, over every brain."""
    return tuple(
        (voicer.provider, voicer.model)
        for brain in BRAINS
        for voicer in lone_voice_review(brain)[0].voiced_by
    )


VOICE_GOLDEN = tuple((brain.provider, brain.model) for brain in BRAINS)


def voices_default_claude(brains: tuple[RoleBrainRecord, ...]) -> tuple[Voicer, ...]:
    """Mutant: every voicer is recorded on a hard-coded default provider."""
    return tuple(
        Voicer(role=record.role, provider=ProviderId.CLAUDE_CLI, model=record.model)
        for record in brains
    )


def voices_one_local_model(brains: tuple[RoleBrainRecord, ...]) -> tuple[Voicer, ...]:
    """Mutant: every local voicer is recorded as Qwen, so Llama's calls reach Qwen's review."""
    return tuple(
        Voicer(
            role=record.role,
            provider=record.provider,
            model=LOCAL_QWEN if record.provider is ProviderId.OLLAMA else record.model,
        )
        for record in brains
    )


@pytest.mark.parametrize("mutant", [voices_default_claude, voices_one_local_model])
def test_voicers_are_copied_by_code_from_the_example_with_mutants(
    mutant: Callable[[tuple[RoleBrainRecord, ...]], tuple[Voicer, ...]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    assert voice_control() == VOICE_GOLDEN
    assert voicers_of(EXAMPLE_BRAINS) == EXAMPLE_VOICERS
    monkeypatch.setattr(learn_autopsy, "voicers_of", mutant)
    assert voice_control() != VOICE_GOLDEN


def test_a_voicer_carries_no_number_and_no_ai_supplied_field() -> None:
    assert set(Voicer.model_fields) == {"role", "provider", "model"}
    require_no_statistic(Voicer)
    with pytest.raises(ValidationError, match="Extra inputs are not permitted"):
        Voicer.model_validate({**EXAMPLE_VOICERS[0].model_dump(), "confidence_pct": D(99)})


# --- no provider is defaulted or hard-coded in the autopsy ----------------------------------------


def provider_members_named(source: str) -> list[str]:
    """Every ProviderId.<member> a source names (a hard-coded or default provider)."""
    return sorted(
        node.attr
        for node in ast.walk(ast.parse(source))
        if isinstance(node, ast.Attribute)
        and isinstance(node.value, ast.Name)
        and node.value.id == "ProviderId"
    )


def provider_defaults(model: type[BaseModel]) -> list[str]:
    """Fields reachable from ``model`` that hold a provider and are not required."""
    found: list[str] = []
    for _, leaf in learn_autopsy._leaves(model, model.__name__, set()):
        if isinstance(leaf, type) and issubclass(leaf, BaseModel):
            for name, field in leaf.model_fields.items():
                leaves = learn_autopsy._leaves(field.annotation, name, set())
                holds = any(item is ProviderId for _, item in leaves)
                if holds and not field.is_required():
                    found.append(f"{leaf.__name__}.{name}")
    return sorted(set(found))


AUTOPSY_MODELS = tuple(
    value
    for value in vars(learn_autopsy).values()
    if isinstance(value, type)
    and issubclass(value, BaseModel)
    and value.__module__ == learn_autopsy.__name__
)


class PlantedDefaultProvider(LabModel):
    trade_id: str
    provider: ProviderId = ProviderId.CLAUDE_CLI


def test_no_provider_is_defaulted_or_named_in_the_autopsy_with_mutants() -> None:
    source = learn_autopsy.__file__
    assert source is not None
    assert provider_members_named(Path(source).read_text(encoding="utf-8")) == []
    assert provider_members_named("p = ProviderId.CLAUDE_CLI\n") == ["CLAUDE_CLI"]
    assert {model.__name__ for model in AUTOPSY_MODELS} >= {
        "BudgetDecision",
        "Pass1Record",
        "AutopsyJob",
        "AutopsyReview",
        "Voicer",
    }
    assert [name for model in AUTOPSY_MODELS for name in provider_defaults(model)] == []
    assert provider_defaults(PlantedDefaultProvider) == ["PlantedDefaultProvider.provider"]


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


class PlantedInner(LabModel):
    value: float


class PlantedNestedFloat(LabModel):
    text: str
    inner: PlantedInner


class PlantedLevel(IntEnum):
    LOW = 1
    HIGH = 2


class PlantedIntEnum(LabModel):
    text: str
    level: PlantedLevel


class PlantedLiteralNumber(LabModel):
    text: str
    level: Literal[1, 2]


STAT_PLANTED: tuple[type[BaseModel], ...] = (
    AiVerdict,
    Voicer,
    PlantedConfidence,
    PlantedGate,
    PlantedNeutralNumber,
    PlantedNestedFloat,
    PlantedIntEnum,
    PlantedLiteralNumber,
)


def statistic_control(check: Callable[[type[BaseModel]], None]) -> tuple[bool, ...]:
    return tuple(refused(check, model) for model in STAT_PLANTED)


STAT_GOLDEN = (False, False, True, True, True, True, True, True)


def mutant_names_only(model: type[BaseModel]) -> None:
    """Mutant: the statistic check reads names only, so a neutral number slips through."""
    found = structural_findings(
        model, types=frozenset(), fragments=("confidence", "gate", "stat", "p_value")
    )
    if found:
        raise TypeError(model.__name__)


def test_ai_verdict_has_no_statistic_or_gate_field_with_mutant() -> None:
    assert statistic_control(require_no_statistic) == STAT_GOLDEN
    assert statistic_control(mutant_names_only) != STAT_GOLDEN
    with pytest.raises(ValidationError, match="Extra inputs are not permitted"):
        AiVerdict.model_validate({**AI.model_dump(), "p_value": D("0.01")})
    with pytest.raises(ValidationError, match="printable ASCII"):
        AiVerdict.model_validate({**AI.model_dump(), "text": "café"})
    with pytest.raises(ValidationError, match="each AI cause occurs once"):
        AiVerdict.model_validate(
            {**AI.model_dump(), "contributing_causes": (CauseCode.LATE_ENTRY,)}
        )


# --- the structural walker: each feature has its own mutant ---------------------------------------


def walker_control() -> dict[str, bool]:
    """Which planted and real types each structural check refuses."""
    return {
        **{model.__name__: refused(require_outcome_blind, model) for model in BLIND_PLANTED},
        **{model.__name__: refused(require_no_statistic, model) for model in STAT_PLANTED},
    }


REAL_RECORDS = frozenset({"Pass1Input", "AiVerdict", "Voicer"})
WALKER_GOLDEN = {
    model.__name__: model.__name__ not in REAL_RECORDS for model in (*BLIND_PLANTED, *STAT_PLANTED)
}
R3_ORIGINS = (Union, UnionType, tuple, list, frozenset, set)
R3_NUMERIC_TYPES = frozenset({int, bool, Decimal, Fraction})


def matches_by_equality(leaf: type, types: frozenset[type]) -> bool:
    """Mutant (the round-3 match): a forbidden type matches only itself, never a subclass."""
    return leaf in types


def literal_member_itself(value: object) -> object:
    """Mutant (the round-3 Literal): the member is yielded, not its type, so nothing matches."""
    return value


def alias_unexpanded(alias: object) -> object:
    """Mutant: a ``type`` alias is not walked through its value."""
    return alias


def arguments_of_r3_origins(annotation: object) -> tuple[object, ...]:
    """Mutant (the round-3 walk): only unions, tuples, lists and sets; never dict or Mapping."""
    if get_origin(annotation) in R3_ORIGINS:
        return tuple(arg for arg in get_args(annotation) if arg is not Ellipsis)
    return ()


def fields_of_models_only(annotation: type) -> dict[str, object] | None:
    """Mutant (the round-3 records): only pydantic models are walked, no dataclass fields."""
    if issubclass(annotation, BaseModel):
        return {name: field.annotation for name, field in annotation.model_fields.items()}
    return None


WALKER_MUTANTS: tuple[tuple[str, object, frozenset[str]], ...] = (
    (
        "_matches",
        matches_by_equality,
        frozenset(
            {"PlantedNeutralNumber", "PlantedNestedFloat", "PlantedIntEnum", "PlantedLiteralNumber"}
        ),
    ),
    ("NUMERIC_TYPES", R3_NUMERIC_TYPES, frozenset({"PlantedNestedFloat"})),
    (
        "_literal_leaf",
        literal_member_itself,
        frozenset({"PlantedLiteralEnum", "PlantedLiteralNumber"}),
    ),
    ("_alias_value", alias_unexpanded, frozenset({"PlantedAlias"})),
    ("_type_arguments", arguments_of_r3_origins, frozenset({"PlantedDict"})),
    ("_record_fields", fields_of_models_only, frozenset({"PlantedDataclass"})),
)


def test_the_structural_walker_refuses_every_planted_type() -> None:
    assert walker_control() == WALKER_GOLDEN
    assert sum(WALKER_GOLDEN.values()) == len(WALKER_GOLDEN) - len(REAL_RECORDS)
    assert structural_findings(PlantedDict, types=frozenset({TradeOutcome}), fragments=()) == [
        "PlantedDict.by_leg: TradeOutcome"
    ]
    assert structural_findings(PlantedLiteralEnum, types=frozenset({LossClass}), fragments=()) == [
        "PlantedLiteralEnum.label: LossClass"
    ]
    assert structural_findings(PlantedNestedFloat, types=NUMERIC_TYPES, fragments=()) == [
        "PlantedNestedFloat.inner.value: float"
    ]
    assert structural_findings(PlantedIntEnum, types=NUMERIC_TYPES, fragments=()) == [
        "PlantedIntEnum.level: PlantedLevel"
    ]


@pytest.mark.parametrize(
    ("helper", "replacement", "flipped"),
    WALKER_MUTANTS,
    ids=[helper for helper, _, _ in WALKER_MUTANTS],
)
def test_each_walker_feature_has_its_own_mutant(
    helper: str, replacement: object, flipped: frozenset[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(learn_autopsy, helper, replacement)
    measured = walker_control()
    assert measured != WALKER_GOLDEN
    assert measured == {**WALKER_GOLDEN, **{name: not WALKER_GOLDEN[name] for name in flipped}}


def test_the_real_record_types_pass_their_structural_checks() -> None:
    require_outcome_blind(Pass1Input)
    require_no_statistic(AiVerdict)
    require_no_statistic(Voicer)
    require_no_verdict(AutopsySkipped)
    assert structural_findings(Pass1Input, types=frozenset({TradeOutcome}), fragments=()) == []
    assert structural_findings(PlantedOutcome, types=frozenset({TradeOutcome}), fragments=()) == [
        "PlantedOutcome.outcome: TradeOutcome"
    ]
