"""LE11 AI autopsy policy (TRADE_REVIEWER): selection, two passes, budget skip, code override (L0).

Learning PLAN LE11 "AI autopsy (TRADE_REVIEWER)":
    * outcome-blind pass 1 is stored before pass 2 sees the result;
    * run for every BAD_LOSS, every win >= 1R, and a 20% sample of other wins;
    * lowest quota priority; SKIPPED_BUDGET is recorded and never fabricated;
    * a code verdict overrides the AI.

Everything here is a deterministic function of caller-supplied facts and caller-owned policy
values (``learn.autopsy.win_sample`` and ``learn.autopsy.ai_max_per_day`` are passed in, never
defaulted here): no clock, entropy, storage, table or brain call. The win sample is a SHA-256
bucket of the trade identity's canonical bytes, so the same trade is always in or out of the
sample at the same rate; nothing draws a random number.

Selection fails closed: PLAN 4.1 runs the C1 autopsy and the LR-11 loss class (LE4) before the AI
pass, so a loss or an unknown result that arrives without its loss class is refused, never
silently left out of "every BAD_LOSS".

The quota is per provider (PLAN 745 and 1620: at most 20 a day per provider), so both passes run
on the provider whose budget was granted: pass 1's reviewer and the pass 2 reviewer must name it.

Every rule is one named guard function, so a test can remove exactly one rule and show that its
own control turns RED (lesson 81).

Records are DATA. They publish, persist and authenticate nothing; an AI text never sets a gate
statistic, a prior, a cause the code measured as clean, or a loss class.
"""

import hashlib
from collections.abc import Iterator
from decimal import Decimal
from enum import StrEnum
from fractions import Fraction
from types import UnionType
from typing import Annotated, Final, Literal, Self, Union, get_args, get_origin

from pydantic import BaseModel, Field, StrictBool, StrictInt, StrictStr, model_validator

from trader_domain.brain_catalog import ProviderId
from trader_domain.lab_vocab import INT64_MAX, LabModel, Nanoseconds, Ref
from trader_domain.learn_adapt import Proposer
from trader_domain.learn_records import (
    C1_CODES,
    C1Facts,
    C1Report,
    CashEvent,
    CauseCheck,
    CauseCode,
    ExecutionRecord,
    ExitLeg,
    FrozenContext,
    FrozenPlan,
    LearningRecordDecimal,
    LossClass,
    Share,
    Shortfall,
    ShortfallInput,
    TradeIdentity,
    TradeOutcome,
    TradePath,
    TradeTiming,
    TrainingExample,
)
from trader_domain.manage_vocab import Truth
from trader_domain.risk_records import Sha256Hex

REVIEWER_ROLE: Final = "TRADE_REVIEWER"
"""PLAN LE11 / 367: the brain episode kind that writes the AI autopsy."""
AUTOPSY_QUOTA_PRIORITY: Final = "LOWEST"
"""PLAN LE11 and 1620: the AI autopsy runs at the lowest quota priority."""
WIN_FULL_REVIEW_R: Final = 1
"""PLAN LE11: every win of at least 1R is reviewed."""
WIN_SAMPLE_DOMAIN: Final = b"trader.learn.autopsy.win_sample.v1\n"
"""Domain separation for the win-sample bucket; changing it re-buckets every trade."""
_BUCKET_SPACE: Final = 1 << 256
MAX_EVIDENCE_REFS: Final = 64
"""Engineering bound for the decision-time evidence references of one pass 1 input."""
MAX_AI_TEXT_CHARS: Final = 2000
"""Engineering bound for one AI autopsy text (DATA, printable ASCII)."""
MAX_AI_CAUSES: Final = len(CauseCode)
_PRINTABLE_LOW: Final = " "
_PRINTABLE_HIGH: Final = "~"

Count = Annotated[StrictInt, Field(ge=0, le=INT64_MAX)]


class AutopsyOrderError(ValueError):
    """A pass out of order: pass 2 without a stored pass 1, a foreign hash, or not later."""


