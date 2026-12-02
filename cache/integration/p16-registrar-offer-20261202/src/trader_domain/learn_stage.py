"""LE10 part 3: S0 pre-registration, the replay screen and the S0-S4 stage ladder (pure L0).

Learning PLAN 5.5 (stages table) and LE10 ("Pre-registration is hashed before the window
opens", "No stage skip", "Unpaired evidence is refused", LM18, LM19). Everything here is a
deterministic function of caller-supplied DATA and a caller-owned policy: no clock, entropy,
I/O, storage, configuration default or trader import. A stage state or verdict is DATA; it
publishes, persists and authenticates nothing. Core (ChangeGate) must still bind the real trial
ledger, journal order, evidence source and the actual backtest result file before any effect.

Fail closed: a missing measurement (None) never passes, every step needs the previous stage's
passed verdict bound to the SAME pre-registration hash, pairing key, policy hash and registered
variant the state tracks, no stage is skipped, and
HYPOTHETICAL or PAPER evidence never carries a LIVE up-move (LM18).
"""

from decimal import Decimal
from enum import StrEnum
from fractions import Fraction
from typing import Annotated, Final, Literal, Self

from pydantic import Field, StrictBool, StrictInt, model_validator

from trader_domain.lab_vocab import INT64_MAX, LabModel, Nanoseconds, Ref
from trader_domain.learn_adapt import (
    STATE_FACTOR,
    CellKey,
    Factor,
    ParamChange,
    Proposer,
    RuleState,
)
from trader_domain.learn_gate import DAY_NS, NonNegativeCount, PaperVerdict, StudyVerdict
from trader_domain.learn_records import LearningRawDecimal, LearningRecordDecimal, Positive
from trader_domain.risk_records import Sha256Hex

MAX_VARIANTS: Final = 4
"""PLAN 5.5: a pre-registered study is the champion plus at most K = 4 variants."""

Count = Annotated[StrictInt, Field(ge=1, le=INT64_MAX)]


class Stage(StrEnum):
    """The PLAN 5.5 ladder; the value is the stage label every verdict carries."""

    S0_PROPOSED = "S0"
    S1_SHADOW = "S1"
    S2_PAPER = "S2"
    S3_PROBATION = "S3"
    S4_ACTIVE = "S4"


STAGE_ORDER: Final = tuple(Stage)


class EvidenceBook(StrEnum):
    """The book an evidence row was recorded in; books are never pooled (PLAN G8)."""

    HYPOTHETICAL = "HYPOTHETICAL"
    PAPER = "PAPER"
    LIVE = "LIVE"


class StageRefusal(StrEnum):
    """Why a stage step is refused; each is raised alone as a typed StageRefusedError."""

    STAGE_SKIP = "STAGE_SKIP"
    WRONG_EVIDENCE_STAGE = "WRONG_EVIDENCE_STAGE"
    PREREG_MISMATCH = "PREREG_MISMATCH"
    VARIANT_MISMATCH = "VARIANT_MISMATCH"
    PAIRING_KEY_MISMATCH = "PAIRING_KEY_MISMATCH"
    POLICY_MISMATCH = "POLICY_MISMATCH"
    HYPOTHETICAL_OR_PAPER_FOR_LIVE = "HYPOTHETICAL_OR_PAPER_FOR_LIVE"
    SOURCE_MISMATCH = "SOURCE_MISMATCH"
    VERDICT_NOT_PASSED = "VERDICT_NOT_PASSED"
    EVIDENCE_BEFORE_WINDOW = "EVIDENCE_BEFORE_WINDOW"
    EVIDENCE_NOT_CHAINED = "EVIDENCE_NOT_CHAINED"
    TIME_ORDER = "TIME_ORDER"


class StageRefusedError(ValueError):
    """A refused stage step; ``reason`` is the single closed cause."""

    def __init__(self, reason: StageRefusal, detail: str) -> None:
        super().__init__(f"{reason.value}: {detail}")
        self.reason = reason


class PairingKey(LabModel):
    """What pairs the variant with its champion: the study id or the episode-slot binding."""

    kind: Literal["STUDY", "EPISODE_SLOT"]
    ref: Ref


