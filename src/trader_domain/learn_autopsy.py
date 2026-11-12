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

PLAN AMENDMENT 2026-10-15 ("each brain learns from its own mistakes"): the review records which
brains voiced the decision (``voiced_by``: role, provider and model, copied by code from the
trade's own TrainingExample.brains), so a brain's own wrong calls can reach its own SelfReview.
merge_review and revalidate_review take that TrainingExample itself and refuse one whose
TradeIdentity is not the reviewed job's selected identity, so another trade's voicers never do.

Selection fails closed: PLAN 4.1 runs the C1 autopsy and the LR-11 loss class (LE4) before the AI
pass, so a loss or an unknown result that arrives without its loss class is refused, never
silently left out of "every BAD_LOSS". A code verdict is one that LR-11 can produce: GOOD_LOSS
only beside a C1 report whose every check is clean.

The quota is per provider (PLAN 745 and 1620: at most 20 a day per provider), so both passes run
on the provider whose budget was granted: pass 1's reviewer and the pass 2 reviewer must name it.
The stored AutopsyReview carries its PASS2_ADMITTED job, so revalidating the row alone re-proves
the granted per-provider budget and pass 1 before pass 2, and that its hashes, code verdict and
reviewer belong to that job. Any brain_catalog.ProviderId may review: which providers answer as
TRADE_REVIEWER is a Phase 9 routing question, so no eligibility rule and no default provider is
set here.

Every model-validator rule of the code verdict, skip, pass 1, job and review records, every pass 2
check, the pass 1 checks of record_pass1 and the example checks of merge_review and
revalidate_review is one named ``_guard_*`` function, so a test can remove exactly one rule and
show that its own row turns from REFUSED to ACCEPTED (lesson 81). The other checks stay inline
and have their own refusal tests: the selection reason recompute, the AI text and cause rules, the
stage preconditions of start_autopsy, record_pass1, admit_pass2 and merge_review, and the review's
reviewer kind (the provider guard refuses a CODE or HUMAN reviewer too, because Proposer gives it
no provider).

Records are DATA. They publish, persist and authenticate nothing; an AI text never sets a gate
statistic, a prior, a cause the code measured as clean, a loss class or a voicer.
"""

import dataclasses
import hashlib
import numbers
from collections.abc import Iterator, Mapping
from enum import StrEnum
from fractions import Fraction
from typing import (
    Annotated,
    Final,
    Literal,
    Self,
    TypeAliasType,
    get_args,
    get_origin,
    get_type_hints,
)

from pydantic import BaseModel, Field, StrictBool, StrictInt, StrictStr, model_validator

from trader_domain.brain_catalog import ProviderId, Role
from trader_domain.brain_ids import ModelId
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
    RoleBrainRecord,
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
MAX_VOICERS: Final = len(Role)
"""A decision is voiced by at most one brain per role (TrainingExample: each role occurs once)."""
_PRINTABLE_LOW: Final = " "
_PRINTABLE_HIGH: Final = "~"

Count = Annotated[StrictInt, Field(ge=0, le=INT64_MAX)]


class AutopsyOrderError(ValueError):
    """A pass out of order: pass 2 without a stored pass 1, a foreign hash, or not later."""


class AutopsyBudgetError(ValueError):
    """A skip without a denied budget, or a review started without a granted budget."""


# --- structural checks: what a record type may never carry ---------------------------------------


def _alias_value(alias: TypeAliasType) -> object:
    """A PEP 695 ``type`` alias stands for its value."""
    return alias.__value__


def _literal_leaf(value: object) -> type:
    """A Literal member is checked by its own type: an enum member by its enum, ``1`` by int."""
    return type(value)


def _type_arguments(annotation: object) -> tuple[object, ...]:
    """The arguments of any generic: union members, item types, Mapping keys and values alike."""
    return tuple(arg for arg in get_args(annotation) if arg is not Ellipsis)


def _record_fields(annotation: type) -> Mapping[str, object] | None:
    """The field annotations of a record type (pydantic model, dataclass, NamedTuple), else None."""
    if issubclass(annotation, BaseModel):
        return {name: field.annotation for name, field in annotation.model_fields.items()}
    if dataclasses.is_dataclass(annotation) or (
        issubclass(annotation, tuple) and hasattr(annotation, "_fields")
    ):
        return get_type_hints(annotation, include_extras=True)
    return None


def _matches(leaf: type, types: frozenset[type]) -> bool:
    """A leaf matches a forbidden type or any subclass of one (an IntEnum is an int)."""
    return issubclass(leaf, tuple(types))


def _alias_leaves(
    alias: TypeAliasType, path: str, seen: set[object]
) -> Iterator[tuple[str, object]]:
    if alias not in seen:  # a recursive alias is walked once
        seen.add(alias)
        yield from _leaves(_alias_value(alias), path, seen)


def _leaves(annotation: object, path: str, seen: set[object]) -> Iterator[tuple[str, object]]:
    """Every (field path, leaf type) reachable from an annotation.

    A ``type`` alias is walked through its value, Annotated through its base type, a Literal by
    the type of each member, every other generic (unions, tuples, lists, sets, dicts, Mappings)
    through all of its arguments, and a record type is a leaf itself and is then walked field by
    field.
    """
    origin = get_origin(annotation)
    if isinstance(annotation, TypeAliasType):
        yield from _alias_leaves(annotation, path, seen)
    elif origin is Annotated:
        yield from _leaves(get_args(annotation)[0], path, seen)
    elif origin is Literal:
        for value in get_args(annotation):
            yield path, _literal_leaf(value)
    elif origin is not None:
        for arg in _type_arguments(annotation):
            yield from _leaves(arg, path, seen)
    else:
        yield path, annotation
        fields = _record_fields(annotation) if isinstance(annotation, type) else None
        if fields is not None and annotation not in seen:
            seen.add(annotation)
            for name, field_type in fields.items():
                yield from _leaves(field_type, f"{path}.{name}", seen)


def structural_findings(
    model: type[BaseModel], *, types: frozenset[type], fragments: tuple[str, ...]
) -> list[str]:
    """Paths of ``model`` that reach a forbidden type or whose field name holds a fragment."""
    found: list[str] = []
    for path, leaf in _leaves(model, model.__name__, set()):
        if isinstance(leaf, type) and _matches(leaf, types):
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
NUMERIC_TYPES: Final[frozenset[type]] = frozenset({numbers.Number})
"""An AI verdict carries no number: every statistic is code-computed. numbers.Number covers every
number type by subclass: int, bool, IntEnum, Decimal, Fraction and the binary and complex ones."""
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

    @model_validator(mode="after")
    def _lr11(self) -> Self:
        _guard_code_good_loss_is_clean(self)
        return self


def _guard_code_good_loss_is_clean(code: CodeVerdict) -> None:
    """learn_records.loss_class (LR-11) returns GOOD_LOSS only when C1Report.all_clean holds."""
    if code.loss_class is LossClass.GOOD_LOSS and not code.c1.all_clean:
        raise ValueError("a code GOOD_LOSS has every C1 check clean (LR-11)")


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
        # _guard_job_stage has refused a pass 2 without a stored pass 1 before this point.
        if self.pass1 is not None:
            _guard_job_pass1_of_trade(self, self.pass1)
            _guard_job_pass1_on_budget_provider(self, self.pass1)
            _guard_job_pass1_after_budget(self, self.pass1)
            if self.pass2 is not None:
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
    when every C1 check is clean, so the claim is refuted by a code BAD_LOSS and by a measured
    non-loss (loss_class None). The C1 clause (a check that is TRUE or UNKNOWN) is defence in
    depth: _guard_code_good_loss_is_clean already refuses a GOOD_LOSS beside such a check. The
    other non-C1 codes (TREND_REVERSAL, ABNORMAL_VOLATILITY, UNKNOWN) name nothing the code
    measures and stay advisory.
    """
    if cause is not CauseCode.NORMAL_LOSS:
        return False
    return not measured.c1.all_clean or measured.loss_class is not LossClass.GOOD_LOSS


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


class Voicer(LabModel):
    """One brain that voiced the decision: the role it answered in, its provider and its model.

    Copied by code from one RoleBrainRecord of the trade's TrainingExample.brains (voicers_of);
    it holds no AI-supplied value and no number. LE11 routes the brain's own wrong calls to its
    own SelfReview by this triple (PLAN AMENDMENT 2026-10-15).
    """

    role: Role
    provider: ProviderId
    model: ModelId


def voicers_of(brains: tuple[RoleBrainRecord, ...]) -> tuple[Voicer, ...]:
    """The voicers of a decision, in the order of the trade's TrainingExample.brains."""
    checked = tuple(RoleBrainRecord.model_validate(record) for record in brains)
    return tuple(
        Voicer(role=record.role, provider=record.provider, model=record.model) for record in checked
    )


class AutopsyReview(LabModel):
    """The merged autopsy, bound to the PASS2_ADMITTED job it reviews.

    Revalidating a stored row revalidates its job (granted per-provider budget, pass 1 stored on
    that provider before pass 2) and rechecks that the hashes, the code verdict, the trade and the
    reviewer's provider are that job's, and that the merged claims are merge_claims of its own
    code and AI. ``voiced_by`` names the brains that voiced the decision; merge_review copies it
    from the reviewed trade's own TrainingExample and revalidate_review rechecks it beside that
    example, whose identity must be the job's selected trade identity.
    """

    trade_id: Ref
    role: Literal["TRADE_REVIEWER"] = "TRADE_REVIEWER"
    job: AutopsyJob
    pass1_hash: Sha256Hex
    pass2_hash: Sha256Hex
    reviewer: Proposer
    code: CodeVerdict
    ai: AiVerdict
    merged: MergedClaims
    voiced_by: Annotated[tuple[Voicer, ...], Field(max_length=MAX_VOICERS)]

    @model_validator(mode="after")
    def _bound(self) -> Self:
        if self.reviewer.kind != "AI":
            raise ValueError("the reviewer is the TRADE_REVIEWER brain")
        _guard_review_job_admitted(self)
        _guard_review_trade_of_job(self)
        _guard_review_pass1_hash(self)
        _guard_review_pass2_hash(self)
        _guard_review_code_of_pass2(self)
        _guard_review_on_budget_provider(self)
        _guard_review_merged_recomputed(self)
        _guard_review_voiced_by_someone(self)
        _guard_review_voiced_by_roles_once(self)
        return self


# The pass checks below skip a missing pass: _guard_review_job_admitted refuses that job first.


def _guard_review_job_admitted(review: AutopsyReview) -> None:
    if review.job.stage is not AutopsyStage.PASS2_ADMITTED:
        raise AutopsyOrderError("a review belongs to a job whose pass 2 was admitted")


def _guard_review_trade_of_job(review: AutopsyReview) -> None:
    if review.trade_id != review.job.selection.identity.trade_id:
        raise ValueError("the review belongs to its job's trade")


def _guard_review_pass1_hash(review: AutopsyReview) -> None:
    stored = review.job.pass1
    if stored is not None and review.pass1_hash != stored.digest():
        raise AutopsyOrderError("the review holds its job's stored pass 1 hash")


def _guard_review_pass2_hash(review: AutopsyReview) -> None:
    reveal = review.job.pass2
    if reveal is not None and review.pass2_hash != reveal.digest():
        raise AutopsyOrderError("the review holds its job's admitted pass 2 hash")


def _guard_review_code_of_pass2(review: AutopsyReview) -> None:
    reveal = review.job.pass2
    if reveal is not None and review.code != reveal.code:
        raise ValueError("the review merges the code verdict its pass 2 revealed")


def _guard_review_on_budget_provider(review: AutopsyReview) -> None:
    """Pass 2 spends the same per-provider budget as pass 1 (the job binds pass 1 to it)."""
    if review.reviewer.provider != review.job.budget.provider:
        raise AutopsyBudgetError("pass 2 runs on the provider whose budget was granted")


def _guard_review_merged_recomputed(review: AutopsyReview) -> None:
    if review.merged != merge_claims(review.code, review.ai):
        raise ValueError("the code verdict overrides the AI; merged claims are recomputed")


def _guard_review_voiced_by_someone(review: AutopsyReview) -> None:
    if not review.voiced_by:
        raise ValueError("the review records the brains that voiced the decision")


def _guard_review_voiced_by_roles_once(review: AutopsyReview) -> None:
    roles = tuple(voicer.role for voicer in review.voiced_by)
    if len(set(roles)) != len(roles):
        raise ValueError("each role voiced the decision once")


def _guard_review_example_of_trade(review: AutopsyReview, example: TrainingExample) -> None:
    """The example is the reviewed trade's own: its whole TradeIdentity is the job's selection's,
    so another trade's voicers never reach this trade's review (PLAN AMENDMENT 2026-10-15)."""
    if example.identity != review.job.selection.identity:
        raise ValueError("the training example belongs to the reviewed trade")


def _guard_review_voiced_by_example(review: AutopsyReview, example: tuple[Voicer, ...]) -> None:
    if review.voiced_by != example:
        raise ValueError("voiced_by is exactly the brains of the trade's own training example")


def merge_review(
    job: AutopsyJob,
    ai: AiVerdict,
    reviewer: Proposer,
    example: TrainingExample,
) -> AutopsyReview:
    """The review of an admitted job; ``example`` is the reviewed trade's own TrainingExample.

    ``voiced_by`` is copied by code from ``example.brains``, and the example's identity must be
    the job's selected trade identity, so a foreign trade's brains are refused.
    """
    current = AutopsyJob.model_validate(job)
    who = Proposer.model_validate(reviewer)
    trained = TrainingExample.model_validate(example)
    if (
        current.stage is not AutopsyStage.PASS2_ADMITTED
        or current.pass1 is None
        or current.pass2 is None
    ):
        raise AutopsyOrderError("a review merges only after pass 2 was admitted")
    review = AutopsyReview(
        trade_id=current.selection.identity.trade_id,
        job=current,
        pass1_hash=current.pass1.digest(),
        pass2_hash=current.pass2.digest(),
        reviewer=who,
        code=current.pass2.code,
        ai=ai,
        merged=merge_claims(current.pass2.code, ai),
        voiced_by=voicers_of(trained.brains),
    )
    _guard_review_example_of_trade(review, trained)
    return review


def revalidate_review(review: AutopsyReview, example: TrainingExample) -> AutopsyReview:
    """A stored review read back beside its trade's TrainingExample.

    The model guards re-prove the job, passes, provider and merge; this adds that the example is
    the reviewed trade's own (its identity is the job's selected identity) and that ``voiced_by``
    names exactly that example's brains, so no wrong call reaches another brain's SelfReview.
    """
    stored = AutopsyReview.model_validate(review)
    trained = TrainingExample.model_validate(example)
    _guard_review_example_of_trade(stored, trained)
    _guard_review_voiced_by_example(stored, voicers_of(trained.brains))
    return stored