class AutopsyBudgetError(ValueError):
    """A skip without a denied budget, or a review started without a granted budget."""


# --- structural checks: what a record type may never carry ---------------------------------------


def _leaves(annotation: object, path: str, seen: set[type]) -> Iterator[tuple[str, object]]:
    """Every (field path, leaf type or literal value) reachable from an annotation."""
    origin = get_origin(annotation)
    if origin is Annotated:
        yield from _leaves(get_args(annotation)[0], path, seen)
    elif origin is Literal:
        for value in get_args(annotation):
            yield path, value
    elif origin in (Union, UnionType, tuple, list, frozenset, set):
        for arg in get_args(annotation):
            if arg is not Ellipsis:
                yield from _leaves(arg, path, seen)
    elif isinstance(annotation, type) and issubclass(annotation, BaseModel):
        yield path, annotation
        if annotation not in seen:
            seen.add(annotation)
            for name, field in annotation.model_fields.items():
                yield from _leaves(field.annotation, f"{path}.{name}", seen)
    else:
        yield path, annotation


def structural_findings(
    model: type[BaseModel], *, types: frozenset[type], fragments: tuple[str, ...]
) -> list[str]:
    """Paths of ``model`` that reach a forbidden type or whose field name holds a fragment."""
    found: list[str] = []
    for path, leaf in _leaves(model, model.__name__, set()):
        if isinstance(leaf, type) and leaf in types:
            found.append(f"{path}: {leaf.__name__}")
        name = path.rsplit(".", 1)[-1].lower()
        if path != model.__name__ and any(fragment in name for fragment in fragments):
            found.append(f"{path}: name")
    return sorted(set(found))


OUTCOME_TYPES: Final[frozenset[type]] = frozenset(
    {
        TrainingExample,
        TradeOutcome,
        TradePath,
        TradeTiming,
        FrozenContext,
        ExecutionRecord,
        ShortfallInput,
        Shortfall,
        ExitLeg,
        CashEvent,
        LossClass,
        CauseCode,
        CauseCheck,
        C1Report,
        C1Facts,
    }
)
"""Types that carry or reveal the result (exit timing, fills, PnL, path, causes, loss class)."""
OUTCOME_FRAGMENTS: Final = (
    "outcome",
    "pnl",
    "realised",
    "realized",
    "loss",
    "exit",
    "mfe",
    "mae",
    "shortfall",
    "result",
    "settle",
    "cause",
    "verdict",
    "net_r",
    "gross_r",
    "barrier",
)
NUMERIC_TYPES: Final[frozenset[type]] = frozenset({int, bool, Decimal, Fraction})
"""An AI verdict carries no number: every statistic is code-computed."""
STATISTIC_FRAGMENTS: Final = (
    "stat",
    "p_value",
    "pvalue",
    "lcb",
    "ucb",
    "alpha",
    "gate",
    "prior",
    "weight",
    "n_eff",
    "threshold",
    "limit",
    "e_value",
    "score",
    "interval",
    "mean",
    "sigma",
    "confidence",
    "prob",
)
VERDICT_FRAGMENTS: Final = ("verdict", "cause", "loss_class", "text", "review", "lesson")


def _require(model: type[BaseModel], *, types: frozenset[type], fragments: tuple[str, ...]) -> None:
    found = structural_findings(model, types=types, fragments=fragments)
    if found:
        raise TypeError(f"{model.__name__} carries forbidden fields: {found}")


def require_outcome_blind(model: type[BaseModel]) -> None:
    """PLAN LE11: pass 1 never sees the result, checked on the type, not on a value."""
    _require(model, types=OUTCOME_TYPES, fragments=OUTCOME_FRAGMENTS)


def require_no_statistic(model: type[BaseModel]) -> None:
    """PLAN LE11 Must NOT: the AI supplies no number, statistic, gate field or prior."""
    _require(model, types=NUMERIC_TYPES, fragments=STATISTIC_FRAGMENTS)