class StagePolicy(LabModel):
    """Required caller-owned stage thresholds (learn.gate.*); no defaults live here.

    ``policy_hash`` is the same success-criteria hash GatePolicy.policy_hash carries. It is only
    a label here: nothing in this module derives it from the thresholds below or checks it
    against them, so a laxer StagePolicy carrying the registered hash passes advance's re-checks.
    Core (ChangeGate) must bind the hash to the policy content before any step counts."""

    policy_hash: Sha256Hex
    replay_min_mean_d: LearningRawDecimal
    """S0 replay floor of the paired mean d in R (PLAN 5.5: -0.02R)."""
    replay_cost_multiple: Positive
    """The cost stress the replay must have run at (PLAN 5.5: 2x costs)."""
    probation_min_trades: Count
    probation_min_days: Count


def _registered_before_window(registered_ns: int, window_open_ns: int) -> bool:
    return registered_ns < window_open_ns


class PreRegistration(LabModel):
    """S0: the hashed study registration, recorded strictly BEFORE its window opens.

    ``scope`` is the exact ParamChange or the CellKey the step changes; ``before``/``after``
    are its exact values (for a ParamChange they equal its old/new). ``policy_hash`` names the
    success criteria; ``variants`` are the registered variant versions (K <= 4, sorted)."""

    schema_version: Literal[1]
    lineage_id: Ref
    scope: ParamChange | CellKey
    before: LearningRawDecimal
    after: LearningRawDecimal
    policy_hash: Sha256Hex
    proposer: Proposer
    variants: Annotated[tuple[Ref, ...], Field(min_length=1, max_length=MAX_VARIANTS)]
    pairing_key: PairingKey
    book: Literal["PAPER", "LIVE"]
    """The champion's book the S3 probation and S4 up-level act in."""
    registered_ns: Nanoseconds
    window_open_ns: Nanoseconds

    @model_validator(mode="after")
    def _registration(self) -> Self:
        if not _registered_before_window(self.registered_ns, self.window_open_ns):
            raise ValueError("a pre-registration is recorded strictly before its window opens")
        if self.variants != tuple(sorted(set(self.variants))):
            raise ValueError("registered variants occur once in sorted order")
        if self.before == self.after:
            raise ValueError("a pre-registered step changes its value")
        scope = self.scope
        if isinstance(scope, ParamChange):
            if (scope.old, scope.new) != (self.before, self.after):
                raise ValueError("before/after are the exact values of the parameter change")
            if scope.new_rule_version_id not in self.variants:
                raise ValueError("the parameter change's new version is a registered variant")
        elif scope.lineage_id != self.lineage_id:
            raise ValueError("the cell scope belongs to the registered lineage")
        return self

    @property
    def prereg_hash(self) -> str:
        """sha256 of the canonical bytes; content identity, not an authenticated proof."""
        return self.digest()


class ReplayResult(LabModel):
    """The hashed Phase 12 backtest result file, read as DATA (M§28 BACKTEST).

    ``variant_ref`` names the measured registered variant without a default or inference.
    ``paired_mean_d`` is the variant's paired mean d in R and ``own_expectancy`` its own net
    expectancy in R, both at ``cost_multiple`` x costs; None is not measured."""

    result_sha256: Sha256Hex
    prereg_hash: Sha256Hex
    variant_ref: Ref
    pairing_key: PairingKey
    policy_hash: Sha256Hex
    cost_multiple: Positive
    paired_mean_d: LearningRawDecimal | None
    own_expectancy: LearningRawDecimal | None


class ReplayRefusal(StrEnum):
    """Why a replay screen does not pass; the declaration order is the canonical order."""

    COST_STRESS_MISMATCH = "COST_STRESS_MISMATCH"
    MEAN_D_BELOW_FLOOR = "MEAN_D_BELOW_FLOOR"
    OWN_EXPECTANCY_NEGATIVE = "OWN_EXPECTANCY_NEGATIVE"


class ReplayScreenVerdict(LabModel):
    """S0 replay-screen verdict of one pre-registered variant; data, never authority."""

    stage: Literal["S0"]
    prereg_hash: Sha256Hex
    variant_ref: Ref
    policy_hash: Sha256Hex
    result_sha256: Sha256Hex
    passed: StrictBool
    refusals: tuple[ReplayRefusal, ...]
    cost_multiple: Positive
    paired_mean_d: LearningRecordDecimal | None
    own_expectancy: LearningRecordDecimal | None

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        if self.refusals != tuple(x for x in ReplayRefusal if x in self.refusals):
            raise ValueError("refusal reasons are distinct in catalogue order")
        if self.passed is bool(self.refusals):
            raise ValueError("a verdict passes exactly when it carries no refusal")
        return self


def _bind(prereg: PreRegistration, policy: StagePolicy, *, key: PairingKey, digest: str) -> None:
    if digest != prereg.prereg_hash:
        raise StageRefusedError(StageRefusal.PREREG_MISMATCH, "evidence names another registration")
    _check_pairing(prereg.pairing_key, key)
    if policy.policy_hash != prereg.policy_hash:
        raise StageRefusedError(
            StageRefusal.POLICY_MISMATCH, "the policy is not the registered one"
        )


def _check_pairing(registered: PairingKey, observed: PairingKey) -> None:
    """LM19: evidence paired under another study or slot binding is unpaired evidence."""
    if observed != registered:
        raise StageRefusedError(
            StageRefusal.PAIRING_KEY_MISMATCH, "the evidence pairing key is not the registered one"
        )


def _replay_refusals(
    cost_multiple: Decimal, mean: Decimal | None, own: Decimal | None, policy: StagePolicy
) -> tuple[ReplayRefusal, ...]:
    failed = {
        ReplayRefusal.COST_STRESS_MISMATCH: (
            Fraction(cost_multiple) != Fraction(policy.replay_cost_multiple)
        ),
        ReplayRefusal.MEAN_D_BELOW_FLOOR: (
            mean is None or Fraction(mean) < Fraction(policy.replay_min_mean_d)
        ),
        ReplayRefusal.OWN_EXPECTANCY_NEGATIVE: own is None or Fraction(own) < 0,
    }
    return tuple(reason for reason in ReplayRefusal if failed[reason])


def screen_replay(
    result: ReplayResult, *, prereg: PreRegistration, policy: StagePolicy
) -> ReplayScreenVerdict:
    """S0 replay screen (PLAN 5.5): pass only with paired mean d >= the policy floor and own
    expectancy >= 0, both measured at the policy's cost stress; None refuses its floor."""
    checked = ReplayResult.model_validate(result)
    registration = PreRegistration.model_validate(prereg)
    stage_policy = StagePolicy.model_validate(policy)
    _bind(registration, stage_policy, key=checked.pairing_key, digest=checked.prereg_hash)
    _check_variant_registered(registration, checked.variant_ref)
    if checked.policy_hash != stage_policy.policy_hash:
        raise StageRefusedError(StageRefusal.POLICY_MISMATCH, "the replay ran under another policy")
    mean, own = checked.paired_mean_d, checked.own_expectancy
    refusals = _replay_refusals(checked.cost_multiple, mean, own, stage_policy)
    return ReplayScreenVerdict(
        stage="S0",
        prereg_hash=registration.prereg_hash,
        variant_ref=checked.variant_ref,
        policy_hash=stage_policy.policy_hash,
        result_sha256=checked.result_sha256,
        passed=not refusals,
        refusals=refusals,
        cost_multiple=checked.cost_multiple,
        paired_mean_d=mean,
        own_expectancy=own,
    )


class ProbationRecord(LabModel):
    """Caller-measured S3 facts for one registered variant in the champion's book: book trades,
    the elapsed span and rollback alarms (5.7); None alarms is not measured."""

    prereg_hash: Sha256Hex
    variant_ref: Ref
    start_ns: Nanoseconds
    end_ns: Nanoseconds
    book_trades: NonNegativeCount
    alarms: NonNegativeCount | None

    @model_validator(mode="after")
    def _ordered(self) -> Self:
        if self.end_ns < self.start_ns:
            raise ValueError("probation span is ordered")
        return self


class ProbationRefusal(StrEnum):
    TRADES_BELOW_FLOOR = "TRADES_BELOW_FLOOR"
    DAYS_BELOW_FLOOR = "DAYS_BELOW_FLOOR"
    ALARM_RAISED = "ALARM_RAISED"