def require_no_verdict(model: type[BaseModel]) -> None:
    """SKIPPED_BUDGET is a row without any verdict; it never stands in for a review."""
    _require(
        model,
        types=frozenset({CauseCode, LossClass, C1Report, CauseCheck}),
        fragments=VERDICT_FRAGMENTS,
    )


# --- (1) selection --------------------------------------------------------------------------------


class SelectionReason(StrEnum):
    BAD_LOSS = "BAD_LOSS"
    WIN_AT_LEAST_1R = "WIN_AT_LEAST_1R"
    SAMPLED_WIN = "SAMPLED_WIN"
    UNSAMPLED_WIN = "UNSAMPLED_WIN"
    GOOD_LOSS = "GOOD_LOSS"
    FLAT = "FLAT"


SELECTED_REASONS: Final = frozenset(
    {SelectionReason.BAD_LOSS, SelectionReason.WIN_AT_LEAST_1R, SelectionReason.SAMPLED_WIN}
)


def win_sample_bucket(identity: TradeIdentity) -> Fraction:
    """The trade's fixed point in [0, 1): sha256(domain || canonical identity) / 2**256."""
    checked = TradeIdentity.model_validate(identity)
    digest = hashlib.sha256(WIN_SAMPLE_DOMAIN + checked.canonical_bytes()).digest()
    return Fraction(int.from_bytes(digest, "big"), _BUCKET_SPACE)


def in_win_sample(identity: TradeIdentity, rate: Fraction) -> bool:
    """Rate 0 samples nothing, rate 1 samples every trade; strictly below the rate is inside."""
    if not 0 <= rate <= 1:
        raise ValueError("a sample rate is a share in [0, 1]")
    return win_sample_bucket(identity) < rate


def _reason(
    identity: TradeIdentity,
    realised_r: Fraction | None,
    loss: LossClass | None,
    rate: Fraction,
) -> SelectionReason:
    if loss is not None and realised_r is not None and realised_r > 0:
        raise ValueError("a loss class names a loss, never a positive result")
    if loss is not None:
        return SelectionReason(loss.value)
    # PLAN 4.1: LE4 classes every loss (LR-11 returns GOOD or BAD) before the AI pass; a loss or
    # an unknown result without that class is a broken pipeline and is refused, never dropped.
    if realised_r is None:
        raise ValueError("an unknown result reaches the autopsy only with its LR-11 loss class")
    if realised_r < 0:
        raise ValueError("a loss reaches the autopsy only with its LR-11 loss class")
    if realised_r >= WIN_FULL_REVIEW_R:
        reason = SelectionReason.WIN_AT_LEAST_1R
    elif realised_r > 0:
        sampled = in_win_sample(identity, rate)
        reason = SelectionReason.SAMPLED_WIN if sampled else SelectionReason.UNSAMPLED_WIN
    else:
        reason = SelectionReason.FLAT
    return reason


class AutopsySelection(LabModel):
    """Which trade is reviewed and why; the reason is recomputed from its own facts."""

    identity: TradeIdentity
    realised_r: LearningRecordDecimal | None
    loss_class: LossClass | None
    win_sample_rate: Share
    reason: SelectionReason

    @model_validator(mode="after")
    def _derived(self) -> Self:
        realised = None if self.realised_r is None else Fraction(self.realised_r)
        expected = _reason(self.identity, realised, self.loss_class, Fraction(self.win_sample_rate))
        if self.reason is not expected:
            raise ValueError("the selection reason is the policy's, never a supplied one")
        return self

    @property
    def selected(self) -> bool:
        return self.reason in SELECTED_REASONS