class ProbationVerdict(LabModel):
    """S3 probation exit: max(min trades, min days) at m_state 0.5 without an alarm."""

    stage: Literal["S3"]
    prereg_hash: Sha256Hex
    variant_ref: Ref
    policy_hash: Sha256Hex
    passed: StrictBool
    refusals: tuple[ProbationRefusal, ...]
    m_state: Factor
    book_trades: NonNegativeCount
    elapsed_ns: Nanoseconds
    alarms: NonNegativeCount | None
    start_ns: Nanoseconds
    end_ns: Nanoseconds

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        if self.refusals != tuple(x for x in ProbationRefusal if x in self.refusals):
            raise ValueError("refusal reasons are distinct in catalogue order")
        if self.passed is bool(self.refusals):
            raise ValueError("a verdict passes exactly when it carries no refusal")
        if self.m_state != STATE_FACTOR[RuleState.PROBATION]:
            raise ValueError("probation runs at the exact PROBATION factor")
        if self.elapsed_ns != self.end_ns - self.start_ns:
            raise ValueError("elapsed time is the probation span")
        return self


def _probation_refusals(
    trades: int, elapsed_ns: int, alarms: int | None, policy: StagePolicy
) -> tuple[ProbationRefusal, ...]:
    failed = {
        ProbationRefusal.TRADES_BELOW_FLOOR: trades < policy.probation_min_trades,
        ProbationRefusal.DAYS_BELOW_FLOOR: elapsed_ns < policy.probation_min_days * DAY_NS,
        ProbationRefusal.ALARM_RAISED: alarms is None or alarms > 0,
    }
    return tuple(reason for reason in ProbationRefusal if failed[reason])


def evaluate_probation(
    record: ProbationRecord, *, prereg: PreRegistration, policy: StagePolicy
) -> ProbationVerdict:
    """S3 exit of one registered variant: both floors hold and no alarm. The registration
    binds its hash, policy and variant; advance separately checks the actual pairing and book."""
    checked = ProbationRecord.model_validate(record)
    registration = PreRegistration.model_validate(prereg)
    stage_policy = StagePolicy.model_validate(policy)
    _bind(
        registration,
        stage_policy,
        key=registration.pairing_key,
        digest=checked.prereg_hash,
    )
    _check_variant_registered(registration, checked.variant_ref)
    elapsed = checked.end_ns - checked.start_ns
    refusals = _probation_refusals(checked.book_trades, elapsed, checked.alarms, stage_policy)
    return ProbationVerdict(
        stage="S3",
        prereg_hash=checked.prereg_hash,
        variant_ref=checked.variant_ref,
        policy_hash=stage_policy.policy_hash,
        passed=not refusals,
        refusals=refusals,
        m_state=STATE_FACTOR[RuleState.PROBATION],
        book_trades=checked.book_trades,
        elapsed_ns=elapsed,
        alarms=checked.alarms,
        start_ns=checked.start_ns,
        end_ns=checked.end_ns,
    )


type StageVerdict = Annotated[
    ReplayScreenVerdict | StudyVerdict | PaperVerdict | ProbationVerdict,
    Field(discriminator="stage"),
]


class StageEvidence(LabModel):
    """A verdict bound to its registration, pairing key and the book its rows came from.

    Every verdict names its own registration (``prereg_hash``) and registered variant
    (``variant_ref``). Advance refuses a verdict of another registration or variant. Both are
    still caller DATA: Core authenticates the hash, binding and evidence rows against the trial
    ledger."""

    prereg_hash: Sha256Hex
    pairing_key: PairingKey
    source: EvidenceBook
    verdict: StageVerdict


def _m_state(stage: Stage) -> Decimal | None:
    if stage is Stage.S3_PROBATION:
        return STATE_FACTOR[RuleState.PROBATION]
    if stage is Stage.S4_ACTIVE:
        return STATE_FACTOR[RuleState.ACTIVE]
    return None


def _one_evidence_per_step(stage: Stage, evidence_digests: tuple[str, ...]) -> bool:
    """The second skip guard, kept on purpose behind ``_check_next``: a state at stage k holds
    exactly k passed evidence digests, so a state that skipped a stage cannot even be built."""
    return len(evidence_digests) == STAGE_ORDER.index(stage)


class StageState(LabModel):
    """Where one pre-registered variant stands. ``variant_ref`` is the registered variant the
    state tracks. ``m_state`` is None before S3 (no book presence), the PROBATION factor at S3
    and the ACTIVE factor at S4. ``evidence_digests`` holds the digest of each passed step's
    evidence; ``window_end_ns`` the end of the last evidence window, which the next stage's
    evidence must follow."""

    prereg_hash: Sha256Hex
    policy_hash: Sha256Hex
    variant_ref: Ref
    stage: Stage
    m_state: Factor | None
    entered_ns: Nanoseconds
    window_end_ns: Nanoseconds | None
    evidence_digests: tuple[Sha256Hex, ...]

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        if self.m_state != _m_state(self.stage):
            raise ValueError("a stage carries its exact m_state")
        if not _one_evidence_per_step(self.stage, self.evidence_digests):
            raise ValueError("every reached stage carries one passed evidence per step")
        return self


def _check_variant_registered(registration: PreRegistration, variant_ref: str) -> None:
    """States and evidence producers name a registered variant (named for a deletion mutant)."""
    if variant_ref not in registration.variants:
        raise StageRefusedError(
            StageRefusal.VARIANT_MISMATCH, "the variant is not one the registration names"
        )


def register(prereg: PreRegistration, *, policy: StagePolicy, variant_ref: str) -> StageState:
    """S0 PROPOSED: the registration enters the ladder at its own registration time, tracking
    ``variant_ref``, which must be one of its registered variants (required, no default)."""
    registration = PreRegistration.model_validate(prereg)
    stage_policy = StagePolicy.model_validate(policy)
    if stage_policy.policy_hash != registration.policy_hash:
        raise StageRefusedError(
            StageRefusal.POLICY_MISMATCH, "the policy is not the registered one"
        )
    _check_variant_registered(registration, variant_ref)
    return StageState(
        prereg_hash=registration.prereg_hash,
        policy_hash=registration.policy_hash,
        variant_ref=variant_ref,
        stage=Stage.S0_PROPOSED,
        m_state=None,
        entered_ns=registration.registered_ns,
        window_end_ns=None,
        evidence_digests=(),
    )


def _check_next(current: Stage, target: Stage) -> None:
    """No stage skip: the only step is to the immediately following stage."""
    index = STAGE_ORDER.index(current)
    if index + 1 >= len(STAGE_ORDER) or STAGE_ORDER[index + 1] is not target:
        raise StageRefusedError(StageRefusal.STAGE_SKIP, f"{current.value} cannot step to {target}")


def _expected_source(current: Stage, book: str) -> EvidenceBook:
    if current in (Stage.S0_PROPOSED, Stage.S1_SHADOW):
        return EvidenceBook.HYPOTHETICAL
    if current is Stage.S2_PAPER:
        return EvidenceBook.PAPER
    return EvidenceBook(book)


def _check_source(current: Stage, book: str, source: EvidenceBook) -> None:
    """LM18: the S3 -> S4 up-level in a LIVE book counts LIVE book rows only; every other step
    reads exactly its own stage's book (G8: books are never pooled)."""
    expected = _expected_source(current, book)
    if source is expected:
        return
    if expected is EvidenceBook.LIVE:
        raise StageRefusedError(
            StageRefusal.HYPOTHETICAL_OR_PAPER_FOR_LIVE, f"{source} rows for a LIVE up-move"
        )
    raise StageRefusedError(StageRefusal.SOURCE_MISMATCH, f"{current.value} reads {expected} rows")


def _check_verdict_registration(verdict: StageVerdict, registration: PreRegistration) -> None:
    """Every verdict names its own registration; one of another registration is refused, the
    S1 and S2 verdicts included (named so a mutant can delete it)."""
    if verdict.prereg_hash != registration.prereg_hash:
        raise StageRefusedError(
            StageRefusal.PREREG_MISMATCH, "the verdict names another registration"
        )


def _check_variant(state: StageState, verdict: StageVerdict) -> None:
    """Every stage's verdict measured the variant the state tracks. A replay, shadow study,
    paper study or probation of variant A never advances variant B (named for a mutant)."""
    if verdict.variant_ref != state.variant_ref:
        raise StageRefusedError(
            StageRefusal.VARIANT_MISMATCH, "the verdict measured another variant"
        )


def _holds_under(verdict: StageVerdict, policy: StagePolicy) -> bool:
    """A verdict of this module passes only when its own numbers pass the registered policy:
    a hand-built ``passed`` flag never stands without the values that earn it."""
    if isinstance(verdict, ReplayScreenVerdict):
        return not _replay_refusals(
            verdict.cost_multiple, verdict.paired_mean_d, verdict.own_expectancy, policy
        )
    if isinstance(verdict, ProbationVerdict):
        return not _probation_refusals(
            verdict.book_trades, verdict.elapsed_ns, verdict.alarms, policy
        )
    return True