def select_for_autopsy(
    identity: TradeIdentity,
    *,
    realised_r: LearningRecordDecimal | None,
    loss_class: LossClass | None,
    win_sample_rate: Share,
) -> AutopsySelection:
    """PLAN LE11: every BAD_LOSS, every win >= 1R, a caller-owned share of the other wins."""
    realised = None if realised_r is None else Fraction(realised_r)
    reason = _reason(
        TradeIdentity.model_validate(identity), realised, loss_class, Fraction(win_sample_rate)
    )
    return AutopsySelection(
        identity=identity,
        realised_r=realised_r,
        loss_class=loss_class,
        win_sample_rate=win_sample_rate,
        reason=reason,
    )


# --- (3) budget -----------------------------------------------------------------------------------


class BudgetDecision(LabModel):
    """One quota answer for one autopsy at the lowest priority; granted below the daily cap."""

    trade_id: Ref
    provider: ProviderId
    priority: Literal["LOWEST"]
    used_today: Count
    max_per_day: Count
    decided_ns: Nanoseconds

    @property
    def granted(self) -> bool:
        return self.used_today < self.max_per_day


class AutopsySkipped(LabModel):
    """SKIPPED_BUDGET: recorded and typed, without any verdict field; never a fabricated review."""

    kind: Literal["SKIPPED_BUDGET"] = "SKIPPED_BUDGET"
    trade_id: Ref
    selection_reason: SelectionReason
    budget: BudgetDecision

    @model_validator(mode="after")
    def _denied(self) -> Self:
        _guard_skip_budget_denied(self)
        _guard_skip_budget_of_trade(self)
        _guard_skip_selected(self)
        return self


def _guard_skip_budget_denied(skip: AutopsySkipped) -> None:
    if skip.budget.granted:
        raise AutopsyBudgetError("a skip records a denied budget, never a granted one")


def _guard_skip_budget_of_trade(skip: AutopsySkipped) -> None:
    if skip.budget.trade_id != skip.trade_id:
        raise ValueError("the budget answer belongs to the skipped trade")


def _guard_skip_selected(skip: AutopsySkipped) -> None:
    if skip.selection_reason not in SELECTED_REASONS:
        raise ValueError("only a selected trade can be skipped for budget")


# --- (2) the two passes ---------------------------------------------------------------------------


class Pass1Input(LabModel):
    """Outcome-blind: decision-time facts only; require_outcome_blind checks this type."""

    identity: TradeIdentity
    plan: FrozenPlan
    pack_hash: Sha256Hex
    evidence_refs: Annotated[tuple[Ref, ...], Field(max_length=MAX_EVIDENCE_REFS)]
    decision_ns: Nanoseconds


class Pass1Record(LabModel):
    """The stored pass 1 answer: its input digest, answer hash and storage time."""

    trade_id: Ref
    input_digest: Sha256Hex
    reviewer: Proposer
    answer_ref: Ref
    answer_hash: Sha256Hex
    stored_ns: Nanoseconds

    @model_validator(mode="after")
    def _ai(self) -> Self:
        _guard_pass1_by_ai(self)
        return self


def _guard_pass1_by_ai(record: Pass1Record) -> None:
    if record.reviewer.kind != "AI":
        raise ValueError("pass 1 is the TRADE_REVIEWER brain's answer")


class CodeVerdict(LabModel):
    """The measured code result: C1 checks and the LR-11 loss class (None for a non-loss)."""

    c1: C1Report
    loss_class: LossClass | None


class Pass2Request(LabModel):
    """The result reveal, bound to the stored pass 1 by its hash and strictly later in time."""

    trade_id: Ref
    pass1_hash: Sha256Hex
    requested_ns: Nanoseconds
    realised_r: LearningRecordDecimal | None
    code: CodeVerdict


class AutopsyStage(StrEnum):
    BUDGETED = "BUDGETED"
    PASS1_STORED = "PASS1_STORED"
    PASS2_ADMITTED = "PASS2_ADMITTED"


def _guard_pass2_same_trade(pass1: Pass1Record, pass2: Pass2Request) -> None:
    if pass2.trade_id != pass1.trade_id:
        raise AutopsyOrderError("pass 2 belongs to the same trade as pass 1")