def _window(verdict: StageVerdict) -> tuple[int, int] | None:
    if isinstance(verdict, StudyVerdict | PaperVerdict):
        return verdict.window_start_ns, verdict.window_end_ns
    if isinstance(verdict, ProbationVerdict):
        return verdict.start_ns, verdict.end_ns
    return None


def _check_chain(
    state: StageState, registration: PreRegistration, verdict: StageVerdict, at_ns: int
) -> None:
    """Evidence follows the registered window, its own stage and the evidence before it.

    S2 freshness needs no second check here: advance revalidates the bound PaperVerdict, whose
    own guard keeps DATA_NOT_FRESH exactly when window_start_ns <= s1_window_end_ns, so a passed
    one starts after s1_window_end_ns, and this chain makes that equal to the state's S1 end."""
    window = _window(verdict)
    if window is not None and window[0] < registration.window_open_ns:
        raise StageRefusedError(
            StageRefusal.EVIDENCE_BEFORE_WINDOW, "evidence starts before the registered window"
        )
    if isinstance(verdict, PaperVerdict) and verdict.s1_window_end_ns != state.window_end_ns:
        raise StageRefusedError(StageRefusal.EVIDENCE_NOT_CHAINED, "S2 follows another S1 verdict")
    if isinstance(verdict, ProbationVerdict) and verdict.start_ns < state.entered_ns:
        raise StageRefusedError(StageRefusal.EVIDENCE_NOT_CHAINED, "probation predates its stage")
    if at_ns < state.entered_ns or (window is not None and at_ns < window[1]):
        raise StageRefusedError(
            StageRefusal.TIME_ORDER, "a step follows its stage and its evidence"
        )


def advance(
    state: StageState,
    *,
    target: Stage,
    prereg: PreRegistration,
    policy: StagePolicy,
    evidence: StageEvidence,
    at_ns: int,
) -> StageState:
    """One stage step (PLAN 5.5), refused with a single typed StageRefusedError.

    S0 -> S1 needs a passed replay screen, S1 -> S2 a passed StudyVerdict, S2 -> S3 a passed
    PaperVerdict and S3 -> S4 a passed probation exit, each bound to the same registration
    hash, pairing key, policy hash and registered variant the state tracks. The S3 -> S4 step
    is one up-level (m_state 0.5 to 1)."""
    current = StageState.model_validate(state)
    registration = PreRegistration.model_validate(prereg)
    stage_policy = StagePolicy.model_validate(policy)
    bound = StageEvidence.model_validate(evidence)
    when: object = at_ns
    if type(when) is not int or not 0 <= at_ns <= INT64_MAX:
        raise ValueError("a step time is native integer nanoseconds")
    if current.prereg_hash != registration.prereg_hash:
        raise StageRefusedError(
            StageRefusal.PREREG_MISMATCH, "the state follows another registration"
        )
    _check_variant_registered(registration, current.variant_ref)
    _check_next(current.stage, target)
    verdict = bound.verdict
    if verdict.stage != current.stage.value:
        raise StageRefusedError(
            StageRefusal.WRONG_EVIDENCE_STAGE, f"{current.stage.value} needs its own verdict"
        )
    _bind(registration, stage_policy, key=bound.pairing_key, digest=bound.prereg_hash)
    _check_verdict_registration(verdict, registration)
    _check_variant(current, verdict)
    if verdict.policy_hash != registration.policy_hash or current.policy_hash != (
        registration.policy_hash
    ):
        raise StageRefusedError(
            StageRefusal.POLICY_MISMATCH, "the verdict ran under another policy"
        )
    _check_source(current.stage, registration.book, bound.source)
    if not verdict.passed or not _holds_under(verdict, stage_policy):
        raise StageRefusedError(StageRefusal.VERDICT_NOT_PASSED, "the stage verdict did not pass")
    _check_chain(current, registration, verdict, at_ns)
    window = _window(verdict)
    return StageState(
        prereg_hash=current.prereg_hash,
        policy_hash=current.policy_hash,
        variant_ref=current.variant_ref,
        stage=target,
        m_state=_m_state(target),
        entered_ns=at_ns,
        window_end_ns=current.window_end_ns if window is None else window[1],
        evidence_digests=(*current.evidence_digests, bound.digest()),
    )