def _guard_pass2_holds_hash(pass1: Pass1Record, pass2: Pass2Request) -> None:
    if pass2.pass1_hash != pass1.digest():
        raise AutopsyOrderError("pass 2 holds the stored pass 1 hash")


def _guard_pass2_later(pass1: Pass1Record, pass2: Pass2Request) -> None:
    if pass2.requested_ns <= pass1.stored_ns:
        raise AutopsyOrderError("pass 2 is strictly later than the stored pass 1")


def _guard_pass2_loss_class(selection: AutopsySelection, pass2: Pass2Request) -> None:
    if pass2.code.loss_class != selection.loss_class:
        raise ValueError("pass 2 reveals the selected trade's own loss class")


def _guard_pass2_realised_r(selection: AutopsySelection, pass2: Pass2Request) -> None:
    if pass2.realised_r != selection.realised_r:
        raise ValueError("pass 2 reveals the selected trade's own realised R")


def _check_pass2(selection: AutopsySelection, pass1: Pass1Record, pass2: Pass2Request) -> None:
    _guard_pass2_same_trade(pass1, pass2)
    _guard_pass2_holds_hash(pass1, pass2)
    _guard_pass2_later(pass1, pass2)
    _guard_pass2_loss_class(selection, pass2)
    _guard_pass2_realised_r(selection, pass2)


class AutopsyJob(LabModel):
    selection: AutopsySelection
    budget: BudgetDecision
    stage: AutopsyStage
    pass1: Pass1Record | None
    pass2: Pass2Request | None

    @model_validator(mode="after")
    def _ordered(self) -> Self:
        _guard_job_selected(self)
        _guard_job_budget_granted(self)
        _guard_job_budget_of_trade(self)
        _guard_job_stage(self)
        if self.pass1 is not None:
            _guard_job_pass1_of_trade(self, self.pass1)
            _guard_job_pass1_on_budget_provider(self, self.pass1)
            _guard_job_pass1_after_budget(self, self.pass1)
        if self.pass2 is not None:
            if self.pass1 is None:
                raise AutopsyOrderError("pass 2 never precedes a stored pass 1")
            _check_pass2(self.selection, self.pass1, self.pass2)
        return self


def _guard_job_selected(job: AutopsyJob) -> None:
    if not job.selection.selected:
        raise ValueError("only a selected trade is reviewed")


def _guard_job_budget_granted(job: AutopsyJob) -> None:
    if not job.budget.granted:
        raise AutopsyBudgetError("a review runs only on a granted budget")


def _guard_job_budget_of_trade(job: AutopsyJob) -> None:
    if job.budget.trade_id != job.selection.identity.trade_id:
        raise AutopsyBudgetError("a review runs only on its own trade's budget")


def _guard_job_stage(job: AutopsyJob) -> None:
    expected = {
        AutopsyStage.BUDGETED: (False, False),
        AutopsyStage.PASS1_STORED: (True, False),
        AutopsyStage.PASS2_ADMITTED: (True, True),
    }[job.stage]
    if (job.pass1 is not None, job.pass2 is not None) != expected:
        raise AutopsyOrderError("the stage names exactly the passes already stored")


def _guard_job_pass1_of_trade(job: AutopsyJob, pass1: Pass1Record) -> None:
    if pass1.trade_id != job.selection.identity.trade_id:
        raise ValueError("pass 1 belongs to the selected trade")


def _guard_job_pass1_on_budget_provider(job: AutopsyJob, pass1: Pass1Record) -> None:
    """PLAN 745 / 1620: the daily cap is per provider, so pass 1 runs on the budgeted provider."""
    if pass1.reviewer.provider != job.budget.provider:
        raise AutopsyBudgetError("pass 1 runs on the provider whose budget was granted")


def _guard_job_pass1_after_budget(job: AutopsyJob, pass1: Pass1Record) -> None:
    if pass1.stored_ns < job.budget.decided_ns:
        raise AutopsyOrderError("pass 1 is stored after its budget was granted")


def start_autopsy(
    selection: AutopsySelection, budget: BudgetDecision
) -> AutopsyJob | AutopsySkipped:
    """A granted budget opens the job; a denied one records SKIPPED_BUDGET and nothing else."""
    chosen = AutopsySelection.model_validate(selection)
    answer = BudgetDecision.model_validate(budget)
    if not chosen.selected:
        raise ValueError("an unselected trade is never reviewed or skipped")
    if not answer.granted:
        return AutopsySkipped(
            trade_id=chosen.identity.trade_id, selection_reason=chosen.reason, budget=answer
        )
    return AutopsyJob(
        selection=chosen, budget=answer, stage=AutopsyStage.BUDGETED, pass1=None, pass2=None
    )


def record_pass1(job: AutopsyJob, pass1_input: Pass1Input, record: Pass1Record) -> AutopsyJob:
    current = AutopsyJob.model_validate(job)
    blind = Pass1Input.model_validate(pass1_input)
    stored = Pass1Record.model_validate(record)
    if current.stage is not AutopsyStage.BUDGETED:
        raise AutopsyOrderError("pass 1 is stored once, first")
    _guard_record_pass1_identity(current, blind)
    _guard_record_pass1_binds_input(blind, stored)
    return AutopsyJob(
        selection=current.selection,
        budget=current.budget,
        stage=AutopsyStage.PASS1_STORED,
        pass1=stored,
        pass2=None,
    )


def _guard_record_pass1_identity(job: AutopsyJob, blind: Pass1Input) -> None:
    if blind.identity != job.selection.identity:
        raise ValueError("pass 1 reviews the selected trade")


def _guard_record_pass1_binds_input(blind: Pass1Input, stored: Pass1Record) -> None:
    if stored.input_digest != blind.digest():
        raise ValueError("the pass 1 record binds its outcome-blind input")


def admit_pass2(job: AutopsyJob, request: Pass2Request) -> AutopsyJob:
    current = AutopsyJob.model_validate(job)
    reveal = Pass2Request.model_validate(request)
    if current.stage is not AutopsyStage.PASS1_STORED or current.pass1 is None:
        raise AutopsyOrderError("pass 2 is admitted only after a stored pass 1")
    _check_pass2(current.selection, current.pass1, reveal)
    return AutopsyJob(
        selection=current.selection,
        budget=current.budget,
        stage=AutopsyStage.PASS2_ADMITTED,
        pass1=current.pass1,
        pass2=reveal,
    )


# --- (4) merge: the code verdict overrides the AI -------------------------------------------------


def _ai_text(value: str) -> str:
    if any(not _PRINTABLE_LOW <= char <= _PRINTABLE_HIGH for char in value):
        raise ValueError("AI autopsy text is printable ASCII")
    return value


class AiVerdict(LabModel):
    """The pass 2 answer: categorical claims and DATA text only; no number of any kind."""

    primary_cause: CauseCode
    contributing_causes: Annotated[tuple[CauseCode, ...], Field(max_length=MAX_AI_CAUSES)]
    loss_class: LossClass | None
    text: Annotated[StrictStr, Field(min_length=1, max_length=MAX_AI_TEXT_CHARS)]

    @model_validator(mode="after")
    def _claims(self) -> Self:
        _ai_text(self.text)
        claimed = (self.primary_cause, *self.contributing_causes)
        if len(set(claimed)) != len(claimed):
            raise ValueError("each AI cause occurs once")
        return self


class MergedClaims(LabModel):
    loss_class: LossClass | None
    code_causes: tuple[CauseCode, ...]
    confirmed_ai_causes: tuple[CauseCode, ...]
    overridden_ai_causes: tuple[CauseCode, ...]
    advisory_ai_causes: tuple[CauseCode, ...]
    ai_loss_class_overridden: StrictBool


def _refuted_by_code(cause: CauseCode, measured: CodeVerdict) -> bool:
    """An AI cause outside C1 that the code verdict contradicts.

    NORMAL_LOSS claims a benign loss. LR-11 (learn_records.loss_class) classes a loss GOOD only
    when every C1 check is clean, so the claim is refuted by a code BAD_LOSS, by any C1 incident,
    and by a measured non-loss (loss_class None). The other non-C1 codes (TREND_REVERSAL,
    ABNORMAL_VOLATILITY, UNKNOWN) name nothing the code measures and stay advisory.
    """
    if cause is not CauseCode.NORMAL_LOSS:
        return False
    incident = any(check.incident is Truth.TRUE for check in measured.c1.checks)
    return incident or measured.loss_class is not LossClass.GOOD_LOSS


def merge_claims(code: CodeVerdict, ai: AiVerdict) -> MergedClaims:
    """Code TRUE causes and the code loss class are final; an AI cause the code measured FALSE or
    otherwise contradicts (NORMAL_LOSS against a BAD_LOSS, a C1 incident or a non-loss) is
    overridden; an AI cause the code could not measure (UNKNOWN or outside C1) stays advisory."""
    measured = CodeVerdict.model_validate(code)
    answer = AiVerdict.model_validate(ai)
    by_cause = {check.cause: check.incident for check in measured.c1.checks}
    code_causes = tuple(cause for cause in C1_CODES if by_cause[cause] is Truth.TRUE)
    claimed = (answer.primary_cause, *answer.contributing_causes)
    refuted = frozenset(c for c in claimed if _refuted_by_code(c, measured))
    confirmed = tuple(c for c in claimed if by_cause.get(c) is Truth.TRUE)
    overridden = tuple(c for c in claimed if by_cause.get(c) is Truth.FALSE or c in refuted)
    advisory = tuple(
        c for c in claimed if by_cause.get(c) in (None, Truth.UNKNOWN) and c not in refuted
    )
    return MergedClaims(
        loss_class=measured.loss_class,
        code_causes=code_causes,
        confirmed_ai_causes=confirmed,
        overridden_ai_causes=overridden,
        advisory_ai_causes=advisory,
        ai_loss_class_overridden=answer.loss_class != measured.loss_class,
    )


class AutopsyReview(LabModel):
    """The merged autopsy; every derived field equals merge_claims of its own code and AI."""

    trade_id: Ref
    role: Literal["TRADE_REVIEWER"] = "TRADE_REVIEWER"
    pass1_hash: Sha256Hex
    pass2_hash: Sha256Hex
    reviewer: Proposer
    code: CodeVerdict
    ai: AiVerdict
    merged: MergedClaims

    @model_validator(mode="after")
    def _code_wins(self) -> Self:
        if self.reviewer.kind != "AI":
            raise ValueError("the reviewer is the TRADE_REVIEWER brain")
        if self.merged != merge_claims(self.code, self.ai):
            raise ValueError("the code verdict overrides the AI; merged claims are recomputed")
        return self


def merge_review(job: AutopsyJob, ai: AiVerdict, reviewer: Proposer) -> AutopsyReview:
    current = AutopsyJob.model_validate(job)
    who = Proposer.model_validate(reviewer)
    if (
        current.stage is not AutopsyStage.PASS2_ADMITTED
        or current.pass1 is None
        or current.pass2 is None
    ):
        raise AutopsyOrderError("a review merges only after pass 2 was admitted")
    _guard_review_on_budget_provider(current, who)
    return AutopsyReview(
        trade_id=current.selection.identity.trade_id,
        pass1_hash=current.pass1.digest(),
        pass2_hash=current.pass2.digest(),
        reviewer=who,
        code=current.pass2.code,
        ai=ai,
        merged=merge_claims(current.pass2.code, ai),
    )


def _guard_review_on_budget_provider(job: AutopsyJob, reviewer: Proposer) -> None:
    """Pass 2 spends the same per-provider budget as pass 1 (the job binds pass 1 to it)."""
    if reviewer.provider != job.budget.provider:
        raise AutopsyBudgetError("pass 2 runs on the provider whose budget was granted")
